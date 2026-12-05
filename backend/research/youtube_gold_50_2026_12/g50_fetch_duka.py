"""Dukascopy one-minute XAUUSD candles, BID and ASK, for the two spans the local gold minute cache lacks:
  2023-02-01 .. 2023-07-31   HistData kept only about half of the minutes there (bb_markets.THIN)
  2026-10-17 .. today        after the cache's last day
Source: the public datafeed, one LZMA file per UTC day and side:
  .../XAUUSD/{YYYY}/{MM-1:02d}/{DD:02d}/{BID|ASK}_candles_min_1.bi5
Each record is 24 bytes '>5if': seconds from 00:00 UTC, open, close, low, high (integers x 0.001), volume. Closed
minutes are padded with flat zero-volume candles (dropped when the bars are built). The server throttles: sequential,
about 1.2 s between requests, back-off from 20 s; each day is cached, so a run resumes where it stopped.

    python -I g50_fetch_duka.py <first> <last> [pace_s=1.2]
"""

from __future__ import annotations

import lzma
import struct
import sys
import time
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "data" / "dukascopy" / "XAUUSD"
SIDES = ("BID", "ASK")


def url(side: str, d: date) -> str:
    return f"https://datafeed.dukascopy.com/datafeed/XAUUSD/{d.year}/{d.month - 1:02d}/{d.day:02d}/{side}_candles_min_1.bi5"


def fetch_day(side: str, d: date) -> str:
    path = OUT / side / f"{d.isoformat()}.bi5"
    if path.exists():
        return "cached"
    path.parent.mkdir(parents=True, exist_ok=True)
    wait = 20.0
    for attempt in range(6):
        try:
            req = urllib.request.Request(url(side, d), headers={"User-Agent": "research-fetch/1.0"})
            raw = urllib.request.urlopen(req, timeout=60).read()
            if raw:
                lzma.decompress(raw)          # validate before caching
            path.write_bytes(raw)             # an empty file = no data that day
            return "ok" if raw else "empty"
        except urllib.error.HTTPError as e:
            if e.code == 404:
                path.write_bytes(b"")
                return "404"
            err = f"http {e.code}"
        except Exception as e:  # noqa: BLE001  (timeouts, resets)
            err = str(e)[:80]
        print(f"  {side} {d} attempt {attempt + 1}: {err}; waiting {wait:.0f}s", flush=True)
        time.sleep(wait)
        wait = min(wait * 1.5, 300.0)
    return "failed"


def load_side(side: str, first: date, last: date):
    """Cached days of one side as arrays: UTC seconds, o, h, l, c, volume (closed minutes dropped)."""
    import numpy as np
    t, o, h, l, c, v = [], [], [], [], [], []
    for f in sorted((OUT / side).glob("*.bi5")):
        d0 = date.fromisoformat(f.stem)
        if not first <= d0 <= last:
            continue
        raw = f.read_bytes()
        if not raw:
            continue
        data = lzma.decompress(raw)
        base = (d0 - date(1970, 1, 1)).days * 86400
        for i in range(0, len(data) - 23, 24):
            s, op, cl, lo, hi, vol = struct.unpack(">5if", data[i:i + 24])
            if vol <= 0:
                continue
            t.append(base + s); o.append(op / 1000); c.append(cl / 1000); l.append(lo / 1000); h.append(hi / 1000); v.append(vol)
    return {k: np.asarray(a) for k, a in zip("tohlcv", (t, o, h, l, c, v))}


def main() -> None:
    first, last = date.fromisoformat(sys.argv[1]), date.fromisoformat(sys.argv[2])
    pace = float(sys.argv[3]) if len(sys.argv) > 3 else 1.2
    days = [first + timedelta(n) for n in range((last - first).days + 1)]
    days = [d for d in days if d.weekday() != 5]            # gold is shut all Saturday (UTC)
    counts: dict[str, int] = {}
    for k, d in enumerate(days):
        for side in SIDES:
            status = fetch_day(side, d)
            counts[status] = counts.get(status, 0) + 1
            if status != "cached":
                time.sleep(pace)
        if k % 20 == 0:
            print(f"{k + 1}/{len(days)} {d} {counts}", flush=True)
    print("done", first, last, counts, flush=True)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    main()
