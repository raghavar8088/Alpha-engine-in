"""Settings of the Premium Strategies paper desk. Everything is an environment variable so a dry run on other
dates or another database cannot touch the real ledger."""

from __future__ import annotations

import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

IST = timezone(timedelta(hours=5, minutes=30))
NY = ZoneInfo("America/New_York")

PAPER_START = date.fromisoformat(os.getenv("PREMIUM_PAPER_START", "2026-11-09"))
CAPITAL = float(os.getenv("PREMIUM_CAPITAL", "1000000"))        # Rs 10 lakh per strategy
# The bitcoin books (Delta Exchange BTCUSD) trade from this moment, asked for on 8 Nov 2026 ("start from now");
# bitcoin trades all week, so they do not wait for Monday. Nothing before it is back-filled.
BTC_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_BTC_START", "2026-11-08T11:00:00+00:00")).timestamp())
BTC_START_DATE = datetime.fromtimestamp(BTC_START_T, timezone.utc).date()
# The Sniper-headshot books (sniper.py), asked for on 8 Nov 2026 "for the live trading", trade bitcoin forward from
# this moment, flat at the start; nothing before it is back-filled.
SH_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_SH_START", "2026-11-08T16:30:00+00:00")).timestamp())
SH_START_DATE = datetime.fromtimestamp(SH_START_T, timezone.utc).date()
# The 11-channel books (catalog.YC_STRATEGIES) trade every market forward from this moment, flat at the start; nothing
# before it is back-filled. Bitcoin's books need longer history for their indicators (EMA 200 on 4-hour candles).
YC_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_YC_START", "2026-11-09T10:00:00+00:00")).timestamp())
YC_START_DATE = datetime.fromtimestamp(YC_START_T, IST).date()
YC_BTC_WARM_DAYS = 150
# The 20-channel books (catalog.YC2_STRATEGIES; backend/research/youtube_channels20_2026_11) trade forward from their
# activation, flat at the start: indicators warm up on earlier bars, but no earlier signal ever becomes a trade.
YC2_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_YC2_START", "2026-11-09T20:20:00+00:00")).timestamp())
# the earlier of its IST and UTC dates: bitcoin days are UTC dates, NSE days IST dates (entries still start at YC2_START_T)
YC2_START_DATE = min(datetime.fromtimestamp(YC2_START_T, IST).date(), datetime.fromtimestamp(YC2_START_T, timezone.utc).date())
YC2_LATE_S = {"daily": 2 * 86400, "stocks": 1800, "index": 1200, "global": 1200}   # see cycle._fresh_only
# The channel-shortlist books (catalog.YC3_STRATEGIES; backend/research/youtube_shortlist_2026_11) trade forward from
# their activation, flat at the start, entering only on fresh bars like the 20-channel books.
YC3_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_YC3_START", "2026-11-13T03:40:00+00:00")).timestamp())
YC3_START_DATE = min(datetime.fromtimestamp(YC3_START_T, IST).date(), datetime.fromtimestamp(YC3_START_T, timezone.utc).date())
# The channel-shortlist second batch (catalog.YC3B_IDS) starts later, also flat.
YC3B_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_YC3B_START", "2026-11-13T05:00:00+00:00")).timestamp())
YC3B_START_DATE = min(datetime.fromtimestamp(YC3B_START_T, IST).date(), datetime.fromtimestamp(YC3B_START_T, timezone.utc).date())
# The channel-shortlist third batch (catalog.YC3C_IDS) starts later again, also flat.
YC3C_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_YC3C_START", "2026-11-13T16:00:00+00:00")).timestamp())
YC3C_START_DATE = min(datetime.fromtimestamp(YC3C_START_T, IST).date(), datetime.fromtimestamp(YC3C_START_T, timezone.utc).date())
# The channel-shortlist fourth batch (catalog.YC3D_IDS) starts later again, also flat.
YC3D_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_YC3D_START", "2026-11-13T17:00:00+00:00")).timestamp())
YC3D_START_DATE = min(datetime.fromtimestamp(YC3D_START_T, IST).date(), datetime.fromtimestamp(YC3D_START_T, timezone.utc).date())
# The channel-shortlist fifth batch (catalog.YC3E_IDS) starts later again, also flat.
YC3E_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_YC3E_START", "2026-11-14T11:00:00+00:00")).timestamp())
YC3E_START_DATE = min(datetime.fromtimestamp(YC3E_START_T, IST).date(), datetime.fromtimestamp(YC3E_START_T, timezone.utc).date())
# The channel-shortlist sixth batch (catalog.YC3F_IDS) starts later again, also flat.
YC3F_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_YC3F_START", "2026-11-14T16:00:00+00:00")).timestamp())
YC3F_START_DATE = min(datetime.fromtimestamp(YC3F_START_T, IST).date(), datetime.fromtimestamp(YC3F_START_T, timezone.utc).date())
# The channel-shortlist seventh batch (catalog.YC3G_IDS) starts later again, also flat.
YC3G_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_YC3G_START", "2026-11-14T16:30:00+00:00")).timestamp())
YC3G_START_DATE = min(datetime.fromtimestamp(YC3G_START_T, IST).date(), datetime.fromtimestamp(YC3G_START_T, timezone.utc).date())
# The channel-shortlist eighth batch (catalog.YC3H_IDS: the ranks 11-20 crypto channels) starts later again, also flat.
YC3H_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_YC3H_START", "2026-11-14T18:00:00+00:00")).timestamp())
YC3H_START_DATE = min(datetime.fromtimestamp(YC3H_START_T, IST).date(), datetime.fromtimestamp(YC3H_START_T, timezone.utc).date())
# The channel-shortlist ninth batch (catalog.YC3I_IDS) starts later again, also flat.
YC3I_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_YC3I_START", "2026-11-14T18:30:00+00:00")).timestamp())
YC3I_START_DATE = min(datetime.fromtimestamp(YC3I_START_T, IST).date(), datetime.fromtimestamp(YC3I_START_T, timezone.utc).date())
# The channel-shortlist tenth batch (catalog.YC3J_IDS: list E, the NIFTY option-buying channels) starts later again, also flat.
YC3J_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_YC3J_START", "2026-11-15T09:00:00+00:00")).timestamp())
YC3J_START_DATE = min(datetime.fromtimestamp(YC3J_START_T, IST).date(), datetime.fromtimestamp(YC3J_START_T, timezone.utc).date())
# The Trade Room books (catalog.YC4_STRATEGIES; backend/research/youtube_traderoom_2026_11) trade forward from their
# activation, flat at the start, entering only on fresh bars like the channel-shortlist books.
YC4_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_YC4_START", "2026-11-15T19:30:00+00:00")).timestamp())
YC4_START_DATE = min(datetime.fromtimestamp(YC4_START_T, IST).date(), datetime.fromtimestamp(YC4_START_T, timezone.utc).date())
# The gold channels 21-40 books (catalog.YC5_STRATEGIES; backend/research/youtube_gold_2026_11) trade forward from their
# activation, flat at the start, entering only on fresh bars like the channel-shortlist books: from the gold week that
# opens on Sunday 22 Nov 2026 at 17:00 New York. Nothing before it is back-filled.
YC5_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_YC5_START", "2026-11-22T22:00:00+00:00")).timestamp())
YC5_START_DATE = min(datetime.fromtimestamp(YC5_START_T, IST).date(), datetime.fromtimestamp(YC5_START_T, timezone.utc).date())
# Index option buying, Version 2 (catalog.YCI2_STRATEGIES; backend/research/youtube_index_v2_2026_12): the
# owner's 100-channel index option-buying list. The books trade forward from their activation, flat at the start,
# entering only on fresh minutes like the other channel books; nothing before it is back-filled.
YCI2_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_YCI2_START", "2026-12-02T03:45:00+00:00")).timestamp())
YCI2_START_DATE = min(datetime.fromtimestamp(YCI2_START_T, IST).date(), datetime.fromtimestamp(YCI2_START_T, timezone.utc).date())
# Gold Version 2 (catalog.YCG2_STRATEGIES; backend/research/youtube_gold_v2_2026_11): the owner's 100-channel gold
# list of 29 Nov 2026. The books trade forward from their activation, flat at the start, entering only on fresh bars
# like the other channel books; nothing before it is back-filled.
YCG2_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_YCG2_START", "2026-12-01T04:00:00+00:00")).timestamp())
YCG2_START_DATE = min(datetime.fromtimestamp(YCG2_START_T, IST).date(), datetime.fromtimestamp(YCG2_START_T, timezone.utc).date())
# Gold Version 2, batch 2 (catalog.YCG2B_IDS: YouTube searches of 2 Dec 2026) starts later, also flat.
YCG2B_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_YCG2B_START", "2026-12-03T17:00:00+00:00")).timestamp())
YCG2B_START_DATE = min(datetime.fromtimestamp(YCG2B_START_T, IST).date(), datetime.fromtimestamp(YCG2B_START_T, timezone.utc).date())
# YouTube 50 gold strategies (catalog.YG50_STRATEGIES; backend/research/youtube_gold_50_2026_12): the owner's brief of
# 4 Dec 2026. The books trade forward from their activation, flat at the start, entering only on fresh bars like
# the other channel books; nothing before it is back-filled.
YG50_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_YG50_START", "2026-12-06T23:00:00+00:00")).timestamp())
YG50_START_DATE = min(datetime.fromtimestamp(YG50_START_T, IST).date(), datetime.fromtimestamp(YG50_START_T, timezone.utc).date())
# YouTube 100 gold strategies (catalog.YG100_STRATEGIES; backend/research/youtube_gold_100_2026_12): the owner's request of
# 6 Dec 2026. The books trade forward from their activation, flat at the start, entering only on fresh bars like
# the other channel books; nothing before it is back-filled.
YG100_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_YG100_START", "2026-12-09T23:00:00+00:00")).timestamp())
YG100_START_DATE = min(datetime.fromtimestamp(YG100_START_T, IST).date(), datetime.fromtimestamp(YG100_START_T, timezone.utc).date())
# Gold scalping list (catalog.YGS_STRATEGIES; backend/research/youtube_gold_scalp_2026_12): the owner's 100-video list of
# 10 Dec 2026, read in sets. Each set's books trade forward from that set's activation (PREMIUM_YGS_START_<set>),
# flat at the start, entering only on fresh bars like the other channel books; nothing before it is back-filled.
YGS_STARTS = {
    1: int(datetime.fromisoformat(os.getenv("PREMIUM_YGS_START_1", "2026-12-10T17:40:00+00:00")).timestamp()),
    2: int(datetime.fromisoformat(os.getenv("PREMIUM_YGS_START_2", "2026-12-10T19:00:00+00:00")).timestamp()),
    6: int(datetime.fromisoformat(os.getenv("PREMIUM_YGS_START_6", "2026-12-11T18:30:00+00:00")).timestamp()),
    7: int(datetime.fromisoformat(os.getenv("PREMIUM_YGS_START_7", "2026-12-11T18:30:00+00:00")).timestamp()),
    8: int(datetime.fromisoformat(os.getenv("PREMIUM_YGS_START_8", "2026-12-13T18:45:00+00:00")).timestamp()),
}


