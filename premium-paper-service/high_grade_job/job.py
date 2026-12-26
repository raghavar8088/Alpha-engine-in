"""High Grade Strategies: the evening job. It runs alone in a small container of its own on the server (hg.sh, started by cron), never inside a desk's
pass: new NSE day files -> the price store -> the ten paper accounts moved on by those days -> result.json, which the paper desk copies into its ledger
(high_grade.py). Nothing here can place an order: it reads NSE's public files and writes files of its own.

A day is done once: the accounts go on from the kept state, so nothing already traded is ever worked out again. If a run breaks off, the next one simply
does the missing part. If the state is lost while results exist, it stops and says so rather than start again from Rs 10,00,000.
"""
from __future__ import annotations

import datetime as dt
import fcntl
import json
import os
import pickle
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path(os.getenv("HG_DIR", "/data/premium/high_grade"))
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
DAY0 = os.getenv("HG_DAY0", "2026-12-28")   # the accounts' first session: nothing before it is traded or back-filled (HG_DAY0: tests only)
READY = "17:00"                        # IST: before this the day's file cannot be there


def say(*x) -> None:
    line = f"{dt.datetime.now(IST):%Y-%m-%d %H:%M:%S} " + " ".join(str(i) for i in x)
    print(line, flush=True)
    with open(ROOT / "job.log", "a", encoding="utf-8") as f:
        f.write(line + "\n")


def put(path: Path, data: bytes) -> None:
    part = path.with_name(path.name + ".part")
    part.write_bytes(data)
    part.replace(path)


def meta() -> dict:
    return json.loads((ROOT / "store.json").read_text())


def new_days(m: dict, now: dt.datetime) -> list[dt.date]:
    """The sessions after the store's last one whose files are published, saved to disk, oldest first."""
    import prices as X
    hol = json.loads((ROOT / "ref" / "holidays.json").read_text())
    last, today, out, asked = dt.date.fromisoformat(m["last"]), now.date(), [], False
    d = last + dt.timedelta(days=1)
    while d <= today:
        if d < today or now.strftime("%H:%M") >= READY:
            closed = str(d) in hol["holidays"] or (d.weekday() >= 5 and str(d) not in hol["weekend_sessions"])
            if not closed or str(d) not in m.get("closed", []):                # a weekend or holiday is asked for once: there are special sessions
                asked = True
                if X.keep(ROOT / "daily", d):
                    out.append(d)
                elif closed and (d < today or now.strftime("%H:%M") >= "22:00"):
                    m.setdefault("closed", []).append(str(d))
        d += dt.timedelta(days=1)
    if asked:
        m["closed"] = [x for x in m.get("closed", []) if x > str(last)][-30:]
        put(ROOT / "store.json", json.dumps(m).encode())
    return out


def lists() -> tuple:
    """NSE's list of companies and of name changes: today's, or the last ones kept."""
    import prices as X
    for name, url, ok in (("EQUITY_L.csv", X.LISTED, lambda b: b.count(b"\n") > 1500), ("symbolchange.csv", X.RENAMED, lambda b: b.count(b"\n") > 500)):
        try:
            b = X.get(url)
            if ok(b):
                put(ROOT / "ref" / name, b)
        except Exception as exc:  # noqa: BLE001 - yesterday's list does
            say(f"{name} not renewed: {str(exc)[:80]}")
    a = X.read_listed((ROOT / "ref" / "EQUITY_L.csv").read_bytes())
    funds = {x.split(",")[0].strip() for x in (ROOT / "ref" / "etf.csv").read_text(encoding="latin1").splitlines()}
    return a, X.read_renames((ROOT / "ref" / "symbolchange.csv").read_bytes()), funds


def same_chain(store: dict, folder: Path, day: dt.date, last: str) -> float:
    """Share of the shares traded on the last kept day whose close is the new file's "previous close": near 1 when no session is missing between."""
    import numpy as np
    import prices as X
    t, d0 = X.day_table(folder, day), np.datetime64(last)
    n = ok = 0
    for s, p in zip(t.SYMBOL, t.PREV_CLOSE):
        b = store.get(s)
        if b is not None and b["d"][-1] == d0:
            n += 1
            ok += abs(float(p) - float(b["raw"][-1])) < .006
    return ok / max(n, 1)


