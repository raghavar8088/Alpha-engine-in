"""Stocks Intraday Top 10 (paper): the job that trades the ten accounts. It runs alone in a small container of its own on the server (sit.sh, started by cron
every five minutes of a session), never inside a desk's pass: today's finished candles (live.json, written by fetch.py) -> the ten accounts as they stand ->
result.json, which the paper desk copies into its ledger (stocks_top.py). Nothing here can place an order: it reads files and writes files of its own.

How a session goes:
    before the opening   the candles of the sessions before are completed from the exchange's own (the backend's store), and everything that is known about each
                         share is written down once (days/<day>/before.npz)
    every five minutes   new candles are added to the day's frozen copy (days/<day>/live.npz); the first version of a candle counts, a candle that is missing
                         when the others have moved on stays missing. The day is then worked out again from its opening: decisions never change afterwards,
                         because each one uses only candles that were finished before it
    15:15                every position is closed; the day's trades are written once (trades/<day>.json) and the accounts' money moves on (state.json)
A day that the live candles did not cover to its end is finished in the evening from the exchange's candles. A day is done once and never worked out again.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import numpy as np  # noqa: E402

import engine as E  # noqa: E402
import past as P  # noqa: E402
import strategies as S  # noqa: E402

ROOT = Path(os.getenv("STOCKS_TOP_DIR", "/data/premium/stocks_top"))
DAILY = Path(os.getenv("STOCKS_TOP_DAILY", "/data/premium/high_grade"))
CANDLES = Path(os.getenv("STOCKS_TOP_CANDLES", "/data/intraday/5m"))
APP = Path(os.getenv("STOCKS_TOP_APP", str(HERE / "app")))
DAY0 = os.getenv("STOCKS_TOP_DAY0", "2026-12-28")        # the first session: nothing before it is traded or back-filled (another date: tests only)
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
WARM, LISTS = 56, 30                                     # sessions of candles the desk's strategies run on; sessions whose lists they look back on
FINAL = "17:45"                                          # IST: the exchange's candles of the day are in the backend's store by then
ALIAS = {"HEGAM": "HEG"}                                 # NSE's name today -> the name the app's candles carry
INDICES = ("NIFTY", "INDIAVIX")
MARKET = "NSE5"
UNIT_MIN = 1e-9


def now_ist() -> dt.datetime:
    t = os.getenv("STOCKS_TOP_NOW")                      # tests only
    return dt.datetime.fromisoformat(t).replace(tzinfo=IST) if t else dt.datetime.now(IST)


def say(*x) -> None:
    line = f"{now_ist():%Y-%m-%d %H:%M:%S} " + " ".join(str(i) for i in x)
    print(line, flush=True)
    with open(ROOT / "job.log", "a", encoding="utf-8") as f:
        f.write(line + "\n")


def put(path: Path, data) -> None:
    part = path.with_name(path.name + ".part")
    part.write_bytes(data if isinstance(data, bytes) else json.dumps(data, separators=(",", ":")).encode())
    part.replace(path)


def put_npz(path: Path, **k) -> None:
    part = path.with_name(path.name + ".part.npz")
    np.savez(part, **k)
    part.replace(path)


def read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


# ── the sessions before ──────────────────────────────────────────────────────────────

def store_names() -> list[str]:
    return sorted(p.stem for p in CANDLES.glob("*.ibar") if not p.stem.startswith("NIFTY") and p.stem not in ("INDIAVIX", "FINNIFTY", "BANKNIFTY"))


def calendar(day: str, daily: P.Daily, hist: P.History, hol: dict, closed: list) -> list[str]:
    """The full sessions before `day`, oldest first (an hour's session such as Diwali's is left out). It must reach the session right before `day`."""
    have = sorted({d for d in (*daily.full_days(), *hist.full_days()) if d < day})
    last = P.before(day, hol)
    while last in closed:
        last = P.before(last, hol)
    if not have or have[-1] < last:
        raise RuntimeError(f"the prices of {last} are not here yet (the last session known is {have[-1] if have else 'none'})")
    return have


def complete_history(hist: P.History, daily: P.Daily, day: str, hol: dict, closed: list) -> dict:
    """Puts the exchange's candles of finished sessions into the history: new sessions for every share of the store, and for a share that is new here its
    older ones. A block of candles that fits neither the official close of its day nor the split-adjusted one is refused."""
    have = sorted({*daily.full_days(), *hist.full_days()})
    d, new = P.before(day, hol), []
    while d > (have[-1] if have else "") and d not in closed:
        new.append(d)
        d = P.before(d, hol)
    want = [x for x in sorted({*have, *new}) if x < day][-P.KEEP:]
    out = {"days": {}, "refused": []}
    for n in store_names():
        i = hist.at.get(n)
        at = {x: j for j, x in enumerate(hist.days)}
        gone = [x for x in want if i is None or x not in at or not (hist.a[i, at[x], :, 3] >= 0).any()]
        if not gone:
            continue
        g = P.grid(*P.ibar(CANDLES / f"{n}.ibar"), gone)
        k = daily.at.get(n, daily.at.get({v: a for a, v in ALIAS.items()}.get(n)))
        for x, b in zip(gone, g):
            c = b[np.isfinite(b[:, 3]), 3]
            if not len(c):
                continue
            basis, j = 1.0, daily.dj.get(x)
            if k is not None and j is not None and np.isfinite(daily.t["raw"][j, k]):
                raw, adj = float(daily.t["raw"][j, k]), float(daily.t["c"][j, k])
                a, z = abs(c[-1] / raw - 1), abs(c[-1] / adj - 1)
                if min(a, z) > 0.10:
                    out["refused"].append((n, x, round(float(c[-1]), 2), raw))
                    continue
                basis = 1.0 if a <= z else adj / raw
            hist.put(n, x, b, basis)
            out["days"][x] = out["days"].get(x, 0) + 1
            if n not in at and i is None:
                i = hist.at[n]
                at = {y: j2 for j2, y in enumerate(hist.days)}
    hist.cut()
    return out


def prepare(day: str, hol: dict) -> dict:
    """Everything known before the opening of `day`, kept in days/<day>/before.npz."""
    folder = ROOT / "days" / day
    f = folder / "before.npz"
    if not f.exists():
        t0 = time.time()
        folder.mkdir(parents=True, exist_ok=True)
        meta = read(DAILY / "store.json")
        closed = meta.get("closed", [])
        daily = P.Daily(DAILY, day, 100)
        hist = P.History.load(ROOT / "history.npz")
        got = complete_history(hist, daily, day, hol, closed)
        if got["days"]:
            hist.save(ROOT / "history.npz")
            say("candles added:", dict(sorted(got["days"].items())[-3:]), "refused:", got["refused"][:5])
        days = calendar(day, daily, hist, hol, closed)
        alias = {**{new: old for _d, old, new in meta.get("renames", [])}, **ALIAS}
        known = set(store_names()) | set(hist.names)
        mine = lambda n: n if n in known else alias.get(n, n)                                      # noqa: E731
        lists, ix = {}, {d: j for j, d in enumerate(daily.days)}
        for a, b in zip(days[-LISTS - 1:-1], days[-LISTS:]):
            if a in ix:
                lists[b] = [mine(n) for n in daily.the_list(ix[a])]
        whole = [mine(n) for n in daily.the_list(max(j for d, j in ix.items() if d in days))]
        names = sorted(n for n in whole if n in known)                                              # alphabetical, as in the backtest: it decides between equals
        pool = names + sorted({n for x in lists.values() for n in x if n in hist.at} - set(names))
        back = {mine(n): n for n in daily.names if n not in known and mine(n) != n}                 # the app's name -> NSE's name today
        place = daily.places([back.get(n, n) for n in sorted({*hist.names, *names})])
        use = days[-P.KEEP:]
        table = {k: np.full(len(names), np.nan) for k in P.KEYS if k != "gap"}
        usual, hour = np.full((len(names), P.NB), np.nan), np.full((len(names), P.NB), np.nan)
        bars, thin, odd = np.full((len(pool), WARM, P.NB, 5), np.nan), [], []
        for q, n in enumerate(pool):
            try:
                x = P.share(hist, daily, n, use, back.get(n, n))
            except Exception as exc:  # noqa: BLE001 - one share's odd prices must not keep the others from trading
                x = None
                odd.append(f"{n}: {type(exc).__name__} {exc}")
            if x is None:
                thin.append(n)
                continue
            w = x["bars"][-WARM:]
            bars[q, WARM - len(w):] = w
            if q < len(names):
                for k in table:
                    if k != "rank":
                        table[k][q] = x["facts"][k]
                table["rank"][q] = place.get(back.get(n, n), np.nan)
                usual[q], hour[q] = x["usual"], x["hour"]
        if odd:
            say("shares left out, their prices could not be read:", len(odd), odd[:4])
        if len(odd) > 0.1 * len(pool):
            raise RuntimeError(f"{len(odd)} of {len(pool)} shares could not be read: {odd[0]}")
        index = {n: P.grid(*P.ibar(CANDLES / f"{n}.ibar"), use) for n in INDICES}
        mk = P.market(index["NIFTY"], index["INDIAVIX"], day)
        if not all(np.isfinite(v) for v in mk.values()):
            raise RuntimeError(f"NIFTY or India VIX of the sessions before {day} is not complete: {mk}")
        put_npz(f, names=np.array(names), pool=np.array(pool), days=np.array(use[-WARM:]), bars=bars, usual=usual, hour=hour, nifty=index["NIFTY"][-WARM:],
                market=np.array(json.dumps(mk)), lists=np.array(json.dumps({**lists, day: names})), whole=np.array(whole), thin=np.array(thin),
                **{f"t_{k}": v for k, v in table.items()})
        say(f"{day} prepared: {len(names)} of the day's {len(whole)} shares have candles in the app, {len(pool)} read, thin {thin[:6]}, last session {days[-1]},",
            f"{time.time() - t0:.0f} s")
    with np.load(f, allow_pickle=False) as z:
        return {k: z[k] for k in z.files}


# ── the day's candles ────────────────────────────────────────────────────────────────

class Snapshot:
    """Today's candles as they were first seen: names x 75 x 5, and the last candle that counts."""

    def __init__(self, day: str, names: list):
        self.f, self.day, self.names = ROOT / "days" / day / "live.npz", day, [*names, *INDICES]
        self.bars, self.upto, self.how = np.full((len(self.names), P.NB, 5), np.nan), -1, "live"
        if self.f.exists():
            with np.load(self.f, allow_pickle=False) as z:
                at = {str(n): i for i, n in enumerate(z["names"])}
                for i, n in enumerate(self.names):
                    if n in at:
                        self.bars[i] = z["bars"][at[n]]
                self.upto, self.how = int(z["upto"]), str(z["how"])
        self.at = {n: i for i, n in enumerate(self.names)}

    def save(self) -> None:
        put_npz(self.f, names=np.array(self.names), bars=self.bars, upto=np.array(self.upto), how=np.array(self.how))

    def merge(self, rows: dict, listed: int, now: dt.datetime) -> bool:
        """New candles after the last one that counts; then the last one moves on as far as (nearly) every share has its candle. True: it has moved."""
        t0 = P.daykey(self.day) * 86400 - 19800 + 33300
        fresh = self.bars.copy()
        fresh[:, self.upto + 1:] = np.nan
        for n, i in self.at.items():
            for r in rows.get(n) or ():
                b = (int(r[0]) - t0) // 300
                if self.upto < b < P.NB and (int(r[0]) - t0) % 300 == 0 and r[2] >= r[3] and r[4] > 0 and int(r[0]) + 300 <= now.timestamp():
                    fresh[i, b] = [float(x) for x in r[1:6]]
        has, was = np.isfinite(fresh[:, :, 3]), self.upto
        alive, nifty = has[:listed].any(1), has[self.at["NIFTY"]]
        n = int(alive.sum())
        for b in range(self.upto + 1, P.NB):
            share = has[:listed, b][alive].mean() if n >= 40 else 0.0
            late = now.timestamp() - (t0 + 300 * (b + 1))                                             # seconds since the candle ended
            if (share >= 0.97 and nifty[b]) or (late > 660 and share >= 0.5):
                self.upto = b
            else:
                break
        fresh[:, self.upto + 1:] = np.nan
        self.bars = fresh
        return self.upto > was

    def finish(self) -> bool:
        """The rest of the day from the exchange's candles (the live ones stopped before the end). True: the day is whole."""
        fill, n = np.full_like(self.bars, np.nan), 0
        for name, i in self.at.items():
            p = CANDLES / f"{name}.ibar"
            if p.exists():
                fill[i] = P.grid(*P.ibar(p), [self.day])[0]
                n += np.isfinite(fill[i, :, 3]).sum() >= 70
        if n < 0.5 * len(self.names) or not np.isfinite(fill[self.at["NIFTY"], P.NB - 1, 3]):
            return False
        self.bars[:, self.upto + 1:] = fill[:, self.upto + 1:]
        self.how, self.upto = f"live to candle {self.upto + 1}, then the exchange's own", P.NB - 1
        return True


