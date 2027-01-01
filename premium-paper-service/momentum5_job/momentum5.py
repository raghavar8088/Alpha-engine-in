"""Momentum in the NIFTY 500, five paper accounts of a YouTube video: the evening job (rules: RULES.md; reading NSE's files and corporate actions: core.py, the same file the 20 strongest shares use).

python momentum5.py            NSE's newest end-of-day files -> lists -> accounts -> result.json
python momentum5.py offline    the same without asking NSE for today's list of members

NSE's prices, index values and corporate actions are the ones the job of the 20 strongest shares keeps (NSE_DIR): they are only read here. This job asks NSE for one more file, the official list of the
NIFTY 500. Nothing here can place an order. The accounts are worked out again from their first day on every run, so evenings that were missed are made good. Lists that were made and trades that were
booked are kept and never changed.
"""
import csv, datetime as dt, gzip, hashlib, io, json, os, sys, time, traceback, urllib.error, urllib.request
from pathlib import Path
import numpy as np
import core

ROOT = Path(os.getenv("M5_DIR") or Path(__file__).resolve().parent)
NSE_DIR = Path(os.getenv("M5_NSE") or "/data/premium/top20")
START, FIRST, MONEY = os.getenv("M5_START") or "2027-01-01", os.getenv("M5_FIRST") or "2027-01-04", 1000000.0      # the accounts open after the close of START, the first purchases are booked on FIRST
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
LIST500 = ("https://nsearchives.nseindia.com/content/indices/ind_nifty500list.csv", "https://www.niftyindices.com/IndexConstituent/ind_nifty500list.csv")
# id -> (rule, places; 0 = as many as are on the list)
ACCOUNTS = {"M500-01": ("rsi", 0), "M500-02": ("strong", 10), "M500-03": ("strong_rsi", 10), "M500-04": ("full", 10), "M500-05": ("full_hold", 10)}
COST, PER_SALE, SMALL = .0025, 16., .02                                     # a side; rupees for each company sold on a day; a change of less than this part of a share's goal is not made
BUY_RSI, SELL_RSI, NEAR = 70., 60., .9
UNCLEAR = ("please check", "not applied", "not readable", "no usable ratio", "face value unknown")      # words of core.py about a corporate action that somebody should look at
day_of, now = dt.date.fromisoformat, lambda: dt.datetime.now(IST)


def say(*x):
    line = f"{now():%Y-%m-%d %H:%M:%S} " + " ".join(str(i) for i in x)
    print(line, flush=True)
    with open(ROOT / "job.log", "a", encoding="utf-8") as f:
        f.write(line + "\n")


def put(path, data):
    path.parent.mkdir(exist_ok=True)
    part = path.with_name(path.name + ".part")
    part.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))
    part.replace(path)


def load(path, other=None):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else other


# ---------------------------------------------------------------- NSE's files, kept by the other job
def kept_days():
    return sorted(p.name[:10] for p in (NSE_DIR / "days").glob("*.csv.gz") if len(p.name) == 17)


def read_index(day):
    """{index name: (close, dividend yield in %)}, or None"""
    f, out = NSE_DIR / "days" / f"{day}_index.csv", {}
    if not f.exists():
        return None
    for r in csv.DictReader(io.StringIO(f.read_bytes().decode("latin1"))):
        r = {(k or "").strip(): (v or "").strip() if isinstance(v, str) or v is None else "" for k, v in r.items()}
        n = r.get("Index Name", "").upper()
        if n in ("NIFTY 500", "NIFTY 50"):
            y = r.get("Div Yield", "")
            out[n] = (float(r["Closing Index Value"].replace(",", "")), float(y) if y not in ("", "-") else 0.0)
    return out if len(out) == 2 else None


