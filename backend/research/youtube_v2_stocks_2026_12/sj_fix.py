"""Hand checks of list J's channel search (5 Dec 2026): where the top-scored channel was not the one the owner listed, the
right one from the candidates (or a later search) is set here, with why. Re-runnable; prints what it changed.

    python -I sj_fix.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
HERE = Path(__file__).resolve().parent
F = HERE / "registry" / "channels.json"

FIX = {
    "lemonn": ("UCS_V5I7u0rlYwDqhbXAqKZg", "Lemonn", "the broking app's channel; the top score was a comedy channel"),
    "kotaksecurities": ("UCw_Ou1dfOjPVGNppYGcO9rg", "Kotak Neo", "Kotak Securities' main channel is now Kotak Neo (SEBI name Kotak Securities); Kotak Stockshaala is its education channel"),
    "daytradertelugu2": ("UC0jB9fB5gzCplA3-2pGw6ag", "DAY TRADER తెలుగు 2.0", "the 2.0 channel the owner named, not the original DAY TRADER తెలుగు"),
    "tradingsecretsmalayalam": ("UCuHIJJUyDfoaMccXhdFPllA", "Trading Secrets", "the Malayalam channel of that name"),
    "marathitrader": ("UCervDBcFnjW4m4xVBfUBiuQ", "Marathi trader2.0", "the exact name the owner listed"),
    "dhanmarathi": ("UClB7jp7tFCNaLdY3dzRNciw", "Dhan Marathi", "Dhan's Marathi channel (same About text as Dhan); the top score was DhanNiti, another channel"),
    "askdineshkumar": ("UCC5woO3TpZsfl4lTIaiDfaQ", "ADK WEALTH ( CPR TRADING )", "its About links askdineshkumar.com; the exact-name channels are empty"),
    "sahi": ("UCnXgTaubYLjp6q_ZDy4LyJg", "SAHI", "the trading platform's channel; the top score was a food channel"),
    "tradingindia": ("UC2rrJOBf9hafmB66kjofTGg", "Trading India", "found by the video search (its momentum stock-selection video); the channel search had returned Trading Cafe India"),
    "alicebluetamil": ("UCWqvrHrLyHc81zr-xXZupIw", "Alice Blue Tamil", "found by the video search: its 'ORB Strategy in Tamil' video is the owner's pointer"),
}
UNSURE = {
    "tradersgurukul": "only small channels of that name; the video search decides",
    "kannadasharemarket": "no channel named exactly Kannada Share Market; 'Share Market In Kannada' is the nearest",
    "sharemarketmarathi": "two channels named Share Market Marathi; the video search decides",
    "stockmarkettelugu": "no channel named exactly Stock Market Telugu; the video search decides",
}


def main() -> None:
    reg = json.loads(F.read_text(encoding="utf-8"))
    for k, (cid, title, why) in FIX.items():
        r = reg[k]
        if r.get("pick") != cid:
            print(f"{k}: {r.get('pick_title')!r} -> {title!r}")
        r.update(pick=cid, pick_title=title, sure=True, checked=True, fix=why)
    for k, why in UNSURE.items():
        reg[k].update(sure=False, unsure=why)
    F.write_text(json.dumps(reg, indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
