"""BTC Futures, 3,050 rounds, on paper: one pass over the twenty accounts (30 Dec 2026).      python -m btc_fut305.desk

The owner's ask (30 Dec 2026): "3,052 (now): put this round top 20 strategies to paper trading in the premium strategies module". These are the twenty of
round 3,050, chosen on 25 Dec 2024 - 24 Dec 2026; they are not proven, and only the trades from start.START_T on count. Never re-tune them, never add them twice. The owner
named round 3,052. The search keeps its full list of twenty every ten rounds: this is the last one before it, and its first account has the same number of
trades and the same result as the first of round 3,052.

Rules, prices, account and pass are those of the package btc_fut20 (book.py, market.py and desk.py), unchanged. This file puts its own accounts, names and
start in their place, and has a job (b305.sh, every five minutes), a folder and a status line of its own: no set can disturb another."""

from __future__ import annotations

import json
import logging
import math
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from btc_fut20 import book as B
from btc_fut20 import desk as K
from btc_fut20 import market as M
from btc_fut305 import names as N
from btc_fut305.start import START_T

log = logging.getLogger("btc_fut305")
GROUP, SHADOW = "btc_fut305", "_b305_shadow"
IDEAS = {"A016-2": "Gap in the trend", "B090-2": "New high of many days", "B006-1": "Pullback to the average", "A040-1": "Ichimoku cloud",
         "A037-3": "Average cross, no ranges", "A011-1": "Pullback, then break", "S10": "Weekday range", "S04": "Higher or lower than days ago",
         "B104-3": "Break with volume", "A034-1": "Opening range", "S03": "Channel breakout",
         "A010-1": "Supertrend"}


def use_accounts() -> None:
    """The twenty accounts instead of the ten in the shared code."""
    rows = json.loads((Path(__file__).parent / "rows.json").read_text(encoding="utf-8"))
    number = lambda v: math.nan if v is None else math.inf if v == "inf" else v                                # noqa: E731
    B.ROWS = rows
    B.VERSIONS = [(sid, {k: number(v) for k, v in p.items()}) for sid, p in rows["versions"]]
    B.ACCOUNTS = {a["id"]: a for a in rows["accounts"]}
    B.IDEAS = {**B.IDEAS, **IDEAS}
    K.SOURCE, K.IDS, K.NAMES, K.CHANNEL, K.BOOKS = N.SOURCE, N.IDS, N.NAMES, N.CHANNEL, [f"{b}|{N.MARKET}" for b in N.IDS]
    if tuple(B.ACCOUNTS) != N.IDS or not {s for s, _ in B.VERSIONS} <= set(B.IDEAS) or (N.MARKET, N.VARIANT, N.LABEL) != (K.MARKET, K.VARIANT, K.LABEL):
        raise RuntimeError("the accounts, their names and the shared code do not belong together")


use_accounts()


def main() -> int:
    from pymongo import MongoClient
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", stream=sys.stdout)
    t0, info, error, start = time.time(), {}, None, START_T
    data, out, name = Path(os.getenv("PREMIUM_DATA_DIR", "/data/premium")), Path(os.getenv("B305_OUT", "/out")), os.getenv("PREMIUM_MONGO_DB", "alpha_engine_premium")
    if os.getenv("B305_SHADOW_START"):                                  # a trial from an earlier minute on, in a database of its own
        if not name.endswith(SHADOW):
            raise SystemExit("another start is only for a trial database")
        start = int(os.environ["B305_SHADOW_START"])
        M.LATE = int(os.getenv("B305_SHADOW_LATE", "20"))
    db = MongoClient(os.environ["FACTORY_MONGO_URL"], serverSelectionTimeoutMS=8000, maxPoolSize=2)[name]
    try:
        info = K.one_pass(db, data, out, time.time(), start)
    except Exception as exc:  # noqa: BLE001 - the page shows it; nothing was kept, the next pass does it again
        log.exception("the pass broke off")
        error = str(exc)[:300]
    took = time.time() - t0
    db.premium_meta.update_one({"_id": "status"}, {"$set": {f"groups.{GROUP}": {"at": datetime.now(timezone.utc), "ok": error is None, "seconds": round(took, 1),
                                                                                "info": info, "error": error}}}, upsert=True)
    try:
        import resource
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024
    except ImportError:
        peak = 0
    log.info("%s in %.1f s (%.1f s processor, %d MB)", info if not error else error, took, time.process_time(), peak)
    return 1 if error else 0


if __name__ == "__main__":
    sys.exit(main())