def ygs_start(set_no: int):
    """(start epoch, start date) of a gold scalping list set (the date as the other sources count it)."""
    t = YGS_STARTS.get(set_no) or YGS_STARTS[1]
    return t, min(datetime.fromtimestamp(t, IST).date(), datetime.fromtimestamp(t, timezone.utc).date())
# Version 2 (catalog.YC6_STRATEGIES; backend/research/youtube_v2_2026_11): the owner's 100-channel Indian list,
# flat until this minute, then every book trades forward on real data (no backtests, the owner's instruction).
YC6_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_YC6_START", "2026-12-02T03:30:00+00:00")).timestamp())
YC6_START_DATE = min(datetime.fromtimestamp(YC6_START_T, IST).date(), datetime.fromtimestamp(YC6_START_T, timezone.utc).date())
# Version 2, batch 2 (catalog.YC6B_IDS; backend/research/youtube_v2_stocks_2026_12): the owner's 100-channel Indian
# stock-intraday list (list J), flat until this minute, then forward on real data (no backtests, the owner's instruction).
YC6B_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_YC6B_START", "2026-12-07T03:45:00Z")).timestamp())
YC6B_START_DATE = min(datetime.fromtimestamp(YC6B_START_T, IST).date(), datetime.fromtimestamp(YC6B_START_T, timezone.utc).date())
# Version 2, list G (catalog.YC6G_IDS; backend/research/youtube_v2_g_2026_12) and the list-J books coded after list J's
# release: flat until this minute, then forward on real data (no backtests, the owner's instruction).
YC6G_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_YC6G_START", "2026-12-08T03:45:00Z")).timestamp())
YC6G_START_DATE = min(datetime.fromtimestamp(YC6G_START_T, IST).date(), datetime.fromtimestamp(YC6G_START_T, timezone.utc).date())
# Version 2, wave H (catalog.YC6H_IDS): list-J / list-G strategies coded after list G's start; flat until this minute.
YC6H_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_YC6H_START", "2026-12-13T16:35:00Z")).timestamp())
YC6H_START_DATE = min(datetime.fromtimestamp(YC6H_START_T, IST).date(), datetime.fromtimestamp(YC6H_START_T, timezone.utc).date())
# Delta options (catalog.DXO; backend/research/youtube_delta_options_2026_12): option strategies from YouTube on Delta
# Exchange India's real BTC and XAUT option quotes, recorded every minute by dx_chain.py (the owner's ask of 10 Dec 2026).
# The books are flat until this minute, then trade forward; nothing before it is back-filled (no backtests).
DXO_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_DXO_START", "2026-12-10T18:00:00+00:00")).timestamp())
# The owner's second list (50 more channels, the same day): its books (catalog.DXO_LIST = 2) are flat until its own start,
# Fri 11 Dec 2026 01:15 IST (a few minutes after its deploy).
DXO_STARTS = {
    1: DXO_START_T,
    2: int(datetime.fromisoformat(os.getenv("PREMIUM_DXO2_START", "2026-12-10T19:45:00+00:00")).timestamp()),
    # List 3 (11 Dec 2026): the owner's channels 51-100 (no book yet: this start is set again at its deploy, a few minutes
    # after it).
    3: int(datetime.fromisoformat(os.getenv("PREMIUM_DXO3_START", "2026-12-12T18:30:00+00:00")).timestamp()),
    # List 4 (11 Dec 2026): list-2 videos whose missing rules the coder completed under one fixed policy (the owner's
    # "can't you add complete rules by yourself?"); flat until their own start, Sat 12 Dec 2026 01:00 IST (a few minutes
    # after their deploy).
    4: int(datetime.fromisoformat(os.getenv("PREMIUM_DXO4_START", "2026-12-11T19:30:00+00:00")).timestamp()),
}


