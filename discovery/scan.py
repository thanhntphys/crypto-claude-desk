"""One immutable observation and forecast per venue, strategy and decision time."""

from .alerts import enqueue
from .agents import analyze, fuse, lifecycle
from .risk import veto, portfolio, approve
from .models import champions, infer
from .features import calculate, sectors
from .detectors import MultiBaggerScanner, detect, heuristic
from .store import CFG, Store, coverage_quality, digest, now


def snapshot(db: Store, t: int, tf: str, provider="binance", symbols=None):
    universe = db.universe(t, provider)
    result = {}
    for sym, meta in sorted(universe.items()):
        if symbols is not None and sym not in symbols and sym not in ("BTCUSDT", "ETHUSDT"):
            continue
        bars = db.bars(sym, tf, t, CFG["features"]["lookback"], provider)
        quality = coverage_quality(bars, tf, t)
        if bars:
            other = db.db.execute(
                "SELECT c FROM bars WHERE symbol=? AND tf=? AND t=? AND available<=? AND provider!=?",
                (sym, tf, bars[-1]["t"], t, provider),
            )
            if any(abs(r[0] / bars[-1]["c"] - 1) > CFG["scanner"]["max_venue_difference"] for r in other):
                quality = "venue_conflict"
        if len(bars) < 30 and quality == "ok":
            quality = "insufficient"
        result[sym] = dict(meta=meta, bars=bars, quality=quality)
    return result


def persist(db: Store, sym: str, t: int, tf: str, provider: str, state: dict):
    tag = f"{provider}:{tf}:{CFG['strategies']['version']}"
    record = dict(
        exchange=provider,
        tf=tf,
        strategy=CFG["strategies"]["version"],
        id=digest([sym, t, tag]),
        config=digest(CFG),
        **state,
    )
    added = db.put("decision", sym, t, record, tag)
    if added and record["price"]:
        db.db.executemany(
            "INSERT INTO due VALUES (?,?,?,?,?,?)",
            [(record["id"], sym, t, tag, h, t + h * 3600) for h in CFG["scanner"]["horizons"]],
        )
    return added


def scan(db: Store, t: int | None = None, tf="1h", provider="binance", symbols=None):
    t = t or now()
    frames = snapshot(db, t, tf, provider, symbols)
    values, table, regime = calculate(db, frames, tf, t)
    count = 0
    tag = provider + ":" + tf
    cards = champions(db, tf, t)
    research: dict = {}
    for model in db.rows("model", t, limit=100):
        if (
            model["tf"] == tf
            and model["status"] == "challenger"
            and model.get("feature_version") == 2
            and model["test_end"] < t
            and model["target"] not in cards
        ):
            research.setdefault(model["target"], model)
    forecasts = {sym: {target: infer(card, f) for target, card in cards.items()} for sym, f in values.items()}
    scores = {sym: fuse(f, forecasts[sym]) for sym, f in values.items()}
    ordered = sorted(frames, key=lambda sym: (-scores.get(sym, 0), sym))
    db.db.execute("BEGIN IMMEDIATE") if not db.db.in_transaction else None
    with db.db:
        account = portfolio(db, t)
        db.put("regime", "GLOBAL", t, dict(regime=regime), tag)
        for sector, summary in table.items():
            db.put("sector", sector, t, summary, tag)
        for rank, sym in enumerate(ordered, 1):
            data = frames[sym]
            f = values.get(sym, {})
            bars = data["bars"]
            hits = detect(f)
            preds = forecasts.get(sym, {})
            state = dict(
                price=bars[-1]["c"] if bars else None,
                as_of=bars[-1]["t"] if bars else None,
                exchange=provider,
                tf=tf,
                features=f,
                detectors=hits,
                signals=[k for k, v in hits.items() if v["hit"]],
                score=heuristic(f),
                opportunity_score=scores.get(sym, 0),
                rank=rank,
                quality=data["quality"],
                regime=regime,
                sectors=sectors(sym),
                multibagger=MultiBaggerScanner().evaluate(f),
                predictions=preds,
                research_predictions={k: infer(m, f) for k, m in research.items()} if f else {},
                probabilities={k: v["value"] for k, v in preds.items() if v["kind"] == "probability"},
                expected_return=preds.get("expected_return", {}).get("value"),
            )
            previous = db.last("decision", sym, t - 1, tag + ":" + CFG["strategies"]["version"])
            stage, changed, reopened = lifecycle(previous, state, t)
            state.update(stage=stage, changed=changed, reopened=reopened)
            reasons, plan = veto(db, sym, state, t, account, data["meta"])
            state.update(risk_score=min(100, len(reasons) * 25), risk_reasons=reasons.copy(), plan=plan)
            reasons += approve(state)
            verdict = (
                "APPROVED"
                if not reasons
                else "REJECT"
                if f and (stage != "DISCOVERED" or state["signals"])
                else "NO_TRADE"
            )
            next_review = t + CFG["strategies"]["cooldown"]
            if previous and previous["verdict"] == "REJECT" and not reopened:
                next_review = previous["next_review"]
                if t < next_review and verdict == "APPROVED":
                    verdict = "REJECT"
                    reasons.append("cooldown")
            state.update(
                verdict=verdict,
                reasons=reasons,
                next_review=next_review,
                review_on=["material_change", "cooldown"],
            )
            evidence = dict(f)
            if state["expected_return"] is not None:
                evidence["expected_return"] = state["expected_return"]
            if preds:
                evidence["uncertainty"] = max(p["uncertainty"] for p in preds.values())
            history = list(db.rows("outcome", t, sym, limit=100))
            if history:
                evidence["missed_rate"] = sum(o["missed"] for o in history) / len(history)
            reports, conflicts = analyze(
                sym, t, state["as_of"], evidence, ",".join(c["version"] for c in cards.values())
            )
            state.update(disagreements=conflicts, evidence=tag)
            state.pop("exchange")
            state.pop("tf")
            if not persist(db, sym, t, tf, provider, state):
                continue
            count += 1
            events = set(state["signals"]) & {"breakout", "early_momentum", "smart_money", "unusual_volume"}
            if reopened:
                events.add("reopened")
            if "regime" in changed:
                events.add("regime")
            if verdict == "APPROVED":
                events.add("opportunity")
            if "portfolio_limit" in reasons or "circuit_breaker" in reasons:
                events.add("portfolio_risk")
            if events:
                enqueue(db, dict(symbol=sym, events=sorted(events)), t)
            db.put("analysis", sym, t, {"reports": reports}, tag)
            if stage in ("WATCHLIST", "EARLY_SIGNAL", "CONFIRMED") or reopened:
                db.put(
                    "watch",
                    sym,
                    t,
                    dict(stage=stage, reopened=reopened, changed=changed, score=state["opportunity_score"]),
                    tag,
                )
            if verdict == "APPROVED" and account["enabled"]:
                from .paper import submit

                submit(db, sym, t, tag + ":" + CFG["strategies"]["version"])
                account = portfolio(db, t)
    return count
