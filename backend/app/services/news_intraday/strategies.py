"""The eight strategies - deterministic rules, each one a pure function of recorded inputs.

A decision needs BOTH halves: news that qualifies (score, direction, freshness) AND a chart that
confirms it (the strategy's own trigger plus the technical score). Neither alone can confirm.

Every strategy returns the same shape - a status, the side, the checks it ran (pass / fail /
na / wait), the technical score for that side and, when confirmed, the stop, the setup identity
and the breakout level. The ENGINE then applies the account's risk limits and fills against a
fresh quote; nothing here sees an order, a quote fetched later, or anything after the bar.

Statuses (the Confirmation Scanner's words):
  BUY_CONFIRMED / SHORT_CONFIRMED   every rule and gate passed on this bar
  WAITING_CONFIRMATION              the setup is not ready (window not open, a rule not yet met)
  WAITING_BREAKOUT                  everything else in place, the level not broken yet
  INSUFFICIENT_VOLUME               the level broke without the volume the rule needs
  PRICE_OVEREXTENDED                too far beyond the level / from the open to enter now
  NEWS_EXPIRED                      outside the news item's eligibility window
  DATA_UNAVAILABLE                  bars or levels missing or stale
  REJECTED                          a hard rule fails (direction, score, short eligibility, circuit, liquidity)
  NOT_APPLICABLE                    this strategy does not trade this kind of news
"""
from __future__ import annotations

from app.services.news_intraday import config, indicators as ind, scoring
from app.services.news_intraday.market import sector_rank_ok

STATUS_LABEL = {
    "BUY_CONFIRMED": "BUY CONFIRMED", "SHORT_CONFIRMED": "SHORT CONFIRMED",
    "WAITING_CONFIRMATION": "WAITING FOR CONFIRMATION", "WAITING_BREAKOUT": "WAITING FOR BREAKOUT",
    "INSUFFICIENT_VOLUME": "INSUFFICIENT VOLUME", "NEWS_EXPIRED": "NEWS EXPIRED",
    "PRICE_OVEREXTENDED": "PRICE OVEREXTENDED", "RISK_LIMIT": "RISK LIMIT REACHED",
    "DATA_UNAVAILABLE": "DATA UNAVAILABLE", "REJECTED": "REJECTED", "NOT_APPLICABLE": "NOT APPLICABLE",
}
OVERNIGHT = ("overnight", "previous_evening", "weekend_holiday")
ORDER_CATEGORIES = ("order_win",)
POSITIVE_SECTOR_OK = 1
BAR_MAX_AGE_S = 90


def _c(name: str, ok, value=None, need: str = "", wait: bool = False) -> dict:
    status = "na" if ok is None else "pass" if ok else ("wait" if wait else "fail")
    return {"name": name, "status": status, "value": value, "need": need}


def _out(sid: str, status: str, side: int | None, checks: list[dict], reasons: list[str], **kw) -> dict:
    meta = config.BY_ID[sid]
    return {"strategy_id": sid, "version": meta["version"], "status": status, "label": STATUS_LABEL[status],
            "side": side, "checks": checks, "reasons": reasons, **kw}


def _hhmm_ge(now_hhmm: str, hhmm: str) -> bool:
    return now_hhmm >= hhmm


def _buffer(snap: dict, gates: dict) -> float:
    a = snap.get("atr") or 0.0
    return max(config.TICK, float(gates.get("stop_buffer_atr", 0.1)) * a)


