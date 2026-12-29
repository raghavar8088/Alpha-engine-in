"""Top Grade 20 Strategies of 2,850 Rounds: NIFTY 50 Option Buying, the paper-trading job (accounts R2850-01 .. R2850-20, from Wednesday 30 Dec 2026, 09:15 IST; the owner, 30 Dec 2026:
"add the latest round top 20 strategies to the paper trading in the premium strategies module, name the tab as the top grade strategies and mention the round number"). Paper only: it reads recorded prices and writes its own files; nothing here can
reach a broker.

The rules and the prices: engine20.py. Every run works the session through from its first minute, with minutes that are never changed once seen, so a trade that
has been made stays as it is. A signal the job sees more than LATE_S too late is not traded. Each account begins a day with Rs 10,00,000 and what its finished
days have made or lost.

It runs beside the desk in a small container of its own with limits. OUT/result.json is what the desk reads (top_grade_2850.py turns it into its ledger's
trades); OUT/days/<day>.json are the finished days, OUT/minutes the stored minutes; OUT/error.json says why the last run could not finish. A strategy that fails
keeps the trades of its last good run (OUT/good.json) and says so; it never stops the others.
usage: python live20.py          one run (ends at once when there is nothing to do)"""

from __future__ import annotations

import json
import logging
import os
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = Path(os.getenv("R28_OUT", "/out"))
APP = os.getenv("R28_APP", "/kit/app/premium-paper-service")
sys.path[:0] = [str(HERE)]
sys.path += [APP, str(Path(APP).parent / "shared")]
import numpy as np  # noqa: E402

import engine20 as E  # noqa: E402

log = logging.getLogger("r28")
IST = timezone(timedelta(hours=5, minutes=30))
MARKET, FIXED = "NIFTY_R28", "2026-12-30"
START = os.getenv("R28_START", "2026-12-30")
LATE_S = int(os.getenv("R28_LATE_S", "1200"))
CLOSED_AT, KEEP, BACK = "15:45", 6, 130                      # KEEP: finished days that result.json repeats; BACK: calendar days of index minutes read
WHEN = {(0, 1, 2): "on expiry day and the two trading days before it", (0, 2, 3, 4, 5): "every day but the one before expiry", (0,): "on expiry day only",
        (1, 2, 3, 4, 5): "every day but expiry day"}


def inr(x: float) -> str:
    """Rupees with Indian commas."""
    s, n = str(abs(int(round(x)))), "-" if round(x) < 0 else ""
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        s = ",".join([head[max(i - 2, 0):i] for i in range(len(head), 0, -2)][::-1] + [tail])
    return f"{n}Rs {s}"


def write(p: Path, x) -> None:
    t = p.with_name(p.name + ".new")
    t.write_text(json.dumps(x, default=float), encoding="utf-8")
    os.replace(t, p)


def read(p: Path):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


# ── what a run needs ─────────────────────────────────────────────────────────────────────────────────────────────────

def index(F, name: str, since: date, live: dict, now: datetime) -> dict:
    """{day: [375, open high low close]} of an index, today's finished minutes included."""
    return E.T.index_days(F.index_market(name, since, live.get(name), now)[0])


def recorded(O) -> dict:
    """{day: the recorder's file}"""
    files: dict = {}
    for p in Path(O.CHAIN_DIR).glob("*.jsonl*"):
        if p.suffix == ".gz" or p.name[:10] not in files:
            files[p.name[:10]] = p
    return files


def finished() -> list[Path]:
    return sorted((OUT / "days").glob("????-??-??.json"))


def made() -> dict:
    """{finished day: {account: its rupees after charges}}"""
    return {p.stem: {i: sum(x["net"] for x in lines) for i, lines in read(p)["accounts"].items()} for p in finished()}


def money(results: dict, day: str) -> dict:
    """Each account's money at the start of a day: Rs 10,00,000 and what the days before it made or lost."""
    return {v.id: round(E.CAPITAL + sum(r.get(v.id, 0.0) for d, r in results.items() if d < day), 2) for v in E.BOOKS}


