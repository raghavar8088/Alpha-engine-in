"""Telegram Live Trading Indian Option (REAL MONEY): is the right contract found, and are the charges right?

Run:  python backend/tests/telegram_live/verify_contracts.py [Angel's own list as a file]

No Mongo and no network: a list in Angel's format is written to a temporary file and read by the loader's real process; the
collection is an in-memory fake. With Angel's own list as an argument every contract of it is checked as well.
"""

import asyncio
import json
import os
import random
import sys
import tempfile
import time
import types
import zlib
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "instrument_search"))
for p in ("broker-clients", "shared", "backtesting-service"):
    sys.path.insert(0, str(ROOT / p))
from _stub_infra import stub_infra  # noqa: E402

stub_infra()
try:
    import pymongo  # noqa: F401
except ImportError:
    sys.modules["pymongo"] = types.ModuleType("pymongo")
    sys.modules["pymongo"].ReplaceOne = lambda q, d, upsert=False: types.SimpleNamespace(_filter=q, _doc=d)

import app.services.telegram_live_contracts as TC  # noqa: E402

FAILURES: list[str] = []
IST = TC.IST


def check(label, ok, detail=""):
    print(f"  {'PASS' if ok else 'FAIL'}  {label}{(' - ' + str(detail)) if detail != '' and not ok else ''}")
    if not ok:
        FAILURES.append(label)


def section(title):
    print(f"\n{title}\n{'-' * len(title)}")


# ── fakes ────────────────────────────────────────────────────────────────────────────────────────────────────────────


class FakeColl:
    def __init__(self):
        self.docs, self.fail = {}, False

    async def find_one(self, q):
        d = self.docs.get(q["_id"])
        return dict(d) if d else None

    def find(self, q):
        async def gen():
            for d in list(self.docs.values()):
                if d.get("batch") == q["batch"]:
                    yield dict(d)
        return gen()

    async def bulk_write(self, ops, ordered=True):
        if self.fail:
            raise OSError("Mongo is away")
        for o in ops:
            self.docs[o._filter["_id"]] = dict(o._doc)

    async def replace_one(self, q, d, upsert=False):
        self.docs[q["_id"]] = dict(d)

    async def delete_many(self, q):
        self.docs = {k: d for k, d in self.docs.items() if d.get("batch") == q["batch"]["$ne"]}


CLOCK = {"t": datetime(2027, 1, 4, 8, 30, tzinfo=IST)}
TC._ist = lambda: CLOCK["t"]
TC._mono = lambda: CLOCK["t"].timestamp()
COLL = TC.contracts_coll = FakeColl()
LOADS = {"n": 0}
_real_load = TC._load


async def _counted(today):
    LOADS["n"] += 1
    return await _real_load(today)


TC._load = _counted


def at(day, hhmm):
    CLOCK["t"] = datetime.fromisoformat(f"{day}T{hhmm}:00").replace(tzinfo=IST)


def restart():
    TC._use({}, {})
    TC._error, TC._next_try = None, 0.0


MON = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()
TOKEN = iter(range(30000, 10 ** 7))


def raw(name, expiry, strike, kind, exch="NFO", inst="OPTIDX", lot=65, tick="5.000000", freeze="1801"):
    """one row in Angel's format; NSE and BSE write the symbol differently"""
    d = date.fromisoformat(expiry)
    mark = f"{d.day:02d}{MON[d.month - 1]}{d.year % 100}" if exch == "NFO" else f"{d.year % 100}{MON[d.month - 1]}{d.day:02d}"
    return {"token": str(next(TOKEN)), "symbol": f"{name}{mark}{strike:g}{kind}", "name": name,
            "expiry": f"{d.day:02d}{MON[d.month - 1]}{d.year}", "strike": f"{strike * 100:.6f}", "lotsize": str(lot),
            "instrumenttype": inst, "exch_seg": exch, "tick_size": tick, "freeze_qty": freeze, "is_cas_enabled": False}