def _common(sid: str, p: dict, gates: dict, ev: dict, snap: dict, now_ts: float, now_hhmm: str,
            side: int) -> tuple[str | None, list[dict], list[str]]:
    """The checks every strategy shares. Returns (blocking status or None, checks, reasons)."""
    checks: list[dict] = []
    reasons: list[str] = []
    if ev.get("expired"):
        return "NEWS_EXPIRED", [_c("News within its window", False, ev.get("fresh_label"), "eligible now")], \
            ["the news is outside its eligibility window"]
    checks.append(_c("News within its window", True, ev.get("fresh_label"), "eligible now"))
    if ev.get("correction") == "withdrawal" or ev.get("withdrawn"):
        return "REJECTED", checks + [_c("News not withdrawn", False)], ["the announcement was withdrawn"]
    if not snap or not snap.get("bars"):
        return "DATA_UNAVAILABLE", checks + [_c("5-minute bars", None, None, "present")], ["no bars for this stock"]
    age = now_ts - (snap["t"] + 300)
    fresh = age <= BAR_MAX_AGE_S
    checks.append(_c("Latest 5-minute bar is current", fresh, f"{age:.0f} s old", f"<= {BAR_MAX_AGE_S} s"))
    if not fresh:
        return "DATA_UNAVAILABLE", checks, ["the latest 5-minute bar is missing or stale"]
    if ev.get("processed_epoch") and snap["t"] + 300 <= ev["processed_epoch"]:
        # the decision bar must have CLOSED after the app received and processed the news
        return "WAITING_CONFIRMATION", checks + [_c("A bar closed after the news was processed", False, None,
                                                    "decide only on bars after receipt", wait=True)], \
            ["waiting for a bar that closes after the news was received"]
    checks.append(_c("A bar closed after the news was processed", True))
    if not _hhmm_ge(now_hhmm, "09:20"):
        return "WAITING_CONFIRMATION", checks, ["the first 5-minute bar has not closed"]
    if now_hhmm >= config.SCHEDULE["entry_cutoff"]:
        return "REJECTED", checks + [_c("Before the 14:30 entry cut-off", False, now_hhmm, "< 14:30")], \
            ["after the 14:30 entry cut-off"]
    d = ev.get("direction")
    dir_ok = d == side
    checks.append(_c("News direction", dir_ok, ev.get("direction_label"), "Bullish" if side > 0 else "Bearish"))
    if not dir_ok:
        return "NOT_APPLICABLE", checks, ["news direction does not match this side"]
    need_news = max(float(gates.get("min_news_score", 70)), float(p.get("min_news", 0)))
    ns = float(ev.get("news_score") or 0)
    checks.append(_c("News score", ns >= need_news, round(ns, 1), f">= {need_news:.0f}"))
    if ns < need_news:
        return "REJECTED", checks, [f"news score {ns:.0f} below {need_news:.0f}"]
    return None, checks, reasons


def _liquidity(gates: dict, liq: dict, extras: dict, side: int, snap: dict, checks: list[dict]) -> str | None:
    to = liq.get("turnover_cr")
    # Unknown traded value is a FAIL, not a pass: liquidity is a mandatory entry condition.
    ok = False if to is None else to >= float(gates.get("min_turnover_cr", 25))
    checks.append(_c("Traded value", ok, to, f">= Rs {gates.get('min_turnover_cr', 25)} crore a day"))
    if to is None:
        return "traded value unknown (no turnover figure for this stock)"
    if ok is False:
        return "too little traded value"
    sp = liq.get("spread_bp")
    if sp is not None:
        sok = sp <= float(gates.get("max_spread_bp", 25))
        checks.append(_c("Spread", sok, sp, f"<= {gates.get('max_spread_bp', 25)} bp"))
        if not sok:
            return "spread too wide"
    circ = extras.get("circuit") or {}
    lim = circ.get("upper") if side > 0 else circ.get("lower")
    c = snap.get("c")
    if lim and c:
        dist = (lim - c) / c * 100 if side > 0 else (c - lim) / c * 100
        cok = dist >= float(gates.get("circuit_buffer_pct", 1.0))
        checks.append(_c("Distance from the price band", cok, round(dist, 2), f">= {gates.get('circuit_buffer_pct', 1.0)}%"))
        if not cok:
            return "too close to the circuit limit"
    else:
        checks.append(_c("Distance from the price band", None, None, "band known"))
    if side < 0:
        sok = extras.get("short_ok")
        checks.append(_c("Short-eligible (F&O stock, not in the ban list)", sok, extras.get("short_reason")))
        if not sok:
            return extras.get("short_reason") or "not short-eligible"
    return None


def _extension(p: dict, gates: dict, snap: dict, side: int, level: float, checks: list[dict]) -> str | None:
    a = snap.get("atr")
    c = snap["c"]
    if a:
        ext = (c - level) / a if side > 0 else (level - c) / a
        ok = ext <= float(p.get("max_ext_atr", 0.8))
        checks.append(_c("Not extended beyond the level", ok, round(ext, 2), f"<= {p.get('max_ext_atr', 0.8)} ATR"))
        if not ok:
            return "too far beyond the level"
    else:
        checks.append(_c("Not extended beyond the level", None, None, "ATR known"))
    mv = snap.get("ret_open_pct")
    if mv is not None:
        ok = (mv if side > 0 else -mv) <= float(gates.get("max_move_from_open_pct", 7.0))
        checks.append(_c("Move from the open", ok, mv, f"<= {gates.get('max_move_from_open_pct', 7.0)}%"))
        if not ok:
            return "already moved too far from the open"
    return None


