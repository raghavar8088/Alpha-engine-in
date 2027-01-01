"""Paper Trades at the price of the signal's own minute (option_paper_desk.py): is an index trade here the desk's trade, whatever the
moment it is written down - and is nothing else changed?

Run:  python backend/tests/option_paper/verify_signal_price.py
Uses the fakes of verify_option_paper.py (no Mongo, no Angel, no network; any order call fails the run)."""

import contextlib
import io
import re
import sys
from datetime import timedelta
from pathlib import Path

src = (Path(__file__).parent / "verify_option_paper.py").read_text(encoding="utf-8")
cut = src.index("# ═══════")
ns: dict = {"__file__": str(Path(__file__).parent / "verify_option_paper.py"), "__name__": "fakes"}
with contextlib.redirect_stdout(io.StringIO()):
    exec(compile(src[:cut], "verify_option_paper.py", "exec"), ns)  # noqa: S102 - this repository's own test fakes
LE, OP, PAPER, CLOCK, check, section, FAILURES = (ns[k] for k in ("LE", "OP", "PAPER", "CLOCK", "check", "section", "FAILURES"))
fresh, at, epoch, quote, index, token_of, run, pos, live_writes = (ns[k] for k in (
    "fresh", "at", "epoch", "quote", "index", "token_of", "run", "pos", "live_writes"))
D = OP.DESK
D.FROM_DAY = ns["DAY"]                          # the fakes' day, 17 Dec 2026
DAY = ns["DAY"]


def start():
    fresh()
    D._first_seen.clear()
    D.last.update(at=None, wide=None, changed=0, held_back=None)


def signal(acct, side, entry, stop, target, t, mkt="NIFTY"):
    _id = f"{acct}|{mkt}|{mkt}|{t}|{side}"
    PAPER.premium_trades.docs.append({"_id": _id, "acct": acct, "mkt": mkt, "book": f"{acct}|{mkt}", "sym": mkt, "side": side, "date": DAY,
                                      "variant": "V0", "entry_t": t, "entry": entry, "stop": stop, "target": target, "open": True, "qty": 130.0,
                                      "reason": None, "setup": "TEST"})
    return _id


def option(_id, sym, px, t, last=None):
    acct, mkt = _id.split("|")[:2]
    PAPER.premium_trades.docs.append({"_id": _id + "_IXO", "of": _id, "acct": acct, "mkt": mkt + "_IXO", "book": f"{acct}|{mkt}_IXO", "sym": sym,
                                      "side": 1, "date": DAY, "variant": "V0", "entry_t": t, "entry": px, "exit": None, "exit_t": None, "open": True,
                                      "qty": 0, "paper_qty": 130.0, "last": last, "reason": None})


def ends(_id, px, t, why):
    for d in PAPER.premium_trades.docs:
        if d["_id"] in (_id, _id + "_IXO"):
            d.update(open=False, reason=why, exit_t=t, exit=px if d["_id"].endswith("_IXO") else 1.0)


def one():
    return (pos("AX-03|NIFTY") or [{}])[0]


def ist(x):
    return LE._aware(x).astimezone(LE.IST).strftime("%H:%M")


SYM, TS = "NIFTY 22DEC26 25650 PE", "NIFTY22DEC2625650PE"

section("SEEN SIX MINUTES LATE, BOUGHT AT THE SIGNAL'S MINUTE")
start()
i = signal("AX-03", -1, 25663.45, 25754.45, 25600.0, epoch("10:08"))
option(i, SYM, 118.55, epoch("10:09"), last=126.0)
at("10:15")
index("NIFTY", 25640.0)
quote(TS, 131.0, bid=130.5, ask=131.5)
run(OP.tick())
p = one()
check("one trade, in the desk's option, at the price of 10:09 and not at 10:15's offer of 131.50", len(pos()) == 1 and p["entry_price"] == 118.55
      and p["contract"]["tradingsymbol"] == TS and ist(p["opened_at"]) == "10:09" and p["qty"] == 65, (p["entry_price"], ist(p["opened_at"])))
check("marked at the live price of now", p["ltp"] == 131.0 and p["unrealized_pnl"] == round((130.5 - 118.55) * 65, 2), p["unrealized_pnl"])
check("what buying only now would have cost is kept", p["own"]["entry_price"] == 131.5)
sm = run(OP.summary())
check("the list of signals shows the signal's own time and price", [(ist(OP.datetime.fromisoformat(d["at"])), d["price"], d["decision"]) for d in sm["decisions"]]
      == [("10:09", 118.55, "taken")], sm["decisions"])
run(OP.tick())
run(D.sync(OP, CLOCK["t"], wide=True))
check("passes again and again: still one trade, one decision", len(pos()) == 1 and len(OP.state_coll.docs) == 1)

section("OUT: AT ONCE ON THE LIVE PRICE, THEN AT THE DESK'S OWN EXIT")
at("10:20", sec=10)
index("NIFTY", 25599.0)                                # at the target
quote(TS, 150.0, bid=149.5, ask=150.5)
run(OP.tick())
p = one()
check("NIFTY at the target: closed on this page within one pass, at the live bid", p["status"] == "CLOSED" and p["exit_price"] == 149.5
      and p["exit_reason"] == "target" and p["provisional"] is True)