WEEK_N = ["2027-01-05", "2027-01-12", "2027-01-19", "2027-01-25", "2027-02-02", "2027-02-23", "2027-12-28"]
MONTHLY = ["2027-01-25", "2027-02-23", "2027-03-30"]
WEEK_S = ["2027-01-07", "2027-01-14", "2027-01-21", "2027-01-28", "2027-02-25"]


def make_list(path, when, drop=(), cut=0, only=None, extra=()):
    """Angel's list in small: what the desk needs between what it must leave out; `when` = its time on Angel's server"""
    rows = [{"token": "99926000", "symbol": "Nifty 50", "name": "NIFTY", "expiry": "", "strike": "0.000000",
             "lotsize": "1", "instrumenttype": "AMXIDX", "exch_seg": "NSE", "tick_size": "0.000000", "freeze_qty": "0"}]

    def add(name, expiries, strikes, **kw):
        rows.extend(raw(name, e, k, o, **kw) for e in expiries for k in strikes for o in ("CE", "PE"))
    add("NIFTY", WEEK_N, range(23500, 26800, 50))
    add("BANKNIFTY", MONTHLY, range(58000, 65000, 100), lot=30, freeze="601")
    add("SENSEX", WEEK_S, range(78000, 86000, 100), exch="BFO", lot=25, freeze="1000")
    add("SENSEX50", WEEK_S, range(24000, 25000, 50), exch="BFO", lot=75, freeze="1800")
    for n, lot in (("M&M", 200), ("BAJAJ-AUTO", 75), ("360ONE", 500), ("INDIGO", 150)):
        add(n, MONTHLY, range(2000, 6000, 50), inst="OPTSTK", lot=lot, freeze=str(lot * 30 + 1))
    add("GAIL", MONTHLY, [160, 162.5, 165], inst="OPTSTK", lot=3550, tick="1.000000", freeze="142001")
    for i in range(110):
        add(f"SHARE{i:03d}", MONTHLY, range(100, 124), inst="OPTSTK", lot=500, freeze="20001")
    add("INDIGO", MONTHLY, range(5000, 5600, 50), exch="BFO", inst="OPTSTK", lot=150)      # BSE's share options: not used
    add("NIFTY", ["2026-12-29"], range(25000, 25300, 50))                                 # an expiry that is over
    rows += [raw("NIFTY", "2027-01-05", 25000, "XX", inst="FUTIDX"), raw("GOLDM", "2027-02-15", 129800, "CE", exch="NCO", inst="OPTFUT")]
    rows = [r for r in rows + list(extra) if r["name"] not in drop]
    random.Random(7).shuffle(rows)
    if only:
        rows = rows[:only]
    write(path, rows, when, cut)
    return rows


def write(path, rows, when, cut=0):
    text = json.dumps(rows, separators=(",", ":"))
    Path(path).write_text(text[:len(text) - cut] if cut else text, encoding="utf-8")
    t = datetime.fromisoformat(when).replace(tzinfo=IST).timestamp()
    os.utime(path, (t, t))


def call(u, k, o, **expiry):
    return {"kind": "call", "underlying": u, "strike": float(k), "option_type": o, "expiry": expiry or None}


def days(got):
    return [c["expiry"] for c in got[0]]


# ── the checks ───────────────────────────────────────────────────────────────────────────────────────────────────────


