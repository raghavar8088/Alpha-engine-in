"""One cycle of one group, run as its own short process so all its memory goes back to the box when it ends.

    python cycle.py index | stocks | global | daily

A cycle replays each book from its first unsealed day over the bars known now. Bars are append-only and final bars
never change, so replays agree; once a session is final its trades are sealed.
"""

from __future__ import annotations

import logging
import resource
import sys
import time
from pathlib import Path
from datetime import date, datetime, timedelta, timezone

import numpy as np

import catalog as C
import feeds as F
import ledger as L
import runner as R
import vwap_run
from research import CS, YM
from settings import (BTC_START_DATE, BTC_START_T, DAILY_WARM_DAYS, PAPER_START, SH_START_T, YC_BTC_WARM_DAYS, YC_START_DATE,
                      YC_START_T, now_ist)

from settings import YC2_LATE_S, YC2_START_DATE, YC2_START_T  # noqa: E402
from settings import YC3_START_DATE, YC3_START_T  # noqa: E402
from settings import YC3B_START_DATE, YC3B_START_T  # noqa: E402
from settings import YC3C_START_DATE, YC3C_START_T  # noqa: E402
from settings import YC3D_START_DATE, YC3D_START_T  # noqa: E402
from settings import YC3E_START_DATE, YC3E_START_T  # noqa: E402
from settings import YC3F_START_DATE, YC3F_START_T  # noqa: E402
from settings import YC3G_START_DATE, YC3G_START_T  # noqa: E402
from settings import YC3H_START_DATE, YC3H_START_T  # noqa: E402
from settings import YC3I_START_DATE, YC3I_START_T  # noqa: E402
from settings import YC3J_START_DATE, YC3J_START_T  # noqa: E402
from settings import YC4_START_DATE, YC4_START_T  # noqa: E402
from settings import YC5_START_DATE, YC5_START_T  # noqa: E402
from settings import YCI2_START_DATE, YCI2_START_T  # noqa: E402
from settings import YCG2_START_DATE, YCG2_START_T  # noqa: E402
from settings import YCG2B_START_DATE, YCG2B_START_T  # noqa: E402
from settings import YG50_START_DATE, YG50_START_T  # noqa: E402
from settings import YG100_START_DATE, YG100_START_T  # noqa: E402
from settings import YC6_START_DATE, YC6_START_T  # noqa: E402

log = logging.getLogger("premium.cycle")
INDEX_WARM_DAYS, GLOBAL_WARM_DAYS = 95, 45
POOLS = ("NSE15", "NSE5", "NSED")


def _next(day: str) -> date:
    return date.fromisoformat(day) + timedelta(days=1)


def replay_from(db, acct: str, market: str, overnight: bool) -> date:
    if overnight:
        return PAPER_START
    s = L.sealed_through(db, acct, market)
    return max(PAPER_START, _next(s)) if s else PAPER_START


def _is_yc(a) -> bool:
    """The YouTube-channel books (11 and 20 channels): yc_run's rules, each source from its own start."""
    return a.source in C.YC_SOURCES


def _yc_start(a) -> tuple[int, date]:
    if a.source == getattr(C, "J8V", None):                 # the ten J08 versions: their own start
        import settings as _ST
        return _ST.J8V_START_T, _ST.J8V_START_DATE
    if a.source == getattr(C, "YCI2", None):
        return YCI2_START_T, YCI2_START_DATE
    if a.source == getattr(C, "YC6", None):
        if a.id in getattr(C, "YC6H_IDS", ()):              # Version 2 wave H: its own start
            import settings as _ST
            return _ST.YC6H_START_T, _ST.YC6H_START_DATE
        if a.id in getattr(C, "YC6G_IDS", ()):              # Version 2 list G (+ late list-J books): its own start
            import settings as _ST
            return _ST.YC6G_START_T, _ST.YC6G_START_DATE
        if a.id in getattr(C, "YC6B_IDS", ()):              # Version 2 batch 2 (list J): its own start
            import settings as _ST
            return _ST.YC6B_START_T, _ST.YC6B_START_DATE
        return YC6_START_T, YC6_START_DATE
    if a.source == getattr(C, "YGS", None):            # gold scalping list: each set from its own start
        import settings as _ST
        return _ST.ygs_start(getattr(C, "YGS_SET", {}).get(a.id, 1))
    if a.source == getattr(C, "YG100", None):
        return YG100_START_T, YG100_START_DATE
    if a.source == getattr(C, "YG50", None):
        return YG50_START_T, YG50_START_DATE
    if a.source == getattr(C, "YCG2", None):
        if a.id in getattr(C, "YCG2B_IDS", ()):
            return YCG2B_START_T, YCG2B_START_DATE
        return YCG2_START_T, YCG2_START_DATE
    if a.source == getattr(C, "YC5", None):
        return YC5_START_T, YC5_START_DATE
    if a.source == getattr(C, "YC4", None):
        return YC4_START_T, YC4_START_DATE
    if a.source == getattr(C, "YC3", None):
        if a.id in getattr(C, "YC3J_IDS", ()):
            return YC3J_START_T, YC3J_START_DATE
        if a.id in getattr(C, "YC3I_IDS", ()):
            return YC3I_START_T, YC3I_START_DATE
        if a.id in getattr(C, "YC3H_IDS", ()):
            return YC3H_START_T, YC3H_START_DATE
        if a.id in getattr(C, "YC3G_IDS", ()):
            return YC3G_START_T, YC3G_START_DATE
        if a.id in getattr(C, "YC3F_IDS", ()):
            return YC3F_START_T, YC3F_START_DATE
        if a.id in getattr(C, "YC3E_IDS", ()):
            return YC3E_START_T, YC3E_START_DATE
        if a.id in getattr(C, "YC3D_IDS", ()):
            return YC3D_START_T, YC3D_START_DATE
        if a.id in getattr(C, "YC3C_IDS", ()):
            return YC3C_START_T, YC3C_START_DATE
        if a.id in getattr(C, "YC3B_IDS", ()):
            return YC3B_START_T, YC3B_START_DATE
        return YC3_START_T, YC3_START_DATE
    return (YC2_START_T, YC2_START_DATE) if a.source == C.YC2 else (YC_START_T, YC_START_DATE)


# EUR/USD, GBP/USD and the Nasdaq (1 Jan 2027, the owner's fix list): Yahoo gives these futures at least ten minutes late and is asked every
# nine minutes at most, so their newest minute is 25 to 41 minutes old and the group's twenty minutes left out 149 of 410 entries in two weeks.
# A trade is priced at its own minute whenever it is seen, so for these three an entry counts for an hour.
LATE_MARKET_S = {"EURUSD": 3600, "GBPUSD": 3600, "NAS100": 3600}


def _fresh_only(db, a, market: str, docs: list[dict]) -> list[dict]:
    """The 20-channel books enter only on fresh bars: a trade this desk has not recorded before is taken only if its entry
    bar is recent (settings.YC2_LATE_S for the market's group, LATE_MARKET_S for the markets that come late). After a stale or
    missing feed, or while the desk was down,
    bars that arrive late are used for indicators and exits, but never for new entries."""
    if a.source not in (C.YC2, getattr(C, "YC3", None), getattr(C, "YC4", None), getattr(C, "YC5", None), getattr(C, "YCG2", None), getattr(C, "YC6", None), getattr(C, "YG50", None), getattr(C, "YG100", None), getattr(C, "YGS", None)) or not docs:
        return docs
    known = {d["_id"] for d in db.premium_trades.find({"book": f"{a.id}|{market}"}, {"_id": 1})}
    late = time.time() - LATE_MARKET_S.get(market, YC2_LATE_S.get(C.MONEY[market].group, 1200))
    return [d for d in docs if d["_id"] in known or d["entry_t"] >= late]


def _ycg2_gate(db, a, market: str, docs: list[dict]) -> list[dict]:
    """Gold Version 2 entry switches (premium_meta _id "ycg2_controls": {"master": {"off": [[from_t, to_t or None], ...]},
    "books": {sid: {"off": [...]}}}): a trade this desk has not recorded yet is not taken when its entry falls inside an
    'off' window of the master switch or of its own. Recorded trades always stay, so their stops, targets and forced
    exits run unchanged. No document means every switch is on."""
    if a.source != getattr(C, "YCG2", None) or not docs:
        return docs
    ctl = db.premium_meta.find_one({"_id": "ycg2_controls"}) or {}
    wins = list((ctl.get("master") or {}).get("off") or []) + list(((ctl.get("books") or {}).get(a.id) or {}).get("off") or [])
    if not wins:
        return docs
    known = {d["_id"] for d in db.premium_trades.find({"book": f"{a.id}|{market}"}, {"_id": 1})}

    def off(t) -> bool:
        return any(w[0] <= t and (w[1] is None or t < w[1]) for w in wins)
    return [d for d in docs if d["_id"] in known or not off(d["entry_t"])]


def _yg50_windows(db, a) -> list:
    """The 'off' windows that apply to a YouTube 50 book: the collection's master switch plus its own."""
    ctl = db.premium_meta.find_one({"_id": "yg50_controls"}) or {}
    return list((ctl.get("master") or {}).get("off") or []) + list(((ctl.get("books") or {}).get(a.id) or {}).get("off") or [])


def _yg50_gate(db, a, market: str, docs: list[dict]) -> list[dict]:
    """YouTube 50 entry switches (premium_meta _id "yg50_controls", the shape of "ycg2_controls": {"master": {"off":
    [[from_t, to_t or None], ...]}, "books": {sid: {"off": [...]}}}): a trade this desk has not recorded yet is not taken
    when its entry falls inside an 'off' window of the master switch or of its own. Recorded trades always stay, so their
    stops, targets and forced exits run unchanged. No document means every switch is on."""
    if a.source != getattr(C, "YG50", None) or not docs:
        return docs
    wins = _yg50_windows(db, a)
    if not wins:
        return docs
    known = {d["_id"] for d in db.premium_trades.find({"book": f"{a.id}|{market}"}, {"_id": 1})}

    def off(t) -> bool:
        return any(w[0] <= t and (w[1] is None or t < w[1]) for w in wins)
    return [d for d in docs if d["_id"] in known or not off(d["entry_t"])]


def _yg50_idle_books(db, books: list) -> set:
    """(account id, market) of the YouTube 50 books switched off right now (the master switch or their own) that have
    nothing left to manage - no trade still unsealed. They are not replayed at all (no signals, no fills, no writes) and
    do not widen the replay window of the market's other books. Such a book is replayed again from the cycle its switch
    (and the master) is back on; entries inside the 'off' window stay refused by _yg50_gate. One read of the switches
    per call; when in doubt every book runs as usual."""
    ys = [(b[0], b[1]) for b in books if b[0].source == getattr(C, "YG50", None)]
    if not ys:
        return set()
    try:
        ctl = db.premium_meta.find_one({"_id": "yg50_controls"}) or {}
        now = time.time()

        def off(w) -> bool:
            return any(x[0] <= now and (x[1] is None or now < x[1]) for x in ((w or {}).get("off") or []))
        master = off(ctl.get("master"))
        own = ctl.get("books") or {}
        return {(a.id, mk) for a, mk in ys
                if (master or off(own.get(a.id)))
                and db.premium_trades.count_documents({"book": f"{a.id}|{mk}", "sealed": False}, limit=1) == 0}
    except Exception:  # noqa: BLE001
        return set()


def _yg50_idle(db, a, market: str) -> bool:
    return (a.id, market) in _yg50_idle_books(db, [(a, market)])


def _yg100_windows(db, a) -> list:
    """The 'off' windows that apply to a YouTube 100 book: the collection's master switch plus its own."""
    ctl = db.premium_meta.find_one({"_id": "yg100_controls"}) or {}
    return list((ctl.get("master") or {}).get("off") or []) + list(((ctl.get("books") or {}).get(a.id) or {}).get("off") or [])


def _yg100_gate(db, a, market: str, docs: list[dict]) -> list[dict]:
    """YouTube 100 entry switches (premium_meta _id "yg100_controls", the shape of "yg50_controls": {"master": {"off":
    [[from_t, to_t or None], ...]}, "books": {sid: {"off": [...]}}}): a trade this desk has not recorded yet is not taken
    when its entry falls inside an 'off' window of the master switch or of its own. Recorded trades always stay, so their
    stops, targets and forced exits run unchanged. No document means every switch is on."""
    if a.source != getattr(C, "YG100", None) or not docs:
        return docs
    wins = _yg100_windows(db, a)
    if not wins:
        return docs
    known = {d["_id"] for d in db.premium_trades.find({"book": f"{a.id}|{market}"}, {"_id": 1})}

    def off(t) -> bool:
        return any(w[0] <= t and (w[1] is None or t < w[1]) for w in wins)
    return [d for d in docs if d["_id"] in known or not off(d["entry_t"])]


def _yg100_idle_books(db, books: list) -> set:
    """(account id, market) of the YouTube 100 books switched off right now (the master switch or their own) that have
    nothing left to manage - no trade still unsealed. They are not replayed at all (no signals, no fills, no writes) and
    do not widen the replay window of the market's other books. Such a book is replayed again from the cycle its switch
    (and the master) is back on; entries inside the 'off' window stay refused by _yg100_gate. One read of the switches
    per call; when in doubt every book runs as usual."""
    ys = [(b[0], b[1]) for b in books if b[0].source == getattr(C, "YG100", None)]
    if not ys:
        return set()
    try:
        ctl = db.premium_meta.find_one({"_id": "yg100_controls"}) or {}
        now = time.time()

        def off(w) -> bool:
            return any(x[0] <= now and (x[1] is None or now < x[1]) for x in ((w or {}).get("off") or []))
        master = off(ctl.get("master"))
        own = ctl.get("books") or {}
        return {(a.id, mk) for a, mk in ys
                if (master or off(own.get(a.id)))
                and db.premium_trades.count_documents({"book": f"{a.id}|{mk}", "sealed": False}, limit=1) == 0}
    except Exception:  # noqa: BLE001
        return set()


def _yg100_idle(db, a, market: str) -> bool:
    return (a.id, market) in _yg100_idle_books(db, [(a, market)])


def _ygs_windows(db, a) -> list:
    """The 'off' windows that apply to a gold scalping list book: the collection's master switch plus its own."""
    ctl = db.premium_meta.find_one({"_id": "ygs_controls"}) or {}
    return list((ctl.get("master") or {}).get("off") or []) + list(((ctl.get("books") or {}).get(a.id) or {}).get("off") or [])


def _ygs_gate(db, a, market: str, docs: list[dict]) -> list[dict]:
    """Gold scalping list entry switches (premium_meta _id "ygs_controls", the shape of "yg100_controls": {"master":
    {"off": [[from_t, to_t or None], ...]}, "books": {sid: {"off": [...]}}}): a trade this desk has not recorded yet is
    not taken when its entry falls inside an 'off' window of the master switch or of its own. Recorded trades always
    stay, so their stops, targets and forced exits run unchanged. No document means every switch is on."""
    if a.source != getattr(C, "YGS", None) or not docs:
        return docs
    wins = _ygs_windows(db, a)
    if not wins:
        return docs
    known = {d["_id"] for d in db.premium_trades.find({"book": f"{a.id}|{market}"}, {"_id": 1})}

    def off(t) -> bool:
        return any(w[0] <= t and (w[1] is None or t < w[1]) for w in wins)
    return [d for d in docs if d["_id"] in known or not off(d["entry_t"])]


def _ygs_idle_books(db, books: list) -> set:
    """(account id, market) of the gold scalping list books switched off right now (the master switch or their own)
    that have nothing left to manage - no trade still unsealed. They are not replayed at all and do not widen the replay
    window of the market's other books; replayed again from the cycle the switch is back on (entries inside the 'off'
    window stay refused by _ygs_gate). One read of the switches per call; when in doubt every book runs as usual."""
    ys = [(b[0], b[1]) for b in books if b[0].source == getattr(C, "YGS", None)]
    if not ys:
        return set()
    try:
        ctl = db.premium_meta.find_one({"_id": "ygs_controls"}) or {}
        now = time.time()

        def off(w) -> bool:
            return any(x[0] <= now and (x[1] is None or now < x[1]) for x in ((w or {}).get("off") or []))
        master = off(ctl.get("master"))
        own = ctl.get("books") or {}
        return {(a.id, mk) for a, mk in ys
                if (master or off(own.get(a.id)))
                and db.premium_trades.count_documents({"book": f"{a.id}|{mk}", "sealed": False}, limit=1) == 0}
    except Exception:  # noqa: BLE001
        return set()


def _v2_gate(db, a, market: str, docs: list[dict]) -> list[dict]:
    """Version 2 entry switches (premium_meta _id "v2_controls", the same shape as "ycg2_controls": {"master": {"off":
    [[from_t, to_t or None], ...]}, "books": {sid: {"off": [...]}}}): a trade this desk has not recorded yet is not taken
    when its entry falls inside an 'off' window of the master switch or of its own. Recorded trades always stay, so their
    stops, targets and forced exits (15:10 for Indian intraday) run unchanged. No document means every switch is on."""
    if a.source != getattr(C, "YC6", None) or not docs:
        return docs
    ctl = db.premium_meta.find_one({"_id": "v2_controls"}) or {}
    wins = list((ctl.get("master") or {}).get("off") or []) + list(((ctl.get("books") or {}).get(a.id) or {}).get("off") or [])
    if not wins:
        return docs
    known = {d["_id"] for d in db.premium_trades.find({"book": f"{a.id}|{market}"}, {"_id": 1})}

    def off(t) -> bool:
        return any(w[0] <= t and (w[1] is None or t < w[1]) for w in wins)
    return [d for d in docs if d["_id"] in known or not off(d["entry_t"])]


def _save_book(db, a, market, trades, m, overnight, start, final, live_day):
    to_docs = R.yc_docs if _is_yc(a) else R.docs_from
    docs = [d for d in to_docs(trades, m, a.id, market, overnight, live_day) if d["date"] >= start.isoformat()]
    docs = _fresh_only(db, a, market, docs)
    docs = _ycg2_gate(db, a, market, docs)
    docs = _yg50_gate(db, a, market, docs)
    docs = _yg100_gate(db, a, market, docs)
    docs = _ygs_gate(db, a, market, docs)
    docs = _v2_gate(db, a, market, docs)
    return L.persist(db, a.id, market, docs, start.isoformat(), final, overnight)


def _run_pr12t(db, a, market: str, ym, cache: dict, m, final: str, live_day) -> int:
    """PR-12 with the daily trend (pr12_trend.py, 24 Dec 2026): PR-12's own trades, replayed as PR-12's book replays them -
    from ITS start, over the same minutes - and kept only on the side of the daily trend at their entry. Flat until
    settings.PR12T_START_T; a trade this desk has not recorded yet is taken only on fresh minutes."""
    import pr12_trend as PT
    import settings as _ST
    org = C.BY_ID[PT.ORIGINAL]
    tr, _, _ = R.YCR.run(PT.ORIGINAL, PT.RULES_MARKET, ym, cache, None, None, _yc_start(org)[0], C.MONEY[market].risk_pct)
    days, sides = PT.trend(*F._read_cols(F.DELTA_STORES["XAUTUSD"], PT.SINCE_YM, ("t", "c")))
    key = f"{a.id}|{market}"
    known = {(int(d["entry_t"]), int(d["side"])) for d in db.premium_trades.find({"book": key}, {"entry_t": 1, "side": 1})}
    late = time.time() - YC2_LATE_S.get(C.MONEY[market].group, 1200)
    kept, fate = PT.keep(tr, m.t, days, sides, _ST.PR12T_START_T, late, known)
    R.LAST_SIGNALS[key] = fate
    docs = [{**d, "variant": a.books[0][1]} for d in R.yc_docs(kept, m, a.id, market, True, live_day)]
    start = datetime.fromtimestamp(_ST.PR12T_START_T, timezone.utc).date().isoformat()
    return L.persist(db, a.id, market, docs, start, final, True)


def _yc_from(db, acct: str, market: str, overnight: bool, first: date | None = None) -> date:
    """A YouTube-channel book replays from its start day; an overnight one replays all of its period every time."""
    first = first or YC_START_DATE
    if overnight:
        return first
    s = L.sealed_through(db, acct, market)
    return max(first, _next(s)) if s else first


def _from(db, a, market: str, overnight: bool = False) -> date:
    return (_yc_from(db, a.id, market, R.is_overnight(a.id, market), _yc_start(a)[1]) if _is_yc(a)
            else replay_from(db, a.id, market, overnight))


# ── index ────────────────────────────────────────────────────────────────────────────