# ── one day ──────────────────────────────────────────────────────────────────────────

def work_out(day: str, B: dict, snap: Snapshot, state: dict, acc: dict, rules: list) -> dict:
    """The ten accounts on `day` as far as its candles are known."""
    names, pool = [str(x) for x in B["names"]], [str(x) for x in B["pool"]]
    n, up = len(names), snap.upto
    mk = json.loads(str(B["market"]))
    nb = snap.bars[snap.at["NIFTY"]]
    k = np.flatnonzero(np.isfinite(nb[:up + 1, 3]))
    nch = np.full(P.NB, np.nan)
    if len(k):
        o, last = nb[k[0], 0], np.nan
        for b in range(up + 1):
            last = nb[b, 3] / o - 1 if np.isfinite(nb[b, 3]) else last
            nch[b] = last
        mk["ngap"] = float(o / mk["nifty_close"] - 1)
    else:
        mk["ngap"] = np.nan
    live = snap.bars[[snap.at[x] for x in pool]].copy()
    live[:, up + 1:] = np.nan
    table = {x[2:]: B[x].copy() for x in B if x.startswith("t_")}
    with np.errstate(all="ignore"):
        jump = np.abs(live[:n, 0, 0] / table["pc"] - 1) > 0.20                                      # very likely a split nobody announced here: not traded today
    table["atrp"][jump] = np.nan
    Y = E.Day(names, live[:n], up, table, B["usual"], B["hour"], nch, mk)
    inside, brd = E.known(Y)
    sig = E.simple(Y)
    S.load(APP)
    days = [str(x) for x in B["days"]] + [day]
    keys = np.array([P.daykey(d) for d in days])
    ms, out, bad = {}, {i: [] for i in S.IDS}, {}
    for q, name in enumerate(pool):
        try:
            m = S.market(name, keys, np.concatenate([B["bars"][q], live[q][None]]))
        except Exception as exc:  # noqa: BLE001 - this share only
            m = None
            bad.setdefault("its candles", []).append(f"{name}: {type(exc).__name__} {exc}")
        if m is not None:
            ms[name] = m
    lists = {d: set(x) for d, x in json.loads(str(B["lists"])).items()}
    ctx = {"sj_nifty": S.nifty_context(days, np.concatenate([B["nifty"], np.where(np.arange(P.NB)[:, None] <= up, nb, np.nan)[None]])),
           "sj_morning": S.morning(ms.values(), lists)}
    for q, name in enumerate(names):
        if name in ms and not jump[q]:
            got, err = S.today(ms[name], ctx, day)
            for i, x in err.items():
                bad.setdefault(i, []).append(f"{name}: {x}")
            for i, x in got.items():
                out[i] += [dict(t, s=q) for t in x]
    for i in S.IDS:
        sig[i] = E.desk(Y, out[i])
    for x in sig.values():
        E.look(Y, x, inside, brd)
    orders, ends = [], []
    for r, v, money in zip(rules, acc["versions"], state["versions"]):
        e, o = E.own_day(r, sig[v["sid"]], Y, money)
        ends.append(e)
        orders.append(o)
    accounts, why = [], {}
    for a, money in zip(acc["accounts"], state["accounts"]):
        e, t = E.shared_day(money, [(orders[j], sc) for j, sc in a["members"]], a["places"], Y)
        accounts.append((e, t))
        for m, o, *_ in t:
            j = a["members"][m][0]
            why[id(o)] = _why(o, rules[j], sig[acc["versions"][j]["sid"]])
    last = np.full(n, np.nan)
    for q in range(n):
        c = live[q, np.isfinite(live[q, :, 3]), 3]
        last[q] = c[-1] if len(c) else np.nan
    return {"accounts": accounts, "why": why, "ends": ends, "names": names, "last": last, "signals": {i: len(x["eb"]) for i, x in sig.items()}, "errors": bad,
            "left out": [names[q] for q in np.flatnonzero(jump)], "rank": table["rank"]}


