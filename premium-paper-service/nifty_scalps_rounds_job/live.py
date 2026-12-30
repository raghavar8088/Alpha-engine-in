"""Paper trading of the best NIFTY option-buying scalps of later rounds of the search for +10% a day (round 290: the owner, 31 Dec 2026: "add these top 20 strategies of round 290 to paper trading in the
premium strategies module"), accounts NS290-01 .. NS290-20 from Thursday 31 Dec 2026, 09:15 IST. Paper only: it reads recorded prices and writes its own files; nothing here can reach a broker.

ONE job for all of these rounds: sets/<round>.json is the fixed list of a round's versions, each with its own first day (`from`). A later round is one more file there; the files that are there are never
changed. For everything else this is the job of round 270 (nifty_scalps270_job/live.py): a trade uses 50 to 100% of the day's money (walk10.py: as many lots as that buys, at most 27), the day stops at +10%
and at its own loss limit, and the second try may go on until the goal. The signals come from the search's own programs (sig1.py, sig2.py, fam.py, unchanged); walk10.py gives the search's trades again on the
search's candles. The prices are the app's recorded quotes: bought at the ask, sold at the bid, and because these orders are big a little worse than that (Big below). Angel One's charges by order. The day's
money is Rs 1,00,000, or what the account still has when that is less: profits are not added to the size, losses make it smaller. Every run works the session through from its first minute with prices that
are never changed once seen (minutes/<day>.npz), so a trade that has been made stays as it is. A signal the job sees more than LATE_S too late is not traded.

It runs beside the desk in a small container of its own with limits. OUT/result.json is what the desk reads (nifty_scalps_rounds.py turns it into its ledger's trades); OUT/days/<day>.json are the finished
days; OUT/error.json says why the last run could not finish. A strategy that fails keeps the trades of its last good run (OUT/good.json) and says so; it never stops the others.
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
OUT = Path(os.getenv("NSR_OUT", "/out")); APP = os.getenv("NSR_APP", "/kit/app/premium-paper-service"); sys.path[:0] = [str(HERE)]; sys.path += [APP, str(Path(APP).parent / "shared")]
import numpy as np  # noqa: E402

import fam  # noqa: E402
from nscalp import eng as E  # noqa: E402
from quotes import Market, Quotes  # noqa: E402
from sig1 import EV, order  # noqa: E402
from walk10 import CAP, KIND, LOT, WHY, Session, charges, up, walk  # noqa: E402

log = logging.getLogger("nsr"); IST = timezone(timedelta(hours=5, minutes=30)); MARKET = "NIFTY_SR"
LATE_S = int(os.getenv("NSR_LATE_S", "1200")); CLOSED_AT = "15:45"; KEEP = 6                             # finished days that result.json repeats
DOCS = [json.loads(p.read_text(encoding="utf-8")) for p in sorted((HERE / "sets").glob("*.json"), key=lambda p: int(p.stem))]; V = [v for d in DOCS for v in d["versions"]]          # round after round, each in the order of the search's score
for v in V: v["from"] = os.getenv("NSR_START") or v["from"]                                                                                                 # a rehearsal lets all of them begin on its own first day
START = min(v["from"] for v in V); assert len({v["id"] for v in V}) == len(V), "two versions with one id"
BY_SID = {f["sid"]: f for f in fam.FAM}; FIRST = ("armed", "Ready for its first session.")


# ------------------------------------------------------------------------------------------------------ prices of big orders
class Big(Quotes):
    """The recorded quotes for orders of many lots, which do not all get the best price in the book. The search counted the bid-ask gap 1.5 times for that reason; the extra half of its half gap (0.1% of the
    price, at least Rs 0.075, Rs 0.175 for next week's option) is put on the recorded ask, taken off the recorded bid and added to what a stop loses. Limit orders (target, day's goal) get their own price."""
    def more(self, r, p): return max(.075 if r[0] == self.D.near else .175, .001 * p)
    def buy(self, r, m): p = super().buy(r, m); return round(up(p + self.more(r, p)), 2)
    def sale(self, r, m): p = super().sale(r, m); return round(max(-up(self.more(r, p) - p), 0.0), 2)
    def slip(self, r, level, m): return super().slip(r, level, m) + self.more(r, level)


# ------------------------------------------------------------------------------------------------------ one version on one session
def signals(v, M):
    """the session's signals of a version up to the last finished minute -> ([(whole numbers, values)] in the order of their minutes, the second lot's line)"""
    f = BY_SID[v["sid"]]; tf, p = fam.decode(f, v["x"]); T = [M.tf(q) for q in tf] + [M.tf(tf[0])] * (3 - len(tf)); nx = np.zeros((2, 1, 375) if f["sid"] == "SC-702" else (0, 0, 0), np.uint8); S = EV(np.zeros((4000, 7), np.int64), np.zeros((4000, 10)))
    n = f["fn"](p, M.D, *T, M.P, S, M.d0, M.d1, nx); order(S, 0, n); return [(S.i[j], S.f[j]) for j in range(n) if S.i[j, 1] <= M.upto], nx[:, 0] if nx.shape[0] == 2 else None


def play(v, M, D, seen, late, money):
    d = M.d0; X = M.D; ev, nx = signals(v, M); Q = Big(D, seen, late); r = walk(ev, v["g"], nx, Session(X.O[d], X.H[d], X.L[d], X.C[d], X.Cf[d], X.vw[d], X.open[d], X.dC[d - 1]), Q, D.upto, money); r["guess"], r["signals"] = Q.guess, len(ev); return r


def name_of(key): return f"NIFTY {datetime.strptime(key[0], '%Y-%m-%d').strftime('%d%b%y').upper()} {int(key[1])} {key[2]}E"


def documents(v, r, D):
    """the ledger's lines: one for each part of a trade (a trade with two targets is two halves; each pays its own charges, as in the search)"""
    out = []; X = Quotes(D, None, 0).X; inf = float("inf")
    for t in r["trades"]:
        for z in range(t["lots"]):
            is_open = t["open"][z]; q, price, why = t["sold"][z] or (None, t["mark"], "open"); b = t["b"]; qty = LOT * t["w"]; fee = charges(qty * b, qty * price); u = max(b, .05); sym, t0 = name_of(t["r"]), X.t_of(t["u"])
            n = int(t["src"] == 1) + 2 * int(t["src"] == 2); how = f"{KIND[n]}, {'call' if t['s'] > 0 else 'put'} of {E.hm(t['m'] + 1)}" + f", {t['w']} lot{'s' if t['w'] > 1 else ''}" + (f", {('first', 'second')[z]} half" if t["lots"] == 2 else "")
            out.append({"_id": f"{v['id']}|{MARKET}|{sym}|{t0}|1" + ("|2" if z else ""), "acct": v["id"], "sym": sym, "side": 1, "date": D.d, "entry_t": t0, "exit_t": None if is_open else X.t_of(q + 1), "exit_date": D.d, "entry": round(b, 2),
                        "stop": round(t["stop"], 2) if t["stop"] > 0 else None, "target": round(t["tg"][z], 2) if t["tg"][z] < inf else None, "exit": round(price, 2), "reason": "open" if is_open else WHY[why] + (" (price estimated)" if (t["r"], q) in r["guess"] else ""),
                        "setup": how, "unit": u, "fixed_qty": qty, "r_net": (qty * (price - b) - fee) / u / qty, "r_gross": (price - b) / u, "cost_r": fee / u / qty, "open": is_open, "last": round(price, 2), "margin_inr": round(b * qty, 2)})
    return out


