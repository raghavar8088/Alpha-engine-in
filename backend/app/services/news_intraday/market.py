"""The market and its sectors, read once per closed 5-minute bar and shared by all eight strategies.

NIFTY, NIFTY BANK, India VIX and the sectoral indices come from the shared stream's 5-minute
store; breadth (advances / declines) from the stream's last prices against the previous close
over the streamed universe. An index has no traded volume, so its "VWAP" here is its session
average price (time-weighted), and is labelled so.

Regime: Strong Bullish / Bullish / Sideways / Bearish / Strong Bearish from NIFTY's move since
the open, its side of the session average and breadth; a sideways market is labelled High or
Low Volatility when India VIX or NIFTY's own range says so; Insufficient Data when the bars are
not there.
"""
from __future__ import annotations

from datetime import datetime

from app.services.news_intraday import config, data, indicators as ind

SECTOR_INDICES = ("FINNIFTY", "NIFTYIT", "NIFTYAUTO", "NIFTYPHARMA", "NIFTYFMCG", "NIFTYMETAL", "NIFTYENERGY",
                  "NIFTYREALTY", "NIFTYINFRA", "NIFTYMEDIA", "NIFTYCOMMODITIES", "NIFTYCONSUMPTION",
                  "NIFTYPVTBANK", "NIFTYPSUBANK", "NIFTYBANK")


def index_view(bars: list[tuple]) -> dict:
    """Return since the open, session average price, last-3-bar momentum, ATR% - for an index."""
    if not bars:
        return {"ok": False}
    today = ind.day_key(bars[-1][0])
    day = [b for b in bars if ind.day_key(b[0]) == today]
    prev = [b for b in bars if ind.day_key(b[0]) < today]
    if not day:
        return {"ok": False}
    o = day[0][1]
    c = day[-1][4]
    twap = sum((b[2] + b[3] + b[4]) / 3 for b in day) / len(day)
    prev_close = prev[-1][4] if prev else None
    a = ind.atr([b[2] for b in bars], [b[3] for b in bars], [b[4] for b in bars])
    atr_pct = (a[-1] / c * 100) if a and a[-1] is not None and c else None
    mom3 = (c / day[-4][4] - 1) * 100 if len(day) >= 4 and day[-4][4] else None
    return {"ok": True, "open": o, "last": c, "ret_pct": round((c / o - 1) * 100, 3) if o else None,
            "chg_pct": round((c / prev_close - 1) * 100, 3) if prev_close else None,
            "gap_pct": round((o / prev_close - 1) * 100, 3) if prev_close else None,
            "twap": round(twap, 2), "vs_twap": round(c - twap, 2), "atr_pct": round(atr_pct, 4) if atr_pct else None,
            "mom3_pct": round(mom3, 3) if mom3 is not None else None, "bars_today": len(day),
            "pdh": max(b[2] for b in prev if ind.day_key(b[0]) == ind.day_key(prev[-1][0])) if prev else None,
            "pdl": min(b[3] for b in prev if ind.day_key(b[0]) == ind.day_key(prev[-1][0])) if prev else None}


def regime(nifty: dict, vix: dict, breadth: dict) -> tuple[str, str]:
    """(regime label, volatility label)."""
    if not nifty.get("ok") or (nifty.get("bars_today") or 0) < 2:
        return "Insufficient Data", "unknown"
    v_last = vix.get("last") if vix.get("ok") else None
    atrp = nifty.get("atr_pct")
    if (v_last is not None and v_last >= 20) or (atrp is not None and atrp >= 0.25):
        vol = "high"
    elif (v_last is not None and v_last <= 11) and (atrp is None or atrp <= 0.08):
        vol = "low"
    else:
        vol = "normal"
    r = nifty.get("ret_pct") or 0.0
    above = (nifty.get("vs_twap") or 0) >= 0
    ad = breadth.get("ad_ratio")
    if r >= 0.8 and above and (ad is None or ad >= 1.8):
        label = "Strong Bullish"
    elif r >= 0.25 and above:
        label = "Bullish"
    elif r <= -0.8 and not above and (ad is None or ad <= 0.55):
        label = "Strong Bearish"
    elif r <= -0.25 and not above:
        label = "Bearish"
    else:
        label = "High Volatility" if vol == "high" else "Low Volatility" if vol == "low" else "Sideways"
    return label, vol


