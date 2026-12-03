"""The business side of the Bull-Run module: features read from the cached screener.in page.

Pure (no I/O, no app imports). Input is the page the Fundamental Rating module already stores in
`screener_fundamentals` (screener_in.parse_company's shape), so nothing is fetched twice. Every feature is None
when screener.in did not publish its inputs; nothing is ever defaulted to zero.

WHAT SCREENER'S SUMMARY STATEMENTS DO NOT CARRY (so the module says "not available" rather than guess):
  gross margin (no cost-of-goods line), current and quick ratios and cash balances (current assets and liabilities
  are lumped into Other Assets / Other Liabilities), contingent liabilities, capital adequacy, CASA, provision
  coverage, credit (advances) growth, mutual-fund holdings separately from DIIs, earnings estimates and surprises.
Approximations are labelled where used: EBITDA = screener's operating profit (before other income); ROIC = EBIT
after tax over equity plus borrowings (no cash netted); EV = market cap plus borrowings (no cash netted).
"""

from __future__ import annotations

import calendar
import math
import re
from datetime import date

_MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_abbr) if m}
LENDER_WORDS = ("bank", "financ", "nbfc", "housing finance", "insurance", "asset management", "capital market",
                "investment")


def num(v):
    try:
        if v is None:
            return None
        f = float(v)
        return None if math.isnan(f) or math.isinf(f) else f
    except (TypeError, ValueError):
        return None


def period_end(label) -> date | None:
    m = re.match(r"^\s*([A-Za-z]{3})[A-Za-z]*\s+(\d{4})\s*$", str(label or ""))
    mon = _MONTHS.get(m.group(1).lower()) if m else None
    if not mon:
        return None
    y = int(m.group(2))
    return date(y, mon, calendar.monthrange(y, mon)[1])


def row(page: dict, table: str, *names) -> list:
    t = page.get(table) or {}
    for n in names:
        if n in t:
            return [num(x) for x in t[n]]
    return []


def cols(page: dict, table: str) -> list:
    return list(page.get(table + "_periods") or [])


def annual(page: dict, table: str, *names) -> list[tuple[date, float | None]]:
    """(fiscal year end, value) for the yearly columns only (no TTM, no half-year)."""
    per = cols(page, table)
    vals = row(page, table, *names)
    out = []
    fy_month = None
    for lbl, v in zip(per, vals):
        d = period_end(lbl)
        if d is None:
            continue
        out.append((d, v))
    if not out:
        return []
    # the fiscal-year month is the most common month among the columns (a trailing half-year column differs)
    months = [d.month for d, _ in out]
    fy_month = max(set(months), key=months.count)
    return [(d, v) for d, v in out if d.month == fy_month]


def ttm(page: dict, *names) -> float | None:
    per = cols(page, "profit_loss")
    vals = row(page, "profit_loss", *names)
    if per and vals and str(per[-1]).strip().upper() == "TTM":
        return vals[-1] if len(vals) == len(per) else None
    return None


def last(vals, n: int = 1):
    xs = [v for v in vals if v is not None]
    return xs[-n] if len(xs) >= n else None


def cagr(a, b, years: float):
    if a is None or b is None or a <= 0 or b <= 0 or years <= 0:
        return None
    return ((b / a) ** (1 / years) - 1) * 100


def pct(a, b):
    """b over a, in % (a the earlier)."""
    if a is None or b is None or a == 0:
        return None
    if a < 0 and b < 0:
        return None
    if a < 0:
        return None
    return (b / a - 1) * 100


def is_lender(page: dict) -> bool:
    txt = f"{page.get('sector') or ''} {page.get('industry') or ''}".lower()
    pl = page.get("profit_loss") or {}
    return "Financing Profit" in pl or "Revenue" in pl and "Sales" not in pl or \
        any(w in txt for w in LENDER_WORDS) and "Sales" not in pl


