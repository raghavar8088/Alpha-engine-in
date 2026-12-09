"""Paper fills - how an entry or an exit is priced. Pure functions plus one quote fetch.

ENTRY  priced against a quote RECEIVED AFTER the decision (never the decision bar's close):
       - an Angel FULL quote with a five-level book: the order walks the visible levels on the
         side it takes (a buy lifts the asks, a sell hits the bids). It is a marketable limit
         order at the deepest visible price: whatever the visible book cannot fill stays
         unfilled (a partial fill), and an empty side is no fill at all;
       - otherwise the stream's last price (fresh, received after the decision) moved against
         the trader by the measured cost of a market order in that liquidity band
         (intraday_fills.slippage_bp, which already contains the half-spread).
       One or the other - never both, so the spread is never paid twice.
EXITS  a stop is a stop-market order: it fills at the stop (or at the minute's open when the
       price opened through it) and then pays the market-order cost once. A target is a resting
       limit order: it fills at the target, no slippage. When one minute reaches both, the stop
       is assumed first (intraday_fills.scan_exit, the rule every intraday desk here shares).
       A time / limit / square-off exit is a market order against a fresh quote, priced like an
       entry, except that it must close everything: a part beyond the visible book is priced at
       the worst visible level moved once more by the market-order cost.
FEES   NSE cash intraday, angel_fees.round_trip(..., "INTRADAY"), with Angel's current
       brokerage (0.1% an order, min Rs 5, max Rs 20; verified 15 Oct 2026, the same rule the
       Focus Five desk uses). Charges are computed once, on the round trip, at the close.
"""
from __future__ import annotations

import math
from datetime import datetime

from app.services.news_intraday import config, data


def fee_model(entry: float, exit_price: float, qty: int, side: str = "BUY") -> tuple[float, dict]:
    from app.services.angel_fees import GST_RATE, round_trip
    if qty <= 0:
        return 0.0, {}
    fb = round_trip(entry, exit_price, qty, side=side, product="INTRADAY")
    fb.brokerage = sum(min(20.0, max(5.0, price * qty * 0.001)) for price in (entry, exit_price))
    fb.gst = GST_RATE * (fb.brokerage + fb.exchange_txn + fb.sebi + fb.ipft)
    return round(fb.total, 2), fb.as_dict()


def fee_total(entry: float, exit_price: float, qty: int, side: str = "BUY") -> float:
    return fee_model(entry, exit_price, qty, side)[0]


def slippage_bp(turnover_cr: float | None, notional: float | None) -> float:
    from app.services.intraday_fills import slippage_bp as sb
    return sb(turnover_cr, notional)


def adverse(price: float, side: str, bp: float, opening: bool) -> float:
    """`side` is the POSITION's side ("BUY" long, "SELL" short)."""
    buying = (side == "BUY") == opening
    return price * (1 + bp / 1e4) if buying else price * (1 - bp / 1e4)


def walk(levels: list[list], qty: int) -> tuple[int, float | None, int]:
    """(filled qty, average price, levels used) against [[price, quantity], ...] best first."""
    left, cost, used, filled = qty, 0.0, 0, 0
    for px, q in levels or []:
        if left <= 0:
            break
        if not px or not q or q <= 0:
            continue
        take = min(left, int(q))
        cost += take * float(px)
        filled += take
        left -= take
        used += 1
    return filled, (cost / filled if filled else None), used


def spread_bp(q: dict | None) -> float | None:
    if not q or not q.get("bid") or not q.get("ask"):
        return None
    mid = (q["bid"] + q["ask"]) / 2
    return round((q["ask"] - q["bid"]) / mid * 1e4, 2) if mid > 0 else None