def session(chain, H, nifty: dict, bank: dict, closed: bool, holidays, now: float):
    S = E.DW.Session(chain)
    if S.exp is None or S.empty or S.upto < 0:
        return None
    return E.day_of(S, H, nifty, bank, E.DW.trading_days_left(S.date, S.exp, holidays), OUT / "minutes", closed, now)


# ── one session, all twenty ──────────────────────────────────────────────────────────────────────────────────────────

def words(v, D, trades: list, fate: dict, closed: bool) -> list:
    """The row's state for the page: [state, words]"""
    at, done = E.T.clock(D.done), [x for x in trades if not x["open"]]
    made = f"{len(done)} trade{'' if len(done) == 1 else 's'} finished today, {inr(sum(x['net'] for x in done))} after charges"
    if trades and trades[-1]["open"]:
        x = trades[-1]
        return ["in trade", f"Holds {E.DW.symbol(D.S.exp, x['K'], x['cp'])}, {x['lots']} lot{'' if x['lots'] == 1 else 's'} bought at Rs {x['buy']:.2f}, now Rs {x['last']:.2f} ({at} IST). {made}."]
    if D.expiry_in not in v.days:
        return ["armed", f"No trade today: it trades {WHEN[v.days]}."]
    seen = f"{fate['n']} signal{'' if fate['n'] == 1 else 's'}" + (f", the last at {E.T.clock(fate['last'])}" if fate["n"] else "")
    why = f" (not traded: {fate['why']})" if fate["n"] and not fate["taken"] else ""
    if closed:
        return ["armed", f"{made}; {seen}{why}." if trades else f"No trade: {seen}{why}." if fate["n"] else "No trade: no signal met its conditions."]
    return ["running", f"Watching ({at} IST), {seen} so far{why}. {made}."]


def work(D, cash: dict, closed: bool, late: float | None = None) -> dict:
    """All strategies on one session -> {id: {docs, say, error}}"""
    res = {}
    for v in E.BOOKS:
        try:
            trades, fate = E.trades_of(v, D, cash[v.id], closed, late)
            res[v.id] = {"docs": E.docs(v.id, MARKET, D, trades), "say": words(v, D, trades, fate, closed), "error": None}
        except Exception as exc:  # noqa: BLE001 - one broken strategy must not stop the others
            log.exception("%s", v.id)
            res[v.id] = {"docs": None, "say": ["error", ""], "error": f"{type(exc).__name__}: {exc}"[:200]}
    return res


def keep_good(day: str, res: dict) -> None:
    """A strategy that could not be worked out in this run shows the trades of its last good run on that day; the text says so."""
    old = read(OUT / "good.json") or {}
    old = old.get("accounts", {}) if old.get("day") == day else {}
    for i, a in res.items():
        if a["error"]:
            a["docs"] = old.get(i, [])
            a["say"] = ["error", f"Its rule could not be worked out in the last run ({a['error'][:120]}); it tries again at the next one. The trades are those of its last good run."]
    write(OUT / "good.json", {"day": day, "accounts": {i: a["docs"] for i, a in res.items()}})


def settle(res: dict) -> None:
    """A session that is over leaves nothing open: what a failed strategy still held is closed at its last known price."""
    for a in res.values():
        for x in a["docs"]:
            if x["open"]:
                x["open"], x["exit_t"], x["reason"] = False, x["entry_t"] - x["entry_t"] % 86400 + 36000, "closed at the last known price (the rule had stopped working)"


def publish(now: datetime, day: str | None, upto: int | None, res: dict | None, closed: bool) -> None:
    """result.json: the running session (or the last finished one) and the finished days before it"""
    old, acc = [read(p) for p in finished()[-KEEP:] if p.stem != day], {}
    for v in E.BOOKS:
        a = (res or {}).get(v.id) or {"docs": [], "say": ["armed", "Ready for the next session."], "error": None}
        acc[v.id] = {"docs": [x for d in old for x in d["accounts"].get(v.id, [])] + (a["docs"] or []), "say": a["say"], "error": a["error"]}
    write(OUT / "result.json", {"made": now.isoformat(), "at": int(now.timestamp()), "day": day, "days": [d["day"] for d in old] + ([day] if day else []),
                                "clock": E.T.clock(upto) if upto is not None else None, "final": max([d["day"] for d in old] + ([day] if closed and day else []), default=None),
                                "fixed": FIXED, "accounts": acc})


