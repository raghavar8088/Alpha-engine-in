"""Paper trading of two rounds of the 2,000-round NIFTY option search (the owner, 29 Dec 2026: "at 1000 rounds top 20 strategies and 1900 rounds top 20 strategies into
paper trading in the premium strategies module"): accounts R1000-01 .. R1000-20 and R1900-01 .. R1900-20, from Thursday 31 Dec 2026, 09:15 IST. Paper only: it reads
recorded prices and writes its own files; nothing here can reach a broker. engine.py has the trading, rules.py the settings, which were fixed on 29 Dec 2026 and never change.

The prices are the app's recorded quotes: bought at the ask, sold at the bid, Angel One's charges by order. Every run works the session through from its first minute with
minutes that are never changed once stored (store/<day>.npz), so a trade that has been made stays as it is. An entry whose minute this job had more than LATE_S too late is
not made. The size of a trade comes from the account's own money, so the days are finished in order, each before the next one begins.

It runs beside the desk in a small container of its own with limits. OUT/result.json is what the desk reads (nifty_rounds.py turns it into its ledger's trades);
OUT/days/<day>.json are the finished days; OUT/error.json says why the last run could not finish. A strategy that fails keeps the trades of its last good run
(OUT/good.json) and says so; it never stops the others.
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
OUT = Path(os.getenv("NR_OUT", "/out"))
APP = os.getenv("NR_APP", "/kit/app/premium-paper-service")
sys.path[:0] = [str(HERE)]
sys.path += [APP, str(Path(APP).parent / "shared")]
import numpy as np  # noqa: E402

import dw_scalps as DW  # noqa: E402
import engine as E  # noqa: E402

log = logging.getLogger("rounds")
IST, MARKET = timezone(timedelta(hours=5, minutes=30)), "NIFTY_RND"
START = os.getenv("NR_START", "2026-12-31")
LATE_S, CLOSED_AT, HISTORY_DAYS, KEEP, BACK = 1200, "15:45", 150, 6, 6      # KEEP: finished days that result.json repeats; BACK: days an unfinished day is tried again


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


def load_chain(path, day: str):
    import ze_opt as O
    return O.load_day(path)


def markets(now: datetime) -> dict:
    """NIFTY's and Bank Nifty's minutes: the app's store, and today's finished ones from the app itself."""
    import feeds as F
    live, since = F.today_bars("index"), now.date() - timedelta(days=HISTORY_DAYS)
    return {n: F.index_market(n, since, live.get(n), now)[0] for n in ("NIFTY", "BANKNIFTY")}


def holidays():
    try:
        from tradingai_shared.nse_calendar import NSE_HOLIDAYS
        return NSE_HOLIDAYS
    except Exception:  # noqa: BLE001 - the fixed holidays are in dw_scalps
        return {}


# ── files ────────────────────────────────────────────────────────────────────────────────────────────────────────────

def write(p: Path, x) -> None:
    t = p.with_name(p.name + ".new")
    t.write_text(json.dumps(x, default=float), encoding="utf-8")
    os.replace(t, p)


def read(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def finished() -> list[Path]:
    return sorted((OUT / "days").glob("????-??-??.json"))


def rupees(x: dict) -> float:
    return x["r_net"] * x["unit"] * x["fixed_qty"]


def cash_before(day: str) -> dict:
    """Every account's money at the start of a day: its first money and every finished trade before."""
    out = {a: E.CAPITAL for a in E.BOOKS}
    for p in finished():
        if p.stem < day:
            for a, docs in read(p)["accounts"].items():
                out[a] += sum(rupees(x) for x in docs)
    return out


# ── one session, all accounts ────────────────────────────────────────────────────────────────────────────────────────

def money(x: float) -> str:
    """Rs 12,34,567, a minus sign in front of a loss."""
    n = f"{abs(x):.0f}"
    head, tail = n[:-3], n[-3:]
    parts = []
    while head:
        parts.insert(0, head[-2:])
        head = head[:-2]
    return ("-" if x < 0 and n != "0" else "") + "Rs " + ",".join([*parts, tail])


def words(v, trades: list, fate: dict, D, over: bool) -> list:
    """The row's state for the page: [state, words]."""
    at = E.T.clock(D.done)
    held, shut = [x for x in trades if x["open"]], [x for x in trades if not x["open"]]
    done = f"{len(shut)} trade{'' if len(shut) == 1 else 's'} finished today, {money(sum(x['net'] for x in shut))} after charges." if shut else ""
    if held:
        x = held[-1]
        return ["in trade", f"Holds {DW.symbol(D.S.exp, x['K'], x['cp'])}, {x['lots']} lot{'s' if x['lots'] > 1 else ''} bought at Rs {x['buy']:.2f}, "
                            f"now Rs {x['last']:.2f} ({at} IST). {done}".strip()]
    if D.expiry_in not in v.days:
        return ["armed", "Does not trade today: its rules leave out this day of the option's week."]
    n = fate["signals"]
    last = f" The last one, {E.T.clock(fate['at'])} IST, was not taken: {fate['why']}." if fate["why"] else ""
    if over:
        return ["armed", done or ("No trade today: no signal passed its conditions." if not n else f"No trade today, {n} signal{'' if n == 1 else 's'}.{last}")]
    if D.done > v.last and not n:
        return ["running", f"No signal passed its conditions today; its time to buy ended at {E.T.clock(v.last)} IST."]
    return ["running", f"Watching ({at} IST), {n} signal{'' if n == 1 else 's'} so far. {done}{last}".strip()]


