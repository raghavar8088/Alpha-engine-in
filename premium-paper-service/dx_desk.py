"""The Delta-options paper books (catalog.DXO, source youtube_delta_options; backend/research/youtube_delta_options_2026_12):
option strategies from YouTube on Delta Exchange India's real BTC and XAUT option quotes, recorded every minute by
dx_chain.py. Run by `cycle.py options` every OPTIONS_EVERY_S.

Each book is its strategy's engine (dx_engine.Engine) carried from cycle to cycle: its state (open position, waiting
orders, counters) is saved after every cycle in DATA/dxo_state/<book>.json, and a cycle feeds it only the snapshots
recorded since. Finished trades are written sealed (they never change); the open position is rewritten every cycle,
marked at the last snapshot's mid. A strategy decision on a snapshot older than LATE_S when it is processed opens
nothing (quotes that arrive late feed exits, never new entries), as for the channel books.

Paper only: nothing here can reach a broker.
"""

from __future__ import annotations

import json
import logging
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import catalog as C
import dx_chain as X
import ledger as L
from settings import DATA

log = logging.getLogger("premium.dxo")
# the study's own code, at the same relative place as in the repo (as research.py finds the others, without importing them)
ROOT = Path(os.getenv("PREMIUM_REPO_ROOT") or Path(__file__).resolve().parents[1])
sys.path.insert(0, str(ROOT / "backend" / "research" / "youtube_delta_options_2026_12"))
STATE = DATA / "dxo_state"
LATE_S = 1200
UND = {"BTC_OPT": "BTC", "XAUT_OPT": "XAUT"}
SEALED_ALL = "9999-12-31"        # a finished trade is final at once: its quotes were recorded and never change


def _start_t(acct_id: str | None = None) -> int:
    """A book's start: its list's (settings.dxo_start; list 1 without an id)."""
    import settings as S
    return S.dxo_start(getattr(C, "DXO_LIST", {}).get(acct_id, 1)) if acct_id else S.DXO_START_T


def _state_file(acct: str, mk: str, slot=None) -> Path:
    return STATE / (f"{acct}__{mk}.json" if slot is None else f"{acct}__{mk}__s{slot}.json")


def _load(acct: str, mk: str, slot=None) -> dict | None:
    try:
        return json.loads(_state_file(acct, mk, slot).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None


def _save(acct: str, mk: str, slot, st: dict) -> None:
    f = _state_file(acct, mk, slot)
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, separators=(",", ":")), encoding="utf-8")
    os.replace(tmp, f)


def _seed(cls, start_t: int) -> list | None:
    """A strategy that needs price history from before its first snapshot (cls.SEED: the gold moving averages) gets
    the index's closed bars up to start_t from Delta's public candles, once, when its book is created; the state file
    keeps them, so later cycles never fetch again (and a replay sees the same history)."""
    sd = getattr(cls, "SEED", None)
    if not sd:
        return None
    width = {"1h": 3600, "1d": 86400}[sd["resolution"]]
    frm = start_t - width * (sd["bars"] + 24)
    q = urllib.parse.urlencode({"resolution": sd["resolution"], "symbol": sd["symbol"], "start": frm, "end": start_t})
    req = urllib.request.Request(f"{X.API}/v2/history/candles?{q}", headers={"User-Agent": "premium-paper-desk"})
    with urllib.request.urlopen(req, timeout=20) as r:
        bars = json.load(r).get("result") or []
    done = [b for b in bars if b.get("close") is not None and int(b["time"]) + width <= start_t]
    if sd.get("ohlc"):                           # [t, open, high, low, close] (list 4's daily and hourly ranges, 11 Dec 2026)
        out = sorted([int(b["time"]), float(b["open"]), float(b["high"]), float(b["low"]), float(b["close"])] for b in done)
    else:
        out = sorted([int(b["time"]), float(b["close"])] for b in done)
    return out[-sd["bars"]:]


def _day(t: int) -> str:
    return datetime.fromtimestamp(t, timezone.utc).date().isoformat()


def _mon(sym: str) -> str:
    d = sym.rsplit("-", 1)[1]
    return datetime(2000 + int(d[4:6]), int(d[2:4]), int(d[0:2])).strftime("%d %b")


