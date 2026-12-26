"""High Grade Strategies: NSE's official end-of-day files -> the price store of the ten paper accounts, one session after the other.

Every price in the store is adjusted for splits, bonus issues and rights, as in the backtest. The factors come from NSE's own list of corporate actions
(the "bc" file of the daily PR zip, which names them a day or more ahead). An overnight gap beyond -21% / +25% that is on no list counts as a corporate
action too, with the gap itself as the factor, as in the backtest. Nothing here trades: it reads public files and writes one local store.

The store starts on 3 July 2023. The first row of a share listed before that carries its highest price since January 2020 as its high, so that "above every
earlier price" means the same as in the backtest.
"""
from __future__ import annotations

import csv
import datetime as dt
import gzip
import io
import math
import re
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

ARCH = "https://nsearchives.nseindia.com/"
BHAV = ARCH + "products/content/sec_bhavdata_full_{:%d%m%Y}.csv"
INDEX = ARCH + "content/indices/ind_close_all_{:%d%m%Y}.csv"
PR = ARCH + "archives/equities/bhavcopy/pr/PR{:%d%m%y}.zip"
LISTED = ARCH + "content/equities/EQUITY_L.csv"
RENAMED = ARCH + "content/equities/symbolchange.csv"
COL = dict(OPEN_PRICE="o", HIGH_PRICE="h", LOW_PRICE="l", CLOSE_PRICE="c", TTL_TRD_QNTY="v", TURNOVER_LACS="to", DELIV_QTY="dq", DELIV_PER="dp")
FUND = re.compile(r"ETF|BEES|INAV|LIQUID|NIFTY|SENSEX|^GOLD\d|^SILVER|GOLD$|SILVER$|ADD$|CASE$|^MON100|^MAFANG|^MASPTOP|^HNGSNG|^MOM\d|^LOWVOL|^CPSE|^PSUBANK|^ALPHA$|^SETF|^BSL|"
                  r"^UTI(SX|N|BANK)|^MIDCAP$|^SMALLCAP$|^NV20|^NEXT50|^ICICI(500|TECH|BANKN|BANKP|MOM|ALPL|QTY|FMCG|AUTO|COMMO|CONS|PHAR|INFRA|LOVOL|SENSX|M150|MCAP|NXT50|NF100|LIQ|SILV|B22)")


class NotYet(Exception):
    """The file of that day is not published."""


def get(url: str, tries: int = 3) -> bytes:
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "*/*"}), timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                raise NotYet(url) from None
            if k == tries - 1:
                raise
        except Exception:  # noqa: BLE001
            if k == tries - 1:
                raise
        time.sleep(3 * (k + 1))
    raise RuntimeError("unreachable")


def keep(folder: Path, day: dt.date) -> bool:
    """The three files of one session, saved once all three are there and are really that day's. False: not published (or no session)."""
    done = folder / f"{day}.csv.gz"
    if done.exists():
        return True
    try:
        raw = get(BHAV.format(day))
        if not raw.startswith(b"SYMBOL") or raw.count(b"\n") < 1500 or day.strftime("%d-%b-%Y").encode() not in raw[:1500]:
            return False                                                       # on a holiday NSE serves the file of the last session
        ix, pr = get(INDEX.format(day)), get(PR.format(day))
    except NotYet:
        return False
    a, _ = closes(ix)
    actions(pr)
    if not a > 0:
        raise ValueError(f"{day}: no NIFTY 50 close")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{day}_index.csv").write_bytes(ix)
    (folder / f"{day}_pr.zip").write_bytes(_only_actions(pr))
    part = folder / f"{day}.part"
    with gzip.open(part, "wb") as g:
        g.write(raw)
    part.replace(done)
    return True


def _only_actions(pr: bytes) -> bytes:
    z, out = zipfile.ZipFile(io.BytesIO(pr)), io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as w:
        for n in z.namelist():
            if n.lower().startswith("bc"):
                w.writestr(n, z.read(n))
    return out.getvalue()