def market():
    """the whole market: the other job's base file and every day it has kept since"""
    z, D = np.load(NSE_DIR / "ref" / "base.npz"), kept_days()
    days, names = [str(x) for x in z["days"]], [str(x) for x in z["names"]]
    ix, d, s, e, x = {n: i for i, n in enumerate(names)}, [z["d"].astype(np.int32)], [z["s"]], [z["ser"]], [z["x"]]
    base_end, face = days[-1], {}
    actions = {tuple(r) for r in list(csv.reader(open(NSE_DIR / "ref" / "base_actions.csv", encoding="utf-8")))[1:] if r[1] <= base_end}
    for day in D:
        if day <= base_end:
            continue
        R, prev = core.read_prices(gzip.open(NSE_DIR / "days" / f"{day}.csv.gz").read()), days[-1]
        d.append(np.full(len(R), len(days), np.int32))
        s.append(np.array([ix.setdefault(k, len(ix)) for k in R], np.int32))
        e.append(np.array([q for q, _ in R.values()], np.int8))
        x.append(np.array([v[1:] for _, v in R.values()], np.float64))
        days.append(day)
        pr = (NSE_DIR / "days" / f"{day}_pr.zip").read_bytes()
        actions |= {a for a in core.read_actions(core.part_of(pr, "bc")) if prev < a[1] <= day}
        face.update({k: v[1] for k, v in core.read_companies(pr).items()})
    if not face:
        face = {k: v[1] for k, v in core.read_companies((NSE_DIR / "days" / f"{D[-1]}_pr.zip").read_bytes()).items()}
    hand = []
    for f in (NSE_DIR / "by_hand.csv", ROOT / "by_hand.csv"):                  # a correction written for the 20 strongest shares counts here too
        if f.exists():
            hand += [r for r in csv.DictReader(open(f, encoding="utf-8")) if r.get("symbol")]
    return core.Market(days, list(ix), np.concatenate(d), np.concatenate(s), np.concatenate(e), np.concatenate(x), actions, core.read_renames((NSE_DIR / "ref" / "symbolchange.csv").read_bytes()), face, hand)


def calendar():
    return load(NSE_DIR / "ref" / "holidays.json")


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
    d = next_session(day, cal)
    while not last_of_month(d, cal):
        d = next_session(d, cal)
    return d


# ---------------------------------------------------------------- the official list of the NIFTY 500
def read_members(raw):
    """the symbols of NSE's list; the three property trusts (series RR) and placeholders are left out"""
    R = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig", "replace"))))
    L = [r["Symbol"].strip() for r in R if r.get("Symbol") and r.get("Series", "").strip() in core.SERIES and not r["Symbol"].upper().startswith("DUMMY")]
    if len(R) < 480 or len(R) > 520 or len(set(L)) < 470:
        raise ValueError(f"NSE's list of the NIFTY 500 has {len(R)} rows")
    return L


def fetch_members(day):
    """the list of today, kept once a day as members/<day>.csv. Returns a problem in words or None"""
    f = ROOT / "members" / f"{day}.csv"
    if f.exists():
        return None
    problem = None
    for url in LIST500:
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "*/*"}), timeout=60) as r:
                raw = r.read()
            read_members(raw)
            put(f, raw)
            return None
        except urllib.error.HTTPError as e:
            problem = f"NSE's list of the NIFTY 500 could not be read (HTTP {e.code})"
            if e.code in (401, 403, 429):
                break                                                          # NSE does not want to answer: do not ask again in this run
        except Exception as e:  # noqa: BLE001 - no connection, a page instead of the list
            problem = f"NSE's list of the NIFTY 500 could not be read: {type(e).__name__}: {str(e)[:100]}"
        time.sleep(3)
    return problem


def members(day):
    """(the day of the list that is valid on that day, its symbols)"""
    L = sorted(p.stem for p in (ROOT / "members").glob("*.csv") if p.stem <= day)
    if not L:
        raise ValueError(f"no list of the NIFTY 500 up to {day}")
    return L[-1], read_members((ROOT / "members" / f"{L[-1]}.csv").read_bytes())


# ---------------------------------------------------------------- the numbers of one share
def wilder(c):
    """RSI 14 of the closes c, as on a chart; None with fewer than 15 closes"""
    ch = np.diff(c)
    if len(ch) < 14:
        return None
    g, l = np.maximum(ch[:14], 0).mean(), np.maximum(-ch[:14], 0).mean()
    for v in ch[14:]:
        g, l = (g * 13 + max(v, 0.0)) / 14, (l * 13 + max(-v, 0.0)) / 14
    return 100.0 if l == 0 else float(100 - 100 / (1 + g / l))