async def breadth(symbols: list[str]) -> dict:
    from app.services.angel_stream import stream
    adv = dec = unch = 0
    for s in symbols:
        st = stream.states.get(s)
        if st is None or st.last_ltp is None or not st.prev_close:
            continue
        if st.last_ltp > st.prev_close:
            adv += 1
        elif st.last_ltp < st.prev_close:
            dec += 1
        else:
            unch += 1
    n = adv + dec + unch
    return {"advances": adv, "declines": dec, "unchanged": unch, "counted": n,
            "ad_ratio": round(adv / dec, 3) if dec else (float(adv) if adv else None)}


async def context(now: datetime) -> dict:
    """The whole market picture at `now` (closed bars only)."""
    uni = await data.universe()
    nifty = index_view(data.stream_bars("NIFTY", now))
    bank = index_view(data.stream_bars("NIFTYBANK", now))
    vix = index_view(data.stream_bars("INDIAVIX", now))
    br = await breadth(list(uni))
    label, vol = regime(nifty, vix, br)
    secs: dict[str, dict] = {}
    for name in SECTOR_INDICES:
        v = index_view(data.stream_bars(name, now))
        if v.get("ok") and v.get("ret_pct") is not None:
            secs[name] = v
    ranked = sorted(secs, key=lambda k: -(secs[k]["ret_pct"] or 0))
    for i, k in enumerate(ranked):
        secs[k]["rank"] = i + 1
        secs[k]["vs_nifty_pct"] = (round(secs[k]["ret_pct"] - nifty["ret_pct"], 3)
                                   if nifty.get("ret_pct") is not None else None)
    # sector breadth over the streamed universe
    industries, _ = await data.sectors(list(uni))
    from app.services.angel_stream import stream
    per: dict[str, list[int]] = {}
    for s in uni:
        st = stream.states.get(s)
        if st is None or st.last_ltp is None or not st.prev_close:
            continue
        idx = data.sector_index(industries.get(s))
        if idx == "NIFTY":
            continue
        per.setdefault(idx, [0, 0])[0 if st.last_ltp > st.prev_close else 1] += 1
    for k, (a, d) in per.items():
        if k in secs:
            secs[k]["advances"], secs[k]["declines"] = a, d
    return {"at": now.isoformat(), "nifty": nifty, "banknifty": bank, "vix": vix, "breadth": br,
            "regime": label, "volatility": vol, "sectors": secs, "sector_order": ranked,
            "nifty_gap_pct": nifty.get("gap_pct")}


def stock_relative(snap: dict, sector_name: str, mkt: dict) -> dict:
    """The stock against NIFTY and its sector index since the open, and whether the move is the
    company's own or its sector's."""
    r = snap.get("ret_open_pct")
    nifty_r = (mkt.get("nifty") or {}).get("ret_pct")
    sec = (mkt.get("sectors") or {}).get(sector_name) or {}
    sec_r = sec.get("ret_pct") if sector_name != "NIFTY" else nifty_r
    vs_sector = None if r is None or sec_r is None else round(r - sec_r, 3)
    vs_nifty = None if r is None or nifty_r is None else round(r - nifty_r, 3)
    kind = None
    if r is not None and sec_r is not None:
        if abs(r) >= 1.0 and abs(sec_r) < 0.5 * abs(r):
            kind = "company-specific"
        elif abs(sec_r) >= 0.6 * abs(r) and abs(sec_r) >= 0.5:
            kind = "sector-wide"
        else:
            kind = "mixed"
    nv = (mkt.get("nifty") or {}).get("vs_twap")
    return {"sector_index": sector_name, "sector_ret_pct": sec_r, "sector_rank": sec.get("rank"),
            "sectors_ranked": len(mkt.get("sector_order") or []), "nifty_ret_pct": nifty_r,
            "stock_vs_sector_pct": vs_sector, "stock_vs_nifty_pct": vs_nifty, "move_type": kind,
            "nifty_vs_vwap": nv, "regime": mkt.get("regime")}


def sector_rank_ok(rel: dict, side: int, top_n: int) -> bool | None:
    rank, n = rel.get("sector_rank"), rel.get("sectors_ranked") or 0
    if rank is None or not n:
        return None
    return rank <= top_n if side > 0 else rank > n - top_n


def minutes_of_session(now: datetime) -> int:
    loc = now.astimezone(config.IST)
    return loc.hour * 60 + loc.minute