def quarters(page: dict) -> dict:
    """The last 13 quarters' lines and the year-on-year growth series built from them."""
    per = cols(page, "quarters")
    ends = [period_end(p) for p in per]
    lender = "Revenue" in (page.get("quarters") or {}) and "Sales" not in (page.get("quarters") or {})
    sales = row(page, "quarters", "Sales", "Revenue")
    op = row(page, "quarters", "Operating Profit", "Financing Profit")
    npf = row(page, "quarters", "Net Profit")
    eps = row(page, "quarters", "EPS in Rs")
    opm = row(page, "quarters", "OPM %", "Financing Margin %")
    gnpa = row(page, "quarters", "Gross NPA %")
    nnpa = row(page, "quarters", "Net NPA %")

    def yoy(series):
        out = []
        for i in range(4, len(series)):
            out.append(pct(series[i - 4], series[i]) if i < len(series) else None)
        return out

    n = len(per)
    return {"labels": per, "ends": [e.isoformat() if e else None for e in ends], "sales": sales, "op": op,
            "np": npf, "eps": eps, "opm": opm, "gnpa": gnpa, "nnpa": nnpa, "lender": lender,
            "sales_yoy": yoy(sales), "np_yoy": yoy(npf), "eps_yoy": yoy(eps), "op_yoy": yoy(op), "n": n}


def _accel(series) -> bool | None:
    xs = [x for x in series[-3:] if x is not None]
    if len(xs) < 3:
        return None
    return xs[2] > xs[1] > xs[0]


