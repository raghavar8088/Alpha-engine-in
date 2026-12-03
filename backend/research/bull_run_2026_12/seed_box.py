"""Write the Bull-Run store's day files from the research archive, for a one-time upload to the box.

    python -I seed_box.py <out_dir> [first_day]

Each file is {symbol: [open, high, low, close, qty, traded value Rs Cr, None]} for EQ/BE/BZ, symbols as they traded
that day (the box canonicalises renames). Delivery is filled on the box from the Fundamental Rating store
(store.merge_delivery) for the days it covers. Also copies NSE's raw corporate-action files as ca/<year>.json.
"""
import gzip
import json
import os
import shutil
import sys
from datetime import date

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import panel  # noqa: E402

out = sys.argv[1]
first = date.fromisoformat(sys.argv[2]) if len(sys.argv) > 2 else date(2015, 6, 1)
df = panel.load_raw()
df = df[df["date"] >= first]
os.makedirs(os.path.join(out, "days"), exist_ok=True)
n = 0
for d, g in df.groupby("date"):
    rec = {}
    for s, o, h, l, c, q, v in zip(g["symbol"], g["open"], g["high"], g["low"], g["close"], g["qty"], g["value"]):
        def r(x, k=2):
            return None if x is None or (isinstance(x, float) and np.isnan(x)) else round(float(x), k)
        rec[s] = [r(o), r(h), r(l), r(c), r(q, 0), r(v / 1e7 if v == v else None, 4), None]
    if len(rec) > 500:
        with gzip.open(os.path.join(out, "days", f"{d.isoformat()}.json.gz"), "wt", encoding="utf-8") as fh:
            json.dump(rec, fh, separators=(",", ":"))
        n += 1
os.makedirs(os.path.join(out, "ca"), exist_ok=True)
for y in range(first.year - 1, 2027):
    src = os.path.join(panel.SRC, "data/raw/nse_ca", f"ca_{y}.json")
    if os.path.exists(src):
        shutil.copy(src, os.path.join(out, "ca", f"{y}.json"))
print("days", n, "first", first)
