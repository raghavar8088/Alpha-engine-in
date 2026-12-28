"""One pass of the paper desk over the NIFTY option-buying strategies of the new YouTube videos (27 Dec 2026). Paper only: it reads recorded prices
and writes the paper ledger; nothing here can reach a broker. (The same way of working as yt592/run.py, with its own copy of the engine and its own
place on the disk, so neither set can disturb the other.)

cycle.run_index calls run() after every other index book, inside a try/except. A strategy works forward from the minute it stopped at: no minute is
looked at twice, a finished leg is sealed in the ledger at once, an open one is written again every pass. Where each strategy stands is kept in
DATA/nb/state.json (a copy of the day before's is kept for ten days); it is saved only after the ledger has the trades. The pass has a time limit:
strategies it does not reach go first in the next one, and an order the desk came too late for (20 minutes) is not taken.

What it reads: NIFTY and Bank Nifty minutes and India VIX (the app's own store and today's minutes the pass already holds), the recorded option chain,
and the desk's 5-minute stock candles, only when a strategy asks for them."""
from __future__ import annotations

import importlib
import json
import logging
import os
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np

from yt200 import book as B, eng as E, kit
from yt200.accounts import ROWS
from yt200.stocks import Stocks

log = logging.getLogger("premium.yt200")
FILES = tuple(sorted(p.stem for p in Path(__file__).parent.glob("s[0-9]*.py")))
SID = {r[0]: r[1] for r in ROWS}                         # the account -> the strategy it plays (R1-186: round 1, video 186)
HISTORY_DAYS, KEEP_TAPES, KEEP_STATES = 700, 40, 10       # calendar days of NIFTY minutes; sessions of quotes; days of state copies
BUDGET_S, SAVE_EVERY = 75.0, 40
CLOSED_AT = "15:45"


def sid_of(acct: str) -> str:
    """the account NB-001 plays the strategy R1-171"""
    return SID[acct]


def strategies() -> tuple[dict, dict]:
    """-> ({id: strategy}, {file: what is wrong with it}); a broken file takes only its own strategies away"""
    bad = {}
    for f in FILES:
        try:
            importlib.import_module(f"yt200.{f}")
        except Exception as exc:  # noqa: BLE001
            log.exception("%s", f)
            bad[f] = f"{type(exc).__name__}: {exc}"
    for k, v in kit.resolve().items():
        bad[k] = f"plays the rule of {v[0]}, which is not there"
    return kit.REG, bad


# ------------------------------------------------------------------------------------------------------ what the pass reads
def _open_t(day: str) -> int:
    return E.Tape.slots(day)


def _replace(tmp: Path, to: Path) -> None:
    os.replace(tmp, to)


def history(II, name: str, folder: Path, today: str):
    """(dates, [days, 375, open high low close]) of an index from the app's minute store, kept in one file until the store has a newer day"""
    src = sorted((Path(II.DATA) / name).glob("*.csv.gz")); last = src[-1].stat() if src else None
    sig = f"2|{len(src)}|{src[-1].name if src else ''}|{last.st_size if last else 0}|{int(last.st_mtime) if last else 0}"; p = folder / f"idx_{name}.npz"
    try:
        with np.load(p, allow_pickle=False) as z:
            if str(z["sig"]) == sig: return [str(d) for d in z["dates"]], z["X"]
    except (OSError, KeyError, ValueError):
        pass
    d = II._build(name, II._read(name, date.fromisoformat(today) - timedelta(days=HISTORY_DAYS)))
    dates = [str(x) for x in d.dates]; X = np.stack([d.o, d.h, d.l, d.c], -1).astype(float)
    if name != "INDIAVIX":                                                    # closing-auction prints, not NIFTY's own (and none of them traded on)
        for i, x in enumerate(dates):
            if E.AUCTION[0] <= x <= E.AUCTION[1]: X[i, 360:] = np.nan
    tmp = folder / f"idx_{name}.tmp.npz"; np.savez(tmp, sig=np.array(sig), dates=np.array(dates), X=X); _replace(tmp, p)
    return dates, X


