"""News Performance Analytics - what the EXECUTED paper trades did, sliced every useful way.

Three sections, never mixed:
  executed   closed paper positions only (net of every charge): by category, source, news-score
             band, sentiment, market value, sector, news age at entry, reporting delay, morning /
             afternoon, opening gap, relative volume, RSI, market regime, strategy, side, timing
             and exit reason
  reactions  how stocks moved after directional news (5/15/30/60 minutes and to the close),
             measured after each session - a hypothetical measurement, NOT trades
  missed     what refused setups did afterwards - hypothetical, NOT part of any account's record

A slice with fewer than MIN_TRADES trades carries `small_sample: true`: it describes, it does
not prove.
"""
from __future__ import annotations

from datetime import datetime, timezone

from app.services.news_intraday import config, store

IST = config.IST
MAX_ROWS = 20000
MIN_SAMPLE = 30

PROJ = {"strategy_id": 1, "symbol": 1, "side": 1, "category": 1, "source": 1, "sector": 1, "sector_index": 1,
        "news_score": 1, "tech_score": 1, "news_age_min": 1, "ingestion_latency_s": 1, "opened_at": 1, "closed_on": 1,
        "regime": 1, "timing": 1, "exit_reason": 1, "realized_pnl": 1, "gross_pnl": 1, "charges": 1, "r_multiple": 1,
        "return_pct": 1, "mcap_cr": 1, "holding_min": 1, "closed_at": 1,
        "evidence.news.classification.direction_label": 1, "evidence.technical.snapshot.gap_pct": 1,
        "evidence.technical.snapshot.rvol": 1, "evidence.technical.snapshot.rsi": 1}


def _band(x, edges: list[tuple[float, str]], top: str, missing: str = "unknown") -> str:
    if not isinstance(x, (int, float)):
        return missing
    for hi, label in edges:
        if x < hi:
            return label
    return top


def score_band(x) -> str:
    return _band(x, [(60, "below 60"), (70, "60-70"), (75, "70-75"), (80, "75-80"), (90, "80-90")], "90+")


def mcap_band(x) -> str:
    # approximate value bands (Rs crore) - not SEBI's rank-based list
    return _band(x, [(5000, "below Rs 5,000 cr"), (30000, "Rs 5,000-30,000 cr"),
                     (100000, "Rs 30,000 cr-1 lakh cr")], "above Rs 1 lakh cr")


def age_band(x) -> str:
    return _band(x, [(5, "0-5 min"), (15, "5-15 min"), (30, "15-30 min"), (60, "30-60 min"), (180, "1-3 hours")],
                 "over 3 hours (overnight news)")


def delay_band(x) -> str:
    return _band(x, [(60, "under 1 min"), (300, "1-5 min"), (900, "5-15 min")], "over 15 min")


def gap_band(x) -> str:
    return _band(x, [(-3, "gap down over 3%"), (-1, "gap down 1-3%"), (1, "flat open (within 1%)"),
                     (3, "gap up 1-3%")], "gap up over 3%")


def rvol_band(x) -> str:
    return _band(x, [(1.5, "below 1.5x"), (2, "1.5-2x"), (3, "2-3x")], "3x and above")


def rsi_band(x) -> str:
    return _band(x, [(30, "below 30"), (45, "30-45"), (55, "45-55"), (70, "55-70")], "70 and above")


def hour_of_entry(d) -> str:
    if not isinstance(d, datetime):
        return "unknown"
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    h = d.astimezone(IST).hour
    return f"{h:02d}:00-{h + 1:02d}:00"


def half_of_day(d) -> str:
    if not isinstance(d, datetime):
        return "unknown"
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return "morning (before 12:00)" if d.astimezone(IST).strftime("%H:%M") < "12:00" else "afternoon (12:00 on)"


def _g(p: dict, path: str):
    cur = p
    for k in path.split("."):
        if not isinstance(cur, dict):
            return None
        cur = cur.get(k)
    return cur