def dxo_start(list_no: int) -> int:
    """The start of a Delta-options list's books (unix seconds)."""
    return DXO_STARTS.get(list_no) or DXO_STARTS[1]


# The history test's top 10 versions (catalog.HV; hist_versions.py): ten versions of PR-13, PL-06 and NJ-27 (the owner's
# ask of 20 Dec 2026). Flat until this minute, a few minutes after their deploy, then forward on Delta BTCUSD; nothing
# before it is back-filled.
HV_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_HV_START", "2026-12-20T18:20:00+00:00")).timestamp())
# The BX-02 top 5 versions (catalog.HV5; the owner's ask of 21 Dec 2026): flat until this minute, a few minutes after
# their deploy, then forward on Delta BTCUSD; nothing before it is back-filled.
HV5_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_HV5_START", "2026-12-20T19:25:00+00:00")).timestamp())
# TH-04 in low volatility (catalog.TH4; the owner's ask of 21 Dec 2026): flat until this minute, a few minutes after its
# deploy, then forward on Delta BTCUSD; nothing before it is back-filled.
TH4_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_TH4_START", "2026-12-21T17:55:00+00:00")).timestamp())
# The ten J08 versions (catalog.J8V; backend/research/j08_versions_2026_12; the owner's ask of 22 Dec 2026): flat until the
# NSE open of Tue 22 Dec 2026, 09:15 IST, then forward on the live NSE candles; nothing before it is back-filled.
J8V_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_J8V_START", "2026-12-22T03:45:00+00:00")).timestamp())
J8V_START_DATE = min(datetime.fromtimestamp(J8V_START_T, IST).date(), datetime.fromtimestamp(J8V_START_T, timezone.utc).date())
# Its top 20 of 500 more versions (catalog.TH4V; the owner's ask of 22 Dec 2026): flat until this minute, a few minutes
# after their deploy, then forward on Delta BTCUSD; nothing before it is back-filled.
TH4V_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_TH4V_START", "2026-12-21T20:00:00+00:00")).timestamp())
# The SF0451 versions (catalog.CCI; cci_versions.py; the owner's ask of 22 Dec 2026): flat until this minute, a few minutes
# after their deploy, then forward on Delta XAUTUSD, weekends too; nothing before it is back-filled.
CCI_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_CCI_START", "2026-12-21T20:00:00+00:00")).timestamp())
# The eight more of them (catalog.CCI2_IDS; the owner's ask of 24 Dec 2026): the same rules, flat until a minute of their own.
CCI2_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_CCI2_START", "2026-12-24T12:40:00+00:00")).timestamp())
# PR-12 with the daily trend (catalog.PR12T; pr12_trend.py; the owner's "do it" of 24 Dec 2026): flat until this minute, a few
# minutes after its deploy, then forward on Delta XAUTUSD in PR-12's own hours; nothing before it is back-filled.
PR12T_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_PR12T_START", "2026-12-24T16:00:00+00:00")).timestamp())
# The gold leaderboard's originals, versions and groups (catalog.G56; gold_versions.py; the owner's ask of 24 Dec 2026): flat
# until this minute, a few minutes after their deploy, then forward on Delta XAUTUSD; nothing before it is back-filled.
G56_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_G56_START", "2026-12-24T16:30:00+00:00")).timestamp())
# The four 4-hour originals added to them (catalog.G56B_IDS; the owner's ask of 25 Dec 2026): the same, from their own minute.
G56B_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_G56B_START", "2026-12-25T07:00:00+00:00")).timestamp())
# The originals of them that still had no account (catalog.G56C_IDS; the owner's ask of 30 Dec 2026): the same, from their own minute
# (Fri 1 Jan, 16:30 IST).
G56C_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_G56C_START", "2027-01-01T11:00:00+00:00")).timestamp())
# The 400 tuned gold versions (catalog.TUNED; gold_tuned.py; the owner's ask of 24 Dec 2026): flat until this minute, a few
# minutes after their deploy, then forward on Delta XAUTUSD; nothing before it is back-filled.
TUNED_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_TUNED_START", "2026-12-24T17:35:00+00:00")).timestamp())
# The 50 best of them at 10x (catalog.TUNED10, the owner's second ask of 24 Dec 2026): the same, from their own minute.
TUNED10_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_TUNED10_START", "2026-12-24T18:35:00+00:00")).timestamp())
# The gold futures strategies from YouTube at 10x (catalog.GOLDFUT; gold_futures.py; the owner's ask of 25 Dec 2026): the opening of
# their first gold day, 18:00 New York on Sunday 27 Dec = Mon 28 Dec 04:30 IST (COMEX is shut on 25 Dec); nothing before it is back-filled.
GOLDFUT_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_GOLDFUT_START", "2026-12-27T23:00:00+00:00")).timestamp())
# The gold month's top 20 at 10x (catalog.GOLD20; gold_top20.py; the owner's ask of 25 Dec 2026): flat until this minute, a few minutes
# after their deploy, then forward on Delta XAUTUSD; nothing before it is back-filled.
GOLD20_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_GOLD20_START", "2026-12-25T07:00:00+00:00")).timestamp())
# ND-186 and 27 of its 500 versions (catalog.ND186; nd186_versions.py; the owner's ask of 24 Dec 2026): flat until this
# minute, then forward on the recorded NIFTY option chain; nothing before it is back-filled.
ND186_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_ND186_START", "2026-12-24T07:20:00+00:00")).timestamp())
ND186_START_DATE = datetime.fromtimestamp(ND186_START_T, IST).date()
# The daily-win scalps (catalog.DW; dw_scalps.py; the owner's ask of 24 Dec 2026): flat until the next NSE session opens (Mon
# 28 Dec, 09:15 IST), then forward on real quotes; nothing before it is back-filled.
DW_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_DW_START", "2026-12-28T03:45:00+00:00")).timestamp())
DW_START_DATE = datetime.fromtimestamp(DW_START_T, IST).date()
# The NIFTY option strategies from YouTube videos (catalog.NV; nifty_videos.py; the owner's asks of 24 and 25 Dec 2026): flat until the
# next NSE session opens (Mon 28 Dec, 09:15 IST), then forward on real quotes; nothing before it is back-filled.
NV_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_NV_START", "2026-12-28T03:45:00+00:00")).timestamp())
NV_START_DATE = datetime.fromtimestamp(NV_START_T, IST).date()
# The NIFTY option-buying strategies from new YouTube videos (catalog.NB; the package yt200; the owner's ask of 27 Dec 2026): flat until the next NSE
# session opens (Mon 28 Dec, 09:15 IST), then forward on real quotes; nothing before it is back-filled, and an order this desk comes more than
# NB_LATE_S late for is not taken.
NB_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_NB_START", "2026-12-28T03:45:00+00:00")).timestamp())
NB_START_DATE = datetime.fromtimestamp(NB_START_T, IST).date()
NB_LATE_S = 1200
# The next hundred of that set, NB-401 to NB-500 (the owner's ask of 28 Dec 2026): on the desk since that evening, flat until the next NSE session opens
# (Tue 29 Dec, 09:15 IST); nothing before it is back-filled.
NB5_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_NB5_START", "2026-12-29T03:45:00+00:00")).timestamp())


