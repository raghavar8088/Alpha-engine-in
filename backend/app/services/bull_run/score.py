"""Scores, the combined score, rating, qualification, risk flags and forecast ranges for the Bull-Run module.

Pure (no I/O, no app imports). Every category score is 0-100 and carries its parts (value, score, weight), so the
stock page can show the whole calculation. A part with no data is left out and its weight goes to the parts present;
a category with no parts at all is None, never 0.

THE COMBINED SCORE uses the owner's weights (configurable on the page and stored in the module's meta):
  revenue and earnings growth 15, profitability and returns 10, debt and cash flow 10, business quality 10,
  management and governance 5, valuation and growth potential 10  (fundamentals 60)
  price momentum and trend 15, technical indicators 10, volume and participation 5, relative strength and sector 5,
  breakout quality and sustainability 5  (technical 40)
Each raw measure feeds exactly one category, so nothing is counted twice. The trend template, CAN SLIM and Piotroski
checklists are shown, not added: their ingredients are already scored once.
"""

from __future__ import annotations

import math

DEFAULT_WEIGHTS = {"growth": 15.0, "profitability": 10.0, "debt_cash": 10.0, "business": 10.0, "governance": 5.0,
                   "valuation": 10.0, "momentum": 15.0, "technical": 10.0, "volume": 5.0, "rs_sector": 5.0,
                   "breakout": 5.0}
CATEGORY_LABELS = {"growth": "Revenue and earnings growth", "profitability": "Profitability and return ratios",
                   "debt_cash": "Debt and cash flow strength", "business": "Business quality and competitive advantage",
                   "governance": "Management and corporate governance", "valuation": "Valuation and growth potential",
                   "momentum": "Price momentum and trend strength", "technical": "Technical indicators",
                   "volume": "Volume and market participation", "rs_sector": "Relative strength and sector momentum",
                   "breakout": "Breakout quality and trend sustainability"}
FUND_KEYS = ("growth", "profitability", "debt_cash", "business", "governance", "valuation")
TECH_KEYS = ("momentum", "technical", "volume", "rs_sector", "breakout")
DEFAULT_THRESHOLDS = {"fund_min": 80.0, "bull_min": 75.0, "overall_min": 80.0, "liq_min_cr": 1.0,
                      "stages": [3, 4, 5, 6, 7], "fund_coverage_min": 0.6}
RATINGS = ((95, "exceptional", "Exceptional"), (90, "excellent", "Excellent"), (85, "very_strong", "Very Strong"),
           (80, "strong", "Strong"), (75, "good", "Good"), (70, "moderate", "Moderate"), (60, "average", "Average"),
           (-1, "weak", "Weak"))
LEVELS = {"low": 1, "moderate": 2, "high": 3, "very_high": 4}
LEVEL_LABEL = {"low": "Low", "moderate": "Moderate", "high": "High", "very_high": "Very High"}
LEVEL_POINTS = {"low": 3, "moderate": 10, "high": 25, "very_high": 45}


def band(x, pts):
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return None
    if x <= pts[0][0]:
        return float(pts[0][1])
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if x <= x1:
            return float(y0 + (y1 - y0) * (x - x0) / (x1 - x0)) if x1 != x0 else float(y1)
    return float(pts[-1][1])


def frac(a, n, min_n=3):
    return (a / n) if n and n >= min_n else None


def _r(v, d=1):
    return None if v is None else round(float(v), d)


def category(parts: list[tuple[str, str, object, str, float | None, float]]) -> dict:
    """parts: (key, label, raw value, unit, score or None, weight) -> {"score", "coverage", "parts"}."""
    live = [p for p in parts if p[4] is not None]
    total = sum(p[5] for p in parts)
    out = [{"k": k, "label": lbl, "value": (_r(v, 2) if isinstance(v, (int, float)) and not isinstance(v, bool) else v),
            "unit": u, "score": _r(s, 0), "weight": w} for k, lbl, v, u, s, w in parts]
    if not live:
        return {"score": None, "coverage": 0.0, "parts": out}
    lw = sum(p[5] for p in live)
    sc = sum(p[4] * p[5] for p in live) / lw
    return {"score": round(sc, 1), "coverage": round(lw / total, 2) if total else 0.0, "parts": out}


def _yn(b, yes=100.0, no=40.0):
    return None if b is None else (yes if b else no)


# ── fundamental categories ───────────────────────────────────────────────────────


