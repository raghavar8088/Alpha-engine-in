"""20 strongest shares, paper account: the calculation (rules: RULES.md). No network, no orders, no files written here.

Market  = NSE's daily prices, renamed companies joined, corporate actions read from NSE's lists
rank    = the list after the close of a session
account = the paper account, worked out from its first day
"""
import csv, io, re, zipfile, datetime as dt
import numpy as np

COLS = ("PREV_CLOSE", "OPEN_PRICE", "HIGH_PRICE", "LOW_PRICE", "CLOSE_PRICE", "AVG_PRICE", "TTL_TRD_QNTY", "TURNOVER_LACS")
SERIES = {"EQ": 1, "BE": 2, "BZ": 3}
PLACES, COMPANIES, MIN_OWN = 20, 200, 253
COST, PER_SALE, SMALL = .0025, 16., 2000.
num = lambda day: (dt.date.fromisoformat(day) - dt.date(1970, 1, 1)).days


# ---------------------------------------------------------------- reading NSE's files
def read_prices(raw):
    """one day of NSE's price file -> {symbol: (series, [previous close, open, high, low, close, average, quantity, value in lakh])}; shares only"""
    L = raw.decode("latin1").splitlines()
    H = [x.strip() for x in L[0].split(",")]
    p = [H.index(c) for c in COLS]
    a, b, R = H.index("SYMBOL"), H.index("SERIES"), {}
    for l in L[1:]:
        f = l.split(",")
        q = SERIES.get(f[b].strip()) if len(f) > b else None
        if not q:
            continue
        try:
            x = [float(f[i]) for i in p]
        except (ValueError, IndexError):
            continue
        s = f[a].strip()
        if min(x[1:7]) > 0 and (s not in R or x[7] > R[s][1][7]):
            R[s] = (q, x)
    return R


def date_of(text):
    for q in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d-%b-%Y", "%d-%b-%y"):
        try:
            return str(dt.datetime.strptime(text.strip(), q).date())
        except ValueError:
            pass
    return None


def read_actions(raw):
    """NSE's list of corporate actions -> {(symbol, ex-date, purpose)}; shares only"""
    out = set()
    for r in csv.reader(io.StringIO(raw.decode("latin1"))):
        if len(r) >= 10 and r[0].strip() in SERIES and date_of(r[6]):
            out.add((r[1].strip(), date_of(r[6]), re.sub(r"\s+", " ", " ".join(r[9:])).strip().upper()))
    return out


def part_of(pr, start):
    """one file of the daily PR zip"""
    z = zipfile.ZipFile(io.BytesIO(pr))
    n = [x for x in z.namelist() if x.lower().startswith(start)]
    if not n:
        raise ValueError(f"no {start} file in NSE's PR zip")
    return z.read(n[0])


def read_companies(pr):
    """{symbol: (name, face value, market cap in Rs crore)} of the companies in the PR zip; funds are left out"""
    f = {r[2].strip() for r in csv.reader(io.StringIO(part_of(pr, "etf").decode("latin1"))) if len(r) > 3}
    out = {}
    for r in csv.reader(io.StringIO(part_of(pr, "mcap").decode("latin1"))):
        if len(r) > 9 and r[2].strip() in SERIES and r[1].strip() not in f:
            try:
                out[r[1].strip()] = (r[3].strip(), float(r[6]), float(r[9]) / 1e7)
            except ValueError:
                pass
    return out


def read_renames(raw):
    out = []
    for r in csv.reader(io.StringIO(raw.decode("latin1"))):
        if len(r) > 3 and date_of(r[3].title()):
            out.append((r[1].strip(), r[2].strip(), date_of(r[3].title())))
    return out


# ---------------------------------------------------------------- what an entry of the list means
MONEY = r"(?:RS|RE|INR)?[\s.]*(\d+(?:\.\d+)?)\s*(?:/-|/|-)?"


def split_bonus(p):
    """[(kind, price factor)] of the splits, bonus issues and consolidations in one entry; factor None = there is one but without a usable ratio"""
    q = re.sub(r"(SPL|SPECIAL|SPCL|SP)\.?[\s-]*(INT|FIN)?[\s.-]*(DIV|DVD|DV)\w*", " ", p.upper())
    out = []
    if "DEBENTURE" not in q and "NCD" not in q:
        m = re.search(r"(?:BONUS|BON|BNS)\D{0,12}?(\d+)\s*:\s*(\d+)", q)
        if m and int(m[1]) and int(m[2]):
            out.append(("bonus", int(m[2]) / (int(m[1]) + int(m[2]))))
        elif re.search(r"\bBONUS|\bBNS\b|\bBON\b", q):
            out.append(("bonus", None))
    for kind, word, more, up in (("split", r"SPLI?T|SPLT|SUB[\s-]*DIV|FVSP|FACE VAL|\bFV\b", r"SPLI?T[A-Z]*|SPLT[A-Z]*|SUB[\s-]*DIV[A-Z]*|FV[A-Z]*|FACE VAL[A-Z]*", False),
                                 ("consolidation", r"CONSOL|CNSL", r"CONSOL|CNSL", True)):
        if re.search(word, q):
            m = re.search(r"(?:" + more + r")[^\d]*?" + MONEY + r"\s*(?:PER SHARE|PER SH|EACH)?\s*(?:TO|-)\s*" + MONEY, q)
            a, b = (float(m[1]), float(m[2])) if m else (0.0, 0.0)
            out.append((kind, b / a if a > 0 and b > 0 and (b > a) == up and a != b else None))
    return out


