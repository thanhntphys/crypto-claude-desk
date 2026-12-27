"""Independent, fail-closed spot admission and portfolio accounting."""

import json
import math
import numpy as np
from .store import CFG, TF, safe_mode
from .evaluation import one_way, B
from .legacy import POLICIES

R = CFG["risk"]
P = POLICIES["spot"]


def active(db):
    return [
        json.loads(x[0])
        for x in db.db.execute("SELECT data FROM positions WHERE state IN ('ACTIVE','PENDING')")
    ]


def portfolio(db, t):
    positions = active(db)
    initial = db.control("capital", R["initial"])
    pnl = [
        (x[0], x[1])
        for x in db.db.execute(
            "SELECT t,json_extract(data,'$.pnl') FROM journal WHERE topic='fill' AND t<=? ORDER BY t", (t,)
        )
    ]
    equity = float(initial["spot"])
    peak = equity
    daily = 0.0
    streak = 0
    for when, amount in pnl:
        equity += amount
        peak = max(equity, peak)
        if when >= t - 86400:
            daily += amount
        streak = streak + 1 if amount < 0 else 0
    unrealized = 0.0
    stale = []
    for p in positions:
        if p["state"] == "PENDING":
            continue
        bars = db.bars(p["symbol"], "1m", t, 1)
        if not bars or t - bars[-1]["t"] > 180 or t - p["cursor"] > 300:
            stale.append(p["symbol"])
        elif bars:
            unrealized += p["qty"] * bars[-1]["c"] - p["basis"]
    allocated = sum(p["basis"] for p in positions)
    return dict(
        capital=initial,
        realized=equity - initial["spot"],
        unrealized=unrealized,
        equity=equity + unrealized,
        cash=equity - allocated,
        allocated=allocated,
        risk=sum(p["risk"] for p in positions),
        open=len(positions),
        drawdown=max(0, 1 - (equity + unrealized) / peak),
        daily=daily + unrealized,
        loss_streak=streak,
        stress_loss=allocated * 0.2,
        stale=stale,
        enabled=db.control("paper", False),
        kill=R["kill_switch"] or db.control("kill", False),
    )


def correlated(db, sym, other, tf, t):
    if sym == other:
        return True

    def returns(s):
        a = db.bars(s, tf, t, 61)
        return {b["t"]: b["c"] / p["c"] - 1 for p, b in zip(a, a[1:])}

    a, b = returns(sym), returns(other)
    common = sorted(set(a) & set(b))
    if len(common) < 30:
        return True
    x, y = [a[i] for i in common], [b[i] for i in common]
    if not np.std(x) or not np.std(y):
        return True
    return abs(np.corrcoef(x, y)[0, 1]) >= R["correlation"]


def veto(db, sym, state, t, book, meta, exclude=None):
    safe_mode()
    f = state["features"]
    reasons = []
    eq = book["equity"]
    if book["kill"]:
        reasons.append("kill_switch")
    if state["quality"] != "ok" or book["stale"]:
        reasons.append("data_quality")
    if not state["as_of"] or t - state["as_of"] >= TF[state["tf"]] + CFG["scanner"]["max_delay"]:
        reasons.append("stale")
    if (
        not meta.get("tick")
        or not meta.get("step")
        or meta.get("status") != "TRADING"
        or not meta.get("spot")
    ):
        reasons.append("market_unavailable")
    if state["exchange"] != "binance":
        reasons.append("venue")
    if (
        "manipulation" in state["signals"]
        or abs(f.get("ret", 0)) > R["max_move"]
        or "Liquidity Stress" in state["regime"]
    ):
        reasons.append("abnormal")
    if abs(f.get("funding", 0)) > R["max_funding"] or f.get("unlock", 0) > CFG["features"]["max_unlock"]:
        reasons.append("funding_or_unlock")
    if (
        f.get("volume24", 0) < CFG["scanner"]["min_quote_volume"]
        or not 0 <= f.get("spread_bps", 1e9) <= R["spread_bps"]
        or f.get("depth", 0) <= 0
    ):
        reasons.append("liquidity")
    if (
        eq <= 0
        or book["daily"] <= -eq * R["daily_loss"]
        or book["drawdown"] >= R["drawdown"]
        or book["loss_streak"] >= R["loss_streak"]
    ):
        reasons.append("circuit_breaker")
    if any(e["status"] != "ok" for e in db.rows("health", t, "api.binance.com", 1, since=t - 300)):
        reasons.append("exchange_failure")
    if not f or reasons:
        return reasons, None
    positions = [p for p in active(db) if p["id"] != exclude]
    if any(p["symbol"] == sym for p in positions):
        reasons.append("duplicate")
    correlated_value = sum(p["basis"] for p in positions if correlated(db, sym, p["symbol"], state["tf"], t))
    gross = sum(p["basis"] for p in positions)
    available = min(
        eq * P.per_position,
        eq * P.allocation - gross,
        eq * R["max_correlated"] - correlated_value,
        eq * R["trade_risk"] / B["stop"],
        f["depth"] * 0.01,
        f["volume24"] * B["participation"],
        R["max_notional"] - gross,
    )
    entry = f["price"]
    worst_loss = B["stop"] + 2 * one_way(available, f["depth"], spread=f["spread_bps"])
    available = min(available, eq * R["trade_risk"] / worst_loss)
    amount = math.floor(available / entry / meta["step"]) * meta["step"] * entry
    loss = B["stop"] + 2 * one_way(amount, f["depth"], spread=f["spread_bps"])
    gain = B["target"] - (2 + B["target"]) * one_way(amount, f["depth"], spread=f["spread_bps"])
    if not P.min_stop <= B["stop"] <= P.max_stop or gain < P.min_rr * loss:
        reasons.append("rr")
    if (
        len(positions) >= P.positions
        or amount < max(B["min_order"], meta.get("min_order", 0))
        or amount * loss > eq * R["trade_risk"] * (1 + 1e-10)
        or sum(p["risk"] for p in positions) + amount * loss > eq * min(0.05, R["max_risk"])
        or (gross + amount) * 0.2 > eq * R["max_stress_loss"]
    ):
        reasons.append("portfolio_limit")
    if reasons:
        return reasons, None
    return [], dict(
        amount=amount,
        risk=amount * loss,
        entry=entry,
        stop=entry * (1 - B["stop"]),
        target=entry * (1 + B["target"]),
        rr=gain / loss,
    )


def approve(state):
    p = state["probabilities"]
    if state["stage"] != "CONFIRMED":
        return ["confirmation"]
    if (
        not {"up10", "down10", "expected_return"} <= state["predictions"].keys()
        or not {"up10", "down10"} <= p.keys()
        or state.get("expected_return") is None
    ):
        return ["missing_model"]
    if any(not 0 <= v <= 1 for v in p.values()) or not math.isfinite(state["expected_return"]):
        return ["invalid_forecast"]
    if any(x["missing"] or x["uncertainty"] > 0.2 for x in state["predictions"].values()):
        return ["model_quality"]
    if p["up10"] < CFG["strategies"]["probability"] or p["down10"] >= 0.5 or state["expected_return"] <= 0:
        return ["edge"]
    return []
