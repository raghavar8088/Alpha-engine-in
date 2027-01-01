"""The paper record of the channels of Telegram Live Trading, for comparison on its page. Read only, no order, no network.

The Telegram signals module's own job (a container of its own, every 5 minutes) gives every signal a paper trade of
Rs 10 lakh: equal parts at the targets, the stop loss sells everything, the rest is closed at the end of the day, costs
taken off. It writes one packed file for each list into the intraday volume; 4.jpg is its option-buying list: JSON,
gzip, base64 (the name is the route's, telegram_signals.get_image). Calls: "c" = channel, "x" = the paper trade with
"s" (tp, sl, end = closed), "pl" = percent of the money, "xt" = when it closed.
"""

from __future__ import annotations

import asyncio
import base64
import gzip
import json
import logging
import os
import time
from pathlib import Path

logger = logging.getLogger("telegram_live")

FILE = Path(os.getenv("TELEGRAM_LISTS_DIR", "/data/intraday/telegram_signals")) / "4.jpg"
TTL_S = 300.0
CAPITAL = 1_000_000                      # Rs for each signal
CLOSED = ("tp", "sl", "end")

_cache: dict = {"at": -1e9, "data": {}}


def _read() -> dict:
    return json.loads(gzip.decompress(base64.b64decode(FILE.read_bytes())))


def _records(d: dict) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for c in d.get("calls") or []:
        x = c.get("x") or {}
        if x.get("s") not in CLOSED or x.get("pl") is None or not c.get("c"):
            continue
        r = out.setdefault(c["c"], {"trades": 0, "wins": 0, "sum": 0.0, "days": set()})
        r["trades"] += 1
        r["wins"] += 1 if x["pl"] > 0 else 0
        r["sum"] += float(x["pl"])
        r["days"].add(str(x.get("xt") or x.get("et") or c.get("t"))[:10])
    for u, r in out.items():
        days, total = sorted(r.pop("days")), r.pop("sum")
        r.update(win_rate=round(r["wins"] / r["trades"] * 100, 1), avg_pct=round(total / r["trades"], 2),
                 net_pnl=round(total / 100 * CAPITAL, 2), days=len(days), **{"from": days[0], "to": days[-1]},
                 source=f"Telegram signals, paper: Rs 10 lakh a signal, equal parts at the targets, last "
                        f"{d.get('days') or 30} days")
    return out


async def records() -> dict[str, dict]:
    """{channel: {trades, wins, win_rate, avg_pct, net_pnl (Rs), days, from, to, source}}; a channel without a closed
    paper trade is missing. The last good answer stays when the file cannot be read; {} when there never was one."""
    if time.monotonic() - _cache["at"] < TTL_S:
        return _cache["data"]
    try:
        _cache["data"] = _records(await asyncio.to_thread(_read))
    except Exception as exc:  # noqa: BLE001 - only a comparison on the page
        logger.warning("[telegram_live] paper records unavailable: %s: %s", type(exc).__name__, str(exc)[:120])
    _cache["at"] = time.monotonic()
    return _cache["data"]