def entry_fill(q: dict, side: str, qty: int, slip_bp: float) -> dict:
    """Price an entry of `qty` against quote `q` (side "BUY" long / "SELL" short)."""
    book = q.get("depth_sell") if side == "BUY" else q.get("depth_buy")
    if q.get("source") == "angel_full" and book:
        filled, avg, used = walk(book, qty)
        if not filled:
            return {"filled": 0, "price": None, "method": "depth", "reason": "empty book"}
        ref = q.get("ltp")
        eff = None if not ref else round((avg / ref - 1) * 1e4 * (1 if side == "BUY" else -1), 2)
        return {"filled": filled, "price": round(avg, 4), "method": "depth", "levels": used,
                "partial": filled < qty, "requested": qty, "ref_price": ref, "effective_bp": eff,
                "spread_bp": spread_bp(q)}
    if q.get("source") == "angel_full" and not book:
        return {"filled": 0, "price": None, "method": "depth", "reason": "no orders on the side to take"}
    ltp = float(q["ltp"])
    px = adverse(ltp, side, slip_bp, opening=True)
    return {"filled": qty, "price": round(px, 4), "method": "ltp+slippage", "levels": 0, "partial": False,
            "requested": qty, "ref_price": ltp, "effective_bp": round(slip_bp, 2), "spread_bp": None}


def market_exit_fill(q: dict, side: str, qty: int, slip_bp: float) -> dict:
    """Price closing `qty` of a position (side "BUY" long -> sells into the bids)."""
    book = q.get("depth_buy") if side == "BUY" else q.get("depth_sell")
    ref = q.get("ltp")
    if q.get("source") == "angel_full" and book:
        filled, avg, used = walk(book, qty)
        if filled < qty:
            worst = float(book[-1][0])
            rest = qty - filled
            rest_px = adverse(worst, side, slip_bp, opening=False)
            avg = ((avg or 0) * filled + rest_px * rest) / qty
            filled = qty
            method = "depth+beyond-book"
        else:
            method = "depth"
        eff = None if not ref else round((avg / ref - 1) * 1e4 * (-1 if side == "BUY" else 1), 2)
        return {"filled": qty, "price": round(avg, 4), "method": method, "levels": used, "ref_price": ref,
                "effective_bp": eff, "spread_bp": spread_bp(q)}
    ltp = float(q["ltp"])
    return {"filled": qty, "price": round(adverse(ltp, side, slip_bp, opening=False), 4), "method": "ltp+slippage",
            "levels": 0, "ref_price": ltp, "effective_bp": round(slip_bp, 2), "spread_bp": None}


def stop_fill(level: float, side: str, slip_bp: float) -> float:
    return round(adverse(level, side, slip_bp, opening=False), 4)


def target_fill(level: float) -> float:
    return round(level, 4)


def quote_breach(p: dict, ltp: float) -> tuple[str, float] | None:
    """A stock without minute bars, between its 5-minute bars: a fresh quote already beyond the
    stop fills at the WORSE of the stop and that price (the stop order triggered somewhere in
    between, at a price this module did not see); beyond the target fills at the target."""
    stop, target = p["stoploss"], p.get("target")
    if p["side"] == "BUY":
        if ltp <= stop:
            return "stoploss", min(stop, ltp)
        if target is not None and ltp >= target:
            return "target", target
    else:
        if ltp >= stop:
            return "stoploss", max(stop, ltp)
        if target is not None and ltp <= target:
            return "target", target
    return None


async def fresh_quote(ins: dict, symbol: str, decided_at: datetime, now: datetime, tier_a: bool
                      ) -> tuple[dict | None, str]:
    """A quote received after `decided_at` and still fresh: the FULL quote first (it shows the
    book), else - for a streamed stock - the stream's last price."""
    got = await data.full_quotes([ins]) if ins and ins.get("token") else {}
    q = got.get(str(ins.get("token"))) if ins else None
    ok, why = data.executable(q, data.utcnow(), after=decided_at)
    if ok:
        return q, "angel_full"
    if tier_a:
        sq = data.stream_quote(symbol, data.utcnow())
        ok2, why2 = data.executable(sq, data.utcnow(), after=decided_at)
        if ok2:
            return sq, "stream"
        return None, f"FULL quote: {why}; stream: {why2}"
    return None, f"FULL quote: {why}"


def r_multiple(p: dict, exit_price: float) -> float | None:
    risk = p.get("initial_risk_ps")
    if not risk:
        return None
    move = (exit_price - p["entry_price"]) if p["side"] == "BUY" else (p["entry_price"] - exit_price)
    return round(move / risk, 3)


