"""Deterministic classification of an exchange announcement - testable rules, no model needed.

Input: the announcement's subject (NSE `desc`), the text the company filed with it
(`attchmntText`, untrusted) and, where known, the company's own figures (TTM revenue and market
capitalisation from screener.in; the latest quarter's results analysis). Output: a category, a
direction with its strength, and the 0-1 parts the news score is built from:

  materiality   how big the news is for THIS company - an order's value against its annual
                revenue and market value, a results quarter against the same quarter last year
  clarity       how plainly the text itself says good or bad (0 when it does not)
  unexpected    unscheduled news scores high; scheduled events, follow-ups and routine filings low
  evidence      figures found in, and checked against, the filed text; a named counterparty; a
                concrete action - nothing is awarded for what is missing

Rules that need a number never guess it: an order without a stated value has no materiality
(the category is still recognised); results without a matching reported quarter have no
direction; analyst expectations are never assumed (this app has none), so a results "surprise"
is measured only against the company's own recent trend and capped low.

Text from outside is DATA. It is matched with regular expressions and never executed or
followed; an AI label (ai.py), when one exists, may fill in an UNCLEAR result only, and its
figures must be found in this same text.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

USD_INR = 84.0            # only to size a foreign-currency order's order of magnitude; flagged when used
GST_DIVISOR = 1.18        # an order stated "including GST" is sized ex-GST

# ── text helpers ────────────────────────────────────────────────────────────────────

_WS = re.compile(r"\s+")


def norm(s: str | None) -> str:
    return _WS.sub(" ", (s or "").replace("₹", " Rs ").replace("\xa0", " ")).strip()


def sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.;!?])\s+(?=[A-Z(\"'])", text) if s.strip()]


def _num(raw: str) -> float | None:
    try:
        return float(raw.replace(",", ""))
    except ValueError:
        return None


_AMOUNT = re.compile(
    r"(?P<cur>rs\.?|inr|rupees|usd|us\s?\$|\$|eur|€)?\s*(?P<num>\d{1,3}(?:,\d{2,3})+(?:\.\d+)?|\d+(?:\.\d+)?)\s*"
    r"(?P<unit>crores?|cr\b\.?|lakhs?|lacs?|lac\b|millions?|mn\b|billions?|bn\b)?",
    re.I)


@dataclass
class Amount:
    text: str
    value_cr: float               # in Rs crore
    currency: str
    fx_converted: bool = False
    ex_gst: bool = False
    sentence: str = ""


def amounts(text: str) -> list[Amount]:
    """Money amounts with a currency or a size unit, in Rs crore. Face values and per-share
    amounts are skipped: they are not the size of anything."""
    out: list[Amount] = []
    for sent in sentences(text):
        low = sent.lower()
        incl_gst = bool(re.search(r"(inclusive of|including|incl\.?)\s+(gst|goods and services tax|taxes)", low))
        for m in _AMOUNT.finditer(sent):
            cur = (m.group("cur") or "").lower().replace(" ", "")
            unit = (m.group("unit") or "").lower().rstrip(".")
            if not cur and not unit:
                continue
            tail = low[m.end(): m.end() + 22]
            if re.match(r"\s*(each|per share|per equity|/-\s*each|face value)", tail):
                continue
            head = low[max(0, m.start() - 14): m.start()]
            if "face value" in head or "per share" in head:
                continue
            v = _num(m.group("num"))
            if v is None or v <= 0:
                continue
            usd = cur in ("usd", "us$", "$")
            eur = cur in ("eur", "€")
            if unit.startswith("cr"):
                cr = v
            elif unit.startswith("la"):
                cr = v / 100
            elif unit.startswith("mi") or unit == "mn":
                cr = v / 10
            elif unit.startswith("bi") or unit == "bn":
                cr = v * 100
            elif cur:
                if usd or eur:
                    continue          # a bare foreign figure without a unit is too ambiguous
                if v < 1e5:
                    continue          # "Rs 450" with no unit: too small to be an order - skip
                cr = v / 1e7
            else:
                continue
            fx = False
            if usd or eur:
                cr *= USD_INR if usd else USD_INR * 1.08
                fx = True
            ex = False
            if incl_gst and not (usd or eur):
                cr /= GST_DIVISOR
                ex = True
            out.append(Amount(text=m.group(0).strip(), value_cr=round(cr, 4),
                              currency="USD" if usd else "EUR" if eur else "INR", fx_converted=fx,
                              ex_gst=ex, sentence=sent[:400]))
    return out


def execution_years(text: str) -> float | None:
    m = re.search(r"(?:executed|execution|completed|delivered|supplied|period of|tenure of|over|within)\s+"
                  r"(?:a\s+period\s+of\s+|the\s+next\s+)?(\d+(?:\.\d+)?)\s*(months?|years?)", text, re.I)
    if not m:
        return None
    n = float(m.group(1))
    years = n / 12 if m.group(2).lower().startswith("month") else n
    return years if 0.05 <= years <= 30 else None


_PCT_MOVE = re.compile(
    r"(?P<metric>revenue|total income|income from operations|sales|ebitda|operating profit|pat|net profit|"
    r"profit after tax|profit before tax|pbt|eps|earnings per share|deposits|advances|loan book|aum|volumes?)"
    r"[^.;%]{0,60}?(?P<verb>up|grew|growth of|increased|increase of|rose|jumped|surged|higher by|down|declined|"
    r"decline of|fell|decreased|decrease of|dropped|lower by)\s*(?:by\s*)?(?P<pct>\d+(?:\.\d+)?)\s*%",
    re.I)
_NEG_VERBS = ("down", "declined", "decline of", "fell", "decreased", "decrease of", "dropped", "lower by")


def percent_moves(text: str) -> list[dict]:
    """'Revenue up 18% YoY' style statements in the company's own text, with the quote."""
    out = []
    for m in _PCT_MOVE.finditer(text):
        sign = -1 if m.group("verb").lower() in _NEG_VERBS else 1
        out.append({"metric": m.group("metric").lower(), "pct": sign * float(m.group("pct")),
                    "quote": m.group(0)[:160]})
    return out