def rights(p):
    """(new shares, for every ... held, premium) or None"""
    q = p.upper()
    m = re.search(r"(?:RIGHTS?|RGHTS?|RGTS?)\D{0,6}?(\d+)\s*:\s*(\d+)", q)
    if not m or not int(m[1]) or not int(m[2]):
        return None
    x = re.search(r"PRE?M\w*\D{0,10}?(\d+(?:\.\d+)?)", q[m.end():])
    return int(m[1]), int(m[2]), float(x[1]) if x else 0.0


def dividend(p):
    """rupees a share; 0.0 = no dividend; None = there is one but the amount cannot be read"""
    q = re.sub(r"\s+", " ", p.upper().replace(",", " "))
    q = re.sub(r"SUB[\s-]*DIV\w*", "SPLIT", q)
    q = re.sub(r"(?:FV\s*SP\w*|FVSP\w*|SPLI?T\w*|SPLT\w*|FACE VAL\w*|CONSOL\w*|CNSL\w*)[^/+&]*?\d+(?:\.\d+)?\s*(?:/-)?\s*(?:PER SHARE|EACH)?\s*(?:TO|-)\s*(?:RS|RE)?[\s.]*\d+(?:\.\d+)?", " ", q)
    q = re.sub(r"(?:RIGHTS?|RGHTS?|RGTS?)\D{0,6}?\d+\s*:\s*\d+(?:[\s@]*PRE?M\w*\D{0,10}?\d+(?:\.\d+)?)?", " ", q)
    q = re.sub(r"\d+\s*:\s*\d+", " ", q)
    q = re.sub(r"\b\d+\s*(?:ST|ND|RD|TH)\b", " ", q)
    m = re.search(r"DIV|DVD|\bDV|SPDV|INTDV|FNLDV|FINDV", q)
    if not m:
        return 0.0
    q = re.sub(r"\bRE\s*\.\s*(\d{2})\b(?!\.)", r"RE 0.\1", q[m.start():])         # "RE.50" = 50 paise
    if re.search(r"\d\s*(?:%|PERCENT|PCT)", q):
        return None
    x = [float(z) for z in re.findall(r"\d+(?:\.\d+)?|\.\d+", q)]
    return sum(x) if x else None


SCHEME = re.compile(r"DEMERG|DE-MERG|SPIN|HIVE|ARRANG|ARNGMNT")