def growth(f: dict) -> dict:
    sales = [(-10, 0), (0, 20), (8, 45), (15, 70), (25, 90), (35, 100)]
    prof = [(-10, 0), (0, 20), (10, 45), (18, 70), (30, 90), (45, 100)]
    p = [("sales_cagr3", "Revenue CAGR, 3 years", f.get("sales_cagr3"), "%", band(f.get("sales_cagr3"), sales), .15),
         ("profit_cagr3", "Profit CAGR, 3 years", f.get("profit_cagr3"), "%", band(f.get("profit_cagr3"), prof), .15),
         ("sales_cagr5", "Revenue CAGR, 5 years", f.get("sales_cagr5"), "%", band(f.get("sales_cagr5"), sales), .07),
         ("profit_cagr5", "Profit CAGR, 5 years", f.get("profit_cagr5"), "%", band(f.get("profit_cagr5"), prof), .07),
         ("sales_cagr10", "Revenue CAGR, 10 years", f.get("sales_cagr10"), "%", band(f.get("sales_cagr10"), sales), .04),
         ("profit_cagr10", "Profit CAGR, 10 years", f.get("profit_cagr10"), "%", band(f.get("profit_cagr10"), prof), .04),
         ("eps_cagr3", "EPS CAGR, 3 years", f.get("eps_cagr3"), "%", band(f.get("eps_cagr3"), prof), .08),
         ("op_cagr3", "Operating profit (EBITDA) CAGR, 3 years", f.get("op_cagr3"), "%", band(f.get("op_cagr3"), prof), .06),
         ("q_sales_yoy", f"Latest quarter revenue YoY ({f.get('q_latest') or '-'})", f.get("q_sales_yoy"), "%",
          band(f.get("q_sales_yoy"), [(-15, 0), (0, 25), (10, 55), (20, 80), (35, 100)]), .08),
         ("q_np_yoy", "Latest quarter net profit YoY", f.get("q_np_yoy"), "%",
          band(f.get("q_np_yoy"), [(-30, 0), (0, 25), (15, 55), (25, 80), (50, 100)]), .08),
         ("q_eps_yoy", "Latest quarter EPS YoY", f.get("q_eps_yoy"), "%",
          band(f.get("q_eps_yoy"), [(-30, 0), (0, 25), (15, 55), (25, 80), (50, 100)]), .04),
         ("q_np_accel", "Profit growth accelerating 3 quarters running", f.get("q_np_accel"), "yes/no",
          _yn(f.get("q_np_accel")), .05),
         ("q_consistency", "Quarters of revenue growth (last 8)",
          f"{f.get('q_sales_up_n')}/{f.get('q_sales_n')}" if f.get("q_sales_n") else None, "",
          band(frac(f.get("q_sales_up_n"), f.get("q_sales_n"), 4), [(0.25, 0), (0.5, 40), (0.75, 75), (1, 100)]), .05),
         ("years_np_up", "Years of profit growth (last 5)",
          f"{f.get('years_np_up')}/{f.get('years_n')}" if f.get("years_n") else None, "",
          band(frac(f.get("years_np_up"), f.get("years_n")), [(0.2, 0), (0.4, 35), (0.6, 65), (0.8, 85), (1, 100)]), .04)]
    return category(p)


def profitability(f: dict, ind: dict) -> dict:
    if f.get("lender"):
        p = [("roa", "Return on assets", f.get("roa"), "%", band(f.get("roa"), [(0.3, 5), (0.8, 40), (1.2, 65), (1.8, 88), (2.5, 100)]), .35),
             ("roe", "Return on equity", f.get("roe"), "%", band(f.get("roe"), [(5, 5), (10, 30), (14, 60), (18, 82), (24, 100)]), .30),
             ("roe_5y", "Return on equity, 5-year", f.get("roe_5y"), "%", band(f.get("roe_5y"), [(5, 5), (10, 30), (14, 60), (18, 82), (24, 100)]), .15),
             ("nim_proxy", "Net interest income / assets (NIM proxy)", f.get("nim_proxy"), "%",
              band(f.get("nim_proxy"), [(1.5, 10), (2.5, 40), (3.5, 70), (4.5, 90), (6, 100)]), .20)]
        return category(p)
    opm_rel = (f["opm_ttm"] / ind["opm_med"]) if f.get("opm_ttm") is not None and ind.get("opm_med") and ind["opm_med"] > 0 else None
    roce = [(5, 5), (10, 30), (15, 60), (20, 80), (30, 100)]
    p = [("roce", "Return on capital employed", f.get("roce"), "%", band(f.get("roce"), roce), .25),
         ("roe", "Return on equity", f.get("roe"), "%", band(f.get("roe"), [(5, 5), (10, 30), (15, 60), (20, 80), (28, 100)]), .20),
         ("roce_avg5", "ROCE, 5-year average", f.get("roce_avg5"), "%", band(f.get("roce_avg5"), roce), .15),
         ("roa", "Return on assets", f.get("roa"), "%", band(f.get("roa"), [(1, 10), (4, 40), (8, 70), (12, 90), (18, 100)]), .10),
         ("opm_rel", f"Operating margin vs its industry median ({_r(ind.get('opm_med'))}%)", opm_rel, "x",
          band(opm_rel, [(0.5, 10), (0.8, 40), (1.0, 60), (1.3, 85), (1.8, 100)]), .15),
         ("margin_expansion", "Operating margin vs its 3-year average", f.get("margin_expansion"), "pp",
          band(f.get("margin_expansion"), [(-5, 0), (-2, 30), (0, 55), (2, 80), (5, 100)]), .15)]
    return category(p)


