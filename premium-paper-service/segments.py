"""Market segments, data freshness, and why each strategy book is or is not trading.

After every cycle, `refresh(db, group, info)` adds to the desk's status document (premium_meta "status"):
  feeds.<feed>        where the data comes from, its instrument, the last bar that really arrived and its price, and a
                      state: live / closed / stale / no data, with the reason in plain words
  recorder            Delta Exchange's order-flow recorder (CP-14, CP-15): connected or not, since when, last message
  books.<account>     every book of the account: its segment, trades, P&L, state and the reason for that state
  segments.<segment>  the segment's totals, its latest closed trades and its open positions

A feed's state is worked out again at every refresh from the time of its last real bar, so a feed that stops shows as
stale within minutes. Nothing is ever substituted for a missing or old price: a book on a stale or closed feed simply
does not trade, and its row says why. Paper only: this module reads the desk's own records and data stores.
"""

from __future__ import annotations

import json
import logging
import time
from datetime import date, datetime, timedelta, timezone

import catalog as C
import feeds as F
import ix_options as IXO
from settings import BTC_START_T, DATA, IST, NY, PAPER_START, SH_START_T, YC_START_T
from settings import YC2_START_T  # noqa: E402
from settings import YC3_START_T  # noqa: E402
from settings import YC3B_START_T  # noqa: E402
from settings import YC3C_START_T  # noqa: E402
from settings import YC3D_START_T  # noqa: E402
from settings import YC3E_START_T  # noqa: E402
from settings import YC3F_START_T  # noqa: E402
from settings import YC3G_START_T  # noqa: E402
from settings import YC3H_START_T  # noqa: E402
from settings import YC3I_START_T  # noqa: E402
from settings import YC3J_START_T  # noqa: E402
from settings import YC4_START_T  # noqa: E402
from settings import YC5_START_T  # noqa: E402
from settings import YCI2_START_T  # noqa: E402
from settings import YCG2_START_T  # noqa: E402
from settings import YCG2B_START_T  # noqa: E402
from settings import YG50_START_T  # noqa: E402
from settings import YG100_START_T  # noqa: E402
from settings import YC6_START_T  # noqa: E402
from settings import DXO_START_T  # noqa: E402

log = logging.getLogger("premium.segments")

SEGMENT = {"NIFTY": "in_options", "BANKNIFTY": "in_options", "NIFTY_D": "in_options", "NIFTY_OPT": "in_options",
           "VWAP": "in_equity", "NSE15": "in_equity", "NSE5": "in_equity", "MIRROR15": "in_equity", "NSED": "in_equity_daily",
           "BTCUSD": "crypto", "BTC_SPOT": "crypto", "ETHUSD": "crypto", "XAUUSD": "gold", "XAUTUSD": "gold",
           "EURUSD": "global", "GBPUSD": "global", "NAS100": "global", "AAPL": "global", "SPX500_D": "global", "NAS100_D": "global"}
FEED_OF = {"XAUTUSD": "XAUUSD", "BTC_SPOT": "BTCUSD", "VWAP": "NSE", "NSE15": "NSE", "NSE5": "NSE", "MIRROR15": "NSE"}
SEGMENT["NIFTY_OPTS"] = "in_options"          # Version 2's sold option books
FEED_OF["NIFTY_OPTS"] = "NIFTY_OPT"
for _m in IXO.UNDER:                           # the index strategies' option records (ix_options)
    SEGMENT[_m + IXO.SUFFIX] = "in_options"
SEGMENT["CUPID"], FEED_OF["CUPID"] = "in_equity_daily", "NSE"          # the five Cupid strategies: one share, full money
SEGMENT["NSE20"], FEED_OF["NSE20"] = "in_equity_daily", "NSED"         # the 20 strongest shares: one account, changed once a month
SEGMENT["N500M"], FEED_OF["N500M"] = "in_equity_daily", "NSED"         # Momentum in the NIFTY 500: five accounts, changed once a month
SEGMENT["NSE5S"], FEED_OF["NSE5S"] = "in_equity", "NSE"          # the Stocks Intraday Top 10: shares inside the session, no leverage
SEGMENT["NIFTY_S50"], FEED_OF["NIFTY_S50"] = "in_options", "NIFTY_OPT"          # NIFTY Scalps Top 50: the recorded option quotes
for _mk in ("NIFTY_NVR", "NIFTY_NVRS"):          # the last 14 NIFTY option strategies from YouTube videos: the recorded option quotes
    SEGMENT[_mk], FEED_OF[_mk] = "in_options", "NIFTY_OPT"