async def loading(path):
    section("The morning's load")
    url = TC.URL = Path(path).as_uri()
    rows = make_list(path, "2027-01-04T08:00:06")
    at("2027-01-04", "08:30")
    check("nothing is loaded at the start", not TC.status()["ok"] and TC.candidates(call("NIFTY", 25000, "CE"), "2027-01-04")[1])
    t = time.time()
    s = await TC.refresh()
    want = [r for r in rows if r["exch_seg"] == "NFO" and r["instrumenttype"] in ("OPTIDX", "OPTSTK") and "DEC2026" not in r["expiry"]
            or r["exch_seg"] == "BFO" and r["name"] == "SENSEX"]
    check("loaded and good for today", s["ok"] and s["day"] == "2027-01-04" and s["error"] is None and not s["note"], s)
    check("every option of NSE and of SENSEX, nothing else", s["count"] == len(want), f"{s['count']} of {len(want)}")
    print(f"        {s['count']:,} contracts in {time.time() - t:.1f} s")
    check("BSE's share options and SENSEX50 are left out", "SENSEX50" not in TC.underlyings() and TC.lookup("INDIGO", "2027-01-25", 5300, "PE")["exchange"] == "NFO")
    check("an expiry that is over is not listed", TC.expiries("NIFTY") == WEEK_N, TC.expiries("NIFTY"))
    c = TC.lookup("SENSEX", "2027-01-07", 81300, "CE")
    r = next(r for r in rows if r["name"] == "SENSEX" and r["expiry"] == "07JAN2027" and r["strike"] == "8130000.000000" and r["symbol"].endswith("CE"))
    check("a SENSEX contract: Angel's own symbol and code, rupees not paise",
          c == {"tradingsymbol": r["symbol"], "token": r["token"], "exchange": "BFO", "underlying": "SENSEX", "expiry": "2027-01-07",
                "strike": 81300.0, "option_type": "CE", "lot_size": 25, "tick_size": 0.05, "freeze_qty": 1000}, c)
    c = TC.lookup("gail ", "2027-01-25", 162.5, "pe")
    check("a half strike, a price step of one paisa", c and c["strike"] == 162.5 and c["tick_size"] == 0.01 and c["lot_size"] == 3550, c)
    check("NSE's largest order is one less than the list says", TC.lookup("NIFTY", "2027-01-05", 25000, "CE")["freeze_qty"] == 1800)
    check("names with signs", all(TC.lookup(n, "2027-01-25", 3400, "PE") for n in ("M&M", "BAJAJ-AUTO", "360ONE")))
    check("an unknown name, strike or day gives nothing", TC.lookup("NOPE", "2027-01-25", 1, "CE") is None
          and TC.lookup("NIFTY", "2027-01-05", 79200, "PE") is None and TC.lookup("NIFTY", "2027-01-06", 25000, "CE") is None)

    section("No second download the same day")
    n = LOADS["n"]
    for hhmm in ("08:31", "09:15", "15:29", "23:59"):
        at("2027-01-04", hhmm)
        await TC.refresh()
    check("four more calls, no download", LOADS["n"] == n and TC.status()["ok"])
    await TC.refresh(force=True)
    check("force downloads again", LOADS["n"] == n + 1 and TC.status()["ok"])

    section("The next mornings")
    at("2027-01-05", "07:55")
    s = await TC.refresh()
    check("before 8:05 the old list stays, and is not today's", not s["ok"] and LOADS["n"] == n + 1 and TC.lookup("NIFTY", "2027-01-05", 25000, "CE"))
    at("2027-01-05", "08:05")
    s = await TC.refresh()
    check("8:05, Angel has not renewed it: not today's, and it says so", not s["ok"] and LOADS["n"] == n + 2 and "04 Jan 2027" in (s["note"] or ""), s)
    at("2027-01-05", "08:14")
    await TC.refresh()
    check("no new try inside 10 minutes", LOADS["n"] == n + 2)
    make_list(path, "2027-01-05T08:12:00")
    at("2027-01-05", "08:16")
    s = await TC.refresh()
    check("10 minutes later it is there", s["ok"] and not s["note"] and LOADS["n"] == n + 3, s)
    at("2027-01-06", "09:02")
    check("another day without a new list: not ok at 9:02", not (await TC.refresh())["ok"])
    at("2027-01-06", "09:12")
    s = await TC.refresh()
    check("from 9:10 yesterday's list is taken, with a note", s["ok"] and "05 Jan 2027" in (s["note"] or ""), s)
    at("2027-01-14", "09:20")
    s = await TC.refresh()
    check("a list of nine days ago is never good", not s["ok"] and s["note"], s)
    restart()
    COLL.docs.clear()
    at("2027-01-07", "06:30")
    s = await TC.refresh()
    check("first start before 8:05: a list to look at, not today's", not s["ok"] and s["count"] > 0 and s["day"] == "2027-01-06", s)
    make_list(path, "2027-01-07T08:00:05")
    at("2027-01-07", "08:06")
    check("and today's at 8:06", (await TC.refresh())["ok"])

    section("A bad download never replaces a good list")
    good, saved = TC.status()["count"], dict(COLL.docs)
    token = TC.lookup("SENSEX", "2027-01-14", 81300, "CE")["token"]
    at("2027-01-08", "08:10")
    bad = {"cut off in the middle": dict(cut=900_000), "only the last bracket is missing": dict(cut=1), "no SENSEX in it": dict(drop=("SENSEX",)),
           "a small part of it": dict(only=4000)}
    for what, kw in bad.items():
        make_list(path, "2027-01-08T08:00:05", **kw)
        CLOCK["t"] += timedelta(minutes=11)
        s = await TC.refresh()
        check(f"{what}: refused", not s["ok"] and s["error"] and s["count"] == good and s["day"] == "2027-01-07"
              and TC.lookup("SENSEX", "2027-01-14", 81300, "CE")["token"] == token and COLL.docs == saved, s)
        print(f"        {s['error']}")
    for what, u in (("no such file", url + ".gone"), ("a page instead of the list", url)):
        if u == url:
            Path(path).write_text("<html>Service unavailable</html>")
        TC.URL = u
        CLOCK["t"] += timedelta(minutes=11)
        s = await TC.refresh()
        check(f"{what}: refused", not s["ok"] and s["error"] and s["count"] == good, s)
        print(f"        {s['error']}")
    TC.URL = url
    make_list(path, "2027-01-08T08:00:05")
    TC.LOAD_TIMEOUT_S = 0.01
    CLOCK["t"] += timedelta(minutes=11)
    s = await TC.refresh()
    check("too slow: stopped, refused", not s["ok"] and "did not arrive" in (s["error"] or "") and s["count"] == good, s)
    TC.LOAD_TIMEOUT_S = 90.0
    n = LOADS["n"]
    await TC.refresh()
    check("and the next try waits", LOADS["n"] == n)
    CLOCK["t"] += timedelta(minutes=11)
    await asyncio.gather(TC.refresh(), TC.refresh())
    check("then it is good again, and two calls at once load once", TC.status()["ok"] and TC.status()["error"] is None and LOADS["n"] == n + 1, TC.status())

    section("Two contracts that cannot be told apart")
    rows = make_list(path, "2027-01-08T08:00:05", extra=[raw("NIFTY", "2027-01-12", 25000, "CE"),
                                                         raw("INDIGO", "2027-02-23", 5300, "PE", inst="OPTSTK", lot=150, freeze="4501")])
    find = lambda name, expiry, strike, kind: next(r for r in rows if r["name"] == name and r["expiry"] == expiry and r["symbol"].endswith(kind)
                                                   and float(r["strike"]) == strike * 100)
    find("SENSEX", "14JAN2027", 81300, "CE")["token"] = find("BANKNIFTY", "23FEB2027", 64000, "CE")["token"]
    write(path, rows, "2027-01-08T08:00:05")
    await TC.refresh(force=True)
    check("a contract that stands twice in the list is never given", TC.status()["ok"] and TC.lookup("NIFTY", "2027-01-12", 25000, "CE") is None
          and TC.lookup("INDIGO", "2027-02-23", 5300, "PE") is None and TC.lookup("NIFTY", "2027-01-12", 25000, "PE"))
    check("nor two contracts with one code", TC.lookup("SENSEX", "2027-01-14", 81300, "CE") is None and TC.lookup("BANKNIFTY", "2027-02-23", 64000, "CE") is None
          and TC.lookup("SENSEX", "2027-01-14", 81300, "PE"))

    section("Restart")
    make_list(path, "2027-01-08T08:00:05")
    await TC.refresh(force=True)
    before, n = (TC.status(), TC.lookup("M&M", "2027-02-23", 3400, "PE")), LOADS["n"]
    restart()
    check("the saved list is back without a download", await TC.ensure() and TC.status() == before[0]
          and TC.lookup("M&M", "2027-02-23", 3400, "PE") == before[1] and (await TC.refresh())["ok"] and LOADS["n"] == n, TC.status())
    restart()
    gone = COLL.docs.pop("M&M")
    check("a half-written copy is not used", not await TC.ensure() and not TC.status()["ok"])
    COLL.docs["M&M"] = {**gone, "batch": "another"}
    check("nor a mixed one", not await TC.ensure())
    check("then it is downloaded again", (await TC.refresh())["ok"] and LOADS["n"] == n + 1)
    COLL.fail = True
    restart()
    COLL.docs.clear()
    check("Mongo away: the list works from memory", (await TC.refresh())["ok"] and TC.lookup("NIFTY", "2027-01-12", 25000, "CE"))
    COLL.fail = False


