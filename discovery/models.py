"""Time-split learning. Store portable coefficients, never unpickle uploaded models."""

from functools import partial

import inspect
import numpy as np
import pandas as pd
from sklearn import metrics
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.ensemble import RandomForestClassifier, IsolationForest
from sklearn.isotonic import IsotonicRegression
from sklearn.preprocessing import StandardScaler
from .features import technical, sectors
from .store import CFG, TF, now, digest
from .evaluation import one_way, splits, bootstrap

M = CFG["models"]
COLS = [
    "ret",
    "roc",
    "above_ma",
    "rvol",
    "volume_z",
    "cmf",
    "bb_width",
    "volatility",
    "breakout",
    "aggression",
    "compression",
    "vwap_dev",
    "expansion",
]
REGRESSION = {"mfe", "mae", "expected_return", "time_to_target", "drawdown"}
TARGETS = {
    **M["targets"],
    **{k: [168, None] for k in REGRESSION | {"false_breakout", "stop_first", "tp_first", "profitable"}},
}


def dataset(db, tf, target, cohort=False, until=None):
    """Labels use the next through nth completed bars. All rows at a timestamp stay together."""
    hours, threshold = TARGETS[target]
    width = TF[tf]
    if hours * 3600 % width:
        raise ValueError("Choose finer bars for target")
    n = hours * 3600 // width
    pieces = []
    for item in db.coverage():
        if item["tf"] != tf or item["provider"] != "binance":
            continue
        sym = item["symbol"]
        rows = db.bars(sym, tf, until or now(), -1)
        if len(rows) < n + 60:
            continue
        x = pd.DataFrame(rows)
        f = technical(rows, tf)
        valid = (x.t.shift(-n) - x.t.shift(49) == (n + 49) * width) & (x.available <= x.t).rolling(
            50
        ).min().eq(1)
        if not cohort:
            listing = list(db.rows("universe", until, sym, -1, tag="binance"))[::-1]
            if not listing:
                continue
            member = np.zeros(len(x), bool)
            for rec in listing:
                member[x.t >= max(rec["t"], rec["available_at"])] = rec["status"] == "TRADING"
            valid &= member
        hi = x.h.rolling(n).max().shift(-n) / x.c - 1
        lo = x.l.rolling(n).min().shift(-n) / x.c - 1
        if threshold is not None:
            y = (hi >= threshold if threshold > 0 else lo <= threshold).astype(float)
        elif target in ("mfe", "mae"):
            y = hi if target == "mfe" else lo
        elif target == "false_breakout":
            valid &= f.breakout.gt(0)
            y = (x.c.shift(-n) < x.c / (1 + f.breakout)).astype(float)
        else:
            y = pd.Series(np.nan, index=x.index)
            prices = x.c.to_numpy()
            highs, lows, opens = x.h.to_numpy(), x.l.to_numpy(), x.o.to_numpy()
            from .evaluation import label

            for i in np.flatnonzero(valid):
                if target == "drawdown":
                    peak = np.maximum.accumulate(np.r_[prices[i], highs[i + 1 : i + n + 1]])[1:]
                    y.iloc[i] = min(lows[i + 1 : i + n + 1] / peak - 1)
                    continue
                if target in ("expected_return", "profitable"):
                    move = prices[i + n] / opens[i + 1] - 1
                    net = move - one_way(100, rows[i]["q"] or 0) * (2 + move)
                    y.iloc[i] = net if target == "expected_return" else float(net > 0)
                    continue
                outcome = label(rows[i + 1 : i + n + 1], prices[i], tf, int(x.t.iloc[i]), hours)
                if target == "time_to_target":
                    y.iloc[i] = (outcome["time_target"] or np.nan) / 3600
                else:
                    y.iloc[i] = float(outcome["label"] == ("WIN" if target == "tp_first" else "LOSS"))
        frame = f.reindex(columns=COLS).copy()
        frame["y"] = y
        frame["t"] = x.t
        frame["end"] = x.t.shift(-n)
        frame["symbol"] = sym
        frame["sector"] = sectors(sym)[0]
        frame["liquidity"] = np.where(x.q >= 1e6, "liquid", "thin")
        frame["regime"] = np.where(f.above_ma >= 0, "above_ma", "below_ma")
        frame["baseline"] = f.roc
        pieces.append(frame.loc[valid & y.notna()])
    if not pieces:
        return pd.DataFrame()
    return pd.concat(pieces).sort_values(["t", "symbol"]).reset_index(drop=True)