# ── the rule table ──────────────────────────────────────────────────────────────────
# Each rule: category, a subject regex, a text regex, direction (+1/-1/0/None=unclear) and
# strength (3 strong, 2 moderate, 1 weak). First match wins; a correction/withdrawal check and
# the exclusions run before it.

@dataclass
class Rule:
    category: str
    subject: str | None
    text: str | None
    direction: int | None
    strength: int
    scheduled: bool = False
    needs_amount: bool = False    # materiality only from a stated figure
    base_materiality: float = 0.0  # where the significance does not depend on an amount


RULES: list[Rule] = [
    Rule("default_fraud", r"fraud|default|arrest|insolvency", r"\b(fraud|defaulted|default in (re)?payment|"
         r"insolvency (petition|proceedings|resolution)|cirp|admitted .{0,40}nclt|arrested|wilful defaulter)\b",
         -1, 3, base_materiality=0.9),
    Rule("auditor_resignation", r"auditor", r"\b(resign\w*|resignation)\b.{0,80}\bauditors?\b|\bauditors?\b.{0,80}"
         r"\b(resign\w*|resignation)\b", -1, 3, base_materiality=0.7),
    Rule("regulatory_adverse", None, r"\b(warning letter|import alert|official action indicated|\boai\b|"
         r"form 483 with \d+ observations|show cause notice|penalty of|penalty amounting|levied a penalty|"
         r"imposed a penalty|debarred|search (and|&) seizure|search operation|income tax search|survey under section|"
         r"demand (notice|order)|tax demand|gst demand|order passed .{0,40} against the company|suspension of "
         r"(licen[cs]e|manufacturing)|cancell?ation of (licen[cs]e|registration))\b", -1, 2,
         base_materiality=0.45),
    Rule("regulatory_clean", None, r"\b(establishment inspection report|\beir\b|zero observations|nil observations|"
         r"no observations|no form 483|voluntary action indicated|\bvai\b|closure of (the )?inspection|"
         r"close[- ]out letter)\b", 1, 2, base_materiality=0.5),
    Rule("approval", None, r"\b(final approval|received (the )?approval|has been granted|granted approval|"
         r"approval from (the )?(us ?fda|usfda|dcgi|cdsco|ema|mhra)|usfda approval|anda approval|"
         r"marketing authori[sz]ation|licen[cs]e (has been )?granted|received (the )?licen[cs]e)\b", 1, 2,
         base_materiality=0.25),
    Rule("order_cancellation", None, r"\b(cancell?ation of (the )?(order|contract)|(order|contract) (has been |was )?"
         r"(cancell?ed|terminated|foreclosed)|termination of (the )?(order|contract|agreement))\b", -1, 2,
         needs_amount=True),
    Rule("order_prospect", None, r"\b(l-?1 bidder|lowest bidder|emerged as (the )?l-?1|expression of interest|"
         r"\beoi\b|letter of intent|\bloi\b|memorandum of understanding|\bmou\b|non-binding|in-principle)\b",
         1, 1, needs_amount=True),
    Rule("order_win", r"order|contract|bagging|award", r"\b(received|receipt of|bagged|secured|won|awarded|"
         r"been awarded|letter of award|letter of acceptance|\bloa\b|work order|purchase order|notification of "
         r"award|order (worth|valued|value|aggregating|amounting|of)|contract (worth|valued|value|aggregating|of))\b",
         1, 2, needs_amount=True),
    Rule("rating_upgrade", r"rating", r"\b(upgrade[ds]?|upgrading|revised upward|outlook (revised|changed) to "
         r"positive|rating watch with positive)\b", 1, 2, base_materiality=0.5),
    Rule("rating_downgrade", r"rating", r"\b(downgrade[ds]?|downgrading|revised downward|outlook (revised|changed) "
         r"to negative|rating watch with negative|placed on (credit )?watch .{0,20}negative)\b", -1, 2,
         base_materiality=0.55),
    Rule("rating_reaffirm", r"rating", r"\b(reaffirm\w*|re-affirm\w*|assigned|retained)\b", 0, 1,
         base_materiality=0.05),
    Rule("buyback", r"buy ?back", r"\bbuy ?-?back\b", 1, 2, base_materiality=0.4),
    Rule("management_exit", r"resign|cessation|change in (directors|management|key managerial)",
         r"\b(resign\w*|resignation|stepped down|step down|cessation)\b.{0,120}\b(managing director|\bmd\b|"
         r"chief executive|\bceo\b|chief financial|\bcfo\b|whole[- ]time director|chairman)\b|\b(managing director|"
         r"\bmd\b|chief executive|\bceo\b|chief financial|\bcfo\b|chairman)\b.{0,120}\b(resign\w*|resignation|"
         r"stepped down|cessation)\b", -1, 2, base_materiality=0.45),
    Rule("plant_disruption", None, r"\b(fire (broke out|incident|accident)|major fire|explosion|blast|"
         r"(plant|unit|operations|production) (has been |was )?(shut ?down|suspended|halted)|temporary (shutdown|"
         r"suspension)|lock-?out|strike at)\b", -1, 2, base_materiality=0.4),
    Rule("pledge_create", r"pledge|encumbrance", r"\b(creation of pledge|pledge (created|creation)|invocation of "
         r"pledge|pledge invoked|encumbrance (created|creation))\b", -1, 1, base_materiality=0.25),
    Rule("pledge_release", r"pledge|encumbrance", r"\b(release of pledge|pledge (released|revoked|revocation)|"
         r"revocation of pledge)\b", 1, 1, base_materiality=0.15),
    Rule("promoter_buy", None, r"\bpromoters?\b.{0,80}\b(acquired|purchased|bought|creeping acquisition)\b",
         1, 1, base_materiality=0.25),
    Rule("promoter_sell", None, r"\b(offer for sale|\bofs\b)\b|\bpromoters?\b.{0,80}\b(sold|sale of|divest\w*)\b",
         -1, 1, base_materiality=0.3),
    Rule("capacity_expansion", None, r"\b(commenced commercial (production|operations)|commissioning of|"
         r"commissioned|commercial operation date|\bcod\b|capacity expansion|expansion of capacity|new (plant|"
         r"facility|unit) .{0,40}(commenced|operational|inaugurated))\b", 1, 2, base_materiality=0.3),
    Rule("guidance_up", None, r"\b(guidance|outlook)\b.{0,60}\b(raised|upgraded|revised upward|increased)\b",
         1, 2, base_materiality=0.5),
    Rule("guidance_down", None, r"\b(guidance|outlook)\b.{0,60}\b(lowered|cut|reduced|revised downward|"
         r"withdrawn)\b", -1, 2, base_materiality=0.55),
    Rule("mna", r"acqui|amalgamation|merger|arrangement|takeover|divest|demerger", r"\b(acqui(re|sition)|"
         r"amalgamation|merger|scheme of arrangement|demerger|takeover|open offer|share purchase agreement|"
         r"slump sale|divest\w*)\b", None, 1, needs_amount=True),
    Rule("capital_raise", r"fund|qip|preferential|rights|allotment|warrant", r"\b(qualified institutions? placement|"
         r"\bqip\b|preferential (issue|allotment)|rights issue|raising of funds|fund ?raising|issue of warrants|"
         r"non-convertible debentures|\bncds?\b)\b", None, 1, base_materiality=0.25),
    Rule("bonus", r"bonus", r"\bbonus (issue|shares)\b", 1, 1, scheduled=True, base_materiality=0.3),
    Rule("split", r"split|sub-division", r"\b(sub-?division|stock split|split of)\b", 0, 1, scheduled=True,
         base_materiality=0.1),
    Rule("dividend", r"dividend|record date", r"\bdividend\b", 0, 1, scheduled=True, base_materiality=0.05),
    Rule("results", r"financial result|integrated filing|outcome of board meeting|limited review|audited",
         r"\b(financial results?|audited|unaudited|quarter(ly)? (results|ended)|half year ended|year ended)\b",
         None, 1, scheduled=True),
    Rule("business_update", r"business update|operational update|sales|production|provisional",
         r"\b(business update|operational update|provisional|monthly sales|sales volumes?|production (numbers|"
         r"volumes?)|deposits|advances|disbursements?|aum)\b", None, 1, scheduled=True),
    Rule("partnership", None, r"\b(partnership|collaboration|strategic alliance|joint venture|tie-up|"
         r"agreement with)\b", 1, 1, base_materiality=0.1),
    Rule("clarification", r"clarification|news verification|spurt|price movement", r"\b(clarification|"
         r"news (item|verification)|spurt in (price|volume)|price movement)\b", 0, 1, base_materiality=0.0),
    Rule("board_meeting_intimation", r"board meeting intimation|prior intimation", r"\b(will be held|is scheduled|"
         r"to consider|prior intimation|intimation of board meeting)\b", 0, 1, scheduled=True),
    Rule("shareholder_meeting", r"shareholders? meeting|agm|egm|postal ballot|annual general|e-voting",
         r"\b(annual general meeting|extra-?ordinary general meeting|\bagm\b|\begm\b|postal ballot|e-voting)\b",
         0, 1, scheduled=True),
    Rule("routine_compliance", r"trading window|newspaper|certificate|reg\.? 74|regulation 74|loss of share|"
         r"duplicate|investor (meet|complaints)|analysts?|con\. ?call|statement of deviation|esop|esos|"
         r"allotment of securities|change of (address|registered)|compliance", None, 0, 0, scheduled=True),
]