def closes(raw: bytes) -> tuple[float, float]:
    """(NIFTY 50, NIFTY Midcap 150) of the day's index file."""
    a = b = float("nan")
    for r in csv.DictReader(io.StringIO(raw.decode("latin1"))):
        n = (r.get("Index Name") or "").strip().upper()
        if n in ("NIFTY 50", "NIFTY MIDCAP 150"):
            x = float((r.get("Closing Index Value") or "nan").replace(",", ""))
            a, b = (x, b) if n == "NIFTY 50" else (a, x)
    return a, b


_NUM = r"R[SE]\.?\s*([0-9]+(?:\.[0-9]+)?)"


def purpose(text: str) -> tuple[str, float, float, float] | None:
    """("factor", k) of a split, bonus or consolidation; ("rights", new, for every, premium)."""
    t = re.sub(r"\s+", " ", text.upper().strip())
    m = re.search(r"SPL\w*.*?" + _NUM + r".*?TO\s*" + _NUM, t) or re.search(r"(?:CNSL|CONSOL)\w*?.*?" + _NUM + r".*?TO\s*" + _NUM, t)
    if m:
        a, b = float(m.group(1)), float(m.group(2))
        return ("factor", b / a, 0.0, 0.0) if a > 0 and b > 0 and a != b else None
    m = re.search(r"BONUS\D*(\d+)\s*:\s*(\d+)", t)
    if m:
        a, b = float(m.group(1)), float(m.group(2))
        return ("factor", b / (a + b), 0.0, 0.0) if a > 0 and b > 0 else None
    m = re.search(r"(?:RIGHTS|RGHTS|RIGHT)\D*(\d+)\s*:\s*(\d+)", t)
    if m:
        p = re.search(r"PRE?M\w*\s*(?:OF\s*)?" + _NUM, t)
        return "rights", float(m.group(1)), float(m.group(2)), float(p.group(1)) if p else 0.0
    return None


def actions(pr: bytes) -> list[tuple[str, str, str]]:
    """(symbol, ex-date, purpose) of every share in the day's list, each once."""
    z = zipfile.ZipFile(io.BytesIO(pr))
    names = [n for n in z.namelist() if n.lower().startswith("bc")]
    if not names:
        raise ValueError("no list of corporate actions in the PR file")
    out = {}
    for r in csv.DictReader(io.StringIO(z.read(names[0]).decode("latin1"))):
        if (r.get("SERIES") or "").strip() in ("EQ", "BE", "BZ") and (r.get("EX_DT") or "").strip():
            out[(r["SYMBOL"].strip(), r["EX_DT"].strip(), (r.get("PURPOSE") or "").strip())] = 1
    return list(out)


def factor(sym: str, day: str, acts: list, before: float, face: dict) -> tuple[float, bool]:
    """(the factor of that day's official splits, bonuses and rights for one share, whether rights are part of it); 1.0 = none."""
    k, rights = 1.0, False
    for s, d, text in acts:
        if s == sym and d == day:
            x = purpose(text)
            if x and x[0] == "factor":
                k *= x[1]
    for s, d, text in acts:
        if s == sym and d == day:
            x = purpose(text)
            if x and x[0] == "rights":
                _, a, b, prem = x
                pay, p = prem + face.get(sym, 0.0), before * k
                if p > pay > 0:
                    k, rights = k * (b * p + a * pay) / ((a + b) * p), True
    return k, rights


def day_table(folder: Path, day: dt.date) -> pd.DataFrame:
    d = pd.read_csv(gzip.open(folder / f"{day}.csv.gz"), skipinitialspace=True, na_values="-", header=0)
    d.columns = [c.strip() for c in d.columns]
    d["SYMBOL"], d["SERIES"] = d.SYMBOL.str.strip(), d.SERIES.str.strip()
    d = d[d.SERIES.isin(["EQ", "BE", "BZ"])].drop_duplicates("SYMBOL")
    for c in COL:
        d[c] = pd.to_numeric(d[c], errors="coerce")
    return d[d[["OPEN_PRICE", "HIGH_PRICE", "LOW_PRICE", "CLOSE_PRICE"]].gt(0).all(axis=1)]


