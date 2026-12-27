"""20 strongest shares, paper account: the evening job (rules: RULES.md, calculation: core.py).

python top20.py            NSE's new end-of-day files -> list -> account -> result.json (and a page of its own where page.html is in the folder)
python top20.py offline    the same without asking NSE

Nothing here can place an order. It reads public files of NSE and writes files in its own folder. The account is worked out again from its first day on every run, so
evenings that were missed are made good. Trades already booked are compared with kept/booked.json and never changed.
"""
import csv, datetime as dt, gzip, hashlib, io, json, os, sys, time, traceback, urllib.error, urllib.request, zipfile
from pathlib import Path
import numpy as np
import core

ROOT = Path(os.getenv("TOP20_DIR") or Path(__file__).resolve().parent)
START, MONEY = os.getenv("TOP20_START") or "2026-12-31", 1000000.0        # the first list is made after the close of START; the environment is for tests only
READY = "17:30"                                                            # before this NSE cannot have today's files
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
NSE = "https://nsearchives.nseindia.com/"
PRICES, INDEX, PR = NSE + "products/content/sec_bhavdata_full_{:%d%m%Y}.csv", NSE + "content/indices/ind_close_all_{:%d%m%Y}.csv", NSE + "archives/equities/bhavcopy/pr/PR{:%d%m%y}.zip"
FLAGS, RENAMES, LISTED = NSE + "content/cm/REG1_IND{:%d%m%y}.csv", NSE + "content/equities/symbolchange.csv", NSE + "content/equities/EQUITY_L.csv"
day_of, now = dt.date.fromisoformat, lambda: dt.datetime.now(IST)


class NotYet(Exception):
    """not published"""


class Refused(Exception):
    """NSE does not want to answer: stop, do not ask again in this run"""


def say(*x):
    line = f"{now():%Y-%m-%d %H:%M:%S} " + " ".join(str(i) for i in x)
    if sys.stdout:
        print(line, flush=True)
    with open(ROOT / "job.log", "a", encoding="utf-8") as f:
        f.write(line + "\n")


def put(path, data):
    part = path.with_name(path.name + ".part")
    part.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))
    part.replace(path)


def load(path, other=None):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else other


# ---------------------------------------------------------------- NSE's files
def get(url):
    for k in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "*/*"}), timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise NotYet(url) from None
            if e.code in (401, 403, 429):
                raise Refused(f"NSE refused the request (HTTP {e.code})") from None
            problem = e
        except Exception as e:  # noqa: BLE001 - no connection, broken download
            problem = e
        time.sleep(4 * (k + 1))
    raise ConnectionError(f"no answer from NSE: {str(problem)[:100]}")


def read_index(raw, day):
    """{index name: (close, dividend yield in %)}"""
    out = {}
    for r in csv.DictReader(io.StringIO(raw.decode("latin1"))):
        r = {(k or "").strip(): (v or "").strip() if isinstance(v, str) or v is None else "" for k, v in r.items()}
        if core.date_of(r.get("Index Date", "")) != day:
            raise ValueError(f"the index file is not of {day}")
        n = r.get("Index Name", "").upper()
        if n in ("NIFTY 500", "NIFTY 50"):
            y = r.get("Div Yield", "")
            out[n] = (float(r["Closing Index Value"].replace(",", "")), float(y) if y not in ("", "-") else 0.0)
    if len(out) != 2:
        raise ValueError(f"no NIFTY 500 or NIFTY 50 in the index file of {day}")
    return out


def kept_days():
    return sorted(p.name[:10] for p in (ROOT / "days").glob("*.csv.gz") if len(p.name) == 17)


def prices_of(day):
    return core.read_prices(gzip.open(ROOT / "days" / f"{day}.csv.gz").read())