def ranking(y, p, ts):
    values = []
    for t in np.unique(ts):
        idx = np.flatnonzero(ts == t)
        if len(idx) < 2:
            continue
        dec = y[idx[np.argsort(-p[idx], kind="stable")]]
        w = 1 / np.log2(2 + np.arange(len(dec)))
        ideal = np.sort(dec)[::-1] @ w
        values.append(
            [
                *[dec[:k].mean() if len(dec) >= k else np.nan for k in (5, 10, 20)],
                dec[:50].sum() / max(1, dec.sum()),
                (dec @ w) / ideal if ideal else 0,
            ]
        )
    if not values:
        return {}
    return {
        k: float(np.nanmean(v)) if np.isfinite(v).any() else None
        for k, v in zip(("precision5", "precision10", "precision20", "recall50", "ndcg"), np.array(values).T)
    }


def metrics_for(y, p, ts):
    pred = p >= 0.5
    y = y.astype(int)
    base = float(y.mean())
    bins = []
    for i in range(10):
        mask = np.minimum((p * 10).astype(int), 9) == i
        if mask.any():
            bins.append(dict(n=int(mask.sum()), expected=p[mask].mean(), actual=y[mask].mean()))
    precision = metrics.precision_score(y, pred, zero_division=0)
    recall = metrics.recall_score(y, pred, zero_division=0)
    errors = pd.DataFrame(dict(t=ts, error=(p - y) ** 2)).groupby("t").mean().error
    ci = bootstrap(errors.to_numpy(), block=7)
    return dict(
        n=len(y),
        positive=int(y.sum()),
        base=base,
        precision=precision,
        recall=recall,
        f1=metrics.f1_score(y, pred, zero_division=0),
        f2=metrics.fbeta_score(y, pred, beta=2, zero_division=0),
        pr_auc=metrics.average_precision_score(y, p) if base else None,
        roc_auc=metrics.roc_auc_score(y, p) if 0 < base < 1 else None,
        brier=metrics.brier_score_loss(y, p),
        brier_ci=ci["mean_range"] if ci else None,
        log_loss=metrics.log_loss(y, p, labels=[0, 1]),
        reliability=bins,
        ece=sum(x["n"] * abs(x["expected"] - x["actual"]) for x in bins) / len(y),
        lift=precision / base if base else None,
        fnr=1 - recall if base else None,
        fpr=float(pred[y == 0].mean()) if base < 1 else None,
        **ranking(y, p, ts),
    )


def partitions(df):
    days = np.unique(df.t)
    hold = days[int(len(days) * 0.90)]
    test = days[int(len(days) * 0.75)]
    cal = days[int(len(days) * 0.60)]
    end = df.end + M["embargo_hours"] * 3600
    return [
        df[end < cal],
        df[(df.t >= cal) & (end < test)],
        df[(df.t >= test) & (end < hold)],
        df[df.t >= hold],
    ]


def logistic(strength):
    kwargs = (
        {"alpha": 1 / strength}
        if "alpha" in inspect.signature(LogisticRegression).parameters
        else {"C": strength}
    )
    return LogisticRegression(max_iter=500, class_weight="balanced", **kwargs)