def work(D, over: bool, cash: dict, old: dict) -> dict:
    """{account: {docs, say, error}} of a session; old: its trades of the last good run, none of which may go away."""
    res = {}
    for a, v in E.BOOKS.items():
        try:
            trades, fate = E.trades_of(v, D, cash[a], over, LATE_S)
            docs = E.docs(a, MARKET, D, trades)
            if gone := {x["_id"] for x in old.get(a, [])} - {x["_id"] for x in docs}:
                raise RuntimeError(f"{len(gone)} trade{'' if len(gone) == 1 else 's'} already made would go away")
            res[a] = dict(docs=docs, say=words(v, trades, fate, D, over), error=None)
        except Exception as exc:  # noqa: BLE001 - one broken strategy must not stop the others
            log.exception("%s", a)
            res[a] = dict(docs=old.get(a, []), error=f"{type(exc).__name__}: {exc}"[:200],
                          say=["error", f"Its rule could not be worked out in the last run ({str(exc)[:120]}); it tries again at the next one. The trades are those of its last good run."])
    return res


def settle(res: dict) -> None:
    """A session that is over leaves nothing open: what a failed strategy still held is closed at its last known price."""
    for a in res.values():
        for x in a["docs"]:
            if x["open"]:
                x.update(open=False, exit_t=x["entry_t"] - x["entry_t"] % 86400 + 36000, reason="closed at the last known price (the rule had stopped working)")


def publish(now: datetime, day: str | None, D, res: dict | None, done: bool) -> None:
    """result.json: the running session (or the last finished one) and the finished days before it."""
    old = [d for p in finished()[-KEEP:] if p.stem != day and (d := read(p))]
    acc = {}
    for a in E.BOOKS:
        x = (res or {}).get(a) or dict(docs=[], say=["armed", "Ready for the next session."], error=None)
        acc[a] = dict(docs=[t for d in old for t in d["accounts"].get(a, [])] + x["docs"], say=x["say"], error=x["error"])
    days = [d["day"] for d in old]
    write(OUT / "result.json", dict(made=now.isoformat(), at=int(now.timestamp()), day=day, days=days + ([day] if day else []), clock=E.T.clock(D.done) if D else None,
                                    final=max(days + ([day] if done and day else []), default=None), accounts=acc))


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", stream=sys.stdout)
    t0, now = time.time(), datetime.now(IST)
    today, hhmm = now.date().isoformat(), now.strftime("%H:%M")
    (OUT / "days").mkdir(parents=True, exist_ok=True)
    if not (OUT / "result.json").exists():
        publish(now, None, None, None, False)
    store, files, over = OUT / "store", chain_files(), {p.stem for p in finished()}
    todo = [d for d in sorted(files) if START <= d <= today and d not in over and d >= (date.fromisoformat(today) - timedelta(days=BACK)).isoformat()]
    have, end = set(E.stored_days(store, final_only=True)), E.seed_end()
    need = [d for d in sorted(files) if end < d <= today and (d in todo or (d not in have and (d < today or hhmm >= CLOSED_AT)))]
    if not need:
        return log.info("nothing to do") or 0
    chains = [c for c in (load_chain(files[d], d) for d in need) if c is not None and len(c.t)]
    if not chains:
        return log.info("no recorded quotes yet") or 0
    ses = E.sessions(chains, markets(now), max(START, min(todo, default="9999")), store, holidays(), today, closed=hhmm >= CLOSED_AT, now=now.timestamp())
    if not ses:
        log.info("history to %s", max(E.stored_days(store), default=None))
    for D, shut in ses:
        day, good = D.date, read(OUT / "good.json")
        if day not in todo:
            continue
        res = work(D, shut, cash_before(day), good.get("accounts", {}) if good.get("day") == day else {})
        bad = [a for a, x in res.items() if x["error"]]
        done = shut and (not bad or day < today or hhmm >= "19:00")
        write(OUT / "good.json", dict(day=day, accounts={a: x["docs"] for a, x in res.items()}))
        if done:
            settle(res)
            write(OUT / "days" / f"{day}.json", dict(day=day, accounts={a: x["docs"] for a, x in res.items()}, errors={a: res[a]["error"] for a in bad}))
        publish(now, day, D, res, done)
        lines = [x for r in res.values() for x in r["docs"]]
        log.info("%s to %s%s: %d trades, %d open, %d errors, %.1fs%s", day, E.T.clock(D.done), " (closed)" if shut else "", len(lines), sum(x["open"] for x in lines), len(bad),
                 time.time() - t0, f": {bad[0]} {res[bad[0]]['error']}" if bad else "")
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