def run_index(db, now: datetime) -> dict:
    nd_books = [(a, mk) for a, mk, _v in C.books_in("index") if a.source == getattr(C, "ND186", None)]      # _run_nd186
    dw_books = [(a, mk) for a, mk, _v in C.books_in("index") if a.source == getattr(C, "DW", None)]         # _run_dw
    nv_books = [(a, mk) for a, mk, _v in C.books_in("index") if a.source == getattr(C, "NV", None)]         # _run_nv
    r2k_books = [(a, mk) for a, mk, _v in C.books_in("index") if a.source == getattr(C, "R2K", None)]       # _run_r2k
    nb_books = [(a, mk) for a, mk, _v in C.books_in("index") if a.source == getattr(C, "NB", None)]         # _run_nb
    nsc_books = [(a, mk) for a, mk, _v in C.books_in("index") if a.source == getattr(C, "NSC", None)]       # _run_nsc
    yn_books = [(a, mk) for a, mk, _v in C.books_in("index") if a.source == getattr(C, "YN", None)]         # _run_yn
    tgn_books = [(a, mk) for a, mk, _v in C.books_in("index") if a.source == getattr(C, "TGN", None)]       # _run_tgn
    nst_books = [(a, mk) for a, mk, _v in C.books_in("index") if a.source == getattr(C, "NST", None)]       # _run_nst
    books = [(a, mk, v, _from(db, a, mk)) for a, mk, v in C.books_in("index")
             if a.source not in (getattr(C, "ND186", None), getattr(C, "NSC", None), getattr(C, "NB", None), getattr(C, "YN", None), getattr(C, "DW", None), getattr(C, "NV", None), getattr(C, "R2K", None),
                                 getattr(C, "TGN", None), getattr(C, "NST", None))]
    iv_books = [b for b in books if b[0].source == getattr(C, "YCI2", None)]   # Version 2: _run_iv2
    books = [b for b in books if b[0].source != getattr(C, "YCI2", None)]
    opt_books = [b for b in books if b[1] in ("NIFTY_OPT", "NIFTY_OPTS")]           # the recorded option chain: _run_options
    books = [b for b in books if b[1] not in ("NIFTY_OPT", "NIFTY_OPTS")]
    first = min(b[3] for b in books)
    live = F.today_bars("index")
    since = first - timedelta(days=INDEX_WARM_DAYS)
    mk: dict = {}
    for name in ("NIFTY", "BANKNIFTY"):
        mk[name] = F.index_market(name, since, live.get(name), now)
    final = F.nse_final_day(now, mk["NIFTY"][2])
    sig = f"{mk['NIFTY'][0].t[-1]}|{mk['BANKNIFTY'][0].t[-1]}|{final}"
    if sig == L.signature(db, "index"):
        return {"skipped": "no new bars", "final": final}
    if now.date() < PAPER_START:
        L.set_signature(db, "index", sig)
        return {"waiting_for": PAPER_START.isoformat(), "bars_to": str(mk["NIFTY"][0].date[-1])}
    yt_m = {n: YM._as_mkt(mk[n][0], n, n, YM.COSTS[n]) for n in mk}
    caches = {n: {} for n in mk}
    other = (mk["BANKNIFTY"][0], R._bars(mk["BANKNIFTY"][0], (5,), caches["BANKNIFTY"]))
    n_docs, errors = 0, {}
    touched = set()
    for a, market, v, start in books:
        m, live_day, _ = mk[market]
        try:
            if a.source == C.BB:
                tr, _ = R.run_bb(a.id, v, m, caches[market], other if a.id == "BB-03" else None)
            elif a.source == C.LS:
                import liquidity_sweep as LSW          # here, so the other groups never load the strategy classes
                tr = LSW.run(v, market, m, start, caches[market])
            elif _is_yc(a):
                comp = yt_m.get("BANKNIFTY") if "BANKNIFTY" in R.YCS.STRATEGIES[a.id].needs else None
                tr, _ = R.run_yc(a.id, market, yt_m[market], caches[market], other=comp, since_t=_yc_start(a)[0])
            else:
                tr, _ = R.run_yt(a.id, v, market, yt_m[market], caches[market])
            n_docs += _save_book(db, a, market, tr, m, R.is_overnight(a.id, market) if _is_yc(a) else False, start, final,
                                 live_day)
            touched.add(a.id)
        except Exception as exc:  # noqa: BLE001 - one broken book must not stop the others
            log.exception("%s %s", a.id, market)
            errors[f"{a.id}|{market}"] = str(exc)[:200]
    opt_to = None
    if opt_books:
        n_opt, opt_to = _run_options(db, opt_books, mk["NIFTY"][1], final, errors, touched)
        n_docs += n_opt
    if iv_books:                      # the Version 2 books must never stop the others
        try:
            n_iv, iv_to = _run_iv2(db, iv_books, mk["NIFTY"][1], final, errors, touched)
            n_docs += n_iv
            opt_to = opt_to or iv_to
        except Exception as exc:  # noqa: BLE001
            log.exception("index v2")
            errors["index v2"] = str(exc)[:200]
    if nd_books:                      # nor must these
        try:
            n_nd, nd_to = _run_nd186(db, nd_books, {n: mk[n][0] for n in mk}, final, now, errors, touched)
            n_docs += n_nd
            opt_to = opt_to or nd_to
        except Exception as exc:  # noqa: BLE001
            log.exception("nd186")
            errors["nd186"] = str(exc)[:200]
    if dw_books:                      # nor these
        try:
            n_dw, dw_to = _run_dw(db, dw_books, {n: mk[n][0] for n in mk}, final, now, errors, touched)
            n_docs += n_dw
            opt_to = opt_to or dw_to
        except Exception as exc:  # noqa: BLE001
            log.exception("daily win")
            errors["daily win"] = str(exc)[:200]
    if nv_books:                      # nor these
        try:
            n_nv, nv_to = _run_nv(db, nv_books, mk["NIFTY"][0], now, errors, touched)
            n_docs += n_nv
            opt_to = opt_to or nv_to
        except Exception as exc:  # noqa: BLE001
            log.exception("nifty videos")
            errors["nifty videos"] = str(exc)[:200]
    if r2k_books:                     # nor these
        try:
            n_r2k, r2k_to = _run_r2k(db, r2k_books, {n: mk[n][0] for n in mk}, final, now, errors, touched)
            n_docs += n_r2k
            opt_to = opt_to or r2k_to
        except Exception as exc:  # noqa: BLE001
            log.exception("nifty top 10")
            errors["nifty top 10"] = str(exc)[:200]
    if nst_books:                     # nor these five; before the big sets, so that they are always in time
        try:
            n_nst, nst_to = _run_nst(db, nst_books, {n: mk[n][0] for n in mk}, final, now, errors, touched)
            n_docs += n_nst
            opt_to = opt_to or nst_to
        except Exception as exc:  # noqa: BLE001
            log.exception("steady nifty")
            errors["steady nifty"] = str(exc)[:200]
    if nsc_books:                     # nor these ten scalps; before the big sets, so that they are always in time
        try:
            n_nsc, nsc_to = _run_nsc(db, nsc_books, {n: mk[n][0] for n in mk}, now, errors, touched)
            n_docs += n_nsc
            opt_to = opt_to or nsc_to
        except Exception as exc:  # noqa: BLE001
            log.exception("nifty scalps")
            errors["nifty scalps"] = str(exc)[:200]
    if nb_books:                      # nor these; with a time limit of their own
        try:
            n_nb, nb_to = _run_nb(db, nb_books, {n: mk[n][0] for n in mk}, now, errors, touched)
            n_docs += n_nb
            opt_to = opt_to or nb_to
        except Exception as exc:  # noqa: BLE001
            log.exception("new nifty videos")
            errors["new nifty videos"] = str(exc)[:200]
    if yn_books:                      # nor these; last, and with a time limit of their own
        try:
            n_yn, yn_to = _run_yn(db, yn_books, {n: mk[n][0] for n in mk}, now, errors, touched)
            n_docs += n_yn
            opt_to = opt_to or yn_to
        except Exception as exc:  # noqa: BLE001
            log.exception("592 videos")
            errors["592 videos"] = str(exc)[:200]
    if tgn_books:                     # nor these
        try:
            n_tgn, tgn_to = _run_tgn(db, tgn_books, {n: mk[n][0] for n in mk}, final, now, errors, touched)
            n_docs += n_tgn
            opt_to = opt_to or tgn_to
        except Exception as exc:  # noqa: BLE001
            log.exception("nifty top grade")
            errors["nifty top grade"] = str(exc)[:200]
    L.update_accounts(db, sorted(touched))
    try:                              # the index strategies on the real option: last, after every record above is saved and sized,
        import ix_options as IXO      # so nothing here can delay or change what other desks copy
        ixo = IXO.run(db, {n: mk[n][0] for n in mk}, now)
        if ixo["touched"]:
            L.update_accounts(db, sorted(ixo["touched"]))
        if ixo["why"] or ixo["older"]:
            log.info("index strategies on options: %s records; not priced: %s; before this cycle's bars: %s", ixo["written"], ixo["why"], ixo["older"])
    except Exception as exc:  # noqa: BLE001
        log.exception("index strategies on options")
        errors["index strategies on options"] = str(exc)[:200]
    L.set_signature(db, "index", sig)
    return {"trades": n_docs, "final": final, "live_day": mk["NIFTY"][1], "bars_to": int(mk["NIFTY"][0].t[-1]), "errors": errors,
            "optchain_to": opt_to}


def _run_options(db, books, live_day, final, errors: dict, touched: set) -> tuple[int, int | None]:
    """The books on the recorded NIFTY option chain (market NIFTY_OPT, the tenth channel-shortlist batch): each strategy
    picks its contracts from the day's chain using only the snapshots known at each minute (ze_more9.CONTEXT), runs on each
    picked contract-day (its quotes plus the previous session's, for the premium chart's history) and keeps at most
    MONEY.max_open contracts at once. Buys fill at the recorded ask, sales at the bid. Returns (documents written, the time of
    the last recorded snapshot); with no chain at all nothing is replayed, so a missing file never erases a book."""
    import ze_more9 as X9
    import ze_opt as O
    first = min(b[3] for b in books)
    try:
        days = O.load_days(since=first - timedelta(days=7))
    except Exception as exc:  # noqa: BLE001
        log.exception("option chain")
        errors["feed NIFTY_OPT"] = str(exc)[:200]
        return 0, None
    if not days:
        errors["feed NIFTY_OPT"] = f"no recorded option chain since {first - timedelta(days=7)} in {O.CHAIN_DIR}"
        return 0, None
    last_t = int(days[-1].t[-1]) if len(days[-1].t) else None
    ctx, picks = X9.CONTEXT(days)
    try:                                                      # the Version 2 option books (v2_opt.CONTEXT)
        import v2_opt as V2O
        c2, p2 = V2O.CONTEXT(days)
        ctx.update(c2)
        for _d, _ks in p2.items():
            picks.setdefault(_d, set()).update(_ks)
    except Exception as exc:  # noqa: BLE001 - the Version 2 context must never stop the other option books
        log.exception("v2 option context")
        errors["v2 option context"] = str(exc)[:200]
    pool = [m for m in O.pool_of(days, picks) if m.chain_date >= first.isoformat()]
    caches = {id(m): {} for m in pool}
    n_docs = 0
    for a, market, v, start in books:
        try:
            docs = []
            for m in pool:
                if m.chain_date < start.isoformat():
                    continue
                tr, _ = R.run_yc(a.id, market, m, caches[id(m)], {"ctx": ctx}, since_t=_yc_start(a)[0])
                docs += [d for d in R.yc_docs(tr, m, a.id, market, False, live_day) if d["date"] >= start.isoformat()]
            docs = _v2_gate(db, a, market, _fresh_only(db, a, market, R.take_slots(docs, C.MONEY[market].max_open)))
            n_docs += L.persist(db, a.id, market, docs, start.isoformat(), final, False)
            touched.add(a.id)
        except Exception as exc:  # noqa: BLE001 - one broken book must not stop the others
            log.exception("%s %s", a.id, market)
            errors[f"{a.id}|{market}"] = str(exc)[:200]
    return n_docs, last_t


def _yci2_gate(db, a, market: str, docs: list[dict]) -> list[dict]:
    """Index option buying Version 2 entry switches (premium_meta _id "yci2_controls": {"master": {"off": [[from_t,
    to_t or None], ...]}, "books": {sid: {"off": [...]}}}): a trade this desk has not recorded yet is not taken when its
    entry falls inside an 'off' window of the master switch or of its own. Recorded trades always stay, so their stops,
    targets and forced exits run unchanged. No document means every switch is on."""
    if a.source != getattr(C, "YCI2", None) or not docs:
        return docs
    ctl = db.premium_meta.find_one({"_id": "yci2_controls"}) or {}
    wins = list((ctl.get("master") or {}).get("off") or []) + list(((ctl.get("books") or {}).get(a.id) or {}).get("off") or [])
    if not wins:
        return docs
    known = {d["_id"] for d in db.premium_trades.find({"book": f"{a.id}|{market}"}, {"_id": 1})}

    def off(t) -> bool:
        return any(w[0] <= t and (w[1] is None or t < w[1]) for w in wins)
    return [d for d in docs if d["_id"] in known or not off(d["entry_t"])]


def _iv2_fresh(db, a, market: str, docs: list[dict]) -> list[dict]:
    """Like the channel books: a trade this desk has not recorded before is taken only if its entry minute is recent
    (settings.YC2_LATE_S for the index group); quotes that arrive late feed indicators and exits, never new entries."""
    if not docs:
        return docs
    known = {d["_id"] for d in db.premium_trades.find({"book": f"{a.id}|{market}"}, {"_id": 1})}
    late = time.time() - YC2_LATE_S.get(C.MONEY[market].group, 1200)
    return [d for d in docs if d["entry_t"] >= late or d["_id"] in known]


def _run_iv2(db, books, live_day, final, errors: dict, touched: set) -> tuple[int, int | None]:
    """The Index option buying Version 2 books (source youtube_index_v2) on the recorded NIFTY option chain: the
    strategies' own context (iv_opt.CONTEXT: which contracts each one watches, and for the index-chart rules when each
    position opens and closes, using only the snapshots known at each minute) over the chain from two weeks before the
    books' first unsealed day (indicator history), each picked contract-day run through the channel books' engine,
    at most MONEY.max_open contracts at once, new entries only on fresh minutes and inside the Version 2 switches. Buys
    fill at the recorded ask, sales at the bid. With no chain at all nothing is replayed (a missing file never erases a
    book). Returns (documents written, the time of the last recorded snapshot)."""
    import iv_opt as IV
    import ze_opt as O
    first = min(b[3] for b in books)
    try:
        days = O.load_days(since=first - timedelta(days=14))
    except Exception as exc:  # noqa: BLE001
        log.exception("option chain (index v2)")
        errors["feed NIFTY_OPT"] = str(exc)[:200]
        return 0, None
    if not days:
        errors["feed NIFTY_OPT"] = f"no recorded option chain since {first - timedelta(days=14)} in {O.CHAIN_DIR}"
        return 0, None
    last_t = int(days[-1].t[-1]) if len(days[-1].t) else None
    ctx, picks = IV.CONTEXT(days, since=first.isoformat())    # the days before `first` are indicator history only
    pool = [m for m in O.pool_of(days, picks) if m.chain_date >= first.isoformat()]
    caches = {id(m): {} for m in pool}
    n_docs = 0
    for a, market, v, start in books:
        try:
            docs = []
            mine = ctx.get(a.id) or {}                        # {date: {contract: ...}}: what this book's own context picked
            for m in pool:
                if m.chain_date < start.isoformat():
                    continue
                if m.contract not in (mine.get(m.chain_date) or {}):     # another book's contract: this book has no order on
                    R.note_signals(f"{a.id}|{market}", m, [], [], {})    # it (its "no setup yet" status note stays the same)
                    continue
                tr, _ = R.run_yc(a.id, market, m, caches[id(m)], {"ctx": ctx}, since_t=_yc_start(a)[0])
                docs += [d for d in R.yc_docs(tr, m, a.id, market, False, live_day) if d["date"] >= start.isoformat()]
            docs = _iv2_fresh(db, a, market, R.take_slots(docs, C.MONEY[market].max_open))
            docs = _yci2_gate(db, a, market, docs)
            n_docs += L.persist(db, a.id, market, docs, start.isoformat(), final, False)
            touched.add(a.id)
        except Exception as exc:  # noqa: BLE001 - one broken book must not stop the others
            log.exception("%s %s", a.id, market)
            errors[f"{a.id}|{market}"] = str(exc)[:200]
    return n_docs, last_t


def _run_nd186(db, books, markets, final, now: datetime, errors: dict, touched: set) -> tuple[int, int | None]:
    """ND-186 and its versions (nd186_versions.py, 24 Dec 2026) on the recorded NIFTY option chain: the minute's forecasts from
    the chain, NIFTY, Bank Nifty and India VIX, each book one lot at a time. Buys fill at the next snapshot's ask, sales at the
    bid. Flat until settings.ND186_START_T; a trade not recorded yet is taken only on fresh minutes. A recorded trade is never
    dropped: a book whose session cannot be read now is left as it is. Returns (documents, the last snapshot's time)."""
    from pathlib import Path

    import nd186_versions as ND
    import settings as _ST
    import ze_opt as O
    try:
        from tradingai_shared.nse_calendar import NSE_HOLIDAYS
    except Exception:  # noqa: BLE001 - the fixed holidays are in nd186_versions
        NSE_HOLIDAYS = {}
    folder, today = _ST.DATA / "nd186", now.date().isoformat()
    first = _ST.ND186_START_DATE.isoformat()
    since = {a.id: max(first, _next(s).isoformat()) if (s := L.sealed_through(db, a.id, mk)) else first for a, mk in books}
    B = ND.Bundle()
    files: dict = {}
    for p in Path(O.CHAIN_DIR).glob("*.jsonl*"):
        if p.suffix == ".gz" or p.name[:10] not in files:
            files[p.name[:10]] = p
    have = set(ND.stored_days(folder, final_only=True))
    need = [d for d in sorted(files) if d > B.days[-1] and d <= today and (d >= min(since.values()) or d not in have)]
    chains = [c for c in (O.load_day(files[d]) for d in need) if c is not None]
    if not chains:
        return 0, None                                  # before the first snapshot of the first day: nothing to do
    desk = ND.Pass(chains, markets, min(since.values()), folder, NSE_HOLIDAYS, today, B, closed=now.strftime("%H:%M") >= "15:45")
    seen = {s[0].date for s in desk.sessions}
    late, n_docs = time.time() - YC2_LATE_S.get("index", 1200), 0
    for a, mk in books:
        key = f"{a.id}|{mk}"
        try:
            old = {d["_id"]: d for d in db.premium_trades.find({"book": key}, {"sealed": 1, "date": 1})}
            lost = {d["date"] for d in old.values() if not d.get("sealed") and d["date"] >= since[a.id]} - seen
            if lost:
                errors[key] = f"the session of {', '.join(sorted(lost))} cannot be read now: its trades are kept as they are"
                continue
            docs, fate = desk.run(ND.BY_ID[a.id], mk, _ST.ND186_START_T, since[a.id])
            R.LAST_SIGNALS[key] = {"n_today": int(fate.get("n_today") or 0), "last_t": fate.get("last_t"),
                                   "today": bool(fate.get("today")), "taken": fate.get("taken"), "why": fate.get("why")}
            docs = [d for d in docs if d["_id"] in old or d["entry_t"] >= late]
            n_docs += L.persist(db, a.id, mk, docs, since[a.id], final, False)
            touched.add(a.id)
        except Exception as exc:  # noqa: BLE001 - one broken book must not stop the others
            log.exception("%s", key)
            errors[key] = str(exc)[:200]
    return n_docs, int(chains[-1].t[-1])


def _run_dw(db, books, markets, final, now: datetime, errors: dict, touched: set) -> tuple[int, int | None]:
    """The daily-win scalps (dw_scalps.py, 24 Dec 2026) on the recorded NIFTY option chain, read as _run_nd186 reads it. A
    strategy's next trade depends on the day's money so far, so an entry this desk came too late for is left out while the day is
    worked out (`may`), not afterwards, and each book is sized from its own money (catalog.ACCOUNT_CAPITAL and what it has made
    since). Flat until settings.DW_START_T. A recorded trade is never dropped: a book whose session cannot be read now, or would
    lose a trade of today, is left as it is. Returns (documents, the last snapshot's time)."""
    from pathlib import Path

    import dw_scalps as DW
    import settings as _ST
    import ze_opt as O
    try:
        from tradingai_shared.nse_calendar import NSE_HOLIDAYS
    except Exception:  # noqa: BLE001 - the fixed holidays are in dw_scalps
        NSE_HOLIDAYS = {}
    folder, today = _ST.DATA / "dw", now.date().isoformat()
    first = _ST.DW_START_DATE.isoformat()
    since = {a.id: max(first, _next(s).isoformat()) if (s := L.sealed_through(db, a.id, mk)) else first for a, mk in books}
    B = DW.Bundle()
    files: dict = {}
    for p in Path(O.CHAIN_DIR).glob("*.jsonl*"):
        if p.suffix == ".gz" or p.name[:10] not in files:
            files[p.name[:10]] = p
    have = set(DW.stored_days(folder, final_only=True))
    need = [d for d in sorted(files) if d > B.days[-1] and d <= today and (d >= min(since.values()) or d not in have)]
    chains = [c for c in (O.load_day(files[d]) for d in need) if c is not None]
    if not chains:
        return 0, None                                  # before the first snapshot of the first day: nothing to do
    desk = DW.Pass(chains, markets, min(since.values()), folder, NSE_HOLIDAYS, today, B, closed=now.strftime("%H:%M") >= "15:45")
    seen = {s[0].date for s in desk.sessions}
    late, n_docs = time.time() - YC2_LATE_S.get("index", 1200), 0
    for a, mk in books:
        key = f"{a.id}|{mk}"
        try:
            old = {d["_id"]: d for d in db.premium_trades.find({"book": key}, {"sealed": 1, "date": 1, "r_net": 1, "unit": 1, "fixed_qty": 1})}
            live = {i: d["date"] for i, d in old.items() if not d.get("sealed") and d["date"] >= since[a.id]}
            if lost := set(live.values()) - seen:
                errors[key] = f"the session of {', '.join(sorted(lost))} cannot be read now: its trades are kept as they are"
                continue
            cash = C.ACCOUNT_CAPITAL[a.id] + sum(d["r_net"] * d["unit"] * d["fixed_qty"] for d in old.values() if d["date"] < since[a.id])
            docs, fate = desk.run(DW.BY_ID[a.id], mk, _ST.DW_START_T, since[a.id], cash, lambda i, t, old=old: i in old or t >= late)
            if gone := {i for i, d in live.items() if d == today} - {d["_id"] for d in docs}:
                errors[key] = f"{len(gone)} of today's trades would disappear: all are kept as they are"
                continue
            R.LAST_SIGNALS[key] = {"n_today": int(fate.get("n_today") or 0), "last_t": fate.get("last_t"),
                                   "today": bool(fate.get("today")), "taken": fate.get("taken"), "why": fate.get("why")}
            n_docs += L.persist(db, a.id, mk, docs, since[a.id], final, False)
            touched.add(a.id)
        except Exception as exc:  # noqa: BLE001 - one broken book must not stop the others
            log.exception("%s", key)
            errors[key] = str(exc)[:200]
    return n_docs, int(chains[-1].t[-1])