run(OP.tick())
check("the desk has not written it yet: it stays closed", one()["status"] == "CLOSED" and one()["exit_price"] == 149.5)
ends(i, 148.20, epoch("10:21"), "target")
at("10:26")
run(OP.tick())
p = one()
fin = LE._charges("BUY", 118.55, 148.20, 65)
check("the desk's exit: its price, its time, Angel's charges at 1 lot", p["exit_price"] == 148.20 and ist(p["closed_at"]) == "10:21"
      and p["realized_pnl"] == fin["realized_pnl"] and p["provisional"] is False and p["exit_reason"] == "paper_target", (p["exit_price"], p["realized_pnl"]))
check("the live exit is kept beside it", p["own"]["exit_price"] == 149.5 and p["own"]["entry_price"] == 131.5)
before = OP.positions_coll.writes
run(OP.tick())
run(D.sync(OP, CLOCK["t"], wide=True))
check("nothing left to change: nothing written", OP.positions_coll.writes == before)
a = next(s for s in run(OP.summary())["strategies"] if s["book"] == "AX-03|NIFTY")
check("the account counts it once", a["trades"] == 1 and a["net_pnl"] == fin["realized_pnl"] and a["open"] == 0)

section("TRADES THE PAGE USED TO MISS")
start()
i = signal("UP-01", -1, 25600.0, 25660.0, 25580.0, epoch("09:16"))
option(i, SYM, 100.0, epoch("09:16"))
ends(i, 112.0, epoch("09:17"), "target")
at("09:22")
run(OP.tick())
p = (pos("UP-01|NIFTY") or [{}])[0]
check("over within a minute, before the desk had written it down: it is here, with its result", p.get("status") == "CLOSED"
      and p.get("realized_pnl") == LE._charges("BUY", 100.0, 112.0, 65)["realized_pnl"] and ist(p["closed_at"]) == "09:17", p.get("realized_pnl"))

section("THE PAGE WAS WRONG: THE DESK STILL HOLDS IT")
start()
i = signal("AX-03", -1, 25663.45, 25754.45, 25600.0, epoch("10:08"))
option(i, SYM, 118.55, epoch("10:09"))
at("10:15")
index("NIFTY", 25599.0)
quote(TS, 150.0)
run(OP.tick())
check("closed on a live print at the target", one()["status"] == "CLOSED")
index("NIFTY", 25640.0)
at("10:30")
run(OP.tick())
check("15 minutes later: still waiting for the desk", one()["status"] == "CLOSED")
at("10:42")
run(OP.tick())
p = one()
check("27 minutes later the desk still holds it: open again, at the same buying price", p["status"] == "OPEN" and p["entry_price"] == 118.55
      and p["realized_pnl"] is None and p["exit_price"] is None)
ends(i, 90.0, epoch("11:00"), "stop")
at("11:05")
run(OP.tick())
check("and ends with the desk", one()["status"] == "CLOSED" and one()["exit_price"] == 90.0 and ist(one()["closed_at"]) == "11:00")

section("NO PRICE AT THE DESK YET")
start()
i = signal("AX-03", -1, 25663.45, 25754.45, 25600.0, epoch("10:08"))
at("10:15")
index("NIFTY", 25660.0)
quote(TS, 120.0, bid=119.5, ask=120.5)
run(OP.tick())
check("it waits a moment for the desk's option price", pos() == [] and OP.state_coll.docs == [])
CLOCK["t"] += timedelta(seconds=95)
run(OP.tick())
p = one()
check("none after 90 seconds: taken the old way, at the live offer", p.get("entry_price") == 120.5 and not p.get("desk"))
option(i, SYM, 110.0, epoch("10:09"))
run(OP.tick())
p = one()
check("the desk's price comes later: it is set to it, what it had paid is kept", p["entry_price"] == 110.0 and p["desk"] is True and p["status"] == "OPEN"
      and p["own"]["entry_price"] == 120.5 and p["premium"] == 7150.0 and len(pos()) == 1)

section("TAKEN BACK BY THE DESK")
start()
ids = []
for n, acct in enumerate(("AX-03", "FP-01", "TS-02", "UP-01")):
    ids.append(signal(acct, -1, 25663.45, 25754.45, 25600.0, epoch("10:08") + 60 * n))
    option(ids[-1], SYM, 118.55, epoch("10:09") + 60 * n)
at("10:20")
index("NIFTY", 25660.0)
quote(TS, 120.0)
run(OP.tick())
PAPER.premium_trades.docs = [d for d in PAPER.premium_trades.docs if not d["_id"].startswith("AX-03")]
run(OP.tick())
check("a record missing for a moment (the desk rewrites its day): nothing happens", one()["status"] == "OPEN")
at("10:25", sec=30)
run(OP.tick())
sm = run(OP.summary())
check("missing for five minutes: taken back here too, in no sum and no list", one()["status"] == D.REMOVED and sm["totals"]["open"] == 3
      and all(r["acct"] != "AX-03" for r in run(OP.positions())) and run(OP.account_cash("AX-03|NIFTY")) == 50_000)