# ---------------------------------------------------------------- the market
class Market:
    """days: list of sessions; rows: arrays d (session), s (symbol number), ser, x (open, high, low, close, average, quantity, value in lakh)
    actions: {(symbol, ex-date, purpose)}; renames: [(old, new, day)]; face: {symbol: face value}; hand: rows of by_hand.csv"""

    def __init__(M, days, names, d, s, ser, x, actions, renames, face, hand=()):
        M.days, M.names, M.cd, M.warn = list(days), list(names), np.array([num(z) for z in days]), []
        n, ix = len(M.names), {z: i for i, z in enumerate(M.names)}
        first, last = np.full(n, 10 ** 9), np.full(n, -1)
        np.minimum.at(first, s, d)
        np.maximum.at(last, s, d)
        nxt = {}
        for old, new, when in renames:                                           # a renamed company goes on under its new name
            a, b = ix.get(old), ix.get(new)
            if a is not None and b is not None and a != b and first[b] < 10 ** 9 and last[a] >= 0:
                if 0 < M.cd[first[b]] - M.cd[last[a]] <= 12 and abs(num(when) - M.cd[first[b]]) <= 10:
                    nxt[a] = b
        root = np.arange(n)
        for a in range(n):
            r, k = a, 0
            while r in nxt and k < 20:
                r, k = nxt[r], k + 1
            root[a] = r
        o = np.lexsort((d, root[s]))
        M.d, M.nm, M.ser, M.r = d[o].astype(np.int32), s[o].astype(np.int32), ser[o], root[s][o]
        M.o, M.h, M.l, M.c, M.a, M.q, M.to = (x[o, i].astype(float) for i in range(7))
        N = len(o)
        cut = np.flatnonzero(np.r_[True, M.r[1:] != M.r[:-1]]) if N else np.array([], int)
        M.at = {int(M.r[a]): (int(a), int(b)) for a, b in zip(cut, np.r_[cut[1:], N])}
        M.root = {M.names[a]: int(root[a]) for a in range(n)}
        new = np.zeros(N, bool)
        new[cut] = True
        hole = np.zeros(N, bool)
        hole[1:] = ~new[1:] & (M.cd[M.d[1:]] - M.cd[M.d[:-1]] > 30)               # a halt of more than 30 days: the history starts again
        st = np.flatnonzero(new | hole)
        M.start = np.repeat(st, np.diff(np.r_[st, N]))
        M.n = np.arange(N) - M.start + 1                                          # own sessions so far
        M.f, M.ev = np.ones(N), {}
        M._actions(actions, face, hand, new | hole)
        late = np.ones(N + 1)                                                     # product of all later factors of the same share
        for a, b in M.at.values():
            late[a:b] = np.r_[np.cumprod(M.f[a:b][::-1])[::-1][1:], 1.0]
        M.ca = M.c * late[:N]                                                     # closes corrected for splits, bonus issues, rights issues, demergers
        M.cs = np.r_[0.0, np.cumsum(M.to)]

    # ------------------------------------------------ rows
    def row(M, r, t):
        """the row of share r on session t, or None"""
        a, b = M.at[r]
        i = a + int(np.searchsorted(M.d[a:b], t))
        return i if i < b and M.d[i] == t else None

    def last(M, r, t):
        """the last row of share r up to session t"""
        a, b = M.at[r]
        return a + int(np.searchsorted(M.d[a:b], t, "right")) - 1

    def name(M, r, t):
        return M.names[M.nm[max(M.last(r, t), M.at[r][0])]]

    def can(M, r, t):
        """a real price on that session: traded, and not at one single price"""
        i = M.row(r, t)
        return i is not None and M.h[i] > M.l[i]

    # ------------------------------------------------ corporate actions
    def _actions(M, actions, face, hand, fresh):
        ds, by = np.array(M.days), {}
        for s, ex, p in actions:
            if s in M.root and ex > M.days[0]:
                t = int(np.searchsorted(ds, ex))
                a, b = M.at[M.root[s]]
                i = a + int(np.searchsorted(M.d[a:b], t))
                if t < len(ds) and i < b and not fresh[i] and s in (M.names[M.nm[i]], M.names[M.nm[i - 1]]):
                    by.setdefault(i, {}).setdefault(p, s)
        own = {}
        for h in hand:
            t = int(np.searchsorted(ds, h["ex_date"]))
            if h["symbol"] in M.root and t < len(ds):
                a, b = M.at[M.root[h["symbol"]]]
                i = a + int(np.searchsorted(M.d[a:b], t))
                if i < b and i > a:
                    own.setdefault(i, []).append(h)
        for i in sorted(set(by) | set(own)):
            cp, o, txt, note = M.c[i - 1], M.o[i], sorted(by.get(i, {})), []
            k, cash, div, g, seen, rt, scheme, unread = 1.0, 0.0, 0.0, 1.0, set(), None, False, None
            for p in txt:
                for kind, z in split_bonus(p):
                    if z is None:
                        note.append(f"no usable ratio in '{p}'")
                    elif (kind, round(z, 6)) not in seen:                         # a split and a bonus issue on the same day count both
                        seen.add((kind, round(z, 6)))
                        k *= z
                rt = rights(p) or rt
                scheme = scheme or bool(SCHEME.search(p))
                v = dividend(p)
                if v is None:
                    unread = p
                else:
                    div += v
            if unread and not div:
                note.append(f"dividend amount not readable in '{unread}'")
            if (k < .8 or k > 1.25) and abs(np.log(o / cp / k)) > .2:
                note.append(f"the opening price ({o:g} after {cp:g}) does not fit the ratio, not applied")
                k = 1.0
            if rt:
                a, b, prem = rt
                fv = face.get(M.names[M.nm[i]]) or face.get(M.names[M.nm[i - 1]])
                pay = prem + (fv or 0.0)
                p0 = cp * k
                if fv is None:
                    note.append("face value unknown, rights issue counted with the premium only")
                if p0 > pay > 0:
                    z = (b * p0 + a * pay) / (a + b)
                    cash += (p0 - z) / k
                    g *= z / p0
            if scheme:
                p0 = cp * k * g
                if o < .98 * p0:
                    cash += (p0 - o) / k
                    g *= o / p0
                    note.append(f"demerger: the fall in the opening price ({p0:.2f} to {o:g}) counts as the value of the new company")
            for h in own.get(i, []):                                              # written by hand: it replaces what was read
                kind, v = h["kind"].strip(), float(h["value"] or 0)
                if kind == "factor":
                    k, g, cash = v, 1.0, 0.0
                elif kind == "cash":
                    cash, g = v, 1 - v / cp
                elif kind == "dividend":
                    div = v
                elif kind == "ignore":
                    k, g, cash, div = 1.0, 1.0, 0.0, 0.0
                note = [f"by hand: {kind} {h['value']} ({h['source']})"]
            M.f[i] = k * g
            M.ev[i] = dict(k=k, cash=cash, div=div, text=" + ".join(txt), note="; ".join(note))
        q = np.flatnonzero(~fresh & (M.f == 1))
        r = M.o[q] / M.c[q - 1]
        for i, z in zip(q[(r < .78) | (r > 1.35)], r[(r < .78) | (r > 1.35)]):
            i = int(i)
            if i in own:
                continue
            M.f[i] = z
            e = M.ev.setdefault(i, dict(k=1.0, cash=0.0, div=0.0, text="", note=""))
            e["note"] = (e["note"] + "; " if e["note"] else "") + f"opened at {M.o[i]:g} after a close of {M.c[i - 1]:g} and NSE's list has no split, bonus issue or consolidation that fits: please check"
            e["gap"] = True
            if z > 1.35:                                                          # shares put together: the account must not book it as a gain
                e["k"] = float(round(z)) if z > 1.6 and abs(np.log(z / round(z))) < .2 else float(z)

    # ------------------------------------------------ the list
    def rank(M, t, companies=None):
        """after the close of session t: every rising share among the 200 most traded companies, strongest first"""
        i = np.flatnonzero((M.d == t) & (M.ser == 1) & (M.n >= MIN_OWN))
        if companies is not None:
            i = i[[M.names[M.nm[k]] in companies for k in i]] if len(i) else i
        tv = np.array([(M.cs[k + 1] - M.cs[M.start[k] + np.searchsorted(M.d[M.start[k]:k + 1], t - 125)]) / 126 for k in i])
        o = np.argsort(-tv, kind="stable")[:COMPANIES]
        out = []
        for z, k in enumerate(i[o]):
            m = M.ca[k - 199:k + 1].mean()
            if M.ca[k] > m:
                out.append(dict(r=int(M.r[k]), name=M.names[M.nm[k]], score=float(M.ca[k - 21] / M.ca[k - 189] - 1), close=float(M.c[k]), above=float(M.ca[k] / m - 1), traded=float(tv[o[z]]) / 100, place=z + 1,
                                last=float(M.ca[k] / M.ca[k - 21] - 1)))
        out.sort(key=lambda e: -e["score"])                                       # stable: same strength stays in the order of traded value
        return out


