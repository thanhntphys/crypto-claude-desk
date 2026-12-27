"""Deterministic offline research demonstration, isolated from normal operations."""

import numpy as np
from .store import Bar, Event, Store, now, ROOT
from .models import train_model, infer
from .scan import scan
from .monitor import reconcile, report
from .backtest import experiment


def demo(path=None):
    path = path or ROOT / "data/discovery/demo.sqlite"
    with Store(path) as db:
        if not db.control("synthetic") and any(
            db.db.execute("SELECT 1 FROM " + table + " LIMIT 1").fetchone()
            for table in ("bars", "journal", "positions", "control")
        ):
            raise ValueError("Demo requires isolated storage")
        db.set("synthetic", True)
        end = db.control("demo_end", now() // 86400 * 86400)
        db.set("demo_end", end)
        rng = np.random.default_rng(2026)
        for j, s in enumerate(("BTCUSDT", "ETHUSDT", "SOLUSDT")):
            price = 100.0
            bars = []
            for i in range(-1499, 1):
                t = end + i * 86400
                move = 0.035 * np.sin(i * 0.25 + j) + rng.normal(0, 0.044)
                close = price * np.exp(move)
                v = 2e6 * rng.uniform(0.5, 1.5)
                bars.append(
                    Bar(
                        symbol=s,
                        tf="1d",
                        t=t,
                        available=t,
                        o=price,
                        c=close,
                        h=max(price, close) * 1.015,
                        l=min(price, close) * 0.985,
                        v=v,
                        q=v * close,
                        buy=v * rng.uniform(0.1, 0.9),
                    )
                )
                if i >= -8:
                    db.observe(
                        Event(
                            symbol=s,
                            source="binance",
                            event_time=t,
                            available_at=t,
                            verified=True,
                            reliability=1,
                            fields=dict(spread_bps=4, bids=500000, asks=400000),
                        )
                    )
                price = close
            db.ingest(bars)
            db.put(
                "universe",
                s,
                bars[0].t,
                dict(spot=True, status="TRADING", tick=0.00001, step=0.0001),
                "binance",
            )
        db.db.commit()
        for i in (8, 7, 3, 1, 0):
            scan(db, end - i * 86400, "1d")
        card = train_model(db, "up10", "1d")
        if card["status"] == "challenger":
            for d in db.rows("decision", end, since=end):
                db.put("preview", d["symbol"], now(), infer(card, d["features"]), card["version"])
        experiment(db)
        outcomes = reconcile(db)
        summary = report(db, "weekly")
        report(db)
        return dict(
            database=str(path),
            synthetic=True,
            model=card["status"],
            outcomes=outcomes,
            summary=summary["outcomes"],
            paper="disabled",
        )
