"""Live public data for the lab - never a key, never an account endpoint.

  Delta Exchange India websocket   order book (the best 15 levels, twice a second), every trade print with its aggressor side,
                                   mark price, funding rate + next settlement, tickers (BTCUSD, ETHUSD, XAUTUSD: open
                                   interest, spot index, quotes); reconnects with back-off, a silent socket is dropped
  Delta Exchange India REST        closed candles (BTCUSD 1m read 4 s after each minute; every timeframe at start),
                                   open-interest and funding history (OI:/FUNDING: candles), reference 5m candles
  Yahoo Finance chart API          Nasdaq-100 futures (NQ=F, 5m) and USD/INR (the INR conversion)
  CoinMetrics community API        daily on-chain metrics (MVRV, exchange flows, activity)
  mempool.space                    fees and difficulty (context)

Times are UTC epoch seconds; a candle's time is its OPEN; only closed candles are used."""

from __future__ import annotations

import asyncio
import json
import logging
import math
import time
import urllib.parse
import urllib.request

from . import config as C
from .market import MarketData

log = logging.getLogger("wmi_lab.feed")

RES = {"1m": "1m", "3m": "3m", "5m": "5m", "15m": "15m", "30m": "30m", "1h": "1h", "4h": "4h"}


# ------------------------------------------------------------------------------------------------------- REST
def _delta_get(path: str, params: dict) -> dict:
    from app.services.crypto_trading import delta as D      # the repo's paced, retrying public client
    return D._get(path, params, retries=3, timeout=20)


def rest_candles(symbol: str, res: str, start: int, end: int) -> list[list[float]]:
    """[t, o, h, l, c, v] oldest first with OPEN times in [start, end] (paged backwards, 3,990 a request)."""
    step = C.TF[res] if res in C.TF else {"1d": 86400}[res]
    out: dict[int, list] = {}
    hi = int(end)
    while hi >= start:
        lo = max(int(start), hi - 3990 * step)
        rows = _delta_get("/v2/history/candles", {"symbol": symbol, "resolution": res, "start": lo, "end": hi + step - 1}).get("result") or []
        if not rows:
            break
        for r in rows:
            t = int(r["time"])
            if start <= t <= end:
                out[t] = [t, float(r["open"]), float(r["high"]), float(r["low"]), float(r["close"]), float(r.get("volume") or 0.0)]
        if lo <= start:
            break
        hi = lo - 1
    return [out[k] for k in sorted(out)]


def _http_json(url: str, timeout: int = 20) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": C.HTTP_UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def yahoo_bars(symbol: str, interval: str = "5m", rng: str = "5d") -> tuple[list[list[float]], dict]:
    url = C.YAHOO_CHART.format(sym=urllib.parse.quote(symbol)) + f"?interval={interval}&range={rng}"
    j = _http_json(url)
    res = ((j.get("chart") or {}).get("result") or [None])[0] or {}
    ts = res.get("timestamp") or []
    q = (((res.get("indicators") or {}).get("quote")) or [{}])[0]
    rows = []
    for i, t in enumerate(ts):
        vals = [q.get(k, [None] * len(ts))[i] for k in ("open", "high", "low", "close", "volume")]
        if any(v is None for v in vals[:4]):
            continue
        rows.append([int(t), *(float(v or 0.0) for v in vals)])
    return rows, res.get("meta") or {}


def coinmetrics(days: int = 400) -> list[dict]:
    start = time.strftime("%Y-%m-%d", time.gmtime(time.time() - days * 86400))
    url = (f"{C.COINMETRICS}?assets=btc&metrics={','.join(C.ONCHAIN_METRICS)}&frequency=1d&start_time={start}"
           f"&page_size=1000")
    out = []
    while url and len(out) < 5000:
        j = _http_json(url, timeout=30)
        out.extend(j.get("data") or [])
        url = j.get("next_page_url")
    return out


def mempool() -> dict:
    fees = _http_json(f"{C.MEMPOOL}/fees/recommended")
    diff = _http_json(f"{C.MEMPOOL}/difficulty-adjustment")
    return {"fees_sat_vb": fees, "difficulty_change_pct": diff.get("difficultyChange"),
            "remaining_blocks": diff.get("remainingBlocks"), "progress_pct": diff.get("progressPercent")}


