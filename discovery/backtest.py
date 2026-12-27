"""Multi-asset research. A cohort is never labeled a survivorship-free universe."""

import numpy as np
from .store import CFG, TF, now, digest
from .features import technical, clean, sectors
from .evaluation import one_way, performance, B
from .legacy import barrier


def panel(db, tf, provider="binance", until=None):
    data: dict = {}
    for item in db.coverage():
        if item["tf"] != tf or item["provider"] != provider:
            continue
        sym = item["symbol"]
        rows = db.bars(sym, tf, until or now(), -1, provider)
        if len(rows) < 60:
            continue
        parts = np.split(np.arange(len(rows)), np.where(np.diff([b["t"] for b in rows]) != TF[tf])[0] + 1)
        data[sym] = {}
        for part in parts:
            if len(part) < 60:
                continue
            section = rows[part[0] : part[-1] + 1]
            f = technical(section, tf).to_dict("records")
            for i, b in enumerate(section):
                if b["available"] <= b["t"]:
                    data[sym][b["t"]] = {**b, **(clean(f[i]) if i >= 50 else {})}
    return data


def eligible(db, data, t, cohort):
    if not cohort:
        return db.universe(t)
    return {s: {} for s, series in data.items() if t in series}


def simulation(db, data, tf, strategy="momentum", stress=1, cohort=False, threshold=0.03, liquidity=1):
    dates = sorted(set().union(*(set(x) for x in data.values())))
    if len(dates) < 60:
        raise ValueError("Need at least 60 observed bars")
    if not cohort and not db.universe(dates[-1]):
        raise ValueError("Missing historical universe")
    start = CFG["risk"]["initial"]["spot"]
    cash = start
    positions: dict = {}
    equity = [start]
    pnl = []
    exposure = turnover = 0.0
    pending: dict = {}
    rng = np.random.default_rng(CFG["models"]["seed"])
    for i, t in enumerate(dates):
        allowed = eligible(db, data, t, cohort)
        snapshot = {s: series[t] for s, series in data.items() if t in series}
        at_open = eligible(db, data, t - TF[tf], cohort) if not cohort else allowed
        for sym in list(positions):
            if sym not in snapshot or sym not in allowed:
                # Do not invent an executable delisting price. Conservative total write-off.
                pnl.append(-positions.pop(sym)["basis"])
        for sym, order in pending.pop(t, []):
            if sym in positions or len(positions) >= 5 or sym not in snapshot or sym not in at_open:
                continue
            row = snapshot[sym]
            # Size from previously observed turnover. Never use the fill candle volume.
            value = min(cash * 0.98, order["budget"], order["q"] * B["participation"] * liquidity)
            px = row["o"]
            step = order["meta"].get("step", 0)
            qty = int(value / px / step) * step if step else value / px
            value = qty * px
            if value < max(B["min_order"], order["meta"].get("min_order", 0)):
                continue
            fee = one_way(value, order["q"] * liquidity, stress)
            basis = value * (1 + fee)
            if basis > cash:
                continue
            cash -= basis
            turnover += value
            positions[sym] = dict(
                qty=qty,
                basis=basis,
                t=t,
                q=order["q"],
                stop=px * (1 - B["stop"]),
                target=px * (1 + B["target"]),
            )
        exposure += bool(positions)
        for sym, p in list(positions.items()):
            if sym not in allowed:
                pnl.append(-positions.pop(sym)["basis"])
                continue
            b = snapshot[sym]
            hold = strategy in ("BTC", "ETH", "equal")
            hit = None if hold else barrier("long", p["stop"], p["target"], b["o"], b["h"], b["l"])
            if hit or i == len(dates) - 1 or (not hold and t - p["t"] + TF[tf] >= 3600 * B["holding_hours"]):
                value = p["qty"] * (hit[0] if hit else b["c"])
                received = value * (1 - one_way(value, p["q"] * liquidity, stress))
                cash += received
                turnover += value
                pnl.append(received - p["basis"])
                del positions[sym]
            else:
                p["q"] = b["q"] or 0
        eq = cash + sum(snapshot[s]["c"] * p["qty"] for s, p in positions.items())
        equity.append(eq)
        candidates = []
        for sym, b in snapshot.items():
            if sym not in allowed or sym in positions or "roc" not in b:
                continue
            scores = {
                "BTC": float(sym == "BTCUSDT"),
                "ETH": float(sym == "ETHUSDT"),
                "equal": 1.0,
                "random": rng.random() - 0.9,
                "momentum": b["roc"] - threshold,
                "breakout": b.get("breakout", 0),
                "rsi": 30 - b.get("rsi", 50),
            }
            if scores[strategy] > 0:
                candidates.append((scores[strategy], sym))
        selected: list = []
        for score, sym in sorted(candidates, reverse=True):
            if len(selected) + len(positions) >= 5:
                break
            if strategy != "equal" and any(
                set(sectors(sym)) & set(sectors(s)) - {"Other"} for s in list(positions) + selected
            ):
                continue
            selected.append(sym)
        if selected:
            due = t + max(1, B["delay_bars"]) * TF[tf]
            pending[due] = [
                (
                    s,
                    dict(
                        q=snapshot[s]["q"] or 0,
                        meta=allowed[s],
                        budget=eq * (0.16 if strategy == "equal" else 0.09),
                    ),
                )
                for s in selected
            ]
    return performance(equity, pnl, turnover, exposure, tf)


