"""Each detector only consumes available features. Scores are not probabilities."""

from .store import CFG
from operator import gt, lt

F = CFG["features"]
S = CFG["strategies"]


class MultiBaggerScanner:
    def evaluate(self, f):
        m = S["multibagger"]
        criteria = {
            "cap": (m["min_cap"], m["max_cap"]),
            "volume24": (m["min_turnover"], None),
            "turnover": (m["min_ratio"], None),
            "valuation": (0, m["max_fdv"]),
            "age": (m["min_age"], m["max_age"]),
            "base_days": (m["min_base"], m["max_base"]),
            "holders_change": (0, None),
            "rs_btc": (0, None),
            "sector": (0, None),
            "smart": (0, None),
            "unlock": (0, F["max_unlock"]),
            "depth": (100000, None),
        }
        tests = {
            k: (None if k not in f else (f[k] >= a and (b is None or f[k] <= b)))
            for k, (a, b) in criteria.items()
        }
        return {
            "tests": tests,
            "candidate": all(tests.values()),
            "evidence": "insufficient evidence",
            "targets": ["x2", "x5", "x10"],
        }


def detect(f):
    rules = {
        "early_momentum": [("rs_btc", gt, 0), ("momentum_accel", gt, 0), ("ret", lt, F["quiet"])],
        "unusual_volume": [("rvol", gt, F["rvol"])],
        "accumulation": [
            ("cmf", gt, 0.1),
            ("spot_cvd", gt, 0),
            ("ret", lt, F["quiet"]),
            ("ret", gt, -F["quiet"]),
        ],
        "compression": [("vol_rank", lt, F["squeeze"]), ("keltner", gt, 0)],
        "breakout": [("breakout", gt, 0), ("rvol", gt, 1.5)],
        "retest": [("retest", gt, 0)],
        "smart_money": [("smart", gt, 0), ("whale_net", gt, 0)],
        "short_squeeze": [
            ("funding", lt, 0),
            ("oi_change", gt, F["oi_change"]),
            ("spot_cvd", gt, 0),
            ("ret", gt, 0),
        ],
        "long_squeeze": [
            ("funding", gt, F["extreme_funding"]),
            ("oi_change", gt, F["oi_change"]),
            ("ret", lt, 0),
        ],
        "sector_rotation": [("sector", gt, 0.02), ("rs_sector", gt, 0)],
        "sector_laggard": [("sector", gt, 0.02), ("rs_sector", lt, 0)],
        "new_listing": [("age", lt, 30), ("age", gt, 0)],
        "catalyst": [("catalyst", gt, 0)],
        "high_growth": [("turnover", gt, 0.1), ("rs_btc", gt, 0), ("volume24", gt, 1000000)],
        "reversal": [("rsi", lt, 35), ("ret", gt, 0)],
        "manipulation": [("rvol", gt, 5), ("spread_bps", gt, CFG["risk"]["spread_bps"])],
    }
    return {
        name: {
            "hit": all(k in f and op(f[k], v) for k, op, v in tests),
            "missing": [k for k, _, _ in tests if k not in f],
            "evidence": [f"{k}={f[k]:.6g} {op.__name__} {v}" for k, op, v in tests if k in f],
        }
        for name, tests in rules.items()
    }


def heuristic(f):
    inputs = {
        "relative": ("rs_btc", 0.05),
        "volume": ("rvol", F["rvol"]),
        "smart": ("smart", 1),
        "structure": ("alignment", 0.03),
        "flow": ("aggression", 0.3),
        "derivatives": ("oi_change", 0.15),
        "sector": ("sector", 0.05),
        "catalyst": ("catalyst", 1),
        "fundamental": ("revenue_change", 0.2),
        "sentiment": ("sentiment", 1),
    }
    return round(
        sum(
            S["weights"][k] * max(0, min(1, f[col] / scale)) for k, (col, scale) in inputs.items() if col in f
        ),
        5,
    )
