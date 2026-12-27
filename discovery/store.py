"""Event-time storage. Append predictions once and join later outcomes by key."""

from __future__ import annotations
import json
import os
import sqlite3
import time
import hashlib
from pathlib import Path
from typing import Any
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

ROOT = Path(__file__).resolve().parents[1]
CFG = {p.stem: yaml.safe_load(p.read_text()) for p in sorted((ROOT / "config/v2").glob("*.yaml"))}
TF = {"1m": 60, "5m": 300, "15m": 900, "30m": 1800, "1h": 3600, "4h": 14400, "1d": 86400, "1w": 604800}
VN = ZoneInfo("Asia/Ho_Chi_Minh")


def now() -> int:
    return int(time.time())


def utc(t: int) -> str:
    return datetime.fromtimestamp(t, timezone.utc).isoformat()


def encode(x: Any) -> str:
    return json.dumps(x, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def digest(x: Any) -> str:
    return hashlib.sha256(encode(x).encode()).hexdigest()[:20]


def safe_mode() -> None:
    if os.getenv("TRADING_MODE", "paper") != "paper" or any(
        os.getenv(k, "false").lower() not in ("false", "0")
        for k in ("LIVE_TRADING_ENABLED", "REAL_ORDER_EXECUTION", "AUTO_MODEL_PROMOTION")
    ):
        raise ValueError("Only paper trading and manual model review are supported")
    if os.getenv("DISCOVERY_ENABLED", "true").lower() != "true":
        raise ValueError("Discovery disabled")


class Schema(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Bar(Schema):
    symbol: str = Field(pattern="^[A-Z0-9]{2,40}$")
    tf: str
    t: int = Field(gt=0)
    available: int
    provider: str = "binance"
    o: float = Field(gt=0)
    h: float = Field(gt=0)
    l: float = Field(gt=0)  # noqa: E741
    c: float = Field(gt=0)
    v: float = Field(ge=0)
    q: float | None = Field(default=None, ge=0)
    trades: int | None = Field(default=None, ge=0)
    buy: float | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def valid(self):
        if (
            self.tf not in TF
            or self.available < self.t
            or self.h < max(self.o, self.c)
            or self.l > min(self.o, self.c)
            or (self.buy is not None and self.buy > self.v)
        ):
            raise ValueError("Invalid candle")
        return self


class Event(Schema):
    symbol: str = Field(pattern="^[A-Z0-9]{2,40}$")
    event_time: int = Field(gt=0)
    available_at: int
    source: str
    fields: dict[str, float | str | bool | None]
    verified: bool = False
    reliability: float = Field(default=0, ge=0, le=1)
    published: int | None = None
    url: str | None = None
    horizon_hours: int | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def valid(self):
        if self.available_at < max(self.event_time, self.published or 0):
            raise ValueError("Future observation")
        return self


DDL = """
CREATE TABLE IF NOT EXISTS bars(
 provider TEXT, symbol TEXT, tf TEXT, t INTEGER, available INTEGER,
 o REAL,h REAL,l REAL,c REAL,v REAL,q REAL,trades INTEGER,buy REAL,
 PRIMARY KEY(provider,symbol,tf,t)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS bar_times ON bars(provider,tf,t);
CREATE INDEX IF NOT EXISTS bar_venues ON bars(symbol,tf,t);
CREATE TABLE IF NOT EXISTS journal(
 topic TEXT, symbol TEXT, t INTEGER, available INTEGER CHECK(available>=t), tag TEXT,
 data TEXT NOT NULL CHECK(json_valid(data)), PRIMARY KEY(topic,symbol,t,tag)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS journal_time ON journal(topic,t DESC);
CREATE TABLE IF NOT EXISTS jobs(name TEXT PRIMARY KEY, last INTEGER, detail TEXT);
CREATE TABLE IF NOT EXISTS positions(id TEXT PRIMARY KEY,symbol TEXT, book TEXT, state TEXT, data TEXT);
CREATE UNIQUE INDEX IF NOT EXISTS position_active ON positions(symbol,book) WHERE state IN ('ACTIVE','PENDING');
CREATE TABLE IF NOT EXISTS control(name TEXT PRIMARY KEY,value TEXT);
CREATE TRIGGER IF NOT EXISTS immutable_journal BEFORE UPDATE ON journal
BEGIN SELECT RAISE(ABORT,'immutable journal'); END;
CREATE TABLE IF NOT EXISTS due(id TEXT, symbol TEXT, decision INTEGER, tag TEXT, hours INTEGER, next INTEGER, PRIMARY KEY(id,hours)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS due_date ON due(next);
PRAGMA user_version=2;
"""


class Store:
    def __init__(self, path=None):
        safe_mode()
        self.path = str(path or os.getenv("DISCOVERY_DB") or ROOT / "data/discovery/local.sqlite")
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path, timeout=20)
        self.db.row_factory = sqlite3.Row
        tables = {
            r[0]
            for r in self.db.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            )
        }
        if tables and not {"bars", "journal", "control"}.issubset(tables):
            self.db.close()
            raise ValueError("Use a separate discovery database")
        if self.db.execute("PRAGMA user_version").fetchone()[0] > 2:
            self.db.close()
            raise ValueError("Unsupported future schema")
        self.db.execute("PRAGMA journal_mode=WAL")
        if self.db.execute("PRAGMA user_version").fetchone()[0] < 2:
            self.db.executescript(DDL)
            with self.db:
                for row in self.rows("decision", limit=-1):
                    if row.get("price") and "id" in row:
                        self.db.executemany(
                            "INSERT OR IGNORE INTO due VALUES(?,?,?,?,?,?)",
                            [
                                (row["id"], row["symbol"], row["t"], row["tag"], h, row["t"] + 3600 * h)
                                for h in CFG["scanner"]["horizons"]
                            ],
                        )

        self.db.execute("CREATE INDEX IF NOT EXISTS bar_venues ON bars(symbol,tf,t)")

    def __enter__(self):
        return self

    def __exit__(self, typ, *args):
        if typ is None:
            self.db.commit()
        else:
            self.db.rollback()
        self.db.close()

    def control(self, key, default=None):
        row = self.db.execute("SELECT value FROM control WHERE name=?", (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def set(self, key, value):
        self.db.execute("INSERT OR REPLACE INTO control VALUES (?,?)", (key, encode(value)))

    def put(self, topic, symbol, t, data, tag="", available=None):
        a = t if available is None else available
        if a < t:
            raise ValueError("Backdated availability")
        return self.db.execute(
            "INSERT OR IGNORE INTO journal VALUES(?,?,?,?,?,?)",
            (topic, symbol, int(t), int(a), str(tag), encode(data)),
        ).rowcount

    def rows(self, topic, until=None, symbol=None, limit=100, tag=None, since=0, offset=0):
        at = now() if until is None else int(until)
        where = "topic=? AND t BETWEEN ? AND ? AND available<=?"
        args = [topic, since, at, at]
        for col, val in [("symbol", symbol), ("tag", tag)]:
            if val is not None:
                where += f" AND {col}=?"
                args.append(str(val))
        for r in self.db.execute(
            f"SELECT * FROM journal WHERE {where} ORDER BY t DESC,symbol,tag LIMIT ? OFFSET ?",
            (*args, limit, offset),
        ):
            yield {
                **json.loads(r["data"]),
                "symbol": r["symbol"],
                "t": r["t"],
                "available_at": r["available"],
                "tag": r["tag"],
            }

    def last(self, topic, symbol, t, tag=None):
        return next(self.rows(topic, t, symbol, 1, tag), None)

    def bars(self, symbol, tf, t, limit=200, provider="binance", start=0):
        rows = self.db.execute(
            "SELECT * FROM bars WHERE provider=? AND symbol=? AND tf=? AND t BETWEEN ? AND ? AND available<=? ORDER BY t DESC LIMIT ?",
            (provider, symbol, tf, start, t, t, limit),
        )
        return [dict(x) for x in rows][::-1]

    def ingest(self, bars: list[Bar]) -> int:
        data = [
            (b.provider, b.symbol, b.tf, b.t, b.available, b.o, b.h, b.l, b.c, b.v, b.q, b.trades, b.buy)
            for b in bars
        ]
        return self.db.executemany(
            "INSERT OR IGNORE INTO bars VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)", data
        ).rowcount

    def universe(self, t, provider="binance", include_inactive=False):
        query = """SELECT j.symbol,j.data FROM journal j JOIN
         (SELECT symbol,max(t) AS latest FROM journal WHERE topic='universe' AND t<=? AND available<=? AND tag=? GROUP BY symbol) s
         ON j.symbol=s.symbol AND j.t=s.latest WHERE j.topic='universe' AND j.tag=?"""
        result = {r[0]: json.loads(r[1]) for r in self.db.execute(query, (t, t, provider, provider))}
        return {k: v for k, v in result.items() if include_inactive or v["status"] == "TRADING"}

    def observe(self, event: Event):
        return self.put(
            "context",
            event.symbol,
            event.event_time,
            event.model_dump(),
            digest(event.model_dump()),
            event.available_at,
        )

    def coverage(self):
        rows = self.db.execute(
            "SELECT provider,symbol,tf,min(t) AS first,max(t) AS last,count(*) AS bars FROM bars GROUP BY provider,symbol,tf"
        )
        return [{**dict(r), "missing": (r["last"] - r["first"]) // TF[r["tf"]] + 1 - r["bars"]} for r in rows]


def gaps(bars, tf):
    return [(a["t"] + TF[tf], b["t"] - TF[tf]) for a, b in zip(bars, bars[1:]) if b["t"] - a["t"] != TF[tf]]


def coverage_quality(bars, tf, t):
    if not bars:
        return "missing"
    if gaps(bars, tf):
        return "gap"
    if bars[-1]["t"] + TF[tf] + CFG["scanner"]["max_delay"] < t:
        return "stale"
    return "ok"