def debt_cash(f: dict) -> dict:
    if f.get("lender"):
        gtrend = None
        if f.get("gnpa") is not None and f.get("gnpa_4q_ago") is not None:
            gtrend = 100.0 if f["gnpa"] <= f["gnpa_4q_ago"] else 40.0
        p = [("gnpa", "Gross NPA", f.get("gnpa"), "%", band(f.get("gnpa"), [(0.5, 100), (1.5, 85), (3, 60), (5, 30), (8, 5)]), .30),
             ("nnpa", "Net NPA", f.get("nnpa"), "%", band(f.get("nnpa"), [(0.2, 100), (0.7, 85), (1.5, 60), (3, 25), (5, 5)]), .25),
             ("gnpa_trend", "Gross NPA lower than 4 quarters ago", None if gtrend is None else gtrend == 100.0, "yes/no", gtrend, .15),
             ("equity_assets", "Net worth / total assets (capital proxy)", f.get("equity_assets"), "%",
              band(f.get("equity_assets"), [(5, 10), (8, 40), (12, 70), (16, 90), (22, 100)]), .30)]
        return category(p)
    ic = f.get("interest_cover")
    ic_s = band(ic, [(1.5, 5), (3, 35), (6, 65), (10, 85), (20, 100)])
    if ic is None and f.get("borrowings") is not None and f["borrowings"] <= 0.01 * (f.get("net_worth") or 1e18):
        ic_s = 100.0                                     # no debt, nothing to cover
    trend = None
    if f.get("debt_falling") is not None:
        trend = 100.0 if f["debt_falling"] else (80.0 if (f.get("de") or 0) < 0.2 else 30.0)
    p = [("de", "Debt / equity", f.get("de"), "x", band(f.get("de"), [(0, 100), (0.1, 95), (0.3, 85), (0.6, 65), (1.0, 40), (2.0, 10), (3, 0)]), .20),
         ("interest_cover", "Interest coverage", ic, "x", ic_s, .15),
         ("debt_ebitda", "Debt / EBITDA", f.get("debt_ebitda"), "x", band(f.get("debt_ebitda"), [(0, 100), (1, 85), (2, 65), (3, 40), (5, 10)]), .10),
         ("debt_trend", "Borrowings lower than 3 years ago", f.get("debt_falling"), "yes/no", trend, .10),
         ("cfo_np3", "Operating cash flow / net profit, 3 years", f.get("cfo_np3"), "x",
          band(f.get("cfo_np3"), [(0.2, 5), (0.5, 35), (0.8, 70), (1.0, 90), (1.2, 100)]), .20),
         ("fcf_years", "Years of positive free cash flow (last 5)",
          f"{f.get('fcf_pos5')}/{f.get('cf_years')}" if f.get("cf_years") else None, "",
          band(frac(f.get("fcf_pos5"), f.get("cf_years")), [(0, 0), (0.4, 30), (0.6, 60), (0.8, 85), (1, 100)]), .15),
         ("cfo_years", "Years of positive operating cash flow (last 5)",
          f"{f.get('cfo_pos5')}/{f.get('cf_years')}" if f.get("cf_years") else None, "",
          band(frac(f.get("cfo_pos5"), f.get("cf_years")), [(0.4, 0), (0.6, 40), (0.8, 75), (1, 100)]), .10)]
    return category(p)


def business(f: dict, ind: dict) -> dict:
    """Proxies only: durability of returns, steadiness of margins, growth record, industry position, share gain."""
    if f.get("lender"):
        dur = band(f.get("roe_10y"), [(5, 5), (10, 35), (14, 65), (18, 88), (22, 100)])
        dur_p = ("roe_10y", "Return on equity, 10-year (durability)", f.get("roe_10y"), "%", dur, .25)
    else:
        dur = band(frac(f.get("roce_15_years"), f.get("roce_years_n"), 5), [(0, 0), (0.4, 35), (0.7, 70), (0.9, 90), (1, 100)])
        dur_p = ("roce_durability", "Years with ROCE 15%+ (durable returns, a moat proxy)",
                 f"{f.get('roce_15_years')}/{f.get('roce_years_n')}" if f.get("roce_years_n") else None, "", dur, .25)
    rank, n_ind = ind.get("sales_rank"), ind.get("n")
    pos = None
    if rank and n_ind and n_ind >= 3:
        pos = 100.0 if rank == 1 else 85.0 if rank <= 3 else 70.0 if rank <= max(3, n_ind * 0.1) else \
            55.0 if rank <= n_ind * 0.25 else 35.0
    gain = (f["sales_cagr3"] - ind["sales_g_med"]) if f.get("sales_cagr3") is not None and ind.get("sales_g_med") is not None else None
    p = [dur_p,
         ("opm_std5", "Operating-margin swings, 5 years (steadiness, a pricing-power proxy)", f.get("opm_std5"), "pp",
          None if f.get("lender") else band(f.get("opm_std5"), [(1, 100), (2.5, 80), (5, 55), (8, 30), (12, 5)]), .20),
         ("years_sales_up", "Years of revenue growth (last 5)",
          f"{f.get('years_sales_up')}/{f.get('years_n')}" if f.get("years_n") else None, "",
          band(frac(f.get("years_sales_up"), f.get("years_n")), [(0.2, 0), (0.4, 35), (0.6, 65), (0.8, 85), (1, 100)]), .15),
         ("industry_rank", f"Revenue rank in its industry ({n_ind or '-'} companies)", rank, "", pos, .20),
         ("share_gain", "Revenue CAGR 3y vs industry median (share gain proxy)", gain, "pp",
          band(gain, [(-15, 0), (-5, 30), (0, 50), (5, 75), (15, 100)]), .20)]
    return category(p)


