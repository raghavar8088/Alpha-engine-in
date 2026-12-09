"""The two scores, kept apart: how much the NEWS matters, and whether the CHART confirms it.

News impact (0-100):  source 15 · materiality 25 · freshness 15 · directional clarity 15 ·
                      unexpectedness 10 · evidence 10 · independent corroboration 10
Technical (0-100):    trend 20 · volume 20 · price action 20 · momentum 15 · sector strength 10 ·
                      market alignment 10 · liquidity 5

Each technical group is ONE confirmation: correlated indicators (EMA 9/20/50, VWAP, Supertrend)
share their group's points instead of stacking up separate ones. A check whose data is missing
scores nothing and shows grey ("na"); it is never assumed to pass. A high total never overrides
a mandatory gate - the strategies check those separately.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.services.news_intraday import config

IST = config.IST

# ── timing and freshness ────────────────────────────────────────────────────────────


def _hm(s: str) -> tuple[int, int]:
    h, m = s.split(":")
    return int(h), int(m)


def at_ist(day, hhmm: str) -> datetime:
    """The UTC instant of HH:MM IST on `day` (a date)."""
    h, m = _hm(hhmm)
    return datetime(day.year, day.month, day.day, h, m, tzinfo=IST).astimezone(timezone.utc)


def timing(disseminated: datetime, is_trading_day, next_trading_day) -> tuple[str, str]:
    """(timing, session day ISO) - the session in which this news can first be traded.

    intraday          disseminated during a session (09:15-15:30): that session
    overnight         00:00-09:15 of a trading day: that day's session
    previous_evening  after 15:30 on a trading day: the next session
    weekend_holiday   on a closed day: the next session"""
    local = disseminated.astimezone(IST)
    d = local.date()
    hhmm = local.strftime("%H:%M")
    if is_trading_day(d):
        if hhmm < config.SESSION_OPEN:
            return "overnight", d.isoformat()
        if hhmm < config.SESSION_CLOSE:
            return "intraday", d.isoformat()
        return "previous_evening", next_trading_day(d).isoformat()
    return "weekend_holiday", next_trading_day(d).isoformat()


def age_minutes(disseminated: datetime, now: datetime) -> float:
    return max(0.0, (now - disseminated).total_seconds() / 60.0)


def freshness(ev_timing: str, session_day: str, disseminated: datetime, now: datetime,
              gates: dict) -> tuple[float, str, bool]:
    """(fraction 0-1, bucket label, expired) of a news item AT `now`."""
    today = now.astimezone(IST).date().isoformat()
    if session_day < today:
        return 0.0, "expired", True
    if ev_timing == "intraday":
        age = age_minutes(disseminated, now)
        if age > float(gates.get("intraday_window_min", 90)):
            return 0.0, "expired", True
        for upto, frac, label in ((5, 1.0, "0-5 min"), (15, 0.8, "5-15 min"), (30, 0.6, "15-30 min"),
                                  (60, 0.4, "30-60 min"), (180, 0.2, "1-3 hours")):
            if age < upto:
                return frac, label, False
        return 0.0, "expired", True
    # overnight news: tradeable from the open until the overnight window closes
    if session_day == today:
        until = now.astimezone(IST).strftime("%H:%M") > str(gates.get("overnight_entry_until", "11:00"))
        if until:
            return 0.0, "expired", True
    frac, label = {"overnight": (0.9, "overnight"), "previous_evening": (0.8, "previous evening"),
                   "weekend_holiday": (0.6, "weekend/holiday")}.get(ev_timing, (0.5, ev_timing))
    return frac, label, False


# ── news impact score ───────────────────────────────────────────────────────────────

def news_score(cls: dict, *, reliability: float, freshness_frac: float, independent_sources: int) -> dict:
    """The 0-100 news impact score from a classification's 0-1 parts. Corroboration counts
    INDEPENDENT sources beyond the first: the same filing re-published elsewhere is not one."""
    w = config.NEWS_WEIGHTS
    corro = 0.0 if independent_sources <= 0 else 0.6 if independent_sources == 1 else 1.0
    parts = {
        "source": w["source"] * max(0.0, min(1.0, reliability)),
        "materiality": w["materiality"] * float(cls.get("materiality") or 0),
        "freshness": w["freshness"] * max(0.0, min(1.0, freshness_frac)),
        "clarity": w["clarity"] * float(cls.get("clarity") or 0),
        "unexpected": w["unexpected"] * float(cls.get("unexpected") or 0),
        "evidence": w["evidence"] * float(cls.get("evidence") or 0),
        "corroboration": w["corroboration"] * corro,
    }
    # a news item with no direction cannot be acted on, whatever its size
    direction = cls.get("direction")
    total = round(sum(parts.values()), 1)
    notes = []
    if direction is None:
        notes.append("direction unclear: the news cannot qualify a trade")
    elif direction == 0:
        notes.append("neutral news: it cannot qualify a trade")
    if independent_sources <= 0:
        notes.append("no independent source connected: corroboration scores 0 (repeats are not corroboration)")
    return {"total": total, "class": config.news_class(total),
            "parts": {k: round(v, 2) for k, v in parts.items()},
            "max": dict(w), "notes": notes}


# ── technical confirmation score ────────────────────────────────────────────────────

def _check(group: str, name: str, ok: bool | None, value, need: str, pts: float, wait: bool = False) -> dict:
    status = "na" if ok is None else "pass" if ok else ("wait" if wait else "fail")
    return {"group": group, "name": name, "status": status, "value": value, "need": need,
            "points": pts if ok else 0.0, "max": pts}


def _gt(a, b):
    return None if a is None or b is None else a > b


def _lt(a, b):
    return None if a is None or b is None else a < b


def tech_score(s: dict, side: int, mkt: dict | None, liq: dict | None, level: tuple[str, float | None] | None
               ) -> dict:
    """Score the last bar for a LONG (side +1) or SHORT (-1). `level`: the strategy's breakout
    level (name, price) for the price-action group. Returns the total, the groups and every check."""
    mkt = mkt or {}
    liq = liq or {}
    W = config.TECH_WEIGHTS
    c = s.get("c")
    checks: list[dict] = []
    up = side > 0

    def aligned(a, b):
        return _gt(a, b) if up else _lt(a, b)

    # trend (20): VWAP side 6, EMA9/20 5, EMA20/50 3, Supertrend 3, ADX with DI 3
    checks.append(_check("trend", "Price vs VWAP", aligned(c, s.get("vwap")), s.get("vwap"),
                         "above VWAP" if up else "below VWAP", 6))
    checks.append(_check("trend", "EMA9 vs EMA20", aligned(s.get("ema9"), s.get("ema20")),
                         [s.get("ema9"), s.get("ema20")], "EMA9 > EMA20" if up else "EMA9 < EMA20", 5))
    checks.append(_check("trend", "EMA20 vs EMA50", aligned(s.get("ema20"), s.get("ema50")),
                         [s.get("ema20"), s.get("ema50")], "EMA20 > EMA50" if up else "EMA20 < EMA50", 3))
    st = s.get("st_dir")
    checks.append(_check("trend", "Supertrend (10, 3)", None if st is None else (st == (1 if up else -1)), st,
                         "up" if up else "down", 3))
    adx, pdi, mdi = s.get("adx"), s.get("pdi"), s.get("mdi")
    adx_ok = None if adx is None or pdi is None or mdi is None else (adx >= 20 and (pdi > mdi if up else mdi > pdi))
    checks.append(_check("trend", "ADX >= 20 with DI", adx_ok, [adx, pdi, mdi],
                         "ADX >= 20, +DI > -DI" if up else "ADX >= 20, -DI > +DI", 3))

    # volume (20): cumulative RVOL 8, same-interval RVOL 6, volume vs its 20-bar mean 3, OBV 3
    rv = s.get("rvol")
    checks.append(_check("volume", "Relative volume (day so far)", None if rv is None else rv >= 1.5, rv,
                         ">= 1.5x the same time in earlier sessions", 8))
    rb = s.get("rvol_bar")
    checks.append(_check("volume", "Relative volume (this candle)", None if rb is None else rb >= 1.5, rb,
                         ">= 1.5x the same candle in earlier sessions", 6))
    vr = s.get("vol_ratio")
    checks.append(_check("volume", "Volume breakout", None if vr is None else vr >= 1.5, vr,
                         ">= 1.5x the 20-candle mean", 3))
    ob = s.get("obv_slope")
    checks.append(_check("volume", "OBV direction", None if ob is None else (ob > 0 if up else ob < 0), ob,
                         "rising" if up else "falling", 3))

    # price action (20): the strategy's level 8, strong body 4, structure 4, close position 4
    name, lvl = level or ("Breakout level", None)
    checks.append(_check("price_action", name, None if lvl is None or c is None else (c > lvl if up else c < lvl),
                         lvl, "close beyond the level", 8))
    bp = s.get("body_pct")
    body_ok = None if bp is None else (bp >= 0.55 and ((c or 0) > (s.get("o") or 0) if up else (c or 0) < (s.get("o") or 0)))
    checks.append(_check("price_action", "Strong candle body", body_ok, bp, "body >= 55% of the range, right colour", 4))
    checks.append(_check("price_action", "Higher highs / lows" if up else "Lower highs / lows",
                         bool(s.get("hh_hl") if up else s.get("lh_ll")) if s.get("bars", 0) >= 3 else None,
                         None, "the last 3 candles", 4))
    cp = s.get("close_pos")
    checks.append(_check("price_action", "Close near the extreme", None if cp is None else (cp >= 0.7 if up else cp <= 0.3),
                         cp, "top 30% of the candle" if up else "bottom 30% of the candle", 4))

    # momentum (15): RSI band 5, MACD histogram 4, ROC 3, StochRSI 3
    r = s.get("rsi")
    rsi_ok = None if r is None else ((55 <= r <= 80) if up else (20 <= r <= 45))
    checks.append(_check("momentum", "RSI(14)", rsi_ok, r, "55-80" if up else "20-45", 5))
    mh = s.get("macd_hist")
    checks.append(_check("momentum", "MACD histogram", None if mh is None else (mh > 0 if up else mh < 0), mh,
                         "> 0" if up else "< 0", 4))
    rc = s.get("roc5")
    checks.append(_check("momentum", "ROC(5)", None if rc is None else (rc > 0 if up else rc < 0), rc,
                         "> 0" if up else "< 0", 3))
    k, d = s.get("stochrsi_k"), s.get("stochrsi_d")
    st_ok = None if k is None or d is None else ((k >= d) if up else (k <= d))
    checks.append(_check("momentum", "StochRSI K vs D", st_ok, [k, d], "K >= D" if up else "K <= D", 3))

    # sector relative strength (10)
    rs_sector = mkt.get("stock_vs_sector_pct")
    rs_ok = None if rs_sector is None else (rs_sector >= 0.3 if up else rs_sector <= -0.3)
    checks.append(_check("sector_rs", "Stock vs its sector index", rs_ok, rs_sector,
                         "beating the sector by >= 0.3%" if up else "lagging the sector by >= 0.3%", 10))

    # market alignment (10): NIFTY since the open 5, NIFTY vs its VWAP 5
    nr = mkt.get("nifty_ret_pct")
    checks.append(_check("market", "NIFTY since the open", None if nr is None else (nr > -0.15 if up else nr < 0.15),
                         nr, "not falling" if up else "not rising", 5))
    nv = mkt.get("nifty_vs_vwap")
    checks.append(_check("market", "NIFTY vs its VWAP", None if nv is None else (nv >= 0 if up else nv <= 0), nv,
                         "at or above" if up else "at or below", 5))

    # liquidity (5): turnover 2, spread 2, size against volume 1
    to = liq.get("turnover_cr")
    checks.append(_check("liquidity", "Traded value", None if to is None else to >= 50, to, ">= Rs 50 crore a day", 2))
    sp = liq.get("spread_bp")
    checks.append(_check("liquidity", "Bid-ask spread", None if sp is None else sp <= 10, sp, "<= 10 bp", 2))
    abv = s.get("avg_bar_volume")
    checks.append(_check("liquidity", "Volume per candle", None if abv is None else abv >= 5000, abv,
                         ">= 5,000 shares a candle", 1))

    groups: dict[str, dict] = {}
    for g, w in W.items():
        rows = [x for x in checks if x["group"] == g]
        mx = sum(x["max"] for x in rows) or 1.0
        got = sum(x["points"] for x in rows)
        groups[g] = {"points": round(w * got / mx, 2), "max": w,
                     "available": sum(1 for x in rows if x["status"] != "na"), "checks": len(rows)}
    total = round(sum(x["points"] for x in groups.values()), 1)
    return {"total": total, "groups": groups, "checks": checks}


def entry_gate(news: float, tech: float, direction: int | None, gates: dict, strategy_min_news: float | None) -> list[str]:
    """The mandatory score gates; an empty list means they pass."""
    out = []
    need_news = max(float(gates.get("min_news_score", 70)), float(strategy_min_news or 0))
    if news < need_news:
        out.append(f"news score {news:.0f} below {need_news:.0f}")
    if tech < float(gates.get("min_tech_score", 70)):
        out.append(f"technical score {tech:.0f} below {float(gates.get('min_tech_score', 70)):.0f}")
    if direction not in (1, -1):
        out.append("no clear direction")
    return out


def minutes_between(a: datetime, b: datetime) -> float:
    return (b - a) / timedelta(minutes=1)
