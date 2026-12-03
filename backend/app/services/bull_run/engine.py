"""The Bull-Run module's daily run, intraday prices, history and background loop.

ONE RUN (after NSE's evening file, about 19:30 IST, or on the Refresh button)
  1. prices      today's NSE file into the store; corporate actions and renames refreshed (store.py)
  2. technicals  every stock's indicators, stage, run and scores on the last WINDOW sessions (tech.py), computed in
                 a short-lived subprocess (job.py, compute.py) so its memory never stays with the backend
  3. business    features re-read only for companies whose screener.in page changed since the last run (fund.py)
  4. scores      categories, combined score, rating, qualification gates, risks, forecasts (score.py)
  5. records     rows; qualification episodes (date, price, scores, exit, later returns); events (stage changes,
                 new qualifications, upgrades...); one snapshot file a day of every stock's scores and stage
In market hours the shortlisted stocks' prices are refreshed every 15 minutes from Angel (prices only; the scores
move once a day). The loop obeys Main Control's "bull_run" switch and gives way while a run is already going.
"""

from __future__ import annotations

import asyncio
import gzip
import hashlib
import json
import logging
import math
import os
import re
import time
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

import numpy as np
from pymongo import UpdateOne

from app.core.db import db, screener_fundamentals_collection
from app.services import market_calendar
from app.services.bull_run import compute as CT
from app.services.bull_run import fund as F
from app.services.bull_run import score as S
from app.services.bull_run import store
from app.services.bull_run import tech as T

logger = logging.getLogger("bull_run")

IST = timezone(timedelta(hours=5, minutes=30))
SWITCH = "bull_run"
rows = db["bull_run_rows"]
meta = db["bull_run_meta"]
fundc = db["bull_run_fund"]
episodes = db["bull_run_episodes"]
events = db["bull_run_events"]
watchlist = db["bull_run_watchlist"]
parent = db["nse_stock_ratings"]

WINDOW = int(os.getenv("BULL_RUN_WINDOW", "1000"))
START_DELAY = float(os.getenv("BULL_RUN_START_DELAY", "420"))
CYCLE = float(os.getenv("BULL_RUN_CYCLE", "900"))
RUN_AFTER = "19:40"
HORIZONS = CT.HORIZONS
NIFTY200_CSV = "https://niftyindices.com/IndexConstituent/ind_nifty200list.csv"
BACKTEST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "backtest.json")
AUDITOR_RE = re.compile(r"auditor", re.I)
RESIGN_RE = re.compile(r"resign", re.I)
# Enforcement language only. "SEBI" alone is in nearly every filing ("Regulation 30 of SEBI (LODR)"): matching it
# flagged 2,373 of 2,637 stocks in the first scan.
REG_RE = re.compile(r"(show[- ]cause|adjudicat|search and seizure|income[- ]tax (search|survey)|enforcement directorate|"
                    r"\bsfio\b|serious fraud|debarr|forensic audit|\bfraud\b|imposed a penalty|levied a penalty|"
                    r"penalt(y|ies) (of|imposed|levied)|settlement order|interim order|order passed by sebi)", re.I)
PREF_RE = re.compile(r"preferential", re.I)
INST_RE = re.compile(r"(mutual fund|\bmf\b|insurance|life|pension|provident|bank|fund|trust|capital|asset management|"
                     r"securities|investments?|plc|limited partnership|llp|\bfpi\b|government of singapore|"
                     r"abu dhabi|norges|vanguard|blackrock|goldman|morgan stanley|societe generale|bnp|citigroup|"
                     r"nomura|jp ?morgan|hsbc|ubs)", re.I)

GATE_LABELS = {"fund": "fundamental score", "bull": "bull-run strength", "overall": "combined score",
               "trend": "trend stage", "liquidity": "liquidity", "data": "data reliability", "flags": "a critical red flag"}

state = {"running": False, "phase": None, "started": None, "last_error": None, "intraday_at": None}
_backtest_cache: dict | None = None


def now_ist() -> datetime:
    return datetime.now(IST)


def backtest() -> dict:
    global _backtest_cache
    if _backtest_cache is None:
        try:
            with open(BACKTEST, encoding="utf-8") as fh:
                _backtest_cache = json.load(fh)
        except (OSError, ValueError):
            _backtest_cache = {}
    return _backtest_cache


async def config() -> dict:
    doc = await meta.find_one({"_id": "config"}) or {}
    w = {**S.DEFAULT_WEIGHTS, **(doc.get("weights") or {})}
    t = {**S.DEFAULT_THRESHOLDS, **(doc.get("thresholds") or {})}
    return {"weights": w, "thresholds": t, "updated_at": doc.get("updated_at")}


def _f(x, d=2):
    if x is None:
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    if math.isnan(v) or math.isinf(v):
        return None
    return round(v, d)


JOB_TIMEOUT = float(os.getenv("BULL_RUN_JOB_TIMEOUT", "1800"))
BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))


async def _run_job(payload: dict) -> dict:
    """The price side in its own process (job.py): its memory goes back to the system when it exits."""
    import sys
    jd = store._p("job")
    os.makedirs(jd, exist_ok=True)
    inp, outp = os.path.join(jd, "in.json"), os.path.join(jd, "out.json")
    with open(inp, "w", encoding="utf-8") as fh:
        json.dump(payload, fh)
    try:
        os.remove(outp)
    except OSError:
        pass
    proc = await asyncio.create_subprocess_exec(sys.executable, "-m", "app.services.bull_run.job", inp, outp,
                                                cwd=BACKEND_DIR, stdout=asyncio.subprocess.PIPE,
                                                stderr=asyncio.subprocess.PIPE)
    try:
        out, err = await asyncio.wait_for(proc.communicate(), timeout=JOB_TIMEOUT)
    except asyncio.TimeoutError:
        proc.kill()
        raise RuntimeError(f"the price job ran past {JOB_TIMEOUT:.0f}s and was stopped")
    if proc.returncode != 0 or not os.path.exists(outp):
        tail = (err or b"").decode("utf-8", "replace").strip().splitlines()[-6:]
        raise RuntimeError(f"the price job failed (exit {proc.returncode}): " + " | ".join(tail))
    return await asyncio.to_thread(lambda: json.load(open(outp, encoding="utf-8")))


# ── 3. business features, incrementally ──────────────────────────────────────────


async def refresh_fund(symbols: list[str]) -> dict:
    """Recompute fund.features for companies whose cached screener.in page is newer than the stored features."""
    have = {d["_id"]: d.get("page_at") async for d in fundc.find({}, {"page_at": 1})}
    pages_at = {d["_id"]: d.get("fetched_at") async for d in screener_fundamentals_collection.find(
        {"_id": {"$in": symbols}}, {"fetched_at": 1})}
    due = [s for s, at in pages_at.items() if at and (have.get(s) is None or have[s] < at)]
    done = 0
    for i in range(0, len(due), 100):
        batch = due[i:i + 100]
        ops = []
        async for page in screener_fundamentals_collection.find({"_id": {"$in": batch}}):
            try:
                f = F.features(page)
            except Exception:             # noqa: BLE001 - one bad page must not sink the run
                logger.exception("bull_run: features failed for %s", page.get("_id"))
                continue
            f["fy_dates"] = [x.isoformat() for x in f.get("fy_dates") or []]
            ops.append(UpdateOne({"_id": page["_id"]}, {"$set": {"f": f, "page_at": page.get("fetched_at")}}, upsert=True))
        if ops:
            await fundc.bulk_write(ops, ordered=False)
            done += len(ops)
        await asyncio.sleep(0)
    return {"pages": len(pages_at), "recomputed": done}