def describe(tr: dict, und: str) -> str:
    """'BTC 11 Dec: sold 46000 P + sold 49000 C' from the position's first legs (later legs: '+ adjusted')."""
    legs = tr["legs"]
    first = [x for x in legs if x["entry_t"] == tr["entry_t"]] or legs[:1]
    exps = sorted({_mon(x["sym"]) for x in first})
    parts = []
    for x in first:
        typ, _, k, _ = x["sym"].split("-")
        n = f"{x['ratio']}x " if x["ratio"] != 1 else ""
        parts.append(f"{'sold' if x['side'] < 0 else 'bought'} {n}{k} {typ}{'' if len(exps) == 1 else ' ' + _mon(x['sym'])}")
    more = " (adjusted)" if len(legs) > len(first) else ""
    return f"{und} {'/'.join(exps)}: " + " + ".join(parts) + more


def to_doc(acct: str, mk: str, tr: dict, last_t: int, slot=None) -> dict:
    """An engine trade as a ledger document (per unit; the ledger sizes the units)."""
    und = UND[mk]
    risk = max(float(tr["risk"] or 0.0), 1e-6)
    credit = float(tr["credit"])
    exit_val = None
    if not tr["open"]:
        exit_val = abs(sum(x["side"] * x["ratio"] * (x["exit"] or 0.0) for x in tr["legs"] if x["entry_t"] == tr["entry_t"]))
    return {
        "_id": f"{acct}|{mk}|{tr['entry_t']}" + ("" if slot is None else f"|s{slot}"), "acct": acct, "book": f"{acct}|{mk}", "mkt": mk, "sym": describe(tr, und),
        "variant": "V0", "setup": tr["setup"], "side": -1 if credit > 0 else 1, "date": _day(tr["entry_t"]),
        "entry_t": int(tr["entry_t"]), "exit_t": None if tr["open"] else int(tr["exit_t"]),
        "exit_date": _day(last_t if tr["open"] else tr["exit_t"]), "entry": round(abs(credit), 6),
        "stop": _n(tr.get("stop")), "target": _n(tr.get("target")), "exit": _n(exit_val), "reason": tr["reason"],
        "unit": round(risk, 6), "r_net": round(tr["net"] / risk, 6), "r_gross": round(tr["gross"] / risk, 6),
        "cost_r": round(tr["fees"] / risk, 6), "open": bool(tr["open"]), "last": _n(abs(tr["last"])) if tr["open"] and tr["last"] is not None else None,
        "rank": None, "margin_unit": round(float(tr["margin"] or 0.0), 6) or None, "legs": tr["legs"], "und": und,
        "net_usd_unit": round(tr["net"], 6), "info": tr.get("info") or {},
    }


def _n(x):
    return None if x is None else round(float(x), 6)