def live_row(mins, today: str):
    """today's finished minutes from the pass's own bars -> [375, 4], NaN where there is none yet"""
    row = np.full((375, 4), np.nan)
    if mins is None: return row
    t = np.asarray(mins.t, np.int64); a = int(np.searchsorted(t, _open_t(today))); k = (t[a:] - _open_t(today)) // 60; w = (k >= 0) & (k < 375)
    for j, x in enumerate((mins.o, mins.h, mins.l, mins.c)): row[k[w], j] = np.asarray(x, float)[a:][w]
    return row


def quote_row(x):
    """an index's minutes from the chain's own snapshots (one price at each minute's end): India VIX today, NIFTY where the store has no such day"""
    v = E.ffill(x); o, c = v[:375], v[1:376]; o = np.where(np.isfinite(o), o, c); seen = np.isfinite(np.asarray(x, float)[1:376]) | np.isfinite(np.asarray(x, float)[:375])
    f = np.flatnonzero(seen); c = c.copy(); c[(f[-1] + 1 if len(f) else 0):] = np.nan
    return np.stack([np.where(np.isfinite(c), o, np.nan), np.fmax(o, c) * np.where(np.isfinite(c), 1, np.nan), np.fmin(o, c) * np.where(np.isfinite(c), 1, np.nan), c], 1)


class Tapes:
    """the recorded option sessions; a finished one is kept as arrays, reading the recorder's file takes seconds"""

    def __init__(self, folder: Path, files: dict, load_day, today: str):
        self.folder, self.files, self.load_day, self.today, self.mem = folder / "tapes", files, load_day, today, {}
        self.folder.mkdir(parents=True, exist_ok=True)

    def __call__(self, d: str):
        if d not in self.mem:
            self.mem[d] = self._get(d)
            for k in sorted(self.mem)[:-8]: del self.mem[k]
        return self.mem.get(d)

    def _get(self, d):
        if d not in self.files: return None
        p = self.folder / f"{d}.npz"
        if d < self.today and p.exists():
            try:
                with np.load(p, allow_pickle=False) as z:
                    A, k = z["A"], json.loads(str(z["keys"]))
                return E.Tape(d, k["exps"], {(e, float(K), c): A[i + 1] for i, (e, K, c) in enumerate(k["keys"])}, A[0, :, 0], A[0, :, 1], A[0, :, 2])
            except (OSError, KeyError, ValueError):
                pass
        ch = self.load_day(self.files[d])
        if ch is None: return None
        r = E.Tape.of_chain(ch)
        if d < self.today:
            ks = list(r.q); A = np.full((len(ks) + 1, 377, 5), np.nan); A[0, :, 0], A[0, :, 1], A[0, :, 2] = r.spot, r.vix, r.t
            for i, x in enumerate(ks): A[i + 1] = r.q[x]
            tmp = self.folder / f"{d}.tmp.npz"; np.savez(tmp, A=A, keys=np.array(json.dumps({"exps": r.exps, "keys": ks}))); _replace(tmp, p)
            for old in sorted(self.folder.glob("????-??-??.npz"))[:-KEEP_TAPES]: old.unlink(missing_ok=True)
        return r


class LazyStocks:
    """the desk's 5-minute stock candles, read when the first strategy asks"""

    def __init__(self, load): self._load, self._s = load, None

    def _get(self):
        if self._s is None:
            try: self._s = self._load() or False
            except Exception:  # noqa: BLE001 - a rule that needs stocks then sees none
                log.exception("stocks"); self._s = False
        return self._s or None

    def day(self, d, sym, cut=None):
        s = self._get(); return s.day(d, sym, cut) if s else None

    def moves(self, d, j):
        s = self._get(); return s.moves(d, j) if s else {}

    def __getattr__(self, k):                                                 # whatever else a rule reads from stocks.Stocks
        s = None if k.startswith("_") else self._get()
        if s is None: raise AttributeError(k)
        return getattr(s, k)


