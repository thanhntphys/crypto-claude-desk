"""Read-only public market adapters. Exchange timestamps are in milliseconds."""

import json
import time
import threading
import re
import logging
from collections.abc import Callable
import ccxt
import requests
from websockets.sync.client import connect
from .store import CFG, TF, Bar, Event, Store, now, gaps, digest, encode

LOG = logging.getLogger(__name__)
SPOT = "https://api.binance.com/api/v3/"
PERP = "https://fapi.binance.com/"
S = CFG["scanner"]


def log(event, **data):
    LOG.info(encode({"event": event, "ts": now(), **data}))


class Public:
    def __init__(self, store: Store, get=requests.get):
        self.store = store
        self.get = get
        self.next = 0.0
        self.cache: dict = {}

    def read(self, url, ttl=0, **params):
        key = digest([url, params])
        if key in self.cache and self.cache[key][0] > time.monotonic():
            return self.cache[key][1]
        for i in range(S["retries"]):
            time.sleep(max(0, self.next - time.monotonic()))
            self.next = time.monotonic() + 1 / S["requests_per_second"]
            try:
                r = self.get(url, params=params, timeout=S["timeout"])
                if r.status_code in (418, 429):
                    delay = max(1, float(r.headers.get("Retry-After", 60)))
                    self.next = time.monotonic() + delay
                    if delay > 30:
                        break
                r.raise_for_status()
                data = r.json()
                if ttl:
                    self.cache[key] = (time.monotonic() + ttl, data)
                return data
            except (requests.RequestException, ValueError):
                if i + 1 < S["retries"]:
                    time.sleep(2**i)
        self.health(url, "unavailable")
        raise RuntimeError("Public feed unavailable")

    def health(self, url, status):
        provider = url.split("/")[2] if "://" in url else url
        if status != "ok":
            from .alerts import enqueue

            enqueue(self.store, dict(provider=provider, event="outage"), now())
        log("provider", provider=provider, status=status)
        self.store.put("health", provider, now(), {"status": status}, status)
        self.store.db.commit()

    def universe(self, provider="binance"):
        found = {}
        if provider == "binance":
            spot = self.read(SPOT + "exchangeInfo", ttl=240)["symbols"]
            try:
                perps = {
                    m["baseAsset"]
                    for m in self.read(PERP + "fapi/v1/exchangeInfo", ttl=1800)["symbols"]
                    if m["status"] == "TRADING" and m["quoteAsset"] == "USDT"
                }
            except (RuntimeError, KeyError):
                perps = None
            for m in spot:
                if m["quoteAsset"] != S["quote"] or not re.fullmatch("[A-Z0-9]+", m["symbol"]):
                    continue
                filters = {f["filterType"]: f for f in m["filters"]}
                found[m["symbol"]] = dict(
                    status=m["status"],
                    spot=m.get("isSpotTradingAllowed", True),
                    futures=m["baseAsset"] in perps if perps is not None else None,
                    tick=float(filters["PRICE_FILTER"]["tickSize"]),
                    step=float(filters["LOT_SIZE"]["stepSize"]),
                    min_order=float(
                        filters.get("NOTIONAL", filters.get("MIN_NOTIONAL", {})).get("minNotional", 0)
                    ),
                    listed=m.get("onboardDate", 0) // 1000 or None,
                )
        else:
            ex = venue(provider)
            for m in ex.load_markets(reload=True).values():
                if m["spot"] and m["quote"] == S["quote"] and re.fullmatch("[A-Z0-9]+", m["base"]):
                    found[m["base"] + S["quote"]] = dict(
                        spot=True, status="TRADING" if m["active"] else "SUSPENDED", futures=None
                    )
        if not found:
            raise ValueError("Empty universe")
        ts = now()
        prev = self.store.universe(ts, provider, True)
        for symbol in set(prev) - set(found):
            found[symbol] = {**prev[symbol], "status": "MISSING"}
        for symbol, meta in found.items():
            self.store.put("universe", symbol, ts, meta, provider)
        self.health(provider, "ok")
        return self.store.universe(ts, provider)

    def backfill(self, symbol, tf, start, end, provider="binance", historical=True):
        if not re.fullmatch("[A-Z0-9]+USDT", symbol):
            raise ValueError("USDT symbol required")
        width = TF[tf]
        cursor = max(0, start - width)
        end = min(now(), end)
        total = 0
        while cursor + width <= end:
            if provider == "binance":
                page = self.read(
                    SPOT + "klines",
                    symbol=symbol,
                    interval=tf,
                    startTime=cursor * 1000,
                    endTime=end * 1000 - 1,
                    limit=1000,
                )
            else:
                page = venue(provider).fetch_ohlcv(symbol[:-4] + "/USDT", tf, cursor * 1000, 200)
            if not page:
                break
            received = now()
            bars = []
            for x in page:
                close = x[0] // 1000 + width
                if start <= close <= end:
                    bars.append(
                        Bar(
                            symbol=symbol,
                            provider=provider,
                            tf=tf,
                            t=close,
                            available=close if historical else received,
                            o=x[1],
                            h=x[2],
                            l=x[3],
                            c=x[4],
                            v=x[5],
                            q=x[7] if len(x) > 9 else None,
                            trades=x[8] if len(x) > 9 else None,
                            buy=x[9] if len(x) > 9 else None,
                        )
                    )
            if page[-1][0] // 1000 < cursor:
                raise ValueError("Provider cursor stalled")
            total += self.store.ingest(bars)
            self.store.db.commit()
            cursor = page[-1][0] // 1000 + width
        return total

    def refresh(self, symbol, tf, provider="binance"):
        end = now()
        n = CFG["features"]["lookback"]
        bars = self.store.bars(symbol, tf, end, n, provider)
        if len(bars) < n or (bars and end - bars[-1]["t"] >= n * TF[tf]):
            self.backfill(symbol, tf, end - n * TF[tf] + 1, end, provider, False)
        else:
            for a, b in gaps(bars, tf) + [(bars[-1]["t"] + TF[tf], end)]:
                if a <= b:
                    self.backfill(symbol, tf, a, b, provider, False)

    def tickers(self):
        rows = self.read(SPOT + "ticker/24hr", ttl=30)
        ts = now()
        for r in rows:
            if not re.fullmatch("[A-Z0-9]+USDT", r["symbol"]):
                continue
            b, a = float(r["bidPrice"]), float(r["askPrice"])
            if b <= 0 or a < b:
                continue
            self.store.observe(
                Event(
                    symbol=r["symbol"],
                    event_time=ts,
                    available_at=ts,
                    source="binance",
                    verified=True,
                    reliability=1,
                    fields={
                        "bid": b,
                        "ask": a,
                        "spread_bps": 10000 * (a - b) / b,
                        "volume24": float(r["quoteVolume"]),
                        "last": float(r["lastPrice"]),
                    },
                )
            )
        self.store.db.commit()

    def enrich(self, symbol, perp=True):
        book = self.read(SPOT + "depth", symbol=symbol, limit=20, ttl=30)
        fields: dict = {}
        for side in ["bids", "asks"]:
            sizes = [float(x) * float(y) for x, y in book[side]]
            if not sizes:
                raise ValueError("Empty book")
            fields[side] = sum(sizes)
            fields[side + "_max"] = max(sizes)
        ts = now()
        self.store.put("depth", symbol, ts, book)
        self.store.observe(
            Event(
                symbol=symbol,
                event_time=ts,
                available_at=ts,
                source="binance",
                verified=True,
                reliability=1,
                fields=fields,
            )
        )
        self.store.db.commit()
        if not perp:
            return
        oi = self.read(PERP + "fapi/v1/openInterest", symbol=symbol, ttl=45)
        fund = self.read(PERP + "fapi/v1/premiumIndex", symbol=symbol, ttl=45)
        ls = self.read(
            PERP + "futures/data/globalLongShortAccountRatio", symbol=symbol, period="5m", limit=1, ttl=60
        )
        k = self.read(PERP + "fapi/v1/klines", interval="1h", limit=2, symbol=symbol, ttl=45)[0]
        ts = now()
        self.store.observe(
            Event(
                symbol=symbol,
                event_time=ts,
                available_at=ts,
                source="binance_perp",
                verified=True,
                reliability=1,
                fields=dict(
                    oi=float(oi["openInterest"]),
                    funding=float(fund["lastFundingRate"]),
                    mark=float(fund["markPrice"]),
                    long_short=float(ls[0]["longShortRatio"]) if ls else None,
                    futures_cvd=2 * float(k[9]) - float(k[5]),
                ),
            )
        )
        self.store.db.commit()

    def fundamentals(self):
        base = "https://api.coingecko.com/api/v3/"
        ids = S["fundamentals"]
        for m in self.read(base + "coins/markets", ids=",".join(ids.values()), vs_currency="usd"):
            sym = next(k for k, v in ids.items() if v == m["id"])
            t = now()
            self.store.observe(
                Event(
                    symbol=sym,
                    event_time=t,
                    available_at=t,
                    source="coingecko",
                    verified=True,
                    reliability=0.85,
                    fields={
                        "cap": m.get("market_cap"),
                        "fdv": m.get("fully_diluted_valuation"),
                        "circulating": m.get("circulating_supply"),
                        "supply": m.get("total_supply"),
                    },
                )
            )
        self.store.db.commit()
        for url, key, extract in [
            (base + "global", "dominance", lambda d: d["data"]["market_cap_percentage"]["btc"]),
            (
                "https://stablecoins.llama.fi/stablecoincharts/all",
                "stablecoins",
                lambda d: d[-1]["totalCirculatingUSD"]["peggedUSD"],
            ),
        ]:
            try:
                value = float(extract(self.read(url)))
                ts = now()
                self.store.observe(
                    Event(
                        symbol="GLOBAL",
                        event_time=ts,
                        available_at=ts,
                        source=url,
                        verified=True,
                        reliability=0.85,
                        fields={key: value},
                    )
                )
                self.store.db.commit()
            except (ValueError, RuntimeError, KeyError, IndexError):
                self.health(url, "unavailable")