DIMENSIONS = {
    "category": ("News category", lambda p: p.get("category") or "unknown"),
    "source": ("Source", lambda p: p.get("source") or "NSE"),
    "news_score": ("News impact score", lambda p: score_band(p.get("news_score"))),
    "tech_score": ("Technical confirmation score", lambda p: score_band(p.get("tech_score"))),
    "sentiment": ("Sentiment", lambda p: _g(p, "evidence.news.classification.direction_label") or "unknown"),
    "market_cap": ("Market value", lambda p: mcap_band(p.get("mcap_cr"))),
    "sector": ("Sector", lambda p: p.get("sector") or p.get("sector_index") or "unknown"),
    "news_age": ("News age at entry", lambda p: age_band(p.get("news_age_min"))),
    "delay": ("Reporting delay (exchange to app)", lambda p: delay_band(p.get("ingestion_latency_s"))),
    "half_day": ("Morning / afternoon", lambda p: half_of_day(p.get("opened_at"))),
    "hour": ("Hour of entry (IST)", lambda p: hour_of_entry(p.get("opened_at"))),
    "gap": ("Opening gap", lambda p: gap_band(_g(p, "evidence.technical.snapshot.gap_pct"))),
    "rvol": ("Relative volume at entry", lambda p: rvol_band(_g(p, "evidence.technical.snapshot.rvol"))),
    "rsi": ("RSI(14) at entry", lambda p: rsi_band(_g(p, "evidence.technical.snapshot.rsi"))),
    "regime": ("Market regime", lambda p: p.get("regime") or "unknown"),
    "strategy": ("Strategy", lambda p: p.get("strategy_id") or "unknown"),
    "side": ("Long / short", lambda p: "Long" if p.get("side") == "BUY" else "Short"),
    "timing": ("When the news came", lambda p: p.get("timing") or "unknown"),
    "exit_reason": ("Exit reason", lambda p: p.get("exit_reason") or "unknown"),
}


def _stats(rows: list[dict]) -> dict:
    nets = [float(r.get("realized_pnl") or 0) for r in rows]
    n = len(nets)
    wins = [x for x in nets if x > 0]
    losses = [x for x in nets if x <= 0]
    gl = -sum(losses)
    rs = [float(r["r_multiple"]) for r in rows if isinstance(r.get("r_multiple"), (int, float))]
    # drawdown of this slice's own running net P&L, in time order, from zero (in rupees: a slice
    # mixes accounts, so a percentage of one account would mean nothing)
    peak = cum = dd = 0.0
    for r in sorted(rows, key=lambda r: _ts(r.get("closed_at"))):
        cum += float(r.get("realized_pnl") or 0)
        peak = max(peak, cum)
        dd = max(dd, peak - cum)
    rets = [float(r["return_pct"]) for r in rows if isinstance(r.get("return_pct"), (int, float))]
    held = [float(r["holding_min"]) for r in rows if isinstance(r.get("holding_min"), (int, float))]
    return {"trades": n, "wins": len(wins), "losses": len(losses),
            "expectancy": round(sum(nets) / n, 2) if n else None, "max_drawdown": round(dd, 2),
            "avg_return_pct": round(sum(rets) / len(rets), 4) if rets else None,
            "avg_holding_min": round(sum(held) / len(held), 1) if held else None,
            "win_rate": round(len(wins) / n, 4) if n else None, "net_pnl": round(sum(nets), 2),
            "gross_pnl": round(sum(float(r.get("gross_pnl") or 0) for r in rows), 2),
            "charges": round(sum(float(r.get("charges") or 0) for r in rows), 2),
            "avg_net": round(sum(nets) / n, 2) if n else None,
            "avg_r": round(sum(rs) / len(rs), 3) if rs else None,
            "profit_factor": round(sum(wins) / gl, 3) if gl > 0 else None,
            "small_sample": n < MIN_SAMPLE}


def _ts(d) -> float:
    if not isinstance(d, datetime):
        return 0.0
    return (d if d.tzinfo else d.replace(tzinfo=timezone.utc)).timestamp()


def breakdown(rows: list[dict]) -> dict:
    out = {}
    for key, (label, fn) in DIMENSIONS.items():
        groups: dict[str, list[dict]] = {}
        for r in rows:
            try:
                g = fn(r)
            except Exception:  # noqa: BLE001
                g = "unknown"
            groups.setdefault(str(g), []).append(r)
        out[key] = {"label": label, "rows": sorted(({"group": g, **_stats(v)} for g, v in groups.items()),
                                                   key=lambda x: -x["trades"])}
    return out


