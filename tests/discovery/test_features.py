import numpy as np
from discovery.features import technical, catalog, cross_section, clean
from discovery.detectors import detect, MultiBaggerScanner


def test_mutation():
    rows = [dict(c=i + 1, h=i + 2, l=i, v=i + 1, buy=0.65 * (i + 1), q=3, trades=2) for i in range(210)]
    out = technical(rows, "1h")
    assert np.isclose(out.spot_cvd.iloc[49], 0.3 * sum(range(31, 51)))
    assert np.isclose(out.ret_24h.iloc[49], 50 / 26 - 1)
    rows[120]["c"] = 5000
    assert clean(technical(rows, "1h").iloc[119]) == clean(out.iloc[119])
    assert any(x["name"] == "spot_cvd" for x in catalog("1h", 120))
    assert not detect({"funding": -0.03})["short_squeeze"]["hit"]
    assert detect({"rvol": 4})["unusual_volume"]["hit"]
    assert MultiBaggerScanner().evaluate({})["candidate"] is False


def test_sector():
    data = {"BTCUSDT": {"ret_24h": 0.02}, "ETHUSDT": {"ret_24h": 0.04}, "SOLUSDT": {"ret_24h": 0.10}}
    sectors, _ = cross_section(data)
    assert sectors["Layer 1"]["leader"] == "SOLUSDT"
    assert data["SOLUSDT"]["rs_btc"] == 0.08
