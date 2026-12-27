"""Causal rolling features shared by inference and research. NaN is never a neutral vote."""

import math
import numpy as np
import pandas as pd
from .store import CFG, TF

from .legacy import wilder_rsi, wilder_smooth

F = CFG["features"]


def technical(rows, tf):
    x = pd.DataFrame(rows)
    c, h, low, v = x.c, x.h, x.l, x.v
    n = F["window"]

    def ratio(a, b):
        return a / b.replace(0, np.nan)

    def ema(s, w):
        return s.ewm(span=w, adjust=False, min_periods=w).mean()

    mean = c.rolling(n).mean()
    std = c.rolling(n).std()
    prev = c.shift()
    res = h.shift().rolling(n).max()
    support = low.shift().rolling(n).min()
    ret = c.pct_change()
    trend = ema(c, 12) - ema(c, 26)
    tr = pd.concat([h - low, (h - prev).abs(), (low - prev).abs()], axis=1).max(axis=1)
    atr = wilder_smooth(tr, 14)
    vol = ret.rolling(n).std()
    width = 4 * std / mean

    def rank(z):
        return z.rolling(100, min_periods=20).rank(pct=True)

    flow = ratio((2 * c - h - low), h - low) * v
    mean_v = v.shift().rolling(n).mean()
    squeeze = width < 3 * atr / mean
    length = squeeze.groupby((~squeeze).cumsum()).cumsum()
    out = dict(
        price=c,
        ret=ret,
        log_return=np.log(c / prev),
        roc=c.pct_change(10),
        rsi=wilder_rsi(c, 14),
        macd=trend,
        macd_hist=trend - ema(trend, 9),
        ema_slope=ema(c, n).pct_change(3),
        above_ma=c / mean - 1,
        alignment=ema(c, 12) / ema(c, 26) - 1,
        higher_high=h.diff(),
        higher_low=low.diff(),
        ath_distance=c / h.cummax() - 1,
        atl_distance=c / low.cummin() - 1,
        support=c / support - 1,
        resistance=c / res - 1,
        breakout=c / res - 1,
        retest=((prev > res.shift()) & (low <= res.shift() * 1.01) & (c >= res.shift())).astype(float),
        trend_accel=trend.diff() / c,
        momentum_accel=ret.diff(),
        volume_divergence=ret.rolling(n).corr(v.pct_change()),
        rvol=ratio(v, mean_v),
        volume_z=ratio(v - mean_v, v.shift().rolling(n).std()),
        volume_accel=v.pct_change().diff(),
        volume_percentile=rank(v),
        volume_break=v / v.shift().rolling(n).max() - 1,
        accumulation=ratio(flow.rolling(n).sum(), v.rolling(n).sum()),
        obv=(np.sign(c.diff()) * v).rolling(n).sum(),
        cmf=ratio(flow.rolling(n).sum(), v.rolling(n).sum()),
        ad=flow.rolling(n).sum(),
        vwap_dev=c / ratio(((c + h + low) / 3 * v).rolling(n).sum(), v.rolling(n).sum()) - 1,
        atr=atr,
        atr_pct=atr / c,
        atr_rank=rank(atr / c),
        bb_width=width,
        bb_rank=rank(width),
        keltner=3 * atr / mean - width,
        volatility=vol,
        vol_rank=rank(vol),
        contraction=vol / vol.shift(n) - 1,
        compression=(res - support) / mean,
        base_bars=length,
        base_days=length * TF[tf] / 86400,
        base_break=length.shift() * (c > res),
        expansion=ratio(tr, tr.rolling(14).mean()),
        quote=x.q,
        trade_count=x.trades,
    )
    for hours in [1, 4, 24, 72, 168, 336, 720, 1440, 2160]:
        if hours * 3600 % TF[tf] == 0:
            w = hours * 3600 // TF[tf]
            out[f"ret_{hours}h"] = c.pct_change(w)
            if hours == 24:
                out["volume24"] = x.q.rolling(w).sum()
                out["volume_growth"] = out["volume24"].pct_change(w)
    if x.buy.notna().any():
        buy = x.buy.astype(float)
        delta = 2 * buy - v
        cvd = delta.rolling(n).sum()
        out.update(
            spot_cvd=cvd,
            cvd_delta=cvd.diff(),
            cvd_divergence=cvd.diff() * ret,
            aggression=ratio(delta, v),
            taker_buy=buy,
            taker_sell=v - buy,
            taker_ratio=ratio(buy, v - buy),
            absorption=ratio(delta.abs(), v) / (ret.abs() + 1e-6),
        )
    return pd.DataFrame(out, index=x.index).replace([np.inf, -np.inf], np.nan)