def stocks_from(F, today: str):
    """NIFTY's 50 stocks from the desk's panel (the last 56 sessions) and today's finished candles from the backend"""
    with np.load(F.PANEL_FILE, allow_pickle=False) as z:
        at = {str(n): i for i, n in enumerate(z["names"])}; names = [n for n in E.NIFTY50 if n in at]; ix = [at[n] for n in names]
        days = [str(np.datetime64(int(x), "D")) for x in z["days"]]; a = {k: z[k][ix].astype(np.float32) for k in "ohlcv"}
    if not days or days[-1] < today:
        live = (F.today_bars("stocks") or {}).get("stocks") or {}; row = {k: np.full((len(names), 1, 75), np.nan, np.float32) for k in "ohlcv"}; base = _open_t(today)
        for i, n in enumerate(names):
            for r in live.get(n) or []:
                b = (int(r[0]) - base) // 300
                if 0 <= b < 75 and r[2] >= r[3] and r[4] > 0:
                    for k, x in zip("ohlcv", r[1:6]): row[k][i, 0, b] = x
        a = {k: np.concatenate([a[k], row[k]], 1) for k in "ohlcv"}; days.append(today)
    return Stocks(names, days, a)


def index_of(name, dates, X, day: str, row):
    """the index with today's row (or, for a session its store has not, that session's) added"""
    if day in dates or not np.isfinite(row[:, 3]).any(): return dates, X
    i = int(np.searchsorted(np.array(dates), day)) if dates else 0
    return dates[:i] + [day] + dates[i:], np.concatenate([X[:i], row[None], X[i:]])


# ------------------------------------------------------------------------------------------------------ where each strategy stands
def load_state(folder: Path) -> dict | None:
    """the last saved state; None if there has never been one. A file that cannot be read is an error, never a fresh start."""
    p = folder / "state.json"
    if not p.exists():
        if any(folder.glob("state*.json")): raise RuntimeError(f"{p} is gone but older copies are there: its trades are kept as they are")
        return None
    return json.loads(p.read_text())


def save_state(folder: Path, st: dict) -> None:
    tmp = folder / "state.tmp"; tmp.write_text(json.dumps(st, default=float)); _replace(tmp, folder / "state.json")


def keep_copy(folder: Path, day: str) -> None:
    """yesterday's last state, once a day"""
    p, q = folder / "state.json", folder / f"state-{day}.json"
    if p.exists() and day and not q.exists(): q.write_bytes(p.read_bytes())
    for old in sorted(folder.glob("state-*.json"))[:-KEEP_STATES]: old.unlink(missing_ok=True)