def rupees(docs): return sum(round(x["fixed_qty"] * x["r_net"] * x["unit"], 2) for x in docs)          # as the desk's ledger counts them


def words(v, r, D):
    """the row's state for the page: [state, words]"""
    n = len(r["trades"]); at = E.hm(D.upto + 1); held = [t for t in r["trades"] if any(t["open"])]; done = f"{n - len(held)} trade{'' if n - len(held) == 1 else 's'} finished today, Rs {r['total']:,.0f} after charges ({r['total'] / 1000:+.2f}%)"
    if held: t = held[-1]; return ["in trade", f"Holds {name_of(t['r'])}, {sum(t['open']) * t['w']} lot{'s' if sum(t['open']) * t['w'] > 1 else ''} bought at Rs {t['b']:.2f}, now Rs {t['mark']:.2f} ({at} IST). {done}."]
    if D.closed: return ["armed", f"{done}." if n else "No trade: no signal passed its rules."]
    if r["pending"]: return ["running", f"An order waits for its first quote ({at} IST). {done}."]
    if r["over"]: return ["running", f"Finished for today: {r['note']}. {done}."]
    return ["running", f"Watching ({at} IST), {r['signals']} signal{'' if r['signals'] == 1 else 's'} so far. {done}." + (f" Note: {r['note']}." if r["note"] else "")]