# ---------------------------------------------------------------- the account
def account(M, t0, money, lists, last):
    """from the close of session t0 to the close of session last. lists: {session: [shares in the order of the list]}, traded on the session after it"""
    A = dict(cash=float(money), own={}, wait=[], trades=[], notes=[], done=[], value=[(t0, float(money), float(money))], costs=0.0)
    own, wait = A["own"], A["wait"]

    def book(t, r, side, n, p, why):
        """n shares of r at price p"""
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
        for r in list(own):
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
        if t - 1 in lists:
            L = lists[t - 1]
            price = lambda r: float(M.a[M.row(r, t)]) if M.row(r, t) is not None else float(M.c[M.last(r, t)])
            goal = (A["cash"] + sum(h["n"] * price(r) for r, h in own.items())) / PLACES
            for r in list(own):
                if r not in L:
                    if M.can(r, t):
                        book(t, r, "SELL", own[r]["n"], price(r), "no longer on the list")
                    elif r not in wait:
                        wait.append(r)
                elif r in wait:
                    wait.remove(r)
            for r in L:
                if r in own and M.can(r, t):
                    x = own[r]["n"] * price(r) - goal
                    q = min(round(x / price(r)), own[r]["n"]) if x >= SMALL else 0
                    if q > 0:
                        book(t, r, "SELL", q, price(r), "back to 1/20")
            gap = sorted(((goal - (own[r]["n"] * price(r) if r in own else 0.0), -k, r) for k, r in enumerate(L) if M.can(r, t)), reverse=True)
            for r in L:
                if not M.can(r, t) and r not in own:
                    A["notes"].append(dict(t=t, r=r, name=M.name(r, t), text="", note="not bought: no trade or one single price that day", before=0, after=0, cash=0.0))
            for x, _, r in gap:
                if x < SMALL:
                    break
                q = min(round(x / price(r)), int(max(A["cash"], 0.0) / (price(r) * (1 + COST))))
                if q > 0:
                    book(t, r, "BUY", q, price(r), "added up to 1/20" if r in own else "new on the list")
        A["value"].append((t, A["cash"] + sum(h["n"] * float(M.c[M.last(r, t)]) for r, h in own.items()), A["cash"]))
    return A