def _finish(sid: str, p: dict, gates: dict, ev: dict, snap: dict, rel: dict, liq: dict, extras: dict,
            side: int, checks: list[dict], level_name: str, level: float, stop: float, setup_id: str,
            rvol_value, rvol_need: float) -> dict:
    """The shared tail: volume, extension, liquidity, technical score, then CONFIRMED."""
    tech = scoring.tech_score(snap, side, rel, liq, (level_name, level))
    rv_ok = None if rvol_value is None else rvol_value >= rvol_need
    checks.append(_c("Relative volume", rv_ok, rvol_value, f">= {rvol_need}"))
    if not rv_ok:
        return _out(sid, "INSUFFICIENT_VOLUME" if rv_ok is False else "DATA_UNAVAILABLE", side, checks,
                    ["relative volume below the rule" if rv_ok is False else "relative volume not available"],
                    tech=tech, trigger={"level_name": level_name, "level": level})
    why = _extension(p, gates, snap, side, level, checks)
    if why:
        return _out(sid, "PRICE_OVEREXTENDED", side, checks, [why], tech=tech,
                    trigger={"level_name": level_name, "level": level})
    why = _liquidity(gates, liq, extras, side, snap, checks)
    if why:
        return _out(sid, "REJECTED", side, checks, [why], tech=tech, trigger={"level_name": level_name, "level": level})
    need_t = float(gates.get("min_tech_score", 70))
    checks.append(_c("Technical score", tech["total"] >= need_t, tech["total"], f">= {need_t:.0f}"))
    if tech["total"] < need_t:
        return _out(sid, "WAITING_CONFIRMATION", side, checks, [f"technical score {tech['total']:.0f} below {need_t:.0f}"],
                    tech=tech, trigger={"level_name": level_name, "level": level})
    c = snap["c"]
    if (side > 0 and stop >= c) or (side < 0 and stop <= c):
        return _out(sid, "REJECTED", side, checks, ["the stop would sit on the wrong side of the price"], tech=tech)
    target_r = float(p.get("target_r", gates.get("target_r", 2.0)))
    return _out(sid, "BUY_CONFIRMED" if side > 0 else "SHORT_CONFIRMED", side, checks, [], tech=tech,
                trigger={"level_name": level_name, "level": round(level, 2), "ref_close": c, "stop": round(stop, 2),
                         "target_r": target_r, "setup_id": setup_id, "bar_t": snap["t"]})


# ── the strategies ──────────────────────────────────────────────────────────────────

def news01_02(sid: str, p, gates, ev, snap, rel, liq, extras, now_ts, now_hhmm, side: int) -> dict:
    if ev.get("timing") not in OVERNIGHT:
        return _out(sid, "NOT_APPLICABLE", side, [_c("Overnight news", False, ev.get("timing"))],
                    ["trades news that arrived before the open"])
    block, checks, reasons = _common(sid, p, gates, ev, snap, now_ts, now_hhmm, side)
    if block:
        return _out(sid, block, side, checks, reasons)
    if not snap.get("or_complete"):
        return _out(sid, "WAITING_CONFIRMATION", side, checks + [_c("Opening range complete", False, None, "09:30", True)],
                    ["the 15-minute opening range is not complete"])
    lvl = snap["or_high"] if side > 0 else snap["or_low"]
    c = snap["c"]
    broke = c > lvl if side > 0 else c < lvl
    checks.append(_c("Close beyond the opening range", broke, [c, lvl], "close above the OR high" if side > 0 else
                     "close below the OR low", wait=True))
    if not broke:
        return _out(sid, "WAITING_BREAKOUT", side, checks, ["the opening range has not broken"],
                    trigger={"level_name": "Opening range", "level": lvl})
    vw, e9, e20, r = snap.get("vwap"), snap.get("ema9"), snap.get("ema20"), snap.get("rsi")
    rules = [
        _c("VWAP", None if vw is None else (c > vw if side > 0 else c < vw), vw, "above" if side > 0 else "below"),
        _c("EMA9 vs EMA20", None if e9 is None or e20 is None else (e9 > e20 if side > 0 else e9 < e20), [e9, e20],
           "EMA9 > EMA20" if side > 0 else "EMA9 < EMA20"),
        _c("RSI(14)", None if r is None else (r > p.get("rsi_min", 55) if side > 0 else r < p.get("rsi_max", 45)), r,
           f"> {p.get('rsi_min', 55)}" if side > 0 else f"< {p.get('rsi_max', 45)}"),
    ]
    vs_n, vs_s = rel.get("stock_vs_nifty_pct"), rel.get("stock_vs_sector_pct")
    known = [x for x in (vs_n, vs_s) if x is not None]
    rs = None if not known else (max(known) > 0 if side > 0 else min(known) < 0)
    rules.append(_c("Beating NIFTY or its sector" if side > 0 else "Lagging NIFTY or its sector", rs, [vs_n, vs_s]))
    checks += rules
    if any(x["status"] != "pass" for x in rules):
        return _out(sid, "WAITING_CONFIRMATION", side, checks,
                    [f"{x['name']} not met" for x in rules if x["status"] != "pass"], trigger={"level_name": "Opening range", "level": lvl})
    stop = (snap["l"] - _buffer(snap, gates)) if side > 0 else (snap["h"] + _buffer(snap, gates))
    return _finish(sid, p, gates, ev, snap, rel, liq, extras, side, checks, "Opening range", lvl, stop,
                   f"ORB15-{ev['session_day']}", snap.get("rvol"), float(p.get("rvol_min", 1.5)))