_BY_CATEGORY = {r.category: r for r in RULES}
CATEGORIES: tuple[str, ...] = tuple(r.category for r in RULES) + ("other",)
_PROSPECT = re.compile(_BY_CATEGORY["order_prospect"].text or "$^", re.I)
_RESULTS_WORDS = re.compile(r"\b(quarter ended|results for the (quarter|period|half year)|q[1-4]\s?fy\s?\d{2}|"
                            r"(first|second|third|fourth) quarter|half year ended|financial results)\b", re.I)
_PRESS = re.compile(r"press release|investor presentation|media release|earnings|updates?$", re.I)


def match_rule(low_subject: str, low_both: str) -> Rule | None:
    """Which rule an announcement falls under.

    1. a rule whose SUBJECT matches (and whose text pattern, if it has one, matches too) - the
       exchange's own subject line is the strongest signal;
    2. a press release / presentation that talks about a quarter's results and states growth
       figures is a results announcement, whatever else it mentions;
    3. otherwise the first rule, in priority order, whose TEXT pattern matches."""
    for r in RULES:
        if r.subject is None or re.search(r.subject, low_subject) is None:
            continue
        if r.text is None or re.search(r.text, low_both):
            return r
    if _PRESS.search(low_subject) and _RESULTS_WORDS.search(low_both) and percent_moves(low_both):
        return _BY_CATEGORY["results"]
    for r in RULES:
        if r.text is not None and re.search(r.text, low_both):
            return r
    return None


