"""Numerical agents receive typed facts only. No external text can call tools."""

from typing import Literal
from pydantic import Field
from .store import Schema, CFG

from .detectors import heuristic


class Report(Schema):
    agent_name: str
    symbol: str
    timestamp: int
    data_as_of: int
    signal: Literal["positive", "negative", "neutral", "missing"]
    score: float | None = Field(default=None, ge=-1, le=1)
    evidence_quality: Literal["verified", "derived", "estimate", "hypothesis", "opinion", "missing"]
    supporting_evidence: dict[str, float]
    missing_data: list[str]
    source_references: list[str]
    bullish_factors: list[str]
    bearish_factors: list[str]
    risk_factors: list[str]
    invalidation_conditions: list[str]
    recheck_conditions: list[str]
    model_version: str


# Sign and scale per factor. The critic flags conflicts but never adds a second vote.
ROLES: dict[str, dict[str, float]] = {
    "market_data": {"spread_bps": -30},
    "scanner": {"rank": 1},
    "early_momentum": {"momentum_accel": 0.03},
    "volume_anomaly": {"volume_z": 3},
    "technical": {"alignment": 0.04, "breakout": 0.03},
    "smart_money": {"smart": 1, "whale_net": 1e6},
    "regime": {"above_ma": 0.1},
    "sector_rotation": {"sector": 0.05},
    "derivatives": {"oi_change": 0.15, "funding": -0.001},
    "order_flow": {"aggression": 0.4, "imbalance": 0.5},
    "fundamental": {"revenue_change": 0.25, "tvl_change": 0.15},
    "tokenomics": {"unlock": -0.03},
    "catalyst": {"catalyst": 1},
    "news": {"news": 1},
    "social": {"sentiment": 1},
    "manipulation": {"concentration": -0.8},
    "multibagger": {"turnover": 0.25, "holders_change": 0.1},
    "quantitative": {"rs_btc": 0.05},
    "backtesting": {"oos_mean": 0.03},
    "risk": {"atr_pct": -0.15},
    "portfolio": {"expected_return": 0.05},
    "missed": {"missed_rate": -1},
    "model_evaluation": {"uncertainty": -1},
    "critic": {"funding_divergence": 0.05, "cvd_divergence": -1000},
}


def analyze(sym, t, asof, f, versions):
    reports = []
    for role, rules in ROLES.items():
        facts = {k: f[k] for k in rules if k in f}
        scaled = {k: max(-1.0, min(1.0, v / rules[k])) for k, v in facts.items()}
        score = sum(scaled.values()) / len(scaled) if scaled else None
        signal: Literal["positive", "negative", "neutral", "missing"] = (
            "missing"
            if score is None
            else "positive"
            if score > 0.2
            else "negative"
            if score < -0.2
            else "neutral"
        )
        reports.append(
            Report(
                agent_name=role,
                symbol=sym,
                timestamp=t,
                data_as_of=asof or t,
                signal=signal,
                score=score,
                evidence_quality="missing"
                if not facts
                else "estimate"
                if role in ("portfolio", "model_evaluation")
                else "derived",
                supporting_evidence=facts,
                missing_data=sorted(set(rules) - set(facts)),
                source_references=[f"{sym}/{t}/{k}" for k in facts],
                bullish_factors=[k for k, v in scaled.items() if v > 0.2],
                bearish_factors=[k for k, v in scaled.items() if v < -0.2],
                risk_factors=[k for k, v in scaled.items() if v < -0.5],
                invalidation_conditions=["stale", "regime_change"],
                recheck_conditions=list(rules),
                model_version=versions,
            ).model_dump(exclude_defaults=True)
        )
    votes = {x["agent_name"]: x["signal"] for x in reports if x["signal"] in ("positive", "negative")}
    return reports, votes if len(set(votes.values())) > 1 else {}


def fuse(f, predictions):
    raw = heuristic(f)
    up = predictions.get("up10", {}).get("value")
    down = predictions.get("down10", {}).get("value")
    model = 0.0
    if up is not None:
        model += 25 * up
    if down is not None:
        model -= 25 * down
    if "expected_return" in predictions:
        model += min(10, max(-10, 100 * predictions["expected_return"]["value"]))
    if "drawdown" in predictions:
        model -= min(15, abs(100 * predictions["drawdown"]["value"]))
    confidence = max((x["uncertainty"] for x in predictions.values()), default=0)
    penalties = (
        min(15, f.get("spread_bps", 20) / 3) + 10 * confidence + 5 * float(f.get("concentration", 0) > 0.7)
    )
    return round(min(100, max(0, raw + model - penalties)), 4)


def lifecycle(previous, state, t):
    config = CFG["strategies"]
    changed = []
    if previous:
        old = previous["features"]
        for key, level in [
            ("rvol", 1),
            ("breakout", 0.01),
            ("support", 0.01),
            ("spot_cvd", 1),
            ("oi_change", 0.1),
            ("funding", 0.0005),
            ("whale_net", 10000),
            ("sector", 0.02),
            ("catalyst", 0.5),
            ("unlock", 0.01),
            ("spread_bps", 10),
            ("depth", 50000),
        ]:
            new = state["features"].get(key)
            if new is not None and (
                key not in old or abs(old[key] - new) >= level or (new > 0) != (old[key] > 0)
            ):
                changed.append(key)
        if previous["regime"] != state["regime"]:
            changed.append("regime")
        if abs(previous["probabilities"].get("up10", 0) - state["probabilities"].get("up10", 0)) >= 0.1:
            changed.append("probability")
        if previous["quality"] != state["quality"]:
            changed.append("quality")
    score = state["opportunity_score"]
    stage = "DISCOVERED"
    for field, name in [("watch", "WATCHLIST"), ("early", "EARLY_SIGNAL"), ("confirm", "CONFIRMED")]:
        margin = config["hysteresis"] if previous and previous.get("stage") == name else 0
        if score >= config[field] - margin:
            stage = name
    if not state["features"]:
        stage = "INVALIDATED"
    elif stage == "DISCOVERED" and state["signals"]:
        stage = "WATCHLIST"
    reopened = bool(previous and previous["verdict"] == "REJECT" and t >= previous["next_review"] and changed)
    return stage, changed, reopened