def book(u, exchange, expiries, strikes, lot):
    rows = {e: [[float(k), o, str(next(TOKEN)), f"{u}-{e}-{k}{o}", lot, 0.05, 1800] for k in strikes for o in ("CE", "PE")] for e in expiries}
    return {"exchange": exchange, "rows": sum(map(len, rows.values())), "packed": zlib.compress(json.dumps(rows).encode())}


def choosing():
    section("Which contract does a call mean? (autumn 2026)")
    nifty = ["2026-09-22", "2026-09-29", "2026-10-06", "2026-10-13", "2026-10-19", "2026-10-27", "2026-11-03", "2026-11-23", "2026-12-01", "2026-12-08",
             "2026-12-15", "2026-12-22", "2026-12-29", "2027-01-05", "2027-01-25", "2027-06-29"]
    sensex = ["2026-09-17", "2026-09-24", "2026-10-01", "2026-10-08", "2026-10-15", "2026-10-22", "2026-10-29", "2026-11-26"]
    monthly = ["2026-09-29", "2026-10-27", "2026-11-23", "2026-12-29", "2027-01-25"]
    TC._use({"NIFTY": book("NIFTY", "NFO", nifty, range(22000, 26500, 50), 65), "SENSEX": book("SENSEX", "BFO", sensex, range(70000, 86000, 100), 20),
             "BANKNIFTY": book("BANKNIFTY", "NFO", monthly, range(52000, 65000, 100), 30), "DRREDDY": book("DRREDDY", "NFO", monthly, range(1100, 1500, 10), 625),
             "M&M": book("M&M", "NFO", monthly, range(3000, 3800, 20), 200)}, {"day": "2026-12-16"})
    C = TC.candidates
    got = C(call("SENSEX", 74500, "PE", date="2026-09-17"), "2026-09-22")
    check("17 SEP written on 22 SEP: the nearest one, loose", days(got) == ["2026-09-24"] and got[2] and not got[1], got)
    got = C(call("SENSEX", 73100, "PE", date="2026-09-17"), "2026-09-30")
    check("17 SEP written on 30 SEP: 1 OCT, loose", days(got) == ["2026-10-01"] and got[2], got)
    got = C(call("NIFTY", 25000, "CE", date="2026-12-22"), "2026-12-22")
    check("22TH DECEMBER on that very day: that day", days(got) == ["2026-12-22"] and not got[2], got)
    got = C(call("NIFTY", 25600, "CE", date="2026-12-22"), "2026-12-17")
    check("a named day is the only choice", days(got) == ["2026-12-22"] and not got[2], got)
    got = C(call("BANKNIFTY", 63600, "PE", date="2026-11-23"), "2026-11-20")
    check("23TH NOVEMBER for BANKNIFTY", days(got) == ["2026-11-23"] and not got[2], got)
    got = C(call("NIFTY", 25000, "CE", date="2026-12-23"), "2026-12-17")
    check("one day beside the expiry: the nearest day, loose", days(got) == ["2026-12-22"] and got[2], got)
    got = C(call("NIFTY", 25000, "CE", date="2026-12-23"), "2026-12-23")
    check("but never a day that is over", days(got) == ["2026-12-29"] and got[2], got)
    got = C(call("NIFTY", 22500, "CE", month="2026-10"), "2026-10-21")
    check("OCTOBER EXPIRY: the last of October, not the next week", days(got) == ["2026-10-27"] and not got[2], got)
    got = C(call("SENSEX", 73800, "CE", month="2026-10"), "2026-10-29")
    check("OCTOBER EXPIRY on its last day", days(got) == ["2026-10-29"] and not got[2], got)
    got = C(call("NIFTY", 23000, "CE", month="2026-10"), "2026-10-30")
    check("OCTOBER EXPIRY when October is over: the nearest, loose", days(got) == ["2026-11-03"] and got[2], got)
    got = C(call("DRREDDY", 1310, "PE", month="2026-11"), "2026-10-27")
    check("NOV series of a share", days(got) == ["2026-11-23"] and not got[2], got)
    got = C(call("NIFTY", 25000, "PE"), "2026-12-15")
    check("no day named, on an expiry day: today and the next", days(got) == ["2026-12-15", "2026-12-22"] and not got[2], got)
    got = C(call("NIFTY", 25000, "PE"), "2026-12-16")
    check("no day named: the next two", days(got) == ["2026-12-22", "2026-12-29"], got)
    got = C(call("M&M", 3400, "PE"), "2026-12-02")
    check("a share: this month and the next", days(got) == ["2026-12-29", "2027-01-25"] and got[0][0]["lot_size"] == 200, got)
    got = C(call("NIFTY", 79200, "PE"), "2026-11-05")
    check("NIFTY 79200 PE (a SENSEX strike): none, with a reason", got[0] == [] and "79200" in got[1] and not got[2], got)
    print(f"        {got[1]}")
    got = C(call("NIFTY", 79200, "PE", date="2026-11-03"), "2026-11-02")
    check("the same with a day named", got[0] == [] and "3 Nov 2026" in got[1], got)
    print(f"        {got[1]}")
    got = C(call("NIFTY", 79200, "PE", date="2026-11-04"), "2026-11-02")
    check("the same with a wrong day", got[0] == [] and got[1], got)
    for u in ("SENSEN", "", None, "BANKEX"):
        got = C(call(u, 81900, "PE"), "2026-11-16")
        check(f"the name {u!r}: none, with a reason", got[0] == [] and got[1], got)
    TC._use({"BANKNIFTY": book("BANKNIFTY", "NFO", ["2026-12-29", "2027-06-29"], [60000], 30)}, {"day": "2026-12-16"})
    got = C(call("BANKNIFTY", 60000, "CE"), "2026-12-16")
    check("an expiry half a year away is never offered for a call without a day", days(got) == ["2026-12-29"], got)
    TC._use({"NIFTY": {"exchange": "NFO", "rows": 1, "packed": b"broken"}}, {"day": "2026-12-16"})
    check("an unreadable copy gives no contract and no crash", C(call("NIFTY", 25000, "CE"), "2026-12-16")[0] == [] and TC.expiries("NIFTY") == [])