_VENUES: dict = {}


def venue(name):
    if name not in ("bybit", "okx", "kucoin", "mexc", "binance"):
        raise ValueError("Unsupported provider")
    if name not in _VENUES:
        _VENUES[name] = getattr(ccxt, name)({"enableRateLimit": True, "timeout": 12000})
    return _VENUES[name]


def stream_bar(msg, received):
    k = msg.get("data", msg)["k"]
    if not k["x"]:
        return None
    return Bar(
        symbol=k["s"],
        tf=k["i"],
        t=(k["T"] + 1) // 1000,
        available=received,
        o=k["o"],
        h=k["h"],
        l=k["l"],
        c=k["c"],
        v=k["v"],
        q=k["q"],
        buy=k["V"],
        trades=k["n"],
    )


def stream(path, symbols, stop: threading.Event, wake: Callable):
    streams = "/".join(f"{s.lower()}@kline_1m" for s in symbols[: S["websocket_limit"]])
    if not streams:
        return
    delay = 1
    with Store(path) as store:
        while not stop.is_set():
            try:
                with connect(
                    "wss://stream.binance.com:9443/stream?streams=" + streams,
                    open_timeout=10,
                    close_timeout=3,
                ) as ws:
                    while not stop.is_set():
                        bar = stream_bar(json.loads(ws.recv(timeout=90)), now())
                        delay = 1
                        if bar:
                            with store.db:
                                added = store.ingest([bar])
                            if added:
                                wake(bar.symbol)
            except Exception as e:
                store.db.rollback()
                Public(store).health("binance_ws", type(e).__name__)
                stop.wait(delay)
                delay = min(60, delay * 2)