class Signals:
    def __init__(S, M, months):
        S.M, S.hi = M, M.h * (M.ca / M.c)
        S.month = M.cd.astype("datetime64[D]").astype("datetime64[M]").astype(int)          # of every session
        S.old, S.memo, S.warn = {}, {}, []
        z = np.load(months)
        p, mo, cl, last = z["ptr"], z["month"].astype(int), z["close"], z["last"]
        for k, (n, a) in enumerate(zip(z["names"], z["anchor"])):
            r = M.root.get(str(n))
            if r is None:
                continue
            i = M.last(r, int(np.searchsorted(M.cd, core.num(str(a)), side="right")) - 1)
            if i < M.at[r][0] or M.days[M.d[i]] != str(a) or abs(M.c[i] - last[k]) > .011:
                S.warn.append(f"{n}: the old months do not fit the price file")
                continue
            S.old[r] = (mo[p[k]:p[k + 1]], cl[p[k]:p[k + 1]] / last[k] * M.ca[i], i)        # in the level of the corrected closes of today

    def closes(S, r, i):
        """month-end closes up to the month before row i, then the close of row i"""
        M, a = S.M, S.M.at[r][0]
        mo, cl, k = S.old.get(r, (np.array([], int), np.array([]), a - 1))
        if i <= k:                                                             # no price since the old months end
            return np.r_[cl[mo < S.month[M.d[i]]], M.ca[i]]
        m = S.month[M.d[k + 1:i + 1]]
        e = np.flatnonzero(np.r_[m[1:] != m[:-1], True])                       # last row of every month, the running one included
        return np.r_[cl, M.ca[k + 1:i + 1][e]]

    def at(S, r, t):
        """after the close of session t, from the share's last day up to then; None without a price"""
        M = S.M
        i, a = M.last(r, t), M.at[r][0]
        if i < a:
            return None
        if (r, i) not in S.memo:
            c, n = M.ca, i - a + 1
            g = [float(c[i] / c[i - k] - 1) for k in (10, 21, 63, 126)] if n > 126 else None
            top = float(S.hi[max(a, i - 251):i + 1].max())
            S.memo[r, i] = dict(r=r, i=i, rsi=wilder(S.closes(r, i)), strength=sum(g) / 4 if g else None, gains=g, high=float(c[i] / top - 1), near=bool(c[i] >= NEAR * top), close=float(M.c[i]), traded=float(M.to[i]))
        q = S.memo[r, i]
        today = M.d[i] == t
        return dict(q, today=bool(today), eq=bool(today and M.ser[i] == 1))


def pick(S, rule, t, inside, held, places=10):
    """the list after the close of session t. inside: the shares of the NIFTY 500; held: what the account holds and does not already want to sell"""
    N = {r: S.at(r, t) for r in dict.fromkeys([*inside, *held])}
    rsi = lambda r: N[r]["rsi"] if N[r] and N[r]["rsi"] is not None else -1.0
    new = lambda r: N[r] is not None and N[r]["eq"]                            # can be bought: traded today in the normal series
    ok = lambda r: rsi(r) >= SELL_RSI if r in held else new(r) and rsi(r) > BUY_RSI
    best = lambda C, k: sorted((r for r in C if N[r] and N[r]["strength"] is not None), key=lambda r: (-N[r]["strength"], -N[r]["traded"]))[:k]
    near = lambda r: N[r] is not None and N[r]["near"]
    if rule == "rsi":
        L = [r for r in inside if ok(r)]
        return sorted(L, key=lambda r: -rsi(r))
    if rule == "strong":
        return best([r for r in inside if r in held or new(r)], places)
    if rule == "strong_rsi":
        return best([r for r in inside if ok(r)], places)
    if rule == "full":
        return best([r for r in inside if near(r) and ok(r)], places)
    keep = best([r for r in held if rsi(r) >= SELL_RSI], 99)                   # full_hold: held until the RSI is under 60, also outside the index or far from the high
    keep = (keep + [r for r in held if rsi(r) >= SELL_RSI and r not in keep])[:places]
    return keep + best([r for r in inside if r not in held and new(r) and rsi(r) > BUY_RSI and near(r)], places - len(keep))


