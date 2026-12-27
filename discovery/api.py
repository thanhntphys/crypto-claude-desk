"""Loopback only. The browser dashboard never receives the write token."""

import json
import os
import re
import secrets
from fastapi import FastAPI, HTTPException, Header, Query, Depends
from fastapi.responses import PlainTextResponse, JSONResponse
from .store import Store, CFG, TF, now, Schema
from .monitor import latest, reconcile, report, audit_growth
from .risk import portfolio
from .paper import toggle, advance
from .scan import scan
from .models import train_model, TARGETS
from .backtest import experiment, events

app = FastAPI(title="Discovery Paper", version="2")
BASE = "/api/v2/"
TOPICS = {
    "market/regime": "regime",
    "predictions": "decision",
    "decisions": "decision",
    "missed-opportunities": "missed",
    "reports/daily": "daily",
    "reports/weekly": "weekly",
    "reports/monthly": "monthly",
    "models": "model",
    "models/performance": "model",
    "backtests": "experiment",
    "analysis": "analysis",
    "alerts": "alert",
    "outcomes": "outcome",
    "research/audits": "audit",
    "fills": "fill",
    "orders": "order",
    "health/providers": "health",
}
FILTERS = {
    "scanner/early-momentum": "early_momentum",
    "scanner/volume-anomalies": "unusual_volume",
    "scanner/short-squeeze": "short_squeeze",
    "scanner/smart-money": "smart_money",
}


def read(db, path, t, limit, offset, symbol=None):
    def page(seq):
        return seq[offset : offset + limit]

    if path in TOPICS:
        return list(db.rows(TOPICS[path], t, symbol, limit, offset=offset))
    if path == "rejected-opportunities":
        rows = db.db.execute(
            """SELECT symbol,t,tag FROM journal WHERE topic='decision' AND t<=? AND available<=? AND json_extract(data,'$.verdict')='REJECT' AND (? IS NULL OR symbol=?) ORDER BY t DESC,symbol,tag LIMIT ? OFFSET ?""",
            (t, t, symbol, symbol, limit, offset),
        )
        return [db.last("decision", r[0], r[1], r[2]) for r in rows]
    if path == "health":
        return page(
            [
                dict(
                    status="ok",
                    mode="paper",
                    schema=db.db.execute("PRAGMA user_version").fetchone()[0],
                    pending=db.db.execute("SELECT count(*) FROM due").fetchone()[0],
                    jobs=[dict(r) for r in db.db.execute("SELECT * FROM jobs")],
                    providers=latest(db, "health", t, t - 86400),
                    coverage=db.coverage(),
                )
            ]
        )
    if path == "configuration":
        return page([dict(section=s, settings=cfg) for s, cfg in CFG.items()])
    if path in ("risk", "portfolio"):
        return page([portfolio(db, t)])
    if path == "paper-trades":
        return [
            json.loads(r[0])
            for r in db.db.execute(
                "SELECT data FROM positions WHERE state in ('ACTIVE','PENDING') ORDER BY symbol LIMIT ? OFFSET ?",
                (limit, offset),
            )
        ]
    if path in ("market/sectors", "watchlist"):
        return page(latest(db, "sector" if path == "market/sectors" else "watch", t, t - 86400))
    if path.startswith("coins/"):
        bits = path.split("/")
        if len(bits) > 3 or not re.fullmatch("[A-Z0-9]{2,40}", bits[1]):
            raise HTTPException(422, "Invalid symbol")
        part = bits[2] if len(bits) == 3 else "detail"
        if part not in {"features", "predictions", "analysis", "detail"}:
            raise HTTPException(404)
        return [
            {part: r[part], "t": r["t"], "symbol": r["symbol"], "id": r["id"]}
            if part in ("predictions", "features")
            else r
            for r in db.rows(
                "analysis" if part == "analysis" else "decision", t, bits[1], limit, offset=offset
            )
        ]
    if path in FILTERS or path in {
        "market/overview",
        "scanner/opportunities",
        "scanner/multibagger",
        "scanner/top",
        "signals",
    }:
        ds = latest(db, "decision", t)
        if symbol:
            ds = [r for r in ds if r["symbol"] == symbol]
        if path in FILTERS:
            ds = [r for r in ds if FILTERS[path] in r["signals"]]
        if path == "scanner/multibagger":
            ds = [r for r in ds if r["multibagger"]["candidate"]]
        if path == "signals":
            ds = [r for r in ds if r["signals"]]
        for d in ds:
            d["stale"] = not d["as_of"] or t - d["as_of"] > TF[d["tf"]] + CFG["scanner"]["max_delay"]
        if path == "scanner/top":
            ds = [r for r in ds if "up10" in r["probabilities"] and not r["stale"] and r["quality"] == "ok"]
            ds.sort(key=lambda d: -d["probabilities"]["up10"])
        else:
            ds.sort(key=lambda d: (d["stale"], -d["opportunity_score"], d["symbol"]))
        if path == "market/overview":
            return page(
                [
                    dict(
                        time=t,
                        symbols=len(ds),
                        stale=sum(d["stale"] for d in ds),
                        approved=sum(d["verdict"] == "APPROVED" for d in ds),
                        regime=db.last("regime", "GLOBAL", t),
                        latest_report=db.last("daily", "GLOBAL", t),
                    )
                ]
            )
        return page(ds)
    raise HTTPException(404, "Unknown resource")


def authorize(authorization: str = Header(default="")):
    token = os.getenv("DISCOVERY_API_TOKEN")
    if not token or not secrets.compare_digest(authorization.encode(), ("Bearer " + token).encode()):
        raise HTTPException(403, "Local write token required")


class Params(Schema):
    tf: str = "1h"
    target: str = "up10"
    cohort: bool = False


@app.exception_handler(ValueError)
async def error(request, exc):
    return JSONResponse(status_code=422, content={"detail": str(exc)})


@app.get("/metrics", response_class=PlainTextResponse)
def metrics():
    with Store() as db:
        return "".join(
            f'discovery_records{{topic="{topic}"}} {count}\n'
            for topic, count in db.db.execute("SELECT topic,count(*) FROM journal GROUP BY topic")
        )


@app.get(BASE + "{path:path}")
def query(
    path: str,
    limit: int = Query(50, ge=1, le=250),
    offset: int = Query(0, ge=0),
    symbol: str | None = Query(None, pattern="^[A-Z0-9]{2,40}$"),
):
    with Store() as db:
        t = now()
        return dict(
            items=read(db, path, t, limit, offset, symbol),
            offset=offset,
            limit=limit,
            t=t,
            synthetic=db.control("synthetic", False),
            mode="paper",
        )


@app.post(BASE + "{path:path}", dependencies=[Depends(authorize)])
def action(path: str, params: Params = Params()):
    if params.tf not in TF or params.target not in TARGETS:
        raise HTTPException(422, "Invalid timeframe or target")
    with Store() as db:
        if path == "scanner/run":
            return {"decisions": scan(db, tf=params.tf)}
        if path == "backtests":
            return experiment(db, params.tf, params.cohort)
        if path == "research/experiments":
            r = events(db, params.tf, cohort=params.cohort)
            return {**r, "audits": audit_growth(db, now())}
        if path == "models/train":
            return train_model(db, params.target, params.tf, params.cohort)
        if path == "models/evaluate":
            return {"reconciliation": reconcile(db), "report": report(db, "weekly")}
        if path in ("paper-trading/start", "paper-trading/stop", "paper-trading/kill"):
            toggle(db, path.endswith("start"), path.endswith("kill"))
            advance(db, now())
            return portfolio(db, now())
        raise HTTPException(404)