_CORRECTION = re.compile(r"\b(corrigendum|erratum|rectification|revised (copy|disclosure|intimation|filing)|"
                         r"inadvertent(ly)?|typographical error|clerical error|correction)\b", re.I)
_WITHDRAWAL = re.compile(r"\b(withdraw(n|al)? (of )?(the )?(announcement|disclosure|intimation|filing)|"
                         r"(announcement|disclosure|intimation|filing) (is|has been|was) withdrawn|"
                         r"please (ignore|disregard)|stands? cancell?ed)\b", re.I)
_FOLLOW_UP = re.compile(r"\b(further to|in continuation (of|to)|pursuant to our (earlier|previous)|with reference "
                        r"to our (earlier|previous)|update on|in furtherance)\b", re.I)
_COUNTERPARTY = re.compile(r"\b(from|by|with)\s+(m/s\.?\s+)?([A-Z][A-Za-z&.\- ]{2,60}(Limited|Ltd\.?|Corporation|"
                           r"Authority|Ministry|Board|Railways?|Government|Inc\.?|LLC|GmbH|Company|Department|"
                           r"Agency|NHAI|NTPC|BHEL|ONGC|IOCL|PGCIL))")


@dataclass
class Classification:
    category: str = "other"
    direction: int | None = None          # +1 / -1 / 0 neutral / None unclear
    strength: int = 0                     # 1 weak, 2 moderate, 3 strong
    materiality: float = 0.0              # 0-1
    clarity: float = 0.0                  # 0-1
    unexpected: float = 0.0               # 0-1
    evidence: float = 0.0                 # 0-1
    correction: str | None = None         # correction | withdrawal | None
    follow_up: bool = False
    scheduled: bool = False
    rules_hit: list[str] = field(default_factory=list)
    quotes: list[str] = field(default_factory=list)
    figures: dict = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    method: str = "rules"

    def as_dict(self) -> dict:
        return {"category": self.category, "direction": self.direction, "strength": self.strength,
                "materiality": round(self.materiality, 3), "clarity": round(self.clarity, 3),
                "unexpected": round(self.unexpected, 3), "evidence": round(self.evidence, 3),
                "correction": self.correction, "follow_up": self.follow_up, "scheduled": self.scheduled,
                "rules_hit": self.rules_hit, "quotes": self.quotes[:6], "figures": self.figures,
                "notes": self.notes, "method": self.method, "direction_label": direction_label(self.direction,
                                                                                               self.strength)}


