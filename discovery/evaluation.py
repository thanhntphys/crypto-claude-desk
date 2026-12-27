"""Forward labels, transaction costs and leakage-resistant splits."""

import numpy as np
from .store import CFG, TF, gaps
from .legacy import barrier

B = CFG["backtest"]


def one_way(size, liquidity, stress=1, maker=False, spread=None, futures=False):
    """Cost as fraction of notional. Half spread on market fills only."""
    fee = B["futures_bps"] if futures else B["maker_bps"] if maker else B["taker_bps"]
    half = (B["spread_bps"] if spread is None else spread) / 2
    impact = B["impact_bps"] * np.sqrt(max(0, size) / max(liquidity, 1))
    return float(stress * (fee + impact + (0 if maker else half + B["slippage_bps"])) / 10000)


def label(
    rows,
    entry,
    tf,
    start,
    hours,
    stop=None,
    target=None,
    atr=None,
    side="long",
    size=100,
    stress=1,
    futures=False,
):
    width = TF[tf]
    stop = stop or (2 * atr if atr else B["label_stop"])
    target = target or (3 * atr if atr else B["label_target"])
    n = hours * 3600 // width
    if not n or hours * 3600 % width or len(rows) < n or rows[0]["t"] != start + width or gaps(rows[:n], tf):
        return {"label": "UNRESOLVED"}
    direction = 1 if side == "long" else -1
    sl = entry * (1 - direction * stop)
    tp = entry * (1 + direction * target)
    path = rows[:n]
    highs = np.array([r["h"] for r in path])
    lows = np.array([r["l"] for r in path])
    peak = np.maximum.accumulate(np.r_[entry, highs])[1:]
    drawdown = float((lows / peak - 1).min())
    first_target = first_stop = exit_time = None
    status = "TIMEOUT"
    reason = "timeout"
    price = path[-1]["c"]
    for row in path:
        elapsed = row["t"] - start
        if first_target is None and (row["h"] >= tp if direction == 1 else row["l"] <= tp):
            first_target = elapsed
        if first_stop is None and (row["l"] <= sl if direction == 1 else row["h"] >= sl):
            first_stop = elapsed
        if exit_time is None:
            hit = barrier(side, sl, tp, row["o"], row["h"], row["l"])
            if hit:
                price, reason = hit
                status = "WIN" if reason == "target" else "LOSS"
                exit_time = elapsed
    duration = exit_time or hours * 3600
    q = path[0].get("q") or 0
    costs = one_way(size, q, stress, futures=futures) * (1 + price / entry)
    funding = direction * B["funding_bps_day"] * duration / 86400 / 10000 if futures else 0
    return dict(
        label=status,
        reason=reason,
        time_target=first_target,
        time_stop=first_stop,
        seconds=duration,
        mfe=float((highs.max() / entry - 1) if direction == 1 else (1 - lows.min() / entry)),
        mae=float((lows.min() / entry - 1) if direction == 1 else (1 - highs.max() / entry)),
        drawdown=drawdown,
        close_return=path[-1]["c"] / entry - 1,
        net=direction * (price / entry - 1) - costs - funding,
        cost=costs,
        funding=funding,
        exit_price=price,
        executable=q * B["participation"] >= size,
    )


def splits(times, ends, folds=3, embargo=86400, rolling=None):
    """Group symbols by decision time. Remove every label touching test or embargo."""
    ts = np.asarray(times)
    ends = np.asarray(ends)
    dates = np.unique(ts)
    for chunk in np.array_split(dates, folds + 1)[1:]:
        if not len(chunk):
            continue
        train = (ends + embargo < chunk[0]) & (ts < chunk[0])
        if rolling:
            train &= ts >= chunk[0] - rolling
        yield np.where(train)[0], np.where((ts >= chunk[0]) & (ts <= chunk[-1]))[0]


def bootstrap(values, block=7):
    a = np.array(values, dtype=float)
    if len(a) < 2 * block:
        return None
    rng = np.random.default_rng(CFG["models"]["seed"])
    paths = rng.integers(0, len(a), size=(B["bootstrap"], int(np.ceil(len(a) / block))))
    idx = (paths[:, :, None] + np.arange(block)) % len(a)
    samples = a[idx.reshape(len(paths), -1)[:, : len(a)]]
    return dict(
        mean_range=np.quantile(samples.mean(axis=1), [0.025, 0.975]).tolist(),
        loss_50pct=float((np.cumprod(1 + samples, axis=1).min(axis=1) < 0.5).mean()),
        block=block,
    )


def performance(equity, trades, turnover, exposed, tf):
    eq = np.asarray(equity)
    rets = np.diff(eq) / eq[:-1]
    annual = 365 * 86400 / TF[tf]
    dd = 1 - eq / np.maximum.accumulate(eq)
    streak = longest = 0
    for d in dd:
        streak = streak + 1 if d > 0 else 0
        longest = max(longest, streak)
    wins = [x for x in trades if x > 0]
    losses = [x for x in trades if x < 0]
    downside = np.sqrt(np.mean(np.minimum(rets, 0) ** 2))
    return dict(
        samples=len(trades),
        bars=len(rets),
        net_return=eq[-1] / eq[0] - 1,
        drawdown=max(dd),
        expectancy=np.mean(trades) if trades else None,
        profit_factor=-sum(wins) / sum(losses) if losses else None,
        win_rate=len(wins) / len(trades) if trades else None,
        avg_win=np.mean(wins) if wins else None,
        avg_loss=np.mean(losses) if losses else None,
        calmar=((eq[-1] / eq[0]) ** (annual / len(rets)) - 1) / max(dd)
        if max(dd) > 0 and len(rets) >= annual
        else None,
        sharpe=np.mean(rets) * np.sqrt(annual) / np.std(rets) if np.std(rets) > 0 else None,
        sortino=np.mean(rets) * np.sqrt(annual) / downside if downside > 0 else None,
        exposure=exposed / len(rets),
        turnover=turnover / eq[0],
        max_underwater_bars=longest,
        block_bootstrap=bootstrap(rets),
    )