def gross(p: dict, exit_price: float, qty: int | None = None) -> float:
    q = qty if qty is not None else p["qty"]
    return (exit_price - p["entry_price"]) * q if p["side"] == "BUY" else (p["entry_price"] - exit_price) * q


TICK = config.TICK
CLOSE_GRACE_S = 3       # a bar is final this long after its end (late ticks)


# ── break-even and trailing stops (both OFF unless a strategy's settings turn them on) ─────────

def rules_active(p: dict) -> bool:
    r = p.get("exit_rules") or {}
    return bool(float(r.get("breakeven_r") or 0) > 0 or float(r.get("trail_r") or 0) > 0)


def tightened_stop(p: dict, best: float, stop: float) -> tuple[float, str] | None:
    """The stop the position's own exit rules call for, given the best price it has reached -
    only when that is TIGHTER than `stop` (a stop never loosens). (new stop, which rule)."""
    r = p.get("exit_rules") or {}
    sign = 1 if p["side"] == "BUY" else -1
    risk_ps = float(p.get("initial_risk_ps") or 0)
    if risk_ps <= 0:
        return None
    entry = float(p["entry_price"])
    run = sign * (best - entry)                      # how far it has gone the trade's way, a share
    cands: list[tuple[float, str]] = []
    be = float(r.get("breakeven_r") or 0)
    if be > 0 and run >= be * risk_ps:
        # break-even AFTER charges: entry plus the round trip's estimated charges a share
        cands.append((entry + sign * float(r.get("cost_ps") or 0), "break-even"))
    tr = float(r.get("trail_r") or 0)
    atr = float(r.get("atr") or 0)
    if tr > 0 and atr > 0 and run >= tr * risk_ps:
        cands.append((best - sign * float(r.get("trail_atr") or 1.0) * atr, "trailing"))
    if not cands:
        return None
    lvl, why = max(cands, key=lambda c: sign * c[0])
    # to a whole tick, on the tighter side: a long's stop up, a short's down - never looser than computed
    ticks = lvl / TICK
    lvl = round((math.ceil(ticks - 1e-9) if sign > 0 else math.floor(ticks + 1e-9)) * TICK, 2)
    if sign * (lvl - stop) <= 1e-9:
        return None
    return lvl, why


def walk_exit(p: dict, bars: list[tuple], bar_s: int, now_ts: float, scan) -> tuple[tuple | None, dict]:
    """Stop-first exit walk with break-even / trailing rules, one bar at a time.

    `scan` is the shared stop-first rule (intraday_fills.scan_exit), applied to each bar with the
    stop as it stood when that bar began. A bar that has CLOSED (with CLOSE_GRACE_S for late
    ticks) may then tighten the stop, and the tighter stop applies from the NEXT bar: inside a bar
    the order of its high and low is unknown, so no bar both moves the stop and is tested against
    the moved stop. A bar still forming moves nothing and is looked at again next time.
    Returns (hit or None, changes to save: stoploss, best_price, stop_moves, checked_through -
    the start of the first bar not yet final)."""
    sign = 1 if p["side"] == "BUY" else -1
    stop = float(p["stoploss"])
    best = p.get("best_price")
    moves: list[dict] = []
    hit = None
    next_start = None
    for bar in sorted(bars, key=lambda b: b[0]):
        t, h, lo = int(bar[0]), float(bar[2]), float(bar[3])
        hit = scan({**p, "stoploss": stop}, [bar])
        if hit:
            break
        if t + bar_s + CLOSE_GRACE_S > now_ts:
            break                                     # still forming: checked again next time
        next_start = t + bar_s
        ext = h if sign > 0 else lo
        best = ext if best is None else (max(best, ext) if sign > 0 else min(best, ext))
        nt = tightened_stop(p, best, stop)
        if nt:
            moves.append({"bar_t": t, "from": stop, "to": nt[0], "rule": nt[1], "best": best})
            stop = nt[0]
    out: dict = {}
    if best is not None and best != p.get("best_price"):
        out["best_price"] = best
    if moves:
        out["stoploss"] = stop
        out["stop_moves"] = moves
    if hit is None and next_start is not None and next_start > int(p.get("checked_through") or 0):
        out["checked_through"] = next_start
    return hit, out