def nb_start(acct: str) -> int:
    """when an account of that set starts (epoch seconds)"""
    return NB5_START_T if acct > "NB-400" else NB_START_T


# Ten NIFTY option-buying scalps from new YouTube videos (catalog.NSC; the package nscalp; the owner's ask of 27 Dec 2026): flat until Mon 28 Dec 2026,
# 09:15 IST, then forward on real quotes; nothing before it is back-filled, and an order this desk comes more than NSC_LATE_S late for is not taken.
NSC_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_NSC_START", "2026-12-28T03:45:00+00:00")).timestamp())
NSC_START_DATE = datetime.fromtimestamp(NSC_START_T, IST).date()
NSC_LATE_S = 1200
# The 665 strategies of the 592 NIFTY option videos (catalog.YN; the package yt592; the owner's ask of 26 Dec 2026): flat until the next NSE
# session opens (Mon 28 Dec, 09:15 IST), then forward on real quotes; nothing before it is back-filled, and an order this desk comes more than
# YN_LATE_S late for is not taken.
YN_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_YN_START", "2026-12-28T03:45:00+00:00")).timestamp())
YN_START_DATE = datetime.fromtimestamp(YN_START_T, IST).date()
YN_LATE_S = 1200
# The ten best of the 2,000-round NIFTY option search (catalog.R2K; nifty_top10.py; the owner's ask of 26 Dec 2026): flat until the next
# NSE session opens (Mon 28 Dec, 09:15 IST), then forward on real quotes; nothing before it is back-filled.
R2K_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_R2K_START", "2026-12-28T03:45:00+00:00")).timestamp())
R2K_START_DATE = datetime.fromtimestamp(R2K_START_T, IST).date()
# Top Grade NIFTY Options Strategies (catalog.TGN; nifty_top_grade.py; the owner's ask of 26 Dec 2026): flat until the next NSE session opens (Mon
# 28 Dec, 09:15 IST), then forward on real quotes; nothing before it is back-filled.
TGN_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_TGN_START", "2026-12-28T03:45:00+00:00")).timestamp())
TGN_START_DATE = datetime.fromtimestamp(TGN_START_T, IST).date()
# Steady NIFTY Strategies (catalog.NST; nifty_steady.py; the owner's ask of 29 Dec 2026): flat until the next NSE session opens (Wed 30 Dec, 09:15
# IST), then forward on real quotes; nothing before it is back-filled.
NST_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_NST_START", "2026-12-30T03:45:00+00:00")).timestamp())
NST_START_DATE = datetime.fromtimestamp(NST_START_T, IST).date()
# The six Bitcoin option-buying versions (catalog.BOV; btc_opt_versions.py; the owner's ask of 24 Dec 2026): flat until this
# minute, a few minutes after their deploy, then forward on Delta's recorded BTC option quotes; nothing before it is back-filled.
BOV_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_BOV_START", "2026-12-24T15:00:00+00:00")).timestamp())
# The same six at Rs 50,000 and 10x (their -10X accounts; the owner's ask of 25 Dec 2026): flat until this minute, then likewise.
BOV10_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_BOV10_START", "2026-12-25T08:30:00+00:00")).timestamp())
# Twelve more Bitcoin option buyers of the same study (catalog.BOW; btc_opt_web.py; the owner's ask of 24 Dec 2026): flat until
# this minute, a few minutes after their deploy, then forward on the same quotes; nothing before it is back-filled.
BOW_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_BOW_START", "2026-12-24T17:30:00+00:00")).timestamp())
# The five slower "Triple T" versions on BTCUSD and ETHUSD, normal and at 10x (catalog.TTT; triple_t.py; the owner's ask of 25 Dec 2026):
# flat until this minute, a few minutes after their deploy, then forward on Delta's candles; nothing before it is back-filled.
TTT_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_TTT_START", "2026-12-25T07:00:00+00:00")).timestamp())
# The sixty bitcoin strategies from YouTube (catalog.BYT; btc_youtube.py; the owner's ask of 25 Dec 2026): flat until this minute, a few minutes
# after their deploy, then forward on Delta's candles; nothing before it is back-filled.
BYT_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_BYT_START", "2026-12-25T18:30:00+00:00")).timestamp())
# The other 75 bitcoin strategies from YouTube, exactly as taught (catalog.BYM; btc_youtube_more.py; the owner's ask of 26 and 30 Dec 2026): flat until
# this minute (Fri 1 Jan 2027, 16:30 IST), then forward on Delta's candles; nothing before it is back-filled.
BYM_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_BYM_START", "2027-01-01T11:00:00+00:00")).timestamp())
# TRL-10, the hourly bitcoin sell from The Trade Room's live streams (catalog.TRL; trade_room.py; the owner's ask of 26 Dec 2026): flat until this
# minute, a few minutes after its deploy, then forward on Delta's candles; nothing before it is back-filled.
TRL_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_TRL_START", "2026-12-26T13:30:00+00:00")).timestamp())
# The BTC Top Grades accounts, ten at normal size and the same ten at 10x (catalog.BTG; btc_top_grades.py; the owner's ask of 26 Dec 2026): flat
# until this minute, a few minutes after their deploy, then forward on Delta's candles; nothing before it is back-filled.
BTG_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_BTG_START", "2026-12-26T18:15:00+00:00")).timestamp())
# The two hundred bitcoin strategies from YouTube and the ten versions of each (catalog.YV; the package btc200; the owner's ask of 27 Dec 2026): all
# flat until one minute, a few minutes after their deploy, then forward on Delta's candles; nothing before it is back-filled.
from btc200.start import START_T as YV_START_T  # noqa: E402
# The accounts #11 to #20 of the BTC futures search (catalog.BTF; the package btc_fut20; the owner's ask of 29 Dec 2026): flat until one minute, a few
# minutes after their deploy, then forward on Delta's candles; nothing before it is back-filled. Their own job runs them (btc_fut20/desk.py).
from btc_fut20.start import START_T as BTF_START_T  # noqa: E402
# The twenty best accounts of the same search after round 2,500 (catalog.BT25; the package btc_fut25; the owner's ask of 29 Dec 2026): the same way, with a
# start and a job of their own (btc_fut25/desk.py).
from btc_fut25.start import START_T as BT25_START_T  # noqa: E402
# The twenty best accounts of that search after round 2,750 (catalog.BT27; the package btc_fut27; the owner's ask of 30 Dec 2026): the same way again.
from btc_fut27.start import START_T as BT27_START_T  # noqa: E402
# The twenty best accounts of that search after round 3,000 (catalog.BT30; the package btc_fut30; the owner's ask of 30 Dec 2026): the same way again.
from btc_fut30.start import START_T as BT30_START_T  # noqa: E402
# The twenty best accounts of that search after round 3,050 (catalog.BT305; the package btc_fut305; the owner's ask of 30 Dec 2026): the same way again.
from btc_fut305.start import START_T as BT305_START_T  # noqa: E402
# The twenty best accounts of that search after round 4,000 (catalog.BT40; the package btc_fut40; the owner's ask of 30 Dec 2026): the same way again.
from btc_fut40.start import START_T as BT40_START_T  # noqa: E402
# The twenty best accounts of that search after round 4,250 (catalog.BT425; the package btc_fut425; the owner's ask of 30 Dec 2026): the same way again.
from btc_fut425.start import START_T as BT425_START_T  # noqa: E402
# The 84 bitcoin scalps of the study "45 winning days" (catalog.B45; the package btc_scalps; 1 Jan 2027): flat until this minute, nothing before it is
# back-filled. Their own job (btc_scalps/scalps.sh) reads the same file, and the same variable from this container's settings.
from btc_scalps.start import START_T as B45_START_T  # noqa: E402


