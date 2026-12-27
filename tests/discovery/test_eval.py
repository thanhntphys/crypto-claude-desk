import numpy as np
from discovery.evaluation import label, splits, bootstrap, one_way
from discovery.store import Store
from discovery.backtest import simulation


def test_tie_and_missing():
    a = dict(t=3600, o=100, h=120, l=90, c=110, q=1e6)
    result = label([a], 100, "1h", 0, 1)
    assert result["label"] == "LOSS" and result["net"] < -0.05 and result["close_return"] > 0
    assert label([a], 100, "1h", 0, 2)["label"] == "UNRESOLVED"
    assert label([{**a, "o": 88, "l": 80}], 100, "1h", 0, 1)["exit_price"] == 88
    assert one_way(20, 1e4) > one_way(20, 1e6)


def test_purge():
    times = np.repeat(np.arange(200), 3)
    for a, b in splits(times, times + 5, embargo=3, rolling=30):
        assert times[a].max() + 8 < times[b].min()
    assert bootstrap([0.001] * 30) == bootstrap([0.001] * 30)


def test_no_fill_same_close():
    series = {i * 3600: dict(o=100, h=101, l=99, c=100, q=1e6, roc=0.2 if i == 58 else 0) for i in range(60)}
    series[58 * 3600].update(h=150)
    with Store(":memory:") as db:
        metrics = simulation(db, {"BTCUSDT": series}, "1h", cohort=True)
        assert metrics["samples"] == 1 and metrics["net_return"] < 0