# ---------------------------------------------------------------- the money
def plan(own, cash, L, places, price, can, name=str):
    """(complete sales, part sales, purchases, waiting, not bought) for the list L at these prices, whole shares. own: {share: number}"""
    worth = cash + sum(n * price(r) for r, n in own.items())
    goal = worth / (places or max(len(L), 1))
    out = [r for r in own if r not in L]
    sell, wait = [(r, own[r]) for r in out if can(r)], [r for r in out if not can(r)]
    less, more, no = [], [], []
    for r in L:
        if not can(r):
            if r not in own:
                no.append((r, "no trade or one single price that day"))
            continue
        x = goal - own.get(r, 0) * price(r)
        q = round(abs(x) / price(r))
        if r in own and abs(x) < SMALL * goal:
            continue
        if x < 0 and q > 0:
            less.append((r, min(q, own[r])))
        elif x > 0 and q > 0:
            more.append([r, q, x])
        elif r not in own:
            no.append((r, f"one share costs more than twice its part of the money (Rs {goal:,.0f})"))
    money = cash + sum(n * price(r) * (1 - COST) - PER_SALE for r, n in sell + less)
    while more and sum(q * price(r) for r, q, _ in more) * (1 + COST) > money + 1e-6:          # whole shares and costs need more than there is: one share less where that disturbs the equal parts least
        e = min(more, key=lambda e: (price(e[0]) - 2 * (e[1] * price(e[0]) - e[2]), L.index(e[0])))
        e[1] -= 1
        if e[1] == 0:
            more.remove(e)
            if e[0] not in own:
                no.append((e[0], "the money was used up by the other shares"))
    return sell, less, [(r, q) for r, q, _ in more], wait, no


def account(M, rule, places, t0, last, first, decide):
    """from the close of session t0 to the close of session last. first: (day of the first purchases, its list); decide(t, held) -> the list made after the close of session t, or None"""
    A = dict(cash=MONEY, own={}, wait=[], trades=[], notes=[], done=[], value=[(t0, MONEY, MONEY)], costs=0.0, lists=[], due=first)
    own, wait = A["own"], A["wait"]

    def book(t, r, side, n, p, why):
        x = n * p
        c = x * COST + (PER_SALE if side == "SELL" else 0.0)
        A["cash"] += x - c if side == "SELL" else -x - c
        A["costs"] += c
        A["trades"].append(dict(t=t, r=r, name=M.name(r, t), side=side, n=n, price=p, amount=x, cost=c, why=why))
        if side == "BUY":
            h = own.setdefault(r, dict(n=0, paid=0.0, got=0.0, since=t))
            h["n"] += n
            h["paid"] += x + c
            return
        h = own[r]
        h["n"] -= n
        h["got"] += x - c
        if h["n"] == 0:
            own.pop(r)
            A["done"].append(dict(r=r, name=M.name(r, t), since=h["since"], t=t, paid=h["paid"], got=h["got"], profit=h["got"] - h["paid"]))

    for t in range(t0 + 1, last + 1):
        for r in list(own):                                                    # splits, bonus issues, rights issues, demergers, dividends
            i, h = M.row(r, t), own[r]
            if i is not None and i in M.ev:
                e, n, extra = M.ev[i], h["n"], 0.0
                extra += n * (e["div"] + e["cash"])
                if e["k"] != 1:
                    x = n / e["k"]
                    h["n"] = int(x + 1e-9)
                    extra += (x - h["n"]) * M.c[i - 1] * e["k"] if x - h["n"] > 1e-9 else 0.0
                A["cash"] += extra
                h["got"] += extra
                if extra or e["k"] != 1 or e.get("gap"):
                    A["notes"].append(dict(t=t, r=r, name=M.name(r, t), text=e["text"], note=e["note"], before=n, after=h["n"], cash=extra))
            elif i is None and M.cd[t] - M.cd[M.d[M.last(r, t)]] > 30:
                if r in wait:
                    wait.remove(r)
                book(t, r, "SELL", h["n"], float(M.c[M.last(r, t)]), "no price for more than 30 days")
        for r in list(wait):
            if M.can(r, t):
                wait.remove(r)
                book(t, r, "SELL", own[r]["n"], float(M.a[M.row(r, t)]), "sale that had to wait")
        if A["due"] and M.days[t] >= A["due"][0]:
            L = A["due"][1]
            A["due"] = None
            price = lambda r: float(M.a[M.row(r, t)]) if M.row(r, t) is not None else float(M.c[M.last(r, t)])
            sell, less, more, late, no = plan({r: h["n"] for r, h in own.items()}, A["cash"], L, places, price, lambda r: M.can(r, t))
            wait[:] = late
            for r, n in sell:
                book(t, r, "SELL", n, price(r), WHY[rule])
            for r, n in less:
                book(t, r, "SELL", n, price(r), "back to its part")
            for r, n in more:
                book(t, r, "BUY", n, price(r), "added up to its part" if r in own else "new on the list")
            for r, why in no:
                A["notes"].append(dict(t=t, r=r, name=M.name(r, t), text="", note="not bought: " + why, before=0, after=0, cash=0.0))
        A["value"].append((t, A["cash"] + sum(h["n"] * float(M.c[M.last(r, t)]) for r, h in own.items()), A["cash"]))
        L = decide(t, [r for r in own if r not in wait])
        if L is not None:
            A["lists"].append((t, L))
            A["due"] = (M.days[t + 1] if t < last else "", L)
    return A


