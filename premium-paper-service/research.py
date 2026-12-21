"""The studies' own modules, imported rather than copied: a paper trade is produced by the code that produced
the backtest. In the image they sit at /app/backend/research/<study>/, the same relative place as in the repo."""

from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path

ROOT = Path(os.getenv("PREMIUM_REPO_ROOT") or Path(__file__).resolve().parents[1])
RESEARCH = ROOT / "backend" / "research"
sys.path.insert(0, str(RESEARCH / "youtube_top20_2026_11"))
sys.path.insert(0, str(RESEARCH / "booming_bulls_2026_11"))
sys.path.insert(0, str(RESEARCH / "crypto_playlist_2026_11"))
sys.path.insert(0, str(RESEARCH / "youtube_channels11_2026_11"))
sys.path.insert(0, str(RESEARCH / "youtube_channels20_2026_11"))

import bb_engine as BE  # noqa: E402
import bb_markets as BM  # noqa: E402
import bb_strategies as BS  # noqa: E402
import yt_engine as YE  # noqa: E402
import yt_markets as YM  # noqa: E402
import yt_strategies as YS  # noqa: E402
import cp_markets as CPM  # noqa: E402
import cp_strategies as CS  # noqa: E402
import yc_run as YCR  # noqa: E402
import yc_strategies as YCS  # noqa: E402
import zc_strategies as ZCS  # noqa: E402,F401  (adds the 20-channel strategies to YCS.STRATEGIES)
sys.path.insert(0, str(RESEARCH / "youtube_intraday4_2026_11"))
sys.path.insert(0, str(RESEARCH / "youtube_shortlist_2026_11"))
import ze_strategies as ZES  # noqa: E402,F401  (adds the channel-shortlist strategies to YCS.STRATEGIES)
sys.path.insert(0, str(RESEARCH / "youtube_traderoom_2026_11"))
import zt_strategies as ZTS  # noqa: E402,F401  (adds The Trade Room strategies to YCS.STRATEGIES)
sys.path.insert(0, str(RESEARCH / "youtube_gold_2026_11"))
import zg_strategies as ZGS  # noqa: E402,F401  (adds the gold channels 21-40 strategies to YCS.STRATEGIES)
sys.path.insert(0, str(RESEARCH / "youtube_index_v2_2026_12"))
import iv_strategies as IVS  # noqa: E402,F401  (adds the Index option buying Version 2 strategies to YCS.STRATEGIES)
sys.path.insert(0, str(RESEARCH / "youtube_gold_v2_2026_11"))
import gv_strategies as GVS  # noqa: E402,F401  (adds the Gold Version 2 strategies to YCS.STRATEGIES)
sys.path.insert(0, str(RESEARCH / "youtube_gold_50_2026_12"))
import g50_strategies as G50S  # noqa: E402,F401  (adds the YouTube 50 gold strategies to YCS.STRATEGIES)
sys.path.insert(0, str(RESEARCH / "youtube_gold_100_2026_12"))
import g100_strategies as G100S  # noqa: E402,F401  (adds the YouTube 100 gold strategies to YCS.STRATEGIES)
sys.path.insert(0, str(RESEARCH / "youtube_gold_scalp_2026_12"))
import gsc_strategies as GSCS  # noqa: E402,F401  (adds the gold scalping list's strategies to YCS.STRATEGIES)
sys.path.insert(0, str(RESEARCH / "youtube_v2_2026_11"))
import v2_strategies as V2S  # noqa: E402,F401  (adds the Version 2 strategies to YCS.STRATEGIES)
sys.path.insert(0, str(RESEARCH / "youtube_v2_stocks_2026_12"))
import sj_strategies as SJS  # noqa: E402,F401  (adds Version 2 batch 2, list J, to YCS.STRATEGIES)
sys.path.insert(0, str(RESEARCH / "youtube_v2_g_2026_12"))
import sg_strategies as SGS  # noqa: E402,F401  (adds Version 2 list G to YCS.STRATEGIES)
sys.path.insert(0, str(RESEARCH / "j08_versions_2026_12"))
import jv_strategies as JVS  # noqa: E402,F401  (adds the ten versions of J08-04 and J08-03 to YCS.STRATEGIES)
YM.SPLITS.setdefault("ETHUSD", YM.SPLITS["BTCUSD"])      # DR-04 trades ether (Delta ETHUSD) through the same engine
YM.SPLITS.setdefault("AAPL", YM.SPLITS["NAS100"])      # QN-01 trades Apple: the engine labels every day by its
#   study split and the top-20 table has no Apple row - without this every QN-01 cycle failed with KeyError 'AAPL'
#   (29 Nov 2026). Apple keeps the Nasdaq 100's New York session dates; the paper desk never reads the splits.
YM.COSTS.setdefault("ETHUSD", CPM.BTC_COST)                # as bitcoin: the same Delta fee and slippage model

_spec = importlib.util.spec_from_file_location("ii_data", ROOT / "backend" / "app" / "services" / "index_intraday" / "data.py")
II = importlib.util.module_from_spec(_spec)     # the app's own index-minute cleaner, without importing the app
sys.modules["ii_data"] = II
_spec.loader.exec_module(II)