def keep(day, before):
    """the files of one session, saved once all are there and really of that day. before: the last kept session. False: not published, or no session"""
    d, F = day_of(day), ROOT / "days"
    try:
        raw = get(PRICES.format(d))
        if not raw.startswith(b"SYMBOL") or raw.count(b"\n") < 1500 or d.strftime("%d-%b-%Y").encode() not in raw[:1500]:
            return False                                                       # on a holiday NSE sends the file of the last session
        ix, pr = get(INDEX.format(d)), get(PR.format(d))
    except NotYet:
        return False
    read_index(ix, day)
    names = zipfile.ZipFile(io.BytesIO(pr)).namelist()
    if not any(n.lower() == f"bc{d:%d%m%Y}.csv" for n in names):
        raise ValueError(f"NSE's list of corporate actions is not of {day}")
    if len(core.read_companies(pr)) < 1500:
        raise ValueError(f"NSE's list of companies of {day} is too short")
    old, new = prices_of(before), core.read_prices(raw)
    both = [s for s in new if s in old]
    same = sum(abs(new[s][1][0] - old[s][1][4]) < .006 for s in both) / max(len(both), 1)
    if same < .9:
        raise ValueError(f"only {100 * same:.0f}% of the previous closes in the file of {day} are those of {before}: a session is missing between them")
    small = io.BytesIO()
    with zipfile.ZipFile(small, "w", zipfile.ZIP_DEFLATED) as w:
        for n in names:
            if n.lower().startswith(("bc", "mcap", "etf")):
                w.writestr(n, zipfile.ZipFile(io.BytesIO(pr)).read(n))
    put(F / f"{day}_index.csv", ix)
    put(F / f"{day}_pr.zip", small.getvalue())
    put(F / f"{day}.csv.gz", gzip.compress(raw))                               # last: this file says that the day is complete
    return True


def calendar():
    return load(ROOT / "ref" / "holidays.json")


def is_session(d, cal):
    return str(d) in cal["weekend_sessions"] or (d.weekday() < 5 and str(d) not in cal["holidays"])


def next_session(day, cal):
    d = day_of(day) + dt.timedelta(1)
    while not is_session(d, cal):
        d += dt.timedelta(1)
    return str(d)


def last_of_month(day, cal):
    return next_session(day, cal)[:7] != day[:7]


def next_list(day, cal):
    """the next last session of a month after that day"""
    d = next_session(day, cal)
    while not last_of_month(d, cal):
        d = next_session(d, cal)
    return d


def fetch():
    """all new sessions. Returns (new days, problem in words or None)"""
    cal, t, new, waiting = calendar(), now(), [], []
    closed = set(load(ROOT / "ref" / "closed.json", []))
    last = kept_days()[-1]
    d, problem = day_of(last) + dt.timedelta(1), None
    try:
        while d <= t.date() and (d < t.date() or t.strftime("%H:%M") >= READY):
            day, off = str(d), not is_session(d, cal)
            if not (off and day in closed):                                    # a weekend or holiday is asked for once: there are special sessions
                if keep(day, last):
                    new.append(day)
                    last = day
                elif off and (d < t.date() or t.strftime("%H:%M") >= "22:00"):
                    closed.add(day)
                elif not off:
                    waiting.append(day)
            d += dt.timedelta(1)
        if new:
            b = get(RENAMES)
            if b.count(b"\n") > 500:
                put(ROOT / "ref" / "symbolchange.csv", b)
            b = get(LISTED)                                                    # only for the full company names
            if b.count(b"\n") > 1500:
                put(ROOT / "ref" / "EQUITY_L.csv", b)
    except (Refused, ConnectionError, ValueError, zipfile.BadZipFile, KeyError) as e:
        problem = str(e)
    f = ROOT / "days" / f"{last}_flags.csv.gz"
    if not problem and not f.exists():                                         # NSE's watch list: only shown, the rule does not use it
        try:
            b = get(FLAGS.format(day_of(last)))
            if b.count(b"\n") > 1500:
                put(f, gzip.compress(b))
        except Exception as e:  # noqa: BLE001
            say("watch list not there:", str(e)[:80])
    put(ROOT / "ref" / "closed.json", json.dumps(sorted(closed)[-60:]))
    past = [x for x in waiting if x < last or x < str(t.date() - dt.timedelta(1))]
    if past and not problem and any(x > last for x in past):
        problem = f"NSE has not published the files of {', '.join(x for x in past if x > last)}"
    return new, problem