SEGMENT["NIFTY_RND"], FEED_OF["NIFTY_RND"] = "in_options", "NIFTY_OPT"          # rounds 1000 and 1900 of the NIFTY option search: the recorded option quotes
SEGMENT["NIFTY_R41"], FEED_OF["NIFTY_R41"] = "in_options", "NIFTY_OPT"          # Top Grade 20 Strategies of 4,161 Rounds, NIFTY 50 Option Buying: likewise
SEGMENT["NIFTY_R40"], FEED_OF["NIFTY_R40"] = "in_options", "NIFTY_OPT"          # Top Grade 20 Strategies of 4,000 Rounds, NIFTY 50 Option Buying: likewise
SEGMENT["NIFTY_R30"], FEED_OF["NIFTY_R30"] = "in_options", "NIFTY_OPT"          # Top Grade 20 Strategies of 3,000 Rounds, NIFTY 50 Option Buying: likewise
SEGMENT["NIFTY_R28"], FEED_OF["NIFTY_R28"] = "in_options", "NIFTY_OPT"          # Top Grade 20 Strategies of 2,850 Rounds, NIFTY 50 Option Buying: likewise
SEGMENT["NIFTY_R27"], FEED_OF["NIFTY_R27"] = "in_options", "NIFTY_OPT"          # Top Grade 20 Strategies of 2,750 Rounds, NIFTY 50 Option Buying: likewise
SEGMENT["NIFTY_R25"], FEED_OF["NIFTY_R25"] = "in_options", "NIFTY_OPT"          # Top Grade 20 Strategies of 2,500 Rounds, NIFTY 50 Option Buying: likewise
SEGMENT["NIFTY_S100"], FEED_OF["NIFTY_S100"] = "in_options", "NIFTY_OPT"        # NIFTY Scalps, round 100: likewise
SEGMENT["NIFTY_S270"], FEED_OF["NIFTY_S270"] = "in_options", "NIFTY_OPT"        # NIFTY Scalps, round 270: likewise
SEGMENT["NIFTY_SR"], FEED_OF["NIFTY_SR"] = "in_options", "NIFTY_OPT"            # NIFTY Scalps, the rounds after 270: likewise
SEGMENT["NIFTY_TGS"], FEED_OF["NIFTY_TGS"] = "in_options", "NIFTY_OPT"          # Top Graded Strategies, NIFTY Scalping Round 50: likewise
# The Delta-options books (dx_desk): real BTC and XAUT option quotes, recorded every minute by dx_chain.py
SEGMENT["BTC_OPT"] = "crypto"
SEGMENT["XAUT_OPT"] = "gold"
DAILY = ("NSED", "NIFTY_D", "SPX500_D", "NAS100_D")
SOURCE = {
    "BTCUSD": ("Delta Exchange India", "BTCUSD perpetual, 1-minute candles"),
    "ETHUSD": ("Delta Exchange India", "ETHUSD perpetual, 1-minute candles"),
    "XAUUSD": ("Delta Exchange India", "XAUTUSD perpetual (Tether Gold, 1 token = 1 troy ounce), 1-minute candles"),
    "XAGUSD": ("Yahoo Finance", "SI=F COMEX silver futures, 1-minute (CP-24's companion)"),
    "EURUSD": ("Yahoo Finance", "6E=F CME euro futures, 1-minute"), "GBPUSD": ("Yahoo Finance", "6B=F CME pound futures, 1-minute"),
    "NAS100": ("Yahoo Finance", "NQ=F Nasdaq 100 futures, cash hours"), "AAPL": ("Yahoo Finance", "AAPL, regular session"),
    "SPX500_D": ("Yahoo Finance", "^GSPC daily"), "NAS100_D": ("Yahoo Finance", "^NDX daily"),
    "NIFTY": ("Angel One, through the app's backend", "Nifty 50 index, 1-minute"),
    "BANKNIFTY": ("Angel One, through the app's backend", "Nifty Bank index, 1-minute"),
    "NIFTY_OPT": ("Angel One option chain, recorded every minute by the app's backend",
                  "Nifty weekly options, current and next expiry, ATM +-12 strikes: best bid and ask"),
    "NIFTY_D": ("Angel One", "Nifty 50 daily, from the 1-minute store"),
    "NSE": ("Angel One, through the app's backend", "NSE stocks, 5-minute"), "NSED": ("NSE", "daily bhavcopy"),
}
SOURCE["BTC_OPT"] = ("Delta Exchange India, recorded every minute by the paper desk",
                     "BTC options: every listed expiry, best bid and ask, mark, IV and delta of each strike")
SOURCE["XAUT_OPT"] = ("Delta Exchange India, recorded every minute by the paper desk",
                      "XAUT (gold token) options: daily expiries, best bid and ask, mark, IV and delta of each strike")
STALE_S = {"crypto": 600, "gold": 600, "global": 1500, "in_options": 600, "in_equity": 1800}


def _ny(now_utc: datetime) -> datetime:
    return now_utc.astimezone(NY)


def weekly_closed(now_utc: datetime) -> bool:
    """Gold and forex trade from Sunday 17:00 to Friday 17:00 New York."""
    n = _ny(now_utc)
    wd, hm = n.weekday(), n.hour * 60 + n.minute
    return wd == 5 or (wd == 4 and hm >= 17 * 60) or (wd == 6 and hm < 17 * 60)


def next_week_open_ist(now_utc: datetime) -> str:
    n = _ny(now_utc)
    opens = (n + timedelta(days=(6 - n.weekday()) % 7)).replace(hour=17, minute=0, second=0, microsecond=0)
    if opens <= n:
        opens += timedelta(days=7)
    return opens.astimezone(IST).strftime("%a %d %b, %H:%M IST")


def india_open(now_utc: datetime) -> bool:
    n = now_utc.astimezone(IST)
    return n.weekday() < 5 and "09:15" <= n.strftime("%H:%M") < "15:30"


def cash_open_ny(now_utc: datetime) -> bool:
    n = _ny(now_utc)
    return n.weekday() < 5 and 9 * 60 + 30 <= n.hour * 60 + n.minute < 16 * 60


def _ist(t: int | None) -> str:
    return datetime.fromtimestamp(t, IST).strftime("%d %b %H:%M") if t else "-"