def _why(o, r, x: dict) -> str:
    """How a trade ended, in the words the page knows."""
    if o.state != "closed":
        return "open"
    if o.kind == 2:
        return "target"
    if o.kind == 1:
        return "stop" if o.lvl < -o.sp + 1e-5 else ("be_stop" if o.lvl < 1e-5 else "trailing stop")
    if o.until >= E.LAST:
        return "time"                                                                                # 15:10
    own = r.ownx and not r.flip and r.emode == 0 and r.late == 0 and int(x["xb"][o.z]) == o.until
    return "exit_signal" if own else "time exit"


def start_of(day: str, b: int) -> int:
    return P.daykey(day) * 86400 - 19800 + 33300 + 300 * b


def documents(day: str, w: dict, acc: dict, upto: int) -> tuple[dict, dict]:
    """({account: its trades of the day in the ledger's shape}, {account: its waiting orders})."""
    docs, wait = {}, {}
    for a, (_e, t) in zip(acc["accounts"], w["accounts"]):
        i = a["id"]
        docs[i], wait[i] = [], []
        for m, o, qty, net, gross in t:
            v = acc["versions"][a["members"][m][0]]
            sym = w["names"][o.s]
            if o.state == "waiting":
                wait[i].append({"share": sym, "side": o.side, "price": round(float(o.known), 2), "shares": int(qty), "strategy": v["sid"], "until": int(o.until)})
                continue
            if o.state == "cancelled" or qty < 1:
                continue
            still = o.state == "open"
            entry = o.px * (1 + o.side * o.sin)
            raw = o.px * (1 + o.side * o.ret) if not still else float(w["last"][o.s])
            out = raw if still else raw * (1 - o.side * o.sout)
            unit = max(o.px * o.sp, UNIT_MIN)
            if still:
                net, gross = E.money(qty, o.side, o.px, o.side * (raw / o.px - 1), o.sin, E.SLIP_MARKET)
            docs[i].append({"_id": f"{i}|{MARKET}|{sym}|{start_of(day, o.bi)}|{o.side}", "acct": i, "book": f"{i}|{MARKET}", "mkt": MARKET, "sym": sym, "variant": v["sid"],
                            "setup": v["sid"], "version": v["made"], "side": o.side, "date": day, "entry_t": start_of(day, o.bi),
                            "exit_t": None if still else start_of(day, o.until) + (300 if o.kind == 0 else 0), "exit_date": day, "entry": round(float(entry), 4),
                            "stop": round(float(o.px * (1 + o.side * o.lvl)), 4), "first_stop": round(float(o.px * (1 - o.side * o.sp)), 4),
                            "target": round(float(o.px * (1 + o.side * o.tg)), 4) if o.tg > 0 else None, "exit": round(float(out), 4), "reason": w["why"][id(o)], "unit": unit,
                            "r_net": net / (qty * unit), "r_gross": gross / (qty * unit), "cost_r": (gross - net) / (qty * unit), "open": still,
                            "last": round(float(w["last"][o.s]), 4), "rank": int(w["rank"][o.s]) if np.isfinite(w["rank"][o.s]) else None, "fixed_qty": int(qty)})
    return docs, wait