def read_flags(day):
    f = ROOT / "days" / f"{day}_flags.csv.gz"
    if not f.exists():
        return None
    R = list(csv.reader(io.StringIO(gzip.open(f).read().decode("latin1"))))
    H = [x.strip() for x in R[0]]
    at = lambda part: next(i for i, h in enumerate(H) if part in h)
    col = (("GSM", H.index("GSM")), ("ASM long-term", at("Long Term ASM")), ("ASM short-term", at("Short Term ASM")), ("ESM", H.index("ESM")))
    s, out = H.index("Symbol"), {}
    for r in R[1:]:
        x = [f"{n} stage {r[i].strip()}" for n, i in col if len(r) > i and r[i].strip() not in ("", "100")]
        out.setdefault(r[s].strip(), ", ".join(x))
    return out


# ---------------------------------------------------------------- the whole market from the kept files
def market():
    z, D = np.load(ROOT / "ref" / "base.npz"), kept_days()
    days, names = [str(x) for x in z["days"]], [str(x) for x in z["names"]]
    ix, d, s, e, x = {n: i for i, n in enumerate(names)}, [z["d"].astype(np.int32)], [z["s"]], [z["ser"]], [z["x"]]
    base_end, face = days[-1], {}
    actions = {tuple(r) for r in list(csv.reader(open(ROOT / "ref" / "base_actions.csv", encoding="utf-8")))[1:] if r[1] <= base_end}
    for day in D:
        if day <= base_end:
            continue
        R, prev = prices_of(day), days[-1]
        d.append(np.full(len(R), len(days), np.int32))
        s.append(np.array([ix.setdefault(k, len(ix)) for k in R], np.int32))
        e.append(np.array([q for q, _ in R.values()], np.int8))
        x.append(np.array([v[1:] for _, v in R.values()], np.float64))
        days.append(day)
        pr = (ROOT / "days" / f"{day}_pr.zip").read_bytes()
        actions |= {a for a in core.read_actions(core.part_of(pr, "bc")) if prev < a[1] <= day}
        face.update({k: v[1] for k, v in core.read_companies(pr).items()})
    if not face:
        face = {k: v[1] for k, v in companies(D[-1]).items()}
    hand = [r for r in csv.DictReader(open(ROOT / "by_hand.csv", encoding="utf-8")) if r.get("symbol")] if (ROOT / "by_hand.csv").exists() else []
    ren = core.read_renames((ROOT / "ref" / "symbolchange.csv").read_bytes())
    M = core.Market(days, list(ix), np.concatenate(d), np.concatenate(s), np.concatenate(e), np.concatenate(x), actions, ren, face, hand)
    M.hand = hand
    return M


def companies(day):
    return core.read_companies((ROOT / "days" / f"{day}_pr.zip").read_bytes())


def full_names():
    f = ROOT / "ref" / "EQUITY_L.csv"
    return {r[0].strip(): r[1].strip().replace("Limited", "Ltd") for r in csv.reader(io.StringIO(f.read_bytes().decode("latin1"))) if len(r) > 2} if f.exists() else {}


