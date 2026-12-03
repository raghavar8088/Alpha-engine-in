"""Batch 2 triage (counts only, nothing judged): for each picked video with saved captions, how densely its transcript
speaks in rule words - stops, targets, entries, exits, timeframes, indicator settings, clock times, points and
percentages - so the densest are read first. Reads the Hindi captions in their Latin-letter form.
    python -I iv_triage.py [picks file=catalogue/picks_S5.tsv]
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import iv_quotes as Q  # noqa: E402

RULE = re.compile(r"\b(stop ?loss|stoploss|stopalos|sl|target|taaraget|entry|entree|exit|egjit|ekjhit|trail\w*|trel|"
                  r"ema|iemae|emae|sma|rsi|aaraesaaaee|vwap|supertrend|supar ?trend|macd|bollinger|cpr|pivot|candle|kaindal|kendal|"
                  r"minute|minat|minit|point|pvaaint|poeet|percent|parasent\w*|high|haaee|low|lo|break\w*|brek\w*|cross\w*|kros\w*)\b", re.I)
NUM = re.compile(r"\b\d{1,2}[:.]\d{2}\b|\b\d+(\.\d+)?\s?(%|points?|minutes?|minat|pvaaints?)\b", re.I)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    picks = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "catalogue" / "picks_S5.tsv"
    rows = []
    for line in picks.read_text(encoding="utf-8").splitlines()[1:]:
        c = line.split("\t")
        if len(c) < 4:
            continue
        v = c[0]
        try:
            ws, _ = Q.words(v)
        except FileNotFoundError:
            rows.append((v, 0, 0.0, 0.0, c[3][:90], "no captions"))
            continue
        text = " ".join(ws)
        n = max(len(ws), 1)
        r = len(RULE.findall(text)) * 1000 / n
        k = len(NUM.findall(text)) * 1000 / n
        rows.append((v, n, r, k, c[3][:90], ""))
    rows.sort(key=lambda x: -(x[2] + 3 * x[3]))
    for v, n, r, k, why, note in rows:
        print(f"{v}\t{n}w\trule {r:5.1f}\tnums {k:4.1f}\t{note or why}")


if __name__ == "__main__":
    main()