def news03(sid, p, gates, ev, snap, rel, liq, extras, now_ts, now_hhmm, side: int) -> dict:
    if ev.get("timing") != "intraday":
        return _out(sid, "NOT_APPLICABLE", side, [_c("In-session news", False, ev.get("timing"))],
                    ["trades news that arrives during the session"])
    block, checks, reasons = _common(sid, p, gates, ev, snap, now_ts, now_hhmm, side)
    if block:
        return _out(sid, block, side, checks, reasons)
    age = ev.get("age_min")
    aok = age is not None and age <= float(p.get("max_age_min", 30))
    checks.append(_c("News age", aok, None if age is None else round(age, 1), f"<= {p.get('max_age_min', 30)} min"))
    if not aok:
        return _out(sid, "NEWS_EXPIRED", side, checks, ["older than this strategy's 30-minute window"])
    hi, lo = snap.get("pre_news_high"), snap.get("pre_news_low")
    if hi is None or lo is None:
        return _out(sid, "DATA_UNAVAILABLE", side, checks + [_c("Pre-news range (3 candles)", None)],
                    ["the three candles before the news are not available"])
    lvl = hi if side > 0 else lo
    c, o = snap["c"], snap["o"]
    broke = c > lvl if side > 0 else c < lvl
    checks.append(_c("Close beyond the pre-news range", broke, [c, lvl], "", wait=True))
    if not broke:
        return _out(sid, "WAITING_BREAKOUT", side, checks, ["the pre-news range has not broken"],
                    trigger={"level_name": "Pre-news range", "level": lvl})
    body_ok = (snap.get("body_pct") or 0) >= float(p.get("body_min", 0.55)) and ((c > o) if side > 0 else (c < o))
    vw, r, mh = snap.get("vwap"), snap.get("rsi"), snap.get("macd_hist")
    rules = [
        _c("Strong confirmation candle", body_ok, snap.get("body_pct"), f"body >= {p.get('body_min', 0.55)}"),
        _c("VWAP", None if vw is None else (c > vw if side > 0 else c < vw), vw, "above" if side > 0 else "below"),
        _c("RSI and MACD momentum", None if r is None or mh is None else
           ((r > 55 and mh > 0) if side > 0 else (r < 45 and mh < 0)), [r, mh]),
    ]
    checks += rules
    if any(x["status"] != "pass" for x in rules):
        return _out(sid, "WAITING_CONFIRMATION", side, checks,
                    [f"{x['name']} not met" for x in rules if x["status"] != "pass"],
                    trigger={"level_name": "Pre-news range", "level": lvl})
    stop = (snap["l"] - _buffer(snap, gates)) if side > 0 else (snap["h"] + _buffer(snap, gates))
    return _finish(sid, p, gates, ev, snap, rel, liq, extras, side, checks, "Pre-news range", lvl, stop,
                   f"MOM-{ev.get('group_id')}", snap.get("rvol_bar"), float(p.get("rvol_min", 2.0)))