# ── the run ──────────────────────────────────────────────────────────────────────────

def load_state(acc: dict) -> dict:
    f = ROOT / "state.json"
    if f.exists():
        return read(f)
    if (ROOT / "result.json").exists():
        raise RuntimeError("the kept state of the accounts is gone while their results are there: nothing is changed")
    state = {"start": DAY0, "last": "", "versions": [E.CAP] * len(acc["versions"]), "accounts": [E.CAP] * len(acc["accounts"]), "days": {}}
    put(f, state)
    return state


def write_result(acc: dict, state: dict, day: str | None, snap, w: dict | None, docs: dict, wait: dict, note: str = "") -> None:
    done = {a["id"]: [] for a in acc["accounts"]}
    for f in sorted((ROOT / "trades").glob("*.json")):
        for i, x in read(f)["docs"].items():
            done[i] += x
    last = state["last"]
    clock = lambda b: f"{(555 + 5 * (b + 1)) // 60:02d}:{(555 + 5 * (b + 1)) % 60:02d}"               # noqa: E731 - the end of candle b
    out = {"made": now_ist().isoformat(timespec="seconds"), "start": DAY0, "final": last, "day": day, "upto": snap.upto if snap else None,
           "clock": clock(snap.upto) if snap and snap.upto >= 0 else None, "shares": len(w["names"]) if w else None, "signals": sum(w["signals"].values()) if w else None,
           "note": note, "accounts": {}}
    for q, a in enumerate(acc["accounts"]):
        i = a["id"]
        out["accounts"][i] = {"money": state["accounts"][q], "docs": done[i] + docs.get(i, []), "waiting": wait.get(i, []),
                              "curve": [[d, x["accounts"][q]] for d, x in sorted(state["days"].items())]}
    put(ROOT / "result.json", out)