async def executed(frm: str | None = None, to: str | None = None, strategy: str | None = None) -> dict:
    q: dict = {"status": "CLOSED"}
    if frm or to:
        q["closed_on"] = {k: v for k, v in (("$gte", frm), ("$lte", to)) if v}
    if strategy:
        q["strategy_id"] = strategy
    rows = [p async for p in store.coll(store.POSITIONS).find(q, PROJ).sort("closed_at", -1).limit(MAX_ROWS)]
    return {"overall": _stats(rows), "by": breakdown(rows), "rows_read": len(rows), "truncated": len(rows) >= MAX_ROWS}


def _avg(xs) -> float | None:
    v = [float(x) for x in xs if isinstance(x, (int, float))]
    return round(sum(v) / len(v), 3) if v else None


async def reactions(frm: str | None = None, to: str | None = None) -> dict:
    """Average move in the news direction after directional news. Hypothetical - not trades."""
    q: dict = {}
    if frm or to:
        q["session"] = {k: v for k, v in (("$gte", frm), ("$lte", to)) if v}
    rows = [r async for r in store.coll(store.REACTIONS).find(q).limit(MAX_ROWS)]

    def agg(group_fn) -> list[dict]:
        groups: dict[str, list[dict]] = {}
        for r in rows:
            groups.setdefault(str(group_fn(r)), []).append(r)
        return sorted(({"group": g, "items": len(v), **{k: _avg(x.get(k) for x in v) for k in ("m5", "m15", "m30", "m60", "eod")},
                        "positive_eod_share": round(sum(1 for x in v if (x.get("eod") or 0) > 0) / len(v), 3),
                        "small_sample": len(v) < MIN_SAMPLE} for g, v in groups.items()), key=lambda x: -x["items"])
    return {"note": "Move of the stock in the news direction, in %, measured after each session from the first 5-minute "
                    "close after the app received the news (or the open, for news that came before it). A measurement "
                    "of the market, NOT paper trades: no costs, no entries, never used by a live decision.",
            "items": len(rows), "by_category": agg(lambda r: r.get("category") or "unknown"),
            "by_score": agg(lambda r: score_band(r.get("news_score"))),
            "by_timing": agg(lambda r: r.get("timing") or "unknown")}


async def missed(frm: str | None = None, to: str | None = None, strategy: str | None = None) -> dict:
    """What refused setups did afterwards. Hypothetical - never part of an account's record."""
    q: dict = {"after": {"$ne": None}}
    if frm or to:
        q["session"] = {k: v for k, v in (("$gte", frm), ("$lte", to)) if v}
    if strategy:
        q["strategy_id"] = strategy
    rows = [r async for r in store.coll(store.REJECTIONS).find(q).limit(MAX_ROWS)]
    groups: dict[str, list[dict]] = {}
    for r in rows:
        groups.setdefault(r.get("code") or "unknown", []).append(r)
    out = []
    for code, v in groups.items():
        a = [x.get("after") or {} for x in v]
        out.append({"code": code, "items": len(v), "avg_m30": _avg(x.get("m30") for x in a),
                    "avg_eod": _avg(x.get("eod") for x in a),
                    "avg_max_favourable": _avg(x.get("max_favourable_pct") for x in a),
                    "avg_max_adverse": _avg(x.get("max_adverse_pct") for x in a),
                    "small_sample": len(v) < MIN_SAMPLE})
    out.sort(key=lambda x: -x["items"])
    return {"note": "What a refused setup's stock did after the refusal, in % in the setup's direction, before any cost. "
                    "Hypothetical: these were NOT traded and are never added to any account's performance.",
            "items": len(rows), "by_reason": out}


async def funnel(day: str) -> dict:
    """One session: announcements -> candidates -> confirmed setups -> filled -> closed."""
    ev = store.coll(store.EVENTS)
    return {
        "day": day,
        "announcements": await ev.count_documents({"session_day": day}),
        "duplicates": await ev.count_documents({"session_day": day, "status": "duplicate"}),
        "directional": await ev.count_documents({"session_day": day, "classification.direction": {"$in": [1, -1]},
                                                 "duplicate_of": None}),
        "candidates": await store.coll(store.CANDIDATES).count_documents({"session": day}),
        "confirmed_setups": await store.coll(store.SIGNALS).count_documents({"session": day}),
        "filled": await store.coll(store.SIGNALS).count_documents({"session": day, "status": "filled"}),
        "refused_after_confirmation": await store.coll(store.SIGNALS).count_documents(
            {"session": day, "status": {"$in": ["rejected", "expired", "duplicate"]}}),
        "closed": await store.coll(store.POSITIONS).count_documents({"opened_on": day, "status": "CLOSED"}),
    }