def news04(sid, p, gates, ev, snap, rel, liq, extras, now_ts, now_hhmm, side: int) -> dict:
    block, checks, reasons = _common(sid, p, gates, ev, snap, now_ts, now_hhmm, side)
    if block:
        return _out(sid, block, side, checks, reasons)
    bars = extras.get("bars") or []
    since = extras.get("bars_since_eligible") or 0
    a = snap.get("atr")
    if since < 3 or not a or len(bars) < since + 5:
        return _out(sid, "WAITING_CONFIRMATION", side, checks + [_c("An impulse, a pullback and a trigger bar", False,
                                                                    since, ">= 3 bars since the news", True)],
                    ["not enough bars since the news yet"])
    tail = ind.series_tail(bars, since + 20)
    n = len(tail["t"])
    start = n - since
    ref = tail["v"][max(0, start - 20): start]
    ref_vol = sum(ref) / len(ref) if ref else None
    imp = None
    for j in range(start, n - 2):
        vw = tail["vwap"][j]
        if vw is None or not ref_vol:
            continue
        move = (tail["c"][j] - vw) if side > 0 else (vw - tail["c"][j])
        if move >= float(p.get("impulse_atr", 0.5)) * a and tail["v"][j] >= float(p.get("impulse_rvol", 1.5)) * ref_vol:
            imp = j
            break
    checks.append(_c("Initial news move with volume", imp is not None, None, f">= {p.get('impulse_atr', 0.5)} ATR "
                     f"beyond VWAP on >= {p.get('impulse_rvol', 1.5)}x volume", wait=True))
    if imp is None:
        return _out(sid, "WAITING_CONFIRMATION", side, checks, ["no impulse move yet"])
    last = n - 1
    if last - imp > int(p.get("max_bars_after_impulse", 12)):
        return _out(sid, "REJECTED", side, checks + [_c("Pullback within the window", False, last - imp)],
                    ["the pullback took too long"])
    rej = None
    for r in range(last - 1, imp, -1):
        lo, hi, cl = tail["l"][r], tail["h"][r], tail["c"][r]
        vw, e20 = tail["vwap"][r], tail["ema20"][r]
        if vw is None or e20 is None or hi == lo:
            continue
        zone = max(vw, e20) if side > 0 else min(vw, e20)
        touch = (lo <= zone + float(p.get("touch_atr", 0.25)) * a) if side > 0 else (hi >= zone - float(p.get("touch_atr", 0.25)) * a)
        holds = (cl > vw and cl > e20) if side > 0 else (cl < vw and cl < e20)
        shape = ((cl - lo) / (hi - lo) >= 0.5) if side > 0 else ((hi - cl) / (hi - lo) >= 0.5)
        pb = tail["v"][imp + 1: r + 1]
        lighter = bool(pb) and (sum(pb) / len(pb)) <= float(p.get("pullback_vol_ratio", 0.8)) * tail["v"][imp]
        if touch and holds and shape and lighter:
            rej = r
            break
    checks.append(_c("Pullback to VWAP / EMA20 on lighter volume, rejection candle", rej is not None, None, "", True))
    if rej is None:
        return _out(sid, "WAITING_CONFIRMATION", side, checks, ["no controlled pullback and rejection yet"])
    seg = range(imp + 1, rej + 1)
    swing = min(tail["l"][k] for k in seg) if side > 0 else max(tail["h"][k] for k in seg)
    for k in range(imp + 1, last + 1):
        vw = tail["vwap"][k]
        if vw is not None and ((tail["c"][k] < vw - 0.5 * a) if side > 0 else (tail["c"][k] > vw + 0.5 * a)):
            return _out(sid, "REJECTED", side, checks + [_c("Trend intact", False)], ["the pullback broke the trend"])
    e9, e20 = tail["ema9"][last], tail["ema20"][last]
    trend_ok = None if e9 is None or e20 is None else (e9 >= e20 if side > 0 else e9 <= e20)
    checks.append(_c("Trend intact (EMA9 vs EMA20)", trend_ok, [e9, e20]))
    if trend_ok is False:
        return _out(sid, "REJECTED", side, checks, ["trend invalidated"])
    lvl = tail["h"][rej] if side > 0 else tail["l"][rej]
    cl = tail["c"][last]
    broke = cl > lvl if side > 0 else cl < lvl
    checks.append(_c("Break of the rejection candle", broke, [cl, lvl], "", wait=True))
    if not broke:
        return _out(sid, "WAITING_BREAKOUT", side, checks, ["waiting for the rejection candle to break"],
                    trigger={"level_name": "Rejection candle", "level": lvl})
    pbv = [tail["v"][k] for k in seg]
    renewed = tail["v"][last] / (sum(pbv) / len(pbv)) if pbv and sum(pbv) > 0 else None
    stop = (swing - _buffer(snap, gates)) if side > 0 else (swing + _buffer(snap, gates))
    return _finish(sid, p, gates, ev, snap, rel, liq, extras, side, checks, "Rejection candle", lvl, stop,
                   f"PB-{tail['t'][rej]}", None if renewed is None else round(renewed, 3), 1.2)