def fit(df, target, tf):
    if len(df) < M["min_test"] * 3:
        return {"status": "insufficient evidence", "samples": len(df)}
    train, cal, test, hold = partitions(df)
    base = dict(samples=[len(x) for x in (train, cal, test, hold)], status="insufficient evidence")
    if min(len(train), len(cal), len(test)) < M["min_test"]:
        return base
    reg = target in REGRESSION
    if not reg:
        for part in (train, cal, test):
            if part.y.nunique() != 2 or part.y.value_counts().min() < M["min_class"]:
                return base
            if target in ("x2", "x5", "x10"):
                independent = part.assign(block=part.t // (TARGETS[target][0] * 3600)).drop_duplicates(
                    ["symbol", "block"]
                )
                if independent.y.sum() < M["min_extreme"]:
                    return base
    cols = [k for k in COLS if train[k].count() >= len(train) * 0.75 and train[k].std() > 1e-10]
    if not cols:
        return base
    med = train[cols].median()
    scale = StandardScaler().fit(train[cols].fillna(med))
    X, C, T = [scale.transform(d[cols].fillna(med)) for d in (train, cal, test)]
    y = train.y.to_numpy()
    card = dict(
        status="challenger",
        target=target,
        tf=tf,
        samples=base["samples"],
        columns=cols,
        median=med.tolist(),
        mean=scale.mean_.tolist(),
        std=scale.scale_.tolist(),
        train_end=int(train.end.max()),
        test_start=int(test.t.min()),
        test_end=int(test.end.max()),
        holdout_from=int(hold.t.min()),
        baseline_mean=float(y.mean()),
    )
    yt = test.y.to_numpy()
    if reg:
        model = Ridge(alpha=10).fit(X, y)
        pred = model.predict(T)
        card.update(
            coef=model.coef_.tolist(),
            intercept=float(model.intercept_),
            metrics={
                "mae": float(np.abs(pred - yt).mean()),
                "baseline_mae": float(np.abs(y.mean() - yt).mean()),
            },
        )
        return card
    scores: dict = {}
    # Tune on purged chronological folds, fitting each transform on that fold only.
    for strength in (0.1, 1.0, 10.0):
        losses = []
        for a, b in splits(train.t, train.end, embargo=M["embargo_hours"] * 3600):
            if not len(a) or len(set(y[a])) < 2:
                continue
            original = train.iloc[a][COLS]
            available = [
                k for k in COLS if original[k].count() >= 0.75 * len(a) and original[k].std() > 1e-10
            ]
            if not available:
                continue
            m = original[available].median()
            std = StandardScaler().fit(original[available].fillna(m))
            lr = logistic(strength).fit(std.transform(original[available].fillna(m)), y[a])
            raw = lr.predict_proba(std.transform(train.iloc[b][available].fillna(m)))[:, 1]
            losses.append(float(np.mean((raw - y[b]) ** 2)))
        if losses:
            scores[str(strength)] = float(np.mean(losses))
    if not scores:
        return base
    best = float(min(scores, key=lambda k: scores[k]))
    lr = logistic(best).fit(X, y)
    cz = lr.decision_function(C).reshape(-1, 1)
    tz = lr.decision_function(T).reshape(-1, 1)
    platt = LogisticRegression().fit(cz, cal.y)
    iso = IsotonicRegression(out_of_bounds="clip").fit(cz.ravel(), cal.y)
    p = platt.predict_proba(tz)[:, 1]
    ts = test.t.to_numpy()
    # Platt is prespecified. Comparing a challenger never changes the published model.
    predictions = {
        "logistic_platt": p,
        "isotonic": iso.predict(tz.ravel()),
        "constant": np.full(len(T), y.mean()),
    }
    options = {
        "forest": lambda: RandomForestClassifier(
            n_estimators=60, min_samples_leaf=12, random_state=M["seed"], n_jobs=1
        )
    }
    for name in M["estimators"]:
        if name in ("lightgbm", "xgboost", "catboost"):
            import importlib

            cls = {
                "lightgbm": "LGBMClassifier",
                "xgboost": "XGBClassifier",
                "catboost": "CatBoostClassifier",
            }[name]
            try:
                ctor = getattr(importlib.import_module(name), cls)
                options[name] = partial(ctor, n_estimators=60, random_state=M["seed"], verbose=False)
            except (ImportError, OSError):
                card.setdefault("unavailable", []).append(name)
    for name, ctor in options.items():
        if name not in M["estimators"]:
            continue
        other = ctor().fit(X, y)
        z = other.predict_proba(C)[:, 1, None]
        predictions[name] = (
            LogisticRegression().fit(z, cal.y).predict_proba(other.predict_proba(T)[:, 1, None])[:, 1]
        )
    if "forest" in predictions:
        predictions["ensemble"] = (p + predictions["forest"]) / 2
    isolation = IsolationForest(n_estimators=50, random_state=M["seed"]).fit(X)
    rank = Ridge(alpha=1).fit(X, train.groupby("t").y.rank(pct=True))
    rolling = []
    for a, b in splits(train.t, train.end, rolling=365 * 86400, embargo=M["embargo_hours"] * 3600):
        if len(a) < 30 or len(set(y[a])) < 2:
            continue
        source = train.iloc[a][COLS]
        keep = [k for k in COLS if source[k].count() >= len(a) * 0.75 and source[k].std() > 1e-10]
        if not keep:
            continue
        middle = source[keep].median()
        norm = StandardScaler().fit(source[keep].fillna(middle))
        trial = logistic(1.0).fit(norm.transform(source[keep].fillna(middle)), y[a])
        est = trial.predict_proba(norm.transform(train.iloc[b][keep].fillna(middle)))[:, 1]
        rolling.append(dict(n=len(b), brier=float(np.mean((est - y[b]) ** 2))))
    card.update(
        rolling=rolling,
        cv_brier=scores,
        coef=lr.coef_[0].tolist(),
        intercept=float(lr.intercept_[0]),
        platt=[float(platt.coef_[0, 0]), float(platt.intercept_[0])],
        importance=dict(zip(cols, abs(lr.coef_[0]).tolist())),
        metrics=metrics_for(yt, p, ts),
        peers={k: metrics_for(yt, v, ts) for k, v in predictions.items() if k != "logistic_platt"},
        ranker=ranking(yt, rank.predict(T), ts),
        momentum=ranking(yt, test.baseline.to_numpy(), ts),
        anomaly_fraction=float(np.mean(isolation.predict(T) < 0)),
        slices={},
    )
    for col in ["sector", "regime", "liquidity"]:
        for key, idx in test.groupby(col).indices.items():
            card["slices"][col + ":" + str(key)] = {
                "n": len(idx),
                "brier": float(np.mean((yt[idx] - p[idx]) ** 2)),
            }
    return card