def periods(M, A):
    """every holding period of the account, {(share, first session): ...}: the average purchase and sale price, counted in shares of today (after splits and bonus issues),
    and all its costs. Only for showing: the money comes from core.account"""
    out, live = {}, {}
    steps = [(e["t"], 0, k, e) for k, e in enumerate(A["notes"]) if e["before"]] + [(e["t"], 1, k, e) for k, e in enumerate(A["trades"])]
    for t, trade, _, e in sorted(steps, key=lambda z: z[:3]):                  # on one day a split comes before the purchases and sales
        p = live.get(e["r"])
        if not trade:
            z = e["after"] / e["before"]
            p.update(n=e["after"], bought=p["bought"] * z, sold=p["sold"] * z)
        elif e["side"] == "BUY":
            if p is None:
                p = live[e["r"]] = out[e["r"], t] = dict(id=f"{M.days[t]}|{e['name']}", n=0, bought=0.0, paid=0.0, sold=0.0, got=0.0, costs=0.0, why="")
            p.update(n=p["n"] + e["n"], bought=p["bought"] + e["n"], paid=p["paid"] + e["amount"], costs=p["costs"] + e["cost"])
        else:
            p.update(n=p["n"] - e["n"], sold=p["sold"] + e["n"], got=p["got"] + e["amount"], costs=p["costs"] + e["cost"], why=e["why"])
            if p["n"] == 0:
                live.pop(e["r"])
    return {k: dict(id=p["id"], avg=p["paid"] / p["bought"] if p["bought"] else None, out=p["got"] / p["sold"] if p["sold"] else None, sold=p["sold"], costs=round(p["costs"], 2), why=p["why"]) for k, p in out.items()}