def close_day(day: str, w: dict, docs: dict, state: dict, snap: Snapshot) -> None:
    (ROOT / "trades").mkdir(exist_ok=True)
    put(ROOT / "trades" / f"{day}.json", {"day": day, "candles": snap.how, "docs": docs})
    state["versions"] = [float(x) for x in w["ends"]]
    state["accounts"] = [float(x[0]) for x in w["accounts"]]
    state["days"][day] = {"accounts": state["accounts"], "candles": snap.how, "shares": len(w["names"]), "signals": sum(w["signals"].values())}
    state["last"] = day
    put(ROOT / "state.json", state)
    kept = ROOT / "kept"
    kept.mkdir(exist_ok=True)
    put(kept / f"state_{day}.json", state)


def same_so_far(day: str, docs: dict) -> list:
    """The day's trades seen in the run before that are not in this one, or not at the same price and size: there must be none."""
    f, gone = ROOT / "days" / day / "seen.json", []
    before = read(f) if f.exists() else {}
    for i, x in docs.items():
        now = {d["_id"]: [d["entry"], d["fixed_qty"]] for d in x}
        gone += [k for k, v in before.get(i, {}).items() if now.get(k) != v]
        before[i] = now
    put(f, before)
    return gone


def _peak() -> str:
    """The most memory this run has used so far, where the system can say it."""
    try:
        import resource
        return f", {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024} MB"
    except ImportError:
        return ""