def run(db, now: datetime) -> dict:
    """One cycle: every Delta-options book over the snapshots recorded since its last cycle."""
    import dx_engine as E
    import dx_strategies as DS
    start_t = _start_t()
    now_ts = time.time()
    books = [(a, mk) for a, mk, _v in C.books_in("options") if a.source not in (getattr(C, "BYO", None), getattr(C, "BOV", None), getattr(C, "BOW", None), getattr(C, "TPO", None), getattr(C, "TBO", None), getattr(C, "BO117", None), getattr(C, "BO123", None),
                                                                                      getattr(C, "GOB", None), getattr(C, "GR70", None),
                                                                                      getattr(C, "GR246", None), getattr(C, "GR266", None))]      # GOB, GR70, GR246, GR266: their own jobs, gold_options50/desk.py
    # the Bitcoin option buyers have their own steps (btc_opt_versions.py, btc_opt_web.py)
    errors: dict = {}
    info: dict = {"trades": 0, "books": len(books), "errors": errors, "optchain": {}}
    for und in sorted({UND[mk] for _, mk in books}):
        engines = []                                     # (account, market, slot, engine)
        for a, mk in books:
            if UND[mk] != und:
                continue
            try:
                rec = DS.STRATEGIES[a.id]
                t0 = max(_start_t(a.id), rec.start_t or 0)
                if now_ts < t0:                          # not started: no state yet, so a book whose history is seeded
                    info["waiting"] = info.get("waiting", 0) + 1   # (the gold averages) gets every bar up to its start
                    continue
                for slot in rec.slots:
                    eng = E.Engine(rec.cls(slot), und, t0)
                    st = _load(a.id, mk, slot)
                    if st:
                        eng.load(st)
                    else:
                        try:
                            h = _seed(rec.cls, t0)
                            if h:
                                eng.s["h"] = h
                        except Exception as exc:  # noqa: BLE001 - the book warms up on recorded quotes instead
                            log.warning("%s seed: %s", a.id, exc)
                            eng.note("no seed: warming up on recorded quotes")
                    eng.live_cut = int(now_ts - LATE_S)
                    engines.append((a, mk, slot, eng))
            except Exception as exc:  # noqa: BLE001 - one broken book must not stop the others
                log.exception("%s %s", a.id, mk)
                errors[f"{a.id}|{mk}"] = str(exc)[:200]
        if not engines:
            continue
        from_t = min((e.last_t + 1) if e.last_t is not None else e.start_t - 120 for *_, e in engines)
        try:
            snaps = list(X.read_snaps(und, from_t))
        except Exception as exc:  # noqa: BLE001
            log.exception("option chain %s", und)
            errors[f"feed {und}_OPT"] = str(exc)[:200]
            continue
        last_t = snaps[-1]["t"] if snaps else None
        info["optchain"][und] = {"last_t": last_t, "spot": snaps[-1].get("s") if snaps else None, "read": len(snaps)}
        if not snaps:
            continue
        broken: set = set()
        mark_ch = None                                   # the last minute with quotes: open trades are marked there
        for snap in snaps:                               # one parsed chain per minute, shared by the books
            ch = E.Chain(snap)
            if ch.spot is not None and ch.rows:
                mark_ch = ch
            for a, mk, slot, eng in engines:
                if (a.id, mk) in broken:
                    continue
                try:
                    eng.step(snap, ch)
                except Exception as exc:  # noqa: BLE001 - the book stops here; its state is not saved
                    log.exception("%s %s", a.id, mk)
                    errors[f"{a.id}|{mk}"] = str(exc)[:200]
                    broken.add((a.id, mk))
        by_book: dict = {}
        for a, mk, slot, eng in engines:
            by_book.setdefault((a.id, mk), []).append((slot, eng))
        for (acct, mk), group in by_book.items():
            if (acct, mk) in broken:
                continue
            try:
                docs = []
                for slot, eng in group:
                    docs += [to_doc(acct, mk, tr, last_t, slot) for tr in eng.trades]
                    op = eng.open_trade(mark_ch or E.Chain({"t": last_t, "s": None, "q": []}))  # no quotes: at entry
                    if op is not None:
                        docs.append(to_doc(acct, mk, op, last_t, slot))
                # every slot's trades together: persist replaces all the book's unsealed documents
                info["trades"] += L.persist(db, acct, mk, docs, _day(start_t), SEALED_ALL, True)
                for slot, eng in group:
                    eng.trades = []
                    _save(acct, mk, slot, eng.dump())
                _signal(db, acct, mk, [eng for _, eng in group], last_t)
            except Exception as exc:  # noqa: BLE001
                log.exception("%s %s", acct, mk)
                errors[f"{acct}|{mk}"] = str(exc)[:200]
    touched = sorted({a.id for a, _ in books})
    if touched:
        L.update_accounts(db, touched)
    return info


def _signal(db, acct: str, mk: str, engs: list, last_t: int) -> None:
    """The book's latest state for the status page (premium_books.signal, as the channel books write)."""
    today = _day(last_t)
    n_today = sum(int((e.s.get("entries") or {}).get(today, 0)) for e in engs)
    last = max((e.s.get("last_entry_t") or 0 for e in engs), default=0) or None
    notes: dict = {}
    for e in engs:
        for k, v in e.notes.items():
            notes[k] = notes.get(k, 0) + v
    db.premium_books.update_one({"_id": f"{acct}|{mk}"}, {"$set": {"signal": {
        "last_t": last, "today": bool(last) and _day(last) == today,
        "taken": None, "why": None, "n_today": n_today, "notes": notes}, "signal_at": datetime.now(timezone.utc)}}, upsert=True)