# ------------------------------------------------------------------------------------------------------ the session's NIFTY minutes, never changed once seen
class Minutes:
    def __init__(self, folder: Path, day: str):
        self.p = folder / f"{day}.npz"; folder.mkdir(parents=True, exist_ok=True); self.X, self.seen = np.full((375, 4), np.nan), np.full(375, np.inf)
        if self.p.exists():
            with np.load(self.p) as z: self.X, self.seen = z["X"].copy(), z["seen"].copy()

    def add(self, row, now: float):
        """the finished minutes after the last one that is kept"""
        f, g = np.flatnonzero(np.isfinite(row[:, 3])), np.flatnonzero(np.isfinite(self.seen))
        if not len(f): return
        a, b = (int(g[-1]) + 1 if len(g) else 0), int(f[-1]) + 1
        if b <= a: return
        self.X[a:b], self.seen[a:b] = row[a:b], now; t = self.p.with_name("new.npz"); np.savez(t, X=self.X, seen=self.seen); os.replace(t, self.p)


# ------------------------------------------------------------------------------------------------------ one run
def write(p: Path, x): t = p.with_name(p.name + ".new"); t.write_text(json.dumps(x, default=float), encoding="utf-8"); os.replace(t, p)


def session(tape, X, dates, day, closed, holidays, tapes):
    """the engine's day from the recorded chain and NIFTY's minutes X (today's row in place)"""
    E.setup(E.Index("NIFTY", dates, X, live=True), None, None, tapes, None, holidays); f = np.flatnonzero(np.isfinite(X[dates.index(day), :, 3]))
    if not len(f): return None
    c = int(f[-1]); return E.Day(tape, closed=True) if closed else E.Day(tape.cut(c + 1), cut=c)


def work(tape, X, dates, day, closed, holidays, tapes, seen, late=LATE_S, have=None):
    """all versions on one session -> {id: {docs, say, error}}, minute the prices go to. have: what each account has at the start of the day"""
    D = session(tape, X, dates, day, closed, holidays, tapes); res = {}
    if D is None or D.upto < 1: return None, None
    M = Market(D)
    for v in V:
        if v["from"] > day: res[v["id"]] = dict(docs=[], say=list(FIRST), error=None); continue
        try: r = play(v, M, D, seen, late, max(min((have or {}).get(v["id"], CAP), CAP), 0.0)); res[v["id"]] = dict(docs=documents(v, r, D), say=words(v, r, D), error=None)
        except Exception as exc:  # noqa: BLE001 - one broken strategy must not stop the others
            log.exception("%s", v["id"]); res[v["id"]] = dict(docs=None, say=["error", ""], error=f"{type(exc).__name__}: {exc}"[:200])
    return res, D.upto


def finished(): return sorted((OUT / "days").glob("????-??-??.json"))


def equity(day):
    """what each account has at the start of a day: written with the last finished day before it"""
    old = [p for p in finished() if p.stem < day]; return json.loads(old[-1].read_text(encoding="utf-8"))["equity"] if old else {}


def keep_good(day, res):
    """a strategy that could not be worked out in this run shows the trades of its last good run on that day; the text says so"""
    p = OUT / "good.json"; old = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}; old = old.get("accounts", {}) if old.get("day") == day else {}
    for i, a in res.items():
        if a["error"]: a["docs"] = old.get(i, []); a["say"] = ["error", f"Its rule could not be worked out in the last run ({a['error'][:120]}); it tries again at the next one. The trades are those of its last good run."]
    write(p, dict(day=day, accounts={i: a["docs"] for i, a in res.items()}))


def settle(res, upto):
    """a session that is over leaves nothing open: what a failed strategy still held is closed at its last known price"""
    for a in res.values():
        for x in a["docs"]:
            if x["open"]: x["open"], x["exit_t"], x["reason"] = False, x["entry_t"] - x["entry_t"] % 86400 + 36000, "closed at the last known price (the rule had stopped working)"


def publish(now, day, upto, res, closed):
    """result.json: the running session (or the last finished one) and the finished days before it"""
    old = [json.loads(p.read_text(encoding="utf-8")) for p in finished()[-KEEP:] if p.stem != day]; acc = {}
    for v in V:
        a = (res or {}).get(v["id"]) or dict(docs=[], say=["armed", "Ready for the next session."], error=None); before = [x for d in old for x in d["accounts"].get(v["id"], [])]; acc[v["id"]] = dict(docs=before + (a["docs"] or []), say=a["say"], error=a["error"])
    write(OUT / "result.json", dict(made=now.isoformat(), at=int(now.timestamp()), day=day, days=[d["day"] for d in old] + ([day] if day else []), clock=E.hm(upto + 1) if upto is not None else None, final=max([d["day"] for d in old] + ([day] if closed and day else []), default=None), rounds={d["round"]: d["fixed"] for d in DOCS}, accounts=acc))