WHY = {"rsi": "RSI under 60 or out of the NIFTY 500", "strong": "no longer among the 10 strongest", "strong_rsi": "no longer on the list", "full": "no longer on the list", "full_hold": "RSI under 60"}


def periods(M, A):
    """every holding period, {(share, first session): ...}: the average purchase and sale price, counted in shares of today, and all its costs. Only for showing."""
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


# ---------------------------------------------------------------- everything the desk and the page show
def full_names():
    f = NSE_DIR / "ref" / "EQUITY_L.csv"
    return {r[0].strip(): r[1].strip().replace("Limited", "Ltd") for r in csv.reader(io.StringIO(f.read_bytes().decode("latin1"))) if len(r) > 2} if f.exists() else {}


def work(M=None, S=None, save=True):
    cal = calendar()
    M = M or market()
    S = S or Signals(M, ROOT / "ref" / "months.npz")
    T, warn, made, doubt, watch = len(M.days) - 1, [], now(), set(), set()
    day, full = M.days[T], full_names()
    seal = load(ROOT / "ref" / "rules_seal.json", {})
    if seal and hashlib.md5((ROOT / "RULES.md").read_bytes()).hexdigest() != seal["md5"]:
        warn.append("RULES.md is no longer the file that was sealed before the start.")
    t0 = M.days.index(START)
    month_end = lambda t: M.days[t][:7] != M.days[t + 1][:7] if t < T else last_of_month(M.days[t], cal)
    d0 = max(t for t in range(t0 + 1) if month_end(t))                         # the list of the month that the accounts start with
    trade_of = lambda t: FIRST if t == d0 else M.days[t + 1] if t < T else next_session(M.days[t], cal)
    roots, asked = {}, {}

    def inside(t):
        """the shares of the index after the close of session t"""
        if t not in roots:
            q, L = members(M.days[t])
            if (day_of(M.days[t]) - day_of(q)).days > (0 if month_end(t) else 10):
                warn.append(f"The list of the NIFTY 500 used for {M.days[t]} is of {q}.")
            gone = [n for n in L if n not in M.root]
            if gone:
                warn.append(f"In the NIFTY 500 of {q} but not in NSE's price files: {', '.join(gone[:8])}.")
            roots[t], asked[t] = list(dict.fromkeys(M.root[n] for n in L if n in M.root)), q
        return roots[t]

    def row(r, t):
        q = S.at(r, t)
        return dict(name=M.name(r, t), rsi=q["rsi"], strength=q["strength"], high=q["high"], close=q["close"])

    def listed(i, rule, t, held, places):
        """the list of a month-end: made once, then kept"""
        f = ROOT / "lists" / f"{M.days[t]}_{i}.json"
        L, old = pick(S, rule, t, inside(t), held, places or 10), load(f)
        if old is None:
            old = dict(day=M.days[t], account=i, made=f"{made:%Y-%m-%d %H:%M}", trade=trade_of(t), members=asked[t], rows=[row(r, t) for r in L])
            if save:
                put(f, json.dumps(old, indent=1))
                say("list of", M.days[t], i, len(L), "shares:", ",".join(e["name"] for e in old["rows"][:12]))
        elif [e["name"] for e in old["rows"]] != [M.name(r, t) for r in L]:
            warn.append(f"{i}: the list of {M.days[t]} would be different with today's data. The list that was made stays.")
        return old, [M.root[e["name"]] for e in old["rows"]]

    value, a = [], MONEY
    for k, t in enumerate(range(t0, T + 1)):
        if k:
            o, n = read_index(M.days[t - 1]), read_index(M.days[t])
            if o and n:
                a *= n["NIFTY 500"][0] / o["NIFTY 500"][0] + o["NIFTY 500"][1] / 100 / 248
        value.append([M.days[t], round(a, 2)])
    nl = day if month_end(T) and T > d0 else next_list(day, cal)
    res = dict(day=day, start=START, first=FIRST, list0=M.days[d0], money=MONEY, sessions=T - t0, index=value, follow=next_session(day, cal), accounts={})
    for i, (rule, places) in ACCOUNTS.items():
        lists = {}

        def decide(t, held):
            if t <= d0 or not month_end(t):
                return None
            old, L = listed(i, rule, t, held, places)
            lists[t] = old
            return L

        old, L0 = listed(i, rule, d0, [], places)
        lists[d0] = old
        A = account(M, rule, places, t0, T, (FIRST, L0), decide)
        per, held = periods(M, A), [r for r in A["own"] if r not in A["wait"]]
        price = lambda r: float(M.c[M.last(r, T)])
        company = lambda n: full.get(n) or n
        today = pick(S, rule, T, inside(T), held, places or 10)                # what the list would be if it were made now
        place = {r: k + 1 for k, r in enumerate(today)}
        hold = []
        for r, h in A["own"].items():
            v, n, q = h["n"] * price(r), M.name(r, T), S.at(r, T)
            p = v + h["got"] - h["paid"]
            hold.append(dict(name=n, company=company(n), n=h["n"], paid=h["paid"], got=h["got"], price=price(r), value=v, profit=p, pct=p / h["paid"], since=M.days[h["since"]], place=place.get(r), rsi=q["rsi"], waits=r in A["wait"], **per[r, h["since"]]))
        hold.sort(key=lambda e: -e["profit"])
        orders = []
        if A["due"]:                                                           # what is booked next, counted with today's closes
            L = A["due"][1]
            sell, less, more, late, no = plan({r: h["n"] for r, h in A["own"].items()}, A["cash"], L, places, price, lambda r: True)
            line = lambda r, side, n, why: dict(name=M.name(r, T), company=company(M.name(r, T)), side=side, n=int(n), price=price(r), why=why)
            orders = [line(r, "SELL", n, WHY[rule]) for r, n in sell] + [line(r, "SELL", n, "back to its part") for r, n in less] + [line(r, "BUY", n, "added up to its part" if r in A["own"] else "new on the list") for r, n in more]
            orders += [line(r, "NONE", 0, why) for r, why in no]
        months, last = [], (MONEY, MONEY)
        for k in range(1, len(value)):
            if k == len(value) - 1 or value[k][0][:7] != value[k + 1][0][:7]:
                v, b = A["value"][k][1], value[k][1]
                months.append(dict(month=value[k][0][:7], value=v, profit=v - last[0], pct=v / last[0] - 1, index=b / last[1] - 1, open=k == len(value) - 1 and not last_of_month(value[k][0], cal)))
                last = (v, b)
        doubt |= {(M.days[e["t"]], e["name"], e["note"]) for e in A["notes"] if any(w in e["note"] for w in UNCLEAR)}
        watch |= {*A["own"], *today, *(A["due"][1] if A["due"] else [])}
        rows = [dict(row(r, T), company=company(M.name(r, T)), have=r in A["own"]) for r in today]
        res["accounts"][i] = dict(
            rule=rule, places=places, running=A["value"][-1][0] > t0 and bool(A["trades"] or not A["due"]), value=[[M.days[t], round(v, 2), round(c, 2)] for t, v, c in A["value"]], cash=A["cash"], costs=A["costs"],
            list=rows, final=month_end(T) and T in lists, listed=[dict(day=q["day"], made=q["made"], trade=q["trade"], names=[e["name"] for e in q["rows"]]) for q in lists.values()],
            due=dict(trade=A["due"][0] or next_session(day, cal), list=[q["day"] for q in lists.values()][-1]) if A["due"] else None, orders=orders, hold=hold,
            trades=[dict(day=M.days[e["t"]], name=e["name"], side=e["side"], n=int(e["n"]), price=round(e["price"], 4), amount=round(e["amount"], 2), cost=round(e["cost"], 2), why=e["why"]) for e in A["trades"]],
            done=[dict(name=e["name"], since=M.days[e["since"]], day=M.days[e["t"]], days=int(M.cd[e["t"]] - M.cd[e["since"]]), paid=e["paid"], got=e["got"], profit=e["profit"], pct=e["profit"] / e["paid"], **per[e["r"], e["since"]]) for e in A["done"]],
            notes=[dict(day=M.days[e["t"]], name=e["name"], text=e["text"], note=e["note"], before=int(e["before"]), after=int(e["after"]), cash=round(e["cash"], 2)) for e in A["notes"]], months=months)
    for k, e in M.ev.items():                                                  # something unclear in the prices of a share that is on a list or held
        if int(M.r[k]) in watch and M.d[k] > T - 252 and any(w in e["note"] for w in UNCLEAR):
            doubt.add((M.days[M.d[k]], M.names[M.nm[k]], e["note"]))
    warn += [f"{n}, {q}: {x}." for q, n, x in sorted(doubt)]
    res["next"] = dict(list=nl, trade=next_session(nl, cal))
    res["members"] = dict(day=asked[T], count=len(roots[T]))
    res["warn"] = list(dict.fromkeys(warn + S.warn[:5]))
    res["seal"] = seal
    return res