# ── context: events, deals, surveillance, Nifty 200 ──────────────────────────────


def _ann_context(today: date) -> tuple[dict, dict]:
    """(per-symbol governance context from the last year's announcements, per-symbol recent announcement list)."""
    from app.services import nse_events
    ctx: dict[str, dict] = defaultdict(dict)
    recent: dict[str, list] = defaultdict(list)
    for k in range(0, 366):
        d = today - timedelta(days=k)
        doc = nse_events.load("ann", d)
        if not doc:
            continue
        for r in doc.get("rows") or []:
            sym = (r.get("symbol") or "").upper()
            if not sym:
                continue
            text = f"{r.get('desc') or ''} {r.get('attchmntText') or ''}"
            if k <= 90 and len(recent[sym]) < 25:
                recent[sym].append({"t": r.get("t") or d.isoformat(), "desc": r.get("desc"),
                                    "text": (r.get("attchmntText") or "")[:400], "file": r.get("attchmntFile")})
            if AUDITOR_RE.search(text) and RESIGN_RE.search(text) and "auditor_resigned" not in ctx[sym]:
                ctx[sym]["auditor_resigned"] = f"{d.isoformat()}: {(r.get('desc') or '')[:80]} - {(r.get('attchmntText') or '')[:160]}"
            if k <= 180 and REG_RE.search(text) and "regulatory" not in ctx[sym]:
                ctx[sym]["regulatory"] = f"{d.isoformat()}: {(r.get('attchmntText') or r.get('desc') or '')[:200]}"
            if PREF_RE.search(text) and "preferential" not in ctx[sym]:
                ctx[sym]["preferential"] = f"{d.isoformat()}: {(r.get('attchmntText') or r.get('desc') or '')[:200]}"
            ctx[sym].setdefault("ann_days", set()).add(d.isoformat())
    return ctx, recent


def _deals(today: date) -> dict[str, dict]:
    from app.services import nse_events
    out: dict[str, dict] = defaultdict(lambda: {"rows": [], "net_inst": 0.0, "n_inst": 0})
    for kind in ("bulk", "block"):
        for k in range(0, 91):
            d = today - timedelta(days=k)
            doc = nse_events.load(kind, d)
            if not doc:
                continue
            for r in doc.get("rows") or []:
                sym = (r.get("sym") or "").upper()
                if not sym:
                    continue
                side = (r.get("side") or "").upper()
                qty = r.get("qty") or 0
                inst = bool(INST_RE.search(r.get("client") or ""))
                o = out[sym]
                if len(o["rows"]) < 30:
                    o["rows"].append({"d": d.isoformat(), "kind": kind, "client": r.get("client"), "side": side,
                                      "qty": qty, "price": r.get("price"), "inst": inst})
                if inst:
                    o["n_inst"] += 1
                    o["net_inst"] += qty if side.startswith("B") else -qty
    return out


async def _nifty200() -> set[str]:
    doc = await meta.find_one({"_id": "nifty200"}) or {}
    at = doc.get("at")
    if doc.get("symbols") and at and (datetime.now(timezone.utc) - at.replace(tzinfo=timezone.utc)).days < 7:
        return set(doc["symbols"])
    try:
        import csv
        import io
        import httpx
        async with httpx.AsyncClient(timeout=20, headers={"User-Agent": "Mozilla/5.0"}) as c:
            text = (await c.get(NIFTY200_CSV)).text
        syms = [(r.get("Symbol") or "").strip().upper() for r in csv.DictReader(io.StringIO(text))]
        syms = [s for s in syms if s]
        if len(syms) >= 150:
            await meta.replace_one({"_id": "nifty200"}, {"_id": "nifty200", "symbols": syms,
                                                          "at": datetime.now(timezone.utc)}, upsert=True)
            return set(syms)
    except Exception as exc:              # noqa: BLE001
        logger.warning("bull_run: Nifty 200 list not fetched: %s", exc)
    return set(doc.get("symbols") or [])


def _index_closes(days_back: int) -> dict:
    """{"Nifty 50": {iso: close}, "Nifty 500": {...}} from the Fundamental Rating module's index files."""
    from app.services import nse_market
    out = {"Nifty 50": {}, "Nifty 500": {}}
    for d in nse_market.stored_days()[-days_back:]:
        rec = nse_market._read(nse_market._path("indices", d)) or {}
        for name in out:
            v = rec.get(name)
            if v:
                out[name][d.isoformat()] = v
    return out


# ── 4. assembling a row ──────────────────────────────────────────────────────────


def _cap_bucket(rank: int | None) -> str | None:
    if rank is None:
        return None
    return "Large cap" if rank <= 100 else "Mid cap" if rank <= 250 else "Small cap" if rank <= 500 else "Micro cap"


def _valuation(f: dict, t: dict, pe_hist: dict | None) -> dict:
    c = t.get("close")
    v: dict = {}
    mcap = (f["mcap_fetch"] * c / f["px_fetch"]) if f.get("mcap_fetch") and f.get("px_fetch") and c else None
    v["mcap"] = _f(mcap, 0)
    np_ttm, sales, op = f.get("np_ttm"), f.get("sales_ttm"), f.get("op_ttm")
    v["pe"] = _f(mcap / np_ttm, 1) if mcap and np_ttm and np_ttm > 0 else None
    v["pb"] = _f(c / f["bvps"], 2) if c and f.get("bvps") and f["bvps"] > 0 else None
    g = f.get("profit_cagr3")
    v["peg"] = _f(v["pe"] / g, 2) if v["pe"] and g and g > 0 else None
    debt = f.get("borrowings") if not f.get("lender") else None
    v["ev_ebitda"] = _f((mcap + (debt or 0)) / op, 1) if mcap and op and op > 0 and not f.get("lender") else None
    v["ps"] = _f(mcap / sales, 2) if mcap and sales and sales > 0 else None
    v["fcf_yield"] = _f(f["fcf"] / mcap * 100, 2) if mcap and f.get("fcf") is not None else None
    v["earnings_yield"] = _f(np_ttm / mcap * 100, 2) if mcap and np_ttm is not None else None
    v["div_yield"] = _f(f["div_yield_fetch"] * f["px_fetch"] / c, 2) if f.get("div_yield_fetch") is not None and f.get("px_fetch") and c else None
    eps, bv = f.get("eps_ttm"), f.get("bvps")
    gn = math.sqrt(22.5 * eps * bv) if eps and bv and eps > 0 and bv > 0 else None
    v["graham"] = _f(gn)
    v["graham_mos"] = _f((gn / c - 1) * 100, 1) if gn and c else None
    if pe_hist:
        v["pe_hist"] = pe_hist["series"]
        v["pe_hist_med"] = pe_hist["median"]
    return v


