import numpy as np
import pandas as pd
import pytest
from discovery.models import fit, partitions, infer, COLS, train_model, promote
from discovery.store import Store


def dataset():
    rng = np.random.default_rng(11)
    x = pd.DataFrame(rng.normal(size=(1700, len(COLS))), columns=COLS)
    x["t"] = np.arange(len(x)) * 86400
    x["end"] = x.t + 3 * 86400
    x["y"] = (x.ret + rng.normal(size=len(x)) > 0).astype(int)
    x["baseline"] = x.ret
    for k in ("sector", "regime", "liquidity"):
        x[k] = "test"
    return x


def test_calibration_and_holdout():
    x = dataset()
    a, b, c, d = partitions(x)
    assert a.end.max() < b.t.min() and b.end.max() < c.t.min() and c.end.max() < d.t.min()
    card = fit(x, "up10", "1d")
    x.loc[d.index, "y"] = 0
    other = fit(x, "up10", "1d")
    assert card["coef"] == other["coef"] and card["metrics"] == other["metrics"]
    assert card["metrics"]["n"] == len(c)
    out = infer(dict(card, version="test"), {"ret": 1})
    assert 0 < out["value"] < 1 and out["missing"]
    assert "isotonic" in card["peers"]


def test_no_evidence_no_promotion():
    with Store(":memory:") as db:
        card = train_model(db, "x10")
        assert card["status"] == "insufficient evidence"
        with pytest.raises(ValueError):
            promote(db, card["version"], {})
        assert db.control("champion:1d:x10") is None