def check_booked(D):
    """trades already booked must come out the same; otherwise nothing is overwritten"""
    f = ROOT / "kept" / "booked.json"
    old = load(f, {})
    for i, o in old.items():
        for k, e in enumerate(o["trades"]):
            n = D["accounts"][i]["trades"][k] if k < len(D["accounts"][i]["trades"]) else None
            if n is None or any(n[x] != e[x] for x in ("day", "name", "side", "n")) or abs(n["price"] - e["price"]) > 1e-3:
                return f"{i}: the new calculation differs from what was booked ({e['day']} {e['side']} {e['n']} {e['name']} at Rs {e['price']}). The booked accounts stay as they were; this needs a look."
        v = {x[0]: x[1] for x in D["accounts"][i]["value"]}
        moved = [x[0] for x in o["value"] if abs(v.get(x[0], -1) - x[1]) > 1]
        if moved:
            say(i, "values corrected by later information from", moved[0], "to", moved[-1])
    put(f, json.dumps({i: dict(trades=a["trades"], value=a["value"]) for i, a in D["accounts"].items()}, indent=0))
    return None


def run(offline=False):
    f, D = ROOT / "kept" / "data.json", None
    last, newest, problem = load(f), kept_days()[-1], None
    silent = None if offline else fetch_members(newest)
    code = [ROOT / n for n in ("core.py", "momentum5.py", "by_hand.csv", "RULES.md", "ref/months.npz")] + [NSE_DIR / "by_hand.csv"]
    if last and last["day"] == newest and last["members"]["day"] == members(newest)[0] and all(f.stat().st_mtime > c.stat().st_mtime for c in code if c.exists()):
        put(ROOT / "result.json", json.dumps(dict(last, checked=f"{now():%Y-%m-%d %H:%M}", problem=None)))                      # nothing new: only the time of the last look changes
        return last, None
    cal = calendar()
    if silent and last and last["day"] < newest and last_of_month(newest, cal) and now() < dt.datetime.fromisoformat(next_session(newest, cal) + "T07:00").replace(tzinfo=IST):
        problem = f"{silent}; the new lists of {newest} wait for it until the next morning"                                     # they are made with the index of that evening
        put(ROOT / "result.json", json.dumps(dict(last, checked=f"{now():%Y-%m-%d %H:%M}", problem=problem)))
        say("waiting:", problem)
        return last, problem
    try:
        D = work()
        if silent:
            D["warn"].insert(0, f"{silent}; the list of {D['members']['day']} is used.")
        bad = check_booked(D)
        if bad and last:
            D, problem = last, bad
        elif bad:
            problem = bad
        else:
            put(f, json.dumps(D))
            put(ROOT / "kept" / f"{D['day']}.json", json.dumps({i: dict(value=a["value"][-1], hold=[[h["name"], h["n"], round(h["value"], 2)] for h in a["hold"]], trades=len(a["trades"])) for i, a in D["accounts"].items()}))
    except Exception as e:  # noqa: BLE001 - the desk keeps the last good numbers and says what happened
        say("FAILED", traceback.format_exc()[-1200:])
        if last is None:
            raise
        D, problem = last, f"The last run did not finish: {type(e).__name__}: {str(e)[:160]}"
    put(ROOT / "result.json", json.dumps(dict(D, checked=f"{now():%Y-%m-%d %H:%M}", problem=problem)))
    say("newest", D["day"], "|", " ".join(f"{i} Rs {a['value'][-1][1]:,.0f} ({len(a['hold'])} shares)" for i, a in D["accounts"].items()), "| problem:" if problem else "| ok", problem or "")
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