def train_model(db, target="up10", tf="1d", cohort=False):
    t = now()
    meta = dict(
        target=target,
        tf=tf,
        cohort=cohort,
        config=digest(CFG),
        synthetic=db.control("synthetic", False),
        feature_version=2,
    )
    try:
        df = dataset(db, tf, target, cohort, t)
        card = {**meta, **fit(df, target, tf)}
        card["sample_id"] = digest(pd.util.hash_pandas_object(df).astype(str).tolist())
    except Exception as exc:
        db.put(
            "training", "GLOBAL", t, {**meta, "status": "failed", "error": type(exc).__name__}, digest(meta)
        )
        db.db.commit()
        raise
    card["version"] = digest(card)
    db.put("model", "GLOBAL", t, card, card["version"])
    db.db.commit()
    return card


def infer(card, features):
    cols = card["columns"]
    row = np.array([features.get(k, m) for k, m in zip(cols, card["median"])])
    z = (row - card["mean"]) / card["std"]
    contributions = z * card["coef"]
    score = float(contributions.sum() + card["intercept"])
    if "platt" in card:
        a, b = card["platt"]
        score = float(1 / (1 + np.exp(-np.clip(a * score + b, -50, 50))))
        contributions *= a
    effects = sorted(zip(cols, contributions.tolist()), key=lambda kv: abs(kv[1]), reverse=True)
    return dict(
        value=score,
        version=card["version"],
        effects=dict(effects[:5]),
        missing=[k for k in cols if k not in features],
        uncertainty=float(np.mean(np.abs(z) > 3)),
        kind="probability" if "platt" in card else "estimate",
    )


def promote(db, version, review):
    """Manual local approval only, with version-specific evidence and no cohort shortcut."""
    t = now()
    c = db.last("model", "GLOBAL", t, version)
    if not c or c["status"] != "challenger" or c["cohort"] or c["synthetic"]:
        raise ValueError("Ineligible model")
    if c.get("feature_version") != 2 or c["config"] != digest(CFG):
        raise ValueError("Incompatible configuration")
    if review.get("version") != version or not all(
        review.get(k) is True
        for k in [
            "human_approved",
            "leakage_test",
            "risk_review",
            "stress_test",
            "reproduced",
            "paper_evaluation",
        ]
    ):
        raise ValueError("Incomplete manual review")
    metrics_ = c["metrics"]
    criteria = M["promotion"]
    key = "champion:" + c["tf"] + ":" + c["target"]
    previous = db.control(key)
    prior = db.last("model", "GLOBAL", t, previous) if previous else None
    if "platt" in c:
        baseline = c["peers"]["constant"]["brier"]
        if prior:
            baseline = min(baseline, prior["metrics"]["brier"])
        if (
            metrics_["n"] < criteria["min_samples"]
            or metrics_["ece"] > criteria["max_ece"]
            or (metrics_["lift"] or 0) < criteria["min_lift"]
            or not metrics_["brier_ci"]
            or metrics_["brier_ci"][1] + criteria["min_brier_gain"] >= baseline
        ):
            raise ValueError("Insufficient improvement")
    elif c["samples"][2] < criteria["min_samples"] or metrics_["mae"] >= min(
        metrics_["baseline_mae"], prior["metrics"]["mae"] if prior else float("inf")
    ):
        raise ValueError("Insufficient improvement")
    with db.db:
        db.put("promotion", key, t, dict(version=version, previous=previous, review=review), version)
        db.set("previous:" + key, previous)
        db.set(key, version)


def rollback(db, tf, target):
    key = "champion:" + tf + ":" + target
    with db.db:
        db.set(key, db.control("previous:" + key))
        db.set("previous:" + key, None)
        db.put("rollback", key, now(), dict(version=db.control(key)))


def champions(db, tf, t):
    out = {}
    for target in TARGETS:
        key = "champion:" + tf + ":" + target
        v = db.control(key)
        if not v:
            continue
        card = db.last("model", "GLOBAL", t, v)
        if (
            card
            and card.get("feature_version") == 2
            and card["test_end"] < t
            and db.last("promotion", key, t, v)
        ):
            out[target] = card
    return out