def feed_state(fid: str, fd: dict, now_utc: datetime) -> tuple[str, str, str]:
    """(state, reason, short reason for a strategy's row) of one feed now, from the time of its last real bar."""
    seg = SEGMENT.get(fid, "in_equity" if fid == "NSE" else "global")
    if fid in DAILY:
        ls = fd.get("last_session")
        if not ls:
            return "no data", "No daily bars yet.", "No daily bars yet."
        age_d = (now_utc.astimezone(IST).date() - date.fromisoformat(ls)).days
        if age_d > 4:
            return ("stale", f"The last daily bar is {ls}, {age_d} days ago: not trading on old prices.",
                    f"Last daily bar {ls}: not trading on old prices.")
        return "live", f"Daily bars up to {ls}; the next one arrives after that market's next close.", ""
    last_t = fd.get("last_t")
    if fid == "XAUUSD" and weekly_closed(now_utc):
        nxt = next_week_open_ist(now_utc)
        return ("closed", "Gold's trading week is closed (Friday 17:00 to Sunday 17:00 New York). XAUTUSD keeps trading on Delta, "
                          f"but the gold strategies follow the gold week, as tested. Next session {nxt}.",
                f"Gold's week is closed; next session {nxt}.")
    if fid in ("EURUSD", "GBPUSD", "XAGUSD") and weekly_closed(now_utc):
        nxt = next_week_open_ist(now_utc)
        return "closed", f"Forex and metals futures are closed for the weekend. Next session {nxt}.", f"Weekend; next session {nxt}."
    if fid in ("NAS100", "AAPL") and not cash_open_ny(now_utc):
        return ("closed", "The US cash session is closed (09:30-16:00 New York, Monday to Friday).",
                "US cash session closed (opens 09:30 New York).")
    if fid in ("NIFTY", "BANKNIFTY", "NSE", "NIFTY_OPT") and not india_open(now_utc):
        return "closed", "NSE is closed (09:15-15:30 IST, Monday to Friday).", "NSE closed (opens 09:15 IST, Monday to Friday)."
    if last_t is None:
        if fid in ("NIFTY", "BANKNIFTY", "NSE", "NIFTY_OPT"):
            return ("no data", "No live bars have arrived today from the app's backend (on an NSE holiday this is expected).",
                    "No live bars today yet.")
        return "no data", "No bars received yet.", "No bars received yet."
    age = now_utc.timestamp() - last_t
    if age > STALE_S.get(seg, 900):
        why = f"No new bar since {_ist(last_t)} IST ({int(age // 60)} min ago): not trading on old prices."
        if fd.get("fetch_error"):
            why += f" Last fetch failed: {fd['fetch_error']}"
        return "stale", why, f"No new bar for {int(age // 60)} min: not trading on old prices."
    return "live", f"Last bar {_ist(last_t)} IST.", ""


def recorder_status() -> dict:
    try:
        return json.loads((DATA / "flow" / "status.json").read_text())
    except Exception:  # noqa: BLE001
        return {"connected": False, "error": "no status from the recorder yet (it writes one every 20 seconds while it runs)"}


def _last_bar(store: str) -> tuple[int | None, float | None]:
    t, c = F._read_cols(store, F._ym(int(time.time()) - 40 * 86400), ("t", "c"))
    if not len(t):
        return None, None
    return int(t[-1]), float(c[-1])


def _chain_written() -> int | None:
    """When the backend's option-chain recorder last wrote a file of the NIFTY chain (None if there is none)."""
    try:
        from pathlib import Path

        import ze_opt as O
        files = list(Path(O.CHAIN_DIR).glob("*.jsonl*"))
        return int(max(f.stat().st_mtime for f in files)) if files else None
    except Exception:  # noqa: BLE001
        return None


def feeds_now(group: str, info: dict) -> dict:
    """What this cycle learnt about its group's feeds (a feed it did not see keeps its previous entry)."""
    out: dict = {}
    errors = info.get("errors") or {}
    if group in ("global", "live"):
        pairs = (("BTCUSD", F.DELTA_STORES["BTCUSD"]), ("ETHUSD", F.DELTA_STORES["ETHUSD"]),
                 ("XAUUSD", F.DELTA_STORES["XAUTUSD"]))
        if group == "global":           # the quick pass (live) reads only the Delta candles
            pairs += (("EURUSD", "EURUSD"), ("GBPUSD", "GBPUSD"), ("NAS100", "NAS100"), ("AAPL", "AAPL"), ("XAGUSD", "XAGUSD"))
        for fid, store in pairs:
            t, p = _last_bar(store)
            out[fid] = {"last_t": t, "last_price": p, "fetch_error": errors.get(f"feed {fid}")}
        out.update(_optchain_feeds())
    elif group == "index":
        for fid in ("NIFTY", "BANKNIFTY"):
            t = F.LIVE_LAST.get(fid)
            out[fid] = {"last_t": t, "last_price": None, "fetch_error": None}
        opt_t = info.get("optchain_to")         # the recorded option chain: the last snapshot the cycle read, else the
        if opt_t is None:                       # time the recorder last wrote its newest file (a skipped cycle)
            opt_t = _chain_written()
        out["NIFTY_OPT"] = {"last_t": opt_t, "last_price": None, "fetch_error": errors.get("feed NIFTY_OPT")}
    elif group == "stocks":
        out["NSE"] = {"last_t": F.LIVE_LAST.get("NSE"), "last_price": None, "fetch_error": None}
    elif group == "daily":
        nse = info.get("nse") or {}
        if nse.get("last"):
            out["NSED"] = {"last_session": nse["last"]}
        for fid, ls in (info.get("lasts") or {}).items():
            out[fid] = {"last_session": ls}
    return out


