"""Reconcile matured decisions. A rising high alone is insufficient evidence of a missed fill."""

from collections import Counter, defaultdict
import statistics
from .evaluation import label, B
from .models import M
from .store import CFG, TF, now, digest
from .risk import portfolio


def outcome(db, d, h, t):
    sym = d["symbol"]
    start = d["t"]
    plan = d["plan"] or {}
    size = plan.get("amount", 100)
    # Minute precision when possible. Never include the candle containing the signal.
    for tf in dict.fromkeys(["1m", d["tf"], "1h", "1d"]):
        w = TF[tf]
        if h * 3600 % w:
            continue
        anchor = ((start + w - 1) // w) * w
        end = anchor + h * 3600
        if t < end:
            continue
        data = (
            db.bars(sym, tf, t, h * 3600 // w, d["exchange"], start=anchor + 1)
            if t == end
            else [
                dict(r)
                for r in db.db.execute(
                    "SELECT * FROM bars WHERE provider=? AND symbol=? AND tf=? AND t>? AND t<=? AND available<=? ORDER BY t",
                    (d["exchange"], sym, tf, anchor, end, t),
                )
            ]
        )
        if len(data) != h * 3600 // w:
            continue
        entry = data[0]["o"]
        result = label(data, entry, tf, anchor, h, B["stop"], B["target"], size=size)
        if result["label"] == "UNRESOLVED":
            continue
        price = d["price"]
        high = max(x["h"] for x in data) / price - 1
        low = min(x["l"] for x in data) / price - 1
        realized = {
            k: int(high >= v if v > 0 else low <= v) for k, (hours, v) in M["targets"].items() if hours == h
        }
        errors = (
            {}
            if anchor - start >= 60
            else {k: d["probabilities"][k] - y for k, y in realized.items() if k in d["probabilities"]}
        )
        rejected = d["verdict"] != "APPROVED"
        possible = (
            anchor - start < 60
            and result["executable"]
            and d["quality"] == "ok"
            and abs(entry / price - 1) <= 0.01
            and not set(d["risk_reasons"])
            & {
                "liquidity",
                "market_unavailable",
                "data_quality",
                "stale",
                "venue",
                "exchange_failure",
                "abnormal",
            }
        )
        missed = rejected and possible and high >= 0.10 and result["net"] > 0 and result["label"] != "LOSS"
        classification = "approved"
        if rejected:
            classification = (
                "unverified_execution"
                if not possible
                else "false_rejection"
                if missed
                else "avoided_loss"
                if result["net"] <= 0
                else "below_threshold"
            )
        analysis = db.last("analysis", sym, start, d["evidence"])
        agents = [a["agent_name"] for a in (analysis or {}).get("reports", []) if a["signal"] == "positive"]
        return dict(
            **result,
            decision_id=d["id"],
            decision_time=start,
            hours=h,
            resolution=tf,
            reference=price,
            entry=entry,
            delay=anchor - start,
            high_return=high,
            low_return=low,
            observed=realized,
            research_errors={
                k: d["research_predictions"][k]["value"] - y
                for k, y in realized.items()
                if k in d.get("research_predictions", {}) and anchor - start < 60
            },
            model_versions={
                k: v["version"] for k, v in {**d.get("research_predictions", {}), **d["predictions"]}.items()
            },
            errors=errors,
            probabilities=d["probabilities"],
            rules=d["reasons"],
            possible=possible,
            classification=classification,
            missed=missed,
            agents=agents,
            signals=d["signals"],
            rank=d["rank"],
            net_estimate=size * result["net"] if possible else None,
            opportunity_cost=size * result["net"] if missed else 0,
            regime=d["regime"],
            verdict=d["verdict"],
        )
    return None


def reconcile(db, t=None, limit=500):
    t = t or now()
    resolved = unresolved = 0
    for r in list(db.db.execute("SELECT * FROM due WHERE next<=? ORDER BY next LIMIT ?", (t, limit))):
        d = db.last("decision", r["symbol"], r["decision"], r["tag"])
        result = outcome(db, d, r["hours"], t)
        key = (r["id"], r["hours"])
        with db.db:
            if result is None:
                db.db.execute("UPDATE due SET next=? WHERE id=? AND hours=?", (t + 3600, *key))
                unresolved += 1
                continue
            end = r["decision"] + r["hours"] * 3600
            tag = f"{r['id']}:{r['hours']}"
            resolved += db.put("outcome", r["symbol"], end, result, tag, t)
            if result["missed"]:
                db.put("missed", r["symbol"], end, result, tag, t)
            db.db.execute("DELETE FROM due WHERE id=? AND hours=?", key)
    return dict(
        resolved=resolved,
        unresolved=unresolved,
        pending=db.db.execute("SELECT count(*) FROM due").fetchone()[0],
    )


def audit_recent(db, t):
    """Check the rolling 24h window independently of scanner ranking."""
    for sym in db.universe(t):
        rows = db.bars(sym, "1h", t, 25)
        if len(rows) != 25 or rows[-1]["t"] - rows[0]["t"] != 86400 or t - rows[-1]["t"] > 4200:
            continue
        high = max(r["h"] for r in rows[1:]) / rows[0]["c"] - 1
        if high >= 0.1:
            db.put(
                "growth",
                sym,
                rows[-1]["t"],
                dict(start=rows[0]["t"], hours=24, target=0.1, mfe=high, cohort=False),
                "rolling:24h",
                t,
            )
    db.db.commit()
    return audit_growth(db, t, t - 86400)


def audit_growth(db, t, since=0):
    """Do not call missing archive coverage a discovery failure."""
    count = 0
    for event in db.rows("growth", t, limit=-1, since=since):
        symbol = event["symbol"]
        start = event["start"]
        tag = event["tag"]
        if db.last("audit", symbol, event["t"], tag):
            continue
        coverage = db.db.execute(
            "SELECT 1 FROM journal WHERE topic='regime' AND t BETWEEN ? AND ? LIMIT 1", (start, event["t"])
        ).fetchone()
        rows = list(db.rows("decision", event["t"], symbol, -1, since=start))[::-1]
        first = next((x for x in rows if x["signals"] and x["quality"] == "ok"), None)
        category = "unobserved"
        if coverage and symbol in db.universe(start):
            category = "never_discovered"
            if rows and not first:
                category = "missing_data" if all(x["quality"] != "ok" for x in rows) else "filters"
            if first:
                category = (
                    "late"
                    if first["t"] - start > event["hours"] * 900
                    else "low_rank"
                    if first["rank"] > 10
                    else first["verdict"]
                )
        count += db.put(
            "audit",
            symbol,
            event["t"],
            dict(
                category=category,
                start=start,
                first_signal=first and first["t"],
                decision_id=first and first["id"],
                rules=first and first["reasons"],
                signals=first and first["signals"],
            ),
            tag,
            t,
        )
    db.db.commit()
    return count


def latest(db, topic, t, since=0, tag=None):
    query = """SELECT j.* FROM journal j JOIN (SELECT symbol,max(t) latest FROM journal WHERE topic=? AND t BETWEEN ? AND ? AND available<=? AND (? IS NULL OR tag=?) GROUP BY symbol) q ON j.symbol=q.symbol AND j.t=q.latest WHERE topic=? AND available<=? AND (? IS NULL OR tag=?) ORDER BY j.t DESC,j.symbol,j.tag"""
    import json

    return [
        {**json.loads(r["data"]), "symbol": r["symbol"], "t": r["t"], "tag": r["tag"]}
        for r in db.db.execute(query, (topic, since, t, t, tag, tag, topic, t, tag, tag))
    ]


def compare(db, t):
    def sample(end):
        records = list(db.rows("decision", end, since=end - 604799, limit=5000))
        outcomes = list(db.rows("outcome", end, since=end - 604799, limit=5000))
        series: dict = defaultdict(list)
        for d in records:
            for k in ("ret", "volume_z", "spread_bps", "rvol", "atr_pct"):
                if k in d["features"]:
                    series[k].append(d["features"][k])
            for k, p in d["probabilities"].items():
                series["prediction." + k].append(p)
        for o in outcomes:
            for k, e in o.get("research_errors", {}).items():
                series["challenger_brier." + o["model_versions"][k]].append(e**2)
            for k, e in o["errors"].items():
                series["brier." + k].append(e**2)
                series["calibration_bias." + k].append(e)
                series["frequency." + k].append(o["observed"][k])
            if o["verdict"] == "APPROVED" and o["hours"] == 168:
                series["strategy_net"].append(o["net"])
        return series

    a, b = sample(t - 604800), sample(t)
    changes = {}
    for k in a.keys() & b.keys():
        x, y = a[k], b[k]
        diff = statistics.mean(y) - statistics.mean(x)
        scale = max(statistics.pstdev(x), 1e-6)
        alarm = (
            diff > 0.02
            if k.startswith("brier")
            else diff < -0.02
            if k == "strategy_net"
            else abs(diff) > scale * 0.5
        )
        changes[k] = dict(
            before=statistics.mean(x),
            after=statistics.mean(y),
            samples=[len(x), len(y)],
            flag=alarm if min(len(x), len(y)) >= 30 else None,
        )
    return changes


def report(db, period="daily", t=None):
    t = t or now()
    since = t - CFG["scanner"]["intervals"][period]
    decisions = latest(db, "decision", t, since)
    good = [
        r
        for r in decisions
        if r["quality"] == "ok"
        and t - r["as_of"] <= TF[r["tf"]] + CFG["scanner"]["max_delay"]
        and not r["risk_reasons"]
    ]

    def top(key):
        def score(r):
            return r["probabilities"].get(key, 0) if key in M["targets"] else r["opportunity_score"]

        candidates = [
            r
            for r in good
            if (
                score(r) >= CFG["strategies"]["probability"]
                if key in M["targets"]
                else r["multibagger"]["candidate"]
                if key == "multibagger"
                else key in r["signals"]
            )
        ]
        return [(r["symbol"], score(r), r["id"]) for r in sorted(candidates, key=score, reverse=True)[:10]]

    rules: dict = defaultdict(
        lambda: dict(missed=0, avoided_loss=0, gain=0.0, saved=0.0, sole_rule_net=0.0, additional_losses=0)
    )
    totals: Counter[str] = Counter()
    for o in db.rows("outcome", t, since=since, limit=-1):
        totals[o["classification"]] += 1
        for rule in o["rules"]:
            x = rules[f"{o['hours']}h.{rule}"]
            if o["missed"]:
                x["missed"] += 1
                x["gain"] += o["opportunity_cost"]
            if o["classification"] == "avoided_loss":
                x["avoided_loss"] += 1
                x["saved"] -= o["net_estimate"]
            if len(o["rules"]) == 1 and o["possible"]:
                x["sole_rule_net"] += o["net_estimate"]
                x["additional_losses"] += int(o["net_estimate"] < 0)
    changes = compare(db, t)
    result = dict(
        period=period,
        quality=Counter(d["quality"] for d in decisions),
        regime=db.last("regime", "GLOBAL", t),
        portfolio=portfolio(db, t),
        outcomes=totals,
        rules=rules,
        costly=sorted([k for k in rules if rules[k]["gain"]], key=lambda k: -rules[k]["gain"])[:10],
        beneficial=sorted([k for k in rules if rules[k]["saved"]], key=lambda k: -rules[k]["saved"])[:10],
        drift=changes,
        retraining_review="investigate"
        if any(v["flag"] for v in changes.values())
        else "no_trigger"
        if any(v["flag"] is not None for v in changes.values())
        else "insufficient evidence",
        research=[
            f"Replay removal of {k} in purged folds" for k, v in rules.items() if v["sole_rule_net"] > 0
        ],
        top={
            k: top(k)
            for k in [
                "up10",
                "up30",
                "accumulation",
                "short_squeeze",
                "sector_rotation",
                "sector_laggard",
                "high_growth",
                "multibagger",
            ]
        },
        reopened=[d["symbol"] for d in decisions if d["reopened"]],
        catalysts=[
            (d["symbol"], d["features"]["scheduled_at"])
            for d in decisions
            if d["features"].get("scheduled_at", 0) > t
        ],
        risks=Counter(k for d in decisions for k in d["risk_reasons"]),
        models=[
            {k: m.get(k) for k in ("version", "target", "status", "metrics", "cohort")}
            for m in db.rows("model", t, limit=20)
        ],
    )
    if any(v["flag"] for v in changes.values()):
        from .alerts import enqueue

        enqueue(db, {"event": "drift", "metrics": sorted(k for k, v in changes.items() if v["flag"])}, t)
    db.put(period, "GLOBAL", t, result, digest(result))
    db.db.commit()
    return result