# The High Grade Strategies, ten accounts of NSE shares held for days (catalog.HG; high_grade.py; the owner's ask of 26 Dec 2026): flat until the next
# session opens (Mon 28 Dec, 09:15 IST), then forward on NSE's official daily prices; nothing before it is back-filled.
HG_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_HG_START", "2026-12-28T03:45:00+00:00")).timestamp())
# The ten Top Performers BTC Options Backtesting accounts (catalog.TPO; btc_opt_teams.py; the owner's ask of 27 Dec 2026): flat until this minute, a
# few minutes after their deploy, then forward on Delta's recorded quotes; nothing before it is back-filled.
TPO_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_TPO_START", "2026-12-26T19:38:00+00:00")).timestamp())
# The Top 50 BTC Options accounts (catalog.TBO; the package btc_top50; the owner's ask of 29 Dec 2026): flat until one minute, a few minutes after their
# deploy, then forward on Delta's recorded quotes; nothing before it is back-filled. Their own job runs them (btc_top50/desk.py).
from btc_top50.start import START_T as TBO_START_T  # noqa: E402
# The Top 20 BTC Options, Round 117 accounts (catalog.BO117; the package btc_r117; the owner's ask of 30 Dec 2026): flat until one minute, a few minutes
# after their deploy, then forward on Delta's recorded quotes; nothing before it is back-filled. Their own job runs them (btc_r117/desk.py).
from btc_r117.start import START_T as BO117_START_T  # noqa: E402
# The Top 20 BTC Options, Round 123 accounts (catalog.BO123; the package btc_r123; the owner's ask of 31 Dec 2026): flat until one minute, a few minutes
# after their deploy, then forward on Delta's recorded quotes; nothing before it is back-filled. Their own job runs them (btc_r123/desk.py).
from btc_r123.start import START_T as BO123_START_T  # noqa: E402
# The thirteen Bitcoin option strategies of the study of 142 YouTube videos, as taught (catalog.BYO; btc_yt_opts.py; the owner's ask of 30 Dec 2026): flat
# until this minute (Fri 1 Jan 2027, 16:30 IST), a few minutes after their deploy, then forward on Delta's recorded quotes; nothing before it is back-filled.
BYO_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_BYO_START", "2027-01-01T11:00:00+00:00")).timestamp())
# The High Grade Gold accounts (catalog.HGG; high_grade_gold.py; the owner's ask of 26 Dec 2026): flat until gold's next trading day opens
# (Mon 28 Dec, 04:30 IST), then forward on Delta's XAUTUSD; nothing before it is back-filled.
HGG_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_HGG_START", "2026-12-27T23:00:00+00:00")).timestamp())
# Accounts 11 to 20 of the same set (catalog.HGG_MORE; high_grade_gold_more.py; the owner's ask of 29 Dec 2026): flat until this minute, then likewise.
HGG_MORE_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_HGG_MORE_START", "2026-12-29T16:30:00+00:00")).timestamp())
# Accounts 21 to 40 of the same set: the twenty best of round 2,405 (catalog.HGG_R2405; high_grade_gold_r2405.py; the owner's ask of 30 Dec 2026), likewise.
HGG_R2405_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_HGG_R2405_START", "2026-12-29T20:30:00+00:00")).timestamp())
# Accounts 41 to 60 of the same set: the twenty best of round 2,550 (catalog.HGG_R2550; high_grade_gold_r2550.py; the owner's ask of 30 Dec 2026), likewise.
HGG_R2550_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_HGG_R2550_START", "2026-12-30T04:00:00+00:00")).timestamp())
# Accounts 61 to 80 of the same set: the twenty best of round 3,450 (catalog.HGG_R3450; high_grade_gold_r3450.py; the owner's ask of 30 Dec 2026), likewise.
HGG_R3450_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_HGG_R3450_START", "2026-12-30T18:00:00+00:00")).timestamp())
# Accounts 81 to 100 of the same set: the twenty best of round 3,550 (catalog.HGG_R3550; high_grade_gold_r3550.py; the owner's ask of 30 Dec 2026), likewise.
HGG_R3550_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_HGG_R3550_START", "2026-12-30T19:30:00+00:00")).timestamp())
# The Stocks Intraday Top 10, ten accounts of NSE shares inside the session, no leverage (catalog.SIT; stocks_top.py; the owner's ask of 27 Dec 2026):
# flat until the next session opens (Mon 28 Dec, 09:15 IST), then forward on the app's live 5-minute candles; nothing before it is back-filled.
SIT_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_SIT_START", "2026-12-28T03:45:00+00:00")).timestamp())
# The five Cupid strategies on the share itself (catalog.CUP; cupid_share.py; the owner's ask of 27 Dec 2026): flat until the next session opens
# (Mon 28 Dec, 09:15 IST), then forward on the app's live 5-minute candles and NSE's official days; nothing before it is back-filled.
CUP_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_CUP_START", "2026-12-28T03:45:00+00:00")).timestamp())
# The 20 strongest shares, one account changed once a month (catalog.STRONG; strongest_shares.py; the owner's ask of 27 Dec 2026): the first list is made after
# the close of Thu 31 Dec, the first purchases are booked on Fri 1 Jan 2027; nothing before that session is back-filled.
STRONG_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_STRONG_START", "2027-01-01T03:45:00+00:00")).timestamp())
# Momentum in the NIFTY 500, five accounts changed once a month (catalog.MOM5; momentum_nifty500.py; the owner's ask of 1 Jan 2027): the first list is that of Thu
# 31 Dec 2026, the first purchases are booked on Mon 4 Jan 2027; nothing before that session is back-filled.
MOM5_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_MOM5_START", "2027-01-04T03:45:00+00:00")).timestamp())
# Top Grade 20 Strategies of 4,161 Rounds, NIFTY 50 Option Buying: the twenty highest returns of round 4,161 of the NIFTY option search (catalog.R41;
# top_grade_4161.py; the owner's ask of 30 Dec 2026): flat until the next session opens (Thu 31 Dec, 09:15 IST), then forward on the recorded quotes;
# nothing before it is back-filled.
R41_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_R41_START", "2026-12-31T03:45:00+00:00")).timestamp())
# Top Grade 20 Strategies of 4,000 Rounds, NIFTY 50 Option Buying: the twenty highest returns of round 4,000 of the NIFTY option search (catalog.R40;
# top_grade_4000.py; the owner's ask of 30 Dec 2026): flat until the next session opens (Thu 31 Dec, 09:15 IST), then forward on the recorded quotes;
# nothing before it is back-filled.
R40_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_R40_START", "2026-12-31T03:45:00+00:00")).timestamp())
# NIFTY Scalps, round 270: the twenty best strategies after round 270 of the search for +10% a day (catalog.NS270; nifty_scalps270.py; the owner's ask of
# 30 Dec 2026): flat until the next session opens (Thu 31 Dec, 09:15 IST), then forward on the recorded quotes; nothing before it is back-filled.
NS270_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_NS270_START", "2026-12-31T03:45:00+00:00")).timestamp())
# Top Grade 20 Strategies of 3,000 Rounds, NIFTY 50 Option Buying: the twenty highest returns of round 3,000 of the NIFTY option search (catalog.R30;
# top_grade_3000.py; the owner's ask of 30 Dec 2026): flat until the next session opens (Wed 30 Dec, 09:15 IST), then forward on the recorded quotes;
# nothing before it is back-filled.
R30_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_R30_START", "2026-12-30T03:45:00+00:00")).timestamp())
# Top Grade 20 Strategies of 2,850 Rounds, NIFTY 50 Option Buying: the twenty highest returns of round 2,850 of the NIFTY option search (catalog.R28;
# top_grade_2850.py; the owner's ask of 30 Dec 2026): flat until the next session opens (Wed 30 Dec, 09:15 IST), then forward on the recorded quotes;
# nothing before it is back-filled.
R28_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_R28_START", "2026-12-30T03:45:00+00:00")).timestamp())
# Top Grade 20 Strategies of 2,750 Rounds, NIFTY 50 Option Buying: the twenty highest returns of round 2,750 of the NIFTY option search (catalog.R27;
# top_grade_2750.py; the owner's ask of 30 Dec 2026): flat until the next session opens (Wed 30 Dec, 09:15 IST), then forward on the recorded quotes;
# nothing before it is back-filled.
R27_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_R27_START", "2026-12-30T03:45:00+00:00")).timestamp())
# Top Grade 20 Strategies of 2,500 Rounds, NIFTY 50 Option Buying: the twenty highest returns of round 2,500 of the NIFTY option search (catalog.R25;
# top_grade_2500.py; the owner's ask of 29 Dec 2026): flat until the next session opens (Wed 30 Dec, 09:15 IST), then forward on the recorded quotes;
# nothing before it is back-filled.
R25_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_R25_START", "2026-12-30T03:45:00+00:00")).timestamp())
# NIFTY Scalps, round 100: the ten best versions of the 60 NIFTY scalps after 100 rounds of the search (catalog.NS100; nifty_scalps100.py; the owner's ask
# of 30 Dec 2026): flat until the next session opens (Wed 30 Dec, 09:15 IST), then forward on the recorded quotes; nothing before it is back-filled.
NS100_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_NS100_START", "2026-12-30T03:45:00+00:00")).timestamp())
# Top Graded Strategies, NIFTY Scalping Round 50: the twenty highest returns of the 2,000-round NIFTY option search (catalog.TGS; top_graded_scalps.py; the
# owner's ask of 29 Dec 2026): flat until the next session opens (Wed 30 Dec, 09:15 IST), then forward on the recorded quotes; nothing before it is back-filled.
TGS_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_TGS_START", "2026-12-30T03:45:00+00:00")).timestamp())
# NIFTY Scalps Top 50, the best versions of the NIFTY scalps after a search of 50 rounds (catalog.NS50; nifty_scalps50.py; the owner's ask of 29 Dec 2026):
# flat until the next session opens (Tue 29 Dec, 09:15 IST), then forward on the recorded NIFTY option quotes; nothing before it is back-filled.
NS50_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_NS50_START", "2026-12-29T03:45:00+00:00")).timestamp())
# ... and the other ten of the 60 (NS50-51 to NS50-60, the owner's ask of the evening of 29 Dec 2026): from the session after it (Wed 30 Dec, 09:15 IST).
NS50B_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_NS50B_START", "2026-12-30T03:45:00+00:00")).timestamp())
# The last 14 NIFTY option strategies of the 75 from YouTube videos (catalog.NVR; nifty_rest.py; the owner's ask of 30 Dec 2026): flat until the session of Mon 4 Jan 2027
# opens, 09:15 IST, then forward on the recorded NIFTY option quotes; nothing before it is back-filled. nifty_rest_job/rest.sh states the same day.
NVR_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_NVR_START", "2027-01-04T03:45:00+00:00")).timestamp())
# The twenty highest-return strategies after round 1,000 and after round 1,900 of the 2,000-round NIFTY option search (catalog.R1000 and R1900;
# nifty_rounds.py; the owner's ask of the evening of 29 Dec 2026): flat until the next session opens (Thu 31 Dec, 09:15 IST), then forward on the recorded
# NIFTY option quotes; nothing before it is back-filled. nifty_rounds_job/rounds.sh states the same day.
NR_START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_NR_START", "2026-12-31T03:45:00+00:00")).timestamp())

