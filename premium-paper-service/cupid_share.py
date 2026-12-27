"""Five strategies on one share, Cupid Ltd (NSE: CUPID), on the paper desk (27 Dec 2026, the owner: "add these cupid strategies to paper trading").

They are the trading plan of the Cupid share report of 27 December 2026, traded the way they were tested there. Each has its own Rs 10 lakh and puts the whole
account in one position, long only, no borrowed money:
    CUP-01  holds the share while it closes above its 50-day average
    CUP-02  a day that dips to the 21-day average and closes back above it, while the 50-day average rises; stop at that day's low, at most 20 trading days
    CUP-03  a close above every close of the last 250 sessions
    CUP-04  RSI(2) under 10 while the share is above its 200-day average; sold after a close above the 5-day average
    CUP-05  the price goes above the high of 09:15-10:15 before 14:00; stop at the low of that hour, sold at 15:15
The first four decide at a day's close and trade at the next open; 02 and 03 also leave after a close under the 50-day average, like 01. 05 trades only on a day
after a close above the 50-day average. Costs, charges and slippage together, as tested: 0.35% a round trip, 0.15% inside the day.

NOT proven: one share, looked at after it had risen 35 times, and simply holding it made more than any of the five. Never re-tune them on paper results.

What it works from:
    daily    NSE's official prices adjusted for the splits and bonuses of 2024 and 2026 (cupid_share_seed.npz, to 24 December 2026), then each new day's official
             row: from the file the High Grade Strategies' evening job keeps, else from NSE itself. A row counts only if its "previous close" is the close before
    candles  the app's live five-minute candles, as they were first seen. In the evening they are checked against NSE's row of the day; a day with holes or false
             prices is worked out again from the exchange's candles in the app's store, or from Yahoo's
Everything is worked out again from the start at every pass, from these kept prices alone, so there is no state that could be lost or drift. During a session the
day's trades are provisional; they are sealed once NSE's row of that day is in. Reads prices and writes files of its own: nothing here can place an order.
"""

from __future__ import annotations

import csv
import gzip
import io
import json
import logging
import math
import re
import urllib.error
import urllib.request
import zipfile
import zlib
from bisect import bisect_left
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

log = logging.getLogger("premium.cupid")
IST = timezone(timedelta(hours=5, minutes=30))
SHARE = MARKET = "CUPID"
IDS = ("CUP-01", "CUP-02", "CUP-03", "CUP-04", "CUP-05")
SWING, DAY = IDS[:4], IDS[4]
NAMES = {"CUP-01": "Above the 50-day average", "CUP-02": "Dip to the 21-day average", "CUP-03": "New 1-year high", "CUP-04": "Two-day panic, RSI(2) under 10",
         "CUP-05": "First-hour breakout"}