def clean(day: str) -> None:
    """The big files of days that are long over are removed; their trades stay."""
    old = sorted(p for p in (ROOT / "days").iterdir() if p.is_dir() and p.name < day)
    for p in old[:-5]:
        for n in ("before.npz",):
            if (p / n).exists():
                (p / n).unlink()


def run() -> str:
    now = now_ist()
    today, clock = now.date().isoformat(), now.strftime("%H:%M")
    acc, hol = read(HERE / "accounts.json"), read(DAILY / "ref" / "holidays.json")
    for q, a in enumerate(acc["accounts"]):
        a["id"] = f"SIT-{q + 1:02d}"
    rules = [E.Rule(v["g"]) for v in acc["versions"]]
    state = load_state(acc)
    closed = read(DAILY / "store.json").get("closed", [])
    todo, d = [], dt.date.fromisoformat(max(DAY0, state["last"] or DAY0))
    while d.isoformat() <= today:                                                                    # the sessions from the first one not done to today
        x = d.isoformat()
        if x > state["last"] and P.is_session(x, hol) and x not in closed:
            todo.append(x)
        d += dt.timedelta(days=1)
    if not todo and not (ROOT / "result.json").exists():
        write_result(acc, state, None, None, None, {}, {}, f"The first session is {DAY0}.")
        return "waiting for the first session"
    said = "nothing to do"
    for day in todo:
        over = day < today or clock >= FINAL
        if day == today and clock < "08:30":
            break
        B = prepare(day, hol)
        snap = Snapshot(day, [str(x) for x in B["pool"]])
        if day == today and clock < "09:20":
            said = f"{day} is ready"
            break
        rows = {}
        f = ROOT / "live.json"
        if f.exists():
            z = read(f)
            if z.get("day") == day:
                rows = z["stocks"]
        moved = snap.merge(rows, len(B["names"]), now)
        if over and snap.upto < E.LAST:
            if not snap.finish():
                raise RuntimeError(f"{day}: the exchange's candles are not in the app's store yet")
            moved = True
        if not moved and (ROOT / "days" / day / "seen.json").exists():
            said = f"{day}: no new candle since {snap.upto}"
            break
        snap.save()
        if snap.upto < 0:
            said = f"{day}: no candle yet"
            break
        t0 = time.time()
        w = work_out(day, B, snap, state, acc, rules)
        docs, wait = documents(day, w, acc, snap.upto)
        gone = same_so_far(day, docs)
        if gone:
            say("CHANGED AFTERWARDS:", len(gone), gone[:4])
        if w["errors"]:
            say("strategies without a share:", {k: (len(v), v[0]) for k, v in w["errors"].items()})
        if w["left out"]:
            say("opened more than 20% away from the close before, not traded today:", w["left out"])
        if snap.upto >= E.LAST:
            close_day(day, w, docs, state, snap)
            write_result(acc, state, day, snap, w, {}, {})
            clean(day)
        else:
            write_result(acc, state, day, snap, w, docs, wait)
        n = sum(len(x) for x in docs.values())
        said = (f"{day} to candle {snap.upto} ({snap.how}): {len(w['names'])} shares, {sum(w['signals'].values())} signals, {n} trades,"
                f" {sum(d_['open'] for x in docs.values() for d_ in x)} open, {sum(len(x) for x in wait.values())} waiting, {time.time() - t0:.0f} s"
                + _peak() + (" | the day is done: " + " ".join(f"{x / 1e5:.3f}" for x in state["accounts"]) if snap.upto >= E.LAST else ""))
        say(said)
    return said


def main() -> int:
    ROOT.mkdir(parents=True, exist_ok=True)
    lock = open(ROOT / "job.lock", "w")
    try:
        import fcntl
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except ImportError:
        pass
    except OSError:
        return 0                                                                                     # the run before is still at it
    err = ROOT / "error.json"
    try:
        run()
        if err.exists():
            err.unlink()
        return 0
    except Exception as exc:  # noqa: BLE001 - said in the log and in a file the desk shows
        import traceback
        say("NOT DONE:", str(exc)[:500], "|", traceback.format_exc().strip().splitlines()[-3][:200])
        put(err, {"at": now_ist().isoformat(timespec="seconds"), "error": str(exc)[:300]})
        return 1


if __name__ == "__main__":
    sys.exit(main())