def governance(f: dict, ctx: dict) -> dict:
    pledge = ctx.get("pledge_pct")
    dil = f.get("shares_chg3") if not ctx.get("dilution_unknown") else None
    p = [("promoter", "Promoter holding", f.get("promoter"), "%",
          None if f.get("no_promoter") else band(f.get("promoter"), [(20, 20), (35, 50), (50, 80), (65, 100)]), .30),
         ("promoter_chg_4q", "Promoter holding change, 4 quarters", f.get("promoter_chg_4q"), "pp",
          None if f.get("no_promoter") else band(f.get("promoter_chg_4q"), [(-5, 0), (-2, 30), (-0.5, 70), (0, 90), (1, 100)]), .30),
         ("pledge", "Promoter shares pledged", pledge, "%",
          band(pledge, [(0, 100), (5, 80), (15, 50), (30, 20), (50, 0)]), .20),
         ("dilution", "Share count change, 3 years", dil, "%",
          band(dil, [(0, 100), (2, 90), (5, 60), (10, 30), (20, 0)]), .10),
         ("dividends", "Years paying a dividend (last 5)", f.get("div_years5"), "",
          band(f.get("div_years5"), [(0, 30), (2, 60), (4, 90), (5, 100)]), .10)]
    out = category(p)
    if ctx.get("auditor_resigned") and out["score"] is not None:
        out["score"] = min(out["score"], 30.0)
        out["capped"] = "an auditor resigned in the last year"
    return out


def valuation(f: dict, v: dict, ind: dict) -> dict:
    """`v`: the live valuation (P/E, P/B, PEG, EV/EBITDA, FCF yield) priced at the latest close."""
    pe_rel = (v["pe"] / ind["pe_med"]) if v.get("pe") and v["pe"] > 0 and ind.get("pe_med") and ind["pe_med"] > 0 else None
    if f.get("lender"):
        pb_rel = (v["pb"] / ind["pb_med"]) if v.get("pb") and ind.get("pb_med") else None
        just = (v["pb"] / (f["roe"] / 10)) if v.get("pb") and f.get("roe") and f["roe"] > 0 else None
        p = [("pb_rel", f"P/B vs industry median ({_r(ind.get('pb_med'), 2)})", pb_rel, "x",
              band(pb_rel, [(0.4, 100), (0.7, 85), (1.0, 65), (1.5, 40), (2.5, 15), (4, 0)]), .35),
             ("pb_roe", "P/B per 10% of ROE", just, "x", band(just, [(0.5, 100), (1, 75), (1.5, 50), (2.5, 20), (4, 0)]), .35),
             ("pe_rel", f"P/E vs industry median ({_r(ind.get('pe_med'))})", pe_rel, "x",
              band(pe_rel, [(0.4, 100), (0.7, 85), (1.0, 65), (1.5, 40), (2.5, 15), (4, 0)]), .30)]
        return category(p)
    pe_hist = (v["pe"] / v["pe_hist_med"]) if v.get("pe") and v["pe"] > 0 and v.get("pe_hist_med") else None
    p = [("pe_rel", f"P/E vs industry median ({_r(ind.get('pe_med'))})", pe_rel, "x",
          band(pe_rel, [(0.4, 100), (0.7, 85), (1.0, 65), (1.5, 40), (2.5, 15), (4, 0)]), .30),
         ("peg", "PEG (P/E / 3-year profit CAGR)", v.get("peg"), "x",
          band(v.get("peg"), [(0.5, 100), (1, 85), (1.5, 65), (2, 45), (3, 20), (5, 0)]), .30),
         ("pe_hist", "P/E vs its own 5-year median", pe_hist, "x",
          band(pe_hist, [(0.6, 100), (0.9, 75), (1.1, 55), (1.5, 30), (2.2, 0)]), .15),
         ("ev_ebitda", "EV / EBITDA", v.get("ev_ebitda"), "x",
          band(v.get("ev_ebitda"), [(5, 100), (10, 80), (15, 60), (25, 35), (40, 10), (60, 0)]), .15),
         ("fcf_yield", "Free-cash-flow yield", v.get("fcf_yield"), "%",
          band(v.get("fcf_yield"), [(-3, 5), (0, 30), (2, 60), (4, 85), (6, 100)]), .10)]
    return category(p)


def institutional(f: dict, deals: dict | None) -> dict:
    net = (deals or {}).get("net_inst")
    p = [("inst", "FII + DII holding", f.get("inst"), "%", band(f.get("inst"), [(2, 10), (10, 40), (20, 65), (35, 90), (50, 100)]), .20),
         ("inst_chg_1q", "FII + DII change, last quarter", f.get("inst_chg_1q"), "pp",
          band(f.get("inst_chg_1q"), [(-2, 0), (-0.5, 30), (0, 50), (0.5, 75), (1.5, 100)]), .25),
         ("inst_chg_4q", "FII + DII change, 4 quarters", f.get("inst_chg_4q"), "pp",
          band(f.get("inst_chg_4q"), [(-5, 0), (-1, 30), (0, 50), (2, 80), (5, 100)]), .30),
         ("holders_chg_4q", "Shareholder count change, 4 quarters", f.get("holders_chg_4q"), "%",
          band(f.get("holders_chg_4q"), [(-20, 90), (0, 60), (30, 40), (100, 20)]), .10),
         ("deals", "Bulk/block deals, last 90 days (institutional net)",
          None if net is None else ("net buying" if net > 0 else "net selling" if net < 0 else "flat"), "",
          None if net is None else (100.0 if net > 0 else 30.0 if net < 0 else 50.0), .15)]
    return category(p)


def sector(st: dict | None) -> dict:
    st = st or {}
    p = [("sector_r3m_pct", "Sector's 3-month median return, percentile among sectors", st.get("r3m_pct"), "",
          st.get("r3m_pct"), .40),
         ("breadth50", "Sector stocks above their 50-day average", st.get("breadth50"), "%",
          band(st.get("breadth50"), [(20, 0), (40, 35), (55, 60), (70, 85), (85, 100)]), .35),
         ("rotation", "Sector's 1-month rank gain (rotation in)", st.get("rank_gain"), "places",
          band(st.get("rank_gain"), [(-10, 20), (0, 50), (5, 75), (10, 100)]), .25)]
    return category(p)