i = signal("AX-03", -1, 25663.45, 25754.45, 25600.0, epoch("10:08"))
option(i, SYM, 118.55, epoch("10:09"))
run(OP.tick())
check("the desk has it again: so has this page, once", one()["status"] == "OPEN" and len(pos("AX-03|NIFTY")) == 1)
PAPER.premium_trades.docs = []
run(OP.tick())
at("10:40")
run(OP.tick())
check("everything gone at once is a desk in trouble: no trade is taken back", sum(p["status"] == D.REMOVED for p in pos()) == 0 and D.last["held_back"])

section("MONEY, OLD TRADES, AND WHAT MUST NOT CHANGE")
start()
OP.positions_coll.docs.append({"_id": "op|old", "paper_id": "old", "book": "AX-03|NIFTY", "acct": "AX-03", "status": "CLOSED", "leg": "BUY", "entry_price": 1.0,
                               "qty": 65, "realized_pnl": -45_000.0, "closed_on": "2026-12-16", "opened_on": "2026-12-16"})
i = signal("AX-03", -1, 25663.45, 25754.45, 25600.0, epoch("10:08"))
option(i, SYM, 118.55, epoch("10:09"))
at("10:15")
run(OP.tick())
run(OP.tick())
d = OP.state_coll.docs
check("an account that cannot pay the premium is not given the trade, and says so once", len(pos()) == 1 and len(d) == 1 and d[0]["decision"].startswith("needs Rs"), d)
run(D.sync(OP, CLOCK["t"], wide=True))
check("a trade from before the first day stays exactly as it was", pos()[0]["realized_pnl"] == -45_000.0 and "gone_since" not in pos()[0] and "desk" not in pos()[0])

start()
D.FROM_DAY = "2026-12-18"
i = signal("AX-03", -1, 25663.45, 25754.45, 25600.0, epoch("10:08"))
option(i, SYM, 118.55, epoch("10:09"))
at("10:15")
index("NIFTY", 25660.0)
quote(TS, 120.0, bid=119.5, ask=120.5)
run(OP.tick())
check("before its first day: the old way, unchanged", one()["entry_price"] == 120.5 and not one().get("desk") and one().get("provisional") is None)
D.FROM_DAY = DAY

start()
name = LE.PICKS_BY_BOOK["ns_10m_40|NIFTY_SCALP"].name
ns["scalp_pos"]("ns_10m_40", name, 25650, "CE", 100.0, "09:59", sec=30)
quote("NIFTY22DEC2625650CE", 101.0, bid=100.5, ask=101.5)
run(OP.tick())
p = pos("ns_10m_40|NIFTY_SCALP")[0]
check("the scalping strategies: untouched, at the live offer", p["entry_price"] == 101.5 and not p.get("desk"))

start()
i = signal("AX-03", -1, 25663.45, 25754.45, 25600.0, epoch("10:08"))
option(i, SYM, 118.55, epoch("10:09"))
at("10:15")
index("NIFTY", 25660.0)
quote(TS, 120.0)
run(OP.tick())
saved, LE._paper_db = LE._paper_db, lambda: None
index("NIFTY", 25760.0)                                 # through the stop
run(OP.tick())
LE._paper_db = saved
check("the desk's database unreadable: the position is still watched and closed on the live price", one()["status"] == "CLOSED" and one()["exit_reason"] == "stop")
ANGEL = ns["ANGEL"]
check("no order, cancel or account call to Angel, and no write to the live desk", ANGEL.forbidden == [] and live_writes() == 0)
text = Path(D.__file__).read_text(encoding="utf-8")
check("it cannot order, and it never writes the Premium desk's records", not any(w in text for w in ("placeOrder", "_send(", "close_all"))
      and not re.search(r"premium_trades\.(insert|update|delete|replace)", text))

section("A STRATEGY OPEN OVER THE CLOSE OF THE APP")
start()
i = signal("TS-02", -1, 25663.45, 25754.45, 25500.0, epoch("14:20"))
option(i, SYM, 118.55, epoch("14:20"))
at("14:30")
index("NIFTY", 25660.0)
quote(TS, 120.0)
run(OP.tick())
at("15:12")
run(OP.tick())
p = pos("TS-02|NIFTY")[0]
check("15:12: closed on the live bid, until the desk's own exit", p["status"] == "CLOSED" and p["exit_reason"] == "square_off" and p["provisional"])
ends(i, 117.0, epoch("15:15"), "time")
at("17:45")
run(D.sync(OP, CLOCK["t"], wide=True))
p = pos("TS-02|NIFTY")[0]
check("after the close the desk's 15:15 price is its exit", p["exit_price"] == 117.0 and ist(p["closed_at"]) == "15:15" and p["exit_reason"] == "paper_time")

print()
if FAILURES:
    print("FAILED:", len(FAILURES))
    for f in FAILURES:
        print("  -", f)
    sys.exit(1)
print("ALL PASSED")
