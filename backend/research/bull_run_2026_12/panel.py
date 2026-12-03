"""Load 15 years of NSE bhavcopy into adjusted (sessions x stocks) matrices for the Bull-Run study.

Reads D:/NSE-Intraday-Research (read only): data/clean/bhav_panel.parquet and data/raw/nse_ca/ca_*.json.
Run with that folder's Python (numpy 2.5, pandas 3.1, pyarrow), which matches the box's numpy.
"""

from __future__ import annotations

import glob
import json
import os
import sys
from datetime import date

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..")))

from app.services.bull_run import tech as T  # noqa: E402
from app.services.nse_ratings_logic import parse_action, parse_nse_date  # noqa: E402

SRC = os.getenv("NSE_RESEARCH_DIR", r"D:/NSE-Intraday-Research")
SERIES = ("EQ", "BE", "BZ")


def load_raw():
    import pyarrow.parquet as pq
    import pyarrow.compute as pc
    t = pq.read_table(os.path.join(SRC, "data/clean/bhav_panel.parquet"),
                      columns=["symbol", "series", "open", "high", "low", "close", "qty", "value", "isin", "date"])
    t = t.filter(pc.is_in(t["series"], value_set=__import__("pyarrow").array(SERIES)))
    df = t.to_pandas()
    df["date"] = df["date"].dt.date
    pri = {"EQ": 0, "BE": 1, "BZ": 2}
    df["pri"] = df["series"].map(pri)
    df = df.sort_values(["date", "symbol", "pri"]).drop_duplicates(["date", "symbol"], keep="first")
    return df


def link_isin(df) -> dict[str, str]:
    """old symbol -> the symbol the same ISIN trades under last (a rename)."""
    last = df.groupby("isin")["date"].max()
    sym_last = df.sort_values("date").groupby("isin")["symbol"].last()
    m = {}
    for isin, g in df.groupby("isin")["symbol"]:
        syms = set(g.unique())
        if len(syms) > 1 and isinstance(isin, str) and isin.startswith("INE"):
            final = sym_last[isin]
            for s in syms:
                if s != final:
                    m[s] = final
    return m


def actions() -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for f in sorted(glob.glob(os.path.join(SRC, "data/raw/nse_ca/ca_*.json"))):
        for it in json.load(open(f, encoding="utf-8")):
            if not isinstance(it, dict) or (it.get("series") or "EQ") not in SERIES:
                continue
            a = parse_action(it.get("subject") or "")
            ex = parse_nse_date(it.get("exDate"))
            sym = (it.get("symbol") or "").strip().upper()
            if a and ex and sym:
                out.setdefault(sym, []).append({**a, "ex": ex})
    return out


def build(start: date | None = None):
    df = load_raw()
    ren = link_isin(df)
    df["sym"] = df["symbol"].map(lambda s: ren.get(s, s))
    df = df.drop_duplicates(["date", "sym"], keep="first")
    dates = sorted(df["date"].unique())
    if start:
        dates = [d for d in dates if d >= start]
        df = df[df["date"] >= start]
    syms = sorted(df["sym"].unique())
    ti = {d: i for i, d in enumerate(dates)}
    si = {s: i for i, s in enumerate(syms)}
    Tn, N = len(dates), len(syms)
    r = df["date"].map(ti).to_numpy()
    c = df["sym"].map(si).to_numpy()
    mats = {}
    for k, col in (("O", "open"), ("H", "high"), ("L", "low"), ("C", "close"), ("V", "qty"), ("TV", "value")):
        X = np.full((Tn, N), np.nan, dtype=np.float32)
        X[r, c] = df[col].to_numpy(dtype=np.float32)
        mats[k] = X
    del df, r, c
    acts = {}
    for s, lst in actions().items():
        acts.setdefault(ren.get(s, s), []).extend(lst)
    spl = T.adjust(dates, syms, mats["O"], mats["H"], mats["L"], mats["C"], mats["V"], acts)
    return dates, syms, mats, spl, ren