# ── combining ────────────────────────────────────────────────────────────────────


def combine(cats: dict[str, float | None], weights: dict[str, float]) -> dict:
    """The fundamental score, the combined score and how much of the weight had data."""
    def wm(keys):
        live = [(cats[k], weights.get(k, 0.0)) for k in keys if cats.get(k) is not None and weights.get(k, 0.0) > 0]
        tot = sum(weights.get(k, 0.0) for k in keys)
        if not live:
            return None, 0.0
        lw = sum(w for _, w in live)
        return sum(v * w for v, w in live) / lw, (lw / tot if tot else 0.0)

    fs, fcov = wm(FUND_KEYS)
    ts, tcov = wm(TECH_KEYS)
    allk = FUND_KEYS + TECH_KEYS
    ov, ocov = wm(allk)
    n_f = sum(1 for k in FUND_KEYS if cats.get(k) is not None)
    return {"fund": _r(fs), "fund_cov": round(fcov, 2), "fund_n": n_f, "tech_half": _r(ts), "tech_cov": round(tcov, 2),
            "overall": _r(ov), "overall_cov": round(ocov, 2)}


def rating(score) -> tuple[str | None, str | None]:
    if score is None:
        return None, None
    for lo, key, label in RATINGS:
        if score >= lo:
            return key, label
    return "weak", "Weak"


def validate_weights(w: dict) -> tuple[dict | None, str | None]:
    out = {}
    for k in DEFAULT_WEIGHTS:
        try:
            v = float(w.get(k, DEFAULT_WEIGHTS[k]))
        except (TypeError, ValueError):
            return None, f"{k} is not a number"
        if v < 0 or v > 50:
            return None, f"{CATEGORY_LABELS[k]} must be between 0 and 50"
        out[k] = round(v, 2)
    if abs(sum(out.values()) - 100) > 0.01:
        return None, f"the weights add up to {sum(out.values()):g}, not 100"
    if sum(out[k] for k in FUND_KEYS) == 0 or sum(out[k] for k in TECH_KEYS) == 0:
        return None, "both halves need some weight"
    return out, None


def validate_thresholds(t: dict) -> tuple[dict | None, str | None]:
    out = dict(DEFAULT_THRESHOLDS)
    for k in ("fund_min", "bull_min", "overall_min"):
        if k in t:
            try:
                v = float(t[k])
            except (TypeError, ValueError):
                return None, f"{k} is not a number"
            if not 0 <= v <= 100:
                return None, f"{k} must be 0-100"
            out[k] = v
    if "liq_min_cr" in t:
        try:
            out["liq_min_cr"] = max(0.0, float(t["liq_min_cr"]))
        except (TypeError, ValueError):
            return None, "liq_min_cr is not a number"
    if "stages" in t:
        st = sorted({int(s) for s in t["stages"] if str(s).isdigit() and 1 <= int(s) <= 9})
        if not st:
            return None, "pick at least one stage"
        out["stages"] = st
    return out, None


def qualify(r: dict, thr: dict) -> tuple[bool, list[dict]]:
    """Every gate with the stock's value against it. Qualified when all pass."""
    def g(k, label, v, need, ok):
        return {"k": k, "label": label, "value": v, "need": need, "ok": bool(ok)}
    stg = r.get("stage")
    gates = [
        g("fund", "Fundamental Strength Score", r.get("fund"), f">= {thr['fund_min']:g}",
          r.get("fund") is not None and r["fund"] >= thr["fund_min"]),
        g("bull", "Bull-Run Strength Score", r.get("bull"), f">= {thr['bull_min']:g}",
          r.get("bull") is not None and r["bull"] >= thr["bull_min"]),
        g("overall", "Overall Combined Score", r.get("overall"), f">= {thr['overall_min']:g}",
          r.get("overall") is not None and r["overall"] >= thr["overall_min"]),
        g("trend", "Confirmed bullish trend (stage)", r.get("stage_label"),
          "stage " + ", ".join(str(s) for s in thr["stages"]), stg in thr["stages"]),
        g("liquidity", "Liquidity: median daily traded value, 3 months", r.get("tv_3m"),
          f">= Rs {thr['liq_min_cr']:g} Cr", r.get("tv_3m") is not None and r["tv_3m"] >= thr["liq_min_cr"]),
        g("data", "Reliable, current financial data", r.get("data_note") or "current",
          f"coverage {thr['fund_coverage_min'] * 100:.0f}%+, latest quarter not overdue", r.get("data_ok")),
        g("flags", "No critical financial or governance red flag", r.get("critical") or "none",
          "no very-high flag, and no high flag on losses, cash flow, debt, dilution, promoter selling or pledge, "
          "manipulation or surveillance", not r.get("critical")),
    ]
    return all(x["ok"] for x in gates), gates


# ── risks ────────────────────────────────────────────────────────────────────────


def risk_summary(flags: list[dict]) -> dict:
    pts = min(100, sum(LEVEL_POINTS[x["level"]] for x in flags))
    worst = max((LEVELS[x["level"]] for x in flags), default=0)
    if worst >= 4 or pts >= 70:
        lvl = "very_high"
    elif worst >= 3 or pts >= 45:
        lvl = "high"
    elif worst >= 2 or pts >= 20:
        lvl = "moderate"
    else:
        lvl = "low"
    return {"risk_score": pts, "risk_level": lvl, "risk_label": LEVEL_LABEL[lvl]}