# ------------------------------------------------------------------------------ Delta's channels since 22 Dec 2026
# On that day the old address switched its order-book channel off and refused the lab's whole subscription with it. The public channels have an
# address of their own now, with other names and short keys (docs.delta.exchange, 14 Oct 2026). Each message is turned into the form of before,
# so everything behind Feed.handle stays as it was.

def channels() -> list[dict]:
    return [
        {"name": "ticker", "symbols": [C.SYMBOL, *C.REFERENCE_SYMBOLS]},
        {"name": "ob_l2", "symbols": [C.SYMBOL]},
        {"name": "trades", "symbols": [C.SYMBOL]},
        {"name": "mark_price", "symbols": [f"MARK:{C.SYMBOL}"]},
        {"name": "funding_rate", "symbols": [C.SYMBOL]},
    ]


def refused(m: dict) -> list[str]:
    """The channels Delta did not accept, from its answer to the subscription (or its plain error)."""
    if m.get("type") == "error":
        return [str(m.get("message") or "error")[:120]]
    return [f"{c.get('name')}: {c['error']}"[:120] for c in m.get("channels") or [] if c.get("error")]


def old_form(m: dict) -> dict:
    k, sym = m.get("type"), m.get("sy")
    if k == "trades":                                     # r: the buyer's role, t = taker, m = maker
        return {"type": "all_trades", "symbol": sym, "price": m["p"], "size": m.get("s"), "timestamp": m.get("t"),
                "buyer_role": {"t": "taker", "m": "maker"}[m["r"]]}
    if k == "ob_l2":
        return {"type": "l2_orderbook", "symbol": sym, "timestamp": m.get("lts") or m.get("ts"),
                "buy": [{"limit_price": x[0], "size": x[1]} for x in m.get("b") or []],
                "sell": [{"limit_price": x[0], "size": x[1]} for x in m.get("a") or []]}
    if k == "mark_price" and "p" in m:
        return {"type": k, "symbol": sym, "price": m["p"]}
    if k == "funding_rate" and "fr" in m:
        return {"type": k, "symbol": sym, "funding_rate": m["fr"], "next_funding_realization": m.get("nfr")}      # a predicted rate is no longer sent
    if k == "ticker":
        d = (m.get("d") or [{}])[0]
        oi, q, px, to = d.get("oi") or [None, None], d.get("q") or [None] * 4, d.get("ohlc") or [None] * 4, d.get("to") or [None, None]
        coins, mark = _f(oi[0]), _f(d.get("m"))
        coins = coins * C.CONTRACT_BTC if coins is not None and sym == C.SYMBOL else None      # open interest now comes in contracts
        return {"type": "v2/ticker", "symbol": sym, "oi": coins, "oi_contracts": oi[0], "oi_change_usd_6h": oi[1],
                "oi_value_usd": coins * mark if coins is not None and mark is not None else None, "mark_price": d.get("m"), "spot_price": m.get("sp"),
                "open": px[0], "high": px[1], "low": px[2], "close": px[3], "turnover_usd": to[1], "quotes": {"best_ask": q[0], "best_bid": q[2]}}
    return m