def _pe_history(f: dict, closes: dict | None, close: float | None, mcap: float | None) -> dict | None:
    """P/E at each of the last fiscal year-ends: (today's market cap x year-end price / today's price) / that year's
    profit. Assumes today's share count; an approximation, labelled as one."""
    if not closes or not close or not mcap:
        return None
    ser = []
    for d_iso, npv in zip(f.get("fy_ends") or [], f.get("np_annual") or []):
        px = closes.get(d_iso)
        if px and npv and npv > 0:
            ser.append({"fy": d_iso, "pe": round(mcap * px / close / npv, 1)})
    ser = ser[-6:]
    if len(ser) < 3:
        return None
    vals = sorted(x["pe"] for x in ser[-5:])
    return {"series": ser, "median": vals[len(vals) // 2]}


def assemble(sym: str, t: dict, f: dict | None, p: dict, ind: dict, sec: dict | None, ctx: dict, deals: dict | None,
             surv: dict, cfg: dict, n200: set, fc: dict, short_cov: dict, cap_rank: int | None) -> dict:
    thr, w = cfg["thresholds"], cfg["weights"]
    r: dict = {"_id": sym, "symbol": sym, "name": p.get("name") or (f or {}).get("name"), "series": p.get("series"),
               "sector": p.get("sector") or (f or {}).get("sector_sc"), "industry": p.get("industry") or (f or {}).get("industry"),
               "index_label": p.get("index_label"), "indices": list(p.get("indices") or [])}
    if sym in n200:
        r["indices"].append("nifty200")
    r.update({k: t.get(k) for k in (
        "close", "chg1d", "date", "traded_today", "stage", "stage_key", "stage_label", "tt", "rs_rating", "rsi", "adx",
        "rv", "rv5", "hi52", "from_hi52", "ath", "from_ath", "support", "resistance", "tv_3m", "deliv_20d", "vol_1y",
        "run_start", "run_start_px", "run_start_clipped", "run_days", "run_cal_days", "run_ret", "run_mdd",
        "run_peak", "run_peak_date", "dd_from_peak", "confirm_date", "new_hi52", "new_ath", "fresh_bo",
        "fresh_bo_vol", "potential_bo", "healthy_pullback", "failed_bo", "pivot", "ext50", "ext200", "accel",
        "rs_n50_3m", "rs_n50_6m", "rs_n50_1y", "rs_n500_3m", "rs_n500_6m", "rs_n500_1y", "sector_rel_3m",
        "golden_cross", "vol_tercile", "bear_div", "macd_bear", "below50", "dist25", "last_run_end", "last_run_end_px",
        "since_end_ret",
        *[k for k, _ in HORIZONS])})
    r["momentum"], r["technical"], r["bull"], r["sustain"] = t.get("momentum"), t.get("technical"), t.get("bull"), t.get("sustain")
    r["breakout_q"] = t.get("breakout")
    r["patterns"] = [x["name"] + (" (forming)" if x["state"] == "forming" else "") for x in t.get("patterns") or []]
    r["vcp"] = bool(t.get("vcp"))
    # business side
    fv = f or {}
    v = _valuation(fv, t, ctx.get("pe_hist")) if f else {}
    r["mcap"] = v.get("mcap") or (p.get("mcap") if p.get("mcap") else None)
    r["cap_rank"] = cap_rank
    r["cap_bucket"] = _cap_bucket(cap_rank)
    for k in ("pe", "pb", "peg", "ev_ebitda", "ps", "fcf_yield", "div_yield", "graham", "graham_mos", "pe_hist_med"):
        r[k] = v.get(k)
    r["_pe_hist"] = v.get("pe_hist")
    for k in ("roe", "roce", "de", "promoter", "fii", "dii", "promoter_chg_4q", "fii_chg_1q", "dii_chg_1q", "inst_chg_4q",
              "q_sales_yoy", "q_np_yoy", "q_eps_yoy", "sales_cagr3", "profit_cagr3", "eps_cagr3", "q_latest", "lender",
              "opm_ttm", "interest_cover", "cfo_np3", "gnpa", "nnpa"):
        r[k] = fv.get(k)
    r["rev_growth"], r["profit_growth"], r["eps_growth"] = fv.get("q_sales_yoy"), fv.get("q_np_yoy"), fv.get("q_eps_yoy")
    r["pledge"] = ctx.get("pledge_pct")
    r["piotroski"] = (fv.get("piotroski") or {}).get("score")
    r["piotroski_of"] = (fv.get("piotroski") or {}).get("of")
    cats: dict = {}
    breakdown: dict = {}
    if f:
        for k, res in (("growth", S.growth(fv)), ("profitability", S.profitability(fv, ind)),
                       ("debt_cash", S.debt_cash(fv)), ("business", S.business(fv, ind)),
                       ("governance", S.governance(fv, ctx)), ("valuation", S.valuation(fv, v, ind))):
            cats[k] = res["score"]
            breakdown[k] = res
        inst = S.institutional(fv, deals)
    else:
        inst = {"score": None, "coverage": 0.0, "parts": []}
    sec_res = S.sector(sec)
    r["inst_score"] = inst["score"]
    r["sector_score"] = sec_res["score"]
    vol_pv = t.get("volume_pv")
    cats["momentum"] = t.get("momentum")
    cats["technical"] = t.get("technical")
    vparts = [(vol_pv, 0.6), (inst["score"], 0.4)]
    live = [(x, wt) for x, wt in vparts if x is not None]
    cats["volume"] = round(sum(x * wt for x, wt in live) / sum(wt for _, wt in live), 1) if live else None
    rparts = [(t.get("rs_score"), 0.5), (sec_res["score"], 0.5)]
    live = [(x, wt) for x, wt in rparts if x is not None]
    cats["rs_sector"] = round(sum(x * wt for x, wt in live) / sum(wt for _, wt in live), 1) if live else None
    cats["breakout"] = t.get("breakout_sustain")
    comb = S.combine(cats, w)
    r["cats"] = {k: cats.get(k) for k in S.DEFAULT_WEIGHTS}
    r["fund"] = comb["fund"] if comb["fund_n"] >= 4 and comb["fund_cov"] >= thr.get("fund_coverage_min", 0.6) else None
    r["fund_cov"] = comb["fund_cov"]
    r["growth_score"], r["business_score"], r["valuation_score"] = cats.get("growth"), cats.get("business"), cats.get("valuation")
    r["overall"] = comb["overall"] if r["fund"] is not None and t.get("bull") is not None else None
    r["rating_key"], r["rating"] = S.rating(r["overall"])
    fund_rating = S.rating(r["fund"])
    r["fund_rating"] = fund_rating[1]
    # data reliability
    fresh = p.get("freshness")
    notes = []
    if not f:
        notes.append("no screener.in page cached yet")
    if fresh == "outdated":
        notes.append(f"latest quarter {p.get('qlabel') or ''} is past its filing deadline")
    if comb["fund_cov"] < thr.get("fund_coverage_min", 0.6):
        notes.append(f"only {comb['fund_cov'] * 100:.0f}% of the fundamental weight had data")
    if f and fv.get("missing"):
        notes.append("screener.in did not publish: " + ", ".join(fv["missing"]))
    r["data_ok"] = bool(f) and fresh != "outdated" and comb["fund_cov"] >= thr.get("fund_coverage_min", 0.6)
    r["data_note"] = "; ".join(notes) or None
    # risks
    flags = (S.fundamental_flags(fv, v, ind, ctx) if f else []) + S.market_flags(
        {**t, "mcap": r["mcap"]}, {**ctx, **surv, "sector_weak": (sec or {}).get("weak")})
    rs_ = S.risk_summary(flags)
    r.update(rs_)
    r["flags"] = flags
    crit = [x["label"] for x in flags if S.is_critical(x)]
    r["critical"] = "; ".join(crit) or None
    r["reversal_risk"], r["reversal_why"] = S.reversal_risk(t)
    r["qualified"], r["gates"] = S.qualify(r, thr)
    r["early_candidate"] = bool(t.get("stage") == 2 and r["fund"] is not None and r["fund"] >= thr["fund_min"]
                                and (t.get("tv_3m") or 0) >= thr["liq_min_cr"] and not r["critical"])
    r["strong_fund"] = bool(r["fund"] is not None and r["fund"] >= thr["fund_min"])
    r["undervalued"] = bool(r["strong_fund"] and ((v.get("peg") is not None and v["peg"] <= 1.5 and (fv.get("profit_cagr3") or 0) >= 15)
                                                   or (cats.get("valuation") or 0) >= 70))
    r["multibagger"] = bool(r["strong_fund"] and (r["mcap"] or 0) and r["mcap"] < 20000 and (fv.get("sales_cagr3") or 0) >= 20
                            and (fv.get("profit_cagr3") or 0) >= 25 and (fv.get("roce") or fv.get("roe") or 0) >= 18
                            and (fv.get("de") or 0) <= 0.5 and (v.get("peg") or 99) <= 2 and t.get("stage") in (2, 3, 4, 5))
    r["earnings_accel"] = bool(fv.get("q_np_accel") and (fv.get("q_np_yoy") or 0) >= 20 and (fv.get("q_sales_yoy") or 0) > 0)
    r["inst_accum"] = bool((fv.get("inst_chg_4q") or 0) >= 1 or (fv.get("inst_chg_1q") or 0) >= 0.5) and \
        bool((t.get("ud_vol") or 0) >= 1.1 or (t.get("deliv_ratio") or 0) >= 1.05)
    r["weakening"] = t.get("stage") in (7, 8) or (t.get("stage") in (3, 4, 5, 6) and r["reversal_risk"] in ("High", "Very High"))
    r["scores"] = {"fund": r["fund"], "technical": t.get("technical"), "momentum": t.get("momentum"), "bull": t.get("bull"),
                   "growth": cats.get("growth"), "business": cats.get("business"), "valuation": cats.get("valuation"),
                   "institutional": inst["score"], "sector": sec_res["score"], "sustain": t.get("sustain"),
                   "risk": rs_["risk_score"], "overall": r["overall"]}
    r["_breakdown"] = {**breakdown, "institutional": inst, "sector": sec_res}
    r["_forecast"] = S.forecast(t.get("close"), p.get("est"), t.get("stage"), t.get("vol_tercile"), fc.get("groups"),
                                fc.get("coverage"), short_cov)
    r["_checklists"] = {"trend_template": t.get("tt_points"), "piotroski": fv.get("piotroski"),
                        "canslim": _canslim(fv, t, ctx.get("market"))}
    return r


def _canslim(f: dict, t: dict, market: dict | None) -> list[dict]:
    def it(k, label, ok, why):
        return {"k": k, "label": label, "ok": ok, "why": why}
    return [
        it("C", "Current quarterly earnings up 25%+", None if f.get("q_eps_yoy") is None and f.get("q_np_yoy") is None
           else ((f.get("q_eps_yoy") if f.get("q_eps_yoy") is not None else f.get("q_np_yoy")) >= 25),
           f"EPS {f.get('q_eps_yoy'):+.0f}% YoY" if f.get("q_eps_yoy") is not None else "EPS growth not published"),
        it("A", "Annual earnings growth 20%+ (3 years) and ROE 17%+",
           None if f.get("eps_cagr3") is None else (f["eps_cagr3"] >= 20 and (f.get("roe") or 0) >= 17),
           f"EPS CAGR {f['eps_cagr3']:.0f}%, ROE {f.get('roe') or 0:.0f}%" if f.get("eps_cagr3") is not None else "not enough annual EPS"),
        it("N", "New high (within 15% of the 52-week high)", None if t.get("from_hi52") is None else t["from_hi52"] >= -15,
           f"{t.get('from_hi52'):+.1f}% from the 52-week high" if t.get("from_hi52") is not None else "-"),
        it("S", "Demand: up-day volume above down-day volume", None if t.get("ud_vol") is None else t["ud_vol"] > 1.0,
           f"up/down volume {t.get('ud_vol'):.2f}" if t.get("ud_vol") is not None else "-"),
        it("L", "Leader: RS rating 80+", None if t.get("rs_rating") is None else t["rs_rating"] >= 80,
           f"RS rating {t.get('rs_rating'):.0f}" if t.get("rs_rating") is not None else "-"),
        it("I", "Institutional sponsorship rising", None if f.get("inst_chg_4q") is None else f["inst_chg_4q"] > 0,
           f"FII + DII {f.get('inst_chg_4q'):+.1f}pp in 4 quarters" if f.get("inst_chg_4q") is not None else "not published"),
        it("M", "Market in an uptrend (NIFTY 500)", None if not market else market.get("uptrend"),
           (market or {}).get("label") or "-"),
    ]


def _industry_stats(fmap: dict, tmap: dict, parent_rows: dict) -> dict[str, dict]:
    """Per industry (screener's, falling back to the sector when an industry has under 5 companies): medians of live
    P/E, P/B, operating margin and 3-year revenue CAGR, and each company's revenue rank."""
    groups = defaultdict(list)
    for sym, f in fmap.items():
        ind_ = f.get("industry") or (parent_rows.get(sym) or {}).get("industry")
        if ind_:
            groups[ind_].append(sym)
    out_by_sym = {}

    def med(xs):
        xs = sorted(x for x in xs if x is not None)
        return xs[len(xs) // 2] if xs else None

    by_sector = defaultdict(list)
    for sym, f in fmap.items():
        sec = (parent_rows.get(sym) or {}).get("sector") or f.get("sector_sc")
        if sec:
            by_sector[sec].append(sym)

    def stats(members):
        pes, pbs, opms, gs, sales = [], [], [], [], []
        for s in members:
            f, t = fmap[s], tmap.get(s) or {}
            c = t.get("close")
            mcap = (f["mcap_fetch"] * c / f["px_fetch"]) if f.get("mcap_fetch") and f.get("px_fetch") and c else None
            if mcap and f.get("np_ttm") and f["np_ttm"] > 0:
                pes.append(mcap / f["np_ttm"])
            if c and f.get("bvps") and f["bvps"] > 0:
                pbs.append(c / f["bvps"])
            opms.append(f.get("opm_ttm"))
            gs.append(f.get("sales_cagr3"))
            sales.append((f.get("sales_ttm") or -1, s))
        rank = {s: i + 1 for i, (_, s) in enumerate(sorted(sales, reverse=True))}
        return {"pe_med": med(pes), "pb_med": med(pbs), "opm_med": med(opms), "sales_g_med": med(gs), "n": len(members)}, rank

    for name, members in groups.items():
        use = members
        label = name
        if len(members) < 5:
            sec = (parent_rows.get(members[0]) or {}).get("sector") or fmap[members[0]].get("sector_sc")
            if sec and len(by_sector.get(sec, [])) >= 5:
                use, label = by_sector[sec], f"{sec} (sector)"
        st, rank = stats(use)
        for s in members:
            out_by_sym[s] = {**st, "sales_rank": rank.get(s), "group": label}
    return out_by_sym


# ── 5. the run ───────────────────────────────────────────────────────────────────


def _row_hash(doc: dict) -> str:
    return hashlib.md5(json.dumps(doc, sort_keys=True, default=str).encode()).hexdigest()


def _sanitize(x):
    if isinstance(x, dict):
        return {str(k): _sanitize(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_sanitize(v) for v in x]
    if isinstance(x, set):
        return sorted(x)
    if isinstance(x, (np.floating,)):
        return None if np.isnan(x) else float(x)
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, np.bool_):
        return bool(x)
    if isinstance(x, float) and (math.isnan(x) or math.isinf(x)):
        return None
    return x


async def run(force: bool = False, reason: str = "scheduled") -> dict:
    if state["running"]:
        return {"skipped": "a run is already going", "phase": state["phase"]}
    state.update({"running": True, "phase": "prices", "started": datetime.now(timezone.utc), "last_error": None})
    t0 = time.time()
    try:
        return await _run(force, reason, t0)
    except Exception as exc:              # noqa: BLE001
        logger.exception("bull_run: run failed")
        state["last_error"] = f"{type(exc).__name__}: {exc}"
        await meta.update_one({"_id": "status"}, {"$set": {"last_error": state["last_error"],
                                                            "error_at": datetime.now(timezone.utc)}}, upsert=True)
        return {"error": state["last_error"]}
    finally:
        state.update({"running": False, "phase": None})


async def _run(force: bool, reason: str, t0: float) -> dict:
    from app.services import nse_market
    now = now_ist()
    latest = nse_market.expected_close_day(now)
    synced = await store.sync_days(latest)
    try:
        await store.refresh_actions(now.date())
    except Exception as exc:              # noqa: BLE001 - yesterday's actions still adjust correctly
        logger.warning("bull_run: corporate actions not refreshed: %s", exc)
    try:                                  # the paper book's day: NSE's bar settles what the minute prices missed
        from app.services.bull_run import paper
        await paper.eod(latest)
    except Exception:                     # noqa: BLE001 - never stops the scan
        logger.exception("bull_run: paper end-of-day failed")
    renames = await store.refresh_renames()
    st = await meta.find_one({"_id": "status"}) or {}
    days = store.stored_days()
    if not days:
        raise RuntimeError("the price store is empty: seed it first")
    as_of = days[-1].isoformat()
    cfg = await config()
    if not force and st.get("as_of") == as_of and st.get("cfg_at") == str(cfg.get("updated_at")) and st.get("ok"):
        return {"skipped": f"already computed for {as_of}"}

    state["phase"] = "parent rows"
    parent_rows = {d["_id"]: d async for d in parent.find({"listed": True}, {
        "name": 1, "series": 1, "sector": 1, "industry": 1, "indices": 1, "index_label": 1, "mcap": 1, "est": 1,
        "freshness": 1, "qlabel": 1, "ath": 1, "listed_on": 1})}
    sector_of = {s: d.get("sector") for s, d in parent_rows.items() if d.get("sector")}
    parent_ath = {s: d.get("ath") for s, d in parent_rows.items() if d.get("ath")}

    state["phase"] = "technicals"
    index_closes = _index_closes(WINDOW)
    tech = await _run_job({"sector_of": sector_of, "index_closes": index_closes, "parent_ath": parent_ath})
    fy_closes = tech.pop("fy_closes")
    tmap = tech["stocks"]
    header = tech["header"]
    actions = store.load_actions(date.today() - timedelta(days=4 * 366))

    state["phase"] = "fundamentals"
    universe = sorted(set(tmap) & set(parent_rows))
    fr = await refresh_fund(universe)
    fmap = {d["_id"]: d["f"] async for d in fundc.find({"_id": {"$in": universe}}, {"f": 1})}

    state["phase"] = "context"
    today = now.date()
    ann_ctx, ann_recent = await asyncio.to_thread(_ann_context, today)
    deals = await asyncio.to_thread(_deals, today)
    try:
        from app.services import nse_surveillance
        read_surv = await nse_surveillance.snapshot_reader()
    except Exception:                     # noqa: BLE001
        read_surv = lambda s: {}          # noqa: E731
    n200 = await _nifty200()
    ind = _industry_stats(fmap, tmap, parent_rows)
    # sector stats: percentile of the sector's 3-month median among sectors, breadth, rotation
    secs = header["sectors"]
    order = sorted([s for s in secs if secs[s]["r3m"] is not None], key=lambda s: secs[s]["r3m"])
    r1 = sorted([s for s in secs if secs[s]["r1m"] is not None], key=lambda s: -secs[s]["r1m"])
    r1p = sorted([s for s in secs if secs[s]["r1m_prev"] is not None], key=lambda s: -secs[s]["r1m_prev"])
    breadth = defaultdict(lambda: [0, 0])
    for sym, t in tmap.items():
        sec = sector_of.get(sym)
        if sec and t.get("below50") is not None:
            breadth[sec][1] += 1
            breadth[sec][0] += 0 if t["below50"] else 1
    for i, s in enumerate(order):
        secs[s]["r3m_pct"] = round(100 * i / max(1, len(order) - 1), 0)
        b = breadth.get(s)
        secs[s]["breadth50"] = round(100 * b[0] / b[1], 0) if b and b[1] else None
        if s in r1 and s in r1p:
            secs[s]["rank_gain"] = r1p.index(s) - r1.index(s)
        weak = (secs[s].get("r3m_pct") or 50) <= 25 and (secs[s].get("breadth50") or 50) < 40
        secs[s]["weak"] = f"{s}: 3-month median {secs[s]['r3m']:+.1f}%, {secs[s].get('breadth50')}% of its stocks above the 50-day" if weak else None
    fc = backtest().get("forecast") or {}
    short_cov = {"1d": "80.0% of out-of-sample outcomes fell inside the range (Fundamental Rating forecast study)",
                 "1w": "about 77% inside the range in validation; capped at low confidence",
                 "1m": "about 77% inside the range in validation; capped at low confidence",
                 "3m": "about 77% inside the range in validation; capped at low confidence"}
    # market-cap rank (live market cap)
    mc = []
    for sym in universe:
        f = fmap.get(sym)
        t = tmap[sym]
        if f and f.get("mcap_fetch") and f.get("px_fetch") and t.get("close"):
            mc.append((f["mcap_fetch"] * t["close"] / f["px_fetch"], sym))
    cap_rank = {s: i + 1 for i, (_, s) in enumerate(sorted(mc, reverse=True))}

    state["phase"] = "scores"
    out_rows, details = {}, {}
    for sym in universe:
        t, f, p = tmap[sym], fmap.get(sym), parent_rows.get(sym) or {}
        ctx = dict(ann_ctx.get(sym) or {})
        ctx.pop("ann_days", None)
        ctx["market"] = header.get("market")
        if f:
            mcap_live = (f["mcap_fetch"] * t["close"] / f["px_fetch"]) if f.get("mcap_fetch") and f.get("px_fetch") and t.get("close") else None
            ctx["pe_hist"] = _pe_history(f, fy_closes.get(sym), t.get("close"), mcap_live)
            ctx["dilution_unknown"] = _had_share_action(actions.get(sym) or [], f)
        days_ann = (ann_ctx.get(sym) or {}).get("ann_days") or set()
        if t.get("spike_day"):
            sd = date.fromisoformat(t["spike_day"])
            near = any((sd + timedelta(days=k)).isoformat() in days_ann for k in range(-2, 3))
            if not near:
                t["spike_unexplained"] = f"{t['spike_rv']}x its 50-day volume on {t['spike_day']} with no announcement within 2 days"
        sv = read_surv(sym) or {}
        a_, g_ = sv.get("asm"), sv.get("gsm")
        surv = {"asm": ((a_.get("desc") or a_.get("stage")) if isinstance(a_, dict) else a_) or None,
                "asm_long": bool(isinstance(a_, dict) and a_.get("horizon") == "longterm"),
                "gsm": ((g_.get("desc") or g_.get("stage")) if isinstance(g_, dict) else g_) or None}
        try:
            row = assemble(sym, t, f, p, ind.get(sym) or {}, secs.get(sector_of.get(sym)), ctx, deals.get(sym), surv, cfg,
                           n200, fc, short_cov, cap_rank.get(sym))
        except Exception:                 # noqa: BLE001 - one stock must not sink the run
            logger.exception("bull_run: assemble failed for %s", sym)
            continue
        row["industry_group"] = (ind.get(sym) or {}).get("group")
        row["_ind"] = ind.get(sym) or {}
        row["_ann"] = ann_recent.get(sym) or []
        row["_deals"] = (deals.get(sym) or {}).get("rows") or []
        row["_tech"] = {k: t.get(k) for k in (
            "sma20", "sma50", "sma100", "sma150", "sma200", "vwap20", "avwap", "st", "st_up", "atr", "atr_pct", "macd",
            "macd_sig", "macd_hist", "macd_cross_up", "pdi", "mdi", "mfi", "bbw", "bb_expansion", "obv_up", "obv_high",
            "ud_vol", "deliv_ratio", "weekly_up", "monthly_up", "daily_up", "ma_aligned", "hh", "hl", "swing_low",
            "vcp", "base", "retest", "recovery_10d", "patterns", "invalidation", "sma200_slope", "run_above50",
            "run_b_date", "circuit_days", "spike_day", "spike_rv", "ex3_mkt", "notrade_3m", "momentum", "technical",
            "volume_pv", "rs_score", "breakout", "sustain", "breakout_sustain")}
        row["_stage_hist"] = t.get("_stage_hist")
        row["_bull_hist"] = t.get("_bull_hist")
        row = _sanitize(row)
        detail = {k: row.pop(k) for k in [k for k in row if k.startswith("_") and k != "_id"]}
        detail["gates"], detail["flags"] = row.get("gates"), row.get("flags")
        row["failed_gates"] = [g["k"] for g in row.pop("gates") or [] if not g.get("ok")]
        row["flag_labels"] = [f"{x['label']} ({x['level_label']})" for x in row.pop("flags") or []]
        details[sym] = detail
        out_rows[sym] = row
        if len(details) >= 200:
            await asyncio.to_thread(_write_details, details, as_of)
            details = {}
    await asyncio.sleep(0)

    state["phase"] = "records"
    prev = {d["_id"]: d async for d in rows.find({}, {"qualified": 1, "stage": 1, "fund_rating": 1, "close": 1,
                                                        "overall": 1, "fund": 1, "bull": 1, "rating": 1, "accel": 1,
                                                        "fresh_bo": 1, "healthy_pullback": 1, "earnings_accel": 1,
                                                        "inst_accum": 1, "q_latest": 1, "strong_fund": 1, "_h": 1})}
    await asyncio.to_thread(_write_details, details, as_of)
    del details
    _annotate(out_rows)
    ev = _events(prev, out_rows, as_of)
    await _episodes(prev, out_rows, as_of)
    async for e in episodes.find({"end": None}, {"sym": 1, "start": 1, "start_px": 1}):
        r = out_rows.get(e["sym"])
        if r:
            r["q_since"], r["q_px"] = e.get("start"), e.get("start_px")
            r["q_ret"] = round((r["close"] / e["start_px"] - 1) * 100, 2) if r.get("close") and e.get("start_px") else None
    ops = []
    for sym, r in out_rows.items():
        r["v_at"] = as_of
        h = _row_hash({k: v for k, v in r.items() if k not in ("v_at",)})
        r["_h"] = h
        if (prev.get(sym) or {}).get("_h") == h:
            continue
        r["updated_at"] = datetime.now(timezone.utc)
        ops.append(UpdateOne({"_id": sym}, {"$set": r}, upsert=True))
    for i in range(0, len(ops), 300):
        await rows.bulk_write(ops[i:i + 300], ordered=False)
        await asyncio.sleep(0)
    gone = [s for s in prev if s not in out_rows]
    if gone:
        await rows.update_many({"_id": {"$in": gone}}, {"$set": {"delisted_or_missing": True, "qualified": False}})
    if ev:
        await events.insert_many(ev, ordered=False)
    await _snapshot(out_rows, as_of)
    try:                                  # newly qualified stocks: a Rs 10 lakh paper purchase at the next open
        from app.services.bull_run import paper
        await paper.sync_signals(out_rows, as_of)
    except Exception:                     # noqa: BLE001
        logger.exception("bull_run: paper signals failed")
    summary = _summary(out_rows, header, ev, cfg)
    status = {"_id": "status", "ok": True, "as_of": as_of, "at": datetime.now(timezone.utc), "reason": reason,
              "seconds": round(time.time() - t0, 1), "store": {**store.status(), **synced}, "fund": fr,
              "rows": len(out_rows), "written": len(ops), "events": len(ev), "header": {k: v for k, v in header.items() if k != "sectors"},
              "sectors": secs, "cfg_at": str(cfg.get("updated_at")), "last_error": None}
    await meta.replace_one({"_id": "status"}, _sanitize(status), upsert=True)
    await meta.replace_one({"_id": "summary"}, _sanitize({"_id": "summary", **summary}), upsert=True)
    logger.info("bull_run: %s rows as of %s in %.0fs (%d written, %d events)", len(out_rows), as_of, time.time() - t0,
                len(ops), len(ev))
    return {k: v for k, v in status.items() if k not in ("_id", "sectors")}


def _had_share_action(acts: list[dict], f: dict) -> bool:
    """A bonus or split in the last 3 fiscal years makes the net-profit / EPS share count unreliable for dilution."""
    fy = f.get("fy_dates") or []
    if len(fy) < 4:
        return True
    since = date.fromisoformat(fy[-4])
    return any(a.get("factor") and a["ex"] >= since for a in acts)


def _events(prev: dict, new: dict, as_of: str) -> list[dict]:
    """What changed since the last run, one document per change."""
    out = []

    def add(sym, kind, label, detail=None):
        r = new.get(sym) or {}
        out.append({"sym": sym, "name": r.get("name"), "day": as_of, "kind": kind, "label": label, "detail": detail,
                    "close": r.get("close"), "overall": r.get("overall"), "stage": r.get("stage"),
                    "at": datetime.now(timezone.utc)})
    first = not prev
    for sym, r in new.items():
        p = prev.get(sym)
        if first or not p:
            continue
        ps, ns = p.get("stage") or 0, r.get("stage") or 0
        if r.get("qualified") and not p.get("qualified"):
            add(sym, "qualified", "Newly qualified", f"overall {r.get('overall')}, stage {ns}")
        if p.get("qualified") and not r.get("qualified"):
            add(sym, "disqualified", "No longer qualifies", ", ".join(GATE_LABELS.get(k, k) for k in r.get("failed_gates") or []))
        if ps in (1, 9, 0) and ns == 2:
            add(sym, "new_bull", "Entered a new bull run (stage 2)" if ps == 9 else "Accumulation to early bull run")
        if ps == 2 and ns in (3, 4, 5):
            add(sym, "confirmed", "Early to confirmed bull run", f"stage {ps} -> {ns}")
        if ns == 5 and ps != 5:
            add(sym, "accelerating", "Momentum accelerating (stage 5)")
        if ns in (8, 9) and ps in (3, 4, 5, 6, 7):
            add(sym, "reversal", "Signs of reversal" if ns == 8 else "Bull run ended", f"stage {ps} -> {ns}")
        if p.get("strong_fund") is False and r.get("strong_fund"):
            add(sym, "fund_qualified", "Newly fundamentally strong", f"fundamental score {r.get('fund')}")
        if p.get("fund_rating") and r.get("fund_rating") and p["fund_rating"] != r["fund_rating"]:
            up = (r.get("fund") or 0) > (p.get("fund") or 0)
            add(sym, "fund_upgrade" if up else "fund_downgrade",
                "Fundamental rating upgraded" if up else "Fundamental rating downgraded",
                f"{p['fund_rating']} -> {r['fund_rating']}")
        if r.get("q_latest") and p.get("q_latest") and r["q_latest"] != p["q_latest"] and \
                (r.get("q_np_yoy") or 0) >= 30 and (r.get("q_sales_yoy") or 0) >= 15:
            add(sym, "exceptional_quarter", "Exceptional quarterly results",
                f"{r['q_latest']}: sales {r['q_sales_yoy']:+.0f}%, profit {r['q_np_yoy']:+.0f}% YoY")
        if r.get("inst_accum") and not p.get("inst_accum"):
            add(sym, "inst_accum", "Institutional accumulation")
        if r.get("fresh_bo") and not p.get("fresh_bo") and r.get("resistance") is None:
            add(sym, "breakout", "Broke a major resistance (52-week high)")
        if r.get("healthy_pullback") and not p.get("healthy_pullback"):
            add(sym, "pullback", "Healthy correction in an uptrend", f"{r.get('from_hi52')}% from the 52-week high")
    return out


async def _episodes(prev: dict, new: dict, as_of: str) -> None:
    """Open an episode when a stock qualifies, close it when it stops qualifying; keep the open ones marked."""
    open_eps = {d["sym"]: d async for d in episodes.find({"end": None})}
    ops = []
    for sym, r in new.items():
        e = open_eps.get(sym)
        if r.get("qualified") and not e:
            ops.append(("insert", {"sym": sym, "name": r.get("name"), "start": as_of, "start_px": r.get("close"),
                                   "start_overall": r.get("overall"), "start_fund": r.get("fund"),
                                   "start_bull": r.get("bull"), "start_stage": r.get("stage"),
                                   "start_rating": r.get("rating"), "end": None, "peak_px": r.get("close"),
                                   "last_px": r.get("close"), "last_day": as_of, "sector": r.get("sector"),
                                   "cap_bucket": r.get("cap_bucket"), "first_run": not prev}))
        elif e:
            c = r.get("close")
            upd = {"last_px": c, "last_day": as_of, "peak_px": max(e.get("peak_px") or 0, c or 0)}
            if c and e.get("start_px"):
                upd["ret"] = round((c / e["start_px"] - 1) * 100, 2)
            if not r.get("qualified"):
                upd.update({"end": as_of, "end_px": c, "end_stage": r.get("stage"),
                            "end_reason": ", ".join(GATE_LABELS.get(k, k) for k in r.get("failed_gates") or [])})
            ops.append(("update", e["_id"], upd))
    for sym, e in open_eps.items():
        if sym not in new:
            ops.append(("update", e["_id"], {"end": as_of, "end_px": e.get("last_px"), "end_reason": "no longer listed or priced"}))
    for op in ops:
        if op[0] == "insert":
            await episodes.insert_one(op[1])
        else:
            await episodes.update_one({"_id": op[1]}, {"$set": op[2]})
    # later returns of closed episodes, kept current for a year after exit
    async for e in episodes.find({"end": {"$ne": None}, "end_px": {"$ne": None}}):
        r = new.get(e["sym"])
        if r and r.get("close") and e.get("end_px"):
            await episodes.update_one({"_id": e["_id"]}, {"$set": {"after_exit_px": r["close"], "after_exit_day": as_of,
                                                                   "after_exit_ret": round((r["close"] / e["end_px"] - 1) * 100, 2)}})


def _annotate(out_rows: dict) -> None:
    """Sector leaders: the top three combined scores (70+) in each sector."""
    by_sec = defaultdict(list)
    for sym, r in out_rows.items():
        if r.get("overall") is not None and r.get("sector"):
            by_sec[r["sector"]].append(r)
    for sec, xs in by_sec.items():
        xs.sort(key=lambda r: -r["overall"])
        for i, r in enumerate(xs):
            r["sector_rank"] = i + 1
            r["sector_n"] = len(xs)
            r["sector_leader"] = bool(i < 3 and r["overall"] >= 70)


def _write_details(details: dict, as_of: str) -> None:
    for sym, d in details.items():
        try:
            store._write_gz(store._p("detail", f"{sym}.json.gz"), {**d, "as_of": as_of})
        except OSError:
            pass


def read_detail(sym: str) -> dict | None:
    return store._read_gz(store._p("detail", f"{sym}.json.gz"))


async def _snapshot(out_rows: dict, as_of: str) -> None:
    snap = {s: [r.get("overall"), r.get("fund"), r.get("bull"), r.get("stage"), 1 if r.get("qualified") else 0, r.get("close")]
            for s, r in out_rows.items()}
    await asyncio.to_thread(store._write_gz, store._p("daily", f"{as_of}.json.gz"), snap)


def _summary(out: dict, header: dict, ev: list, cfg: dict) -> dict:
    rs = list(out.values())
    q = [r for r in rs if r.get("qualified")]

    def avg(xs):
        xs = [x for x in xs if x is not None]
        return round(sum(xs) / len(xs), 1) if xs else None

    def top(key, filt, n=10):
        xs = [r for r in rs if filt(r) and r.get(key) is not None]
        xs.sort(key=lambda r: -r[key])
        return [{"symbol": r["symbol"], "name": r.get("name"), "value": r.get(key), "stage": r.get("stage"),
                 "overall": r.get("overall"), "fund": r.get("fund"), "bull": r.get("bull"), "close": r.get("close")} for r in xs[:n]]

    by_stage = defaultdict(int)
    by_rating = defaultdict(int)
    by_cap = defaultdict(int)
    for r in rs:
        by_stage[r.get("stage") or 0] += 1
        if r.get("rating"):
            by_rating[r["rating"]] += 1
    for r in q:
        by_cap[r.get("cap_bucket") or "Unknown"] += 1
    sectors = defaultdict(lambda: {"n": 0, "q": 0, "fund": [], "bull": []})
    for r in rs:
        s = r.get("sector") or "Unknown"
        sectors[s]["n"] += 1
        sectors[s]["q"] += 1 if r.get("qualified") else 0
        sectors[s]["fund"].append(r.get("fund"))
        sectors[s]["bull"].append(r.get("bull"))
    sec_rows = [{"sector": s, "stocks": v["n"], "qualified": v["q"], "avg_fund": avg(v["fund"]), "avg_bull": avg(v["bull"]),
                 **{k: (header["sectors"].get(s) or {}).get(k) for k in ("r1m", "r3m", "r6m", "breadth50", "r3m_pct")}}
                for s, v in sectors.items()]
    sec_rows.sort(key=lambda x: -(x.get("r3m") if x.get("r3m") is not None else -999))
    kinds = defaultdict(int)
    for e in ev:
        kinds[e["kind"]] += 1
    # do the categories double count? Pearson correlation of every pair across the stocks that have both
    keys = list(S.DEFAULT_WEIGHTS)
    corr = []
    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            xs = [(r["cats"][a], r["cats"][b]) for r in rs if (r.get("cats") or {}).get(a) is not None
                  and (r.get("cats") or {}).get(b) is not None]
            if len(xs) >= 50:
                xa = np.array([x for x, _ in xs])
                xb = np.array([y for _, y in xs])
                if xa.std() > 0 and xb.std() > 0:
                    corr.append({"a": a, "b": b, "r": round(float(np.corrcoef(xa, xb)[0, 1]), 2), "n": len(xs)})
    corr.sort(key=lambda c: -abs(c["r"]))
    return {
        "as_of": header["as_of"], "at": datetime.now(timezone.utc), "market": header.get("market"),
        "scanned": len(rs), "fund_strong": sum(1 for r in rs if r.get("strong_fund")), "qualified": len(q),
        "early": sum(1 for r in rs if r.get("stage") == 2), "early_candidates": sum(1 for r in rs if r.get("early_candidate")),
        "confirmed": sum(1 for r in rs if r.get("stage") in (3, 4, 5, 6, 7)),
        "strong": sum(1 for r in rs if r.get("stage") in (4, 5)),
        "new_today": kinds.get("qualified", 0), "removed_today": kinds.get("disqualified", 0),
        "approaching_bo": sum(1 for r in rs if r.get("potential_bo") and r.get("strong_fund")),
        "improving_fund": kinds.get("fund_upgrade", 0), "weakening": sum(1 for r in rs if r.get("weakening") and r.get("strong_fund")),
        "avg_fund": avg([r.get("fund") for r in rs]), "avg_bull": avg([r.get("bull") for r in rs]),
        "avg_fund_q": avg([r.get("fund") for r in q]), "avg_bull_q": avg([r.get("bull") for r in q]),
        "top_fund": top("fund", lambda r: True), "top_early": top("fund", lambda r: r.get("early_candidate")),
        "top_momentum": top("momentum", lambda r: r.get("strong_fund")),
        "by_stage": {str(k): v for k, v in sorted(by_stage.items())}, "by_rating": dict(by_rating),
        "by_cap_qualified": dict(by_cap), "sectors": sec_rows, "events_today": dict(kinds),
        "weights": cfg["weights"], "thresholds": cfg["thresholds"], "score_corr": corr[:12],
    }


# ── intraday prices ──────────────────────────────────────────────────────────────


async def intraday_prices() -> dict:
    """Last traded prices for the shortlist (qualified, early candidates, strong fundamentals in stages 2-7, and the
    watchlist), from Angel in batches of 50. Prices only; scores move once a day."""
    from app.core.db import instruments_collection
    from app.services.stock_options import batched_ltp
    wl = [d["_id"] async for d in watchlist.find({}, {"_id": 1})]
    short = [d["_id"] async for d in rows.find({"$or": [{"qualified": True}, {"early_candidate": True},
                                                         {"strong_fund": True, "stage": {"$in": [2, 3, 4, 5, 6, 7]}}]},
                                                {"_id": 1}).limit(400)]
    syms = sorted(set(short) | set(wl))
    if not syms:
        return {"symbols": 0}
    eq = {d["symbol"]: d async for d in instruments_collection.find(
        {"asset_class": "EQUITY", "symbol": {"$in": syms}, "angel_token": {"$ne": None}}, {"symbol": 1, "angel_token": 1})}
    tok2sym = {str(d["angel_token"]): s for s, d in eq.items()}
    px = await batched_ltp({"NSE": list(tok2sym)})
    at = datetime.now(timezone.utc)
    ops = []
    closes = {d["_id"]: d.get("close") async for d in rows.find({"_id": {"$in": list(eq)}}, {"close": 1})}
    for tok, ltp in px.items():
        s = tok2sym.get(str(tok))
        if not s or not ltp:
            continue
        c = closes.get(s)
        ops.append(UpdateOne({"_id": s}, {"$set": {"ltp": round(float(ltp), 2), "ltp_at": at,
                                                     "ltp_chg": round((float(ltp) / c - 1) * 100, 2) if c else None}}))
    if ops:
        await rows.bulk_write(ops, ordered=False)
    state["intraday_at"] = at
    await meta.update_one({"_id": "status"}, {"$set": {"intraday_at": at, "intraday_n": len(ops)}}, upsert=True)
    return {"symbols": len(syms), "priced": len(ops)}


# ── the loop ─────────────────────────────────────────────────────────────────────


async def loop() -> None:
    from app.services.desk_switches import is_on
    await asyncio.sleep(START_DELAY)
    while True:
        try:
            if await is_on(SWITCH):
                now = now_ist()
                d = now.date()
                trading = d.weekday() < 5 and market_calendar.is_listed_trading_day(d)
                hm = now.strftime("%H:%M")
                if trading and "09:15" <= hm <= "15:35":
                    await intraday_prices()
                st = await meta.find_one({"_id": "status"}, {"as_of": 1, "ok": 1}) or {}
                from app.services import nse_market
                want = nse_market.expected_close_day(now).isoformat()
                if (st.get("as_of") != want or not st.get("ok")) and not ("09:00" <= hm <= "15:45" and trading):
                    await run(reason="scheduled")
        except Exception:                 # noqa: BLE001 - the loop never dies
            logger.exception("bull_run: loop cycle failed")
        await asyncio.sleep(CYCLE)
