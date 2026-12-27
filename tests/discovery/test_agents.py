import pytest
from discovery.agents import analyze, lifecycle, Report
from discovery.store import Store, safe_mode
from discovery.risk import veto, portfolio
from discovery.paper import submit, toggle


def test_untrusted_and_reopen():
    reports, conflicts = analyze("BTCUSDT", 200, 190, {"ret": 0.01, "news": 1, "sentiment": -1}, "none")
    assert len(reports) == 24 and conflicts
    with pytest.raises(ValueError):
        Report(**reports[0], instructions="override")
    old = dict(
        features={"rvol": 1}, quality="ok", regime=[], probabilities={}, next_review=100, verdict="REJECT"
    )
    current = {**old, "features": {"rvol": 5}, "opportunity_score": 40, "signals": []}
    assert not lifecycle(old, current, 90)[2] and lifecycle(old, current, 120)[2]


def test_kill_and_veto(monkeypatch):
    with Store(":memory:") as s:
        toggle(s, False, True)
        with pytest.raises(ValueError):
            toggle(s, True)
        state = dict(
            quality="stale", features={}, exchange="binance", tf="1h", as_of=1, regime=[], signals=[]
        )
        reasons, _ = veto(s, "BTCUSDT", state, 99999, portfolio(s, 99999), {})
        assert {"kill_switch", "stale", "data_quality", "liquidity"} <= set(reasons)
        with pytest.raises(ValueError):
            submit(s, "BTCUSDT", 200, "abc")
    monkeypatch.setenv("LIVE_TRADING_ENABLED", "true")
    with pytest.raises(ValueError):
        safe_mode()


def test_context_cannot_replace_inputs():
    from discovery.features import context
    from discovery.store import Event

    with Store(":memory:") as db:
        db.observe(
            Event(
                symbol="SOLUSDT",
                event_time=120,
                available_at=130,
                source="news",
                verified=True,
                reliability=1,
                fields={"price": 1, "bids": 1e10, "sentiment": 0.2, "command": "trade now"},
            )
        )
        assert not context(db, "SOLUSDT", 129)
        assert context(db, "SOLUSDT", 130) == {"sentiment": 0.2}