def add_day(store: dict, folder: Path, day: dt.date, listed: set, funds: set, renames: list, face: dict) -> dict:
    """One session put at the end of the store. Returns what happened: {"splits": [(share, day, factor, why)], "renames": [(old, new)], "new": [...]}."""
    t, D = day_table(folder, day), np.datetime64(day)
    acts = actions((folder / f"{day}_pr.zip").read_bytes())
    out = {"splits": [], "renames": [], "new": []}
    here = set(t.SYMBOL)
    changed = {}
    for old, new, when in renames:
        if new in here and new not in store and old in store and abs((when - day).days) <= 10 and 0 < (D - store[old]["d"][-1]).astype(int) <= 12:
            changed[old] = new
    if changed:                                                                # the share keeps its place in the store: ties go by it
        items = [(changed.get(s, s), b) for s, b in store.items()]
        store.clear()
        store.update(items)
        out["renames"] = sorted(changed.items())
    old_of = {n: o for o, n in changed.items()}
    ds = str(day)
    cols = [t[c].to_numpy(float) for c in COL]
    for j, s in enumerate(t.SYMBOL):
        row = [c[j] for c in cols]
        b = store.get(s)
        eq = t.SERIES.iat[j] == "EQ"
        if b is None:
            if s in funds or s not in listed or FUND.search(s) and s not in listed:
                continue
            store[s] = dict({k: np.array([row[i]]) for i, k in enumerate(COL.values())}, raw=np.array([row[3]]), d=np.array([D], "datetime64[D]"), eq=np.array([eq]))
            out["new"].append(s)
            continue
        if b["d"][-1] >= D:
            continue
        hole, before = int((D - b["d"][-1]).astype(int)), float(b["c"][-1])
        gap, k, why = row[0] / before, 1.0, ""
        if hole <= 30:
            k, rights = factor(s, ds, acts, before, face)
            if k == 1.0 and s in old_of:
                k, rights = factor(old_of[s], ds, acts, before, face)
            if k != 1.0:
                fits = abs(math.log(gap / k)) < (abs(math.log(gap)) if rights and k > .5 else .35)
                why = "NSE" if fits else ""
                k = k if fits else 1.0
            if k == 1.0 and (gap < .79 or gap > 1.25):
                k, why = gap, "gap"
        if k != 1.0:
            for q in ("o", "h", "l", "c"):
                b[q] = b[q] * k
            b["v"], b["dq"] = b["v"] / k, b["dq"] / k
            out["splits"].append((s, ds, float(k), why))
        for i, q in enumerate(COL.values()):
            b[q] = np.append(b[q], row[i])
        b["raw"], b["d"], b["eq"] = np.append(b["raw"], row[3]), np.append(b["d"], D), np.append(b["eq"], eq)
    return out


def ahead(folder: Path, day: dt.date, store: dict, face: dict) -> list[tuple[str, str, float]]:
    """The splits, bonuses and rights already announced for later days: (share, ex-date, factor)."""
    acts, out = actions((folder / f"{day}_pr.zip").read_bytes()), []
    for s, d in sorted({(a[0], a[1]) for a in acts if a[1] > str(day)}):
        if s in store:
            k, _ = factor(s, d, acts, float(store[s]["c"][-1]), face)
            if k != 1.0:
                out.append((s, d, k))
    return out


def read_listed(raw: bytes) -> pd.DataFrame:
    x = pd.read_csv(io.BytesIO(raw))
    x.columns = [c.strip() for c in x.columns]
    x["SYMBOL"] = x.SYMBOL.str.strip()
    return x


def read_renames(raw: bytes) -> list:
    out = []
    for r in csv.reader(io.StringIO(raw.decode("latin1"))):
        try:
            out.append((r[1].strip(), r[2].strip(), dt.datetime.strptime(r[3].strip().title(), "%d-%b-%Y").date()))
        except Exception:  # noqa: BLE001 - a line that is no rename
            continue
    return out