def _optchain_feeds() -> dict:
    """The Delta option chains (BTC_OPT, XAUT_OPT) as the recorder last wrote them (dx_chain's status file)."""
    try:
        st = json.loads((DATA / "optchain_delta" / "status.json").read_text())
    except Exception:  # noqa: BLE001 - no recorder status yet: the feeds read "no data"
        return {}
    out = {}
    for und in ("BTC", "XAUT"):
        err = st.get(f"error_{und}") or {}
        newer = err.get("at") and err["at"] > (st.get(f"last_t_{und}") or 0)
        out[f"{und}_OPT"] = {"last_t": st.get(f"last_t_{und}"), "last_price": st.get(f"spot_{und}"),
                             "fetch_error": err.get("error") if newer else None}
    return out


def _start_of(mk: str, acct=None) -> datetime:
    if acct is not None and acct.source == getattr(C, "HV", None):    # the history test's top 10 versions: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.HV_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "HV5", None):   # the BX-02 top 5 versions: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.HV5_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "TH4", None):   # TH-04 in low volatility: its own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.TH4_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "TH4V", None):  # its top 20 of 500 more versions: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.TH4V_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "CCI", None):   # SF0451's gold versions: their list's own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.CCI2_START_T if acct.id in getattr(C, "CCI2_IDS", ()) else _ST.CCI_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "PR12T", None):  # PR-12 with the daily trend: its own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.PR12T_START_T, timezone.utc)
    if acct is not None and acct.id in getattr(C, "G56C_IDS", ()):   # the gold studies' originals added on 1 Jan 2027: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.G56C_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "G56", None):   # the gold studies' originals, versions and groups
        import settings as _ST
        return datetime.fromtimestamp(_ST.G56B_START_T if acct.id in getattr(C, "G56B_IDS", ()) else _ST.G56_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "TUNED", None):  # the 400 tuned gold versions: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.TUNED_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "TUNED10", None):  # the 50 best of them at 10x: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.TUNED10_START_T, timezone.utc)
    if acct is not None and acct.source in (getattr(C, "GOLDFUT", None), getattr(C, "GOLDWIN", None)):  # the YouTube gold futures strategies at 10x
        import settings as _ST
        return datetime.fromtimestamp(_ST.GOLDFUT_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "HGG", None):   # the High Grade Gold accounts: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.HGG_R3550_START_T if acct.id in getattr(C, "HGG_R3550", ()) else
                                      _ST.HGG_R3450_START_T if acct.id in getattr(C, "HGG_R3450", ()) else
                                      _ST.HGG_R2550_START_T if acct.id in getattr(C, "HGG_R2550", ()) else
                                      _ST.HGG_R2405_START_T if acct.id in getattr(C, "HGG_R2405", ()) else
                                      _ST.HGG_MORE_START_T if acct.id in getattr(C, "HGG_MORE", ()) else _ST.HGG_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "GOLD20", None):  # the gold month's top 20 at 10x: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.GOLD20_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "ND186", None):  # ND-186 and its versions: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.ND186_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "DW", None):     # the daily-win scalps: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.DW_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "NV", None):     # the NIFTY option videos: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.NV_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "YN", None):     # the 592 NIFTY option videos: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.YN_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "NSC", None):    # the ten NIFTY scalps of 27 Dec 2026: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.NSC_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "NB", None):     # the option buyers of the new NIFTY videos: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.nb_start(acct.id), timezone.utc)
    if acct is not None and acct.source == getattr(C, "R2K", None):    # the ten of the 2,000-round search: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.R2K_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "TGN", None):    # Top Grade NIFTY Options Strategies: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.TGN_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "NST", None):    # Steady NIFTY Strategies: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.NST_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "BOV", None):   # the Bitcoin option-buying versions: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.BOV10_START_T if acct.id.endswith("-10X") else _ST.BOV_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "BOW", None):   # twelve more Bitcoin option buyers: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.BOW_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "GOB", None):   # the fifty gold option buyers: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.GOB_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "GR70", None):  # the ten gold option buyers of round 70: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.GR70_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "GR246", None):  # the twenty gold option buyers of round 246: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.GR246_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "GR266", None):  # the twenty gold option buyers of round 266: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.GR266_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "TPO", None):   # the Top Performers BTC options accounts: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.TPO_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "TBO", None):   # the Top 50 BTC Options accounts: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.TBO_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "BO117", None):   # the Top 20 BTC Options, Round 117 accounts: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.BO117_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "BO123", None):   # the Top 20 BTC Options, Round 123 accounts: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.BO123_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "BYO", None):   # the Bitcoin option strategies from YouTube: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.BYO_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "TTT", None):   # the "Triple T" versions on BTC and ETH: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.TTT_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "BTG", None):   # the BTC Top Grades accounts: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.BTG_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "YV", None):    # the two hundred bitcoin strategies from YouTube: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.YV_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "BTF", None):   # the accounts #11 to #20 of the BTC futures search: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.BTF_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "BT25", None):  # the twenty accounts of round 2,500 of that search: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.BT25_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "BT27", None):  # the twenty accounts of round 2,750 of that search: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.BT27_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "BT30", None):  # the twenty accounts of round 3,000 of that search: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.BT30_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "BT305", None):  # the twenty accounts of round 3,050 of that search: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.BT305_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "BT40", None):  # the twenty accounts of round 4,000 of that search: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.BT40_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "BT425", None):  # the twenty accounts of round 4,250 of that search: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.BT425_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "B45", None):    # the 84 bitcoin scalps of the 45-day study: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.B45_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "HG", None):    # the High Grade Strategies: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.HG_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "SIT", None):   # the Stocks Intraday Top 10: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.SIT_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "NS50", None):   # NIFTY Scalps, round 50: their own start (50 of them on 29 Dec, ten on 30 Dec 2026)
        import nifty_scalps50
        return datetime.fromtimestamp(nifty_scalps50.start_t(acct.id), timezone.utc)
    if acct is not None and acct.source == getattr(C, "NVR", None):    # the last 14 NIFTY option strategies from YouTube videos: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.NVR_START_T, timezone.utc)
    if acct is not None and acct.source in (getattr(C, "R1000", None), getattr(C, "R1900", None)):   # rounds 1000 and 1900: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.NR_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "TGS", None):    # Top Graded Strategies, NIFTY Scalping Round 50: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.TGS_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "NS100", None):  # NIFTY Scalps, round 100: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.NS100_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "R25", None):    # Top Grade 20 Strategies of 2,500 Rounds, NIFTY 50 Option Buying: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.R25_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "R27", None):    # Top Grade 20 Strategies of 2,750 Rounds, NIFTY 50 Option Buying: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.R27_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "R28", None):    # Top Grade 20 Strategies of 2,850 Rounds, NIFTY 50 Option Buying: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.R28_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "R30", None):    # Top Grade 20 Strategies of 3,000 Rounds, NIFTY 50 Option Buying: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.R30_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "NS270", None):  # NIFTY Scalps, round 270: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.NS270_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "R40", None):    # Top Grade 20 Strategies of 4,000 Rounds, NIFTY 50 Option Buying: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.R40_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "R41", None):    # Top Grade 20 Strategies of 4,161 Rounds, NIFTY 50 Option Buying: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.R41_START_T, timezone.utc)
    if acct is not None and acct.source in getattr(C, "NSR_START", {}):  # NIFTY Scalps, the rounds after 270: each round its own start
        return datetime.fromtimestamp(C.NSR_START[acct.source], timezone.utc)
    if acct is not None and acct.source == getattr(C, "CUP", None):   # the five Cupid strategies: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.CUP_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "STRONG", None):   # the 20 strongest shares: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.STRONG_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "MOM5", None):   # Momentum in the NIFTY 500: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.MOM5_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "BYT", None):   # the sixty bitcoin strategies from YouTube: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.BYT_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "BYM", None):   # the other 75 bitcoin strategies from YouTube: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.BYM_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "TRL", None):   # The Trade Room's hourly bitcoin sell: its own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.TRL_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "J8V", None):   # the ten J08 versions: their own start
        import settings as _ST
        return datetime.fromtimestamp(_ST.J8V_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "DXO", None):   # Delta options: its list's start
        import settings as _ST
        return datetime.fromtimestamp(_ST.dxo_start(getattr(C, "DXO_LIST", {}).get(acct.id, 1)), timezone.utc)
    if acct is not None and acct.source == getattr(C, "YCI2", None):
        return datetime.fromtimestamp(YCI2_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "YC6", None):
        if acct.id in getattr(C, "YC6H_IDS", ()):              # wave H has its own start
            import settings as _ST
            return datetime.fromtimestamp(_ST.YC6H_START_T, timezone.utc)
        if acct.id in getattr(C, "YC6G_IDS", ()):              # list G (+ late list-J books) has its own start
            import settings as _ST
            return datetime.fromtimestamp(_ST.YC6G_START_T, timezone.utc)
        if acct.id in getattr(C, "YC6B_IDS", ()):              # batch 2 (list J) has its own start
            import settings as _ST
            return datetime.fromtimestamp(_ST.YC6B_START_T, timezone.utc)
        return datetime.fromtimestamp(YC6_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "YGS", None):   # gold scalping list: its set's start
        import settings as _ST
        return datetime.fromtimestamp(_ST.ygs_start(getattr(C, "YGS_SET", {}).get(acct.id, 1))[0], timezone.utc)
    if acct is not None and acct.source == getattr(C, "YG100", None):
        return datetime.fromtimestamp(YG100_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "YG50", None):
        return datetime.fromtimestamp(YG50_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "YCG2", None) and acct.id in getattr(C, "YCG2B_IDS", ()):
        return datetime.fromtimestamp(YCG2B_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "YCG2", None):
        return datetime.fromtimestamp(YCG2_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "YC5", None):
        return datetime.fromtimestamp(YC5_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "YC4", None):
        return datetime.fromtimestamp(YC4_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "YC3", None):
        if acct.id in getattr(C, "YC3J_IDS", ()):
            return datetime.fromtimestamp(YC3J_START_T, timezone.utc)
        if acct.id in getattr(C, "YC3I_IDS", ()):
            return datetime.fromtimestamp(YC3I_START_T, timezone.utc)
        if acct.id in getattr(C, "YC3H_IDS", ()):
            return datetime.fromtimestamp(YC3H_START_T, timezone.utc)
        if acct.id in getattr(C, "YC3G_IDS", ()):
            return datetime.fromtimestamp(YC3G_START_T, timezone.utc)
        if acct.id in getattr(C, "YC3F_IDS", ()):
            return datetime.fromtimestamp(YC3F_START_T, timezone.utc)
        if acct.id in getattr(C, "YC3E_IDS", ()):
            return datetime.fromtimestamp(YC3E_START_T, timezone.utc)
        if acct.id in getattr(C, "YC3D_IDS", ()):
            return datetime.fromtimestamp(YC3D_START_T, timezone.utc)
        if acct.id in getattr(C, "YC3C_IDS", ()):
            return datetime.fromtimestamp(YC3C_START_T, timezone.utc)
        if acct.id in getattr(C, "YC3B_IDS", ()):
            return datetime.fromtimestamp(YC3B_START_T, timezone.utc)
        return datetime.fromtimestamp(YC3_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "YC2", None):
        return datetime.fromtimestamp(YC2_START_T, timezone.utc)
    if acct is not None and acct.source == getattr(C, "YC", None):
        return datetime.fromtimestamp(YC_START_T, timezone.utc)
    if mk == "BTCUSD" and acct is not None and acct.source == getattr(C, "SH", None):
        return datetime.fromtimestamp(SH_START_T, timezone.utc)
    if mk == "BTCUSD":
        return datetime.fromtimestamp(BTC_START_T, timezone.utc)
    return datetime(PAPER_START.year, PAPER_START.month, PAPER_START.day, tzinfo=IST)