def news05(sid, p, gates, ev, snap, rel, liq, extras, now_ts, now_hhmm, side: int) -> dict:
    if ev.get("category") != "results":
        return _out(sid, "NOT_APPLICABLE", side, [_c("Quarterly results", False, ev.get("category"))],
                    ["trades quarterly results only"])
    fig = (ev.get("figures") or {})
    if ev.get("direction") not in (1, -1):
        return _out(sid, "REJECTED", side, [_c("Results with a clear direction", False, fig.get("note"))],
                    ["ambiguous or unconfirmed results are skipped"])
    block, checks, reasons = _common(sid, p, gates, ev, snap, now_ts, now_hhmm, side)
    if block:
        return _out(sid, block, side, checks, reasons)
    checks.append(_c("Results confirmed from reported figures", True, fig.get("source")))
    if ev.get("timing") in OVERNIGHT:
        if not snap.get("or_complete"):
            return _out(sid, "WAITING_CONFIRMATION", side, checks + [_c("15 minutes of price discovery", False, None,
                                                                        "09:30", True)], ["price discovery not complete"])
        lvl = snap["or_high"] if side > 0 else snap["or_low"]
        lvl_name = "Opening range"
    else:
        if (snap.get("bars_since_news") or 0) < 3:
            return _out(sid, "WAITING_CONFIRMATION", side, checks + [_c("15 minutes of price discovery", False,
                                                                        snap.get("bars_since_news"), "3 bars", True)],
                        ["price discovery not complete"])
        lvl = snap.get("pre_news_high") if side > 0 else snap.get("pre_news_low")
        lvl_name = "Pre-results range"
        if lvl is None:
            return _out(sid, "DATA_UNAVAILABLE", side, checks, ["no pre-results range"])
    c = snap["c"]
    agree = (snap.get("ret_open_pct") or 0) > 0 if side > 0 else (snap.get("ret_open_pct") or 0) < 0
    checks.append(_c("Price agrees with the results", agree, snap.get("ret_open_pct")))
    broke = c > lvl if side > 0 else c < lvl
    checks.append(_c("Breakout of the discovery range", broke, [c, lvl], "", wait=True))
    if not agree:
        return _out(sid, "WAITING_CONFIRMATION", side, checks, ["price does not agree with the results yet"])
    if not broke:
        return _out(sid, "WAITING_BREAKOUT", side, checks, ["the discovery range has not broken"],
                    trigger={"level_name": lvl_name, "level": lvl})
    vw = snap.get("vwap")
    vs_s = rel.get("stock_vs_sector_pct")
    rules = [_c("VWAP", None if vw is None else (c > vw if side > 0 else c < vw), vw),
             _c("Against its sector", None if vs_s is None else (vs_s > 0 if side > 0 else vs_s < 0), vs_s)]
    checks += rules
    if any(x["status"] != "pass" for x in rules):
        return _out(sid, "WAITING_CONFIRMATION", side, checks, [f"{x['name']} not met" for x in rules if x["status"] != "pass"])
    swing = snap.get("swing_low") if side > 0 else snap.get("swing_high")
    stop = (swing - _buffer(snap, gates)) if side > 0 else (swing + _buffer(snap, gates))
    return _finish(sid, p, gates, ev, snap, rel, liq, extras, side, checks, lvl_name, lvl, stop,
                   f"RES-{ev.get('group_id')}", snap.get("rvol"), float(p.get("rvol_min", 1.5)))


def news06(sid, p, gates, ev, snap, rel, liq, extras, now_ts, now_hhmm, side: int) -> dict:
    if ev.get("category") not in ORDER_CATEGORIES:
        return _out(sid, "NOT_APPLICABLE", side, [_c("Verified order or contract award", False, ev.get("category"))],
                    ["trades verified order wins only"])
    fig = ev.get("figures") or {}
    pct = fig.get("pct_of_ttm_revenue")
    need = float(p.get("min_order_pct_revenue", 5.0))
    size_ok = None if pct is None else pct >= need
    if size_ok is not True:
        return _out(sid, "REJECTED", side, [_c("Order value vs annual revenue", size_ok, pct, f">= {need}%")],
                    ["the order is not sized against revenue" if pct is None else "the order is small against revenue"])
    block, checks, reasons = _common(sid, p, gates, ev, snap, now_ts, now_hhmm, side)
    if block:
        return _out(sid, block, side, checks, reasons)
    checks.append(_c("Order value vs annual revenue", True, pct, f">= {need}%"))
    nb = int(p.get("consol_bars", 4))
    a = snap.get("atr")
    # the consolidation is read in today's session only (never across the overnight gap)
    today_bars = [b for b in (extras.get("bars") or []) if ind.day_key(int(b[0])) == ind.day_key(int(snap["t"]))]
    if not a:
        return _out(sid, "DATA_UNAVAILABLE", side, checks, ["no ATR for this stock"])
    if len(today_bars) < nb + 1:
        return _out(sid, "WAITING_CONFIRMATION", side, checks + [_c("Consolidation before the breakout", False,
                                                                    len(today_bars), f"{nb + 1} candles today", True)],
                    ["not enough candles today for a consolidation"])
    prior = today_bars[-(nb + 1):-1]
    hi = max(b[2] for b in prior)
    lo = min(b[3] for b in prior)
    tight = (hi - lo) <= float(p.get("consol_max_atr", 1.5)) * a
    checks.append(_c("Consolidation before the breakout", tight, round((hi - lo) / a, 2), f"<= {p.get('consol_max_atr', 1.5)} ATR",
                     wait=True))
    if not tight:
        return _out(sid, "WAITING_CONFIRMATION", side, checks, ["no consolidation to break yet"])
    c = snap["c"]
    broke = c > hi
    checks.append(_c("Consolidation breakout", broke, [c, hi], "", wait=True))
    if not broke:
        return _out(sid, "WAITING_BREAKOUT", side, checks, ["the consolidation has not broken"],
                    trigger={"level_name": "Consolidation high", "level": hi})
    vw, e9, e20 = snap.get("vwap"), snap.get("ema9"), snap.get("ema20")
    rules = [_c("VWAP", None if vw is None else c > vw, vw, "above"),
             _c("EMA9 vs EMA20", None if e9 is None or e20 is None else e9 > e20, [e9, e20], "EMA9 > EMA20")]
    checks += rules
    if any(x["status"] != "pass" for x in rules):
        return _out(sid, "WAITING_CONFIRMATION", side, checks, [f"{x['name']} not met" for x in rules if x["status"] != "pass"])
    stop = lo - _buffer(snap, gates)
    return _finish(sid, p, gates, ev, snap, rel, liq, extras, side, checks, "Consolidation high", hi, stop,
                   f"ORD-{ev.get('group_id')}", snap.get("rvol"), float(p.get("rvol_min", 2.0)))