def direction_label(direction: int | None, strength: int) -> str:
    if direction is None:
        return "Unclear"
    if direction == 0:
        return "Neutral"
    if direction > 0:
        return "Strong Bullish" if strength >= 3 else "Bullish"
    return "Strong Bearish" if strength >= 3 else "Bearish"


def _band(x: float, bands: list[tuple[float, float]]) -> float:
    for floor, val in bands:
        if x >= floor:
            return val
    return 0.0


def order_materiality(value_cr: float, ttm_revenue_cr: float | None, mcap_cr: float | None,
                      years: float | None) -> tuple[float, dict]:
    """An order's size against what the company sells in a year (annualised over its execution
    period when stated) and against its market value. It is NOT revenue: an order is booked
    over its execution period, and some of it may never be."""
    per_year = value_cr / years if years and years > 1 else value_cr
    fig: dict = {"order_value_cr": round(value_cr, 2), "execution_years": years,
                 "order_per_year_cr": round(per_year, 2)}
    m_rev = m_cap = 0.0
    if ttm_revenue_cr and ttm_revenue_cr > 0:
        pct = per_year / ttm_revenue_cr * 100
        fig["pct_of_ttm_revenue"] = round(pct, 2)
        m_rev = _band(pct, [(25, 1.0), (10, 0.85), (5, 0.65), (2, 0.4), (1, 0.2), (0, 0.08)])
    if mcap_cr and mcap_cr > 0:
        pct_m = value_cr / mcap_cr * 100
        fig["pct_of_market_cap"] = round(pct_m, 2)
        m_cap = _band(pct_m, [(10, 0.85), (5, 0.65), (2, 0.4), (1, 0.2), (0, 0.05)])
    if not ttm_revenue_cr and not mcap_cr:
        fig["note"] = "no revenue or market value on file: the order cannot be sized"
        return 0.0, fig
    return max(m_rev, m_cap), fig