def refresh(db, group: str, info: dict) -> None:
    """Never raises: a status panel must not stop the desk."""
    try:
        _refresh(db, group, info)
    except Exception:  # noqa: BLE001
        log.exception("segment status")


def _book_state(a, mk: str, key: str, s: dict, fd: dict | None, sig: dict, errors: dict, rec: dict, now: datetime) -> tuple[str, str]:
    start = _start_of(mk, a)
    if key in errors:
        return "error", f"This book could not run in the last cycle: {errors[key]}"
    if a.source == getattr(C, "HG", None) and sig.get("hg"):          # the High Grade Strategies: their evening job's word (high_grade.signal)
        if now.timestamp() > sig["until"]:
            return "stale", f"The evening job has brought nothing new since {sig['last']}: no later day of these accounts is known here yet."
        return sig["hg"][0], sig["hg"][1]
    if a.source == getattr(C, "CUP", None):       # the five Cupid strategies: the words of their last pass, the first orders already before the start
        import cupid_share
        return cupid_share.state(sig, now, (fd or {}).get("state") == "live")
    if a.source == getattr(C, "STRONG", None):    # the 20 strongest shares: their evening job's word, also before the start
        import strongest_shares
        return strongest_shares.state(sig, now)
    if a.source == getattr(C, "MOM5", None):      # Momentum in the NIFTY 500: their evening job's word, also before the start
        import momentum_nifty500
        return momentum_nifty500.state(sig, now)
    if now < start:
        return "waiting", f"Starts {start.astimezone(IST).strftime('%d %b, %H:%M IST')}; nothing is back-filled before that."
    if a.source == getattr(C, "SIT", None):       # the Stocks Intraday Top 10: their own job's word
        import stocks_top
        return stocks_top.state(sig, now, (fd or {}).get("state") == "live")
    if a.source == getattr(C, "NS50", None):      # NIFTY Scalps Top 50: their own job's word
        import nifty_scalps50
        return nifty_scalps50.state(sig, now, (fd or {}).get("state") == "live")
    if a.source == getattr(C, "NVR", None):       # the last 14 NIFTY option strategies from YouTube videos: their own job's word
        import nifty_rest
        return nifty_rest.state(sig, now, (fd or {}).get("state") == "live")
    if a.source in (getattr(C, "R1000", None), getattr(C, "R1900", None)):      # rounds 1000 and 1900: their own job's word
        import nifty_rounds
        return nifty_rounds.state(sig, now, (fd or {}).get("state") == "live")
    if a.source == getattr(C, "R41", None):       # Top Grade 20 Strategies of 4,161 Rounds, NIFTY 50 Option Buying: their own job's word
        import top_grade_4161
        return top_grade_4161.state(sig, now, (fd or {}).get("state") == "live")
    if a.source == getattr(C, "R40", None):       # Top Grade 20 Strategies of 4,000 Rounds, NIFTY 50 Option Buying: their own job's word
        import top_grade_4000
        return top_grade_4000.state(sig, now, (fd or {}).get("state") == "live")
    if a.source == getattr(C, "R30", None):       # Top Grade 20 Strategies of 3,000 Rounds, NIFTY 50 Option Buying: their own job's word
        import top_grade_3000
        return top_grade_3000.state(sig, now, (fd or {}).get("state") == "live")
    if a.source == getattr(C, "R28", None):       # Top Grade 20 Strategies of 2,850 Rounds, NIFTY 50 Option Buying: their own job's word
        import top_grade_2850
        return top_grade_2850.state(sig, now, (fd or {}).get("state") == "live")
    if a.source == getattr(C, "R27", None):       # Top Grade 20 Strategies of 2,750 Rounds, NIFTY 50 Option Buying: their own job's word
        import top_grade_2750
        return top_grade_2750.state(sig, now, (fd or {}).get("state") == "live")
    if a.source == getattr(C, "R25", None):       # Top Grade 20 Strategies of 2,500 Rounds, NIFTY 50 Option Buying: their own job's word
        import top_grade_2500
        return top_grade_2500.state(sig, now, (fd or {}).get("state") == "live")
    if a.source == getattr(C, "NS100", None):     # NIFTY Scalps, round 100: their own job's word
        import nifty_scalps100
        return nifty_scalps100.state(sig, now, (fd or {}).get("state") == "live")
    if a.source == getattr(C, "NS270", None):     # NIFTY Scalps, round 270: their own job's word
        import nifty_scalps270
        return nifty_scalps270.state(sig, now, (fd or {}).get("state") == "live")
    if a.source in getattr(C, "NSR_START", {}):   # NIFTY Scalps, the rounds after 270: their own job's word
        import nifty_scalps_rounds
        return nifty_scalps_rounds.state(sig, now, (fd or {}).get("state") == "live")
    if a.source == getattr(C, "TGS", None):       # Top Graded Strategies, NIFTY Scalping Round 50: their own job's word
        import top_graded_scalps
        return top_graded_scalps.state(sig, now, (fd or {}).get("state") == "live")
    if fd is None:
        return "no data", "No market data has reached the desk yet."
    if (a.source == getattr(C, "CCI", None) or a.id in getattr(C, "G56_ALL_WEEK", ())) and fd["state"] == "closed":   # weekends too: the feed's
        age = now.timestamp() - float(fd.get("last_t") or 0)              # own age decides, not the gold week
        fd = ({**fd, "state": "live"} if age <= STALE_S["gold"] else
              {**fd, "state": "stale", "short": f"Delta's last XAUTUSD minute is {_ist(fd.get('last_t'))} IST: not trading on old prices."})
    if s["open"]:
        why = f"In a trade since {_ist(s['open_since'])} IST, marked at the last bar."
        if fd["state"] != "live":
            why += f" Its feed: {fd.get('short') or fd['reason']}"
        return "in trade", why
    yc2 = a.source in (getattr(C, "YC2", None), getattr(C, "BYO", None), getattr(C, "YCI2", None), getattr(C, "YC3", None), getattr(C, "YC4", None), getattr(C, "YC5", None), getattr(C, "YCG2", None), getattr(C, "YC6", None), getattr(C, "YG50", None), getattr(C, "YG100", None), getattr(C, "YGS", None), getattr(C, "DXO", None), getattr(C, "J8V", None), getattr(C, "ND186", None), getattr(C, "DW", None), getattr(C, "BOV", None), getattr(C, "NV", None), getattr(C, "NSC", None), getattr(C, "NB", None), getattr(C, "YN", None), getattr(C, "R2K", None), getattr(C, "HGG", None), getattr(C, "TGN", None), getattr(C, "NST", None), getattr(C, "BTG", None), getattr(C, "BTF", None), getattr(C, "BT25", None), getattr(C, "BT27", None), getattr(C, "BT30", None), getattr(C, "BT305", None), getattr(C, "BT40", None), getattr(C, "BT425", None), getattr(C, "B45", None), getattr(C, "BOW", None), getattr(C, "TPO", None), getattr(C, "TBO", None), getattr(C, "BO117", None), getattr(C, "BO123", None), getattr(C, "GOB", None), getattr(C, "GR70", None), getattr(C, "GR246", None), getattr(C, "GR266", None))
    if fd["state"] != "live":
        if yc2 and fd["state"] == "closed":
            return "armed", f"Armed — waiting for market open. {fd.get('short') or fd['reason']}"
        if yc2:
            return fd["state"], f"No new entries: {fd.get('short') or fd['reason']}"
        return fd["state"], fd.get("short") or fd["reason"]
    if a.id in ("CP-14", "CP-15", "SH-02") and mk == "BTCUSD" and not rec.get("connected"):
        return "waiting", ("Delta's trade feed is not connected, so the order-flow delta of new minutes is unknown: "
                           "no trade on those minutes until it reconnects.")
    if sig.get("today") and sig.get("last_t") and sig.get("taken") is False:
        return "live", f"Latest setup at {_ist(sig['last_t'])} IST was not taken: {sig.get('why') or 'see the rules'}."
    if mk in DAILY or mk == "BTC_SPOT":
        return "live", "A daily book: it acts once a day, on each finished daily bar."
    n = sig.get("n_today") or 0
    if yc2:
        return "running", ("Running — waiting for signal." if not n
                           else f"Running — {n} setup{'s' if n != 1 else ''} in the current session.")
    return "live", ("Watching every new bar; no setup yet in the current session." if not n
                    else f"{n} setup{'s' if n != 1 else ''} in the current session.")