# Flags that block qualification: any very-high flag, or a high one on the company's finances or governance (the
# owner's "no critical financial or corporate governance red flags"). Price, liquidity and valuation flags only inform
# the risk level.
CRITICAL_HIGH = {"loss", "negative_equity", "interest", "cfo_neg", "promoter_selling", "pledge", "auditor", "dilution",
                 "debt", "npa", "manipulation", "operator", "surveillance", "revenue_down"}


def is_critical(x: dict) -> bool:
    return x.get("level") == "very_high" or (x.get("level") == "high" and x.get("k") in CRITICAL_HIGH)


def flag(k, label, level, why) -> dict:
    return {"k": k, "label": label, "level": level, "level_label": LEVEL_LABEL[level], "why": why}


def fundamental_flags(f: dict, v: dict, ind: dict, ctx: dict) -> list[dict]:
    out = []
    pe, pe_med = v.get("pe"), ind.get("pe_med")
    if pe and pe > 0:
        if pe_med and pe > 2.5 * pe_med and pe > 80:
            out.append(flag("valuation", "Excessive valuation", "high", f"P/E {pe:.0f}, {pe / pe_med:.1f}x its industry median of {pe_med:.0f}"))
        elif v.get("peg") is not None and v["peg"] > 4:
            out.append(flag("valuation", "Excessive valuation", "high", f"PEG {v['peg']:.1f}: price far ahead of profit growth"))
        elif pe_med and pe > 1.8 * pe_med:
            out.append(flag("valuation", "Rich valuation", "moderate", f"P/E {pe:.0f}, {pe / pe_med:.1f}x its industry median"))
    if not f.get("lender"):
        de = f.get("de")
        if de is not None and de > 2:
            out.append(flag("debt", "High debt", "high", f"debt {de:.2f}x net worth"))
        elif de is not None and de > 1:
            out.append(flag("debt", "High debt", "moderate", f"debt {de:.2f}x net worth"))
        ic = f.get("interest_cover")
        if ic is not None and ic < 1.5:
            out.append(flag("interest", "Interest barely covered", "high", f"operating earnings cover interest {ic:.1f}x"))
        if f.get("cfo_np3") is not None and f["cfo_np3"] < 0.5:
            out.append(flag("cfo", "Weak operating cash flow", "moderate", f"3 years' operating cash was {f['cfo_np3']:.2f}x reported profit"))
        if f.get("cf_years") and f.get("cfo_pos5") is not None and f["cf_years"] >= 3 and f["cfo_pos5"] <= f["cf_years"] - 2:
            out.append(flag("cfo_neg", "Operating cash flow negative in several years", "high",
                            f"positive in only {f['cfo_pos5']} of {f['cf_years']} years"))
        fs = [x for x in (f.get("fcf_series") or [])[-3:] if x is not None]
        if len(fs) == 3 and all(x < 0 for x in fs):
            out.append(flag("fcf", "Negative free cash flow", "moderate", "free cash flow below zero in each of the last 3 years"))
        if f.get("accruals") is not None and f["accruals"] > 0.10:
            out.append(flag("accruals", "Accounting-quality warning: high accruals", "moderate",
                            f"profit exceeded operating cash by {f['accruals'] * 100:.0f}% of total assets"))
        dd, ddp = f.get("debtor_days"), f.get("debtor_days_prev")
        if dd and ddp and ddp > 0 and dd > ddp * 1.3 and dd - ddp > 15 and (f.get("sales_ttm_g") or 0) < 10:
            out.append(flag("receivables", "Receivables piling up", "moderate", f"debtor days {ddp:.0f} -> {dd:.0f} while sales grew under 10%"))
    else:
        if f.get("gnpa") is not None and f["gnpa"] > 5:
            out.append(flag("npa", "Weak asset quality", "high", f"gross NPA {f['gnpa']:.1f}%"))
        elif f.get("gnpa") is not None and f["gnpa"] > 3:
            out.append(flag("npa", "Asset quality watch", "moderate", f"gross NPA {f['gnpa']:.1f}%"))
    if f.get("sales_cagr3") is not None and f["sales_cagr3"] < 0 and (f.get("sales_ttm_g") or 0) < 0:
        out.append(flag("revenue_down", "Declining revenue", "high", f"revenue CAGR {f['sales_cagr3']:.0f}% over 3 years and falling on a TTM basis"))
    elif f.get("q_sales_yoy") is not None and f["q_sales_yoy"] < -10:
        out.append(flag("revenue_down", "Revenue fell in the latest quarter", "moderate", f"{f['q_sales_yoy']:.0f}% YoY ({f.get('q_latest')})"))
    if f.get("np_ttm") is not None and f["np_ttm"] < 0:
        out.append(flag("loss", "Loss-making", "high", "trailing twelve months' net profit is negative"))
    elif f.get("q_np_yoy") is not None and f["q_np_yoy"] < -25:
        out.append(flag("profit_down", "Profit fell sharply in the latest quarter", "moderate", f"{f['q_np_yoy']:.0f}% YoY"))
    if f.get("margin_expansion") is not None and f["margin_expansion"] < -5:
        out.append(flag("margin_down", "Margins contracting", "moderate", f"operating margin {f['margin_expansion']:.1f}pp below its 3-year average"))
    if f.get("other_income_share") is not None and f["other_income_share"] > 40:
        out.append(flag("other_income", "Profit leans on other income", "moderate",
                        f"other income was {f['other_income_share']:.0f}% of pre-tax profit (one-off or treasury income)"))
    pc = f.get("promoter_chg_4q")
    if pc is not None and not f.get("no_promoter"):
        if pc <= -3:
            out.append(flag("promoter_selling", "Promoter selling", "high", f"promoter holding down {abs(pc):.1f}pp in 4 quarters"))
        elif pc <= -1:
            out.append(flag("promoter_selling", "Promoter selling", "moderate", f"promoter holding down {abs(pc):.1f}pp in 4 quarters"))
    pl = ctx.get("pledge_pct")
    if pl is not None:
        if pl > 50:
            out.append(flag("pledge", "Very high promoter pledging", "very_high", f"{pl:.0f}% of promoter shares pledged"))
        elif pl > 25:
            out.append(flag("pledge", "High promoter pledging", "high", f"{pl:.0f}% of promoter shares pledged"))
        elif pl > 10:
            out.append(flag("pledge", "Promoter pledging", "moderate", f"{pl:.0f}% of promoter shares pledged"))
    ic4 = f.get("inst_chg_4q")
    if ic4 is not None and ic4 <= -3:
        out.append(flag("inst_selling", "Institutional selling", "moderate", f"FII + DII holding down {abs(ic4):.1f}pp in 4 quarters"))
    if ctx.get("auditor_resigned"):
        out.append(flag("auditor", "Auditor resignation", "very_high", ctx["auditor_resigned"]))
    if ctx.get("regulatory"):
        out.append(flag("regulatory", "Regulatory matter disclosed", "moderate", ctx["regulatory"]))
    dil = f.get("shares_chg3") if not ctx.get("dilution_unknown") else None
    if dil is not None and dil > 10:
        out.append(flag("dilution", "Heavy equity dilution", "high", f"share count up {dil:.0f}% in 3 years"))
    elif dil is not None and dil > 5:
        out.append(flag("dilution", "Equity dilution", "moderate", f"share count up {dil:.0f}% in 3 years"))
    if ctx.get("preferential"):
        out.append(flag("preferential", "Preferential allotment", "moderate", ctx["preferential"]))
    if f.get("net_worth") is not None and f["net_worth"] <= 0:
        out.append(flag("negative_equity", "Negative net worth", "very_high", "liabilities exceed assets"))
    return out