def clean(row):
    return {k: float(v) for k, v in row.items() if pd.notna(v) and math.isfinite(v)}


BOOK = set("bid ask bids asks bids_max asks_max last volume24 spread_bps".split())
EXTERNAL = set(
    """cap fdv circulating supply dominance stablecoins holders whale_net exchange_net
 liquidated_long liquidated_short tvl revenue fees users unlock news catalyst sentiment
 mentions whale_count whale_concentration transfers developer_activity transactions inflow outflow
 oi funding mark long_short futures_cvd scheduled_at active_addresses""".split()
)


def context(db, sym, t):
    points: dict = {}
    for key in (sym, "GLOBAL"):
        for event in db.rows("context", t, key, 100, since=t - 30 * 86400):
            if not event["verified"] or event["reliability"] < CFG["agents"]["min_reliability"]:
                continue
            for name, val in event["fields"].items():
                if name not in EXTERNAL and not (event["source"] == "binance" and name in BOOK):
                    continue
                if type(val) in (int, float) and math.isfinite(val):
                    points.setdefault(name, []).append((event["t"], val, event["source"]))
    out = {}
    for name, series in points.items():
        series.sort(reverse=True)
        series = [x for x in series if x[2] == series[0][2]]

        life = (
            600
            if name in BOOK
            or name
            in {
                "oi",
                "last",
                "funding",
                "mark",
                "bids",
                "asks",
                "bid",
                "ask",
                "spread_bps",
                "futures_cvd",
                "long_short",
            }
            else 86400
        )
        if t - series[0][0] > life:
            continue
        out[name] = series[0][1]
        if len(series) > 1:
            out[name + "_delta"] = series[0][1] - series[1][1]
            if series[1][1]:
                out[name + "_change"] = out[name + "_delta"] / abs(series[1][1])
        if len(series) >= 3:
            out[name + "_accel"] = series[0][1] - 2 * series[1][1] + series[2][1]
            out[name + "_rank"] = sum(x[1] <= series[0][1] for x in series) / len(series)
    return out


def enrich(f, meta, t):
    if meta.get("listed"):
        f["age"] = (t - meta["listed"]) / 86400
    for k, a, b in [
        ("turnover", "volume24", "cap"),
        ("valuation", "fdv", "cap"),
        ("float", "circulating", "supply"),
        ("basis", "mark", "price"),
        ("demand", "spot_cvd", "futures_cvd"),
    ]:
        if f.get(b, 0) > 0 and a in f:
            f[k] = f[a] / f[b] - (1 if k == "basis" else 0)
    if f.get("bids", 0) + f.get("asks", 0) > 0 and "bids" in f and "asks" in f:
        depth = f["bids"] + f["asks"]
        f.update(
            depth=depth,
            imbalance=(f["bids"] - f["asks"]) / depth,
            impact=1000 / depth,
            concentration=max(f.get("bids_max", 0), f.get("asks_max", 0)) / depth,
        )
        if "volume24" in f:
            f["liquidity_ratio"] = f["volume24"] / depth
    if "whale_net" in f and "cmf" in f and "spot_cvd" in f:
        f["smart"] = float(f["whale_net"] > 0 and f["cmf"] > 0 and f["spot_cvd"] > 0)
    if "oi_change" in f:
        f["oi_divergence"] = f["oi_change"] - f["ret"]
    if "funding_delta" in f:
        f["funding_divergence"] = f["funding_delta"] - f["ret"]
    if "liquidated_long" in f and "liquidated_short" in f:
        f["liquidation_imbalance"] = f["liquidated_short"] - f["liquidated_long"]
    if "valuation" in f and "unlock" in f:
        f["diluted"] = f["valuation"] * (1 + f["unlock"])
    return f


def sectors(sym):
    return [k for k, v in F["sectors"].items() if sym in v] or ["Other"]