def _refresh(db, group: str, info: dict) -> None:
    import runner as R
    now = datetime.now(timezone.utc)
    status = db.premium_meta.find_one({"_id": "status"}) or {}
    # 1. feeds: this cycle's news, then every feed's state worked out again for now
    feeds = {k: dict(v) for k, v in (status.get("feeds") or {}).items()}
    for fid, new in feeds_now(group, info).items():
        feeds.setdefault(fid, {}).update(new)
        feeds[fid]["checked_at"] = now.isoformat()
    for fid, fd in feeds.items():
        src, inst = SOURCE.get(fid, ("", fid))
        fd["source"], fd["instrument"] = src, inst
        fd["state"], fd["reason"], fd["short"] = feed_state(fid, fd, now)
    rec = recorder_status()
    # 2. the latest setup of every book this cycle ran
    for key, s in R.LAST_SIGNALS.items():
        db.premium_books.update_one({"_id": key}, {"$set": {"signal": s, "signal_at": now}}, upsert=True)
    signals = {d["_id"]: d.get("signal") or {} for d in db.premium_books.find({}, {"signal": 1})}
    errors: dict = {}
    for g in (status.get("groups") or {}).values():
        errors.update((g.get("info") or {}).get("errors") or {})
    errors.update(info.get("errors") or {})
    # 3. each book's trades
    blank = {"trades": 0, "closed": 0, "wins": 0, "pnl": 0.0, "open": 0, "unrealised": 0.0, "skipped": 0, "open_since": None}
    stats: dict = {}
    # A trade taken on paper past the sizing limits (29 Nov 2026) carries paper_qty, never qty (see ledger.OVER_LIMIT).
    for d in db.premium_trades.find({}, {"acct": 1, "mkt": 1, "pnl": 1, "qty": 1, "paper_qty": 1, "open": 1, "entry_t": 1,
                                         "skip": 1}):
        s = stats.setdefault(f"{d['acct']}|{d['mkt']}", dict(blank))
        if not (d.get("qty") or d.get("paper_qty")):
            s["skipped"] += bool(d.get("skip"))
            continue
        s["trades"] += 1
        s["pnl"] += d.get("pnl") or 0.0
        if d.get("open"):
            s["open"] += 1
            s["unrealised"] += d.get("pnl") or 0.0
            s["open_since"] = min(s["open_since"] or d["entry_t"], d["entry_t"])
        else:
            s["closed"] += 1
            s["wins"] += (d.get("pnl") or 0) > 0
    # The index strategies on the real option (ix_options): a row keeps its market and counts its option records; the index
    # records underneath stay in the database, unshown.
    as_option = set(IXO.markets())
    hidden = [m if m in as_option else m + IXO.SUFFIX for m in IXO.UNDER]
    # 4. every book's state, and the segments' totals
    books: dict = {}
    seg_tot: dict = {}
    for a in C.ACCOUNTS:
        rows = []
        for mk, _v in a.books:
            seg = SEGMENT.get(mk, "global")
            key = f"{a.id}|{mk}"
            s = stats.get(key + IXO.SUFFIX if mk in as_option else key, blank)
            fid = FEED_OF.get(mk, mk)
            state, why = _book_state(a, mk, key, s, feeds.get(fid), signals.get(key) or {}, errors, rec, now)
            if a.source in (getattr(C, "YC2", None), getattr(C, "BYO", None), getattr(C, "YCI2", None), getattr(C, "YC3", None), getattr(C, "YC4", None), getattr(C, "YC5", None), getattr(C, "YCG2", None), getattr(C, "YC6", None), getattr(C, "YG50", None), getattr(C, "YG100", None), getattr(C, "YGS", None), getattr(C, "DXO", None), getattr(C, "J8V", None), getattr(C, "ND186", None), getattr(C, "DW", None), getattr(C, "BOV", None), getattr(C, "NV", None), getattr(C, "NSC", None), getattr(C, "NB", None), getattr(C, "YN", None), getattr(C, "R2K", None), getattr(C, "HGG", None), getattr(C, "TGN", None), getattr(C, "NST", None), getattr(C, "BTG", None), getattr(C, "BTF", None), getattr(C, "BT25", None), getattr(C, "BT27", None), getattr(C, "BT30", None), getattr(C, "BT305", None), getattr(C, "BT40", None), getattr(C, "BT425", None), getattr(C, "B45", None), getattr(C, "BOW", None), getattr(C, "TPO", None), getattr(C, "TBO", None), getattr(C, "BO117", None), getattr(C, "BO123", None), getattr(C, "GOB", None), getattr(C, "GR70", None), getattr(C, "GR246", None), getattr(C, "GR266", None)):
                sg = signals.get(key) or {}
                extra = {"signal": {k: sg.get(k) for k in ("last_t", "today", "taken", "why", "n_today")}}
            else:
                extra = {}
            rows.append({**extra, "mkt": mk, "market": C.LABEL.get(mk + IXO.SUFFIX if mk in as_option else mk, mk), "segment": seg, "feed": fid, "state": state, "reason": why,
                         **{k: (round(v, 2) if isinstance(v, float) else v) for k, v in s.items()}})
            t = seg_tot.setdefault(seg, {"books": 0, "trades": 0, "closed": 0, "wins": 0, "pnl": 0.0, "open": 0, "unrealised": 0.0,
                                         "states": {}})
            t["books"] += 1
            t["states"][state] = t["states"].get(state, 0) + 1
            for k in ("trades", "closed", "wins", "open"):
                t[k] += s[k]
            t["pnl"] += s["pnl"]
            t["unrealised"] += s["unrealised"]
        books[a.id] = rows
    recent: dict = {}
    taken = {"$or": [{"qty": {"$gt": 0}}, {"paper_qty": {"$gt": 0}}], "hide": None}      # hide: the versions of the 200 bitcoin strategies (btc200/desk.py)
    for d in db.premium_trades.find({"open": False, "mkt": {"$nin": hidden}, **taken}, {"_id": 0}).sort("exit_t", -1).limit(800):
        seg = SEGMENT.get(d.get("mkt"), "global")
        if len(recent.setdefault(seg, [])) < 40:
            recent[seg].append(_trade_row(d))
    positions: dict = {}
    for d in db.premium_trades.find({"open": True, "mkt": {"$nin": hidden}, **taken}, {"_id": 0}).sort("entry_t", -1):
        positions.setdefault(SEGMENT.get(d.get("mkt"), "global"), []).append(_trade_row(d))
    segs = {seg: {**{k: (round(v, 2) if isinstance(v, float) else v) for k, v in t.items()},
                  "recent": recent.get(seg, []), "positions": positions.get(seg, [])} for seg, t in seg_tot.items()}
    db.premium_meta.update_one({"_id": "status"}, {"$set": {"feeds": feeds, "recorder": rec, "books": books, "segments": segs, "as_option": sorted(as_option),
                                                            "segments_at": now.isoformat(),
                                                            "sh_start": datetime.fromtimestamp(SH_START_T, timezone.utc).isoformat(),
                                                            "yc2_start": datetime.fromtimestamp(YC2_START_T, timezone.utc).isoformat()}},
                               upsert=True)


def _trade_row(d: dict) -> dict:
    return {"acct": d.get("acct"), "mkt": IXO.base(d.get("mkt")), "market": C.LABEL.get(d.get("mkt"), d.get("mkt")), "sym": d.get("sym"),
            "side": d.get("side"), "setup": d.get("setup"), "entry_t": d.get("entry_t"), "exit_t": d.get("exit_t"),
            "entry": d.get("entry"), "exit": d.get("exit"), "last": d.get("last"), "stop": d.get("stop"), "target": d.get("target"),
            "qty": d.get("qty") or d.get("paper_qty"), "pnl": d.get("pnl"), "reason": d.get("reason"), "sealed": d.get("sealed"),
            "over_limit": d.get("over_limit")}