def news07(sid, p, gates, ev, snap, rel, liq, extras, now_ts, now_hhmm, side: int) -> dict:
    block, checks, reasons = _common(sid, p, gates, ev, snap, now_ts, now_hhmm, side)
    if block:
        return _out(sid, block, side, checks, reasons)
    top_n = int(p.get("top_n", 3))
    rk = sector_rank_ok(rel, side, top_n)
    sec_vs_n = None
    if rel.get("sector_ret_pct") is not None and rel.get("nifty_ret_pct") is not None:
        sec_vs_n = round(rel["sector_ret_pct"] - rel["nifty_ret_pct"], 3)
    vs_s = rel.get("stock_vs_sector_pct")
    rules = [
        _c(f"Sector in the {'top' if side > 0 else 'bottom'} {top_n}", rk,
           f"{rel.get('sector_index')} #{rel.get('sector_rank')}" if rel.get("sector_rank") else rel.get("sector_index")),
        _c("Sector vs NIFTY", None if sec_vs_n is None else (sec_vs_n > 0 if side > 0 else sec_vs_n < 0), sec_vs_n),
        _c("Stock vs its sector", None if vs_s is None else (vs_s > 0 if side > 0 else vs_s < 0), vs_s),
    ]
    if rel.get("sector_index") in (None, "NIFTY"):
        rules[0] = _c("Sector index known", None, None, "a sectoral index")
    checks += rules
    if any(x["status"] != "pass" for x in rules):
        st = "DATA_UNAVAILABLE" if any(x["status"] == "na" for x in rules) else "WAITING_CONFIRMATION"
        return _out(sid, st, side, checks, [f"{x['name']} not met" for x in rules if x["status"] != "pass"])
    lvl = snap.get("prev3_high") if side > 0 else snap.get("prev3_low")
    if lvl is None:
        return _out(sid, "DATA_UNAVAILABLE", side, checks, ["no previous candles"])
    c = snap["c"]
    broke = c > lvl if side > 0 else c < lvl
    checks.append(_c("Break of the previous 3 candles", broke, [c, lvl], "", wait=True))
    if not broke:
        return _out(sid, "WAITING_BREAKOUT", side, checks, ["the previous 3 candles have not broken"],
                    trigger={"level_name": "Previous 3 candles", "level": lvl})
    vw, e9, e20, e50 = snap.get("vwap"), snap.get("ema9"), snap.get("ema20"), snap.get("ema50")
    ema_ok = None if None in (e9, e20, e50) else ((e9 > e20 > e50) if side > 0 else (e9 < e20 < e50))
    more = [_c("VWAP", None if vw is None else (c > vw if side > 0 else c < vw), vw),
            _c("EMA alignment 9/20/50", ema_ok, [e9, e20, e50])]
    checks += more
    if any(x["status"] != "pass" for x in more):
        return _out(sid, "WAITING_CONFIRMATION", side, checks, [f"{x['name']} not met" for x in more if x["status"] != "pass"])
    swing = snap.get("swing_low") if side > 0 else snap.get("swing_high")
    stop = (swing - _buffer(snap, gates)) if side > 0 else (swing + _buffer(snap, gates))
    return _finish(sid, p, gates, ev, snap, rel, liq, extras, side, checks, "Previous 3 candles", lvl, stop,
                   f"SEC-{ev.get('group_id')}", snap.get("rvol"), float(p.get("rvol_min", 1.5)))


