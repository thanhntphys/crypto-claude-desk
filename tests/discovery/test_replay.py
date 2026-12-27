import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from discovery.api import app
from discovery.alerts import enqueue, deliver, CHANNELS
from discovery.models import fit, COLS
from discovery.store import Store, Bar, Event
from discovery.scan import scan
from discovery.paper import toggle, advance
from discovery.monitor import reconcile, report, compare
from discovery.risk import portfolio, active

T = 1700002800
S = "SOLUSDT"


@pytest.fixture(scope="module")
def fitted():
    # Controlled relationship in a synthetic training set, wholly before the replay.
    rng = np.random.default_rng(57)
    x = pd.DataFrame(np.zeros((1800, len(COLS))), columns=COLS)
    x["t"] = np.arange(len(x)) * 86400
    x["end"] = x.t + 7 * 86400
    x["ret"] = rng.normal(0, 0.012, len(x))
    x["baseline"] = x.ret
    for k in ("sector", "regime", "liquidity"):
        x[k] = "test"
    cards = []
    r = x.ret + rng.normal(0, 0.004, len(x))
    for target, y in (
        ("up10", (r > 0).astype(float)),
        ("down10", (r < 0).astype(float)),
        ("expected_return", r),
    ):
        x["y"] = y
        cards.append(dict(fit(x, target, "1h"), feature_version=2, version=target))
    return cards


def fixture(db, cards, low=0.99):
    db.set("synthetic", True)
    for card in cards:
        key = "champion:1h:" + card["target"]
        db.put("model", "GLOBAL", T - 5000, card, card["version"])
        db.put("promotion", key, T - 4000, {}, card["version"])
        db.set(key, card["version"])
    db.put(
        "universe",
        S,
        T - 86400,
        dict(spot=True, status="TRADING", tick=0.0001, step=0.0001, min_order=10),
        "binance",
    )
    db.observe(
        Event(
            symbol=S,
            source="binance",
            event_time=T,
            available_at=T,
            verified=True,
            reliability=1,
            fields=dict(bids=1e6, asks=1e6, spread_bps=2),
        )
    )
    rows = []
    for i in range(-199, 73):
        t = T + 3600 * i
        px = 100 * 1.01 ** min(i, 0)
        vol = 4e5 if i == 0 else 1e5
        rows.append(
            Bar(
                symbol=S,
                t=t,
                tf="1h",
                available=t,
                o=px if i > 0 else px / 1.01,
                h=px * 1.004 if i <= 0 else 145,
                l=px * 0.985 if i <= 0 else 100 * low,
                c=px if i <= 0 else 138,
                v=vol,
                buy=vol * 0.85,
                q=px * vol,
            )
        )
    db.ingest(rows)
    db.db.commit()
    toggle(db, True)
    scan(db, T, "1h")
    return db.last("decision", S, T)


def test_paper_replay_and_future_mutation(tmp_path, fitted):
    path = tmp_path / "replay.sqlite"
    with Store(path) as db, Store(":memory:") as other:
        d = fixture(db, fitted)
        assert d == fixture(other, fitted, 0.6)
        assert d["verdict"] == "APPROVED", d["reasons"]
        assert len(d["predictions"]) == 3 and db.last("analysis", S, T)
        assert active(db)[0]["state"] == "PENDING"
        assert portfolio(db, T)["risk"] <= 50
        assert scan(db, T, "1h") == 0
        for i in range(1, 4):
            db.ingest(
                [
                    Bar(
                        symbol=S,
                        t=T + 60 * i,
                        available=T + 60 * i,
                        tf="1m",
                        o=100,
                        h=[150, 116, 140][i - 1],
                        l=99,
                        c=100,
                        v=1e6,
                        q=1e8,
                    )
                ]
            )
        db.db.commit()
        advance(db, T + 120)
        assert active(db)[0]["partial"]
    with Store(path) as db:
        advance(db, T + 180)
        advance(db, T + 180)
        assert not active(db) and len(list(db.rows("fill"))) == 2
        assert reconcile(db, T + 72 * 3600)["resolved"] >= 4
        assert reconcile(db, T + 72 * 3600)["resolved"] == 0
        result = report(db, "weekly", T + 72 * 3600)
        assert result["outcomes"]["approved"] >= 4 and result["portfolio"]["realized"] > 0
        assert db.last("decision", S, T) == d


def test_miss_vs_stop():
    for low, miss in ((0.99, True), (0.8, False)):
        with Store(":memory:") as db:
            d = fixture(db, [], low)
            assert d["verdict"] == "REJECT"
            reconcile(db, T + 3600)
            o = db.last("outcome", S, T + 3600)
            assert o["missed"] is miss and o["cost"] > 0
            assert bool(db.last("missed", S, T + 3600)) is miss
            assert report(db, t=T + 3600)["rules"]


def test_drift_alerts(monkeypatch):
    monkeypatch.delenv("EXTERNAL_NOTIFICATIONS_ENABLED", raising=False)
    with Store(":memory:") as db:
        for i in range(40):
            for week in (0, 1):
                db.put(
                    "decision",
                    S,
                    T - i - week * 604800,
                    dict(features={"rvol": week + i * 0.001}, probabilities={}),
                )
        assert compare(db, T)["rvol"]["flag"]
        enqueue(db, {"event": "example"}, T, CHANNELS)
        enqueue(db, {"event": "example"}, T, CHANNELS)
        assert len(list(db.rows("alert"))) == 5
        with pytest.raises(ValueError):
            deliver(db, "test")


def test_api(tmp_path, monkeypatch):
    monkeypatch.setenv("DISCOVERY_DB", str(tmp_path / "api.db"))
    monkeypatch.setenv("DISCOVERY_API_TOKEN", "local-test")
    with Store() as db:
        fixture(db, [])
    client = TestClient(app)
    root = "/api/v2/"
    assert client.get(root + "scanner/opportunities").json()["items"][0]["id"]
    assert client.get(root + "coins/SOLUSDT/features").json()["synthetic"]
    assert client.get(root + "decisions?limit=0").status_code == 422
    assert client.get(root + "decisions?offset=1").json()["items"] == []
    assert client.post(root + "paper-trading/start").status_code == 403
    headers = {"Authorization": "Bearer local-test"}
    assert client.post(root + "paper-trading/kill", headers=headers).json()["kill"]
    assert client.post(root + "paper-trading/start", headers=headers).status_code == 422
    assert client.post(root + "scanner/run", headers=headers, json={"tf": "bad"}).status_code == 422
    assert "discovery_records" in client.get("/metrics").text
