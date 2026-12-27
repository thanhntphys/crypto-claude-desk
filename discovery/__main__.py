"""Local operator entry point. No exchange account or order client."""

import argparse
import json
import logging
from pathlib import Path
from .store import Store, CFG, TF, now, encode
from .features import catalog
from .models import train_model, promote, rollback, TARGETS
from .providers import Public
from .scan import scan
from .worker import serve
from .backtest import experiment, events
from .monitor import reconcile, report, audit_growth
from .paper import toggle, advance
from .risk import portfolio
from .imports import ingest_file
from .alerts import deliver, enqueue, CHANNELS


def run(args):
    cmd = args.action
    t = now()
    if cmd == "api":
        import uvicorn

        return uvicorn.run("discovery.api:app", host="127.0.0.1", port=args.port)
    if cmd == "demo":
        from .demo import demo

        return demo()
    with Store() as db:
        if db.control("synthetic") and cmd in {
            "backfill",
            "worker",
            "collect",
            "listings",
            "import",
            "deliver",
        }:
            raise ValueError("Isolated demo database")
        if cmd == "migrate":
            return {"schema": db.db.execute("PRAGMA user_version").fetchone()[0]}
        if cmd == "coverage":
            return db.coverage()
        if cmd == "features":
            return catalog(args.tf, t)
        if cmd == "worker":
            return serve(db, args.once)
        if cmd == "inspect":
            if len(args.symbols) != 1:
                raise ValueError("Provide one symbol")
            sym = args.symbols[0]
            return {k: db.last(k, sym, t) for k in ("decision", "analysis", "outcome", "preview")}
        if cmd in ("import", "listings", "promote"):
            if not args.file:
                raise ValueError("Missing --file")
            if cmd == "promote":
                return promote(db, args.version, json.loads(Path(args.file).read_text()))
            return {"added": ingest_file(db, args.file, cmd)}
        if cmd == "rollback":
            return rollback(db, args.tf, args.target)
        if cmd == "deliver":
            return deliver(db, args.version)
        if cmd == "alert-test":
            enqueue(db, dict(event="local_test"), t, CHANNELS)
            return list(db.rows("alert", t, since=t))
        if cmd in ("backfill", "collect", "scan"):
            symbols = args.symbols or CFG["scanner"]["watch"]
            provider = CFG["scanner"]["provider"]
            public = Public(db)
            if cmd == "backfill":
                end = min(t, args.end or t)
                return {
                    s: public.backfill(s, args.tf, end - args.days * 86400 + 1, end, provider)
                    for s in symbols
                }
            if cmd == "collect":
                universe = public.universe(provider)
                if provider == "binance":
                    public.tickers()
                for sym in symbols:
                    public.refresh(sym, args.tf, provider)
                    if provider == "binance":
                        try:
                            public.enrich(sym, universe.get(sym, {}).get("futures", False))
                        except (RuntimeError, ValueError, KeyError) as e:
                            public.health(sym, type(e).__name__)
            return {
                "added": scan(
                    db, now(), args.tf, provider, symbols if cmd == "collect" or args.symbols else None
                )
            }
        if cmd == "backtest":
            return experiment(db, args.tf, args.cohort)
        if cmd == "research":
            result = events(db, args.tf, cohort=args.cohort)
            return {**result, "audits": audit_growth(db, now())}
        if cmd == "train":
            return train_model(db, args.target, args.tf, args.cohort)
        if cmd == "evaluate":
            return {
                "outcomes": reconcile(db),
                "models": [
                    {k: r.get(k) for k in ("target", "status", "version", "metrics", "samples", "cohort")}
                    for r in db.rows("model", limit=30)
                ],
            }
        if cmd == "report":
            return report(db, args.period)
        if cmd in ("start", "stop", "kill", "advance"):
            if cmd != "advance":
                toggle(db, cmd == "start", cmd == "kill")
            advance(db, t)
            return portfolio(db, t)


def main():
    logging.basicConfig(level=logging.INFO)
    p = argparse.ArgumentParser()
    p.add_argument(
        "action",
        choices="api demo migrate coverage features worker inspect import listings promote rollback deliver alert-test backfill collect scan backtest research train evaluate report start stop kill advance".split(),
    )
    p.add_argument("symbols", nargs="*")
    p.add_argument("--tf", default="1h", choices=TF)
    p.add_argument("--target", default="up10", choices=sorted(TARGETS))
    p.add_argument("--cohort", action="store_true")
    p.add_argument("--once", action="store_true")
    p.add_argument("--days", type=int, default=1461)
    p.add_argument("--end", type=int)
    p.add_argument("--period", choices=["daily", "weekly", "monthly"], default="daily")
    p.add_argument("--version")
    p.add_argument("--file")
    p.add_argument("--port", type=int, default=8042)
    try:
        result = run(p.parse_args())
    except (ValueError, RuntimeError) as e:
        p.error(str(e))
    except KeyboardInterrupt:
        return
    except Exception as e:
        p.error(type(e).__name__)
    if result is not None:
        print(encode(result))


if __name__ == "__main__":
    main()
