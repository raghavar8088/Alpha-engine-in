"""What two columns of the Premium Strategies leaderboards need of single trades (2 Jan 2027, the owner's ask): the T-stat the sum of the squared
results, "Profit without top 5 trades" the five biggest winners. The tabs' own files have both (pack.py). Here they are worked out for the accounts
whose records are somewhere else, one small file a list:

    o_t970 to o_t977   Backtested Results, paper trading: Options & F&O, Crypto, Gold, Equity intraday; the strategies, then their versions
    o_t978             the NB versions (o_t979: the YV versions, which also have no gross profit, loss and weeks in the desk's answer)

It only reads what those jobs have written. Their finished trades change once a day: a list is worked out again only when its seal is another one.
Today's trades are in the file the page reads anyway."""
import base64
import datetime
import gzip
import json
import os

import pack

PAPER = {"in_options": (0, "o_t970", "o_t971"), "crypto": (200, "o_t972", "o_t973"), "gold": (300, "o_t974", "o_t975"), "in_equity": (100, "o_t976", "o_t977")}
NB, YV = "o_t978", "o_t979"


def file_of(base, name):
    """btKits.ts hundred(): the three newer lists share the folder, each with its own hundred of numbers."""
    if not base:
        return f"{name}.bin"
    if name == "status":
        return f"o_t{base + 99}.bin"
    s, what = name.split("_")
    return f"{s}_t{base + (98 if what == 'now' else 97 if what == 'hist' else int(what[1:]))}.bin"


def load(path):
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return json.load(f)


def old_seal(path):
    try:
        return load(path).get("seal")
    except (OSError, ValueError, EOFError):
        return None


class Sums:
    """{account: closed trades, their sum, the sum of their squares, the five biggest winners}"""

    def __init__(self):
        self.by = {}

    def add(self, key, p):
        x = self.by.setdefault(key, [0, 0.0, 0.0, []])
        x[0] += 1
        x[1] += p
        x[2] += p * p
        if p > 0:
            x[3] = pack.biggest(x[3] + [p])

    def columns(self, c, key):
        for a, p, held, skip in zip(c["a"], c["p"], c["h"], c.get("skip") or [0] * len(c["a"])):
            if not skip and held >= 0:
                self.add(key(a), p)

    def out(self):
        return {str(k): [pack.num(x[2]), *map(pack.num, x[3])] for k, x in self.by.items()}


def paper(folder, base, which, seal, shards):
    """One list's finished trades. None: the files are not of one moment (the job is writing them): the next run tries again."""
    hist = load(os.path.join(folder, file_of(base, f"{which}_hist")))
    if hist["seal"] != seal:
        return None
    s = Sums()
    for n in range(shards):
        path = os.path.join(folder, file_of(base, f"{which}_t{n}"))
        if os.path.isfile(path):
            s.columns(load(path), int)
    for a, (n, pnl) in enumerate(zip(hist["trades"], hist["pnl"])):
        x = s.by.get(a, (0, 0.0))
        if x[0] != n or off(x[1], pnl, n):
            return None
    return {"v": 1, "seal": seal, "x": s.out()}


def off(a, b, trades):
    """Two sums of the same trades differ by no more than the rounding of each trade to whole rupees."""
    return abs(a - b) > max(1, trades / 2)


def packed(db, name):
    d = db.premium_trades.find_one({"acct": f"NBV|{name}"}, {"setup": 1})
    return json.loads(gzip.decompress(base64.b64decode(d["setup"]))) if d and d.get("setup") else None


def nb(db, hist):
    s = Sums()
    for d in db.premium_trades.find({"acct": {"$regex": r"^NBV\|NB-"}}, {"acct": 1, "setup": 1}):
        who = d["acct"].split("|")[1]
        s.columns(json.loads(gzip.decompress(base64.b64decode(d["setup"]))), lambda a, who=who: f"{who}|{a}")
    if sum(x[0] for x in s.by.values()) != sum(hist["trades"]) or off(sum(x[1] for x in s.by.values()), sum(hist["pnl"]), sum(hist["trades"])):
        return None
    return {"v": 1, "seal": hist["seal"], "x": s.out()}


def week(date):
    d = datetime.date.fromisoformat(date)
    return (d - datetime.timedelta(days=d.weekday())).isoformat()


def yv(db):
    """{account: [closed trades, rupees won, rupees lost, weeks in profit, weeks, the sum of the squares, the biggest winners]}"""
    s, more = Sums(), {}
    for t in db.premium_trades.find({"acct": {"$regex": r"^YV-\d+-V"}}, {"_id": 0, "acct": 1, "date": 1, "pnl": 1, "open": 1, "skip": 1}).sort("acct", 1):
        if t.get("skip") or t.get("open") or not t.get("date"):
            continue
        p = t.get("pnl") or 0.0
        s.add(t["acct"], p)
        m = more.setdefault(t["acct"], [0.0, 0.0, {}])
        m[0] += max(p, 0.0)
        m[1] += max(-p, 0.0)
        w = week(t["date"])
        m[2][w] = m[2].get(w, 0.0) + p
    return {"v": 1, "x": {k: [s.by[k][0], pack.num(won), pack.num(lost), sum(p > 0 for p in ws.values()), len(ws), *v] for k, v in s.out().items() for won, lost, ws in [more[k]]}}


def write_all(db, folder, write, at=0):
    """Last, and on its own, as the one-lot files: whatever goes wrong here, the tabs' files are written already."""
    done, wrong = 0, []

    def put(name, x):
        write(os.path.join(folder, f"{name}.bin"), gzip.compress(json.dumps({**x, "at": int(at)}, separators=(",", ":"), allow_nan=False).encode("utf-8"), 6))

    for kit, (base, *names) in PAPER.items():
        for which, name in zip("ov", names):
            try:
                st = load(os.path.join(folder, file_of(base, "status")))
                seal = st["seal"][which]
                if old_seal(os.path.join(folder, f"{name}.bin")) == seal:
                    continue
                x = paper(folder, base, which, seal, st["shards"][which])
                if x:
                    put(name, x)
                    done += 1
                else:
                    wrong.append(f"{kit} {which} waits")
            except Exception as e:      # noqa: BLE001
                wrong.append(f"{kit} {which}: {type(e).__name__}: {e}")
    try:
        hist = packed(db, "hist")
        if hist and old_seal(os.path.join(folder, f"{NB}.bin")) != hist["seal"]:
            x = nb(db, hist)
            if x:
                put(NB, x)
                done += 1
            else:
                wrong.append("NB waits")
    except Exception as e:      # noqa: BLE001
        wrong.append(f"NB: {type(e).__name__}: {e}")
    try:
        put(YV, yv(db))
    except Exception as e:      # noqa: BLE001
        wrong.append(f"YV: {type(e).__name__}: {e}")
    return f"factors {done + 1} lists written{', ' + '; '.join(wrong) if wrong else ''}"