def equal_index(db, data, tf, cohort):
    """Unconstrained reference index. Rebalance every 30 days at the next open."""
    dates = sorted({t for series in data.values() for t in series})
    cash = CFG["risk"]["initial"]["spot"]
    initial = cash
    path = [cash]
    held: dict = {}
    last = None
    fees = turnover = 0.0
    count = 0
    for t in dates:
        cutoff = t - TF[tf]
        allowed = eligible(db, data, cutoff, cohort)
        prev = {s: d[cutoff] for s, d in data.items() if cutoff in d and s in allowed and "roc" in d[cutoff]}
        rows = {s: d[t] for s, d in data.items() if t in d}
        held = {s: q for s, q in held.items() if s in rows and s in allowed}
        if prev and (last is None or t - last >= 30 * 86400):
            last = t
            budget = (cash + sum(q * rows[s]["o"] for s, q in held.items())) * 0.8 / len(prev)
            for sell in (True, False):
                for sym, b in prev.items():
                    if sym not in rows:
                        continue
                    px = rows[sym]["o"]
                    value = budget - held.get(sym, 0) * px
                    if (value < 0) != sell:
                        continue
                    volume = b["q"] or 0
                    value = float(np.clip(value, -volume * B["participation"], volume * B["participation"]))
                    fee = abs(value) * one_way(abs(value), volume)
                    if abs(value) < B["min_order"] or value + fee > cash:
                        continue
                    cash -= value + fee
                    turnover += abs(value)
                    fees += fee
                    held[sym] = held.get(sym, 0) + value / px
                    count += 1
        path.append(cash + sum(q * rows[s]["c"] for s, q in held.items()))
    for s, q in held.items():
        value = q * data[s][dates[-1]]["c"]
        fee = value * one_way(value, data[s][dates[-1]]["q"] or 0)
        path[-1] -= fee
        turnover += value
        fees += fee
    return dict(
        samples=count,
        net_return=path[-1] / initial - 1,
        drawdown=float(max(1 - np.array(path) / np.maximum.accumulate(path))),
        turnover=turnover / initial,
        fees=fees,
        rebalance_days=30,
        reference_only=True,
    )


def experiment(db, tf="1d", cohort=False):
    ts = now()
    settings = dict(tf=tf, cohort=cohort, assumptions=B, coverage=db.coverage())
    key = digest([settings, ts])
    try:
        data = panel(db, tf, until=ts)
        results = {
            s: simulation(db, data, tf, s, cohort=cohort)
            for s in ("BTC", "ETH", "equal", "momentum", "breakout", "random", "rsi")
        }
        variations: list[tuple[str, dict]] = [
            ("double_cost", dict(stress=2)),
            ("thin", dict(liquidity=0.1)),
            ("nearby", dict(threshold=0.04)),
        ]
        for name, args in variations:
            results[name] = simulation(db, data, tf, cohort=cohort, **args)
        results["universe_index"] = equal_index(db, data, tf, cohort)
        settings.update(status="complete", results=results, multiple_tests=len(results))
    except Exception as e:
        settings.update(status="failed", error=type(e).__name__)
        raise
    finally:
        db.put("experiment", "GLOBAL", ts, settings, key)
        db.db.commit()
    return settings


def events(db, tf="1d", hours=(24, 168, 720, 2160, 4320), cohort=False):
    data = panel(db, tf)
    counters: dict = {}
    total = 0
    for sym, series in data.items():
        dates = sorted(series)
        for hr in hours:
            if hr * 3600 % TF[tf]:
                continue
            n = hr * 3600 // TF[tf]
            next_free: dict = {}
            for i, t in enumerate(dates[:-n]):
                b = series[t]
                if "roc" not in b or dates[i + n] - t != hr * 3600:
                    continue
                future = max(series[x]["h"] for x in dates[i + 1 : i + n + 1]) / b["c"] - 1
                if future < 0.1:
                    continue
                universe = eligible(db, data, t, cohort)
                if sym not in universe:
                    continue
                peers = []
                for other, d in data.items():
                    if other == sym or other not in universe or t not in d or "volatility" not in d[t]:
                        continue
                    v = d[t]
                    dist = abs(np.log((v["q"] or 1) / (b["q"] or 1))) + 10 * abs(
                        v["volatility"] - b["volatility"]
                    )
                    dist += int(not set(sectors(sym)) & set(sectors(other)))
                    for k in ["cap", "listed"]:
                        a, c = universe[sym].get(k), universe[other].get(k)
                        if a and c:
                            dist += abs(np.log(a / c)) if k == "cap" else abs(a - c) / 31536000
                    peers.append((dist, other))
                for target in [0.1, 0.2, 0.3, 0.5, 1, 2, 4, 9, 19]:
                    if future < target or t < next_free.get(target, 0):
                        continue
                    next_free[target] = dates[i + n]
                    comparison = [p for _, p in sorted(peers)[:3]]
                    fields = [
                        "ret_1h",
                        "ret_4h",
                        "ret_24h",
                        "ret_72h",
                        "ret_168h",
                        "ret_336h",
                        "ret_720h",
                        "ret_1440h",
                        "ret_2160h",
                        "rvol",
                        "cmf",
                    ]
                    entry = dict(
                        start=t,
                        hours=hr,
                        target=target,
                        mfe=future,
                        cohort=cohort,
                        preceding={k: b.get(k) for k in fields},
                        controls={p: {k: data[p][t].get(k) for k in fields} for p in comparison},
                    )
                    total += db.put("growth", sym, dates[i + n], entry, f"{tf}:{hr}:{target}:{cohort}")
                    counters[str(target)] = counters.get(str(target), 0) + 1
    db.db.commit()
    return dict(new=total, counts=counters)