def features(page: dict) -> dict:
    """Every fundamental number the scores, flags and the stock page read. None where not published."""
    f: dict = {}
    ratios = page.get("ratios") or {}
    ranges = page.get("ranges") or {}
    lender = is_lender(page)
    f["lender"] = lender
    f["sector_sc"], f["industry"] = page.get("sector"), page.get("industry")
    f["mcap_fetch"] = num(ratios.get("Market Cap"))
    f["px_fetch"] = num(ratios.get("Current Price"))
    f["bvps"] = num(ratios.get("Book Value"))
    f["div_yield_fetch"] = num(ratios.get("Dividend Yield"))
    f["roce"] = num(ratios.get("ROCE"))
    f["roe"] = num(ratios.get("ROE"))
    f["face_value"] = num(ratios.get("Face Value"))
    csg = ranges.get("Compounded Sales Growth") or {}
    cpg = ranges.get("Compounded Profit Growth") or {}
    croe = ranges.get("Return on Equity") or {}
    for y in (3, 5, 10):
        f[f"sales_cagr{y}"] = num(csg.get(f"{y} Years"))
        f[f"profit_cagr{y}"] = num(cpg.get(f"{y} Years"))
        f[f"roe_{y}y"] = num(croe.get(f"{y} Years"))
    f["sales_ttm_g"] = num(csg.get("TTM"))
    f["profit_ttm_g"] = num(cpg.get("TTM"))

    # ── quarters ──
    q = quarters(page)
    f["q_labels"] = q["labels"][-9:]
    f["q_latest"] = q["labels"][-1] if q["labels"] else None
    f["q_latest_end"] = q["ends"][-1] if q["ends"] else None
    f["q_sales_yoy"] = last(q["sales_yoy"])
    f["q_np_yoy"] = last(q["np_yoy"])
    f["q_op_yoy"] = last(q["op_yoy"])
    f["q_eps_yoy"] = last(q["eps_yoy"])
    f["q_sales_qoq"] = pct(q["sales"][-2], q["sales"][-1]) if len(q["sales"]) >= 2 else None
    f["q_np_qoq"] = pct(q["np"][-2], q["np"][-1]) if len(q["np"]) >= 2 else None
    f["q_np_accel"] = _accel(q["np_yoy"])
    f["q_sales_accel"] = _accel(q["sales_yoy"])
    f["q_eps_accel"] = _accel(q["eps_yoy"])
    sy = [x for x in q["sales_yoy"][-8:] if x is not None]
    ny = [x for x in q["np_yoy"][-8:] if x is not None]
    f["q_sales_up_n"], f["q_sales_n"] = sum(x > 0 for x in sy), len(sy)
    f["q_np_up_n"], f["q_np_n"] = sum(x > 0 for x in ny), len(ny)
    f["q_series"] = {k: q[k][-12:] for k in ("sales", "op", "np", "eps", "opm")}
    f["q_series"]["labels"] = q["labels"][-12:]
    f["q_yoy"] = {"sales": q["sales_yoy"][-8:], "np": q["np_yoy"][-8:], "eps": q["eps_yoy"][-8:]}
    f["gnpa"] = last(q["gnpa"])
    f["nnpa"] = last(q["nnpa"])
    f["gnpa_4q_ago"] = q["gnpa"][-5] if len(q["gnpa"]) >= 5 else None
    f["eps_ttm"] = sum(q["eps"][-4:]) if len(q["eps"]) >= 4 and all(x is not None for x in q["eps"][-4:]) else None

    # ── annual ──
    sales_a = annual(page, "profit_loss", "Sales", "Revenue")
    np_a = annual(page, "profit_loss", "Net Profit")
    eps_a = annual(page, "profit_loss", "EPS in Rs")
    op_a = annual(page, "profit_loss", "Operating Profit", "Financing Profit")
    opm_a = annual(page, "profit_loss", "OPM %", "Financing Margin %")
    int_a = annual(page, "profit_loss", "Interest")
    pbt_a = annual(page, "profit_loss", "Profit before tax")
    oi_a = annual(page, "profit_loss", "Other Income")
    tax_a = annual(page, "profit_loss", "Tax %")
    div_a = annual(page, "profit_loss", "Dividend Payout %")
    f["fy_ends"] = [d.isoformat() for d, _ in np_a[-10:]]
    f["np_annual"] = [v for _, v in np_a[-10:]]
    f["sales_annual"] = [v for _, v in sales_a[-10:]]
    f["eps_annual"] = [v for _, v in eps_a[-10:]]
    f["fy_latest"] = np_a[-1][0].isoformat() if np_a else None
    ev = [v for _, v in eps_a]
    f["eps_cagr3"] = cagr(ev[-4], ev[-1], 3) if len(ev) >= 4 else None
    ov = [v for _, v in op_a]
    f["op_cagr3"] = cagr(ov[-4], ov[-1], 3) if len(ov) >= 4 else None
    if f["sales_cagr3"] is None:
        sv = [v for _, v in sales_a]
        f["sales_cagr3"] = cagr(sv[-4], sv[-1], 3) if len(sv) >= 4 else None
    if f["profit_cagr3"] is None:
        nv = [v for _, v in np_a]
        f["profit_cagr3"] = cagr(nv[-4], nv[-1], 3) if len(nv) >= 4 else None
    sv = [v for _, v in sales_a][-6:]
    nv = [v for _, v in np_a][-6:]
    f["years_sales_up"] = sum(1 for i in range(1, len(sv)) if sv[i] is not None and sv[i - 1] is not None and sv[i] > sv[i - 1])
    f["years_np_up"] = sum(1 for i in range(1, len(nv)) if nv[i] is not None and nv[i - 1] is not None and nv[i] > nv[i - 1])
    f["years_n"] = max(0, min(len(sv), len(nv)) - 1)
    f["years_profitable5"] = sum(1 for v in nv[-5:] if v is not None and v > 0)
    f["sales_ttm"] = ttm(page, "Sales", "Revenue")
    f["np_ttm"] = ttm(page, "Net Profit")
    f["op_ttm"] = ttm(page, "Operating Profit", "Financing Profit")
    f["int_ttm"] = ttm(page, "Interest")
    f["pbt_ttm"] = ttm(page, "Profit before tax")
    f["oi_ttm"] = ttm(page, "Other Income")
    f["tax_ttm"] = ttm(page, "Tax %")
    f["opm_ttm"] = ttm(page, "OPM %", "Financing Margin %")
    if f["opm_ttm"] is None and f["op_ttm"] is not None and f["sales_ttm"]:
        f["opm_ttm"] = f["op_ttm"] / f["sales_ttm"] * 100
    om = [v for _, v in opm_a if v is not None]
    f["opm_avg3"] = sum(om[-3:]) / 3 if len(om) >= 3 else None
    if len(om) >= 5:
        mu = sum(om[-5:]) / 5
        f["opm_std5"] = math.sqrt(sum((x - mu) ** 2 for x in om[-5:]) / 5)
    else:
        f["opm_std5"] = None
    f["opm_series"] = om[-10:]
    f["net_margin_ttm"] = (f["np_ttm"] / f["sales_ttm"] * 100) if f["np_ttm"] is not None and f["sales_ttm"] else None
    f["margin_expansion"] = (f["opm_ttm"] - f["opm_avg3"]) if f["opm_ttm"] is not None and f["opm_avg3"] is not None else None
    f["other_income_share"] = (f["oi_ttm"] / f["pbt_ttm"] * 100) if f["oi_ttm"] is not None and f["pbt_ttm"] and f["pbt_ttm"] > 0 else None
    dv = [v for _, v in div_a[-5:] if v is not None]
    f["div_years5"] = sum(1 for v in dv if v > 0)
    tv = [v for _, v in tax_a]

    # ── balance sheet ──
    bper = cols(page, "balance_sheet")
    eqc = row(page, "balance_sheet", "Equity Capital")
    res = row(page, "balance_sheet", "Reserves")
    bor = row(page, "balance_sheet", "Borrowings", "Borrowing")
    dep = row(page, "balance_sheet", "Deposits")
    ta = row(page, "balance_sheet", "Total Assets")
    # skip a trailing half-year column whose share capital is 0 (screener's placeholder, see fundamental_rating)
    k = len(bper) - 1
    while k >= 0 and (k >= len(eqc) or not eqc[k]):
        k -= 1
    if k >= 0:
        nw = (eqc[k] or 0) + (res[k] if k < len(res) and res[k] is not None else 0)
        f["net_worth"] = nw
        f["borrowings"] = bor[k] if k < len(bor) else None
        f["total_assets"] = ta[k] if k < len(ta) else None
        f["bs_label"] = bper[k]
        f["de"] = (f["borrowings"] / nw) if f["borrowings"] is not None and nw > 0 else None
        f["equity_assets"] = (nw / f["total_assets"] * 100) if f["total_assets"] else None
    else:
        f.update({"net_worth": None, "borrowings": None, "total_assets": None, "bs_label": None, "de": None,
                  "equity_assets": None})
    bor_a = annual(page, "balance_sheet", "Borrowings", "Borrowing")
    ta_a = annual(page, "balance_sheet", "Total Assets")
    dep_a = annual(page, "balance_sheet", "Deposits")
    bv = [v for _, v in bor_a]
    f["debt_3y_ago"] = bv[-4] if len(bv) >= 4 else None
    f["debt_fy"] = bv[-1] if bv else None
    f["debt_falling"] = (f["debt_fy"] < f["debt_3y_ago"]) if f["debt_fy"] is not None and f["debt_3y_ago"] is not None else None
    f["debt_ebitda"] = (f["borrowings"] / f["op_ttm"]) if f["borrowings"] is not None and f["op_ttm"] and f["op_ttm"] > 0 else None
    f["interest_cover"] = ((f["pbt_ttm"] + f["int_ttm"]) / f["int_ttm"]) if f["pbt_ttm"] is not None and f["int_ttm"] and f["int_ttm"] > 0 else None
    tav = [v for _, v in ta_a]
    npv = [v for _, v in np_a]
    salev = [v for _, v in sales_a]
    if len(tav) >= 2 and len(npv) >= 1 and tav[-1] and tav[-2]:
        f["roa"] = npv[-1] / ((tav[-1] + tav[-2]) / 2) * 100 if npv[-1] is not None else None
    else:
        f["roa"] = None
    f["asset_turnover"] = (salev[-1] / tav[-1]) if salev and tav and salev[-1] is not None and tav[-1] else None
    depv = [v for _, v in dep_a]
    f["deposit_growth"] = pct(depv[-2], depv[-1]) if len(depv) >= 2 else None
    pb = [v for _, v in pbt_a]
    iv = [v for _, v in int_a]
    if lender:
        rev = [v for _, v in sales_a]
        if len(rev) >= 1 and len(iv) >= 1 and len(tav) >= 2 and rev[-1] is not None and iv[-1] is not None and tav[-1] and tav[-2]:
            f["nim_proxy"] = (rev[-1] - iv[-1]) / ((tav[-1] + tav[-2]) / 2) * 100
        else:
            f["nim_proxy"] = None
        f["roic"] = None
    else:
        f["nim_proxy"] = None
        if f["pbt_ttm"] is not None and f["int_ttm"] is not None and f["net_worth"] and f["borrowings"] is not None:
            tax = (f["tax_ttm"] or 25.0) / 100
            ic = f["net_worth"] + f["borrowings"]
            f["roic"] = (f["pbt_ttm"] + f["int_ttm"]) * (1 - min(max(tax, 0), 0.5)) / ic * 100 if ic > 0 else None
        else:
            f["roic"] = None
    rt = page.get("ratios_table") or {}
    roce_hist = [num(x) for x in rt.get("ROCE %", [])]
    rh = [x for x in roce_hist if x is not None]
    f["roce_series"] = rh[-10:]
    f["roce_avg5"] = sum(rh[-5:]) / 5 if len(rh) >= 5 else None
    f["roce_15_years"] = sum(1 for x in rh[-10:] if x >= 15)
    f["roce_years_n"] = len(rh[-10:])
    for key, name in (("debtor_days", "Debtor Days"), ("inventory_days", "Inventory Days"), ("payable_days", "Days Payable"),
                      ("ccc", "Cash Conversion Cycle"), ("wc_days", "Working Capital Days")):
        xs = [num(x) for x in rt.get(name, [])]
        f[key] = last(xs)
        f[key + "_prev"] = last(xs, 2)
    f["inventory_turnover"] = (365 / f["inventory_days"]) if f["inventory_days"] else None

    # ── cash flow ──
    cfo_a = annual(page, "cash_flow", "Cash from Operating Activity")
    fcf_a = annual(page, "cash_flow", "Free Cash Flow")
    cfi_a = annual(page, "cash_flow", "Cash from Investing Activity")
    cv = [v for _, v in cfo_a]
    fv = [v for _, v in fcf_a]
    if not any(v is not None for v in fv):
        civ = [v for _, v in cfi_a]
        fv = [(a + b) if a is not None and b is not None else None for a, b in zip(cv, civ)]
        f["fcf_basis"] = "CFO + investing cash flow (screener gave no free-cash-flow row)"
    else:
        f["fcf_basis"] = "screener.in's Free Cash Flow"
    f["cfo"] = last(cv)
    f["fcf"] = last(fv)
    f["cfo_series"] = cv[-10:]
    f["fcf_series"] = fv[-10:]
    f["cfo_pos5"] = sum(1 for v in cv[-5:] if v is not None and v > 0)
    f["fcf_pos5"] = sum(1 for v in fv[-5:] if v is not None and v > 0)
    f["cf_years"] = len([v for v in cv[-5:] if v is not None])
    c3 = [v for v in cv[-3:] if v is not None]
    n3 = [v for v in npv[-3:] if v is not None]
    f["cfo_np3"] = (sum(c3) / sum(n3)) if len(c3) == 3 and len(n3) == 3 and sum(n3) > 0 else None
    f3 = [v for v in fv[-3:] if v is not None]
    f["fcf3"] = sum(f3) if len(f3) == 3 else None
    fp = [v for v in fv[-6:-3] if v is not None]
    f["fcf_growth"] = pct(sum(fp) / 3, sum(f3) / 3) if len(fp) == 3 and len(f3) == 3 and sum(fp) > 0 else None
    cfo_e = row(page, "cash_flow", *[k for k in (page.get("cash_flow") or {}) if k.startswith("CFO/EBITDA")])
    f["cfo_ebitda"] = last(cfo_e)
    f["accruals"] = ((npv[-1] - cv[-1]) / tav[-1]) if npv and cv and tav and npv[-1] is not None and cv[-1] is not None and tav[-1] else None

    # ── shareholding ──
    sh = page.get("shareholding") or {}
    sper = cols(page, "shareholding")

    def srow(name):
        return [num(x) for x in sh.get(name, [])]

    pro, fii, dii, pub, holders = srow("Promoters"), srow("FIIs"), srow("DIIs"), srow("Public"), srow("No. of Shareholders")
    f["sh_labels"] = sper[-12:]
    f["sh_series"] = {"promoters": pro[-12:], "fii": fii[-12:], "dii": dii[-12:], "public": pub[-12:],
                      "holders": holders[-12:]}
    f["no_promoter"] = not pro
    f["promoter"] = last(pro)

    def chg(xs, n):
        a, b = (xs[-1 - n] if len(xs) > n else None), (xs[-1] if xs else None)
        return (b - a) if a is not None and b is not None else None

    f["promoter_chg_1q"], f["promoter_chg_4q"] = chg(pro, 1), chg(pro, 4)
    f["fii"], f["dii"], f["public"] = last(fii), last(dii), last(pub)
    f["fii_chg_1q"], f["fii_chg_4q"] = chg(fii, 1), chg(fii, 4)
    f["dii_chg_1q"], f["dii_chg_4q"] = chg(dii, 1), chg(dii, 4)
    f["inst"] = (f["fii"] or 0) + (f["dii"] or 0) if f["fii"] is not None or f["dii"] is not None else None
    f["inst_chg_1q"] = ((f["fii_chg_1q"] or 0) + (f["dii_chg_1q"] or 0)) if f["fii_chg_1q"] is not None or f["dii_chg_1q"] is not None else None
    f["inst_chg_4q"] = ((f["fii_chg_4q"] or 0) + (f["dii_chg_4q"] or 0)) if f["fii_chg_4q"] is not None or f["dii_chg_4q"] is not None else None
    f["holders_chg_4q"] = pct(holders[-5], holders[-1]) if len(holders) >= 5 else None

    # ── share count (crore shares = net profit Rs Cr / EPS Rs), for dilution ──
    sc = []
    for (d, n_), (_, e) in zip(np_a, eps_a):
        sc.append(n_ / e if n_ is not None and e and abs(e) > 0.01 and n_ > 0 and e > 0 else None)
    f["shares_series"] = sc[-6:]
    f["shares_chg3"] = pct(sc[-4], sc[-1]) if len(sc) >= 4 and sc[-4] and sc[-1] else None
    f["fy_dates"] = [d for d, _ in np_a]

    # ── valuation inputs (the engine prices them at today's close) ──
    f["graham_inputs"] = (f["eps_ttm"], f["bvps"])
    f["about"] = (page.get("about") or "")[:600]
    f["pros"], f["cons"] = page.get("pros") or [], page.get("cons") or []
    f["source_url"], f["basis"] = page.get("source_url"), page.get("basis")
    f["missing"] = page.get("missing") or []

    # ── Piotroski F-score (two of nine signals use proxies; said so on each) ──
    f["piotroski"] = piotroski(np_a, cfo_a, ta_a, bor_a, opm_a, sales_a, sc, lender, f)
    return f