# ------------------------------------------------------------------------------------------------------ the pass
def run(db, books, nifty, bank, now: datetime, errors: dict, touched: set, *, F, II, O, L, R, S, holidays=None, budget: float = BUDGET_S):
    """books: [(account, market)]. Returns (documents written, the time of the last snapshot read)."""
    t0, today, hhmm = time.time(), now.date().isoformat(), now.strftime("%H:%M"); first = S.NB_START_DATE.isoformat(); folder = Path(S.DATA) / "nb"; folder.mkdir(parents=True, exist_ok=True)
    if today < first: return 0, None                                          # flat until then; the accounts already show
    acct = {sid_of(a.id): (a, mk) for a, mk in books}; key = lambda sid: f"{acct[sid][0].id}|{acct[sid][1]}"
    try:
        st = load_state(folder)
        if st is None:
            if db.premium_trades.count_documents({"book": {"$in": [key(s) for s in acct]}}, limit=1): raise RuntimeError(f"its file in {folder} is gone: its trades are kept as they are")
            st = {"v": 1, "day": "", "next": 0, "books": {}}
    except Exception as exc:  # noqa: BLE001 - nothing is touched
        log.exception("state"); errors.update({key(s): str(exc)[:200] for s in acct}); return 0, None
    reg, bad = strategies(); ids = sorted(acct); at = int(st.get("next") or 0) % max(len(ids), 1); order = ids[at:] + ids[:at]
    for sid in ids:
        if sid not in reg: errors[key(sid)] = f"its rule could not be loaded: {next(iter(bad.values()), 'unknown')}"[:200]
    files = {}
    for p in Path(O.CHAIN_DIR).glob("*.jsonl*"):
        if p.suffix == ".gz" or p.name[:10] not in files: files[p.name[:10]] = p
    start = {s: S.nb_start(acct[s][0].id) for s in ids}; since = {s: _from(st["books"].get(s), datetime.fromtimestamp(start[s], now.tzinfo).date().isoformat()) for s in ids}     # each from its own start
    days = [d for d in sorted(files) if min(since.values()) <= d <= today]
    if not days: return 0, None
    tapes = Tapes(folder, files, O.load_day, today); H = {n: history(II, n, folder, today) for n in ("NIFTY", "BANKNIFTY", "INDIAVIX")}; last_t, D = None, {}
    for d in days:
        t = tapes(d)
        if t is None or t.last < 1: continue
        last_t = int(t.t[t.last]); rows = {"NIFTY": live_row(nifty, d), "BANKNIFTY": live_row(bank, d), "INDIAVIX": quote_row(t.vix)}
        if d < today and not np.isfinite(rows["NIFTY"][:, 3]).any(): rows["NIFTY"] = quote_row(t.spot)
        for n in H: H[n] = index_of(n, *H[n], d, rows[n])
        if d in H["NIFTY"][0]: D[d] = t
    if not D: return 0, last_t
    E.setup(*(E.Index(n, *H[n], live=True) for n in ("NIFTY", "BANKNIFTY", "INDIAVIX")), tapes, LazyStocks(lambda: stocks_from(F, today)), holidays or {})
    for d, t in D.items():
        f = np.flatnonzero(np.isfinite(E.NIFTY.X[E.NIFTY.pos[d], :, 3])); cut = int(f[-1]) if len(f) else -1; closed = d < today or hhmm >= CLOSED_AT
        D[d] = E.Day(t, closed=True) if closed else E.Day(t.cut(cut + 1), cut=cut) if cut >= 0 else None
    D = {d: x for d, x in D.items() if x is not None}
    if st["day"] != today: keep_copy(folder, st["day"]); st["day"] = today; st["todo"] = list(ids)                  # every account once a day: its "today" starts at nothing
    todo = set(st.get("todo") or []); late = time.time() - S.NB_LATE_S; n_docs = done = 0
    for n, sid in enumerate(order):
        if time.time() - t0 > budget:
            st["next"] = ids.index(sid); errors["yt200"] = f"{len(order) - n} of {len(order)} strategies wait for the next pass (time limit)"; break
        if sid not in reg: continue
        a, mk = acct[sid]
        try:
            b = B.Book(reg[sid], st["books"].get(sid), start[sid], late); had = bool(b.s["pos"])
            for d in sorted(D):
                if d >= since[sid]: b.work(D[d])
            if b.error is not None: log.error("%s: %s", sid, b.error); errors[key(sid)] = f"{type(b.error).__name__}: {b.error}"[:200]
            if b.s["pos"] or b.closed or had:
                n_docs += L.persist(db, a.id, mk, b.docs(a.id, mk), first, "9999-12-31", True); touched.add(a.id)
            sg = b.signal(today)
            if sg != b.s.get("sg") or sid in todo: R.LAST_SIGNALS[key(sid)] = sg; b.s["sg"] = sg
            if sid in todo: touched.add(a.id); todo.discard(sid)
            st["books"][sid] = b.s; done += 1
        except Exception as exc:  # noqa: BLE001 - one broken strategy must not stop the others; it starts again from its saved state
            log.exception("%s", sid); errors[key(sid)] = f"{type(exc).__name__}: {exc}"[:200]
        if done and done % SAVE_EVERY == 0: st["todo"] = sorted(todo); save_state(folder, st)
    st["todo"] = sorted(todo); st["at"] = now.isoformat(); save_state(folder, st)
    log.info("yt200: %d strategies, %d documents, %.1fs", done, n_docs, time.time() - t0)
    return n_docs, last_t


def _from(s: dict | None, first: str) -> str:
    """the first session a strategy still has to look at"""
    if not s or not s.get("day"): return first
    return s["day"] if not s.get("over") else (date.fromisoformat(s["day"]) + timedelta(days=1)).isoformat()
