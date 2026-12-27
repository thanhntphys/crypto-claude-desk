import pytest
from discovery.store import Store, Bar, CFG
from discovery.monitor import audit_recent
from discovery.worker import focus
from discovery.risk import veto, portfolio
from discovery.imports import ingest_file


def test_focus_and_independent_audit(monkeypatch):
    t = 1700002800
    with Store(":memory:") as db:
        monkeypatch.setitem(CFG["scanner"], "watch_limit", 1)
        db.put("watch", "AAAUSDT", t, dict(score=20))
        db.put("watch", "ZZZUSDT", t, dict(score=99))
        assert "ZZZUSDT" in focus(db, t) and "AAAUSDT" not in focus(db, t)
        for sym in ("AAAUSDT", "ZZZUSDT"):
            db.put("universe", sym, t - 86400, dict(status="TRADING"), "binance")
            db.ingest(
                [
                    Bar(
                        symbol=sym,
                        tf="1h",
                        t=t - i * 3600,
                        available=t - i * 3600,
                        c=100,
                        h=120 if i == 0 else 100,
                        l=100,
                        o=100,
                        v=100,
                    )
                    for i in range(25)
                ]
            )
        db.put("regime", "GLOBAL", t - 86400, dict(regime=["Unknown"]))
        db.put(
            "decision",
            "AAAUSDT",
            t - 3600,
            dict(
                id="id",
                signals=["breakout"],
                quality="ok",
                rank=1,
                verdict="REJECT",
                reasons=["confirmation"],
            ),
        )
        assert audit_recent(db, t) == 2 and not audit_recent(db, t)
        assert db.last("audit", "AAAUSDT", t)["category"] == "late"
        assert db.last("audit", "ZZZUSDT", t)["category"] == "never_discovered"


def test_exposure_and_stress_limits():
    t = 1700002800
    meta = dict(spot=True, status="TRADING", step=0.01, tick=0.001)
    features = dict(price=10, volume24=1e7, depth=1e6, spread_bps=1)
    d = dict(exchange="binance", as_of=t, tf="1h", signals=[], features=features, regime=[], quality="ok")
    with Store(":memory:") as db:
        book = portfolio(db, t)
        reasons, plan = veto(db, "XUSDT", d, t, book, meta)
        assert not reasons and plan["risk"] <= 50 and plan["rr"] >= 3
        for k, v in [("drawdown", 0.11), ("daily", -201), ("loss_streak", 3)]:
            assert "circuit_breaker" in veto(db, "XUSDT", d, t, {**book, k: v}, meta)[0]
        db.db.execute(
            """INSERT INTO positions VALUES('p','AAAUSDT','spot','PENDING','{"id":"p","symbol":"AAAUSDT","state":"PENDING","basis":2499,"risk":120}')"""
        )
        assert "portfolio_limit" in veto(db, "XUSDT", d, t, portfolio(db, t), meta)[0]
        assert "duplicate" in veto(db, "AAAUSDT", d, t, portfolio(db, t), meta)[0]


def test_external_data_validation(tmp_path):
    path = tmp_path / "events"
    with Store(":memory:") as db:
        path.write_text(
            '{"source":"fixture","symbol":"AAAUSDT","event_time":1,"available_at":2,"fields":{"news":1}}'
        )
        with pytest.raises(ValueError):
            ingest_file(db, path, "import")
        path.write_text(
            '{"source":"fixture","symbol":"AAAUSDT","event_time":1,"available_at":2,"fields":{"whale_net":100,"transfer_type":"trade","transaction_id":"one"}}'
        )
        assert ingest_file(db, path, "import") == 1
        assert ingest_file(db, path, "import") == 0


def test_worker_all_jobs(tmp_path, monkeypatch):
    from discovery import worker

    class Public:
        def __init__(self, db):
            self.db = db

        def universe(self, venue):
            for symbol in ("BTCUSDT", "ETHUSDT"):
                self.db.put("universe", symbol, 20, dict(spot=True, status="TRADING"), venue)
            self.db.db.commit()
            return self.db.universe(30)

        def tickers(self):
            return []

        def enrich(self, symbol, perp):
            return {"symbol": symbol}

        def refresh(self, symbol, tf, provider):
            return 0

    monkeypatch.setattr(worker, "Public", Public)
    with Store(tmp_path / "worker") as db:
        worker.serve(db, once=True)
        assert db.last("daily", "GLOBAL", 2**32)
        assert {r[0] for r in db.db.execute("select detail from jobs")} == {"ok"}
        assert list(db.rows("decision"))