def work():
    """everything the page shows"""
    cal, M = calendar(), market()
    T, warn, made = len(M.days) - 1, [], now()
    day, lists, listed = M.days[T], {}, {}
    seal = load(ROOT / "ref" / "rules_seal.json", {})
    if seal and hashlib.md5((ROOT / "RULES.md").read_bytes()).hexdigest() != seal["md5"]:
        warn.append("RULES.md is no longer the file that was sealed before the start.")
    running = day >= START and START in M.days
    if running:
        for t in range(M.days.index(START), T + 1):
            q = M.days[t]
            if not (q[:7] != M.days[t + 1][:7] if t < T else last_of_month(q, cal)):
                continue
            f, L = ROOT / "lists" / f"{q}.json", M.rank(t, companies(q))[:core.PLACES]
            old = load(f)
            if old is None:
                old = dict(day=q, made=f"{made:%Y-%m-%d %H:%M}", trade=M.days[t + 1] if t < T else next_session(q, cal), rows=[dict(name=e["name"], score=e["score"], close=e["close"]) for e in L])
                put(f, json.dumps(old, indent=1))
                say("list of", q, "made:", ",".join(e["name"] for e in old["rows"]))
            elif [e["name"] for e in old["rows"]] != [e["name"] for e in L]:
                warn.append(f"The list of {q} would be different with today's data. The list that was made stays: {', '.join(e['name'] for e in old['rows'])}.")
            lists[t] = [M.root[e["name"]] for e in old["rows"]]
            listed[q] = old
        t0 = M.days.index(START)
        A = core.account(M, t0, MONEY, lists, T)
    else:
        t0, A = T, dict(cash=MONEY, own={}, wait=[], trades=[], notes=[], done=[], value=[(T, MONEY, MONEY)], costs=0.0)
    co, fl = companies(day), read_flags(day)
    full = M.rank(T, co)
    place = {e["r"]: k + 1 for k, e in enumerate(full)}
    final = running and T in lists
    names = full_names()
    company = lambda n: names.get(n) or (co[n][0].title() if n in co else n)
    rows = [dict(name=e["name"], company=company(e["name"]), close=e["close"], score=e["score"], above=e["above"], last=e["last"], traded=e["traded"], cap=co[e["name"]][2] if e["name"] in co else None,
                 flag=(fl or {}).get(e["name"], "") if fl is not None else None, have=e["r"] in A["own"]) for e in full[:core.PLACES]]
    price, per = lambda r: float(M.c[M.last(r, T)]), periods(M, A)
    hold = []
    for r, h in A["own"].items():
        v, n = h["n"] * price(r), M.name(r, T)
        p = v + h["got"] - h["paid"]
        hold.append(dict(name=n, company=company(n), n=h["n"], paid=h["paid"], got=h["got"], price=price(r), value=v, profit=p, pct=p / h["paid"], since=M.days[h["since"]], place=place.get(r), waits=r in A["wait"], **per[r, h["since"]]))
    hold.sort(key=lambda e: -e["profit"])
    E = A["value"][-1][1]
    orders = []
    if final:                                                                  # what will be booked on the next session, counted with today's closes
        L = lists[T]
        for r, h in A["own"].items():
            if r not in L:
                orders.append(dict(name=M.name(r, T), company=company(M.name(r, T)), side="SELL", n=h["n"], price=price(r), why="no longer on the list"))
        for r in L:
            x = E / core.PLACES - (A["own"][r]["n"] * price(r) if r in A["own"] else 0)
            if abs(x) >= core.SMALL and round(abs(x) / price(r)):
                orders.append(dict(name=M.name(r, T), company=company(M.name(r, T)), side="BUY" if x > 0 else "SELL", n=round(abs(x) / price(r)), price=price(r), why="new on the list" if r not in A["own"] else "back to 1/20"))
        orders.sort(key=lambda o: (o["side"] == "BUY", o["why"] == "back to 1/20"))
    ix, value = {}, []
    for q in M.days[t0:]:
        f = ROOT / "days" / f"{q}_index.csv"
        ix[q] = read_index(f.read_bytes(), q) if f.exists() else None
    a = b = MONEY
    for k, (t, v, c) in enumerate(A["value"]):
        q = M.days[t]
        if k and ix[q] and ix[M.days[t - 1]]:
            o, n = ix[M.days[t - 1]], ix[q]
            a *= n["NIFTY 500"][0] / o["NIFTY 500"][0] + o["NIFTY 500"][1] / 100 / 248
            b *= n["NIFTY 50"][0] / o["NIFTY 50"][0] + o["NIFTY 50"][1] / 100 / 248
        value.append([q, round(v, 2), round(c, 2), round(a, 2), round(b, 2)])
    months, last = [], value[0]
    for k in range(1, len(value)):
        if k == len(value) - 1 or value[k][0][:7] != value[k + 1][0][:7]:
            months.append(dict(month=value[k][0][:7], value=value[k][1], profit=value[k][1] - last[1], pct=value[k][1] / last[1] - 1, index=value[k][3] / last[3] - 1, open=k == len(value) - 1 and not last_of_month(value[k][0], cal)))
            last = value[k]
    trades = [dict(day=M.days[e["t"]], name=e["name"], side=e["side"], n=int(e["n"]), price=round(e["price"], 4), amount=round(e["amount"], 2), cost=round(e["cost"], 2), why=e["why"]) for e in A["trades"]]
    done = [dict(name=e["name"], since=M.days[e["since"]], day=M.days[e["t"]], days=int(M.cd[e["t"]] - M.cd[e["since"]]), paid=e["paid"], got=e["got"], profit=e["profit"], pct=e["profit"] / e["paid"], **per[e["r"], e["since"]]) for e in A["done"]]
    notes = [dict(day=M.days[e["t"]], name=e["name"], text=e["text"], note=e["note"], before=e["before"], after=e["after"], cash=round(e["cash"], 2)) for e in A["notes"]]
    for e in notes:
        if e["note"]:
            warn.append(f"{e['name']}, {e['day']}: {e['note']}.")
    for i, e in M.ev.items():                                                  # something unclear in the prices of a share that is on the list or held
        if e["note"] and M.d[i] >= T - 200 and int(M.r[i]) in {x["r"] for x in full[:core.PLACES]} | set(A["own"]) and not any(M.days[M.d[i]] == n["day"] and M.names[M.nm[i]] == n["name"] for n in notes):
            warn.append(f"{M.names[M.nm[i]]}, {M.days[M.d[i]]}: {e['note']}.")
    nl = day if final else next_list(max(day, START) if running else str(day_of(START) - dt.timedelta(1)), cal)
    return dict(day=day, start=START, first=next_session(START, cal), money=MONEY, running=running, sessions=len(value) - 1, value=value, list=dict(day=day, final=final, rows=rows), listed=[dict(day=q, made=o["made"], trade=o["trade"], names=[e["name"] for e in o["rows"]]) for q, o in listed.items()],
                next=dict(list=nl, trade=next_session(nl, cal)), follow=next_session(day, cal), hold=hold, orders=orders, trades=trades, done=done, notes=notes, months=months, warn=warn, costs=A["costs"], cash=A["cash"], band=load(ROOT / "ref" / "normal_range.json"), seal=seal)