def fees():
    section("Charges")
    from app.services.angel_fees import option_round_trip
    from tradingai_shared.option_fees import GST, option_leg
    for px, out, qty in ((240.0, 255.5, 65), (1.35, 0.05, 1300), (487.3, 12.0, 600)):
        a, b = TC.charges("NFO", px, [(out, qty)], qty)["total"], option_round_trip(px, out, qty, 1).total
        check(f"NSE, {qty} bought at {px} and sold at {out}: Rs {a}, the same as the app's own", abs(a - b) < 0.011, b)

    def bse(px, qty, sell):                                                           # index_auto._order_fees, written out again
        f, ex = option_leg(px, qty, sell), px * qty * 0.000325
        return f["brokerage"] + f["stt"] + ex + f["sebi"] + f["stamp"] + GST * (f["brokerage"] + ex + f["sebi"])
    got = TC.charges("BFO", 470.0, [(500.0, 25)], 25)
    check(f"BSE, one lot of SENSEX at 470 sold at 500: Rs {got['total']}", abs(got["total"] - bse(470, 25, False) - bse(500, 25, True)) < 0.03, got)
    check("BSE's exchange rate, not NSE's", abs(got["breakdown"]["exchange_txn"] - 970 * 25 * 0.000325) < 0.006, got)
    one, three = TC.charges("NFO", 100.0, [(110.0, 195)], 195), TC.charges("NFO", 100.0, [(110.0, 65), (110.0, 65), (110.0, 65)], 195)
    check("each part sold is one more order: Rs 20 and its tax", abs(three["total"] - one["total"] - 2 * 23.6) < 0.011 and three["breakdown"]["orders"] == 4, (one, three))
    two = TC.charges("NFO", 100.0, [(110.0, 195)], 195, buy_orders=2)
    check("two buying orders", abs(two["total"] - one["total"] - 23.6) < 0.011)
    got = TC.charges("NFO", 100.0, [], 65)
    check("bought and nothing sold yet: no tax on a sale", got["breakdown"]["stt"] == 0 and got["breakdown"]["orders"] == 1 and got["total"] > 23.6, got)
    got = TC.charges("NFO", 100.0, [(0.0, 65)], 65)
    check("sold at 0: two orders, no tax on the sale", got["breakdown"]["stt"] == 0 and got["breakdown"]["orders"] == 2 and 47.2 < got["total"] < 51, got)
    check("the parts add up", all(abs(x["total"] - sum(v for k, v in x["breakdown"].items() if k != "orders")) < 0.04 for x in (one, three, two)))