def results_view(analysis: dict | None, text_moves: list[dict]) -> tuple[int | None, int, float, float, float, dict]:
    """(direction, strength, materiality, unexpected, evidence, figures) of a results filing.

    The verdict leans on the reported quarter against the same quarter last year (operating
    profit, sales, margin) as results_strength reads it; net profit is shown, never scored
    alone. Without a matching quarter, the company's own stated growth figures are used only
    when revenue and profit agree. No analyst consensus is available, so `unexpected` measures
    only how far the quarter departs from the company's recent trend, capped at 0.6."""
    fig: dict = {}
    if analysis and analysis.get("rated") and analysis.get("quarter_matches"):
        band = analysis.get("band")
        fig = {"source": "screener.in quarterly table", "latest_quarter": analysis.get("latest_quarter"),
               "comparison_quarter": analysis.get("comparison_quarter"), "score": analysis.get("score"),
               "band": band, "headline": analysis.get("headline"), "one_off": analysis.get("one_off_flag"),
               "sales_qoq": analysis.get("sales_qoq"), "signals": analysis.get("signals")}
        d = {"strong": 1, "good": 1, "weak": -1, "poor": -1}.get(band)
        if d is None:
            return None, 0, 0.0, 0.0, 0.6, {**fig, "note": "mixed results: no clear direction"}
        strength = 3 if band in ("strong", "poor") else 2
        mat = 0.9 if band in ("strong", "poor") else 0.6
        if analysis.get("one_off_flag"):
            mat *= 0.7
            strength = min(strength, 2)
        surprise = analysis.get("trend_departure_pts")
        unexpected = 0.15 if surprise is None else _band(abs(surprise), [(25, 0.6), (10, 0.4), (0, 0.15)])
        return d, strength, mat, unexpected, 0.8, fig
    rev = [m for m in text_moves if m["metric"] in ("revenue", "total income", "income from operations", "sales")]
    prof = [m for m in text_moves if m["metric"] in ("pat", "net profit", "profit after tax", "ebitda",
                                                      "operating profit", "profit before tax", "pbt")]
    if rev and prof:
        r, p = rev[0]["pct"], prof[0]["pct"]
        fig = {"source": "the company's own filed text", "revenue_change_pct": r, "profit_change_pct": p,
               "quotes": [rev[0]["quote"], prof[0]["quote"]]}
        if r > 0 and p > 0:
            strength = 3 if r >= 15 and p >= 20 else 2
            return 1, strength, 0.75 if strength == 3 else 0.5, 0.15, 0.6, fig
        if r < 0 and p < 0:
            strength = 3 if r <= -10 and p <= -20 else 2
            return -1, strength, 0.75 if strength == 3 else 0.5, 0.15, 0.6, fig
        return None, 0, 0.0, 0.0, 0.4, {**fig, "note": "revenue and profit moved in opposite directions"}
    return None, 0, 0.0, 0.0, 0.0, {"note": "no reported figures yet: results are not judged"}


