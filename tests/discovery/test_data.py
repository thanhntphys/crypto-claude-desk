import pytest
from discovery.store import Store, Bar, Event, coverage_quality
from discovery.scan import scan
from discovery.providers import Public, stream_bar


def test_snapshot_and_no_lookahead():
    with Store(":memory:") as s:
        s.put("universe", "ABCUSDT", 100, {"status": "TRADING"}, "binance", 120)
        s.put("universe", "ABCUSDT", 200, {"status": "DELISTED"}, "binance")
        assert not s.universe(110) and s.universe(150) and not s.universe(210)
        b = Bar(symbol="ABCUSDT", tf="1m", t=120, available=135, o=1, h=2, l=0.5, c=1, v=1)
        assert s.ingest([b, b]) == 1 and not s.bars(b.symbol, "1m", 125)
        assert scan(s, 150) == 1 and scan(s, 150) == 0
        assert s.last("decision", b.symbol, 151)["verdict"] == "NO_TRADE"
        with pytest.raises(ValueError):
            Event(symbol="A", source="x", fields={}, event_time=9, available_at=8)
        assert coverage_quality([{"t": 60}, {"t": 180}], "1m", 200) == "gap"
        assert coverage_quality([{"t": 60}], "1m", 9999) == "stale"


def test_stream():
    assert stream_bar({"k": {"x": False}}, 100) is None
    msg = dict(x=True, s="BTCUSDT", i="1m", T=119999, o="2", h="3", l="1", c="2", v="3", q="6", V="1", n=30)
    assert stream_bar({"k": msg}, 122).t == 120
    with pytest.raises(ValueError):
        stream_bar({"k": {**msg, "V": "6"}}, 122)


def test_failure(monkeypatch):
    from discovery.providers import S
    import requests

    def fail(*a, **kw):
        raise requests.Timeout()

    monkeypatch.setitem(S, "retries", 1)
    with Store(":memory:") as s:
        with pytest.raises(RuntimeError):
            Public(s, fail).tickers()
        assert list(s.rows("health"))


def test_migration_and_foreign_database(tmp_path):
    import sqlite3

    path = tmp_path / "local"
    with Store(path) as db:
        db.put("decision", "XYZUSDT", 123, dict(price=1, id="abc"))
        db.db.execute("PRAGMA user_version=1")
    for _ in range(2):
        with Store(path) as db:
            assert db.db.execute("SELECT count(*) FROM due").fetchone()[0] == 10
    other = tmp_path / "other"
    conn = sqlite3.connect(other)
    conn.execute("CREATE TABLE portfolio_state(name TEXT)")
    conn.close()
    with pytest.raises(ValueError):
        Store(other)


def test_other_venue_conflict_and_import(tmp_path):
    from discovery.imports import ingest_file

    snap = tmp_path / "list.jsonl"
    snap.write_text('{"symbol":"SOLUSDT","t":100,"available_at":120,"status":"TRADING"}\n')
    with Store(":memory:") as db:
        assert ingest_file(db, snap, "listings") == 1
        for venue, c in (("binance", 10), ("okx", 12)):
            db.ingest(
                [
                    Bar(
                        symbol="SOLUSDT",
                        provider=venue,
                        tf="1m",
                        t=120,
                        available=120,
                        o=c,
                        h=c,
                        l=c,
                        c=c,
                        v=10,
                    )
                ]
            )
        scan(db, 120, "1m")
        assert db.last("decision", "SOLUSDT", 120)["quality"] == "venue_conflict"


def test_worker_recovers(monkeypatch):
    from discovery.worker import run_job

    with Store(":memory:") as db:

        def failure():
            raise RuntimeError("unavailable")

        run_job(db, "sample", failure, 1)
        assert db.last("health", "sample", 2**32)
        run_job(db, "sample", lambda: db.set("recovered", True), 0)
        assert db.control("recovered")


def test_unsupported_ticker_cannot_block_whole_scan(monkeypatch):
    with Store(":memory:") as db:
        feed = Public(db)
        quote = dict(bidPrice="2", askPrice="2.01", quoteVolume="100000", lastPrice="2.01")
        monkeypatch.setattr(
            feed, "read", lambda *a, **kw: [dict(symbol="币USDT", **quote), dict(symbol="SOLUSDT", **quote)]
        )
        feed.tickers()
        assert db.last("context", "SOLUSDT", 2**32)