def piotroski(np_a, cfo_a, ta_a, bor_a, opm_a, sales_a, shares, lender: bool, f: dict) -> dict:
    """Nine yes/no signals of improving financial health (Piotroski 2000) on the two latest fiscal years."""
    n = [v for _, v in np_a]
    c = [v for _, v in cfo_a]
    a = [v for _, v in ta_a]
    b = [v for _, v in bor_a]
    o = [v for _, v in opm_a]
    s = [v for _, v in sales_a]
    items = []

    def add(key, label, ok, proxy=None):
        items.append({"k": key, "label": label, "ok": ok, "proxy": proxy})

    def roa(i):
        try:
            return n[i] / a[i] if n[i] is not None and a[i] else None
        except IndexError:
            return None

    add("np_pos", "Net profit positive", (n[-1] > 0) if n and n[-1] is not None else None)
    add("cfo_pos", "Operating cash flow positive", (c[-1] > 0) if c and c[-1] is not None else None)
    r1, r0 = (roa(-1), roa(-2)) if len(n) >= 2 and len(a) >= 2 else (None, None)
    add("roa_up", "Return on assets higher than a year earlier", (r1 > r0) if r1 is not None and r0 is not None else None)
    add("accruals", "Operating cash flow above net profit",
        (c[-1] > n[-1]) if c and n and c[-1] is not None and n[-1] is not None else None)
    if lender:
        add("leverage", "Leverage lower (not scored for a lender)", None, "a lender's borrowing is its raw material")
    else:
        lv1 = b[-1] / a[-1] if b and a and b[-1] is not None and a[-1] else None
        lv0 = b[-2] / a[-2] if len(b) >= 2 and len(a) >= 2 and b[-2] is not None and a[-2] else None
        add("leverage", "Borrowings / assets lower", (lv1 <= lv0) if lv1 is not None and lv0 is not None else None)
    wc, wc0 = f.get("wc_days"), f.get("wc_days_prev")
    add("liquidity", "Working-capital days lower", (wc <= wc0) if wc is not None and wc0 is not None else None,
        "stands in for the current ratio, which screener's summary balance sheet does not split out")
    sh1, sh0 = (shares[-1], shares[-2]) if len(shares) >= 2 else (None, None)
    add("no_dilution", "No new shares (count up under 1%)",
        (sh1 <= sh0 * 1.01) if sh1 and sh0 else None, "share count = net profit / EPS")
    add("margin_up", "Operating margin higher",
        (o[-1] > o[-2]) if len(o) >= 2 and o[-1] is not None and o[-2] is not None else None,
        "operating margin stands in for gross margin, which screener does not publish")
    t1 = s[-1] / a[-1] if s and a and s[-1] is not None and a[-1] else None
    t0 = s[-2] / a[-2] if len(s) >= 2 and len(a) >= 2 and s[-2] is not None and a[-2] else None
    add("turnover_up", "Asset turnover higher", (t1 > t0) if t1 is not None and t0 is not None else None)
    known = [i for i in items if i["ok"] is not None]
    return {"score": sum(1 for i in known if i["ok"]), "of": len(known), "items": items}