def classify(subject: str | None, text: str | None, *, ttm_revenue_cr: float | None = None,
             mcap_cr: float | None = None, results: dict | None = None) -> Classification:
    subj = norm(subject)
    body = norm(text)
    both = f"{subj}. {body}"
    low_s, low_b = subj.lower(), both.lower()
    out = Classification()

    if _WITHDRAWAL.search(both):
        out.correction = "withdrawal"
        out.rules_hit.append("withdrawal")
    elif _CORRECTION.search(both):
        out.correction = "correction"
        out.rules_hit.append("correction")
    out.follow_up = bool(_FOLLOW_UP.search(both))

    rule = match_rule(low_s, low_b)
    if rule is not None and rule.category == "order_win" and _PROSPECT.search(low_b):
        rule = _BY_CATEGORY["order_prospect"]       # L1 / EOI / LoI / MoU is never a confirmed order
    if rule is None:
        out.notes.append("no rule matched the subject or text")
        out.category = "other"
        return out

    out.category = rule.category
    out.direction = rule.direction
    out.strength = rule.strength
    out.scheduled = rule.scheduled
    out.rules_hit.append(rule.category)
    m = re.search(rule.text, low_b) if rule.text else None
    if m:
        start = max(0, m.start() - 60)
        out.quotes.append(both[start: m.end() + 80])

    # conflicting language weakens any direction
    pos_hits = len(re.findall(r"\b(upgrade|growth|record|highest|robust|strong|surge|jump|win|award)\w*", low_b))
    neg_hits = len(re.findall(r"\b(downgrade|decline|loss|lower|weak|penalt|fraud|default|resign)\w*", low_b))

    if rule.category == "results":
        d, st, mat, unx, ev, fig = results_view(results, percent_moves(body))
        out.direction, out.strength, out.materiality, out.unexpected, out.evidence = d, st, mat, unx, ev
        out.figures = fig
        out.clarity = {3: 1.0, 2: 0.66, 1: 0.33}.get(st, 0.0) if d is not None else 0.0
        if d is None:
            out.notes.append(fig.get("note", "results without a clear direction"))
        return _finish(out, body)

    if rule.category == "business_update":
        moves = [mv for mv in percent_moves(body)]
        if moves:
            avg = sum(mv["pct"] for mv in moves) / len(moves)
            agree = all((mv["pct"] > 0) == (avg > 0) for mv in moves)
            out.figures = {"moves": moves[:6]}
            if agree and abs(avg) >= 5:
                out.direction = 1 if avg > 0 else -1
                out.strength = 2 if abs(avg) >= 15 else 1
                out.materiality = 0.45 if abs(avg) >= 15 else 0.25
                out.evidence = 0.6
            else:
                out.direction, out.strength = None, 0
                out.notes.append("growth figures are mixed or small")
        else:
            out.direction, out.strength = None, 0
            out.notes.append("no growth figures in the text")
        out.clarity = {2: 0.66, 1: 0.33}.get(out.strength, 0.0) if out.direction else 0.0
        out.unexpected = 0.15
        return _finish(out, body)

    if rule.needs_amount:
        found = amounts(body)
        order_words = re.compile(r"order|contract|award|loa|worth|valued|aggregat|consideration|deal|value",
                                 re.I)
        rel = [a for a in found if order_words.search(a.sentence)] or found
        if rel:
            best = max(rel, key=lambda a: a.value_cr)
            years = execution_years(body)
            mat, fig = order_materiality(best.value_cr, ttm_revenue_cr, mcap_cr, years)
            fig.update({"amount_text": best.text, "currency": best.currency, "fx_converted": best.fx_converted,
                        "ex_gst": best.ex_gst, "quote": best.sentence[:300]})
            if best.fx_converted:
                fig["fx_note"] = f"converted at a configured {USD_INR:g} rupees a dollar, only to size it"
            out.figures = fig
            out.materiality = mat
            out.evidence += 0.5
            if rule.category == "order_prospect":
                out.materiality = min(out.materiality, 0.2)
                out.notes.append("not a confirmed order (L1 / EOI / LoI / MoU): sized low, never an order win")
        else:
            out.materiality = 0.0
            out.notes.append("no stated value: materiality cannot be judged and scores nothing")
    else:
        out.materiality = rule.base_materiality

    if rule.category == "buyback":
        found = amounts(body)
        if found and mcap_cr:
            pct = max(a.value_cr for a in found) / mcap_cr * 100
            out.figures["buyback_pct_of_market_cap"] = round(pct, 2)
            out.materiality = _band(pct, [(5, 0.8), (2, 0.55), (0.5, 0.3), (0, 0.1)])

    # clarity from the rule's strength, weakened by conflicting language
    if out.direction is None or out.direction == 0:
        out.clarity = 0.0
    else:
        out.clarity = {3: 1.0, 2: 0.66, 1: 0.33}.get(out.strength, 0.0)
        against = neg_hits if out.direction > 0 else pos_hits
        towards = pos_hits if out.direction > 0 else neg_hits
        if against > towards + 1:
            out.clarity *= 0.3
            out.notes.append("the text also carries opposite language: clarity reduced")

    if rule.scheduled:
        out.unexpected = 0.1
    elif out.follow_up:
        out.unexpected = 0.3
        out.notes.append("a follow-up to an earlier disclosure")
    else:
        out.unexpected = 0.8 if out.direction not in (None, 0) else 0.2
    return _finish(out, body)