def _run_nv(db, books, nifty, now: datetime, errors: dict, touched: set) -> tuple[int, int | None]:
    """The option strategies from YouTube videos (nifty_videos.py, 24 Dec 2026; nifty_videos_more.py, 25 Dec) on the recorded NIFTY
    option chain. A book works forward from the minute it stopped at and keeps its place in DATA/nv: no minute is traded twice, a
    finished leg is sealed at once, an open one is written again every cycle. One run of a rule feeds both its accounts, one lot and
    ten. Flat until settings.NV_START_T; an order this desk came too late for is not taken. Returns (documents, the last snapshot's
    time)."""
    from pathlib import Path

    import nifty_videos as NV
    import nifty_videos_more as NM
    import settings as _ST
    import ze_opt as O
    try:
        from tradingai_shared.nse_calendar import NSE_HOLIDAYS
    except Exception:  # noqa: BLE001 - the fixed holidays are in nifty_videos
        NSE_HOLIDAYS = {}
    folder, today, first = _ST.DATA / "nv", now.date().isoformat(), _ST.NV_START_DATE.isoformat()
    late, desk = time.time() - YC2_LATE_S.get("index", 1200), {}
    accounts: dict = {}                                          # rule -> its accounts: (account, market, lots an order)
    for a, mk in books:
        rule, lots = NM.rule_of(a.id)
        accounts.setdefault(rule.id, []).append((a, mk, lots))

    def broken(rid: str, exc: Exception) -> None:
        log.exception("%s", rid)
        errors.update({f"{a.id}|{mk}": str(exc)[:200] for a, mk, _ in accounts[rid]})
    for rid, who in accounts.items():
        try:
            state = NV.load_state(folder, rid)
            if state is None and db.premium_trades.count_documents({"book": {"$in": [f"{a.id}|{mk}" for a, mk, _ in who]}}, limit=1):
                raise RuntimeError(f"its file in {folder} is gone: its trades are kept as they are")
            desk[rid] = NV.Book(NM.BY_ID[rid], state, _ST.NV_START_T, late)
        except Exception as exc:  # noqa: BLE001 - one broken book must not stop the others
            broken(rid, exc)
    files: dict = {}
    for p in Path(O.CHAIN_DIR).glob("*.jsonl*"):
        if p.suffix == ".gz" or p.name[:10] not in files:
            files[p.name[:10]] = p
    since = min((b.next_day(first) for b in desk.values()), default="9999")
    index, last_t, days = NV.Index(nifty, today), None, {}
    for d in (d for d in sorted(files) if since <= d <= today):
        chain = O.load_day(files[d])
        if chain is None:
            continue
        last_t = int(chain.t[-1])
        D = days[d] = NV.Day(chain, index, NV.session_before(d, index, files, folder, O.load_day), NSE_HOLIDAYS, now.timestamp(),
                             closed=d < today or now.strftime("%H:%M") >= "15:45")
        for rid in list(desk):
            try:
                desk[rid].work(D)
            except Exception as exc:  # noqa: BLE001 - it starts again from its file in the next cycle
                broken(rid, exc)
                del desk[rid]
    n_docs = 0
    for rid, b in desk.items():
        try:
            if b.s["day"] in days:
                b.mark(days[b.s["day"]])
                for a, mk, lots in accounts[rid]:
                    n_docs += L.persist(db, a.id, mk, b.docs(mk, a.id, lots), first, "9999-12-31", True)
                b.save(folder)                                   # only after every account has its trades
            for a, mk, _ in accounts[rid]:
                R.LAST_SIGNALS[f"{a.id}|{mk}"] = b.signal(today)
                touched.add(a.id)
        except Exception as exc:  # noqa: BLE001
            broken(rid, exc)
    return n_docs, last_t


def _run_yn(db, books, markets, now: datetime, errors: dict, touched: set) -> tuple[int, int | None]:
    """The 665 strategies of the 592 NIFTY option videos (yt592/run.py, 26 Dec 2026) on the recorded option chain: worked forward minute by
    minute, their place kept in DATA/yn. Paper only. Flat until settings.YN_START_T. Returns (documents, the last snapshot's time)."""
    import settings as _ST
    import ze_opt as O
    from research import II
    from yt592 import run as YN
    try:
        from tradingai_shared.nse_calendar import NSE_HOLIDAYS
    except Exception:  # noqa: BLE001 - the fixed holidays are in yt592
        NSE_HOLIDAYS = {}
    return YN.run(db, books, markets["NIFTY"], markets["BANKNIFTY"], now, errors, touched, F=F, II=II, O=O, L=L, R=R, S=_ST, holidays=NSE_HOLIDAYS)


def _run_nsc(db, books, markets, now: datetime, errors: dict, touched: set) -> tuple[int, int | None]:
    """Ten NIFTY option-buying scalps from new YouTube videos (nscalp/run.py, 27 Dec 2026) on the recorded option chain: worked forward minute by
    minute, their place kept in DATA/nscalp. Paper only. Flat until settings.NSC_START_T. Returns (documents, the last snapshot's time)."""
    import settings as _ST
    import ze_opt as O
    from research import II
    from nscalp import run as NSC
    try:
        from tradingai_shared.nse_calendar import NSE_HOLIDAYS
    except Exception:  # noqa: BLE001 - the fixed holidays are in nscalp
        NSE_HOLIDAYS = {}
    return NSC.run(db, books, markets["NIFTY"], markets["BANKNIFTY"], now, errors, touched, F=F, II=II, O=O, L=L, R=R, S=_ST, holidays=NSE_HOLIDAYS)


def _run_nb(db, books, markets, now: datetime, errors: dict, touched: set) -> tuple[int, int | None]:
    """The NIFTY option-buying strategies from new YouTube videos (yt200/run.py, 27 Dec 2026) on the recorded option chain: worked forward minute by
    minute, their place kept in DATA/nb. Paper only. Flat until settings.NB_START_T. Returns (documents, the last snapshot's time)."""
    import settings as _ST
    import ze_opt as O
    from research import II
    from yt200 import run as NB
    try:
        from tradingai_shared.nse_calendar import NSE_HOLIDAYS
    except Exception:  # noqa: BLE001 - the fixed holidays are in yt200
        NSE_HOLIDAYS = {}
    return NB.run(db, books, markets["NIFTY"], markets["BANKNIFTY"], now, errors, touched, F=F, II=II, O=O, L=L, R=R, S=_ST, holidays=NSE_HOLIDAYS)


def _run_r2k(db, books, markets, final, now: datetime, errors: dict, touched: set) -> tuple[int, int | None]:
    """The ten of the 2,000-round search (nifty_top10.py, 26 Dec 2026) on the recorded NIFTY option chain, read and kept as _run_dw's: the
    whole account goes into a trade, so an entry this desk came too late for is left out while the day is worked out (`may`), and each book is
    sized from its own money. Flat until settings.R2K_START_T. A recorded trade is never dropped: a book whose session cannot be read now, or
    would lose a trade of today, is left as it is. Returns (documents, the last snapshot's time)."""
    from pathlib import Path

    import nifty_top10 as R2
    import settings as _ST
    import ze_opt as O
    try:
        from tradingai_shared.nse_calendar import NSE_HOLIDAYS
    except Exception:  # noqa: BLE001 - the fixed holidays are in dw_scalps
        NSE_HOLIDAYS = {}
    folder, today = _ST.DATA / "r2k", now.date().isoformat()
    first = _ST.R2K_START_DATE.isoformat()
    since = {a.id: max(first, _next(s).isoformat()) if (s := L.sealed_through(db, a.id, mk)) else first for a, mk in books}
    files: dict = {}
    for p in Path(O.CHAIN_DIR).glob("*.jsonl*"):
        if p.suffix == ".gz" or p.name[:10] not in files:
            files[p.name[:10]] = p
    have, after = set(R2.stored_days(folder, final_only=True)), R2.seed_end()
    need = [d for d in sorted(files) if after < d <= today and (d >= min(since.values()) or d not in have)]
    chains = [c for c in (O.load_day(files[d]) for d in need) if c is not None]
    if not chains:
        return 0, None                                  # before the first snapshot of the first day: nothing to do
    desk = R2.Pass(chains, markets, min(since.values()), folder, NSE_HOLIDAYS, today, closed=now.strftime("%H:%M") >= "15:45")
    seen = {D.date for D, _over in desk.sessions}
    late, n_docs = time.time() - YC2_LATE_S.get("index", 1200), 0
    for a, mk in books:
        key = f"{a.id}|{mk}"
        try:
            old = {d["_id"]: d for d in db.premium_trades.find({"book": key}, {"sealed": 1, "date": 1, "r_net": 1, "unit": 1, "fixed_qty": 1})}
            live = {i: d["date"] for i, d in old.items() if not d.get("sealed") and d["date"] >= since[a.id]}
            if lost := set(live.values()) - seen:
                errors[key] = f"the session of {', '.join(sorted(lost))} cannot be read now: its trades are kept as they are"
                continue
            cash = C.ACCOUNT_CAPITAL[a.id] + sum(d["r_net"] * d["unit"] * d["fixed_qty"] for d in old.values() if d["date"] < since[a.id])
            docs, fate = desk.run(R2.BY_ID[a.id], mk, _ST.R2K_START_T, since[a.id], cash, lambda i, t, old=old: i in old or t >= late)
            if gone := set(live) - {d["_id"] for d in docs}:
                errors[key] = f"{len(gone)} recorded trades would disappear: all are kept as they are"
                continue
            R.LAST_SIGNALS[key] = {"n_today": int(fate.get("n_today") or 0), "last_t": fate.get("last_t"),
                                   "today": bool(fate.get("today")), "taken": fate.get("taken"), "why": fate.get("why")}
            n_docs += L.persist(db, a.id, mk, docs, since[a.id], final, False)
            touched.add(a.id)
        except Exception as exc:  # noqa: BLE001 - one broken book must not stop the others
            log.exception("%s", key)
            errors[key] = str(exc)[:200]
    return n_docs, int(chains[-1].t[-1])


def _run_tgn(db, books, markets, final, now: datetime, errors: dict, touched: set) -> tuple[int, int | None]:
    """Top Grade NIFTY Options Strategies (nifty_top_grade.py, 26 Dec 2026) on the recorded NIFTY option chain, read and kept as _run_r2k's: an
    entry this desk came too late for is left out while the day is worked out (`may`), and each book is sized from its own money, never more
    than 20 lots. Flat until settings.TGN_START_T. A recorded trade is never dropped: a book whose session cannot be read now, or would lose a
    trade of today, is left as it is. Returns (documents, the last snapshot's time)."""
    from pathlib import Path

    import nifty_top_grade as TG
    import settings as _ST
    import ze_opt as O
    try:
        from tradingai_shared.nse_calendar import NSE_HOLIDAYS
    except Exception:  # noqa: BLE001 - the fixed holidays are in dw_scalps
        NSE_HOLIDAYS = {}
    folder, today = _ST.DATA / "tgn", now.date().isoformat()
    first = _ST.TGN_START_DATE.isoformat()
    since = {a.id: max(first, _next(s).isoformat()) if (s := L.sealed_through(db, a.id, mk)) else first for a, mk in books}
    files: dict = {}
    for p in Path(O.CHAIN_DIR).glob("*.jsonl*"):
        if p.suffix == ".gz" or p.name[:10] not in files:
            files[p.name[:10]] = p
    have, after = set(TG.stored_days(folder, final_only=True)), TG.seed_end()
    need = [d for d in sorted(files) if after < d <= today and (d >= min(since.values()) or d not in have)]
    chains = [c for c in (O.load_day(files[d]) for d in need) if c is not None]
    if not chains:
        return 0, None                                  # before the first snapshot of the first day: nothing to do
    desk = TG.Pass(chains, markets, min(since.values()), folder, NSE_HOLIDAYS, today, closed=now.strftime("%H:%M") >= "15:45")
    seen = {D.date for D, _over in desk.sessions}
    late, n_docs = time.time() - YC2_LATE_S.get("index", 1200), 0
    for a, mk in books:
        key = f"{a.id}|{mk}"
        try:
            old = {d["_id"]: d for d in db.premium_trades.find({"book": key}, {"sealed": 1, "date": 1, "r_net": 1, "unit": 1, "fixed_qty": 1})}
            live = {i: d["date"] for i, d in old.items() if not d.get("sealed") and d["date"] >= since[a.id]}
            if lost := set(live.values()) - seen:
                errors[key] = f"the session of {', '.join(sorted(lost))} cannot be read now: its trades are kept as they are"
                continue
            cash = C.ACCOUNT_CAPITAL[a.id] + sum(d["r_net"] * d["unit"] * d["fixed_qty"] for d in old.values() if d["date"] < since[a.id])
            docs, fate = desk.run(a.id, mk, _ST.TGN_START_T, since[a.id], cash, lambda i, t, old=old: i in old or t >= late)
            if gone := set(live) - {d["_id"] for d in docs}:
                errors[key] = f"{len(gone)} recorded trades would disappear: all are kept as they are"
                continue
            R.LAST_SIGNALS[key] = {"n_today": int(fate.get("n_today") or 0), "last_t": fate.get("last_t"),
                                   "today": bool(fate.get("today")), "taken": fate.get("taken"), "why": fate.get("why")}
            n_docs += L.persist(db, a.id, mk, docs, since[a.id], final, False)
            touched.add(a.id)
        except Exception as exc:  # noqa: BLE001 - one broken book must not stop the others
            log.exception("%s", key)
            errors[key] = str(exc)[:200]
    return n_docs, int(chains[-1].t[-1])


def _run_nst(db, books, markets, final, now: datetime, errors: dict, touched: set) -> tuple[int, int | None]:
    """Steady NIFTY Strategies (nifty_steady.py, 29 Dec 2026) on the recorded NIFTY option chain, read and kept as _run_tgn's, always one lot: an
    entry this desk came too late for is left out while the day is worked out (`may`). Flat until settings.NST_START_T. A recorded trade is never
    dropped: a book whose session cannot be read now, or would lose a trade of today, is left as it is. Returns (documents, the last snapshot's time)."""
    from pathlib import Path

    import nifty_steady as NS
    import nifty_top_grade as TG
    import settings as _ST
    import ze_opt as O
    try:
        from tradingai_shared.nse_calendar import NSE_HOLIDAYS
    except Exception:  # noqa: BLE001 - the fixed holidays are in dw_scalps
        NSE_HOLIDAYS = {}
    folder, today = _ST.DATA / "nst", now.date().isoformat()
    first = _ST.NST_START_DATE.isoformat()
    since = {a.id: max(first, _next(s).isoformat()) if (s := L.sealed_through(db, a.id, mk)) else first for a, mk in books}
    files: dict = {}
    for p in Path(O.CHAIN_DIR).glob("*.jsonl*"):
        if p.suffix == ".gz" or p.name[:10] not in files:
            files[p.name[:10]] = p
    have, after = set(TG.stored_days(folder, final_only=True)), TG.seed_end()
    need = [d for d in sorted(files) if after < d <= today and (d >= min(since.values()) or d not in have)]
    chains = [c for c in (O.load_day(files[d]) for d in need) if c is not None]
    if not chains:
        return 0, None                                  # before the first snapshot of the first day: nothing to do
    desk = TG.Pass(chains, markets, min(since.values()), folder, NSE_HOLIDAYS, today, closed=now.strftime("%H:%M") >= "15:45")
    seen = {D.date for D, _over in desk.sessions}
    late, n_docs = time.time() - YC2_LATE_S.get("index", 1200), 0
    for a, mk in books:
        key = f"{a.id}|{mk}"
        try:
            old = {d["_id"]: d for d in db.premium_trades.find({"book": key}, {"sealed": 1, "date": 1})}
            live = {i: d["date"] for i, d in old.items() if not d.get("sealed") and d["date"] >= since[a.id]}
            if lost := set(live.values()) - seen:
                errors[key] = f"the session of {', '.join(sorted(lost))} cannot be read now: its trades are kept as they are"
                continue
            docs, fate = NS.run(desk, a.id, _ST.NST_START_T, since[a.id], lambda i, t, old=old: i in old or t >= late)
            if gone := set(live) - {d["_id"] for d in docs}:
                errors[key] = f"{len(gone)} recorded trades would disappear: all are kept as they are"
                continue
            R.LAST_SIGNALS[key] = {"n_today": int(fate.get("n_today") or 0), "last_t": fate.get("last_t"),
                                   "today": bool(fate.get("today")), "taken": fate.get("taken"), "why": fate.get("why")}
            n_docs += L.persist(db, a.id, mk, docs, since[a.id], final, False)
            touched.add(a.id)
        except Exception as exc:  # noqa: BLE001 - one broken book must not stop the others
            log.exception("%s", key)
            errors[key] = str(exc)[:200]
    return n_docs, int(chains[-1].t[-1])


# ── NSE stocks, intraday ─────────────────────────────────────────────────────────────

def _panel_stale(now: datetime) -> bool:
    if not F.PANEL_FILE.exists():
        return True
    ref = F.INTRADAY / "5m" / "RELIANCE.ibar"
    if not ref.exists():
        return False
    # The store is flushed after the close; only then can the panel gain a session.
    return ref.stat().st_mtime > F.PANEL_FILE.stat().st_mtime and now.strftime("%H:%M") >= "17:30"


def run_stocks(db, now: datetime) -> dict:
    info: dict = {}
    if _panel_stale(now):
        info["panel"] = F.build_panel(now)
    live_in_session = "09:15" <= now.strftime("%H:%M") <= "17:29"
    live = F.today_bars("stocks").get("stocks") if live_in_session else None
    panel = F.Panel(live, now)
    final = F.nse_final_day(now, panel.disk_last)
    last_live = max((r[-1][0] for r in (live or {}).values() if r), default=0)
    sig = f"{panel.days[-1]}|{last_live}|{final}"
    if sig == L.signature(db, "stocks"):
        return {**info, "skipped": "no new bars", "final": final}
    if now.date() < PAPER_START:
        L.set_signature(db, "stocks", sig)
        return {**info, "waiting_for": PAPER_START.isoformat(), "bars_to": panel.days[-1]}
    n_docs, _touched, errors = _stock_pass(db, now, panel, final)
    L.set_signature(db, "stocks", sig)
    return {**info, "trades": n_docs, "final": final, "live_day": panel.live_day, "bars_to": panel.days[-1], "errors": errors}


def _stock_pass(db, now: datetime, panel, final: str, only: set | None = None,
                deadline: float | None = None) -> tuple[int, set, dict]:
    """The NSE stock books over `panel`, replayed, saved and sized: every one (the stocks pass), or only the books named
    in `only` ("ACCT|MKT"; the quick pass's books for the real-money Live Trading desk, 25 Nov 2026). Returns (trades
    written, accounts touched, errors). One body for both passes, so a book computes the same trades in either: its
    own replay start, the same stocks, the same context and the same slot rule (until 25 Nov this was run_stocks').
    `deadline` (time.time(), the quick pass only): past it, the stock books stop with TimeoutError before anything is
    saved, and the VWAP books are left for the next pass; the stocks pass has none."""
    pool_books = [(a, mk, v, _from(db, a, mk)) for a, mk, v in C.books_in("stocks")
                  if mk != "VWAP" and (only is None or f"{a.id}|{mk}" in only)]
    errors: dict = {}
    n_docs, touched = 0, set()
    if pool_books:
        yc_ctx = _yc_stock_context(pool_books, panel, now)
        _hold_picks(db, yc_ctx, panel)
        first = min(b[3] for b in pool_books).isoformat()
        collected: dict[tuple, list] = {(a.id, mk): [] for a, mk, _, _ in pool_books}
        day_index = {d: j for j, d in enumerate(panel.days)}
        for i in range(len(panel.names)):
            if deadline is not None and time.time() > deadline:
                raise TimeoutError("out of time before any stock book was saved")
            m = panel.market(i)
            if m is None or str(m.date[-1]) < first:
                continue
            cache: dict = {}
            rank = lambda t, i=i: panel.rank_on(day_index[t.date], i)  # noqa: E731
            for a, mk, v, start in pool_books:
                try:
                    if _is_yc(a):
                        tr, _ = R.run_yc(a.id, mk, m, cache, {"ctx": yc_ctx}, since_t=_yc_start(a)[0])
                    else:
                        tr, _ = R.run_yt(a.id, v, mk, m, cache)
                except Exception as exc:  # noqa: BLE001
                    errors.setdefault(f"{a.id}|{mk}", str(exc)[:200])
                    continue
                if tr:
                    to_docs = R.yc_docs if _is_yc(a) else R.docs_from
                    ov = _is_yc(a) and R.is_overnight(a.id, mk)           # AB-04 holds stocks overnight (BTST / swing)
                    collected[(a.id, mk)] += [d for d in to_docs(tr, m, a.id, mk, ov, panel.live_day, rank) if d["date"] >= start.isoformat()]
        for a, mk, v, start in pool_books:
            docs = _v2_gate(db, a, mk, _fresh_only(db, a, mk, R.take_slots(collected[(a.id, mk)], C.MONEY[mk].max_open)))
            n_docs += L.persist(db, a.id, mk, docs, start.isoformat(), final, bool(_is_yc(a) and R.is_overnight(a.id, mk)))
            touched.add(a.id)
    vw_books = {a.id: replay_from(db, a.id, "VWAP", False) for a, mk, _ in C.books_in("stocks")
                if mk == "VWAP" and (only is None or f"{a.id}|VWAP" in only)}
    if vw_books and deadline is not None and time.time() > deadline:
        errors["VWAP"] = "out of time: the VWAP books wait for the next pass"
        vw_books = {}
    days = {d for d in panel.days if d >= min(vw_books.values()).isoformat()} if vw_books else set()
    if days:
        out = vwap_run.run(panel, days)
        for setup, docs in out.items():
            acct = vwap_run.ACCOUNT[setup]
            if acct not in vw_books:
                continue
            start = vw_books[acct].isoformat()
            docs = R.take_slots([d for d in docs if d["date"] >= start], C.MONEY["VWAP"].max_open)
            n_docs += L.persist(db, acct, "VWAP", docs, start, final, False)
            touched.add(acct)
    if touched:
        L.update_accounts(db, sorted(touched))
    return n_docs, touched, errors


def _yc_stock_context(pool_books, panel, now: datetime) -> dict:
    """What the 11-channel stock books read beyond each stock's own bars: NIFTY's opening gap (NJ-01), the NSE daily
    candidates (NJ-20) and the pool's 09:25 breadth (SS-03). Built only when such a book is in the cycle."""
    needs = R.YCR.needs_of([a.id for a, _, _, _ in pool_books if _is_yc(a)])
    ctx: dict = {}
    try:
        if "nifty_gap" in needs:
            nf = F.index_market("NIFTY", YC_START_DATE - timedelta(days=10), F.today_bars("index").get("NIFTY"), now)[0]
            ctx["nifty_gap"] = R.YCR.nifty_gap(nf)
        if "nj20" in needs:
            dm = F.nse_daily_markets()
            R.YCR.attach_value(dm, F.NSE_FILE)
            ctx.update(R.YCR.contexts({"nj20"}, nsed=dm, since=(YC_START_DATE - timedelta(days=10)).isoformat(),
                                      symbols=set(panel.names)))
        if "ss03" in needs:
            ctx.update(R.YCR.contexts({"ss03"}, pool=(x for x in (panel.market(i) for i in range(len(panel.names)))
                                                      if x is not None)))      # a stock new to the list has no market yet
        if {"ze_rank930", "ze_nifty930"} & needs:               # DF-01: the pool's 09:30 momentum rank, NIFTY's side
            zpool = [x for x in (panel.market(i) for i in range(len(panel.names))) if x is not None]
            znf = F.index_market("NIFTY", YC3_START_DATE - timedelta(days=10), F.today_bars("index").get("NIFTY"), now)[0]
            ctx.update(R.YCR.contexts({"ze_rank930", "ze_nifty930"}, pool=zpool, nifty=znf))
        if "movers" in needs:                                  # DH-02: the pool's 09:20 top gainers and losers
            ctx.update(R.YCR.contexts({"movers"}, pool=(x for x in (panel.market(i) for i in range(len(panel.names)))
                                                        if x is not None)))
        if {"sj_morning", "sj_nifty"} & needs:                # Version 2 batch 2 (list J): the morning cross-section
            try:                                              # of the pool and NIFTY's minutes (sj_lib.contexts)
                import settings as _ST
                import sj_lib as SJL
                sjpool = ([x for x in (panel.market(i) for i in range(len(panel.names))) if x is not None]
                          if "sj_morning" in needs else None)
                sjnf = (F.index_market("NIFTY", _ST.YC6B_START_DATE - timedelta(days=10), F.today_bars("index").get("NIFTY"), now)[0]
                        if "sj_nifty" in needs else None)
                ctx.update(SJL.contexts(needs, pool=sjpool, nifty=sjnf))
            except Exception:  # noqa: BLE001 - a missing context only leaves its books without setups
                log.exception("list J stock context")
    except Exception:  # noqa: BLE001 - a missing context only leaves its book without setups
        log.exception("11-channel stock context")
    if "jv_picks" in needs:                                   # the ten J08 versions: each day's stocks, known at 09:20 (on its
        try:                                                  # own: a fault in another study's context must not stop them)
            import jv_strategies as JVS
            import settings as _ST
            ctx["jv_picks"] = JVS.picks((x for x in (panel.market(i) for i in range(len(panel.names))) if x is not None),
                                        since=_ST.J8V_START_DATE.isoformat())
        except Exception:  # noqa: BLE001 - a missing context only leaves its books without setups
            log.exception("J08 versions context")
    return ctx


