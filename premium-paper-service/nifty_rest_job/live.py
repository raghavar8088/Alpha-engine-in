"""Paper trading of the last 14 NIFTY option strategies of the 75 that were taken from YouTube videos and backtested (the owner, 30 Dec 2026: "if any strategies are
not added add those also to the premium strategies module for the paper trading"), from Monday 4 Jan 2027, 09:15 IST. Paper only: it reads recorded prices and
writes its own files; nothing here can reach a broker. nifty_videos_rest.py has the rules, which are the backtest's own and never change.

The prices are the app's recorded quotes: bought at the ask, sold at the bid, Angel One's charges by order. A book goes through a session's minutes once, in order,
and keeps its place in OUT/books/<account>.json, so a trade that has been made stays as it is and a position is carried from day to day. An entry whose minute this
job comes to more than LATE_S too late is not made.

It runs beside the desk in a small container of its own with limits. OUT/result.json is what the desk reads (nifty_rest.py turns it into its ledger's trades): every
account's open trades and the finished ones of the last days. OUT/error.json says why the last run could not finish. A strategy that fails keeps its last good
file and says so; it never stops the others, and it goes on from there in the next run.
usage: python live.py          one run (ends at once when there is nothing to do)"""
from __future__ import annotations

import json
import logging
import os
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = Path(os.getenv("NVR_OUT", "/out"))
APP = os.getenv("NVR_APP", "/kit/app/premium-paper-service")
sys.path[:0] = [str(HERE)]
sys.path += [APP, str(Path(APP).parent / "shared")]
import numpy as np  # noqa: E402

import nifty_videos as NV  # noqa: E402
import nifty_videos_rest as R  # noqa: E402

log = logging.getLogger("rest")
IST = timezone(timedelta(hours=5, minutes=30))
START = os.getenv("NVR_START", "2027-01-04")
LATE_S, CLOSED_AT, HISTORY_DAYS = 1200, "15:45", 160                     # 160 calendar days: 040-1 needs NIFTY's last 52 daily candles


# ── what a run reads (test_live.py puts recorded days in their place) ────────────────────────────────────────────────

def chain_files() -> dict:
    """{day: the recorder's file}"""
    import feeds  # noqa: F401 - first: it makes the study folders known, and ze_opt is in one of them
    import ze_opt as O
    files: dict = {}
    for p in Path(O.CHAIN_DIR).glob("*.jsonl*"):
        if p.suffix == ".gz" or p.name[:10] not in files:
            files[p.name[:10]] = p
    return files


def load_chain(path):
    import ze_opt as O
    return O.load_day(path)


def nifty(now: datetime):
    """NIFTY's minutes: the app's store, and today's finished ones from the app itself."""
    import feeds as F
    return F.index_market("NIFTY", now.date() - timedelta(days=HISTORY_DAYS), F.today_bars("index").get("NIFTY"), now)[0]


def holidays():
    try:
        from tradingai_shared.nse_calendar import NSE_HOLIDAYS
        return NSE_HOLIDAYS
    except Exception:  # noqa: BLE001 - the fixed holidays are in nifty_videos
        return {}


# ── files and words ──────────────────────────────────────────────────────────────────────────────────────────────────

def write(p: Path, x) -> None:
    t = p.with_name(p.name + ".new")
    t.write_text(json.dumps(x, default=float), encoding="utf-8")
    os.replace(t, p)