def check_booked(D):
    """trades already booked must come out the same; otherwise nothing is overwritten"""
    if not D["running"]:
        return None
    f = ROOT / "kept" / "booked.json"
    old = load(f, dict(trades=[], value=[]))
    for k, e in enumerate(old["trades"]):
        n = D["trades"][k] if k < len(D["trades"]) else None
        if n is None or any(n[x] != e[x] for x in ("day", "name", "side", "n")) or abs(n["price"] - e["price"]) > 1e-3:
            return f"The new calculation differs from what was booked ({e['day']} {e['side']} {e['n']} {e['name']} at Rs {e['price']}). The booked account stays as it was; this needs a look."
    now_v = {v[0]: v[1] for v in D["value"]}
    moved = [v[0] for v in old["value"] if abs(now_v.get(v[0], -1) - v[1]) > 1]
    if moved:
        say("values corrected by later information from", moved[0], "to", moved[-1])
    put(f, json.dumps(dict(trades=D["trades"], value=D["value"]), indent=0))
    return None


def write(D, problem):
    D = dict(D, checked=f"{now():%Y-%m-%d %H:%M}", problem=problem)
    put(ROOT / "result.json", json.dumps(D))                                   # what the paper desk of the app takes over
    if (ROOT / "page.html").exists():
        page = (ROOT / "page.html").read_text(encoding="utf-8")
        put(ROOT / "TOP20.html", page.replace("/*DATA*/null", json.dumps(D, separators=(",", ":")).replace("</", "<\\/")))
    if D["trades"]:
        g = io.StringIO()
        w = csv.writer(g, lineterminator="\n")
        w.writerow(["day", "share", "buy or sell", "number of shares", "average price of the day (Rs)", "amount (Rs)", "costs (Rs)", "reason"])
        w.writerows([e["day"], e["name"], e["side"], e["n"], e["price"], e["amount"], e["cost"], e["why"]] for e in D["trades"])
        put(ROOT / "TRADES.csv", g.getvalue())


def run(offline=False):
    new, problem = ([], None) if offline else fetch()
    f = ROOT / "kept" / "data.json"
    last = load(f)
    if last and not new and last["day"] == kept_days()[-1] and all(f.stat().st_mtime > (ROOT / n).stat().st_mtime for n in ("core.py", "top20.py", "by_hand.csv", "RULES.md") if (ROOT / n).exists()):
        write(last, problem)                                                   # nothing new: only the time of the last look changes
        if problem:
            say("nothing new, problem:", problem)
        return last, problem
    try:
        D = work()
        bad = check_booked(D)
        if bad and last:
            D, problem = last, bad
        elif bad:
            problem = bad
        else:
            put(ROOT / "kept" / "data.json", json.dumps(D))
            if D["running"]:
                put(ROOT / "kept" / f"{D['day']}.json", json.dumps(dict(value=D["value"][-1], hold=D["hold"], trades=len(D["trades"]))))
    except Exception as e:  # noqa: BLE001 - the page keeps the last good numbers and says what happened
        say("FAILED", traceback.format_exc()[-900:])
        if last is None:
            raise
        D, problem = last, f"The last run did not finish: {type(e).__name__}: {str(e)[:160]}"
    write(D, problem)
    say("new days:", ",".join(new) or "none", "| newest", D["day"], "| account Rs", f"{D['value'][-1][1]:,.0f}", "| shares", len(D["hold"]), "| problem:" if problem else "| ok", problem or "")
    return D, problem


def main():
    lock = ROOT / "run.lock"
    if lock.exists() and time.time() - lock.stat().st_mtime < 1800:
        return
    lock.write_text(str(os.getpid()))
    try:
        run("offline" in sys.argv[1:])
    except Exception:  # noqa: BLE001
        say("FAILED", traceback.format_exc()[-1500:])
        raise SystemExit(1)
    finally:
        lock.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