# The fifty gold option buyers on Delta (catalog.GOB; the package gold_options50; the owner's ask of 29 Dec 2026): flat until gold's next trading day opens
# (Tue 29 Dec, 04:30 IST), then forward on Delta's recorded quotes; nothing before it is back-filled.
from gold_options50.start import START_T as GOB_START_T  # noqa: E402
# The ten gold option buyers of round 70 (catalog.GR70; the package gold_options70; the owner's ask of 30 Dec 2026): flat until one minute, a few minutes
# after the deploy, then likewise.
from gold_options70.start import START_T as GR70_START_T  # noqa: E402
# The twenty gold option buyers of round 246 (catalog.GR246; the package gold_options246; the owner's ask of 30 Dec 2026): likewise.
from gold_options246.start import START_T as GR246_START_T  # noqa: E402
# The twenty gold option buyers of round 266 (catalog.GR266; the package gold_options266; the owner's ask of 31 Dec 2026): likewise.
from gold_options266.start import START_T as GR266_START_T  # noqa: E402

MONGO_URL = os.getenv("FACTORY_MONGO_URL", "").strip()
MONGO_DB = os.getenv("PREMIUM_MONGO_DB", "alpha_engine_premium")
DATA = Path(os.getenv("PREMIUM_DATA_DIR", "/data/premium"))
INTRADAY = Path(os.getenv("INTRADAY_DATA_DIR", "/data/intraday"))
BACKEND = os.getenv("PREMIUM_BACKEND_URL", "http://backend:8080").rstrip("/")
APP_SECRET = os.getenv("APP_SHARED_SECRET", "").strip()

# A session's bars are final (Angel's candles have replaced the stream's) by this time in the evening.
NSE_FINAL_HHMM = "17:30"
WARM_SESSIONS = {"index": 60, "global": 30, "stocks": 30}
DAILY_WARM_DAYS = 700           # calendar days before the first paper day, for the 200-day averages


def now_ist() -> datetime:
    return datetime.now(IST)


def now_ny() -> datetime:
    return datetime.now(NY)