def market_flags(t: dict, ctx: dict) -> list[dict]:
    """Price, liquidity and speculation flags from the latest session."""
    out = []
    tv = t.get("tv_3m")
    if tv is not None:
        if tv < 1:
            out.append(flag("liquidity", "Low liquidity", "high", f"median daily traded value Rs {tv:.2f} Cr over 3 months"))
        elif tv < 5:
            out.append(flag("liquidity", "Thin liquidity", "moderate", f"median daily traded value Rs {tv:.1f} Cr"))
    if ctx.get("gsm"):
        out.append(flag("surveillance", "Exchange surveillance: GSM", "very_high", f"NSE graded surveillance ({ctx['gsm']})"))
    elif ctx.get("asm"):
        lvl = "high" if ctx.get("asm_long") else "moderate"
        out.append(flag("surveillance", "Exchange surveillance: ASM", lvl, f"NSE additional surveillance ({ctx['asm']})"))
    r3, mcap, dl = t.get("r3m"), t.get("mcap"), t.get("deliv_20d")
    manip = r3 is not None and r3 >= 100 and mcap is not None and mcap < 2000 and dl is not None and dl < 30
    if manip:
        out.append(flag("manipulation", "Possible price-manipulation pattern", "high",
                        f"+{r3:.0f}% in 3 months on a Rs {mcap:.0f} Cr company with {dl:.0f}% delivery"))
    if t.get("circuit_days") and t["circuit_days"] >= 3:
        lvl = "high" if manip or (mcap is not None and mcap < 2000) else "moderate"
        out.append(flag("operator", "Operator-style rally", lvl,
                        f"{t['circuit_days']} sessions in the last 20 closed at the day's high on a near-band rise"))
    if t.get("spike_unexplained"):
        out.append(flag("volume_spike", "Unexplained volume spike", "moderate", t["spike_unexplained"]))
    r1 = t.get("r1m")
    rsi = t.get("rsi")
    if (r1 is not None and r1 >= 50) or (rsi is not None and rsi >= 85):
        out.append(flag("speculation", "Excessive speculation", "high",
                        ", ".join(x for x in (f"1 month {r1:+.0f}%" if r1 is not None else None,
                                              f"RSI {rsi:.0f}" if rsi is not None else None) if x)))
    elif r1 is not None and r1 >= 30:
        out.append(flag("speculation", "Speculative pace", "moderate", f"+{r1:.0f}% in a month"))
    if ctx.get("sector_weak"):
        out.append(flag("sector", "Weakening sector momentum", "moderate", ctx["sector_weak"]))
    if t.get("bear_div"):
        out.append(flag("divergence", "Bearish RSI divergence", "moderate", "price made a new high that RSI did not confirm (last 10 sessions)"))
    e50, e200 = t.get("ext50"), t.get("ext200")
    ext = ", ".join(x for x in (f"{e50:+.0f}% above the 50-day" if e50 is not None else None,
                                f"{e200:+.0f}% above the 200-day" if e200 is not None else None) if x)
    if (e50 is not None and e50 >= 40) or (e200 is not None and e200 >= 100):
        out.append(flag("extended", "Very overextended", "high", ext))
    elif (e50 is not None and e50 >= 25) or (e200 is not None and e200 >= 70):
        out.append(flag("extended", "Overextended", "moderate", ext))
    if t.get("failed_bo"):
        out.append(flag("failed_breakout", "Failed breakout", "moderate", "a 52-week-high breakout in the last 20 sessions has fallen 5%+ back below its level"))
    if t.get("support_break"):
        out.append(flag("support", "Major support broken", "high", t["support_break"]))
    return out