def _hold_picks(db, ctx: dict, panel) -> None:
    """The ten J08 versions choose their stocks once a day, at 09:20, by the first candle's volume. In the evening the
    exchange's candles replace the live stream's, and a volume that moves a little would change a pick hours after its trade
    was taken: the trade would leave the book and another stock's would be written in its place. So the first pass that has
    today's 09:15 candle for most of the pool writes the morning's picks down (premium_meta "j8v_picks"), and every later
    pass of that day, the evening's final one too, trades those stocks. A day the desk never saw live is picked from its
    final candles. These books need no freshness rule (_fresh_only): their orders rest from 09:20, so a late pass can only
    write down what those orders did."""
    picks = ctx.get("jv_picks")
    if picks is None:
        return
    try:
        held = dict((db.premium_meta.find_one({"_id": "j8v_picks"}) or {}).get("days") or {})
        day, t0 = panel.live_day, panel.today_key * 86400 - 19800 + F.OPEN_S
        opened = sum(1 for s in panel.names if panel.live.get(s) and int(panel.live[s][0][0]) == t0)
        if day and day not in held and opened >= 0.8 * int(np.isfinite(panel.a["c"][:, -1, 0]).sum()) > 0:
            held[day] = {sid: list(by.get(day) or []) for sid, by in picks.items()}
            db.premium_meta.update_one({"_id": "j8v_picks"}, {"$set": {"days": dict(sorted(held.items())[-15:]),
                                                                       "at": datetime.now(timezone.utc)}}, upsert=True)
            log.info("J08 versions picked for %s from %d stocks: %s", day, opened, held[day])
        for sid, by in picks.items():
            by.update({d: list(got[sid]) for d, got in held.items() if sid in got})
            n = len(by.get(day) or []) if day else 0           # for the status page: today's stocks are the book's setups
            R.LAST_SIGNALS[f"{sid}|NSE5"] = {"n_today": n, "last_t": t0 if n else None, "today": bool(n), "taken": None,
                                             "why": None, "pool": True}
    except Exception:  # noqa: BLE001 - without the note the picks are the ones worked out just now
        log.exception("J08 versions' held picks")


# ── forex, gold, US ──────────────────────────────────────────────────────────────────

YAHOO_EVERY_S = 540      # the cycle runs every 2 minutes for Delta Exchange; Yahoo is asked at most every 9 minutes


def _run_first(db, errors: dict) -> set:
    """The bitcoin books a real-money desk copies, run and sized before anything else in the pass.

    The backend's premium_live names them in premium_meta 'live_priority' ("ACCT|BTCUSD"). They run here, right after
    the Delta candles are read and once per new bitcoin minute, so their trades reach the real-money desk seconds after
    the candle instead of at the end of a pass over every book (2 to 8 minutes on 14-15 Nov 2026). Only channel books
    (yc) on BTCUSD move; the pass then skips the ones that ran here. Returns their account ids; after any failure,
    none, so the pass runs them where it always did."""
    t0 = time.time()
    try:
        want = set((db.premium_meta.find_one({"_id": "live_priority"}) or {}).get("books") or [])
        books = [(a, mk, v, R.is_overnight(a.id, mk)) for a, mk, v in C.books_in("global")
                 if mk == "BTCUSD" and _is_yc(a) and f"{a.id}|BTCUSD" in want]
        if not books:
            return set()
        last = F.last_minute(F.DELTA_STORES["BTCUSD"])
        if last == (db.premium_meta.find_one({"_id": "sig_first"}) or {}).get("last"):
            return set()
        done: set = set()
        _run_yc_btc(db, books, errors, done)
        if done:
            L.update_accounts(db, sorted(done))
        db.premium_meta.update_one({"_id": "sig_first"}, {"$set": {"last": last, "t": time.time()}}, upsert=True)
        log.info("first: %s through the %s UTC minute, in %.1fs", ",".join(sorted(done)) or "none",
                 time.strftime("%H:%M", time.gmtime(last)) if last else "-", time.time() - t0)
        return done
    except Exception as exc:  # noqa: BLE001 - the pass then runs them in their usual place
        log.exception("first books")
        errors["first books"] = str(exc)[:200]
        return set()


def _market_books(books: list, name: str) -> list:
    """The global group's books on one Yahoo or gold market (a XAUTUSD book belongs to the gold market)."""
    return [b for b in books if (b[1] == name or C.YC_BOOK_MARKET.get(b[1]) == name)
            and b[0].source not in (getattr(C, "CCI", None), getattr(C, "G56", None), getattr(C, "TUNED", None),
                                    getattr(C, "TUNED10", None), getattr(C, "GOLDFUT", None), getattr(C, "GOLDWIN", None),
                                    getattr(C, "GOLD20", None), getattr(C, "HGG", None))]     # these run on their own


def _run_market_books(db, name: str, mine: list, errors: dict, touched: set, window: list | None = None) -> int:
    """One Yahoo or gold market, read once: every book in `mine` replayed and saved. The replay window starts
    GLOBAL_WARM_DAYS before the earliest replay start among `window` (default: `mine`). The quick pass passes the whole
    market's books as the window, so its few books warm up their indicators on exactly the window the full pass uses
    and both passes compute the same trades (15 Nov 2026; this was the body of run_global's market loop)."""
    if not mine:
        return 0
    idle = (_yg50_idle_books(db, window if window is not None else mine)   # YouTube 50 / 100 books switched off, nothing open
            | _yg100_idle_books(db, window if window is not None else mine)
            | _ygs_idle_books(db, window if window is not None else mine))   # and the gold scalping list's
    if idle:
        mine = [b for b in mine if (b[0].id, b[1]) not in idle]
        if window is not None:
            window = [b for b in window if (b[0].id, b[1]) not in idle]
        if not mine:
            return 0
    fixed_since = PAPER_START - timedelta(days=GLOBAL_WARM_DAYS)
    full = F.gold_market(fixed_since) if name == "XAUUSD" else F.global_market(name, fixed_since)
    if full is None:
        return 0
    n_docs = 0
    final = F.global_final_day(name)
    last_day = str(full.date[-1])
    live_day = last_day if last_day > final else None
    firsts = [_from(db, a, bmk) for a, bmk, _, on in (window if window is not None else mine) if not on]
    recent = F.slice_from(full, min(firsts) - timedelta(days=GLOBAL_WARM_DAYS)) if firsts else None
    ym_full, ym_recent = YM._as_mkt(full, name, name, F.yt_cost(name)), YM._as_mkt(recent, name, name, F.yt_cost(name)) if recent is not None else None
    c_full, c_recent = {}, {}
    for a, bmk, v, on in mine:
        m = full if on else recent
        if m is None:
            continue
        start = _from(db, a, bmk, on)
        try:
            if a.source == getattr(C, "PR12T", None):          # PR-12's own trades with the daily trend: saved on their own
                n_docs += _run_pr12t(db, a, bmk, ym_full, c_full, m, final, live_day)
                touched.add(a.id)
                _tick(db)
                continue
            if a.source == C.BB:
                tr, _ = R.run_bb(a.id, v, m, c_full if on else c_recent)
            elif _is_yc(a):
                tr, _ = R.run_yc(a.id, bmk, ym_full if on else ym_recent, c_full if on else c_recent, since_t=_yc_start(a)[0],
                                 risk_pct=C.MONEY[bmk].risk_pct)
            elif a.source == C.CP:
                tr, _ = R.run_cp(a.id, name, ym_full if on else ym_recent, c_full if on else c_recent,
                                 _companion(a.id, name, m))
            else:
                tr, _ = R.run_yt(a.id, v, name, ym_full if on else ym_recent, c_full if on else c_recent)
            n_docs += _save_book(db, a, bmk, tr, m, on, start, final, live_day)
            touched.add(a.id)
        except Exception as exc:  # noqa: BLE001
            log.exception("%s %s", a.id, bmk)
            errors[f"{a.id}|{bmk}"] = str(exc)[:200]
        _tick(db)
    return n_docs


def _run_first_gold(db, errors: dict) -> set:
    """The gold books a real-money desk copies, any source (crypto playlist, YouTube top 20, channel books on XAUTUSD),
    run and sized in the quick pass once per new gold minute, on the full pass's window (see _run_market_books).
    Returns their account ids; none after a failure (the full pass still runs them)."""
    t0 = time.time()
    try:
        want = set((db.premium_meta.find_one({"_id": "live_priority"}) or {}).get("books") or [])
        gold = _market_books([(a, mk, v, R.is_overnight(a.id, mk)) for a, mk, v in C.books_in("global")], "XAUUSD")
        mine = [b for b in gold if f"{b[0].id}|{b[1]}" in want]
        if not mine:
            return set()
        last = F.last_minute(F.DELTA_STORES["XAUTUSD"])
        if last == (db.premium_meta.find_one({"_id": "sig_first_gold"}) or {}).get("last"):
            return set()
        done: set = set()
        _run_market_books(db, "XAUUSD", mine, errors, done, window=gold)
        if done:
            L.update_accounts(db, sorted(done))
        db.premium_meta.update_one({"_id": "sig_first_gold"}, {"$set": {"last": last, "t": time.time()}}, upsert=True)
        log.info("first gold: %s through the %s UTC minute, in %.1fs", ",".join(sorted(done)) or "none",
                 time.strftime("%H:%M", time.gmtime(last)) if last else "-", time.time() - t0)
        return done
    except Exception as exc:  # noqa: BLE001
        log.exception("first gold books")
        errors["first gold books"] = str(exc)[:200]
        return set()


LIVE_EVERY_S = 60       # the quick work's rhythm, between full passes and inside them (16 Nov 2026)
_LIVE: dict = {"on": False, "busy": False, "t": 0.0, "errors": {}, "new": {}, "done": set()}


def _live_work(db, errors: dict, new: dict) -> set:
    """The quick work: the Delta candles, then the bitcoin and gold books a real-money desk copies, run and sized.
    The quick pass ("live") is just this. A full pass does it first and then again every LIVE_EVERY_S between its
    books (_tick), so those books never wait for a slow full pass (8 minutes on 15 Nov 2026, while the backend ran its
    weekly research), and it leaves them to this work (_quick_books). Returns the accounts it ran."""
    _LIVE["busy"], _LIVE["t"] = True, time.time()
    try:
        for _sym, _mk in (("BTCUSD", "BTCUSD"), ("XAUTUSD", "XAUUSD"), ("ETHUSD", "ETHUSD")):
            try:
                new[_mk] = new.get(_mk, 0) + F.update_delta_candles(symbol=_sym)["new"]
            except Exception as exc:  # noqa: BLE001
                errors[f"feed {_mk}"] = str(exc)[:200]
        return _run_first(db, errors) | _run_first_gold(db, errors)
    finally:
        _LIVE["busy"] = False


def _tick(db) -> None:
    """Between two books of a full pass: the quick work again once LIVE_EVERY_S has passed since it last started."""
    if not _LIVE["on"] or _LIVE["busy"] or time.time() - _LIVE["t"] < LIVE_EVERY_S:
        return
    try:
        _LIVE["done"] |= _live_work(db, _LIVE["errors"], _LIVE["new"])
    except Exception as exc:  # noqa: BLE001 - the quick work must never stop a full pass
        log.exception("quick work inside the full pass")
        _LIVE["errors"]["quick work"] = str(exc)[:200]


def _quick_books(db, errors: dict) -> set:
    """The books ("ACCT|MARKET") the quick work keeps, which a full pass then leaves to it: the books a real-money
    desk names, except after a failure in this pass (the quick work's bitcoin or gold step, or that one book), when
    the full pass runs them where it always did."""
    want = set((db.premium_meta.find_one({"_id": "live_priority"}) or {}).get("books") or [])
    btc_ok, gold_ok = "first books" not in errors, "first gold books" not in errors
    return {k for k in want if k not in errors and (btc_ok if k.endswith("|BTCUSD") else gold_ok)}


NSE_FIRST_HOURS = ("09:20", "15:40")     # IST: from the session's first finished 5-minute bar until its exits are in
NSE_BUDGET_S = 75        # the NSE step gives up (saving nothing) once the quick pass has run this long; main.py kills a
                         # quick pass at 120 s, and the Delta desks' quick work must never wait behind these books


def _run_first_nse(db, now: datetime, errors: dict, deadline: float | None = None) -> set:
    """The NSE stock books the real-money Live Trading desk copies (25 Nov 2026), run and sized in the quick pass once per
    new finished 5-minute bar, instead of only in the stocks pass (every 15 minutes in the session, and 4-5 minutes long
    on 25 Nov 2026), so a paper entry reaches that desk a minute or two after its bar. The backend's live_trading_engine
    names them in premium_meta 'live_priority_nse' ("ACCT|NSE5", "ACCT|NSE15", "VWAP-U4|VWAP"). They run through
    _stock_pass, as the stocks pass runs them, on the bars the backend holds now; the stocks pass still runs them too.
    Only in the quick pass ("live"), never between a full pass's books: a full pass already holds its own memory.
    Returns their account ids; none outside the session, with nothing new, or after a failure."""
    t0 = time.time()
    try:
        want = set((db.premium_meta.find_one({"_id": "live_priority_nse"}) or {}).get("books") or [])
        hhmm = now.strftime("%H:%M")
        if not want or now.weekday() >= 5 or not (NSE_FIRST_HOURS[0] <= hhmm <= NSE_FIRST_HOURS[1]) or now.date() < PAPER_START:
            return set()
        live = F.today_bars("stocks").get("stocks")
        if not live:
            return set()
        last_live = max((r[-1][0] for r in live.values() if r), default=0)
        if last_live == (db.premium_meta.find_one({"_id": "sig_first_nse"}) or {}).get("last"):
            return set()
        panel = F.Panel(live, now)
        final = F.nse_final_day(now, panel.disk_last)
        n, done, errs = _stock_pass(db, now, panel, final, only=want, deadline=deadline)
        for k, v in errs.items():
            errors[f"first NSE {k}"] = v
        db.premium_meta.update_one({"_id": "sig_first_nse"}, {"$set": {"last": last_live, "t": time.time(), "trades": n}},
                                   upsert=True)
        log.info("first NSE: %s through the %s IST bar, %d trades, in %.1fs", ",".join(sorted(done)) or "none",
                 datetime.fromtimestamp(last_live, timezone.utc).astimezone(now.tzinfo).strftime("%H:%M") if last_live else "-",
                 n, time.time() - t0)
        return done
    except Exception as exc:  # noqa: BLE001 - the stocks pass still runs these books where it always did
        log.exception("first NSE books")
        errors["first NSE books"] = str(exc)[:200]
        return set()


def run_live(db, now: datetime) -> dict:
    """The quick pass (15 Nov 2026): every minute between full passes, the quick work (_live_work); since 25 Nov 2026 also
    the NSE stock books the real-money Live Trading desk copies, once per new finished 5-minute bar (_run_first_nse)."""
    t0 = time.time()
    new, errors = {}, {}
    first = _live_work(db, errors, new)
    nse = _run_first_nse(db, now, errors, deadline=t0 + NSE_BUDGET_S)
    return {"new": new, "errors": errors, "first": sorted(first), **({"first_nse": sorted(nse)} if nse else {})}


def run_global(db, now: datetime) -> dict:
    new, errors = {}, {}
    first = _live_work(db, errors, new)        # Delta first, then the books a real-money desk copies: see _live_work
    _LIVE.update(on=True, errors=errors, new=new, done=set())
    try:
        return _run_global(db, now, new, errors, first)
    finally:
        _LIVE["on"] = False


def _run_global(db, now: datetime, new: dict, errors: dict, first: set) -> dict:
    yahoo_due = time.time() - float((db.premium_meta.find_one({"_id": "yahoo_at"}) or {}).get("t") or 0) >= YAHOO_EVERY_S
    for name in (F.YF if yahoo_due else ()):
        try:
            new[name] = F.update_minutes(name)["new"]
        except Exception as exc:  # noqa: BLE001 - a market that cannot be fetched just waits for the next cycle
            errors[f"feed {name}"] = str(exc)[:200]
        time.sleep(0.5)
        _tick(db)
    try:                                       # once: older bitcoin minutes for the 11-channel books' warm-up
        warm = (now.date() - YC_START_DATE).days + YC_BTC_WARM_DAYS + 1
        bf = F.backfill_delta_candles("BTCUSD", warm)
        if bf.get("new"):
            new["BTCUSD_backfill"] = bf["new"]
    except Exception as exc:  # noqa: BLE001
        errors["feed BTCUSD backfill"] = str(exc)[:200]
    try:                                       # once: older ether minutes for the 20-channel ether book's warm-up
        ef = F.backfill_delta_candles("ETHUSD", (now.date() - YC2_START_DATE).days + 12)
        if ef.get("new"):
            new["ETHUSD_backfill"] = ef["new"]
    except Exception as exc:  # noqa: BLE001
        errors["feed ETHUSD backfill"] = str(exc)[:200]
    try:
        rates = F.usdinr() if yahoo_due else None
        if rates:
            db.premium_meta.update_one({"_id": "fx"}, {"$set": {f"rates.{k}": v for k, v in rates.items()}}, upsert=True)
    except Exception as exc:  # noqa: BLE001
        errors["usdinr"] = str(exc)[:200]
    if yahoo_due:
        db.premium_meta.update_one({"_id": "yahoo_at"}, {"$set": {"t": time.time()}}, upsert=True)
    sig = "|".join(f"{n}:{F.last_minute(n)}" for n in sorted(F.YF) + sorted(F.DELTA_STORES.values())) + "|" + "|".join(F.global_final_day(n) for n in ("EURUSD", "NAS100"))
    if sig == L.signature(db, "global"):
        return {"skipped": "no new bars", "errors": errors}
    if now.date() < min(PAPER_START - timedelta(days=1), BTC_START_DATE):
        L.set_signature(db, "global", sig)
        return {"waiting_for": PAPER_START.isoformat(), "new": new, "errors": errors}
    books = [(a, mk, v, R.is_overnight(a.id, mk)) for a, mk, v in C.books_in("global")]
    n_docs, touched = 0, set()
    for name in list(F.YF) + ["XAUUSD"]:
        market = _market_books(books, name)
        quick = _quick_books(db, errors) if name == "XAUUSD" else set()     # the gold books the quick work keeps
        n_docs += _run_market_books(db, name, [b for b in market if f"{b[0].id}|{b[1]}" not in quick], errors, touched,
                                    window=market)
    # bitcoin (Delta Exchange BTCUSD): the Crypto-playlist books, all intraday, trading from BTC_START_T
    btc_books = [b for b in books if b[1] == "BTCUSD" and not _is_yc(b[0])
                 and b[0].source not in (getattr(C, "HV", None), getattr(C, "HV5", None), getattr(C, "TH4", None),
                                         getattr(C, "TH4V", None), getattr(C, "TTT", None), getattr(C, "BYT", None),
                                         getattr(C, "BYM", None),
                                         getattr(C, "TRL", None),
                                         getattr(C, "BTG", None), getattr(C, "YV", None),
                                         getattr(C, "BTF", None), getattr(C, "BT25", None), getattr(C, "BT27", None), getattr(C, "BT30", None), getattr(C, "BT305", None), getattr(C, "BT40", None), getattr(C, "BT425", None), getattr(C, "B45", None))]      # YV, BTF, BT25 and the sets after it: their own jobs, in btc200 and btc_fut20, 25, 27, 30, 305, 40, 425
    if btc_books:
        firsts = [_btc_replay_from(db, a.id) for a, _, _, _ in btc_books]
        bm = F.btc_market(min(firsts) - timedelta(days=GLOBAL_WARM_DAYS))
        if bm is not None:
            final = F.btc_final_day()
            last_day = str(bm.date[-1])
            live_day = last_day if last_day > final else None
            cache: dict = {}
            for a, _, v, _ in btc_books:
                start, t_start = _btc_replay_from(db, a.id), _btc_start(a.id)
                try:
                    if a.source == C.SH:
                        tr, _ = R.run_sh(a.id, bm, cache, since_t=t_start)
                    else:
                        tr, _ = R.run_cp(a.id, "BTCUSD", bm, cache, since_t=t_start)
                    docs = [d for d in R.docs_from(tr, bm, a.id, "BTCUSD", False, live_day)
                            if d["date"] >= start.isoformat() and d["entry_t"] >= t_start]
                    n_docs += L.persist(db, a.id, "BTCUSD", docs, start.isoformat(), final, False)
                    touched.add(a.id)
                except Exception as exc:  # noqa: BLE001
                    log.exception("%s BTCUSD", a.id)
                    errors[f"{a.id}|BTCUSD"] = str(exc)[:200]
                _tick(db)
    quick = _quick_books(db, errors)                  # the bitcoin channel books the quick work keeps: left to it
    yc_btc = [b for b in books if b[1] == "BTCUSD" and _is_yc(b[0]) and b[0].id not in first
              and f"{b[0].id}|BTCUSD" not in quick]
    if yc_btc:
        n_docs += _run_yc_btc(db, yc_btc, errors, touched)
    yc_eth = [b for b in books if b[1] == "ETHUSD" and _is_yc(b[0])]
    if yc_eth:
        n_docs += _run_yc_eth(db, yc_eth, errors, touched)
    hv = [b for b in books if b[0].source in (getattr(C, "HV", None), getattr(C, "HV5", None), getattr(C, "TH4", None))]
    if hv:
        n_docs += _run_hv(db, hv, errors, touched)
    th4v = [b for b in books if b[0].source == getattr(C, "TH4V", "none")]
    if th4v:
        n_docs += _run_th4v(db, th4v, errors, touched)
    cci = [b for b in books if b[0].source == getattr(C, "CCI", None)]
    if cci:
        n_docs += _run_cci(db, cci, errors, touched)
    g56 = [b for b in books if b[0].source == getattr(C, "G56", None)]
    if g56:
        n_docs += _run_g56(db, g56, errors, touched)
    tuned = [b for b in books if b[0].source in (getattr(C, "TUNED", None), getattr(C, "TUNED10", None))]
    if tuned:
        n_docs += _run_tuned(db, tuned, errors, touched)
    goldfut = [b for b in books if b[0].source in (getattr(C, "GOLDFUT", None), getattr(C, "GOLDWIN", None))]
    if goldfut:
        n_docs += _run_goldfut(db, goldfut, errors, touched)
    gold20 = [b for b in books if b[0].source == getattr(C, "GOLD20", None)]
    if gold20:
        n_docs += _run_gold20(db, gold20, errors, touched)
    hgg = [b for b in books if b[0].source == getattr(C, "HGG", None)]
    if hgg:
        more = getattr(C, "HGG_MORE", ())             # accounts 11 to 20: a state of their own, so neither ten can stop the other
        r2405 = getattr(C, "HGG_R2405", ())           # accounts 21 to 40, the twenty of round 2,405: likewise
        r2550 = getattr(C, "HGG_R2550", ())           # accounts 41 to 60, the twenty of round 2,550: likewise
        r3450 = getattr(C, "HGG_R3450", ())           # accounts 61 to 80, the twenty of round 3,450: likewise
        r3550 = getattr(C, "HGG_R3550", ())           # accounts 81 to 100, the twenty of round 3,550: likewise
        n_docs += _run_hgg(db, [b for b in hgg if b[0].id not in (*more, *r2405, *r2550, *r3450, *r3550)], errors, touched)
        n_docs += _run_hgg(db, [b for b in hgg if b[0].id in more], errors, touched, "high_grade_gold_more")
        n_docs += _run_hgg(db, [b for b in hgg if b[0].id in r2405], errors, touched, "high_grade_gold_r2405")
        n_docs += _run_hgg(db, [b for b in hgg if b[0].id in r2550], errors, touched, "high_grade_gold_r2550")
        n_docs += _run_hgg(db, [b for b in hgg if b[0].id in r3450], errors, touched, "high_grade_gold_r3450")
        n_docs += _run_hgg(db, [b for b in hgg if b[0].id in r3550], errors, touched, "high_grade_gold_r3550")
    ttt = [b for b in books if b[0].source == getattr(C, "TTT", None)]
    if ttt:
        n_docs += _run_ttt(db, ttt, errors, touched)
    byt = [b for b in books if b[0].source == getattr(C, "BYT", None)]
    if byt:
        n_docs += _run_byt(db, byt, errors, touched)
    bym = [b for b in books if b[0].source == getattr(C, "BYM", None)]
    if bym:
        n_docs += _run_bym(db, bym, errors, touched)
    trl = [b for b in books if b[0].source == getattr(C, "TRL", None)]
    if trl:
        n_docs += _run_trl(db, trl, errors, touched)
    btg = [b for b in books if b[0].source == getattr(C, "BTG", None)]
    if btg:
        n_docs += _run_btg(db, btg, errors, touched)
    if touched:
        L.update_accounts(db, sorted(touched))
    L.set_signature(db, "global", sig)
    return {"trades": n_docs, "new": new, "errors": errors, "first": sorted(first | _LIVE["done"])}


