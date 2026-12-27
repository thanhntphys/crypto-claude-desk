"""Explicit offline imports. Only validated scalar facts enter the ranking path."""

from pathlib import Path
from typing import Literal
from pydantic import Field
from .store import Schema, Event, now
from .features import EXTERNAL


class Listing(Schema):
    symbol: str = Field(pattern="^[A-Z0-9]{2,40}$")
    provider: Literal["binance", "okx", "bybit", "kucoin", "mexc"] = "binance"
    t: int = Field(gt=0)
    available_at: int
    status: Literal["TRADING", "SUSPENDED", "DELISTED", "MISSING", "RENAMED"]
    successor: str | None = Field(None, pattern="^[A-Z0-9]{2,40}$")
    spot: bool = True
    tick: float | None = Field(None, gt=0)
    step: float | None = Field(None, gt=0)
    listed: int | None = None
    min_order: float = Field(0, ge=0)


def ingest_file(db, path, kind):
    added = 0
    with db.db, Path(path).open() as stream:
        for line in stream:
            if not line.strip():
                continue
            if kind == "listings":
                record = Listing.model_validate_json(line)
                if record.available_at > now():
                    raise ValueError("Future snapshot")
                added += db.put(
                    "universe",
                    record.symbol,
                    record.t,
                    record.model_dump(),
                    record.provider,
                    record.available_at,
                )
            else:
                event = Event.model_validate_json(line)
                if (
                    event.available_at > now()
                    or event.source in ("binance", "binance_perp")
                    or not set(event.fields) <= EXTERNAL | {"category", "transaction_id", "transfer_type"}
                ):
                    raise ValueError("Invalid external event")
                if {"news", "catalyst"} & event.fields.keys() and (
                    not event.url or not event.published or not event.horizon_hours
                ):
                    raise ValueError("News requires publication, URL and horizon")
                if "whale_net" in event.fields:
                    if event.fields.get("transfer_type") not in (
                        "deposit",
                        "withdrawal",
                        "trade",
                    ) or not event.fields.get("transaction_id"):
                        raise ValueError("Unclassified transfer")
                    if not db.put(
                        "transfer", event.symbol, event.event_time, {}, event.fields["transaction_id"]
                    ):
                        continue
                added += db.observe(event)
    return added