CAPITAL = 1_000_000.0
COST, COST_DAY = 0.0035, 0.0015          # a round trip: charges and slippage, as in the tests
LONGEST = {"CUP-02": 20}                 # trading days, the day of the purchase included
NB, HOUR, LAST_BUY, OUT = 75, 12, 57, 72                     # candles of a session, of its first hour; the candles that start at 14:00 and 15:15
LIVE = ("live", "not complete", "no candles")                 # whose a session's candles are: the app's live ones
SEED = Path(__file__).with_name("cupid_share_seed.npz")
# NSE's holidays on weekdays to the end of 2027 (circular NSE/CMTR/78111 of 22 December 2026; 29 October 2027 has a short session, so it is none). They only
# word "the next session": whether a day was a session is told by NSE's own files.
HOLIDAYS = {"2026-12-25", "2027-01-26", "2027-03-10", "2027-03-22", "2027-03-26", "2027-04-14", "2027-04-15", "2027-04-19", "2027-05-17", "2027-06-16"}
SHORT = {"2027-10-29"}
ARCH = "https://nsearchives.nseindia.com/"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36", "Accept": "*/*"}


# ── small words ──────────────────────────────────────────────────────────────────────

def _in(x: float, d: int = 0) -> str:
    """1234567.8 -> "12,34,568"."""
    s, tail = f"{abs(x):.{d}f}", ""
    if d:
        s, tail = s[:-d - 1], s[-d - 1:]
    head, last = s[:-3], s[-3:]
    while len(head) > 2:
        last = f"{head[-2:]},{last}"
        head = head[:-2]
    return ("-" if x < 0 else "") + (f"{head},{last}" if head else last) + tail


def _rs(x: float) -> str:
    return f"Rs {_in(x, 2)}"


def _day(d: str) -> str:
    x = date.fromisoformat(d)
    return f"{x:%a} {x.day} {x:%b}"


def at(day: str, hhmm: str) -> int:
    return int(datetime.fromisoformat(f"{day}T{hhmm}:00").replace(tzinfo=IST).timestamp())


def _clock(t: int) -> str:
    return datetime.fromtimestamp(t, IST).strftime("%H:%M")


def is_session(d: date) -> bool:
    return d.weekday() < 5 and d.isoformat() not in HOLIDAYS


def next_session(day: str) -> str:
    d = date.fromisoformat(day) + timedelta(days=1)
    while not is_session(d):
        d += timedelta(days=1)
    return d.isoformat()


# ── NSE's official day ───────────────────────────────────────────────────────────────

def _get(url: str) -> bytes | None:
    """A file of NSE's archive; None when it is not there."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=25) as r:
            return r.read()
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise


def row_of(raw: bytes, day: str) -> dict | None:
    """The share's official row of `day`; {} when the file is that day's and the share is not in it; None when the file is another day's (NSE serves the last
    session's file on a holiday)."""
    want, seen = date.fromisoformat(day).strftime("%d-%b-%Y"), False
    for r in csv.DictReader(io.StringIO(raw.decode("latin1")), skipinitialspace=True):
        r = {k.strip(): (v or "").strip() for k, v in r.items() if k}
        if r.get("DATE1") != want:
            return None
        seen = True
        if r["SYMBOL"] == SHARE and r["SERIES"] in ("EQ", "BE", "BZ"):
            x = {k: float(r[n]) for k, n in (("prev", "PREV_CLOSE"), ("o", "OPEN_PRICE"), ("h", "HIGH_PRICE"), ("l", "LOW_PRICE"), ("c", "CLOSE_PRICE"))}
            return {"d": day, **x} if min(x.values()) > 0 else {}
    return {} if seen else None


_NUM = r"R[SE]\.?\s*([0-9]+(?:\.[0-9]+)?)"


def _factor_of(text: str) -> float:
    """What a split or bonus does to the price, from NSE's own words for it; 1.0 for anything else (a dividend)."""
    t = re.sub(r"\s+", " ", text.upper().strip())
    m = re.search(r"SPL\w*.*?" + _NUM + r".*?TO\s*" + _NUM, t)
    if m and float(m.group(1)) > 0 and float(m.group(2)) > 0:
        return float(m.group(2)) / float(m.group(1))
    m = re.search(r"BONUS\D*(\d+)\s*:\s*(\d+)", t)
    return float(m.group(2)) / (float(m.group(1)) + float(m.group(2))) if m and float(m.group(1)) > 0 and float(m.group(2)) > 0 else 1.0


def _iso(ex: str) -> str:
    """NSE's ex-date: 2026-03-09 today, 04/04/2024 in the older files."""
    m = re.fullmatch(r"(\d\d)/(\d\d)/(\d{4})", ex)
    return f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else ex


def actions(pr: bytes | None) -> list:
    """[ex-date, price factor] of the share's splits and bonuses in the day's list of corporate actions, which names them some days ahead."""
    if not pr:
        return []
    out: dict = {}
    z = zipfile.ZipFile(io.BytesIO(pr))
    for n in z.namelist():
        if n.lower().startswith("bc"):
            words = {(_iso((r.get("EX_DT") or "").strip()), (r.get("PURPOSE") or "").strip()) for r in csv.DictReader(io.StringIO(z.read(n).decode("latin1")))
                     if (r.get("SYMBOL") or "").strip() == SHARE and (r.get("SERIES") or "").strip() in ("EQ", "BE", "BZ")}
            for ex, text in words:
                if ex and _factor_of(text) != 1.0:
                    out[ex] = out.get(ex, 1.0) * _factor_of(text)
    return sorted([ex, k] for ex, k in out.items())


def _basis(gap: float, told: float) -> float:
    """The price factor of a morning: the announced one if the opening fits it; an opening more than 21% down or 25% up is one even if nobody announced it."""
    if told != 1.0 and abs(math.log(gap / told)) < 0.35:
        return told
    return gap if gap < 0.79 or gap > 1.25 else 1.0


# ── what is kept ─────────────────────────────────────────────────────────────────────

def ibar(path: Path) -> list:
    """The backend's candle file of one share: [start, open, high, low, close, volume] columns (app/services/intraday_store.py)."""
    raw = zlib.decompress(path.read_bytes())
    if not raw.startswith(b"IBAR1\n"):
        raise ValueError(f"{path.name}: not a candle file")
    end = raw.index(b"\n", 6)
    n, pos, out = int(json.loads(raw[6:end])["n"]), end + 1, []
    for t in ("q", "d", "d", "d", "d", "q"):
        out.append(np.frombuffer(raw, dtype=f"<{t}", count=n, offset=pos))
        pos += 8 * n
    return out


class Store:
    """<data>/cupid_share: days.json (NSE's rows after the seed) and candles/<day>.json (a session's five-minute candles, as first seen)."""

    def __init__(self, data, intraday=None):
        self.data, self.home = Path(data), Path(data) / "cupid_share"
        self.candle_file = Path(intraday or "/data/intraday") / "5m" / f"{SHARE}.ibar"
        (self.home / "candles").mkdir(parents=True, exist_ok=True)
        f = self.home / "days.json"
        self.x = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"days": [], "ahead": [], "asked": {}}
        with np.load(SEED, allow_pickle=False) as z:
            self.seed_d, self.seed_p = [str(x) for x in z["d"]], np.array(z["p"], float)

    def _put(self, path: Path, x) -> None:
        part = path.with_name(path.name + ".part")
        part.write_text(json.dumps(x, separators=(",", ":")), encoding="utf-8")
        part.replace(path)

    def _may_ask(self, what: str, now: datetime) -> bool:
        """A site is asked for the same thing at most every 25 minutes."""
        if now.timestamp() - self.x["asked"].get(what, 0) < 1500:
            return False
        self.x["asked"] = {**{k: v for k, v in self.x["asked"].items() if now.timestamp() - v < 86400}, what: now.timestamp()}
        self._put(self.home / "days.json", self.x)
        return True

    # -- NSE's rows --

    def last(self) -> tuple[str, float]:
        """(the last official day, its close as it was printed)."""
        r = self.x["days"][-1] if self.x["days"] else None
        return (r["d"], r["c"]) if r else (self.seed_d[-1], float(self.seed_p[-1, 3]))

    def _files(self, day: str, now: datetime, extra: bool = False) -> tuple[bytes, bytes | None] | None:
        """NSE's price file and list of corporate actions of `day`: those the High Grade Strategies' evening job has kept, else fetched here (from 19:30, at most
        every 25 minutes). A Saturday, a Sunday or a holiday is asked for only if there was trading on it: candles were seen, or a day is missing (extra)."""
        kept = self.data / "high_grade" / "daily"
        if (kept / f"{day}.csv.gz").exists():
            pr = kept / f"{day}_pr.zip"
            return gzip.decompress((kept / f"{day}.csv.gz").read_bytes()), pr.read_bytes() if pr.exists() else None
        d = date.fromisoformat(day)
        if not (extra or is_session(d) or self.candles(day)["bars"]) or (day == now.date().isoformat() and now.strftime("%H:%M") < "19:30") or not self._may_ask(day, now):
            return None
        try:
            raw = _get(f"{ARCH}products/content/sec_bhavdata_full_{d:%d%m%Y}.csv")
            return (raw, _get(f"{ARCH}archives/equities/bhavcopy/pr/PR{d:%d%m%y}.zip")) if raw and raw.startswith(b"SYMBOL") else None
        except Exception as exc:  # noqa: BLE001 - tried again later
            log.info("NSE's file of %s: %s", day, exc)
            return None

    def renew(self, now: datetime) -> None:
        """The official rows of the finished sessions that are not here yet, oldest first."""
        d = date.fromisoformat(self.last()[0]) + timedelta(days=1)
        while d <= now.date():
            if d < now.date() or now.strftime("%H:%M") >= "16:30":
                self._add(d.isoformat(), now)
            d += timedelta(days=1)

    def _add(self, day: str, now: datetime, extra: bool = False) -> None:
        """NSE's row of `day`, if it is there. Its "previous close" must be the close before; if not, a day between them is missing, and it is looked for first: NSE
        trades on a Saturday or a Sunday now and then."""
        files = self._files(day, now, extra)
        r = row_of(files[0], day) if files else None
        if not r:
            return
        if abs(r["prev"] - self.last()[1]) > 0.006 and not extra:
            for x in _days(self.last()[0], day):
                self._add(x, now, True)
        before, close = self.last()
        if abs(r["prev"] - close) > 0.006:
            raise RuntimeError(f"NSE's previous close of {_day(day)} is {_rs(r['prev'])}, but the last day here, {_day(before)}, closed at {_rs(close)}: "
                               "a day between them is missing, so nothing is decided until it is here")
        acts = actions(files[1])
        told = math.prod(k for ex, k in {ex: k for ex, k in [*self.x["ahead"], *acts]}.items() if ex == day)
        r["k"] = _basis(r["o"] / r["prev"], told)
        self.x["days"].append(r)
        self.x["ahead"] = [x for x in acts if x[0] > day]
        self._put(self.home / "days.json", self.x)
        log.info("cupid: NSE's row of %s: %s%s", day, r, f", announced: {self.x['ahead']}" if self.x["ahead"] else "")

    # -- the candles of a session --

    def candles(self, day: str) -> dict:
        f = self.home / "candles" / f"{day}.json"
        return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"day": day, "how": "live", "upto": -1, "final": False, "bars": {}}

    def take(self, day: str, rows: list, now: datetime) -> dict:
        """Today's finished candles: the first version of a candle counts. upto: the last one that is decided; a candle that is still missing fifteen minutes after its
        end, with later ones here or the session over, stays missing for the live day."""
        x, t0 = self.candles(day), at(day, "09:15")
        if x["final"]:
            return x
        was = json.dumps(x)
        for r in rows or ():
            b, rest = divmod(int(r[0]) - t0, 300)
            if rest == 0 and x["upto"] < b < NB and str(b) not in x["bars"] and int(r[0]) + 305 <= now.timestamp() and r[2] >= max(r[1], r[4]) and 0 < r[3] <= min(r[1], r[4]):
                x["bars"][str(b)] = [float(v) for v in r[1:6]]
        newest = NB if x["bars"] and now.timestamp() > t0 + 300 * NB + 900 else max((int(b) for b in x["bars"]), default=-1)
        while x["upto"] < NB - 1:
            b = x["upto"] + 1
            if str(b) not in x["bars"] and not (newest > b and now.timestamp() > t0 + 300 * (b + 1) + 900):
                break
            x["upto"] = b
        if json.dumps(x) != was:
            self._put(self.home / "candles" / f"{day}.json", x)
        return x

    def _others(self, day: str, now: datetime) -> list:
        """[(whose, candles)] of a finished day from the exchange's own candles in the app's store; if they are not there, from Yahoo (at most every 25 minutes)."""
        out, t0 = [], at(day, "09:15")
        grid = lambda rows: {str((int(t) - t0) // 300): [float(v) for v in x] for t, *x in rows                                     # noqa: E731
                             if (int(t) - t0) % 300 == 0 and 0 <= (int(t) - t0) // 300 < NB and all(v is not None and v == v for v in x) and min(x[:4]) > 0}
        try:
            t, o, h, l, c, v = ibar(self.candle_file)
            a, b = np.searchsorted(t, [t0, t0 + 300 * NB])
            out.append(("the exchange's candles", grid(zip(t[a:b], o[a:b], h[a:b], l[a:b], c[a:b], v[a:b]))))
        except Exception as exc:  # noqa: BLE001
            log.info("cupid: no candles of %s in the app's store: %s", day, exc)
        if (not out or len(out[0][1]) < NB - 5) and self._may_ask(f"Yahoo {day}", now):
            try:
                raw = _get(f"https://query1.finance.yahoo.com/v8/finance/chart/{SHARE}.NS?interval=5m&period1={t0}&period2={t0 + 300 * NB}&includePrePost=false")
                r = json.loads(raw)["chart"]["result"][0]
                q = r["indicators"]["quote"][0]
                out.append(("Yahoo's candles", grid(zip(r.get("timestamp") or [], q["open"], q["high"], q["low"], q["close"], q["volume"]))))
            except Exception as exc:  # noqa: BLE001
                log.info("cupid: no candles of %s from Yahoo: %s", day, exc)
        return out

    def finish(self, start: str, now: datetime) -> None:
        """Every session whose official row is here. Its live candles stand if they are whole, fit NSE's prices of that day and agree with the exchange's own candles;
        else the day gets the exchange's (looked for from 17:45 on, for ten days; for one day after a short or an extra session, which has few candles)."""
        for r in self.x["days"]:
            x = self.candles(r["d"]) if r["d"] >= start else {"final": True}
            if x["final"] or now.timestamp() < at(r["d"], "17:45"):
                continue
            k = math.prod(q["k"] for q in self.x["days"] if q["d"] > r["d"])         # both sources rewrite their old candles after a split; NSE's row is as printed
            other = next(((who, y) for who, g in self._others(r["d"], now) for y in (g, _by(g, 1 / k)) if _whole(y, r, 5)), None)
            fine = _whole(x["bars"], r)
            if other and not (fine and _agree(x["bars"], other[1])):
                x.update(how=other[0], bars=other[1])
            elif not fine:
                if now.timestamp() < at(r["d"], "17:45") + 86400 * (10 if is_session(date.fromisoformat(r["d"])) and r["d"] not in SHORT else 1):
                    continue
                x["how"] = "not complete" if x["bars"] else "no candles"
            x.update(final=True, upto=NB - 1)
            self._put(self.home / "candles" / f"{r['d']}.json", x)
            log.info("cupid: candles of %s: %s (%d)", r["d"], x["how"], len(x["bars"]))

    # -- one table for the rules --

    def table(self, today: dict | None) -> "Table":
        """The official days in today's price basis and, while a session has no official row yet, that session so far."""
        d, p, f = list(self.seed_d), [tuple(x) for x in self.seed_p], [1.0] * len(self.seed_d)
        k_all = 1.0
        for r in self.x["days"]:                                      # f: what each day's printed prices are multiplied with
            k_all *= r["k"]
        k = 1.0
        f = [k_all] * len(d)
        for r in self.x["days"]:
            k *= r["k"]
            d.append(r["d"])
            p.append((r["o"], r["h"], r["l"], r["c"]))
            f.append(k_all / k)
        live, odd = None, None
        if today and today["bars"] and today["day"] > d[-1]:
            b = [today["bars"][str(i)] for i in range(today["upto"] + 1) if str(i) in today["bars"]]
            if b and "0" not in today["bars"]:
                odd = "the first candle is missing, so the opening price is not known: today's trades wait for NSE's file this evening"
            elif b:
                gap, told = b[0][0] / p[-1][3], math.prod(x[1] for x in self.x["ahead"] if x[0] == today["day"])
                k = _basis(gap, told)
                if k not in (1.0, told):                              # nobody announced this: very likely a split. The live prices wait for NSE's file
                    odd = f"the share opened {100 * (gap - 1):+.0f}% away from its last close, probably a split: today's trades wait for NSE's file this evening"
                else:
                    live, f = today["day"], [x * k for x in f]
                    d.append(live)
                    p.append((b[0][0], max(x[1] for x in b), min(x[2] for x in b), b[-1][3]))
                    f.append(1.0)
        return Table(d, np.array(p, float), np.array(f), live, odd)


def _by(bars: dict, k: float) -> dict:
    return {b: [*(p * k for p in x[:4]), *x[4:]] for b, x in bars.items()}


def _agree(a: dict, b: dict) -> bool:
    """The highs and lows of the candles that both have are within 1% of each other."""
    return all(abs(a[i][j] / b[i][j] - 1) < 0.01 for i in a if i in b for j in (1, 2))


def _whole(bars: dict, r: dict, holes: int = 0) -> bool:
    """A session's candles are all there and are that day's: high and low within 1% of NSE's own, the open within 2% (NSE's is the price of the opening auction, the
    candle's the first trade after it; on 492 days they were at most 1.3% apart). holes: how many may be missing."""
    if len(bars) < NB - holes or "0" not in bars:
        return False
    b = list(bars.values())
    near = lambda a, z, k=0.01: abs(a / z - 1) < k                                                                            # noqa: E731
    return near(bars["0"][0], r["o"], 0.02) and near(max(x[1] for x in b), r["h"]) and near(min(x[2] for x in b), r["l"])


class Table:
    """Days and prices with what the rules read. n: the official days; live: the session after them, unfinished (it has prices and no close to decide on)."""

    def __init__(self, d: list, p: np.ndarray, f: np.ndarray, live: str | None, odd: str | None = None):
        self.d, self.f, self.live, self.odd, self.n = d, f, live, odd, len(d) - (1 if live else 0)
        self.o, self.h, self.l, self.c = (p[:, j] * f for j in range(4))
        c = pd.Series(self.c[:self.n])
        self.a5, self.a50, self.a200 = (c.rolling(k).mean().to_numpy() for k in (5, 50, 200))
        self.a21, self.top = c.ewm(span=21, adjust=False).mean().to_numpy(), c.shift(1).rolling(250).max().to_numpy()
        g = c.diff()
        self.up, self.dn = (x.ewm(alpha=0.5, adjust=False).mean().to_numpy() for x in (g.clip(lower=0), -g.clip(upper=0)))
        with np.errstate(all="ignore"):
            self.rsi = 100 - 100 / (1 + self.up / self.dn)

    def next_close(self) -> dict:
        """The closing price of the next session at which each rule acts. Exact: that close is itself part of the averages it is compared with."""
        c, u, w = self.c[:self.n], self.up[self.n - 1], self.dn[self.n - 1]
        panic = c[-1] + w - 9 * u
        return {"a50": float(c[-49:].mean()), "a21": float(self.a21[self.n - 1]), "a5": float(c[-4:].mean()), "top": float(c[-250:].max()),
                "rsi": float(panic if panic <= c[-1] else c[-1] + w / 9 - u)}


# ── the four that hold for days ──────────────────────────────────────────────────────

def _enter(acct: str, T: Table, i: int) -> bool:
    c = T.c[i]
    if acct == "CUP-01":
        return bool(c > T.a50[i])
    if acct == "CUP-02":
        return bool(c > T.a50[i] > T.a50[i - 10] and T.l[i] <= T.a21[i] < c)
    if acct == "CUP-03":
        return bool(c > T.top[i])
    return bool(T.rsi[i] < 10 and c > T.a200[i])


def _leave(acct: str, T: Table, i: int) -> bool:
    return bool(T.c[i] > T.a5[i]) if acct == "CUP-04" else bool(T.c[i] < T.a50[i])


def swing(acct: str, T: Table, start: str, moment=None, capital: float = CAPITAL) -> dict:
    """One account from its first session: {"trades", "pos", "order", "cash"}. order: what it does at the next open. The close before the start decides the first
    order; nothing is traded before the start. moment(day, price): when the price was first at or under it that day."""
    moment = moment or (lambda day, price: at(day, "15:30"))
    cash, trades, pos, order, i0 = capital, [], None, None, bisect_left(T.d, start)

    def leave(px, i, t, why):
        nonlocal cash, pos
        pos.update(exit=float(px), exit_day=T.d[i], exit_t=t, why=why, pnl=round(pos["qty"] * (px * (1 - COST) - pos["entry"]), 2))
        cash += pos["pnl"]
        trades.append(pos)
        pos = None

    for i in range(i0 - 1, len(T.d)):
        day, live = T.d[i], T.live is not None and i == T.n
        if i >= i0:
            o, low = float(T.o[i]), float(T.l[i])
            if order and order["side"] == "sell":
                leave(o, i, at(day, "09:15"), order["why"])
            elif order and not (order["stop"] is not None and o <= order["stop"]):
                q = math.floor(cash / (o / T.f[i] * (1 + COST / 2)) + 1e-9) / T.f[i]            # whole shares at that day's printed price
                pos = {"day": day, "t": at(day, "09:15"), "entry": o, "stop": order["stop"], "qty": round(q, 2), "days": 0}
            order = None
            if pos:
                pos["days"] += 1
                if pos["stop"] is not None and low <= pos["stop"]:
                    leave(pos["stop"] if pos["days"] == 1 else min(o, pos["stop"]), i, moment(day, pos["stop"] / T.f[i]), "stop")
        if live:
            break                                                                                # the day is not over: no close, no decision
        if pos:
            if _leave(acct, T, i):
                order = {"side": "sell", "why": "exit_signal", "stop": None}
            elif pos["days"] >= LONGEST.get(acct, 10**9):
                order = {"side": "sell", "why": "time exit", "stop": None}
        elif _enter(acct, T, i):
            order = {"side": "buy", "why": "", "stop": float(T.l[i]) if acct == "CUP-02" else None}
    return {"trades": trades, "pos": pos, "order": order, "cash": cash}


# ── the one that is out the same day ─────────────────────────────────────────────────

def first_hour(x: dict, cash: float, over: bool = False) -> dict:
    """One session of CUP-05 from its candles so far: {"state": first hour | armed | open | closed | none, "high", "low", "trade"}. over: it has ended."""
    b, t0 = x["bars"], at(x["day"], "09:15")
    upto = x["upto"]
    got = [b[str(i)] for i in range(min(upto + 1, HOUR)) if str(i) in b]
    high, low = (max(y[1] for y in got), min(y[2] for y in got)) if got else (None, None)
    out = {"high": high, "low": low, "trade": None}
    if upto < HOUR - 1 and not over:
        return {**out, "state": "first hour"}
    if not got or len(got) < HOUR and x.get("how") in LIVE:           # the hour's high is not known: no order, unless the evening's candles bring it. In the
        return {**out, "state": "none", "why": "candles of the first hour are missing"}                         # exchange's own a missing one means no trade in it
    pos = None
    for i in range(HOUR, upto + 1):
        y = b.get(str(i))
        if y is None:
            continue
        o, h, lo, c = y[:4]
        if pos is None:
            if i >= LAST_BUY:
                return {**out, "state": "none", "why": f"the price did not go above {_rs(high)} before 14:00"}
            if h > high:
                px = max(o, high)
                pos = {"day": x["day"], "t": t0 + 300 * i, "entry": px, "stop": low, "qty": math.floor(cash / (px * (1 + COST_DAY / 2)) + 1e-9), "days": 1, "last": c}
                if lo <= low:
                    pos.update(exit=low, exit_t=t0 + 300 * i, why="stop")
        else:
            pos["last"] = c
            if i >= OUT:
                pos.update(exit=o, exit_t=t0 + 300 * i, why="time")
            elif lo <= low:
                pos.update(exit=min(o, low), exit_t=t0 + 300 * i, why="stop")
        if pos and "exit" in pos:
            break
    if pos is None:
        done = over or upto >= LAST_BUY - 1
        return {**out, "state": "none", "why": f"the price did not go above {_rs(high)} before 14:00"} if done else {**out, "state": "armed"}
    if "exit" not in pos and (over or upto == NB - 1):                # a day without its last candles: out at the last price there is
        pos.update(exit=pos["last"], exit_t=at(x["day"], "15:30"), why="time")
    if "exit" in pos:
        pos.update(exit_day=x["day"], pnl=round(pos["qty"] * (pos["exit"] - pos["entry"] * (1 + COST_DAY)), 2))
    return {**out, "state": "closed" if "exit" in pos else "open", "trade": pos}


def intraday(S: Store, T: Table, start: str, today: dict | None, late: str | None = None) -> dict:
    """CUP-05 from its first session: {"trades", "today": its session now, "cash", "final": the last day that is settled}. late: as in work_out."""
    cash, trades, now, final = CAPITAL, [], None, ""
    days = [d for d in T.d[:T.n] if d >= start] + ([today["day"]] if today and today["day"] > T.d[T.n - 1] and today["day"] >= start and today["bars"] else [])
    settled = True
    for day in days:
        x = today if today and day == today["day"] and not (day <= T.d[T.n - 1]) else S.candles(day)
        i = bisect_left(T.d, day) - 1                                 # the session before
        up = bool(T.c[i] > T.a50[i])
        r = first_hour(x, cash, bool(late) or day <= T.d[T.n - 1]) if up else {"state": "none", "why": "the close before was not above the 50-day average", "trade": None, "high": None, "low": None}
        settled = settled and x["final"]
        final = day if settled else final
        if r["trade"] and "exit" in r["trade"]:
            trades.append(r["trade"])
            cash += r["trade"]["pnl"]
        now = {**r, "day": day, "final": x["final"]}
    return {"trades": trades, "today": now, "cash": cash, "final": final}


# ── for the ledger, the status rows and the page ─────────────────────────────────────

def _doc(acct: str, t: dict, last: float, last_day: str) -> dict:
    """One trade in the ledger's shape: the ledger's P&L, quantity x r_net x unit, is the account's own rupees after costs. An open trade is valued as if it were sold
    at the last price, costs included."""
    still, entry = "exit" not in t, t["entry"]
    out = last if still else t["exit"]
    unit = entry - t["stop"] if t["stop"] is not None and entry - t["stop"] > 1e-6 else 0.1 * entry
    net = out - entry * (1 + COST_DAY) if acct == DAY else out * (1 - COST) - entry
    return {"_id": f"{acct}|{MARKET}|{t['day']}", "acct": acct, "book": f"{acct}|{MARKET}", "mkt": MARKET, "sym": SHARE, "variant": "v1", "setup": NAMES[acct], "side": 1,
            "date": t["day"], "entry_t": t["t"], "exit_t": None if still else t["exit_t"], "exit_date": last_day if still else t["exit_day"], "entry": float(entry),
            "stop": None if t["stop"] is None else float(t["stop"]), "target": None, "exit": float(out), "reason": "open" if still else t["why"], "unit": float(unit),
            "r_net": float(net / unit), "r_gross": float((out - entry) / unit), "cost_r": float((out - entry - net) / unit), "open": still, "last": float(out), "rank": 1,
            "fixed_qty": float(t["qty"])}


def _held(pos: dict, last: float) -> str:
    return f"Holds {_in(pos['qty'])} shares bought at {_rs(pos['entry'])} on {_day(pos['day'])}, now {_rs(last)}."


def _swing_words(acct: str, r: dict, T: Table, nxt: str) -> tuple[str, str]:
    """(state, words) of an account that holds for days."""
    L, n = T.next_close(), T.n - 1
    pos, order, close, last = r["pos"], r["order"], float(T.c[n]), float(T.c[-1])
    under50 = f"after a close under about {_rs(L['a50'])}, the 50-day average"
    if pos:
        words = _held(pos, last)
        if order:
            why = "it was the 20th trading day" if order["why"] == "time exit" else \
                f"the last close, {_rs(close)}, was " + (f"above the 5-day average, {_rs(T.a5[n])}" if acct == "CUP-04" else f"under the 50-day average, {_rs(T.a50[n])}")
            return "in trade", f"{words} Sells at the open on {_day(nxt)}: {why}."
        if acct == "CUP-04":
            return "in trade", f"{words} Sells the morning after a close above about {_rs(L['a5'])}, the 5-day average."
        if acct == "CUP-02":
            return "in trade", f"{words} Stop at {_rs(pos['stop'])}. Sells the morning {under50}, or after 20 trading days (this is day {pos['days']})."
        return "in trade", f"{words} Sells the morning {under50}."
    if order:
        why = {"CUP-01": f"the last close, {_rs(close)}, is above the 50-day average, {_rs(T.a50[n])}",
               "CUP-02": f"the day dipped to the 21-day average and closed above it at {_rs(close)}", "CUP-03": f"the last close, {_rs(close)}, is the highest of a year",
               "CUP-04": f"RSI(2) is {T.rsi[n]:.0f} after two days of selling"}[acct]
        stop = f" It does not buy at or under {_rs(order['stop'])}, its stop." if order["stop"] is not None else ""
        return "armed", f"Buys at the open on {_day(nxt)}: {why}.{stop}"
    if T.live:                                                        # flat inside a session: what today's close decides
        nxt = T.live
    when = f"on {_day(nxt)}"
    if acct == "CUP-01":
        return "running", f"No position. Buys the morning after a close above about {_rs(L['a50'])}, the 50-day average."
    if acct == "CUP-02":
        rising = T.a50[n] > T.a50[n - 10]
        return "running", f"No position. Waits for a day that dips to the 21-day average and closes back above it: {when} a close above about {_rs(L['a21'])}." \
            + ("" if rising else " The 50-day average must rise first.")
    if acct == "CUP-03":
        return "running", f"No position. Waits for a close above {_rs(L['top'])}, the highest close of the last 250 sessions."
    return "running", f"No position. Waits for RSI(2) under 10: {when} a close under about {_rs(L['rsi'])}."


def _day_words(r: dict, T: Table, nxt: str) -> tuple[str, str]:
    """(state, words) of CUP-05."""
    now = r["today"]
    if now and now["day"] > T.d[T.n - 1]:
        t, name = now["trade"], _day(now["day"])
        if now["state"] == "first hour":
            return "running", "The first hour is running" + (f"; its high so far is {_rs(now['high'])}." if now["high"] else ".")
        if now["state"] == "armed":
            return "armed", f"Buys if the price goes above {_rs(now['high'])}, the first hour's high, before 14:00. Stop at {_rs(now['low'])}."
        if now["state"] == "open":
            return "in trade", f"Holds {_in(t['qty'])} shares bought at {_rs(t['entry'])} at {_clock(t['t'])}. Stop at {_rs(t['stop'])}, sold at 15:15 at the latest."
        if now["state"] == "closed":
            return "running", f"Today's trade is closed: Rs {_in(t['pnl'])} ({100 * t['pnl'] / (r['cash'] - t['pnl']):+.2f}%)."
        return "running", f"No trade on {name}: {now['why']}."
    n = T.n - 1
    if T.c[n] > T.a50[n]:
        return "armed", f"Ready for {_day(nxt)}: buys if the price goes above the high of 09:15-10:15 before 14:00, sells by 15:15."
    return "running", f"No trade on {_day(nxt)}: the last close, {_rs(T.c[n])}, is not above the 50-day average, {_rs(T.a50[n])}."


def _level(acct: str, r: dict, T: Table) -> dict | None:
    """The one price that matters next for an account, for the page: {"side", "at", "price"}; at: open | close above | close under | above | stop."""
    L = {k: round(v, 2) for k, v in T.next_close().items()}
    if acct == DAY:
        now = r["today"]
        if now and now["day"] > T.d[T.n - 1] and now["state"] in ("armed", "open"):
            return {"side": "buy", "at": "above", "price": now["high"]} if now["state"] == "armed" else {"side": "sell", "at": "stop", "price": now["low"]}
        return None
    if r["order"]:
        return {"side": r["order"]["side"], "at": "open", "price": None}
    if r["pos"]:
        return {"side": "sell", "at": "close above", "price": L["a5"]} if acct == "CUP-04" else {"side": "sell", "at": "close under", "price": L["a50"]}
    return {"side": "buy", "at": "close under", "price": L["rsi"]} if acct == "CUP-04" else \
        {"side": "buy", "at": "close above", "price": {"CUP-01": L["a50"], "CUP-02": L["a21"], "CUP-03": L["top"]}[acct]}


def work_out(S: Store, start: str, today: dict | None, late: str | None = None) -> dict:
    """All five accounts from their start to this minute: {"docs", "final", "signals", "page"}. late: a session that is over and has no official row, although the next
    one has begun."""
    T = S.table(today)
    last_day, price = T.d[-1], float(T.c[-1])
    nxt = next_session(T.d[T.n - 1])

    def moment(day: str, px: float) -> int:
        x = today if today and today["day"] == day else S.candles(day)
        b = next((i for i in range(NB) if str(i) in x["bars"] and x["bars"][str(i)][2] <= px + 1e-9), None)
        return at(day, "15:30") if b is None else at(day, "09:15") + 300 * b

    R = {a: swing(a, T, start, moment) for a in SWING}
    R[DAY] = intraday(S, T, start, today, late)
    open_day = R[DAY]["today"]["trade"] if R[DAY]["today"] and R[DAY]["today"]["state"] == "open" else None
    R[DAY]["pos"], R[DAY]["order"] = open_day, None
    docs, signals, acc = {}, {}, {}
    seen = at(today["day"], "09:15") + 300 * (today["upto"] + 1) if today and today["bars"] and today["upto"] >= 0 else None      # the end of the last candle that counts
    for a in IDS:
        r = R[a]
        docs[a] = [_doc(a, t, price, last_day) for t in r["trades"]] + ([_doc(a, r["pos"], r["pos"].get("last", price), last_day)] if r["pos"] else [])
        state, words = _day_words(r, T, nxt) if a == DAY else _swing_words(a, r, T, nxt)
        if T.odd:
            words = f"{words} Today {T.odd}."
        if late:
            state, words = "stale", f"NSE's official prices of {_day(late)} are not here yet, so nothing after that day is decided. {words}"
        signals[a] = {"cup": [state, words], "day": today["day"] if today and today["bars"] else None, "seen": seen, "last": T.d[T.n - 1]}
        value = r["cash"] + sum(round(d["fixed_qty"] * d["r_net"] * d["unit"], 2) for d in docs[a] if d["open"])
        acc[a] = {"state": state, "words": words, "value": round(value), "level": _level(a, r, T), "stop": round(r["pos"]["stop"], 2) if r["pos"] and r["pos"]["stop"] is not None else None}
    n = T.n - 1
    k = max(0, len(T.d) - 130)
    fin = lambda x: None if x != x else round(float(x), 2)                                                                                 # noqa: E731
    page = {"last": T.d[n], "close": fin(T.c[n]), "next": nxt, "today": T.live, "price": round(price, 2), "clock": _clock(seen) if seen and T.live else None,
            "lines": {"a5": fin(T.a5[n]), "a21": fin(T.a21[n]), "a50": fin(T.a50[n]), "a200": fin(T.a200[n]), "top": fin(T.next_close()["top"]), "rsi": fin(T.rsi[n])},
            "chart": [[T.d[i], fin(T.c[i]), fin(T.a21[i]) if i < T.n else None, fin(T.a50[i]) if i < T.n else None] for i in range(k, len(T.d))],
            "marks": [[x["date"], 1, round(x["entry"], 2), a] for a in SWING for x in docs[a]] + [[x["exit_date"], -1, round(x["exit"], 2), a] for a in SWING for x in docs[a] if not x["open"]],
            "accounts": acc, "note": f"NSE's official prices of {_day(late)} are not here yet" if late else T.odd}
    final = {a: (R[DAY]["final"] or "0000-00-00") if a == DAY else T.d[n] for a in IDS}
    return {"docs": docs, "final": final, "signals": signals, "page": page, "table": T, "runs": R}


# ── the desk's side ──────────────────────────────────────────────────────────────────

def live_rows(data, now: datetime, fetch) -> list:
    """The share's candles of today: from the file of the Stocks Intraday Top 10's job if it was written after the newest candle ended, else from the backend itself
    (fetch: feeds.today_bars)."""
    if not (is_session(now.date()) or now.weekday() >= 5) or not "09:20" <= now.strftime("%H:%M") <= "16:45":
        return []
    try:
        x = json.loads((Path(data) / "stocks_top" / "live.json").read_text(encoding="utf-8"))
        if x["day"] == now.date().isoformat() and datetime.fromisoformat(x["at"]).timestamp() >= now.timestamp() // 300 * 300 + 5 and x["stocks"].get(SHARE):
            return x["stocks"][SHARE]
    except Exception:  # noqa: BLE001 - not there, or old: the backend is asked
        pass
    return (fetch("stocks").get("stocks") or {}).get(SHARE) or []


def news(data, intraday_dir, start: str, now: datetime, fetch) -> dict:
    """One pass: new official days, new candles, days finished, and the five accounts worked out from their start."""
    S = Store(data, intraday_dir)
    day = now.date().isoformat()
    if day > S.last()[0] and day >= start:                             # first of all: they cannot be had again
        S.take(day, live_rows(data, now, fetch), now)
    S.renew(now)
    S.finish(start, now)
    today = S.candles(day) if day > S.last()[0] and day >= start else None
    late = next((d for d in _days(S.last()[0], day) if S.candles(d)["bars"]), None)      # seen live, and NSE's row of it is still missing
    return work_out(S, start, S.candles(late) if late else today, late)


def signature(res: dict) -> str:
    """Changes when a trade, a word or a price for the page has changed."""
    return str(zlib.crc32(json.dumps([res["docs"], res["final"], res["signals"], res["page"]], sort_keys=True).encode()))


def _days(a: str, b: str) -> list:
    """The dates after a and before b."""
    d, out = date.fromisoformat(a) + timedelta(days=1), []
    while d.isoformat() < b:
        out.append(d.isoformat())
        d += timedelta(days=1)
    return out


def state(sig: dict, now: datetime, live: bool) -> tuple[str, str]:
    """The row's state at this minute: the words of the last pass, unless a session goes on without new prices. live: the desk's share feed has candles of today; it
    tells a holiday of the exchange from a feed without this share."""
    if not sig.get("cup"):
        return "armed", "Ready: the first pass of the desk works it out."
    n = now.astimezone(IST)
    clock, session = n.strftime("%H:%M"), is_session(n.date()) and "09:15" <= n.strftime("%H:%M") < "15:30"
    if session and clock >= "09:35":
        if sig["day"] != n.date().isoformat():
            return ("stale", "No live price of Cupid yet today, so nothing is traded; the day is worked out this evening from the exchange's prices.") if live else \
                ("no data", "No live candles of today yet (on an NSE holiday this is expected).")
        if sig["seen"] and now.timestamp() - sig["seen"] > 1500:
            return "stale", f"No new price of Cupid since {_clock(sig['seen'])} IST: nothing is decided on old prices."
    return sig["cup"][0], sig["cup"][1]