def cross_section(features):
    groups: dict = {}
    for sym, f in features.items():
        for name in sectors(sym):
            groups.setdefault(name, []).append(sym)
    key = "ret_24h"
    valid = {s: f[key] for s, f in features.items() if key in f}
    btc = valid.get("BTCUSDT")
    table = {}
    for name, syms in groups.items():
        ordered = sorted([s for s in syms if s in valid], key=lambda s: valid[s])
        if not ordered:
            continue

        def avg(k):
            vals = [features[s][k] for s in ordered if k in features[s]]
            return float(np.mean(vals)) if vals else None

        change = avg(key)
        table[name] = dict(
            returns=change,
            breadth=sum(valid[s] > 0 for s in ordered) / len(ordered),
            volume_growth=avg("volume_growth"),
            acceleration=avg("momentum_accel"),
            relative=change - btc if btc is not None else None,
            leader=ordered[-1],
            laggard=ordered[0],
            samples=len(ordered),
        )
    for sym, value in valid.items():
        f = features[sym]
        f["rank"] = sum(x <= value for x in valid.values()) / len(valid)
        for ref, name in [("BTCUSDT", "rs_btc"), ("ETHUSDT", "rs_eth")]:
            if ref in valid:
                f[name] = value - valid[ref]
        sectors_for_asset = [table[k] for k in sectors(sym) if k in table and k != "Other"]
        if sectors_for_asset:
            f["sector"] = float(np.mean([s["returns"] for s in sectors_for_asset]))
            f["rs_sector"] = value - f["sector"]
    ref = features.get("BTCUSDT", {})
    regime = []
    breadth = [f["above_ma"] > 0 for f in features.values() if "above_ma" in f]
    if breadth:
        share = sum(breadth) / len(breadth)
        if share > 0.7:
            regime.append("Risk On")
        if share < 0.3:
            regime.append("Risk Off")
    if btc is not None and len(valid) >= 5 and sum(x > btc for x in valid.values()) / len(valid) >= 0.75:
        regime.append("Altcoin Season")
    if "alignment" in ref:
        a = ref["alignment"]
        regime.append(
            "Strong Bull"
            if a > 0.04
            else "Bull"
            if a > 0.01
            else "Strong Bear"
            if a < -0.04
            else "Bear"
            if a < -0.01
            else "Sideways"
        )
    if ref.get("vol_rank", 0) > 0.8:
        regime.append("High Volatility")
    if ref.get("vol_rank", 1) < 0.2:
        regime.append("Low Volatility")
    if ref.get("dominance_delta", 0) > 0:
        regime.append("BTC Dominance Expansion")
    if ref.get("stablecoins_change", 0) < -0.02 or ref.get("spread_bps", 0) > 30:
        regime.append("Liquidity Stress")
    return table, regime or ["Unknown"]


def catalog(tf, t):
    """Executable formulas are the source of truth for metadata."""
    import ast
    import inspect

    source = inspect.getsource(technical)
    nodes = ast.walk(ast.parse(source))
    formulas = {
        kw.arg: ast.unparse(kw.value)
        for n in nodes
        if isinstance(n, ast.Call) and ast.unparse(n.func) in ("dict", "out.update")
        for kw in n.keywords
        if kw.arg
    }
    formulas.update(
        {f"ret_{h}h": f"close / close(t-{h}h) - 1" for h in [1, 4, 24, 72, 168, 336, 720, 1440, 2160]}
    )
    formulas.update(
        rs_btc="ret_24h - BTC.ret_24h",
        rs_eth="ret_24h - ETH.ret_24h",
        rs_sector="ret_24h - sector",
        turnover="volume24 / cap",
        valuation="fdv / cap",
        imbalance="(bids-asks)/(bids+asks)",
        volume24="sum(quote,24h)",
        volume_growth="volume24 / previous_volume24 - 1",
        rank="empirical CDF of ret_24h",
    )
    return [
        dict(
            name=k,
            description=k.replace("_", " "),
            formula=v,
            required_data="closed OHLCV or as-of context in formula",
            lookback=F["lookback"],
            timeframe=tf,
            available_at=t,
            version=2,
            missing="omit",
        )
        for k, v in sorted(formulas.items())
    ]


def calculate(db, frames, tf, t):
    values = {}
    for sym, data in frames.items():
        bars = data["bars"]
        if data["quality"] != "ok":
            continue
        f = clean(technical(bars, tf).iloc[-1])
        f.update(context(db, sym, t))
        for hr in [1, 24, 168]:
            if f"ret_{hr}h" not in f:
                ref = db.bars(sym, "1h", t - hr * 3600, 1, bars[-1]["provider"])
                if ref and t - hr * 3600 - ref[-1]["t"] < 3600:
                    f[f"ret_{hr}h"] = f["price"] / ref[-1]["c"] - 1
        values[sym] = enrich(f, data["meta"], t)
    table, regime = cross_section(values)
    return values, table, regime
