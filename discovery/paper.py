"""Research account. Only the scanner can propose a persisted, approved spot decision."""

from .store import encode, CFG, now, safe_mode
from .risk import approve, portfolio, veto, active
from .evaluation import one_way, B
from .legacy import barrier
from .models import champions
from .features import context, enrich


def submit(db, sym, t, tag):
    if not db.db.in_transaction:
        raise ValueError("Admission requires transaction")
    state = db.last("decision", sym, t, tag)
    account = portfolio(db, t)
    if (
        not state
        or state["t"] != t
        or state["verdict"] != "APPROVED"
        or approve(state)
        or not account["enabled"]
    ):
        raise ValueError("No approved paper decision")
    meta = db.universe(t).get(sym, {})
    reasons, plan = veto(db, sym, state, t, account, meta)
    if reasons or not plan:
        raise ValueError("Risk veto")
    p = {
        **plan,
        "id": state["id"],
        "symbol": sym,
        "book": "spot",
        "state": "PENDING",
        "basis": plan["amount"],
        "created": t,
        "tf": state["tf"],
        "tag": tag,
        "step": meta["step"],
        "tick": meta["tick"],
        "eligible": (t // 60 + max(1, B["delay_bars"])) * 60,
        "cursor": t // 60 * 60,
        "partial": False,
    }
    db.db.execute("INSERT INTO positions VALUES(?,?,?,?,?)", (p["id"], sym, "spot", p["state"], encode(p)))
    db.put("order", sym, t, p, p["id"])


def cancel(db, p, t, reason):
    p.update(state="EXPIRED" if reason == "expiry" else "INVALIDATED", reason=reason)
    db.put("order", p["symbol"], t, p, p["id"] + ":cancel")
    save(db, p)


def save(db, p):
    db.db.execute("UPDATE positions SET state=?,data=? WHERE id=?", (p["state"], encode(p), p["id"]))


def toggle(db, enabled, kill=False):
    safe_mode()
    db.db.execute("BEGIN IMMEDIATE")
    with db.db:
        if enabled and (kill or db.control("kill") or CFG["risk"]["kill_switch"]):
            raise ValueError("Kill switch active")
        if not db.control("capital"):
            db.set("capital", CFG["risk"]["initial"])
        db.set("paper", enabled)
        if kill:
            db.set("kill", True)
        if not enabled:
            for p in active(db):
                if p["state"] == "PENDING":
                    cancel(db, p, now(), "stopped")
        db.put("control", "GLOBAL", now(), dict(enabled=enabled, kill=kill), str(enabled) + str(kill))


def settle(db, p, b, price, fraction, reason):
    value = p["qty"] * fraction * price
    cost = value * one_way(value, b["q"] or 0)
    pnl = value - cost - p["basis"] * fraction
    db.put(
        "fill",
        p["symbol"],
        b["t"],
        dict(id=p["id"], pnl=pnl, price=price, fraction=fraction, reason=reason, cost=cost),
        p["id"] + reason,
    )
    p["qty"] *= 1 - fraction
    p["basis"] *= 1 - fraction
    p["risk"] *= 1 - fraction
    if fraction == 1:
        p.update(state="CLOSED", closed=b["t"], reason=reason)
    else:
        p["partial"] = True


def advance(db, t):
    """Apply complete minutes exactly once. Pending fills only use the prior observed book."""
    db.db.execute("BEGIN IMMEDIATE")
    with db.db:
        for p in active(db):
            sym = p["symbol"]
            rows = db.bars(sym, "1m", t, -1, start=p["cursor"] + 1)
            for b in rows:
                if b["t"] != p["cursor"] + 60:
                    db.put("health", sym, t, dict(status="replay_gap"), p["id"])
                    break
                p["cursor"] = b["t"]
                if p["state"] == "PENDING":
                    if b["t"] <= p["eligible"]:
                        continue
                    state = db.last("decision", sym, p["created"], p["tag"])
                    opened = b["t"] - 60
                    acc = portfolio(db, opened)
                    meta = db.universe(opened).get(sym, {})
                    versions = champions(db, state["tf"], opened)
                    quote = context(db, sym, opened)
                    if not {"spread_bps", "bids", "asks"} <= quote.keys() or any(
                        versions.get(k, {}).get("version") != v["version"]
                        for k, v in state["predictions"].items()
                    ):
                        cancel(db, p, b["t"], "stale_evidence")
                        break
                    state["features"] = enrich({**state["features"], **quote}, meta, opened)
                    if b["t"] - p["created"] > 300:
                        cancel(db, p, b["t"], "expiry")
                        break
                    reasons, plan = veto(db, sym, state, opened, acc, meta, p["id"])
                    if reasons or not acc["enabled"] or abs(b["o"] / p["entry"] - 1) > 0.01:
                        cancel(db, p, b["t"], "risk_recheck")
                        break
                    entry = b["o"]
                    funds = min(plan["amount"], p["basis"])
                    fee = one_way(funds, state["features"]["depth"], spread=state["features"]["spread_bps"])
                    qty = int(funds / (entry * (1 + fee)) / p["step"]) * p["step"]
                    if qty * entry < max(B["min_order"], meta.get("min_order", 0)):
                        cancel(db, p, b["t"], "minimum")
                        break
                    stop = round(entry * (1 - B["stop"]) / p["tick"]) * p["tick"]
                    target = round(entry * (1 + B["target"]) / p["tick"]) * p["tick"]
                    if not 0.08 <= 1 - stop / entry <= 0.15 or target / entry - 1 - 3 * fee < 3 * (
                        1 - stop / entry + 2 * fee
                    ):
                        cancel(db, p, b["t"], "tick_risk")
                        break
                    risk = qty * entry * (1 - stop / entry + 2 * fee)
                    if (
                        risk > min(p["risk"], plan["risk"])
                        or meta["step"] != p["step"]
                        or meta["tick"] != p["tick"]
                    ):
                        cancel(db, p, b["t"], "size_change")
                        break
                    p.update(
                        risk=risk,
                        entry=entry,
                        qty=qty,
                        basis=qty * entry * (1 + fee),
                        opened=b["t"] - 60,
                        state="ACTIVE",
                        stop=stop,
                        target=target,
                        entry_cost=qty * entry * fee,
                    )
                    db.put("order", sym, b["t"], p, p["id"] + ":fill")
                hit = barrier("long", p["stop"], p["target"], b["o"], b["h"], b["l"])
                if hit:
                    settle(db, p, b, hit[0], 1, hit[1])
                elif b["t"] - p["opened"] >= B["holding_hours"] * 3600:
                    settle(db, p, b, b["c"], 1, "timeout")
                elif not p["partial"] and b["h"] >= p["entry"] * 1.15:
                    settle(db, p, b, p["entry"] * 1.15, 0.5, "partial")
                if p["state"] == "CLOSED":
                    break
                if p["partial"]:
                    p["stop"] = max(p["stop"], int(b["c"] * 0.95 / p["tick"]) * p["tick"])
            if p["state"] == "PENDING" and t - p["created"] > 300:
                cancel(db, p, t, "expiry")
            save(db, p)