def _finish(out: Classification, body: str) -> Classification:
    cp = _COUNTERPARTY.search(body)
    if cp and out.category in ("order_win", "order_prospect", "order_cancellation", "mna", "approval",
                               "rating_upgrade", "rating_downgrade", "regulatory_adverse", "regulatory_clean",
                               "partnership"):
        out.figures.setdefault("counterparty", cp.group(3).strip()[:80])
        out.evidence += 0.2
    if out.direction not in (None, 0) and len(body) >= 120:
        out.evidence += 0.1
    if out.category not in ("results", "business_update") and out.rules_hit and out.quotes and out.direction not in (None, 0):
        out.evidence += 0.2
    out.evidence = min(1.0, out.evidence)
    if out.correction == "withdrawal":
        out.notes.append("the company withdrew an announcement: it is never traded")
        out.direction, out.clarity = None, 0.0
    return out


def figure_in_text(figure: str, text: str) -> bool:
    """An extracted figure must appear in the source text (digits and decimal point compared)."""
    digits = re.sub(r"[^\d.]", "", figure or "")
    if not digits:
        return False
    return digits in re.sub(r"[^\d.]", "", norm(text))


def quote_in_text(quote: str, text: str) -> bool:
    q = norm(quote).lower()
    return bool(q) and q in norm(text).lower()


def fingerprint(symbol: str, subject: str | None, text: str | None) -> str:
    import hashlib
    base = f"{symbol}|{norm(subject).lower()}|{norm(text).lower()[:400]}"
    return hashlib.sha1(base.encode("utf-8")).hexdigest()[:20]


def similarity(a: str | None, b: str | None) -> float:
    """Jaccard similarity of two texts' word sets (for re-filed copies of one announcement)."""
    wa = set(re.findall(r"[a-z0-9]+", (a or "").lower()))
    wb = set(re.findall(r"[a-z0-9]+", (b or "").lower()))
    if not wa or not wb:
        return 0.0
    return len(wa & wb) / len(wa | wb)