def complete():
    """accounts added after the last run take their place in result.json, without a trade; all others stay as they are there"""
    try: r = json.loads((OUT / "result.json").read_text(encoding="utf-8")); new = [v["id"] for v in V if v["id"] not in r["accounts"]]
    except (ValueError, KeyError): return                                   # not readable: the next publish writes it anew
    if new: r["accounts"].update({i: dict(docs=[], say=list(FIRST), error=None) for i in new}); write(OUT / "result.json", r); log.info("new accounts: %s to %s", new[0], new[-1])


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", stream=sys.stdout); t0 = time.time(); now = datetime.now(IST); today, hhmm = now.date().isoformat(), now.strftime("%H:%M"); (OUT / "days").mkdir(parents=True, exist_ok=True)
    if today < START or not (OUT / "result.json").exists(): publish(now, None, None, None, False)
    if today < START: return log.info("starts %s", START) or 0
    complete()
    import feeds as F
    import ze_opt as O
    from research import II
    from nscalp import run as RUN
    try: from tradingai_shared.nse_calendar import NSE_HOLIDAYS
    except Exception: NSE_HOLIDAYS = {}                                      # noqa: E722 - the fixed holidays are in nscalp
    files = {}
    for p in Path(O.CHAIN_DIR).glob("*.jsonl*"):
        if p.suffix == ".gz" or p.name[:10] not in files: files[p.name[:10]] = p
    over = {p.stem for p in finished()}; todo = [d for d in sorted(files) if START <= d <= today and d not in over and d >= (date.fromisoformat(today) - timedelta(days=6)).isoformat()]
    if not todo: return log.info("nothing to do") or 0
    tapes = RUN.Tapes(OUT, files, O.load_day, today); dates0, X0 = RUN.history(II, "NIFTY", OUT, today); nifty = F.index_market("NIFTY", date.fromisoformat(todo[0]) - timedelta(days=30), F.today_bars("index").get("NIFTY"), now)[0]
    for d in todo:
        t = tapes(d); closed = d < today or hhmm >= CLOSED_AT
        if t is None or t.last < 1: continue
        row = RUN.live_row(nifty, d); row = RUN.quote_row(t.spot) if d < today and not np.isfinite(row[:, 3]).any() else row; K = Minutes(OUT / "minutes", d); K.add(row, now.timestamp()); dates, X = list(dates0), X0
        if d in dates: X = X0.copy(); X[dates.index(d)] = K.X
        else: dates, X = RUN.index_of("NIFTY", dates, X0, d, K.X)
        if d not in dates: continue
        have = equity(d); res, upto = work(t, X, dates, d, closed, NSE_HOLIDAYS, tapes, K.seen, have=have)
        if res is None: continue
        keep_good(d, res); bad = [i for i, a in res.items() if a["error"]]; done = closed and (not bad or d < today or hhmm >= "19:00")
        if done: settle(res, upto)
        n = sum(len(a["docs"]) for a in res.values()); hold = sum(x["open"] for a in res.values() for x in a["docs"])
        if done: write(OUT / "days" / f"{d}.json", dict(day=d, accounts={i: a["docs"] for i, a in res.items()}, errors={i: res[i]["error"] for i in bad}, equity={i: round(have.get(i, CAP) + rupees(a["docs"]), 2) for i, a in res.items()}))
        publish(now, d, upto, res, done); log.info("%s to %s%s: %d lines, %d open, %d errors, %.1fs%s", d, E.hm(upto + 1), " (closed)" if closed else "", n, hold, len(bad), time.time() - t0, "" if not bad else f": {bad[0]} {res[bad[0]]['error']}")
    return 0


def run() -> int:
    p = OUT / "error.json"
    try: r = main(); p.unlink(missing_ok=True); return r
    except Exception as exc:  # noqa: BLE001 - said on the page; the next run tries again
        log.exception("the run stopped"); write(p, dict(at=datetime.now(IST).isoformat(), error=f"{type(exc).__name__}: {exc}"[:240])); return 1


if __name__ == "__main__": sys.exit(run())