def news08(sid, p, gates, ev, snap, rel, liq, extras, now_ts, now_hhmm, side: int) -> dict:
    if ev.get("timing") not in OVERNIGHT:
        return _out(sid, "NOT_APPLICABLE", side, [_c("Overnight news", False, ev.get("timing"))],
                    ["trades gaps on news that arrived before the open"])
    block, checks, reasons = _common(sid, p, gates, ev, snap, now_ts, now_hhmm, side)
    if block:
        return _out(sid, block, side, checks, reasons)
    gap = snap.get("gap_pct")
    if gap is None:
        return _out(sid, "DATA_UNAVAILABLE", side, checks + [_c("Gap", None)], ["previous close unknown"])
    g = gap if side > 0 else -gap
    gok = float(p.get("gap_min_pct", 1.0)) <= g <= float(p.get("gap_max_pct", 5.0))
    checks.append(_c("Gap in the news direction", gok, gap, f"{p.get('gap_min_pct', 1.0)}%-{p.get('gap_max_pct', 5.0)}%"))
    if not gok:
        return _out(sid, "REJECTED", side, checks, ["the gap is outside the 1%-5% band or against the news"])
    if not snap.get("or_complete"):
        return _out(sid, "WAITING_CONFIRMATION", side, checks + [_c("Opening range complete", False, None, "09:30", True)],
                    ["the opening range is not complete"])
    pdc, orl, orh, orc, opn = snap.get("pdc"), snap["or_low"], snap["or_high"], snap.get("or_close"), snap["day_open"]
    intact = (orl > pdc) if side > 0 else (orh < pdc)
    support = (orc >= opn) if side > 0 else (orc <= opn)
    mid = (orh + orl) / 2
    no_rev = ((snap.get("after_or_min_close") or orc) >= mid) if side > 0 else ((snap.get("after_or_max_close") or orc) <= mid)
    rules = [_c("Gap intact (opening range beyond the previous close)", intact, [orl if side > 0 else orh, pdc]),
             _c("First 15 minutes support the gap", support, [orc, opn]),
             _c("No reversal through the opening range's middle", no_rev, mid)]
    checks += rules
    if any(x["status"] != "pass" for x in rules):
        return _out(sid, "REJECTED", side, checks, [f"{x['name']} failed" for x in rules if x["status"] != "pass"])
    c = snap["c"]
    lvl = orh if side > 0 else orl
    broke = c > lvl if side > 0 else c < lvl
    checks.append(_c("Opening range breakout", broke, [c, lvl], "", wait=True))
    if not broke:
        return _out(sid, "WAITING_BREAKOUT", side, checks, ["the opening range has not broken"],
                    trigger={"level_name": "Opening range", "level": lvl})
    vw = snap.get("vwap")
    vok = None if vw is None else (c > vw if side > 0 else c < vw)
    checks.append(_c("VWAP", vok, vw))
    if not vok:
        return _out(sid, "WAITING_CONFIRMATION", side, checks, ["VWAP not on side"])
    swing = max(orl, snap.get("day_low_after_or") or orl) if side > 0 else min(orh, snap.get("day_high_after_or") or orh)
    stop = (swing - _buffer(snap, gates)) if side > 0 else (swing + _buffer(snap, gates))
    return _finish(sid, p, gates, ev, snap, rel, liq, extras, side, checks, "Opening range", lvl, stop,
                   f"GAP-{ev['session_day']}", snap.get("rvol"), float(p.get("rvol_min", 1.5)))


_FN = {"NEWS-01": news01_02, "NEWS-02": news01_02, "NEWS-03": news03, "NEWS-04": news04, "NEWS-05": news05,
       "NEWS-06": news06, "NEWS-07": news07, "NEWS-08": news08}


def evaluate(sid: str, params: dict, gates: dict, ev: dict, snap: dict, rel: dict, liq: dict, extras: dict,
             now_ts: float, now_hhmm: str) -> dict:
    """One strategy on one stock's news, on the last closed bar. Picks the side from the news."""
    meta = config.BY_ID[sid]
    d = ev.get("direction")
    side = 1 if d == 1 else -1 if d == -1 else None
    if side is None:
        return _out(sid, "REJECTED", None, [_c("Clear news direction", False, ev.get("direction_label"))],
                    ["news direction is neutral or unclear"])
    want = "LONG" if side > 0 else "SHORT"
    if want not in meta["sides"]:
        return _out(sid, "NOT_APPLICABLE", side, [_c(f"{want} side", False)], [f"this strategy does not go {want.lower()}"])
    try:
        return _FN[sid](sid, params, gates, ev, snap, rel, liq, extras, now_ts, now_hhmm, side)
    except (KeyError, TypeError, ZeroDivisionError) as exc:
        return _out(sid, "DATA_UNAVAILABLE", side, [_c("Inputs complete", None, str(exc)[:80])],
                    [f"incomplete inputs ({type(exc).__name__})"])
