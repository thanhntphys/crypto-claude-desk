"""Polling and event-driven discovery. The loop owns its own database connection."""

import threading
from queue import Queue, Empty
from .store import Store, CFG, now
from .providers import Public, stream, log
from .scan import scan
from .monitor import reconcile, report, latest, audit_recent
from .paper import advance

S = CFG["scanner"]


def refresh(db, public, symbols, tf):
    for symbol in sorted(symbols):
        try:
            public.refresh(symbol, tf, S["provider"])
        except Exception as e:
            db.db.rollback()
            public.health(symbol, type(e).__name__)
    return scan(db, now(), tf, S["provider"], symbols)


def run_job(db, name, fn, interval):
    last = db.db.execute("SELECT last FROM jobs WHERE name=?", (name,)).fetchone()
    if last and now() - last[0] < interval:
        return
    start = now()
    try:
        fn()
        db.db.execute("INSERT OR REPLACE INTO jobs VALUES(?,?,?)", (name, start, "ok"))
        db.db.commit()
        log("job", job=name, seconds=now() - start)
    except Exception as exc:
        db.db.rollback()
        Public(db).health(name, type(exc).__name__)
        db.db.execute("INSERT OR REPLACE INTO jobs VALUES(?,?,?)", (name, start, type(exc).__name__))
        db.db.commit()


def focus(db, t):
    held = [
        r[0]
        for r in db.db.execute(
            "SELECT symbol FROM positions WHERE state IN ('ACTIVE','PENDING') ORDER BY symbol"
        )
    ]
    watched = latest(db, "watch", t, t - 3600)
    ranked = sorted(watched, key=lambda r: (-r.get("score", 0), r["symbol"]))
    return list(dict.fromkeys(held + S["watch"] + [r["symbol"] for r in ranked[: S.get("watch_limit", 100)]]))


def serve(db: Store, once=False, stop=None):
    stop = stop or threading.Event()
    public = Public(db)
    events: Queue = Queue()
    subscription = None
    ws_stop = threading.Event()

    def full(db, public):
        universe = public.universe(S["provider"])
        if S["provider"] == "binance":
            public.tickers()
        symbols = [k for k, v in universe.items() if v.get("spot", True)]
        refresh(db, public, symbols[: S["max_symbols"] or None], S["timeframe"])

    def background():
        with Store(db.path) as store:
            source = Public(store)
            while not stop.is_set():
                run_job(store, "universe", lambda: full(store, source), S["intervals"]["universe"])
                run_job(store, "fundamentals", source.fundamentals, S["intervals"]["fundamentals"])
                stop.wait(5)

    if once:
        run_job(db, "universe", lambda: full(db, public), S["intervals"]["universe"])
    else:
        threading.Thread(target=background, daemon=True).start()
    try:
        while not stop.is_set():
            watch = focus(db, now())
            if S["enable_stream"] and not once and S["provider"] == "binance" and set(watch) != subscription:
                ws_stop.set()
                ws_stop = threading.Event()
                subscription = set(watch)
                threading.Thread(
                    target=stream, args=(db.path, watch, ws_stop, events.put), daemon=True
                ).start()

            def watchlist():
                if S["provider"] == "binance":
                    universe = db.universe(now())
                    for symbol in watch[: S.get("depth_limit", 20)]:
                        try:
                            public.enrich(symbol, universe.get(symbol, {}).get("futures", False))
                        except Exception as e:
                            public.health(symbol, type(e).__name__)
                refresh(db, public, watch, S["timeframe"])

            run_job(db, "recent_growth", lambda: audit_recent(db, now()), S["intervals"]["daily"])
            run_job(db, "watchlist", watchlist, S["intervals"]["watchlist"])
            run_job(db, "early", lambda: refresh(db, public, watch, "1m"), S["intervals"]["early"])
            run_job(db, "settlement", lambda: advance(db, now()), 15)
            run_job(db, "outcomes", lambda: reconcile(db), 30)
            for period in ("daily", "weekly", "monthly"):
                run_job(db, period, lambda p=period: report(db, p), S["intervals"][period])
            if once:
                break
            try:
                batch = {events.get(timeout=2)}
                while not events.empty():
                    batch.add(events.get_nowait())
                run_job(db, "stream", lambda: scan(db, now(), "1m", S["provider"], batch), 1)
            except Empty:
                pass
    finally:
        stop.set()
        ws_stop.set()