def _run_btg(db, books, errors: dict, touched: set) -> int:
    """The BTC Top Grades accounts on Delta's BTCUSD (btc_top_grades.py, 26 Dec 2026), flat until settings.BTG_START_T. All twenty go on from one kept
    state (premium_meta "btc_top_grades"): the trades are written first and the state last, so a pass that breaks off is simply done again. A trade
    seen later than YC2_LATE_S is not taken. Its own function, so a fault here stops no other book."""
    import json
    t0, n_docs = time.time(), 0
    try:
        import settings as _ST
        if t0 < _ST.BTG_START_T + 60:                 # flat until its start
            return 0
        import btc_top_grades as BG
        import hist_versions as HV
        market = BG.open_market(F, HV.read_funding(_ST.DATA))             # _run_hv keeps bitcoin's funding up to date
        kept = db.premium_meta.find_one({"_id": BG.STATE_ID})
        if kept is None and db.premium_trades.find_one({"acct": {"$in": [b[0].id for b in books]}}, {"_id": 1}):
            raise RuntimeError("trades are recorded but the kept state is gone: nothing is changed")
        state = json.loads(kept["state"]) if kept else BG.new_state(_ST.BTG_START_T // 60)
        if not BG.advance(state, market, late=int(t0 - YC2_LATE_S.get("global", 1200)) // 60):
            return 0                                  # no new minute
        rates = (db.premium_meta.find_one({"_id": "fx"}) or {}).get("rates") or {}
        final, start = F.btc_final_day(), datetime.fromtimestamp(_ST.BTG_START_T, timezone.utc).date().isoformat()
        fallback = rates[max(rates)] if rates else 94.0                   # as the ledger's own
        for a, mk, _v, _on in books:
            docs = BG.documents(state, market, a.id, C.ACCOUNT_CAPITAL.get(a.id, _ST.CAPITAL), lambda day: L._rate(rates, day, fallback))
            R.LAST_SIGNALS[f"{a.id}|{mk}"] = BG.signal(state, a.id)
            n_docs += L.persist(db, a.id, mk, docs, start, final, True)
            touched.add(a.id)
            _tick(db)
        db.premium_meta.replace_one({"_id": BG.STATE_ID}, {"_id": BG.STATE_ID, "state": json.dumps(state), "at": state["at"] * 60}, upsert=True)
    except Exception as exc:  # noqa: BLE001 - never stops the rest of the pass
        log.exception("btc_top_grades")
        errors["btc_top_grades"] = str(exc)[:200]
    log.info("btc top grades: %s books in %.1fs", len(books), time.time() - t0)
    return n_docs


def _run_yc_btc(db, books, errors: dict, touched: set) -> int:
    """The 11-channel bitcoin books: Delta BTCUSD from YC_BTC_WARM_DAYS before their start (4-hour EMA 200s), flat at
    YC_START_T; NJ-33 also reads Delta ETHUSD over the same days."""
    bm = F.btc_market(YC_START_DATE - timedelta(days=YC_BTC_WARM_DAYS))
    if bm is None:
        return 0
    final = F.btc_final_day()
    last_day = str(bm.date[-1])
    live_day = last_day if last_day > final else None
    eth = None
    if any("ETHUSD" in R.YCS.STRATEGIES[a.id].needs for a, *_ in books):
        try:
            eth = F.eth_market(date.fromisoformat(str(bm.date[0])))
        except Exception as exc:  # noqa: BLE001
            errors["feed ETHUSD"] = str(exc)[:200]
    k0 = min(int(np.searchsorted(bm.t, YC_START_T, "left")), len(bm.t) - 1)
    box = float(max(1.0, round(float(bm.c[k0]) * 0.01)))      # TH-04: 1% of the first close of its window, then fixed
    cache: dict = {}
    n_docs = 0
    for a, _, _v, on in books:
        start = _yc_from(db, a.id, "BTCUSD", on, _yc_start(a)[1])
        try:
            st = R.YCS.STRATEGIES[a.id]
            tr, _ = R.run_yc(a.id, "BTCUSD", bm, cache, {"box": box} if "box" in st.needs else {},
                             eth if "ETHUSD" in st.needs else None, since_t=_yc_start(a)[0], risk_pct=C.MONEY["BTCUSD"].risk_pct)
            n_docs += _save_book(db, a, "BTCUSD", tr, bm, on, start, final, live_day)
            touched.add(a.id)
        except Exception as exc:  # noqa: BLE001
            log.exception("%s BTCUSD", a.id)
            errors[f"{a.id}|BTCUSD"] = str(exc)[:200]
        _tick(db)
    return n_docs


def _run_yc_eth(db, books, errors: dict, touched: set) -> int:
    """The 20-channel ether book (DR-04): Delta ETHUSD minutes from 12 days before its start, flat at YC2_START_T."""
    try:
        em = F.eth_market(YC2_START_DATE - timedelta(days=12))
    except Exception as exc:  # noqa: BLE001
        errors["feed ETHUSD"] = str(exc)[:200]
        return 0
    if em is None:
        return 0
    final = F.btc_final_day()
    last_day = str(em.date[-1])
    live_day = last_day if last_day > final else None
    cache: dict = {}
    n_docs = 0
    for a, _, _v, on in books:
        start = _yc_from(db, a.id, "ETHUSD", on, _yc_start(a)[1])
        try:
            tr, _ = R.run_yc(a.id, "ETHUSD", em, cache, {}, None, since_t=_yc_start(a)[0], risk_pct=C.MONEY["ETHUSD"].risk_pct)
            n_docs += _save_book(db, a, "ETHUSD", tr, em, on, start, final, live_day)
            touched.add(a.id)
        except Exception as exc:  # noqa: BLE001
            log.exception("%s ETHUSD", a.id)
            errors[f"{a.id}|ETHUSD"] = str(exc)[:200]
        _tick(db)
    return n_docs


def _run_hv(db, books, errors: dict, touched: set) -> int:
    """The history test's top 10 versions (hist_versions.py, 20 Dec 2026): each one's ORIGINAL bitcoin book replayed
    exactly as _run_yc_btc replays it (the same minutes, warm-up, parameters and start), then the version's entry
    filters and exit change on those paper trades, each kept trade priced as the backtest's copy of it. Flat until
    settings.HV_START_T (the BX-02 top 5, catalog.HV5: settings.HV5_START_T; TH-04 in low volatility, catalog.TH4:
    settings.TH4_START_T, over TH-04 re-set every quarter as its backtest ran it: hist_versions.run_reset, which resumes
    from premium_books.reset); a trade this desk has not recorded yet is taken only on fresh minutes, as the channel
    books' (_fresh_only)."""
    try:
        import hist_versions as HV
        import settings as _ST
        from settings import DATA
    except Exception as exc:  # noqa: BLE001 - never stops the rest of the pass
        log.exception("hist_top10")
        errors["hist_top10"] = str(exc)[:200]
        return 0
    try:
        HV.update_funding(DATA)
    except Exception as exc:  # noqa: BLE001 - the funding filter reads what the store has (a missing hour reads as the one before)
        errors["feed BTCUSD funding"] = str(exc)[:200]
    fund = HV.read_funding(DATA)
    bm = F.btc_market(YC_START_DATE - timedelta(days=YC_BTC_WARM_DAYS))
    if bm is None:
        return 0
    final = F.btc_final_day()
    last_day = str(bm.date[-1])
    live_day = last_day if last_day > final else None
    k0 = min(int(np.searchsorted(bm.t, YC_START_T, "left")), len(bm.t) - 1)
    box = float(max(1.0, round(float(bm.c[k0]) * 0.01)))      # as _run_yc_btc (TH-04's box; unused by these three books)
    cache: dict = {}
    orig: dict = {}
    n_docs = 0
    late = time.time() - YC2_LATE_S.get("global", 1200)
    for a, _, _v, _on in books:
        v = HV.BY_ID[a.id]
        key = f"{a.id}|BTCUSD"
        HV_START_T = getattr(_ST, "HV5_START_T") if a.source == getattr(C, "HV5", None) else _ST.HV_START_T
        if a.source == getattr(C, "TH4", None):
            HV_START_T = _ST.TH4_START_T
        start = datetime.fromtimestamp(HV_START_T, timezone.utc).date()
        try:
            state = nxt = None
            if v.book in HV.RESET_FROM:         # its original is re-set every quarter, as the backtest ran it
                state = (db.premium_books.find_one({"_id": key}, {"reset": 1}) or {}).get("reset")
                docs, fate, nxt = HV.run_reset(
                    v, F.btc_market,
                    lambda m, bx, s: R.YCR.run(v.book, "BTCUSD", m, {}, {"box": bx}, None, s, C.MONEY["BTCUSD"].risk_pct)[0],
                    lambda tr, m: R.yc_docs(tr, m, a.id, "BTCUSD", True, live_day), fund, HV_START_T, state, final)
            else:
                if v.book not in orig:          # the study's own run, as runner.run_yc calls it (without its status note,
                    oa = C.BY_ID[v.book]        # which would count the original's setups twice)
                    st = R.YCS.STRATEGIES[v.book]
                    orig[v.book] = R.YCR.run(v.book, "BTCUSD", bm, cache, {"box": box} if "box" in st.needs else {}, None,
                                             _yc_start(oa)[0], C.MONEY["BTCUSD"].risk_pct)[0]
                tr, fate = HV.run(v, orig[v.book], bm, fund, since_t=HV_START_T)
                docs = R.yc_docs(tr, bm, a.id, "BTCUSD", True, live_day)
            R.LAST_SIGNALS[key] = {"n_today": int(fate.get("n_today") or 0), "last_t": fate.get("last_t"),
                                   "today": bool(fate.get("today")), "taken": fate.get("taken"), "why": fate.get("why")}
            docs = [d for d in docs if d["date"] >= start.isoformat() and d["entry_t"] >= HV_START_T]
            known = {d["_id"] for d in db.premium_trades.find({"book": key}, {"_id": 1})}
            docs = [d for d in docs if d["_id"] in known or d["entry_t"] >= late]
            n_docs += L.persist(db, a.id, "BTCUSD", docs, start.isoformat(), final, True)
            if nxt and nxt != state:            # the old quarter is done with: later passes begin at the next one
                db.premium_books.update_one({"_id": key}, {"$set": {"reset": nxt}}, upsert=True)
            touched.add(a.id)
        except Exception as exc:  # noqa: BLE001
            log.exception("%s BTCUSD", a.id)
            errors[key] = str(exc)[:200]
        _tick(db)
    return n_docs


def _run_cci(db, books, errors: dict, touched: set) -> int:
    """SF0451's gold versions (cci_versions.py, 22 Dec 2026): each one's own CCI signals replayed over every stored Delta
    XAUTUSD minute, weekends included, its entry filters, and each kept trade priced as the backtest's copy of it. Flat until
    settings.CCI_START_T (the eight added on 24 Dec, catalog.CCI2_IDS: settings.CCI2_START_T); a trade this desk has not
    recorded yet is taken only on fresh minutes, as the channel books' (_fresh_only)."""
    try:
        import cci_versions as CV
        import settings as _ST
        m = CV.market(F._read_cols, F.DELTA_STORES["XAUTUSD"])
    except Exception as exc:  # noqa: BLE001 - never stops the rest of the pass
        log.exception("sf0451_versions")
        errors["sf0451_versions"] = str(exc)[:200]
        return 0
    if m is None:
        return 0
    try:
        CV.update_funding(_ST.DATA)
    except Exception as exc:  # noqa: BLE001 - funding then reads what the store has, or Delta's usual rate
        errors["feed XAUTUSD funding"] = str(exc)[:200]
    fund = CV.read_funding(_ST.DATA)
    final = F.btc_final_day()                       # its days are UTC dates, as bitcoin's
    late = time.time() - YC2_LATE_S.get("global", 1200)
    papers: dict = {}
    n_docs = 0
    for a, mk, _v, _on in books:
        key = f"{a.id}|{mk}"
        try:
            v = CV.BY_ID[a.id]
            since = _ST.CCI2_START_T if a.id in getattr(C, "CCI2_IDS", ()) else _ST.CCI_START_T
            start = datetime.fromtimestamp(since, timezone.utc).date().isoformat()
            if v.signal not in papers:              # several versions share a signal
                papers[v.signal] = CV.paper_trades(v.signal, m)
            tr, fate = CV.run(v, papers[v.signal], m, fund, since)
            R.LAST_SIGNALS[key] = {"n_today": int(fate.get("n_today") or 0), "last_t": fate.get("last_t"),
                                   "today": bool(fate.get("today")), "taken": fate.get("taken"), "why": fate.get("why")}
            known = {d["_id"] for d in db.premium_trades.find({"book": key}, {"_id": 1})}
            docs = [d for d in CV.docs(v, tr, m) if d["_id"] in known or d["entry_t"] >= late]
            n_docs += L.persist(db, a.id, mk, docs, start, final, True)
            touched.add(a.id)
        except Exception as exc:  # noqa: BLE001
            log.exception("%s", key)
            errors[key] = str(exc)[:200]
        _tick(db)
    return n_docs


def _run_g56(db, books, errors: dict, touched: set) -> int:
    """The gold studies' originals, versions and groups (gold_versions.py, 24 Dec 2026). After every other gold book of the pass:
    a strategy with its own book here is read from the trades that book has just recorded. Flat until settings.G56_START_T (the four
    4-hour ones added on 25 Dec, catalog.G56B_IDS: settings.G56B_START_T); a trade this desk has not recorded yet is taken only on
    fresh minutes. Its own function, so a fault here stops no other book."""
    try:
        import cci_versions as CV
        import gold_versions as GV
        import settings as _ST
        m = CV.market(F._read_cols, F.DELTA_STORES["XAUTUSD"])
        if m is None:
            return 0
        CV.update_funding(_ST.DATA) if not any(a.source == getattr(C, "CCI", None) for a in C.ACCOUNTS) else None
        fund = CV.read_funding(_ST.DATA)
        B = {tf: GV.bars(m, tf) for tf in GV.TF_S}
        sig = GV.signals(m, B, Path(_ST.DATA) / "gold56" / "signals.json")
        papers = {s: GV.factory_trades(s, sig[s], m, B[GV.TF_OF[s]]) for s in sig}
        for s in GV.MEMBERS:
            if s not in papers:
                key = next(f"{s}|{mk}" for mk, _v in C.BY_ID[s].books if mk in ("XAUUSD", "XAUTUSD"))
                papers[s] = GV.desk_trades(s, list(db.premium_trades.find({"book": key, "entry_t": {"$gte": _ST.G56_START_T - 7 * 86400}})))
    except Exception as exc:  # noqa: BLE001 - never stops the rest of the pass
        log.exception("gold56_versions")
        errors["gold56_versions"] = str(exc)[:200]
        return 0
    final = F.btc_final_day()                       # its days are UTC dates, as bitcoin's
    late = time.time() - YC2_LATE_S.get("global", 1200)
    n_docs = 0
    for a, mk, _v, _on in books:
        key = f"{a.id}|{mk}"
        try:
            b = GV.BY_ID[a.id]
            since = _ST.G56B_START_T if a.id in getattr(C, "G56B_IDS", ()) else _ST.G56_START_T
            since = _ST.G56C_START_T if a.id in getattr(C, "G56C_IDS", ()) else since          # the originals added on 1 Jan 2027
            start = datetime.fromtimestamp(since, timezone.utc).date().isoformat()
            tr, fate = GV.run(b, papers, m, fund, since)
            R.LAST_SIGNALS[key] = {"n_today": int(fate.get("n_today") or 0), "last_t": fate.get("last_t"),
                                   "today": bool(fate.get("today")), "taken": fate.get("taken"), "why": fate.get("why")}
            known = {d["_id"] for d in db.premium_trades.find({"book": key}, {"_id": 1})}
            docs = [d for d in GV.docs(b, tr, m) if d["_id"] in known or d["entry_t"] >= late]
            n_docs += L.persist(db, a.id, mk, docs, start, final, True)
            touched.add(a.id)
        except Exception as exc:  # noqa: BLE001
            log.exception("%s", key)
            errors[key] = str(exc)[:200]
        _tick(db)
    return n_docs


def _run_tuned(db, books, errors: dict, touched: set) -> int:
    """The 20 best gold strategies with their own numbers changed, 400 versions, and the 50 best of them again at 10x (gold_tuned.py, 24 Dec
    2026): each signal's paper trades brought up to the last minute, then every version's copies of them. Flat until settings.TUNED_START_T
    (TUNED10_START_T); a trade this desk has not recorded yet is taken only on fresh minutes. Its own function, so a fault here stops no
    other book."""
    t0 = time.time()
    try:
        import cci_versions as CV
        import gold_tuned as GT
        import settings as _ST
        m = CV.market(F._read_cols, F.DELTA_STORES["XAUTUSD"])
        if m is None:
            return 0
        fund = CV.read_funding(_ST.DATA)            # _run_cci has just brought it up to date
        desk = GT.open_pass(m, fund, F, Path(_ST.DATA) / "gold_tuned" / "state.json", _ST.TUNED_START_T, C.MONEY["XAUTUSD"].risk_pct)
        have: dict = {}
        for d in db.premium_trades.find({"acct": {"$in": [b[0].id for b in books]}}, {"book": 1, "sealed": 1}):
            have.setdefault(d["book"], {})[d["_id"]] = bool(d.get("sealed"))
    except Exception as exc:  # noqa: BLE001 - never stops the rest of the pass
        log.exception("gold_tuned_versions")
        errors["gold_tuned_versions"] = str(exc)[:200]
        return 0
    t1 = time.time()
    final = F.btc_final_day()                       # its days are UTC dates, as bitcoin's
    late = time.time() - YC2_LATE_S.get("global", 1200)
    day = lambda t: datetime.fromtimestamp(t, timezone.utc).date().isoformat()        # noqa: E731
    at1, at10 = (desk, GT.BY_ID, day(_ST.TUNED_START_T)), (desk.since(_ST.TUNED10_START_T), GT.TENX, day(_ST.TUNED10_START_T))
    n_docs = 0
    for a, mk, _v, _on in books:
        key = f"{a.id}|{mk}"
        run, ids, start = at10 if a.source == getattr(C, "TUNED10", None) else at1
        try:
            mine = have.get(key, {})
            docs, fate = run.run(ids[a.id], mine, late)
            R.LAST_SIGNALS[key] = {"n_today": int(fate.get("n_today") or 0), "last_t": fate.get("last_t"),
                                   "today": bool(fate.get("today")), "taken": fate.get("taken"), "why": fate.get("why")}
            if docs or not all(mine.values()):      # nothing to write or to replace: the book's trades stay as they are
                n_docs += L.persist(db, a.id, mk, docs, start, final, True)
            touched.add(a.id)
        except Exception as exc:  # noqa: BLE001
            log.exception("%s", key)
            errors[key] = str(exc)[:200]
        _tick(db)
    log.info("tuned gold: %s of %s signals worked out in %.1fs, %s books in %.1fs", len(desk.sig.ran), len(desk.sig.use), t1 - t0, len(books),
             time.time() - t1)
    return n_docs


def _run_goldfut(db, books, errors: dict, touched: set) -> int:
    """The gold futures strategies from YouTube at 10x, 90 accounts (gold_futures.py, 25 Dec 2026): each replayed on Delta XAUTUSD from its
    first gold day on. Flat until settings.GOLDFUT_START_T; a trade this desk has not recorded yet is taken only on fresh minutes. Its own
    function, so a fault here stops no other book."""
    t0 = time.time()
    try:
        import cci_versions as CV
        import gold_futures as GF
        import settings as _ST
        desk = GF.open_pass(F, CV.read_funding(_ST.DATA), Path(_ST.DATA) / "gold_futures" / "silver.json", _ST.GOLDFUT_START_T)
        if desk is None:
            return 0
        have: dict = {}
        for d in db.premium_trades.find({"acct": {"$in": [b[0].id for b in books]}}, {"book": 1, "sealed": 1}):
            have.setdefault(d["book"], {})[d["_id"]] = bool(d.get("sealed"))
    except Exception as exc:  # noqa: BLE001 - never stops the rest of the pass
        log.exception("gold_futures_10x")
        errors["gold_futures_10x"] = str(exc)[:200]
        return 0
    final = F.btc_final_day()                       # its days are UTC dates, as bitcoin's
    late = time.time() - YC2_LATE_S.get("global", 1200)
    start = datetime.fromtimestamp(_ST.GOLDFUT_START_T, timezone.utc).date().isoformat()
    n_docs = 0
    for a, mk, _v, _on in books:
        key = f"{a.id}|{mk}"
        try:
            mine = have.get(key, {})
            docs, fate = desk.run(GF.BY_ID[a.id], mine, late)
            R.LAST_SIGNALS[key] = {"n_today": int(fate.get("n_today") or 0), "last_t": fate.get("last_t"),
                                   "today": bool(fate.get("today")), "taken": fate.get("taken"), "why": fate.get("why")}
            if docs or not all(mine.values()):      # nothing to write or to replace: the book's trades stay as they are
                n_docs += L.persist(db, a.id, mk, docs, start, final, True)
            touched.add(a.id)
        except Exception as exc:  # noqa: BLE001
            log.exception("%s", key)
            errors[key] = str(exc)[:200]
        _tick(db)
    log.info("gold futures: %s books in %.1fs", len(books), time.time() - t0)
    return n_docs


def _run_gold20(db, books, errors: dict, touched: set) -> int:
    """The twenty gold strategies that made the most at 10x from 25 Nov to 25 Dec 2026 (gold_top20.py, 25 Dec 2026). After every other gold book
    of the pass: ten of them are read from the trades their own books here have just recorded. Flat until settings.GOLD20_START_T; a trade this
    desk has not recorded yet is taken only on fresh minutes. Its own function, so a fault here stops no other book."""
    t0 = time.time()
    try:
        import cci_versions as CV
        import gold_top20 as GM
        import settings as _ST
        m = CV.market(F._read_cols, F.DELTA_STORES["XAUTUSD"])
        if m is None:
            return 0
        fund = CV.read_funding(_ST.DATA)            # _run_cci has just brought it up to date
        since = _ST.GOLD20_START_T
        papers = GM.papers(m, Path(_ST.DATA) / "gold56", lambda key: list(db.premium_trades.find({"book": key, "entry_t": {"$gte": since - 7 * 86400}})))
        have: dict = {}
        for d in db.premium_trades.find({"acct": {"$in": [b[0].id for b in books]}}, {"book": 1}):
            have.setdefault(d["book"], set()).add(d["_id"])
    except Exception as exc:  # noqa: BLE001 - never stops the rest of the pass
        log.exception("gold_top20")
        errors["gold_top20"] = str(exc)[:200]
        return 0
    final = F.btc_final_day()                       # its days are UTC dates, as bitcoin's
    late = time.time() - YC2_LATE_S.get("global", 1200)
    start = datetime.fromtimestamp(since, timezone.utc).date().isoformat()
    n_docs = 0
    for a, mk, _v, _on in books:
        key = f"{a.id}|{mk}"
        try:
            docs, fate = GM.run(a.id, papers, m, fund, since, have.get(key, ()), late)
            R.LAST_SIGNALS[key] = {"n_today": int(fate.get("n_today") or 0), "last_t": fate.get("last_t"),
                                   "today": bool(fate.get("today")), "taken": fate.get("taken"), "why": fate.get("why")}
            n_docs += L.persist(db, a.id, mk, docs, start, final, True)
            touched.add(a.id)
        except Exception as exc:  # noqa: BLE001
            log.exception("%s", key)
            errors[key] = str(exc)[:200]
        _tick(db)
    log.info("gold top 20: %s books in %.1fs", len(books), time.time() - t0)
    return n_docs


def _run_hgg(db, books, errors: dict, touched: set, name: str = "high_grade_gold") -> int:
    """The High Grade Gold accounts on Delta's XAUTUSD (high_grade_gold.py, 26 Dec 2026), flat until settings.HGG_START_T. All ten go on from one kept
    state (premium_meta "high_grade_gold"): the trades are written first and the state last, so a pass that breaks off is simply done again. A trade
    seen later than YC2_LATE_S is not taken. Its own function, so a fault here stops no other book. name: the module, its state and its folder;
    "high_grade_gold_more" runs accounts 11 to 20 the same way (29 Dec 2026), "high_grade_gold_r2405" accounts 21 to 40,
    "high_grade_gold_r2550" accounts 41 to 60, "high_grade_gold_r3450" accounts 61 to 80 and "high_grade_gold_r3550" accounts 81 to 100 (30-31 Dec 2026)."""
    import importlib
    import json
    if not books:
        return 0
    t0, n_docs = time.time(), 0
    try:
        import cci_versions as CV
        import settings as _ST
        HG = importlib.import_module(name)
        start_t = {"high_grade_gold": _ST.HGG_START_T, "high_grade_gold_more": _ST.HGG_MORE_START_T, "high_grade_gold_r2405": _ST.HGG_R2405_START_T,
                   "high_grade_gold_r2550": _ST.HGG_R2550_START_T, "high_grade_gold_r3450": _ST.HGG_R3450_START_T,
                   "high_grade_gold_r3550": _ST.HGG_R3550_START_T}[name]
        if t0 < start_t + 60:                         # flat until its start
            return 0
        kept = db.premium_meta.find_one({"_id": HG.STATE_ID})
        if kept is None and db.premium_trades.find_one({"acct": {"$in": [b[0].id for b in books]}}, {"_id": 1}):
            raise RuntimeError("trades are recorded but the kept state is gone: nothing is changed")
        state = json.loads(kept["state"]) if kept else HG.new_state(start_t)
        p = HG.Pass(F, Path(_ST.DATA) / name, CV.read_funding(_ST.DATA), C.MONEY["XAUTUSD"].risk_pct, t0)
        errors.update({k.replace("high_grade_gold", name) if k.startswith("high_grade_gold") else f"{name} {k}": v for k, v in p.errors.items()})
        view = HG.advance(state, p.M, p.signals, late=t0 - YC2_LATE_S.get("global", 1200))
        if view is None:                              # gold's first bar has not come yet
            return 0
        rates = (db.premium_meta.find_one({"_id": "fx"}) or {}).get("rates") or {}
        final, start = F.btc_final_day(), datetime.fromtimestamp(start_t, timezone.utc).date().isoformat()
        fallback = rates[max(rates)] if rates else 94.0                   # as the ledger's own
        for a, mk, _v, _on in books:
            docs = HG.documents(view, p.M, a.id, C.ACCOUNT_CAPITAL.get(a.id, _ST.CAPITAL), lambda day: L._rate(rates, day, fallback))
            R.LAST_SIGNALS[f"{a.id}|{mk}"] = HG.signal(view, p.M, a.id)
            n_docs += L.persist(db, a.id, mk, docs, start, final, True)
            touched.add(a.id)
            _tick(db)
        db.premium_meta.replace_one({"_id": HG.STATE_ID}, {"_id": HG.STATE_ID, "state": json.dumps(state), "at": p.M.last_t}, upsert=True)
    except Exception as exc:  # noqa: BLE001 - never stops the rest of the pass
        log.exception(name)
        errors[name] = str(exc)[:200]
    log.info("%s: %s books in %.1fs", name.replace("_", " "), len(books), time.time() - t0)
    return n_docs


def _run_ttt(db, books, errors: dict, touched: set) -> int:
    """Five slower versions of the "Triple T" strategy on Delta's BTCUSD and ETHUSD, twenty accounts, ten of them at 10x (triple_t.py, 25 Dec
    2026): each replayed from settings.TTT_START_T, flat until then; a trade this desk has not recorded yet is taken only on fresh minutes.
    Its own function, so a fault here stops no other book."""
    t0 = time.time()
    try:
        import hist_versions as HV
        import settings as _ST
        import triple_t as TT
        try:
            TT.update_funding(_ST.DATA, "ETHUSD", F.DELTA_API, F.UA)
        except Exception as exc:  # noqa: BLE001 - an hour that is missing counts at the usual rate until it is here
            errors["feed ETHUSD funding"] = str(exc)[:200]
        funds = {"BTCUSD": HV.read_funding(_ST.DATA), "ETHUSD": TT.read_funding(_ST.DATA, "ETHUSD")}     # _run_hv keeps bitcoin's up to date
        desk = TT.open_pass(F, funds, _ST.TTT_START_T)
        have: dict = {}
        for d in db.premium_trades.find({"acct": {"$in": [b[0].id for b in books]}}, {"book": 1, "sealed": 1}):
            have.setdefault(d["book"], {})[d["_id"]] = bool(d.get("sealed"))
    except Exception as exc:  # noqa: BLE001 - never stops the rest of the pass
        log.exception("triple_t")
        errors["triple_t"] = str(exc)[:200]
        return 0
    final = F.btc_final_day()
    late = time.time() - YC2_LATE_S.get("global", 1200)
    start = datetime.fromtimestamp(_ST.TTT_START_T, timezone.utc).date().isoformat()
    n_docs = 0
    for a, mk, _v, _on in books:
        key = f"{a.id}|{mk}"
        try:
            mine = have.get(key, {})
            docs, fate = desk.run(a.id, mine, late)
            R.LAST_SIGNALS[key] = {"n_today": int(fate.get("n_today") or 0), "last_t": fate.get("last_t"),
                                   "today": bool(fate.get("today")), "taken": fate.get("taken"), "why": fate.get("why")}
            if docs or not all(mine.values()):      # nothing to write or to replace: the book's trades stay as they are
                n_docs += L.persist(db, a.id, mk, docs, start, final, True)
            touched.add(a.id)
        except Exception as exc:  # noqa: BLE001
            log.exception("%s", key)
            errors[key] = str(exc)[:200]
        _tick(db)
    log.info("triple t: %s books in %.1fs", len(books), time.time() - t0)
    return n_docs


def _run_byt(db, books, errors: dict, touched: set) -> int:
    """Sixty bitcoin strategies from YouTube on Delta's BTCUSD (btc_youtube.py, 25 Dec 2026), flat until settings.BYT_START_T. An account goes on from
    its recorded trades: one that is not sealed is followed from the signal kept with it, a new one is taken only on fresh minutes. Its own function,
    so a fault here stops no other book."""
    t0 = time.time()
    try:
        import btc_youtube as BY
        import hist_versions as HV
        import settings as _ST
        desk = BY.open_pass(F, HV.read_funding(_ST.DATA), _ST.DATA / "btc_youtube", _ST.BYT_START_T,
                            lambda why: errors.update({"feed Binance order flow": why}))                 # _run_hv keeps bitcoin's funding up to date
        have: dict = {}
        since = int(time.time()) - BY.MEMORY_DAYS * 86400
        for d in db.premium_trades.find({"acct": {"$in": [b[0].id for b in books]}, "$or": [{"sealed": False}, {"entry_t": {"$gte": since}}]}).sort(
                [("entry_t", 1), ("_id", 1)]):
            have.setdefault(d["acct"], []).append(d)
    except Exception as exc:  # noqa: BLE001 - never stops the rest of the pass
        log.exception("btc_youtube")
        errors["btc_youtube"] = str(exc)[:200]
        return 0
    final = F.btc_final_day()
    late = time.time() - YC2_LATE_S.get("global", 1200)
    start = datetime.fromtimestamp(_ST.BYT_START_T, timezone.utc).date().isoformat()
    n_docs = 0
    for a, mk, _v, _on in books:
        key = f"{a.id}|{mk}"
        try:
            mine = have.get(a.id, [])
            docs, fate = desk.run(BY.BY_ID[a.id], mine, late)
            R.LAST_SIGNALS[key] = {"n_today": int(fate.get("n_today") or 0), "last_t": fate.get("last_t"),
                                   "today": bool(fate.get("today")), "taken": fate.get("taken"), "why": fate.get("why")}
            if docs or not all(d.get("sealed") for d in mine):      # nothing to write or to replace: the book's trades stay as they are
                n_docs += L.persist(db, a.id, mk, docs, start, final, True)
            touched.add(a.id)
        except Exception as exc:  # noqa: BLE001
            log.exception("%s", key)
            errors[key] = str(exc)[:200]
        _tick(db)
    log.info("youtube bitcoin: %s books in %.1fs", len(books), time.time() - t0)
    return n_docs


def _run_bym(db, books, errors: dict, touched: set) -> int:
    """The other 75 bitcoin strategies from YouTube on Delta's BTCUSD, exactly as taught (btc_youtube_more.py, 1 Jan 2027), flat until settings.BYM_START_T. As
    _run_byt: an account goes on from its recorded trades, and one the desk has not recorded is taken only on fresh minutes: the last
    btc_youtube_more.LATE_S seconds before the last stored minute. Its own function, so a fault here stops no other book."""
    t0, n_docs = time.time(), 0
    try:
        import btc_youtube_more as BM
        import hist_versions as HV
        import settings as _ST
        desk = BM.open_pass(F, HV.read_funding(_ST.DATA), _ST.DATA / "btc_youtube", _ST.BYM_START_T,
                            lambda why: errors.update({"feed Binance order flow": why}))                 # the order flow is the one btc_youtube keeps
        have: dict = {}
        since = int(t0) - BM.B.MEMORY_DAYS * 86400
        for d in db.premium_trades.find({"acct": {"$in": [b[0].id for b in books]}, "$or": [{"sealed": False}, {"entry_t": {"$gte": since}}, {"exit_t": {"$gte": since}}]}).sort(
                [("entry_t", 1), ("_id", 1)]):
            have.setdefault(d["acct"], []).append(d)
        late, final = desk.now * 60 - BM.LATE_S, F.btc_final_day()
        start = datetime.fromtimestamp(_ST.BYM_START_T, timezone.utc).date().isoformat()
    except Exception as exc:  # noqa: BLE001 - never stops the rest of the pass
        log.exception("btc_youtube_more")
        errors["btc_youtube_more"] = str(exc)[:200]
        return 0
    for a, mk, _v, _on in books:
        key = f"{a.id}|{mk}"
        try:
            mine = have.get(a.id, [])
            docs, fate = desk.run(BM.BY_ID[a.id], mine, late)
            R.LAST_SIGNALS[key] = {"n_today": int(fate.get("n_today") or 0), "last_t": fate.get("last_t"),
                                   "today": bool(fate.get("today")), "taken": fate.get("taken"), "why": fate.get("why")}
            if docs or not all(d.get("sealed") for d in mine):      # nothing to write or to replace: the book's trades stay as they are
                n_docs += L.persist(db, a.id, mk, docs, start, final, True)
            touched.add(a.id)
        except Exception as exc:  # noqa: BLE001
            log.exception("%s", key)
            errors[key] = str(exc)[:200]
        _tick(db)
    log.info("youtube bitcoin, the other 75: %s books in %.1fs", len(books), time.time() - t0)
    return n_docs


def _run_trl(db, books, errors: dict, touched: set) -> int:
    """TRL-10, the hourly bitcoin sell from The Trade Room's live streams (trade_room.py, 26 Dec 2026): replayed from settings.TRL_START_T, flat until
    then; a trade this desk has not recorded yet is taken only on fresh minutes. Its own function, so a fault here stops no other book."""
    final = F.btc_final_day()
    late = time.time() - YC2_LATE_S.get("global", 1200)
    n_docs = 0
    for a, mk, _v, _on in books:
        key = f"{a.id}|{mk}"
        try:
            import hist_versions as HV
            import settings as _ST
            import trade_room as TR
            tape = TR.open_tape(F, HV.read_funding(_ST.DATA), _ST.TRL_START_T)          # _run_hv keeps bitcoin's funding up to date
            have = {d["_id"]: bool(d.get("sealed")) for d in db.premium_trades.find({"acct": a.id}, {"sealed": 1})}
            docs, fate = tape.run(_ST.TRL_START_T, have, late)
            R.LAST_SIGNALS[key] = {"n_today": int(fate.get("n_today") or 0), "last_t": fate.get("last_t"),
                                   "today": bool(fate.get("today")), "taken": fate.get("taken"), "why": fate.get("why")}
            if docs or not all(have.values()):      # nothing to write or to replace: the book's trades stay as they are
                start = datetime.fromtimestamp(_ST.TRL_START_T, timezone.utc).date().isoformat()
                n_docs += L.persist(db, a.id, mk, docs, start, final, True)
            touched.add(a.id)
        except Exception as exc:  # noqa: BLE001 - never stops the rest of the pass
            log.exception("%s", key)
            errors[key] = str(exc)[:200]
        _tick(db)
    return n_docs


def _run_th4v(db, books, errors: dict, touched: set) -> int:
    """TH-04 in low volatility, the top 20 of 500 more versions (th04_versions.py, 22 Dec 2026): each on a TH-04 of its own,
    from the run its last pass left (premium_books.reset, as TH-04-O007's), flat until settings.TH4V_START_T; a trade this
    desk has not recorded yet is taken only on fresh minutes. Its own function, so a fault here stops no other book."""
    try:
        import hist_versions as HV
        import settings as _ST
        import th04_versions as TV
        keys = {a.id: f"{a.id}|BTCUSD" for a, *_ in books}
        kept = {d["_id"]: d.get("reset") for d in db.premium_books.find({"_id": {"$in": list(keys.values())}}, {"reset": 1})}
        runs = [TV.resume(TV.BY_ID[i], kept.get(k)) for i, k in keys.items()]
        m = F.btc_market(TV.first_day(runs))
        if m is None:
            return 0
        fund = HV.read_funding(_ST.DATA)            # _run_hv has just brought it up to date
        desk = TV.Pass(m, fund, runs)
    except Exception as exc:  # noqa: BLE001 - never stops the rest of the pass
        log.exception("th04_top20")
        errors["th04_top20"] = str(exc)[:200]
        return 0
    final = F.btc_final_day()
    live_day = str(m.date[-1]) if str(m.date[-1]) > final else None
    start = datetime.fromtimestamp(_ST.TH4V_START_T, timezone.utc).date().isoformat()
    late = time.time() - YC2_LATE_S.get("global", 1200)
    n_docs = 0
    for a, *_ in books:
        key = keys[a.id]
        try:
            tr, fate, nxt = desk.run(TV.BY_ID[a.id], _ST.TH4V_START_T, kept.get(key), final)
            R.LAST_SIGNALS[key] = {"n_today": int(fate.get("n_today") or 0), "last_t": fate.get("last_t"),
                                   "today": bool(fate.get("today")), "taken": fate.get("taken"), "why": fate.get("why")}
            known = {d["_id"] for d in db.premium_trades.find({"book": key}, {"_id": 1})}
            docs = [d for d in R.yc_docs(tr, m, a.id, "BTCUSD", True, live_day) if d["_id"] in known or d["entry_t"] >= late]
            n_docs += L.persist(db, a.id, "BTCUSD", docs, start, final, True)
            if nxt and nxt != kept.get(key):        # the old run is done with: later passes begin at the next one
                db.premium_books.update_one({"_id": key}, {"$set": {"reset": nxt}}, upsert=True)
            touched.add(a.id)
        except Exception as exc:  # noqa: BLE001
            log.exception("%s BTCUSD", a.id)
            errors[key] = str(exc)[:200]
        _tick(db)
    return n_docs


def _btc_start(acct: str) -> int:
    """When a bitcoin book starts: the Crypto-playlist books at BTC_START_T, the Sniper-headshot books at SH_START_T."""
    return SH_START_T if C.BY_ID[acct].source == C.SH else BTC_START_T


def _btc_replay_from(db, acct: str) -> date:
    first = datetime.fromtimestamp(_btc_start(acct), timezone.utc).date()
    s = L.sealed_through(db, acct, "BTCUSD")
    return max(first, _next(s)) if s else first


def _companion(sid: str, market: str, m):
    """CP-24's partner market (silver for gold, GBP/USD for EUR/USD) over the same days as `m`."""
    comp = CS.STRATEGIES[sid].companion.get(market)
    if not comp:
        return None
    since = date.fromisoformat(str(m.date[0]))
    om = F.global_market(comp, since)
    return YM._as_mkt(om, comp, comp, YM.COSTS[comp]) if om is not None else None


# ── daily markets ────────────────────────────────────────────────────────────────────

def _run_high_grade(db) -> dict:
    """The High Grade Strategies (high_grade.py, 26 Dec 2026): the result of their own evening job taken over into the ledger, once per result. The job works
    in a container of its own, so this is one small file and no waiting. All ten are read before anything is written, and a result that does not know a trade
    already sealed here is refused. Its own function, so a fault here stops no other book."""
    try:
        ids = [a.id for a, _mk, _v in C.books_in("daily") if a.source == getattr(C, "HG", None)]
        if not ids:
            return {}
        import high_grade as HG
        import settings as _ST
        sig = HG.signature(_ST.DATA)
        if sig is None or sig == L.signature(db, "high_grade"):
            return {}
        res, first = HG.read(_ST.DATA), datetime.fromtimestamp(_ST.HG_START_T, timezone.utc).date().isoformat()
        docs = {i: HG.documents(res, i) for i in ids}
        for i in ids:
            sealed = {d["_id"] for d in db.premium_trades.find({"acct": i, "sealed": True}, {"_id": 1})}
            if sealed - {d["_id"] for d in docs[i]}:
                raise RuntimeError(f"{i}: trades are recorded that the evening job's result does not know: nothing is changed")
            if any(d["date"] < first for d in docs[i]):
                raise RuntimeError(f"{i}: a trade from before the start: nothing is changed")
        for i in ids:
            L.persist(db, i, HG.MARKET, docs[i], first, res["last"], True)
            R.LAST_SIGNALS[f"{i}|{HG.MARKET}"] = HG.signal(res, i)
        L.update_accounts(db, ids)
        db.premium_meta.update_one({"_id": "status"}, {"$set": {"high_grade": HG.page(res)}}, upsert=True)
        L.set_signature(db, "high_grade", sig)
        log.info("high grade: up to %s, %d trades", res["last"], sum(len(x) for x in docs.values()))
        return {}
    except Exception as exc:  # noqa: BLE001 - never stops the rest of the pass
        log.exception("high_grade")
        return {"high_grade": str(exc)[:200]}


def run_daily(db, now: datetime) -> dict:
    hg_errors = _run_high_grade(db)
    info = {"nse": F.nse_daily_update(now), "errors": hg_errors}
    since = PAPER_START - timedelta(days=DAILY_WARM_DAYS)
    idx = {"SPX500_D": F.us_daily("SPX500_D"), "NAS100_D": F.us_daily("NAS100_D"), "NIFTY_D": F.nifty_daily(since, now)}
    lasts = {k: str(v.date[-1]) if v is not None else None for k, v in idx.items()}
    sig = f"{lasts}|{info['nse'].get('last')}|btc{F.last_minute('BTCUSD') // 3600}"
    if sig == L.signature(db, "daily"):
        return {**info, "skipped": "no new sessions", "lasts": lasts}
    if now.date() < PAPER_START:
        L.set_signature(db, "daily", sig)
        return {**info, "waiting_for": PAPER_START.isoformat(), "lasts": lasts}
    books = [b for b in C.books_in("daily") if b[0].source != getattr(C, "HG", None)]          # _run_high_grade
    n_docs, errors, touched = 0, dict(hg_errors), set()
    for a, mk, v in books:
        if mk in ("NSED", "BTC_SPOT"):
            continue
        m = idx[mk]
        if m is None:
            errors[f"{a.id}|{mk}"] = "no data"
            continue
        try:
            if _is_yc(a):
                tr, _ = R.run_yc(a.id, mk, m, {}, since_t=_yc_start(a)[0])
                n_docs += _save_book(db, a, mk, tr, m, True, _yc_start(a)[1], lasts[mk], None)
                touched.add(a.id)
                continue
            tr, _ = R.run_yt(a.id, v, mk, m, {})
            n_docs += _save_book(db, a, mk, tr, m, True, PAPER_START, lasts[mk], None)
            touched.add(a.id)
        except Exception as exc:  # noqa: BLE001
            log.exception("%s %s", a.id, mk)
            errors[f"{a.id}|{mk}"] = str(exc)[:200]
    for a, mk, v in [b for b in books if b[1] == "BTC_SPOT"]:
        try:
            fng = F.fear_greed()
            bm = F.btc_market(PAPER_START - timedelta(days=2))
            docs = R.fear_greed_docs(a.id, fng, bm, PAPER_START.isoformat())
            n_docs += L.persist(db, a.id, mk, docs, PAPER_START.isoformat(), "0000-00-00", True)
            touched.add(a.id)
        except Exception as exc:  # noqa: BLE001
            log.exception("%s %s", a.id, mk)
            errors[f"{a.id}|{mk}"] = str(exc)[:200]
    pool = [(a, mk, v) for a, mk, v in books if mk == "NSED"]
    if pool:
        collected = {a.id: [] for a, _, _ in pool}
        markets = F.nse_daily_markets()
        R.YCR.attach_value(markets, F.NSE_FILE)        # the traded value per session, read by the 11-channel volume rules
        final = max(str(m.date[-1]) for m in markets) if markets else "0000-00-00"
        for m in markets:
            cache: dict = {}
            # Ties go to the more liquid stock, judged only on what was known at that entry (frozen for ever).
            rank = lambda t, m=m: -float(m.turnover20[t.entry_k])  # noqa: E731
            for a, mk, v in pool:
                try:
                    if _is_yc(a):
                        if R.YCS.STRATEGIES[a.id].kind == "basket":
                            continue
                        tr, _ = R.run_yc(a.id, mk, m, cache, since_t=_yc_start(a)[0])
                    else:
                        tr, _ = R.run_yt(a.id, v, mk, m, cache)
                except Exception as exc:  # noqa: BLE001
                    errors.setdefault(f"{a.id}|NSED", str(exc)[:200])
                    continue
                if tr:
                    to_docs, first = (R.yc_docs, _yc_start(a)[1]) if _is_yc(a) else (R.docs_from, PAPER_START)
                    collected[a.id] += [d for d in to_docs(tr, m, a.id, mk, True, None, rank) if d["date"] >= first.isoformat()]
        by_sym = {m.name: m for m in markets}
        for a, mk, v in pool:
            if not _is_yc(a) or R.YCS.STRATEGIES[a.id].kind != "basket":
                continue
            try:                                        # NJ-25: the whole pool's basket at once
                for sym, tr in R.YCR.run_basket(a.id, markets, since_t=YC_START_T).items():
                    m = by_sym[sym]
                    rank = lambda t, m=m: -float(m.turnover20[t.entry_k])  # noqa: E731
                    collected[a.id] += [d for d in R.yc_docs(tr, m, a.id, mk, True, None, rank)
                                        if d["date"] >= YC_START_DATE.isoformat()]
            except Exception as exc:  # noqa: BLE001
                log.exception("%s NSED", a.id)
                errors[f"{a.id}|NSED"] = str(exc)[:200]
        for a, mk, _ in pool:
            docs = _v2_gate(db, a, "NSED", _fresh_only(db, a, "NSED", R.take_slots(collected[a.id], C.MONEY["NSED"].max_open)))
            first = _yc_start(a)[1] if _is_yc(a) else PAPER_START
            n_docs += L.persist(db, a.id, mk, docs, first.isoformat(), final, True)
            touched.add(a.id)
    if touched:
        L.update_accounts(db, sorted(touched))
    L.set_signature(db, "daily", sig)
    return {**info, "trades": n_docs, "lasts": lasts, "errors": errors}


def _run_stocks_top(db) -> dict:
    """The Stocks Intraday Top 10 (stocks_top.py, 27 Dec 2026): the result of their own five-minute job taken over into the ledger, once per result. The job
    works in a container of its own, so this is one small file and no waiting. All ten are read before anything is written, and a result that does not know a
    trade already sealed here is refused. Its own function, so a fault here stops no other book."""
    ids = [a.id for a, _mk, _v in C.books_in("stocks_top")]
    if not ids:
        return {}
    try:
        import settings as _ST
        import stocks_top as SIT
        sig = SIT.signature(_ST.DATA)
        if sig is None or sig == L.signature(db, "stocks_top"):
            return {}
        res, first = SIT.read(_ST.DATA), datetime.fromtimestamp(_ST.SIT_START_T, timezone.utc).date().isoformat()
        docs = {i: SIT.documents(res, i) for i in ids}
        for i in ids:
            sealed = {d["_id"] for d in db.premium_trades.find({"acct": i, "sealed": True}, {"_id": 1})}
            if sealed - {d["_id"] for d in docs[i]}:
                raise RuntimeError("trades are recorded that the job's result does not know: nothing is changed")
            if any(d["date"] < first for d in docs[i]):
                raise RuntimeError("a trade from before the start: nothing is changed")
        for i in ids:
            L.persist(db, i, SIT.MARKET, docs[i], first, res["final"], False)
            R.LAST_SIGNALS[f"{i}|{SIT.MARKET}"] = SIT.signal(res, i)
        L.update_accounts(db, ids)
        db.premium_meta.update_one({"_id": "status"}, {"$set": {"stocks_top": SIT.page(res)}}, upsert=True)
        L.set_signature(db, "stocks_top", sig)
        log.info("stocks intraday top 10: %s to %s, %d trades", res["day"], res["clock"], sum(len(x) for x in docs.values()))
        return {}
    except Exception as exc:  # noqa: BLE001 - never stops the rest of the pass
        log.exception("stocks intraday top 10")
        return {f"{i}|NSE5S": str(exc)[:200] for i in ids}


def _run_ns50(db) -> dict:
    """NIFTY Scalps Top 50 (nifty_scalps50.py, 29 Dec 2026): the result of their own five-minute job taken over into the ledger, once per result. The job
    works in a container of its own, so this is one small file and no waiting. All of them are read before anything is written, and a result that does not
    know a trade already sealed here, on a day it covers, is refused. Its own function, so a fault here stops no other book."""
    ids = [a.id for a, _mk, _v in C.books_in("nifty_scalps50")]
    if not ids:
        return {}
    try:
        import nifty_scalps50 as NS
        import settings as _ST
        sig = NS.signature(_ST.DATA)
        if sig is None or sig == L.signature(db, NS.SOURCE):
            return {}
        res, first = NS.read(_ST.DATA), {i: datetime.fromtimestamp(NS.start_t(i), _ST.IST).date().isoformat() for i in ids}
        docs = {i: NS.documents(res, i) for i in ids}
        for i in ids:
            sealed = {d["_id"] for d in db.premium_trades.find({"acct": i, "sealed": True, "date": {"$in": res["days"]}}, {"_id": 1})}
            if sealed - {d["_id"] for d in docs[i]}:
                raise RuntimeError("trades are recorded that the job's result does not know: nothing is changed")
            if any(d["date"] < first[i] for d in docs[i]):
                raise RuntimeError("a trade from before the start: nothing is changed")
        for i in ids:
            L.persist(db, i, NS.MARKET, docs[i], first[i], res["final"] or "0000-00-00", False)
            R.LAST_SIGNALS[f"{i}|{NS.MARKET}"] = NS.signal(res, i)
        L.update_accounts(db, ids)
        db.premium_meta.update_one({"_id": "status"}, {"$set": {NS.SOURCE: NS.page(res)}}, upsert=True)
        L.set_signature(db, NS.SOURCE, sig)
        log.info("nifty scalps top 50: %s to %s, %d lines", res["day"], res["clock"], sum(len(x) for x in docs.values()))
        return {}
    except Exception as exc:  # noqa: BLE001 - never stops the rest of the pass
        log.exception("nifty scalps top 50")
        return {f"{i}|NIFTY_S50": str(exc)[:200] for i in ids}


def _run_rest(db) -> dict:
    """The last 14 NIFTY option strategies from YouTube videos (nifty_rest.py, 30 Dec 2026): the result of their own five-minute job taken over into the ledger, once
    per result. The job works in a container of its own, so this is one small file and no waiting. All 14 are read before anything is written, and a result that
    does not know a position held here, or a trade sealed here that was finished on a day the result covers, is refused. A finished trade is sealed at once, an open
    one is written again every time: positions may be held for days. Its own function, so a fault here stops no other book."""
    ids = [a.id for a, _mk, _v in C.books_in("nifty_rest")]
    if not ids:
        return {}
    try:
        import nifty_rest as NVR
        import settings as _ST
        sig = NVR.signature(_ST.DATA)
        if sig is None or sig == L.signature(db, NVR.GROUP):
            return {}
        res, first = NVR.read(_ST.DATA), datetime.fromtimestamp(_ST.NVR_START_T, _ST.IST).date().isoformat()
        docs = {i: NVR.documents(res, i) for i in ids}
        for i in ids:
            there = {d["_id"]: d["open"] for d in docs[i]}
            for d in db.premium_trades.find({"acct": i}, {"_id": 1, "sealed": 1, "exit_date": 1}):
                if d["sealed"] and d["exit_date"] < (res["since"] or first):
                    continue                                              # finished long ago: the job does not repeat it
                if d["_id"] not in there or (d["sealed"] and there[d["_id"]]):
                    raise RuntimeError("trades are recorded that the job's result does not know: nothing is changed")
            if any(d["entry_t"] < _ST.NVR_START_T for d in docs[i]):
                raise RuntimeError("a trade from before the start: nothing is changed")
        for i in ids:
            L.persist(db, i, NVR.MARKET[i], docs[i], first, "9999-12-31", True)
            R.LAST_SIGNALS[f"{i}|{NVR.MARKET[i]}"] = NVR.signal(res, i)
        L.update_accounts(db, ids)
        db.premium_meta.update_one({"_id": "status"}, {"$set": {NVR.GROUP: NVR.page(res)}}, upsert=True)
        L.set_signature(db, NVR.GROUP, sig)
        log.info("the last 14 nifty videos: %s to %s, %d lines", res["day"], res["clock"], sum(len(x) for x in docs.values()))
        return {}
    except Exception as exc:  # noqa: BLE001 - never stops the rest of the pass
        log.exception("the last 14 nifty videos")
        return {f"{a.id}|{mk}": str(exc)[:200] for a, mk, _v in C.books_in("nifty_rest")}


def _run_rounds(db) -> dict:
    """Rounds 1000 and 1900 of the NIFTY option search (nifty_rounds.py, 29 Dec 2026): the result of their own five-minute job taken over into the ledger, once
    per result. The job works in a container of its own, so this is one small file and no waiting. All forty are read before anything is written, and a
    result that does not know a trade already sealed here, on a day it covers, is refused. Its own function, so a fault here stops no other book."""
    ids = [a.id for a, _mk, _v in C.books_in("nifty_rounds")]
    if not ids:
        return {}
    try:
        import nifty_rounds as NR
        import settings as _ST
        sig = NR.signature(_ST.DATA)
        if sig is None or sig == L.signature(db, NR.GROUP):
            return {}
        res, first = NR.read(_ST.DATA), datetime.fromtimestamp(_ST.NR_START_T, _ST.IST).date().isoformat()
        docs = {i: NR.documents(res, i) for i in ids}
        for i in ids:
            sealed = {d["_id"] for d in db.premium_trades.find({"acct": i, "sealed": True, "date": {"$in": res["days"]}}, {"_id": 1})}
            if sealed - {d["_id"] for d in docs[i]}:
                raise RuntimeError("trades are recorded that the job's result does not know: nothing is changed")
            if any(d["date"] < first for d in docs[i]):
                raise RuntimeError("a trade from before the start: nothing is changed")
        for i in ids:
            L.persist(db, i, NR.MARKET, docs[i], first, res["final"] or "0000-00-00", False)
            R.LAST_SIGNALS[f"{i}|{NR.MARKET}"] = NR.signal(res, i)
        L.update_accounts(db, ids)
        db.premium_meta.update_one({"_id": "status"}, {"$set": {NR.GROUP: NR.page(res)}}, upsert=True)
        L.set_signature(db, NR.GROUP, sig)
        log.info("nifty rounds 1000 and 1900: %s to %s, %d lines", res["day"], res["clock"], sum(len(x) for x in docs.values()))
        return {}
    except Exception as exc:  # noqa: BLE001 - never stops the rest of the pass
        log.exception("nifty rounds 1000 and 1900")
        return {f"{i}|NIFTY_RND": str(exc)[:200] for i in ids}


def _run_tgs(db) -> dict:
    """Top Graded Strategies, NIFTY Scalping Round 50 (top_graded_scalps.py, 29 Dec 2026): the result of their own five-minute job taken over into the
    ledger, once per result. The job works in a container of its own, so this is one small file and no waiting. All twenty are read before anything is
    written, and a result that does not know a trade already sealed here, on a day it covers, is refused. Its own function, so a fault here stops no
    other book."""
    ids = [a.id for a, _mk, _v in C.books_in("top_graded_scalps")]
    if not ids:
        return {}
    try:
        import settings as _ST
        import top_graded_scalps as TG
        sig = TG.signature(_ST.DATA)
        if sig is None or sig == L.signature(db, TG.SOURCE):
            return {}
        res, first = TG.read(_ST.DATA), datetime.fromtimestamp(_ST.TGS_START_T, _ST.IST).date().isoformat()
        docs = {i: TG.documents(res, i) for i in ids}
        for i in ids:
            sealed = {d["_id"] for d in db.premium_trades.find({"acct": i, "sealed": True, "date": {"$in": res["days"]}}, {"_id": 1})}
            if sealed - {d["_id"] for d in docs[i]}:
                raise RuntimeError("trades are recorded that the job's result does not know: nothing is changed")
            if any(d["date"] < first for d in docs[i]):
                raise RuntimeError("a trade from before the start: nothing is changed")
        for i in ids:
            L.persist(db, i, TG.MARKET, docs[i], first, res["final"] or "0000-00-00", False)
            R.LAST_SIGNALS[f"{i}|{TG.MARKET}"] = TG.signal(res, i)
        L.update_accounts(db, ids)
        db.premium_meta.update_one({"_id": "status"}, {"$set": {TG.SOURCE: TG.page(res)}}, upsert=True)
        L.set_signature(db, TG.SOURCE, sig)
        log.info("top graded scalps: %s to %s, %d trades", res["day"], res["clock"], sum(len(x) for x in docs.values()))
        return {}
    except Exception as exc:  # noqa: BLE001 - never stops the rest of the pass
        log.exception("top graded scalps")
        return {f"{i}|NIFTY_TGS": str(exc)[:200] for i in ids}


def _run_ns100(db) -> dict:
    """NIFTY Scalps, round 100 (nifty_scalps100.py, 30 Dec 2026): the result of their own five-minute job taken over into the ledger, once per result. The
    job works in a container of its own, so this is one small file and no waiting. All ten are read before anything is written, and a result that does not
    know a trade already sealed here, on a day it covers, is refused. Its own function, so a fault here stops no other book."""
    ids = [a.id for a, _mk, _v in C.books_in("nifty_scalps100")]
    if not ids:
        return {}
    try:
        import nifty_scalps100 as NH
        import settings as _ST
        sig = NH.signature(_ST.DATA)
        if sig is None or sig == L.signature(db, NH.SOURCE):
            return {}
        res, first = NH.read(_ST.DATA), datetime.fromtimestamp(_ST.NS100_START_T, _ST.IST).date().isoformat()
        docs = {i: NH.documents(res, i) for i in ids}
        for i in ids:
            sealed = {d["_id"] for d in db.premium_trades.find({"acct": i, "sealed": True, "date": {"$in": res["days"]}}, {"_id": 1})}
            if sealed - {d["_id"] for d in docs[i]}:
                raise RuntimeError("trades are recorded that the job's result does not know: nothing is changed")
            if any(d["date"] < first for d in docs[i]):
                raise RuntimeError("a trade from before the start: nothing is changed")
        for i in ids:
            L.persist(db, i, NH.MARKET, docs[i], first, res["final"] or "0000-00-00", False)
            R.LAST_SIGNALS[f"{i}|{NH.MARKET}"] = NH.signal(res, i)
        L.update_accounts(db, ids)
        db.premium_meta.update_one({"_id": "status"}, {"$set": {NH.SOURCE: NH.page(res)}}, upsert=True)
        L.set_signature(db, NH.SOURCE, sig)
        log.info("nifty scalps round 100: %s to %s, %d lines", res["day"], res["clock"], sum(len(x) for x in docs.values()))
        return {}
    except Exception as exc:  # noqa: BLE001 - never stops the rest of the pass
        log.exception("nifty scalps round 100")
        return {f"{i}|NIFTY_S100": str(exc)[:200] for i in ids}


def _run_r25(db) -> dict:
    """Top Grade 20 Strategies of 2,500 Rounds, NIFTY 50 Option Buying (top_grade_2500.py, 29 Dec 2026): the result of their own five-minute job taken over into the
    ledger, once per result. The job works in a container of its own, so this is one small file and no waiting. All twenty are read before anything is
    written, and a result that does not know a trade already sealed here, on a day it covers, is refused. Its own function, so a fault here stops no
    other book."""
    ids = [a.id for a, _mk, _v in C.books_in("top_grade_2500")]
    if not ids:
        return {}
    try:
        import settings as _ST
        import top_grade_2500 as TG
        sig = TG.signature(_ST.DATA)
        if sig is None or sig == L.signature(db, TG.SOURCE):
            return {}
        res, first = TG.read(_ST.DATA), datetime.fromtimestamp(_ST.R25_START_T, _ST.IST).date().isoformat()
        docs = {i: TG.documents(res, i) for i in ids}
        for i in ids:
            sealed = {d["_id"] for d in db.premium_trades.find({"acct": i, "sealed": True, "date": {"$in": res["days"]}}, {"_id": 1})}
            if sealed - {d["_id"] for d in docs[i]}:
                raise RuntimeError("trades are recorded that the job's result does not know: nothing is changed")
            if any(d["date"] < first for d in docs[i]):
                raise RuntimeError("a trade from before the start: nothing is changed")
        for i in ids:
            L.persist(db, i, TG.MARKET, docs[i], first, res["final"] or "0000-00-00", False)
            R.LAST_SIGNALS[f"{i}|{TG.MARKET}"] = TG.signal(res, i)
        L.update_accounts(db, ids)
        db.premium_meta.update_one({"_id": "status"}, {"$set": {TG.SOURCE: TG.page(res)}}, upsert=True)
        L.set_signature(db, TG.SOURCE, sig)
        log.info("top grade 20 of 2,500 rounds: %s to %s, %d trades", res["day"], res["clock"], sum(len(x) for x in docs.values()))
        return {}
    except Exception as exc:  # noqa: BLE001 - never stops the rest of the pass
        log.exception("top grade 20 of 2,500 rounds")
        return {f"{i}|NIFTY_R25": str(exc)[:200] for i in ids}


def _run_r27(db) -> dict:
    """Top Grade 20 Strategies of 2,750 Rounds, NIFTY 50 Option Buying (top_grade_2750.py, 30 Dec 2026): the result of their own five-minute job taken over into the
    ledger, once per result. The job works in a container of its own, so this is one small file and no waiting. All twenty are read before anything is
    written, and a result that does not know a trade already sealed here, on a day it covers, is refused. Its own function, so a fault here stops no
    other book."""
    ids = [a.id for a, _mk, _v in C.books_in("top_grade_2750")]
    if not ids:
        return {}
    try:
        import settings as _ST
        import top_grade_2750 as TG
        sig = TG.signature(_ST.DATA)
        if sig is None or sig == L.signature(db, TG.SOURCE):
            return {}
        res, first = TG.read(_ST.DATA), datetime.fromtimestamp(_ST.R27_START_T, _ST.IST).date().isoformat()
        docs = {i: TG.documents(res, i) for i in ids}
        for i in ids:
            sealed = {d["_id"] for d in db.premium_trades.find({"acct": i, "sealed": True, "date": {"$in": res["days"]}}, {"_id": 1})}
            if sealed - {d["_id"] for d in docs[i]}:
                raise RuntimeError("trades are recorded that the job's result does not know: nothing is changed")
            if any(d["date"] < first for d in docs[i]):
                raise RuntimeError("a trade from before the start: nothing is changed")
        for i in ids:
            L.persist(db, i, TG.MARKET, docs[i], first, res["final"] or "0000-00-00", False)
            R.LAST_SIGNALS[f"{i}|{TG.MARKET}"] = TG.signal(res, i)
        L.update_accounts(db, ids)
        db.premium_meta.update_one({"_id": "status"}, {"$set": {TG.SOURCE: TG.page(res)}}, upsert=True)
        L.set_signature(db, TG.SOURCE, sig)
        log.info("top grade 20 of 2,750 rounds: %s to %s, %d trades", res["day"], res["clock"], sum(len(x) for x in docs.values()))
        return {}
    except Exception as exc:  # noqa: BLE001 - never stops the rest of the pass
        log.exception("top grade 20 of 2,750 rounds")
        return {f"{i}|NIFTY_R27": str(exc)[:200] for i in ids}


def _run_r28(db) -> dict:
    """Top Grade 20 Strategies of 2,850 Rounds, NIFTY 50 Option Buying (top_grade_2850.py, 30 Dec 2026): the result of their own five-minute job taken over into the
    ledger, once per result. The job works in a container of its own, so this is one small file and no waiting. All twenty are read before anything is
    written, and a result that does not know a trade already sealed here, on a day it covers, is refused. Its own function, so a fault here stops no
    other book."""
    ids = [a.id for a, _mk, _v in C.books_in("top_grade_2850")]
    if not ids:
        return {}
    try:
        import settings as _ST
        import top_grade_2850 as TG
        sig = TG.signature(_ST.DATA)
        if sig is None or sig == L.signature(db, TG.SOURCE):
            return {}
        res, first = TG.read(_ST.DATA), datetime.fromtimestamp(_ST.R28_START_T, _ST.IST).date().isoformat()
        docs = {i: TG.documents(res, i) for i in ids}
        for i in ids:
            sealed = {d["_id"] for d in db.premium_trades.find({"acct": i, "sealed": True, "date": {"$in": res["days"]}}, {"_id": 1})}
            if sealed - {d["_id"] for d in docs[i]}:
                raise RuntimeError("trades are recorded that the job's result does not know: nothing is changed")
            if any(d["date"] < first for d in docs[i]):
                raise RuntimeError("a trade from before the start: nothing is changed")
        for i in ids:
            L.persist(db, i, TG.MARKET, docs[i], first, res["final"] or "0000-00-00", False)
            R.LAST_SIGNALS[f"{i}|{TG.MARKET}"] = TG.signal(res, i)
        L.update_accounts(db, ids)
        db.premium_meta.update_one({"_id": "status"}, {"$set": {TG.SOURCE: TG.page(res)}}, upsert=True)
        L.set_signature(db, TG.SOURCE, sig)
        log.info("top grade 20 of 2,850 rounds: %s to %s, %d trades", res["day"], res["clock"], sum(len(x) for x in docs.values()))
        return {}
    except Exception as exc:  # noqa: BLE001 - never stops the rest of the pass
        log.exception("top grade 20 of 2,850 rounds")
        return {f"{i}|NIFTY_R28": str(exc)[:200] for i in ids}


def _run_r30(db) -> dict:
    """Top Grade 20 Strategies of 3,000 Rounds, NIFTY 50 Option Buying (top_grade_3000.py, 30 Dec 2026): the result of their own five-minute job taken over into the
    ledger, once per result. The job works in a container of its own, so this is one small file and no waiting. All twenty are read before anything is
    written, and a result that does not know a trade already sealed here, on a day it covers, is refused. Its own function, so a fault here stops no
    other book."""
    ids = [a.id for a, _mk, _v in C.books_in("top_grade_3000")]
    if not ids:
        return {}
    try:
        import settings as _ST
        import top_grade_3000 as TG
        sig = TG.signature(_ST.DATA)
        if sig is None or sig == L.signature(db, TG.SOURCE):
            return {}
        res, first = TG.read(_ST.DATA), datetime.fromtimestamp(_ST.R30_START_T, _ST.IST).date().isoformat()
        docs = {i: TG.documents(res, i) for i in ids}
        for i in ids:
            sealed = {d["_id"] for d in db.premium_trades.find({"acct": i, "sealed": True, "date": {"$in": res["days"]}}, {"_id": 1})}
            if sealed - {d["_id"] for d in docs[i]}:
                raise RuntimeError("trades are recorded that the job's result does not know: nothing is changed")
            if any(d["date"] < first for d in docs[i]):
                raise RuntimeError("a trade from before the start: nothing is changed")
        for i in ids:
            L.persist(db, i, TG.MARKET, docs[i], first, res["final"] or "0000-00-00", False)
            R.LAST_SIGNALS[f"{i}|{TG.MARKET}"] = TG.signal(res, i)
        L.update_accounts(db, ids)
        db.premium_meta.update_one({"_id": "status"}, {"$set": {TG.SOURCE: TG.page(res)}}, upsert=True)
        L.set_signature(db, TG.SOURCE, sig)
        log.info("top grade 20 of 3,000 rounds: %s to %s, %d trades", res["day"], res["clock"], sum(len(x) for x in docs.values()))
        return {}
    except Exception as exc:  # noqa: BLE001 - never stops the rest of the pass
        log.exception("top grade 20 of 3,000 rounds")
        return {f"{i}|NIFTY_R30": str(exc)[:200] for i in ids}


def _run_ns270(db) -> dict:
    """NIFTY Scalps, round 270 (nifty_scalps270.py, 31 Dec 2026): the result of their own five-minute job taken over into the ledger, once per result. The
    job works in a container of its own, so this is one small file and no waiting. All twenty are read before anything is written, and a result that does not
    know a trade already sealed here, on a day it covers, is refused. Its own function, so a fault here stops no other book."""
    ids = [a.id for a, _mk, _v in C.books_in("nifty_scalps270")]
    if not ids:
        return {}
    try:
        import nifty_scalps270 as NH
        import settings as _ST
        sig = NH.signature(_ST.DATA)
        if sig is None or sig == L.signature(db, NH.SOURCE):
            return {}
        res, first = NH.read(_ST.DATA), datetime.fromtimestamp(_ST.NS270_START_T, _ST.IST).date().isoformat()
        docs = {i: NH.documents(res, i) for i in ids}
        for i in ids:
            sealed = {d["_id"] for d in db.premium_trades.find({"acct": i, "sealed": True, "date": {"$in": res["days"]}}, {"_id": 1})}
            if sealed - {d["_id"] for d in docs[i]}:
                raise RuntimeError("trades are recorded that the job's result does not know: nothing is changed")
            if any(d["date"] < first for d in docs[i]):
                raise RuntimeError("a trade from before the start: nothing is changed")
        for i in ids:
            L.persist(db, i, NH.MARKET, docs[i], first, res["final"] or "0000-00-00", False)
            R.LAST_SIGNALS[f"{i}|{NH.MARKET}"] = NH.signal(res, i)
        L.update_accounts(db, ids)
        db.premium_meta.update_one({"_id": "status"}, {"$set": {NH.SOURCE: NH.page(res)}}, upsert=True)
        L.set_signature(db, NH.SOURCE, sig)
        log.info("nifty scalps round 270: %s to %s, %d lines", res["day"], res["clock"], sum(len(x) for x in docs.values()))
        return {}
    except Exception as exc:  # noqa: BLE001 - never stops the rest of the pass
        log.exception("nifty scalps round 270")
        return {f"{i}|NIFTY_S270": str(exc)[:200] for i in ids}


def _run_r40(db) -> dict:
    """Top Grade 20 Strategies of 4,000 Rounds, NIFTY 50 Option Buying (top_grade_4000.py, 30 Dec 2026): the result of their own five-minute job taken over into the
    ledger, once per result. The job works in a container of its own, so this is one small file and no waiting. All twenty are read before anything is
    written, and a result that does not know a trade already sealed here, on a day it covers, is refused. Its own function, so a fault here stops no
    other book."""
    ids = [a.id for a, _mk, _v in C.books_in("top_grade_4000")]
    if not ids:
        return {}
    try:
        import settings as _ST
        import top_grade_4000 as TG
        sig = TG.signature(_ST.DATA)
        if sig is None or sig == L.signature(db, TG.SOURCE):
            return {}
        res, first = TG.read(_ST.DATA), datetime.fromtimestamp(_ST.R40_START_T, _ST.IST).date().isoformat()
        docs = {i: TG.documents(res, i) for i in ids}
        for i in ids:
            sealed = {d["_id"] for d in db.premium_trades.find({"acct": i, "sealed": True, "date": {"$in": res["days"]}}, {"_id": 1})}
            if sealed - {d["_id"] for d in docs[i]}:
                raise RuntimeError("trades are recorded that the job's result does not know: nothing is changed")
            if any(d["date"] < first for d in docs[i]):
                raise RuntimeError("a trade from before the start: nothing is changed")
        for i in ids:
            L.persist(db, i, TG.MARKET, docs[i], first, res["final"] or "0000-00-00", False)
            R.LAST_SIGNALS[f"{i}|{TG.MARKET}"] = TG.signal(res, i)
        L.update_accounts(db, ids)
        db.premium_meta.update_one({"_id": "status"}, {"$set": {TG.SOURCE: TG.page(res)}}, upsert=True)
        L.set_signature(db, TG.SOURCE, sig)
        log.info("top grade 20 of 4,000 rounds: %s to %s, %d trades", res["day"], res["clock"], sum(len(x) for x in docs.values()))
        return {}
    except Exception as exc:  # noqa: BLE001 - never stops the rest of the pass
        log.exception("top grade 20 of 4,000 rounds")
        return {f"{i}|NIFTY_R40": str(exc)[:200] for i in ids}


def _run_r41(db) -> dict:
    """Top Grade 20 Strategies of 4,161 Rounds, NIFTY 50 Option Buying (top_grade_4161.py, 30 Dec 2026): the result of their own five-minute job taken over into the
    ledger, once per result. The job works in a container of its own, so this is one small file and no waiting. All twenty are read before anything is
    written, and a result that does not know a trade already sealed here, on a day it covers, is refused. Its own function, so a fault here stops no
    other book."""
    ids = [a.id for a, _mk, _v in C.books_in("top_grade_4161")]
    if not ids:
        return {}
    try:
        import settings as _ST
        import top_grade_4161 as TG
        sig = TG.signature(_ST.DATA)
        if sig is None or sig == L.signature(db, TG.SOURCE):
            return {}
        res, first = TG.read(_ST.DATA), datetime.fromtimestamp(_ST.R41_START_T, _ST.IST).date().isoformat()
        docs = {i: TG.documents(res, i) for i in ids}
        for i in ids:
            sealed = {d["_id"] for d in db.premium_trades.find({"acct": i, "sealed": True, "date": {"$in": res["days"]}}, {"_id": 1})}
            if sealed - {d["_id"] for d in docs[i]}:
                raise RuntimeError("trades are recorded that the job's result does not know: nothing is changed")
            if any(d["date"] < first for d in docs[i]):
                raise RuntimeError("a trade from before the start: nothing is changed")
        for i in ids:
            L.persist(db, i, TG.MARKET, docs[i], first, res["final"] or "0000-00-00", False)
            R.LAST_SIGNALS[f"{i}|{TG.MARKET}"] = TG.signal(res, i)
        L.update_accounts(db, ids)
        db.premium_meta.update_one({"_id": "status"}, {"$set": {TG.SOURCE: TG.page(res)}}, upsert=True)
        L.set_signature(db, TG.SOURCE, sig)
        log.info("top grade 20 of 4,161 rounds: %s to %s, %d trades", res["day"], res["clock"], sum(len(x) for x in docs.values()))
        return {}
    except Exception as exc:  # noqa: BLE001 - never stops the rest of the pass
        log.exception("top grade 20 of 4,161 rounds")
        return {f"{i}|NIFTY_R41": str(exc)[:200] for i in ids}


def _run_nsr(db) -> dict:
    """NIFTY Scalps, the rounds after 270 (nifty_scalps_rounds.py, 31 Dec 2026): the result of their one five-minute job taken over into the ledger, once per
    result. The job works in a container of its own, so this is one small file and no waiting. Each round is read whole before anything of it is written; a
    result that does not know a trade already sealed here, on a day it covers, is refused for that round only. Its own function, so a fault here stops no
    other book."""
    rounds: dict = {}
    for a, _mk, _v in C.books_in("nifty_scalps_rounds"):
        rounds.setdefault(a.source, []).append(a.id)
    if not rounds:
        return {}
    errors: dict = {}
    try:
        import nifty_scalps_rounds as NR
        import settings as _ST
        sig = NR.signature(_ST.DATA)
        if sig is None or sig == L.signature(db, NR.NAME):
            return {}
        res = NR.read(_ST.DATA)
        for source, ids in rounds.items():
            try:
                first = datetime.fromtimestamp(NR.START[source], _ST.IST).date().isoformat()
                docs = {i: NR.documents(res, i) for i in ids}
                for i in ids:
                    sealed = {d["_id"] for d in db.premium_trades.find({"acct": i, "sealed": True, "date": {"$in": res["days"]}}, {"_id": 1})}
                    if sealed - {d["_id"] for d in docs[i]}:
                        raise RuntimeError("trades are recorded that the job's result does not know: nothing is changed")
                    if any(d["date"] < first for d in docs[i]):
                        raise RuntimeError("a trade from before the start: nothing is changed")
                for i in ids:
                    L.persist(db, i, NR.MARKET, docs[i], first, res["final"] or "0000-00-00", False)
                    R.LAST_SIGNALS[f"{i}|{NR.MARKET}"] = NR.signal(res, i)
                L.update_accounts(db, ids)
                log.info("%s: %s to %s, %d lines", source, res["day"], res["clock"], sum(len(x) for x in docs.values()))
            except Exception as exc:  # noqa: BLE001 - one round's fault stops no other round
                log.exception("nifty scalps rounds: %s", source)
                errors.update({f"{i}|NIFTY_SR": str(exc)[:200] for i in ids})
        db.premium_meta.update_one({"_id": "status"}, {"$set": {NR.NAME: NR.page(res)}}, upsert=True)
        if not errors:
            L.set_signature(db, NR.NAME, sig)
        return errors
    except Exception as exc:  # noqa: BLE001 - never stops the rest of the pass
        log.exception("nifty scalps rounds")
        return {**{f"{i}|NIFTY_SR": str(exc)[:200] for ids in rounds.values() for i in ids}, **errors}


def _run_cupid(db, now: datetime) -> dict:
    """The five strategies on the Cupid share (cupid_share.py, 27 Dec 2026), worked out again from their start at every pass, from NSE's official days and the
    candles kept in the desk's own folder; written only when something changed. A result that does not know a trade already sealed here is refused. Its own
    function, so a fault here stops no other book."""
    ids = [a.id for a, _mk, _v in C.books_in("cupid")]
    if not ids:
        return {}
    try:
        import cupid_share as CUP
        import settings as _ST
        start = datetime.fromtimestamp(_ST.CUP_START_T, _ST.IST).date().isoformat()
        res = CUP.news(_ST.DATA, _ST.INTRADAY, start, now.astimezone(_ST.IST), F.today_bars)
        sig = CUP.signature(res)
        if sig == L.signature(db, "cupid_share"):
            return {}
        for i in ids:
            sealed = {d["_id"] for d in db.premium_trades.find({"acct": i, "sealed": True}, {"_id": 1})}
            if sealed - {d["_id"] for d in res["docs"][i]}:
                raise RuntimeError("trades are recorded that the new result does not know: nothing is changed")
            if any(d["date"] < start for d in res["docs"][i]):
                raise RuntimeError("a trade from before the start: nothing is changed")
        for i in ids:
            L.persist(db, i, CUP.MARKET, res["docs"][i], start, res["final"][i], True)
            R.LAST_SIGNALS[f"{i}|{CUP.MARKET}"] = res["signals"][i]
        L.update_accounts(db, ids)
        db.premium_meta.update_one({"_id": "status"}, {"$set": {"cupid_share": res["page"]}}, upsert=True)
        L.set_signature(db, "cupid_share", sig)
        log.info("cupid: %s, %d trades, %s", res["page"]["today"] or res["page"]["last"], sum(len(x) for x in res["docs"].values()),
                 {i: res["signals"][i]["cup"][0] for i in ids})
        return {}
    except Exception as exc:  # noqa: BLE001 - never stops the rest of the pass
        log.exception("cupid share")
        return {f"{i}|CUPID": str(exc)[:200] for i in ids}


def _run_strongest(db) -> dict:
    """The 20 strongest shares (strongest_shares.py, 27 Dec 2026): the result of their own evening job taken over into the ledger, once per result. The job works
    in a container of its own, so this is one small file and no waiting. A result that does not know a trade already sealed here is refused. Its own function,
    so a fault here stops no other book."""
    ids = [a.id for a, _mk, _v in C.books_in("strongest")]
    if not ids:
        return {}
    i = ids[0]
    try:
        import settings as _ST
        import strongest_shares as SS
        res = SS.read(_ST.DATA)
        if res is None:
            return {}
        sig = SS.signature(res)
        if sig == L.signature(db, SS.SOURCE):
            db.premium_meta.update_one({"_id": "status"}, {"$set": {f"{SS.SOURCE}.checked": res["checked"]}})
            return {}
        docs, first = SS.documents(res, i), datetime.fromtimestamp(_ST.STRONG_START_T, _ST.IST).date().isoformat()
        sealed = {d["_id"] for d in db.premium_trades.find({"acct": i, "sealed": True}, {"_id": 1})}
        if sealed - {d["_id"] for d in docs}:
            raise RuntimeError("trades are recorded that the evening job's result does not know: nothing is changed")
        if any(d["date"] < first for d in docs):
            raise RuntimeError("a trade from before the start: nothing is changed")
        L.persist(db, i, SS.MARKET, docs, first, res["day"], True)
        R.LAST_SIGNALS[f"{i}|{SS.MARKET}"] = SS.signal(res)
        L.update_accounts(db, [i])
        row = db.premium_accounts.find_one({"_id": i}, {"equity": 1})
        db.premium_meta.update_one({"_id": "status"}, {"$set": {SS.SOURCE: SS.page(res, row["equity"])}}, upsert=True)
        L.set_signature(db, SS.SOURCE, sig)
        log.info("20 strongest shares: up to %s, %d holdings, %d finished", res["day"], len(res["hold"]), len(res["done"]))
        return {}
    except Exception as exc:  # noqa: BLE001 - never stops the rest of the pass
        log.exception("20 strongest shares")
        return {f"{i}|NSE20": str(exc)[:200]}


def _run_momentum5(db) -> dict:
    """Momentum in the NIFTY 500 (momentum_nifty500.py, 1 Jan 2027): the result of its own evening job taken over into the ledger, once per result. The job works in a
    container of its own, so this is one small file and no waiting. A result that does not know a trade already sealed here is refused. Its own function, so a fault
    here stops no other book."""
    ids = [a.id for a, _mk, _v in C.books_in("momentum5")]
    if not ids:
        return {}
    try:
        import momentum_nifty500 as MN
        import settings as _ST
        res = MN.read(_ST.DATA)
        if res is None:
            return {}
        sig = MN.signature(res)
        if sig == L.signature(db, MN.SOURCE):
            db.premium_meta.update_one({"_id": "status"}, {"$set": {f"{MN.SOURCE}.checked": res["checked"]}})
            return {}
        docs, first = {i: MN.documents(res, i) for i in ids}, datetime.fromtimestamp(_ST.MOM5_START_T, _ST.IST).date().isoformat()
        sealed = {d["_id"] for d in db.premium_trades.find({"acct": {"$in": ids}, "sealed": True}, {"_id": 1})}
        if sealed - {d["_id"] for x in docs.values() for d in x}:
            raise RuntimeError("trades are recorded that the evening job's result does not know: nothing is changed")
        if any(d["date"] < first for x in docs.values() for d in x):
            raise RuntimeError("a trade from before the start: nothing is changed")
        for i in ids:
            L.persist(db, i, MN.MARKET, docs[i], first, res["day"], True)
            R.LAST_SIGNALS[f"{i}|{MN.MARKET}"] = MN.signal(res, i)
        L.update_accounts(db, ids)
        money = {r["_id"]: r["equity"] for r in db.premium_accounts.find({"_id": {"$in": ids}}, {"equity": 1})}
        db.premium_meta.update_one({"_id": "status"}, {"$set": {MN.SOURCE: MN.page(res, money)}}, upsert=True)
        L.set_signature(db, MN.SOURCE, sig)
        log.info("momentum in the NIFTY 500: up to %s, holdings %s", res["day"], ", ".join(f"{i} {len(res['accounts'][i]['hold'])}" for i in ids))
        return {}
    except Exception as exc:  # noqa: BLE001 - never stops the rest of the pass
        log.exception("momentum in the NIFTY 500")
        return {f"{i}|N500M": str(exc)[:200] for i in ids}


def run_index_and_shares(db, now: datetime) -> dict:
    """The index pass, and before it the news of the Stocks Intraday Top 10, of NIFTY Scalps Top 50, of the Top Graded Strategies and of the Top
    Grade 20 of 2,500, 2,750, 2,850, 3,000, 4,000 and 4,161 rounds, the five Cupid strategies and the 20 strongest shares: the pass itself is as it was."""
    errors = {**_run_stocks_top(db), **_run_ns50(db), **_run_r41(db), **_run_r40(db), **_run_r30(db), **_run_r28(db), **_run_r27(db), **_run_r25(db), **_run_ns100(db), **_run_ns270(db), **_run_nsr(db), **_run_tgs(db), **_run_cupid(db, now), **_run_strongest(db)}
    info = run_index(db, now)
    errors.update(_run_rest(db))          # behind the pass: nothing that a real order copies waits for these paper accounts
    errors.update(_run_rounds(db))          # behind the pass: nothing that a real order copies waits for these paper accounts
    errors.update(_run_momentum5(db))       # behind the pass: nothing that a real order copies waits for these paper accounts
    return {**info, "errors": {**(info.get("errors") or {}), **errors}} if errors else info


GROUPS = {"live": run_live, "index": run_index_and_shares, "stocks": run_stocks, "global": run_global, "daily": run_daily}


def main(group: str) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    db = L.database()
    t0 = time.time()
    try:
        L.ensure_indexes(db)
        info = GROUPS[group](db, now_ist())
        info["peak_mb"] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
        L.note_cycle(db, group, True, time.time() - t0, info)
        import segments as SG
        SG.refresh(db, group, info)
        log.info("%s done in %.1fs: %s", group, time.time() - t0, info)
        return 0
    except Exception as exc:  # noqa: BLE001
        log.exception("%s failed", group)
        L.note_cycle(db, group, False, time.time() - t0, {}, str(exc)[:500])
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