def add(days: list, m: dict) -> dict:
    import numpy as np
    import pandas as pd
    import prices as X
    listed, renames, funds = lists()
    face = dict(zip(listed.SYMBOL, pd.to_numeric(listed["FACE VALUE"], errors="coerce").fillna(0.0)))
    old = ROOT / m["store"]
    with open(old, "rb") as f:
        store = pickle.load(f)
    index = (ROOT / "index.csv").read_text().rstrip("\n").splitlines()
    for d in days:
        same = same_chain(store, ROOT / "daily", d, m["last"])
        if same < .9:                                                          # not the session after the last one kept
            raise RuntimeError(f"{d}: only {100 * same:.0f}% of the previous closes are those of {m['last']}: a session is missing between them")
        ev = X.add_day(store, ROOT / "daily", d, set(listed.SYMBOL), funds, renames, face)
        a, b = X.closes((ROOT / "daily" / f"{d}_index.csv").read_bytes())
        index = [x for x in index if x[:10] < str(d) or x.startswith("date")] + [f"{d},{a!r},{b!r}" if b == b else f"{d},{a!r},"]
        m["events"] = m.get("events", []) + [list(x) for x in ev["splits"]]
        m["renames"] = m.get("renames", []) + [[str(d), o, n] for o, n in ev["renames"]]
        m["last"] = str(d)
        m["ahead"] = [list(x) for x in X.ahead(ROOT / "daily", d, store, face)]
        say(d, "added:", sum(b["d"][-1] == np.datetime64(d) for b in store.values()), "shares, splits and bonuses", [x[:3] for x in ev["splits"]], "new names", ev["renames"],
            "new shares", ev["new"][:12])
    m["store"] = f"store_{m['last']}.pkl"                                     # a new file; store.json, written last, says which one counts
    with open(ROOT / m["store"], "wb") as f:
        pickle.dump(store, f, protocol=5)
    listed_dates = pd.read_csv(ROOT / "ref" / "list.csv")                      # the listing dates; shares that left NSE's list keep theirs
    keep = listed_dates[~listed_dates.SYMBOL.isin(listed.SYMBOL)]
    put(ROOT / "ref" / "list.csv", pd.concat([listed[["SYMBOL", "DATE OF LISTING", "FACE VALUE"]], keep]).to_csv(index=False).encode())
    put(ROOT / "index.csv", ("\n".join(index) + "\n").encode())
    put(ROOT / "store.json", json.dumps(m).encode())
    for f in ROOT.glob("store_*.pkl"):
        if f.name not in (m["store"], old.name):                               # the last two are kept
            f.unlink()
    return m


def accounts(m: dict) -> None:
    state = ROOT / "state.json"
    if not state.exists() and (ROOT / "result.json").exists():
        raise RuntimeError("the kept state of the accounts is gone while their results are there: nothing is changed")
    last = json.loads(state.read_text())["last"] if state.exists() else ""
    c = dict(accounts=str(HERE / "accounts.json"), bars=str(ROOT / m["store"]), index=str(ROOT / "index.csv"), holidays=str(ROOT / "ref" / "holidays.json"),
             list=str(ROOT / "ref" / "list.csv"), day0=DAY0, state=str(state), out=str(ROOT / "result.json"), minrows=60,
             splits=[x[:3] for x in m.get("events", []) if x[1] > last] if last else [], renames=[x[1:] for x in m.get("renames", []) if x[0] > last] if last else [],
             ahead=m.get("ahead", []))
    r = subprocess.run([sys.executable, "-u", "-W", "ignore", str(HERE / "engine.py"), json.dumps(c)], capture_output=True, text=True, timeout=3 * 3600)
    if r.returncode:
        raise RuntimeError("the accounts could not be worked out: " + r.stderr[-600:])
    say(r.stdout.strip().splitlines()[-1])
    kept = ROOT / "kept"
    kept.mkdir(exist_ok=True)
    now = json.loads(state.read_text())["last"]
    shutil.copy2(state, kept / f"state_{now}.json")
    shutil.copy2(ROOT / "result.json", kept / f"result_{now}.json")


def main() -> int:
    ROOT.mkdir(parents=True, exist_ok=True)
    lock = open(ROOT / "job.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return 0                                                               # the run before is still at it
    t0, now, m = time.time(), dt.datetime.now(IST), meta()
    try:
        days = new_days(m, now)
        if days:
            m = add(days, m)
        state = ROOT / "state.json"
        if not state.exists() or json.loads(state.read_text())["last"] != m["last"] or not (ROOT / "result.json").exists():
            accounts(m)
            say(f"done in {time.time() - t0:.0f} s")
        return 0
    except Exception as exc:  # noqa: BLE001 - said in the log and in a file the desk shows
        say("NOT DONE:", str(exc)[:700])
        put(ROOT / "error.json", json.dumps({"at": now.isoformat(), "error": str(exc)[:300], "last": m["last"]}).encode())
        return 1


if __name__ == "__main__":
    sys.path.insert(0, str(HERE))
    code = main()
    if code == 0 and (ROOT / "error.json").exists():
        (ROOT / "error.json").unlink()
    sys.exit(code)