def reversal_risk(t: dict) -> tuple[str, list[str]]:
    """Low / Moderate / High / Very High, with the reasons."""
    why, pts = [], 0
    if t.get("bear_div"):
        pts += 2
        why.append("bearish RSI divergence")
    if (t.get("ext50") or 0) >= 25:
        pts += 2
        why.append(f"{t['ext50']:.0f}% above the 50-day")
    if (t.get("rsi") or 0) >= 80:
        pts += 1
        why.append(f"RSI {t['rsi']:.0f}")
    if (t.get("dist25") or 0) >= 5:
        pts += 2
        why.append(f"{t['dist25']:.0f} distribution days in 25 sessions")
    if t.get("failed_bo"):
        pts += 2
        why.append("failed breakout")
    if t.get("below50"):
        pts += 2
        why.append("close below the 50-day average")
    if t.get("macd_bear"):
        pts += 1
        why.append("MACD below its signal")
    if (t.get("r1m") or 0) >= 40:
        pts += 2
        why.append(f"climax pace (+{t['r1m']:.0f}% in a month)")
    lvl = "Very High" if pts >= 7 else "High" if pts >= 4 else "Moderate" if pts >= 2 else "Low"
    return lvl, why


# ── forecast ranges ──────────────────────────────────────────────────────────────

FC_SHORT = (("1d", "Next 1 day"), ("1w", "Next 1 week"), ("1m", "Next 1 month"), ("3m", "Next 3 months"))
FC_LONG = (("6m", "Next 6 months"), ("1y", "Next 1 year"), ("3y", "Next 3 years"))


def forecast(close: float | None, est: dict | None, stage: int | None, vt: int | None, table: dict | None,
             cov: dict | None, short_cov: dict) -> list[dict]:
    """Bear / base / bull ranges. 1 day to 3 months: the Fundamental Rating module's own volatility model (its
    validation is in research/nse_forecast_2026_11). 6 months to 3 years: what stocks in the same stage and volatility
    third actually did over that horizon in 2016-2026 (research/bull_run_2026_12), never a price target."""
    out = []
    for hk, label in FC_SHORT:
        e = (est or {}).get(hk) or {}
        if e.get("status") != "ok" or close is None:
            out.append({"h": hk, "label": label, "status": "insufficient",
                        "reason": e.get("reason") or "no volatility estimate for this stock"})
            continue
        dn = e.get("bear")
        up = e.get("bull")
        out.append({"h": hk, "label": label, "status": "ok", "method": "volatility model (Fundamental Rating)",
                    "bear": e.get("bear"), "base": e.get("base"), "bull": e.get("bull"), "down": e.get("down"),
                    "bear_px": e.get("bear_px"), "base_px": e.get("base_px"), "bull_px": e.get("bull_px"),
                    "rr": round(up / abs(dn), 2) if up is not None and dn and dn < 0 else None,
                    "conf": e.get("conf"), "accuracy": short_cov.get(hk),
                    "assumptions": "returns follow the stock's own recent volatility; drift and tilt as validated in the "
                                   "Fundamental Rating forecast study"})
    for hk, label in FC_LONG:
        g = ((table or {}).get(hk) or {}).get(f"{stage}_{vt}") if stage and vt is not None and vt >= 0 else None
        if not g or close is None:
            out.append({"h": hk, "label": label, "status": "insufficient",
                        "reason": "not enough comparable history for this stage and volatility group"
                        if close is not None else "no current price"})
            continue
        q = {k: math.expm1(g[k]) * 100 for k in ("0.05", "0.1", "0.5", "0.9")}
        c = (cov or {}).get(hk) or {}
        conf = "medium" if c.get("pass") and g["n"] >= 2000 else "low"
        out.append({"h": hk, "label": label, "status": "ok", "method": "history of stocks in the same stage and volatility third",
                    "bear": round(q["0.1"], 1), "base": round(q["0.5"], 1), "bull": round(q["0.9"], 1),
                    "down": round(q["0.05"], 1), "bear_px": round(close * (1 + q["0.1"] / 100), 2),
                    "base_px": round(close * (1 + q["0.5"] / 100), 2), "bull_px": round(close * (1 + q["0.9"] / 100), 2),
                    "rr": round(q["0.9"] / abs(q["0.1"]), 2) if q["0.1"] < 0 else None, "conf": conf, "n": g["n"],
                    "accuracy": (f"{c.get('inside_10_90')}% of out-of-sample outcomes (2022+) fell inside the bear-bull "
                                 f"range; {c.get('below_5')}% fell below the downside" if c.get("inside_10_90") is not None else None),
                    "assumptions": f"the next {label[5:].lower()} resemble 2016-2026 for stocks in this stage and volatility "
                                   f"third ({g['n']:,} observations); not specific to this company's earnings"})
    return out