# -------------------------------------------------------------------------------------------------- the feed
class Feed:
    """Owns the websocket and the REST pollers; writes into MarketData and calls the engine's hooks."""

    def __init__(self, md: MarketData, on_trade=None, on_log=None):
        self.md = md
        self.on_trade = on_trade or (lambda t, px: None)
        self.on_log = on_log or (lambda level, msg, **kw: None)
        self.stop = False
        self.msgs = 0

    # ---- websocket ------------------------------------------------------------------------------------------
    async def ws_loop(self):
        import websockets
        backoff = 1.0
        while not self.stop:
            md = self.md
            try:
                async with websockets.connect(C.WS_URL, max_size=2 ** 23, ping_interval=20, ping_timeout=20,
                                              open_timeout=20, close_timeout=5) as ws:
                    await ws.send(json.dumps({"type": "enable_heartbeat"}))
                    await ws.send(json.dumps({"type": "subscribe", "payload": {"channels": channels()}}))
                    while not self.stop:
                        raw = await asyncio.wait_for(ws.recv(), C.WS_SILENCE_S)
                        md.ws["last_msg"] = time.time()
                        self.msgs += 1
                        m = json.loads(raw)
                        if m.get("type") in ("subscriptions", "error"):
                            no = refused(m)          # a refused channel is a lost feed, never a quiet one: from 22 Dec to 1 Jan it went unseen
                            if no:
                                raise RuntimeError("Delta refused " + "; ".join(no))
                            md.ws.update(connected=True, since=time.time(), error=None)
                            md.flow.connected(time.time())
                            self.on_log("info", "websocket connected and subscribed")
                            backoff = 1.0
                            continue
                        try:
                            self.handle(old_form(m))
                        except Exception as exc:  # noqa: BLE001 - one bad message never kills the feed
                            log.warning("bad message: %s", exc)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001
                md.ws.update(connected=False, error=f"{type(exc).__name__}: {str(exc)[:160]}")
                md.ws["reconnects"] = int(md.ws.get("reconnects") or 0) + 1
                md.flow.lost()
                self.on_log("warn", f"websocket lost ({type(exc).__name__}); reconnecting in {backoff:.0f} s")
            md.ws["connected"] = False
            md.flow.lost()
            if self.stop:
                break
            await asyncio.sleep(backoff)
            backoff = min(60.0, backoff * 2)

    def handle(self, m: dict):
        md = self.md
        k = m.get("type")
        now = time.time()
        if k == "all_trades":
            px = float(m["price"])
            t = float(m.get("timestamp") or now * 1e6) / 1e6
            side = 1 if m.get("buyer_role") == "taker" else -1
            md.flow.trade(t, px, float(m.get("size") or 0), side)
            self.on_trade(t, px)
        elif k == "l2_orderbook":
            bids = [(float(x["limit_price"]), float(x["size"])) for x in (m.get("buy") or [])[: C.BOOK_LEVELS]]
            asks = [(float(x["limit_price"]), float(x["size"])) for x in (m.get("sell") or [])[: C.BOOK_LEVELS]]
            md.book.set(bids, asks, float(m.get("timestamp") or now * 1e6) / 1e6, recv=now)
        elif k == "mark_price":
            if m.get("price") is not None:
                md.mark = float(m["price"])
        elif k == "funding_rate":
            if m.get("funding_rate") is not None:
                md.funding_rate = float(m["funding_rate"])
            nf = m.get("next_funding_realization")
            if nf:
                md.next_funding_t = int(int(nf) // 1_000_000)
            md.predicted_funding = m.get("predicted_funding_rate")
        elif k == "v2/ticker":
            sym = m.get("symbol")
            tk = {"oi": _f(m.get("oi")), "oi_contracts": _f(m.get("oi_contracts")), "oi_value_usd": _f(m.get("oi_value_usd")),
                  "mark": _f(m.get("mark_price")), "spot": _f(m.get("spot_price")), "close": _f(m.get("close")),
                  "funding_rate": _f(m.get("funding_rate")), "volume": _f(m.get("volume")), "turnover_usd": _f(m.get("turnover_usd")),
                  "high": _f(m.get("high")), "low": _f(m.get("low")), "open": _f(m.get("open")),
                  "bid": _f((m.get("quotes") or {}).get("best_bid")), "ask": _f((m.get("quotes") or {}).get("best_ask")),
                  "oi_change_usd_6h": _f(m.get("oi_change_usd_6h"))}
            if sym == C.SYMBOL:
                md.ticker = tk
                md.ticker_t = now
                if md.funding_rate is None and tk["funding_rate"] is not None:
                    md.funding_rate = tk["funding_rate"]
            elif sym in md.refs:
                md.refs[sym]["ticker"] = tk
                md.refs[sym]["t"] = now
        elif k == "all_trades_snapshot":
            tr = m.get("trades") or []
            if tr and md.flow.last_px is None:
                md.flow.last_px = float(tr[0]["price"])
                md.flow.last_t = float(tr[0]["timestamp"]) / 1e6


def _f(v):
    try:
        x = float(v)
        return x if math.isfinite(x) else None
    except (TypeError, ValueError):
        return None