# ── one run ──────────────────────────────────────────────────────────────────────────────────────────────────────────

def main() -> int:
    t0, now = time.time(), datetime.now(IST)
    today, hhmm = now.date().isoformat(), now.strftime("%H:%M")
    (OUT / "days").mkdir(parents=True, exist_ok=True)
    if not (OUT / "result.json").exists():
        publish(now, None, None, None, False)
    import feeds as F
    import ze_opt as O
    try:
        from tradingai_shared.nse_calendar import NSE_HOLIDAYS
    except Exception:  # noqa: BLE001 - the fixed holidays are in dw_scalps
        NSE_HOLIDAYS = {}
    files, over, seeded = recorded(O), {p.stem for p in finished()}, E.History().days[-1]
    week = (date.fromisoformat(today) - timedelta(days=6)).isoformat()
    todo = [d for d in sorted(files) if max(START, week) <= d <= today and d not in over]
    kept = {p.stem for p in (OUT / "minutes").glob("????-??-??.npz")}
    before = [d for d in sorted(set(files) | kept) if seeded < d < today and d not in todo][-60:]           # sessions that only give their history
    need = [d for d in before if d in files and not (d in kept and E.load_day(OUT / "minutes" / f"{d}.npz")["final"])]
    if not todo and not need:
        log.info("nothing to do")
        return 0
    live = F.today_bars("index") if today in todo else {}
    since = date.fromisoformat(min(todo + need)) - timedelta(days=BACK)
    nifty, bank = (index(F, n, since, live, now) for n in ("NIFTY", "BANKNIFTY"))
    H, results = E.History(), made()
    for d in sorted(set(before) | set(todo)):
        if d not in todo and d not in need:
            old = E.load_day(OUT / "minutes" / f"{d}.npz")
            if old["done"] >= 0:
                H.add(d, old)
                nifty.setdefault(d, old["ix"])
            continue
        chain, closed = O.load_day(files[d]), d < today or hhmm >= CLOSED_AT
        D = None if chain is None else session(chain, H, nifty, bank, closed, NSE_HOLIDAYS, now.timestamp())
        if D is None:
            log.info("%s: no session yet", d)
            continue
        H.add(d, D.d)
        if d not in todo:
            log.info("%s kept as history", d)
            continue
        cash = money(results, d)
        res = work(D, cash, closed, LATE_S)
        keep_good(d, res)
        bad = [i for i, a in res.items() if a["error"]]
        done = closed and (not bad or d < today or hhmm >= "19:00")
        if done:
            settle(res)
            write(OUT / "days" / f"{d}.json", {"day": d, "accounts": {i: a["docs"] for i, a in res.items()}, "errors": {i: res[i]["error"] for i in bad}, "money": cash})
        publish(now, d, D.done, res, done)
        lines = [x for a in res.values() for x in a["docs"]]
        log.info("%s to %s%s: %d trades, %d open, %s, %d errors, %.1fs%s", d, E.T.clock(D.done), " (closed)" if closed else "", len(lines), sum(x["open"] for x in lines),
                 inr(sum(x["net"] for x in lines)), len(bad), time.time() - t0, f": {bad[0]} {res[bad[0]]['error']}" if bad else "")
        results[d] = {i: sum(x["net"] for x in a["docs"]) for i, a in res.items()}
    return 0


def run() -> int:
    p = OUT / "error.json"
    try:
        r = main()
        p.unlink(missing_ok=True)
        return r
    except Exception as exc:  # noqa: BLE001 - said on the page; the next run tries again
        log.exception("the run stopped")
        write(p, {"at": datetime.now(IST).isoformat(), "error": f"{type(exc).__name__}: {exc}"[:240]})
        return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", stream=sys.stdout)
    sys.exit(run())