def read(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def clock(t: float) -> str:
    return datetime.fromtimestamp(t, IST).strftime("%H:%M")


def money(x: float) -> str:
    """Rs 12,34,567, a minus sign in front of a loss."""
    n = f"{abs(x):.0f}"
    head, tail, parts = n[:-3], n[-3:], []
    while head:
        parts.insert(0, head[-2:])
        head = head[:-2]
    return ("-" if x < 0 and n != "0" else "") + "Rs " + ",".join([*parts, tail])


def rupees(x: dict) -> float:
    return x["r_net"] * x["unit"] * x["fixed_qty"]


def words(b, docs: list, day: str, at: str | None, over: bool) -> list:
    """The row's state for the page: [state, words]. day: the session it has worked through, to `at`."""
    held = [x for x in docs if x["open"]]
    shut = [x for x in docs if not x["open"] and x["exit_date"] == day]
    done = f"{len(shut)} trade{'' if len(shut) == 1 else 's'} finished today, {money(sum(map(rupees, shut)))} after charges." if shut else ""
    if held:
        x = held[-1]
        more = f" and {len(held) - 1} more" if len(held) > 1 else ""
        return ["in trade", f"{'Holds' if x['side'] > 0 else 'Has sold'} {x['sym']}, {x['fixed_qty'] // R.NV.LOT} lot{'s' if x['fixed_qty'] > R.NV.LOT else ''} at Rs {x['entry']:.2f}, "
                            f"now Rs {x['last']:.2f} ({at} IST){more}. {done}".strip()]
    f = b.signal(day)
    n = f["n_today"]
    last = f" The last one was not taken: {f['why']}." if n and f["taken"] is False and f["why"] else ""
    if over:
        return ["armed", done or ("No trade today: no signal." if not n else f"No trade today, {n} signal{'' if n == 1 else 's'}.{last}")]
    return ["running", f"Watching ({at} IST), {n} signal{'' if n == 1 else 's'} so far. {done}{last}".strip()]


# ── one run ──────────────────────────────────────────────────────────────────────────────────────────────────────────

def publish(now: datetime, acc: dict, day: str | None, at: str | None, over: bool) -> None:
    """result.json. day: the last session worked through; over: to its end; since: finished trades before it are no longer repeated."""
    write(OUT / "result.json", dict(made=now.isoformat(), at=int(now.timestamp()), day=day, clock=at, over=over, accounts=acc,
                                    since=(date.fromisoformat(day) - timedelta(days=R.KEEP_DAYS)).isoformat() if day else None))


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", stream=sys.stdout)
    t0, now = time.time(), datetime.now(IST)
    today, closed = now.date().isoformat(), now.strftime("%H:%M") >= CLOSED_AT
    folder = OUT / "books"
    folder.mkdir(parents=True, exist_ok=True)
    old = read(OUT / "result.json")
    if not old:
        publish(now, {r.id: dict(docs=[], say=["armed", "Ready for its first session."], error=None) for r in R.RULES}, None, None, True)
        old = read(OUT / "result.json")
    y, m, d = map(int, START.split("-"))
    start_t = datetime(y, m, d, 9, 15, tzinfo=IST).timestamp()
    books, bad = {}, {}
    for r in R.RULES:
        try:
            state = NV.load_state(folder, r.id)
            if state is None and old["day"]:
                raise RuntimeError("its file is gone: its trades are kept as they are")
            books[r.id] = R.Book(r, state, start_t, now.timestamp() - LATE_S)
        except Exception as exc:  # noqa: BLE001 - one broken strategy must not stop the others
            bad[r.id] = exc
    files, since = chain_files(), min((b.next_day(START) for b in books.values()), default="9999")
    days = [d for d in sorted(files) if max(since, START) <= d <= today]
    if not days:
        return log.info("nothing to do") or 0
    hol, index, D = holidays(), NV.Index(nifty(now), today), None
    for d in days:                                                                       # one day's quotes at a time in the memory, however many there are to work through
        chain = load_chain(files[d])
        if chain is None or not len(chain.t):
            continue
        D = NV.Day(chain, index, NV.session_before(d, index, files, OUT, load_chain), hol, now.timestamp(), closed=d < today or closed)
        for i, b in list(books.items()):
            try:
                b.work(D)
                if b.s["day"] == d:
                    b.mark(D)
            except Exception as exc:  # noqa: BLE001 - it starts again from its file in the next run
                log.exception("%s", i)
                bad[i] = exc
                del books[i]
    if D is None:
        return log.info("no recorded quotes yet") or 0
    day, acc = D.date, {}
    at, over = clock(D.t_of(min(max(D.upto, -1) + 1, 375))), D.closed
    for r in R.RULES:
        was = old["accounts"].get(r.id) or dict(docs=[])
        try:
            if r.id in bad:
                raise bad[r.id]
            b = books[r.id]
            docs = b.docs()
            if len({x["_id"] for x in docs}) < len(docs):                               # the desk would refuse the whole result
                raise RuntimeError("two of its trades have one name")
            if gone := {x["_id"] for x in was["docs"] if x["open"] or x["exit_date"] >= day} - {x["_id"] for x in docs}:
                raise RuntimeError(f"{len(gone)} trade{'' if len(gone) == 1 else 's'} already made would go away")
            b.save(folder)
            acc[r.id] = dict(docs=docs, say=words(b, docs, day, at, over), error=None)
        except Exception as exc:  # noqa: BLE001
            if r.id not in bad:
                log.exception("%s", r.id)
            acc[r.id] = dict(docs=was["docs"], error=f"{type(exc).__name__}: {exc}"[:200],
                             say=["error", f"Its rule could not be worked out in the last run ({str(exc)[:120]}); it tries again at the next one. The trades are those of its last good run."])
    publish(now, acc, day, at, over)
    lines, err = [x for a in acc.values() for x in a["docs"]], [i for i, a in acc.items() if a["error"]]
    log.info("%s to %s%s: %d trades, %d open, %d errors, %.1fs%s", day, at, " (closed)" if over else "", len(lines), sum(x["open"] for x in lines), len(err), time.time() - t0,
             f": {err[0]} {acc[err[0]]['error']}" if err else "")
    return 0


def run() -> int:
    p = OUT / "error.json"
    try:
        r = main()
        p.unlink(missing_ok=True)
        return r
    except Exception as exc:  # noqa: BLE001 - said on the page; the next run tries again
        log.exception("the run stopped")
        OUT.mkdir(parents=True, exist_ok=True)
        write(p, dict(at=datetime.now(IST).isoformat(), error=f"{type(exc).__name__}: {exc}"[:240]))
        return 1


if __name__ == "__main__":
    np.seterr(all="ignore")
    sys.exit(run())