def real_list(path):
    section("Angel's own list")
    rows = json.loads(Path(path).read_text(encoding="utf-8"))
    day = datetime.fromtimestamp(os.path.getmtime(path), IST).date().isoformat()
    TC.URL = Path(path).resolve().as_uri()
    at(day, "09:20")
    restart()
    COLL.docs.clear()
    t = time.time()
    s = asyncio.run(TC.refresh(force=True))
    print(f"        {s['count']:,} contracts of {len(TC.underlyings())} underlyings in {time.time() - t:.1f} s; Mongo: {len(COLL.docs)} documents, "
          f"together {sum(len(d.get('packed', b'')) for d in COLL.docs.values()) / 1e6:.2f} MB, the largest "
          f"{max(len(d.get('packed', b'')) for d in COLL.docs.values()) / 1000:.0f} KB")
    check("loaded", s["ok"] and not s["error"], s)
    wrong = n = 0
    for r in rows:
        if not (r["exch_seg"] == "NFO" and r["instrumenttype"] in ("OPTIDX", "OPTSTK") or r["exch_seg"] == "BFO" and r["instrumenttype"] == "OPTIDX"
                and r["name"] in TC.BSE_INDICES):
            continue
        e = f"{r['expiry'][5:]}-{MON.index(r['expiry'][2:5]) + 1:02d}-{r['expiry'][:2]}"
        if e < day:
            continue
        n += 1
        c = TC.lookup(r["name"], e, float(r["strike"]) / 100, r["symbol"][-2:])
        if not c or (c["token"], c["tradingsymbol"], c["exchange"], c["lot_size"]) != (r["token"], r["symbol"], r["exch_seg"], int(r["lotsize"])):
            wrong += 1
    check(f"all {n:,} found again with their own code, symbol and lot size", n == s["count"] and not wrong, (n, wrong))
    for u in ("NIFTY", "BANKNIFTY", "SENSEX", "BANKEX", "MIDCPNIFTY", "FINNIFTY", "INDIGO", "M&M", "HEROMOTOCO"):
        E = [e for e in TC.expiries(u) if e >= day]
        k = sorted({k for k, _ in TC._book(u)[E[0]]} & {k for k, _ in TC._book(u)[E[1]]})
        got = TC.candidates(call(u, k[len(k) // 2], "CE"), day)
        check(f"{u}: {' or '.join(c['tradingsymbol'] for c in got[0])}, lot {got[0][0]['lot_size']}", days(got) == E[:2], got)
    got = TC.candidates(call("NIFTY", 79200, "PE"), day)
    check("NIFTY 79200 PE is refused", not got[0] and got[1], got)


def main():
    with tempfile.TemporaryDirectory() as tmp:
        asyncio.run(loading(os.path.join(tmp, "list.json")))
    choosing()
    fees()
    if len(sys.argv) > 1:
        TC._lock = asyncio.Lock()
        real_list(sys.argv[1])
    print(f"\n{'ALL CHECKS PASSED' if not FAILURES else f'{len(FAILURES)} FAILED: ' + '; '.join(FAILURES)}")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    import logging
    logging.disable(logging.CRITICAL)
    sys.exit(main())
