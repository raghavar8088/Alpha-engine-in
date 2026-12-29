"""AX-03 at the touch, and the fast exit (app/services/option_live_fast.py): off changes nothing, shadow sends nothing, on buys a
signal once, and an exit priced again after two seconds never sells more than the position.

Run:  python backend/tests/option_live/verify_fast_ax03.py

The fakes (collections, the small Angel exchange, the clock) are those of verify_option_live.py: its part above the first
test is run here. The index feed is the app's own IndexFeed with its own TokenState, given prices by hand. No Mongo, no
Angel, no network. In the last part Angel is an exchange with time in it: answers take time, cancels arrive late or never,
its books show a fill late, and it refuses more than one order book a second, as the real one does.
"""

import random
from pathlib import Path

_FAKES = Path(__file__).resolve().parent / "verify_option_live.py"
_head, _mark, _ = _FAKES.read_text(encoding="utf-8").partition("# ═══")
assert _mark and "class FakeAngel" in _head, "verify_option_live.py no longer starts with the fakes"
exec(compile(_head, str(_FAKES), "exec"), globals())  # noqa: S102 - our own test file, in the same folder

import app.services.angel_stream as AS  # noqa: E402
import app.services.option_live_fast as FAST  # noqa: E402
from app.services import desk_switches as SW  # noqa: E402
from app.services.index_intraday.feed import IndexFeed  # noqa: E402

AS.time = types.SimpleNamespace(time=lambda: CLOCK["t"].timestamp())      # a price's receive stamp = this test's clock
FAST._feed = lambda: FEED
FAST.RETRY_S = 0.0
LOOP = asyncio.new_event_loop()
BOOK, DAY = "AX-03|NIFTY", "2026-12-14"
HI, LO = 25700.0, 25600.0
CE, PE = "NIFTY15DEC2625700CE", "NIFTY15DEC2625600PE"
FEED = IndexFeed()


def run(coro):
    """One loop for the whole file: these tests make ten passes a second over hours of market time."""
    return LOOP.run_until_complete(coro)


def now_s():
    return CLOCK["t"].timestamp()


def price(px, delay=0.1, rest=True):
    """An index price arrives now, stamped by the exchange `delay` s ago; Angel's quote shows the same unless rest=False."""
    d = FEED.__dict__.setdefault("day_px", {"o": px, "h": px, "l": px})
    d["h"], d["l"] = max(d["h"], px), min(d["l"], px)
    FEED.states["NIFTY"].on_tick({"exch_ms": int((now_s() - delay) * 1000), "ltp": px, "open": d["o"], "high": d["h"],
                                  "low": d["l"], "prev_close": 25650.0, "cum_vol": 0})
    if rest:
        index("NIFTY", px)


def close_minutes():
    FEED.states["NIFTY"].close_through(int(now_s()) // 60 * 60)


def new_process():
    """A restart: what this module and the feed had in memory is gone, the database stays."""
    global FEED
    FEED = IndexFeed()
    FAST._watches.clear()
    FAST._orders.clear()
    FAST._rows.update(at=-1e9, rows=[])
    FAST._days.clear()
    FAST._said.clear()
    FAST._modes, FAST._modes_at = {}, -1e9
    OL._broker_at = -1e9
    OL._waiting.clear()


def begin(mode="off", fast_exit=False, on_=True, lots=2, until="09:59", day=DAY, skip=()):
    """The morning up to `until`: the range 9:30-9:59 is 25600 to 25700, the price then 25650. The watch has looked once."""
    fresh()
    new_process()
    FAST.fast_coll = FakeCollection()
    SW.desk_switches_collection = FakeCollection()
    SW._invalidate()
    if on_:
        on(BOOK, lots)
    if mode != "off" or fast_exit:
        run(FAST.set_fast(BOOK, fast=mode, fast_exit=fast_exit))
    quote(CE, 120.0)
    quote(PE, 110.0)
    minutes("09:15", until, day=day, skip=skip)
    if mode != "off":
        run(FAST.entry_pass())


def minutes(a, b, px=25650.0, day=DAY, skip=()):
    """Whole minutes a..b (b not included) at one price; the range's high at 9:35, its low at 9:45."""
    t, end = epoch(a, day), epoch(b, day)
    while t < end:
        hhmm = datetime.fromtimestamp(t, IST).strftime("%H:%M")
        if hhmm not in skip:
            for sec, p in ((1, px), (30, HI if hhmm == "09:35" else LO if hhmm == "09:45" else px), (55, px)):
                CLOCK["t"] = datetime.fromtimestamp(t + sec, IST)
                price(p)
        t += 60
        CLOCK["t"] = datetime.fromtimestamp(t, IST)
        close_minutes()


def drive(seconds, px=None, desk=False, orders=False, every=1.0, step=0.1):
    """Time runs, `step` s at a time (a long wait: 1.0): a price every `every` s, this module's passes, and the desk's own
    tick every 10 s."""
    end = round((now_s() + seconds) * 10)
    a = round(now_s() * 10)                                         # tenths of a second, whole numbers
    while a < end:
        advance(step)
        a, b = round(now_s() * 10), a

        def due(period, at_=0):
            return (a - at_) // period != (b - at_) // period
        if px is not None and due(round(every * 10), 1):
            price(px)
        if due(10, 4):
            close_minutes()
        if FAST._modes:
            run(FAST.entry_pass())
            if orders:
                run(FAST.order_pass())
        if desk and due(100, 50):
            run(OL.tick())


def watch():
    return FAST._watches.get(BOOK)


def rec():
    return next((dict(d) for d in FAST.fast_coll.docs if d["_id"] == f"{DAY}|{BOOK}"), {})


def buys():
    return [p for p in ANGEL.sent() if p["transactiontype"] == "BUY"]


def sells():
    return [p for p in ANGEL.sent() if p["transactiontype"] == "SELL"]


def paper_long(hhmm="10:05", entry=HI + 1, **k):
    return paper("AX-03", "NIFTY", "NIFTY", 1, entry, LO, entry + 25, epoch(hhmm), **k)


def paper_short(hhmm="10:05", entry=LO - 1, **k):
    return paper("AX-03", "NIFTY", "NIFTY", -1, entry, HI, entry - 25, epoch(hhmm), **k)


def claims():
    return sorted(d["_id"] for d in OL.state_coll.docs)


# ═══════════════════════════════════════════════════════════════════════════════════════════════════════════════════
section("OFF: THE DEFAULT, AND NOTHING CHANGES")

fresh()
new_process()
FAST.fast_coll = FakeCollection()
m = run(FAST.read_modes())
check("every strategy is off, and its fast exit is off", set(m) == {p.book for p in OL.PICKS}
      and all(v == {"fast": "off", "fast_exit": False} for v in m.values()))
on(BOOK, 2)
check("switching the strategy on, and its lots, leave it off", run(FAST.read_modes())[BOOK] == {"fast": "off",
                                                                                                "fast_exit": False})
check("the desk's own settings keep their form", set(run(OL.settings_map())[BOOK]) == {"on", "lots", "updated_at"})
OL.settings_coll.docs[0].update(fast="yes", fast_exit="on")
check("a value nobody can set by the page is read as off", run(FAST.read_modes())[BOOK] == {"fast": "off",
                                                                                           "fast_exit": False})


async def sleeping_loop():
    """The module's own loop with everything off, for a while of real time."""
    reads, real = [], FAST.read_modes

    async def counted():
        reads.append(1)
        return await real()
    FAST.read_modes, FAST.START_DELAY_S, FAST.SETTINGS_EVERY_S = counted, 0.0, 0.01
    task = asyncio.create_task(FAST.loop())
    await asyncio.sleep(0.25)
    asleep = len(reads), task.done(), len(FAST.fast_coll.docs) + len(ANGEL.posts) + len(claims())
    FAST.read_modes = real
    await FAST.set_fast(BOOK, fast="shadow")
    await asyncio.sleep(0.05)
    awake = len(FAST._watches)
    await FAST.set_fast(BOOK, fast="off")
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)
    return asleep, awake


begin("off", until="10:06")
(asleep, awake) = run(sleeping_loop())
FAST.START_DELAY_S, FAST.SETTINGS_EVERY_S = 20.0, 60.0
check("while all is off the loop reads its settings once and sleeps; nothing is written or sent", asleep == (1, False, 0), asleep)
check("a change on the page wakes it at once", awake == 1, awake)

begin("off", until="10:05")
price(HI + 2)
drive(20, HI + 2, desk=True)
check("a touch with it off: no order, no record", ANGEL.posts == [] and FAST.fast_coll.docs == [] and claims() == [])
pid = paper_long()
drive(20, HI + 2, desk=True)
check("the paper desk's record is copied, as before", len(buys()) == 1 and claims() == [f"copy|{pid}"], claims())
check("the position has no field of the fast path", not {"fast", "paper_grace_s"} & set(positions()[0]))

section("THE RULE: THE FIRST TOUCH OF THE 9:30-10:00 RANGE")

begin("shadow", until="10:05")
advance(0.1)
run(FAST.entry_pass())
w = watch()
check("the range is known: 9:30 to 9:59, high and low", (w.hi, w.lo, w.state) == (HI, LO, "armed"), (w.hi, w.lo, w.state))
drive(5, HI - 0.05)
check("0.05 under the level is no touch", w.state == "armed" and w.touch is None and rec().get("state") == "armed")
drive(1, HI)
check("at the level it is: the order rests at the level itself", w.state == "done" and rec()["state"] == "shadow", rec())
t = rec()["trade"]
check("the paper desk's own numbers and id", t["id"] == f"AX-03|NIFTY|NIFTY|{epoch('10:05')}|1" and t["entry"] == HI + 1
      and t["stop"] == LO and t["target"] == HI + 26 and t["setup"] == "AX03_RANGE_LONG" and t["date"] == DAY, t)
begin("shadow", until="10:07")
drive(3, 25650.0)
drive(1, LO - 0.05)
t = rec()["trade"]
check("a short: under the low, stop at the high, 25 points down", t["side"] == -1 and t["entry"] == LO - 1 and
      t["stop"] == HI and t["target"] == LO - 26 and t["id"].endswith(f"|{epoch('10:07')}|-1"), t)
begin("shadow", until="10:07")
drive(0.1)
price(HI + 7)
drive(0.3)
check("a minute that opens beyond the level enters at its open", rec()["trade"]["entry"] == HI + 8, rec().get("trade"))

begin("shadow", until="10:00")
FAST._watches.clear()
at("09:59", sec=20)
drive(39.5)
at("10:00")
drive(0.4, HI + 1)
check("the first price after 10:00 counts", rec().get("state") == "shadow" and rec()["touch"]["minute"] == "10:00", rec())
begin("shadow", until="09:59")
drive(20, HI + 5)
check("before 10:00 nothing is bought", watch().state == "before" and watch().touch is None)

section("SHADOW: WRITTEN DOWN, NOTHING SENT")

begin("shadow", until="10:05")
drive(3, 25680.0)
price(HI + 2)
drive(0.2)
r = rec()
check("the touch is written within a tenth of a second", r["state"] == "shadow" and r["touch"]["price_age_s"] <= 0.11, r["touch"])
check("with what would be bought: contract, bid, offer, limit, the lots of today", (
    r["plan"]["tradingsymbol"], r["plan"]["bid"], r["plan"]["ask"], r["plan"]["limit"], r["plan"]["lots"],
    r["plan"]["qty"]) == (CE, 119.5, 120.5, 122.95, 2, 130), r["plan"])
check("and the money check", r["plan"]["premium"] == round(122.95 * 130, 2) and r["plan"]["available"] == 100000.0)
quote(CE, 126.0)
drive(12, HI + 2, desk=True)
check("the option's price 1, 3 and 10 seconds later", [x["after_s"] for x in rec()["after"]] == [1.0, 3.0, 10.0]
      and rec()["after"][0]["ask"] == 126.5, rec()["after"])
check("NO order, NO cancel, NO claim, nothing in the desk's own log", ANGEL.posts == [] and claims() == [] and positions() == []
      and {d["kind"] for d in OL.events_coll.docs} == {"setting"})
pid = paper_long()
drive(20, HI + 2, desk=True)
r = rec()
check("the copy buys the paper trade as always", len(buys()) == 1 and claims() == [f"copy|{pid}"]
      and "fast" not in positions()[0])
check("the paper desk's record is compared: the same trade", r["paper"]["same"] is True and r["paper"]["differs"] is None
      and r["paper"]["id"] == pid, r["paper"])
check("and what the copy really paid", r["real"]["tradingsymbol"] == CE and r["real"]["qty"] == 130, r.get("real"))
drive(70, HI + 2, desk=True)
check("the finished minute confirms the touch", rec()["minute"] == {"confirmed": True, "note": None}, rec().get("minute"))
check("the price stream is measured", rec()["stream"]["prices"] > 0 and rec()["stream"]["between_two"])
begin("shadow", on_=False, until="10:05")
drive(1, HI)
check("a strategy that is switched off: the record says nothing would be bought", rec()["state"] == "shadow"
      and rec()["why"] == "No strategy is switched on." and rec()["plan"]["tradingsymbol"] is None, rec()["why"])

section("ON: ONE ORDER, AT THE TOUCH")

begin("on", until="10:05")
drive(3, 25680.0)
price(HI + 2)
seen = CLOCK["t"]
drive(0.2)
o = buys()
check("one real order at once: the ATM call, 2 lots, 2% over the offer, a LIMIT", len(o) == 1 and (
    o[0]["tradingsymbol"], o[0]["quantity"], o[0]["price"], o[0]["ordertype"], o[0]["producttype"]) == (
    CE, "130", "122.95", "LIMIT", "INTRADAY"), o)
p = positions()[0]
pid = f"AX-03|NIFTY|NIFTY|{epoch('10:05')}|1"
check("under the paper desk's id, claimed before the order", p["paper_id"] == pid and p["fast"] is True
      and claims() == [f"copy|{pid}", f"early|{BOOK}|{DAY}"], claims())
check("the record has the order", rec()["state"] == "ordered" and rec()["order"]["answer"] == "placed", rec())
drive(1.5, HI + 2, orders=True)
check("the fill is seen a second later, not ten", positions()[0]["status"] == "OPEN"
      and (positions()[0]["filled_at"] - seen.astimezone(timezone.utc)).total_seconds() <= 1.2, positions()[0].get("filled_at"))
drive(330, HI + 3, desk=True, orders=True, step=1.0)
check("5.5 minutes without the paper desk's record: the position stays", positions()[0]["status"] == "OPEN"
      and len(ANGEL.sent()) == 1)
paper_long(entry=HI + 1)
drive(30, HI + 3, desk=True, orders=True)
p = positions()[0]
check("THE PAPER RECORD LATER: NO SECOND ORDER", len(ANGEL.sent()) == 1 and len(positions()) == 1)
check("the position now follows it by the usual rules", p["paper_grace_s"] is None and p["paper_id"] == pid
      and p["paper"]["target"] == HI + 26)
PAPER.premium_trades.docs.clear()
drive(290, HI + 3, desk=True, orders=True, step=1.0)
check("gone from the paper desk: five minutes, as for every position", positions()[0]["status"] == "OPEN")
drive(30, HI + 3, desk=True, orders=True)
check("then it is sold", positions()[0]["exit_reason"] == "paper_gone" and len(sells()) == 1)

begin("on", until="10:05")
drive(1, HI + 2, orders=True)
drive(1500, HI + 3, desk=True, orders=True, step=1.0)
check("a record that never comes: held 25 minutes", positions()[0]["status"] == "OPEN" and sells() == [])
drive(40, HI + 3, desk=True, orders=True)
check("then sold, once", positions()[0]["exit_reason"] == "paper_gone" and len(sells()) == 1 and len(buys()) == 1)
check("and the record says so", rec()["paper"]["id"] is None, rec().get("paper"))

section("ONE SIGNAL, BOTH WAYS: NEVER TWO ORDERS")

begin("on", until="10:05")
paper_long()
index("NIFTY", HI + 2)
run(OL.tick())
check("the copy came first", len(buys()) == 1)
drive(5, 25680.0)
drive(5, HI + 2, desk=True)
check("the touch then buys nothing and says why", len(buys()) == 1 and rec()["state"] == "aside"
      and "had the day's signal first" in rec()["why"], rec().get("why"))


class Yielding(FakeAngel):
    """Gives the other coroutine a turn inside every call."""

    async def full_quote(self, req):
        await asyncio.sleep(0)
        return await super().full_quote(req)

    async def funds(self):
        await asyncio.sleep(0)
        return await super().funds()

    async def _post(self, path, payload):
        await asyncio.sleep(0)
        out = await super()._post(path, payload)
        await asyncio.sleep(0)
        return out


def yielding(coll):
    for name in ("find_one", "update_one", "insert_one"):
        def wrap(f):
            async def g(*a, **k):
                await asyncio.sleep(0)
                return await f(*a, **k)
            return g
        setattr(coll, name, wrap(getattr(coll, name)))


def same_moment(order, minute="10:05"):
    """The paper desk's record is there in the very moment of the touch: the copy and the touch run together."""
    global ANGEL
    begin("on", until="10:05")
    old, ANGEL = ANGEL, Yielding()
    ANGEL.quotes = old.quotes
    OL.angel_client = ANGEL
    for c in (OL.state_coll, OL.positions_coll, OL.settings_coll):
        yielding(c)
    drive(1, 25680.0)
    paper_long(minute)
    price(HI + 2)

    async def both():
        jobs = {"copy": OL.tick, "touch": FAST.entry_pass}
        await asyncio.gather(*[jobs[k]() for k in order])
    run(both())
    drive(15, HI + 2, desk=True, orders=True)
    return len(buys()), len(positions())


check("both at the same moment, the copy a step ahead: one order", same_moment(("copy", "touch")) == (1, 1))
check("both at the same moment, the touch a step ahead: one order", same_moment(("touch", "copy")) == (1, 1))
check("the same with a paper record of another minute", same_moment(("touch", "copy"), "10:03") == (1, 1)
      and same_moment(("copy", "touch"), "10:03") == (1, 1))

begin("on", until="10:05")
drive(1, HI + 2, orders=True)
other = paper_long("10:06", entry=HI + 1.5)
drive(30, HI + 3, desk=True, orders=True)
p = positions()[0]
check("the paper desk writes it for another minute: no second order, the position follows that trade", len(buys()) == 1
      and p["paper_id"] == other and p["paper"]["entry"] == HI + 1.5 and f"copy|{other}" in claims(), claims())
check("and the page's decision says why", "bought at the touch" in run(OL.state_coll.find_one({"_id": f"copy|{other}"}))["decision"])

begin("on", until="10:05")
drive(1, HI + 2, orders=True)
other = paper_short("10:07")
drive(30, HI + 3, desk=True, orders=True)
p = positions()[0]
check("the paper desk went the other way: sold, and no second purchase that day", len(buys()) == 1 and len(sells()) == 1
      and p["status"] == "CLOSED" and p["exit_reason"] == "paper_other_side", (p["status"], p.get("exit_reason")))

begin("on", until="10:05")
ANGEL.mode = "open"
drive(1, HI + 2, orders=True)
drive(45, HI + 3, desk=True, orders=True)
check("an entry that is not filled in 30 s is cancelled and given up", positions()[0]["status"] == "VOID"
      and len(ANGEL.sent("cancelOrder")) == 1)
ANGEL.mode = "complete"
paper_long()
drive(30, HI + 3, desk=True, orders=True)
check("the paper record later does not order it again, as today", len(buys()) == 1)

section("FALSE TOUCHES")

begin("on", until="10:05")
drive(3, 25680.0)
late = now_s()
FEED.states["NIFTY"].on_tick({"exch_ms": int((epoch("10:04") + 59) * 1000), "ltp": HI + 9, "open": 25650.0, "high": HI + 9,
                              "low": LO, "prev_close": 25650.0, "cum_vol": 0})
drive(0.5)
check("a late price of a minute that is over counts for nobody, as in the paper desk's minutes",
      watch().state == "armed" and ANGEL.posts == [])
begin("on", until="10:05")
drive(3, 25680.0)
price(HI + 2)
price(LO - 2)
drive(1)
check("both levels in one minute: no order, the paper rule takes no trade that day", ANGEL.posts == []
      and rec()["state"] == "both" and "both levels" in rec()["why"], rec().get("why"))
begin("on", until="10:05")
drive(1, HI + 1, orders=True)
check("bought at the touch", len(buys()) == 1)
drive(30, 25690.0, desk=True, orders=True)
FEED.candle_day = CLOCK["t"].date()            # Angel's own candle replaces the minute and does not reach the level
drive(40, 25690.0, desk=True, orders=True)
FEED.candles["NIFTY"][epoch("10:05")] = (25690.0, HI - 0.5, 25680.0, 25690.0, 0.0)
FEED.last_backfill["NIFTY"] = now_s()
watch().minute_read = False
drive(5, 25690.0, desk=True, orders=True)
check("the finished minute does not confirm it: back to the desk's rule for a missing paper trade",
      rec()["minute"]["confirmed"] is False and positions()[0]["paper_grace_s"] is None, rec().get("minute"))
drive(310, 25690.0, desk=True, orders=True, step=1.0)
check("sold after its five minutes", positions()[0]["exit_reason"] == "paper_gone" and len(sells()) == 1)
begin("on", until="10:05")
drive(2, 25680.0)
FEED.connected_since = now_s()                 # 4 Dec 2026: the feed comes back and stretches the minute to the day's low
FEED.__dict__["day_px"]["l"] = LO - 80
price(25690.0)
drive(3, 25690.0)
check("the feed came back within the minute: its stretched low buys nothing", ANGEL.posts == []
      and rec()["state"] == "holes", rec())
drive(62, 25690.0)
check("and it is left to the copy, with the reason", rec()["state"] == "aside" and ANGEL.posts == [], rec().get("why"))

section("A PRICE THAT IS TOO OLD")

begin("on", until="10:05")
drive(1, 25680.0)
price(HI + 2)
advance(1.2)                                   # this process was busy for 1.2 s; no newer price came
run(FAST.entry_pass())
check("1.2 s old at the touch: nothing is done", ANGEL.posts == [] and watch().state == "touched")
drive(5.5)
check("no fresh price in 5 s: it stands aside and says so", ANGEL.posts == [] and rec()["state"] == "aside"
      and "s old at the touch" in rec()["why"], rec().get("why"))
paper_long()
index("NIFTY", HI + 2)
run(OL.tick())
check("the paper desk's copy still comes", len(buys()) == 1)
begin("on", until="10:05")
drive(1, 25680.0)
price(HI + 2)
advance(1.2)
run(FAST.entry_pass())
price(HI + 3)
run(FAST.entry_pass())
check("a fresh price in time: bought", len(buys()) == 1)
begin("on", until="10:05")
drive(1, 25680.0)
advance(8)
price(HI + 2)
run(FAST.entry_pass())
check("not one look for 8 s: the touch may be 8 s old, left to the copy", ANGEL.posts == [] and rec()["state"] == "aside")

section("A RESTART IN BETWEEN")

begin("on", until="10:05")
drive(1, HI + 2)
check("bought, and the process dies at once", len(buys()) == 1 and positions()[0]["status"] == "PENDING")
new_process()
run(FAST.refresh())
minutes("10:07", "10:09", HI + 3)
drive(3, HI + 3, orders=True)
check("the new one buys nothing", len(buys()) == 1 and watch().state == "done" and watch().following)
drive(20, HI + 3, desk=True, orders=True)
check("the engine takes up the order", positions()[0]["status"] == "OPEN")
paper_long()
drive(20, HI + 3, desk=True, orders=True)
check("and the paper record is recognised after the restart too", len(buys()) == 1
      and positions()[0]["paper_grace_s"] is None)

begin("on", until="10:03")
new_process()                                   # down 10:03 to 10:12; the level was reached at 10:06
run(FAST.refresh())
at("10:12")
FEED.candle_day = CLOCK["t"].date()
for q in range(epoch("09:15"), epoch("10:12"), 60):
    k = datetime.fromtimestamp(q, IST).strftime("%H:%M")
    FEED.candles["NIFTY"][q] = (25650.0, HI + (3 if k == "10:06" else 0 if k == "09:35" else -20), LO if k == "09:45" else 25640.0,
                                25650.0, 0.0)
drive(2, HI + 2)
check("reached while nobody watched: nothing is bought, the copy will", ANGEL.posts == []
      and "before this process was watching" in rec()["why"] and "10:06" in rec()["why"], rec().get("why"))
paper_long("10:06")
drive(12, HI + 2, desk=True)
check("and the copy does", len(buys()) == 1)

begin("on", until="10:03")
new_process()
run(FAST.refresh())
minutes("10:05", "10:08")
drive(3, HI + 2)
check("a restart without the morning's minutes: the range is unknown, nothing is bought", ANGEL.posts == []
      and "minutes of the range are missing" in rec()["why"], rec().get("why"))
begin("on", until="10:09", skip=("10:04",))
drive(3, HI + 2)
check("a minute after 10:00 is missing: nothing is bought", ANGEL.posts == [] and "are missing" in rec()["why"], rec().get("why"))

section("CLOSED, OFF, NO MONEY")

begin("on", until="09:16")
at("10:05", "2026-12-13")
check("a Sunday: not one look", run(FAST.entry_pass()) == 60.0 and FAST._watches == {})
begin("on", until="14:30")
drive(3, HI + 2)
check("after 14:29 no level counts", ANGEL.posts == [] and rec()["state"] == "quiet", rec())
begin("on", until="10:05")
at("15:31")
check("after the close: nothing", run(FAST.entry_pass()) == 60.0 and run(FAST.order_pass()) == 20.0 and ANGEL.posts == [])

begin("on", on_=False, until="10:05")
drive(2, HI + 2)
check("the strategy's own switch is off: no order", ANGEL.posts == [] and claims() == [])
begin("on", until="10:05")
SW.desk_switches_collection.docs.append({"_id": "option_live", "enabled": False})
SW._invalidate()
drive(2, HI + 2)
check("Main Control has the desk off: no order", ANGEL.posts == [] and claims() == [] and "Main Control" in rec()["why"], rec())


async def one_open(key, fresh=False):
    return 1

begin("on", until="10:05")
SW.desk_switches_collection.docs.append({"_id": "option_live", "enabled": False})
SW._invalidate()
count, SW.open_positions = SW.open_positions, one_open
drive(2, HI + 2)
SW.open_positions = count
check("the same while another strategy's position is open and the desk runs for its exits only", ANGEL.posts == []
      and claims() == [] and "Main Control" in rec()["why"], rec()["why"])
SW.desk_switches_collection.docs.clear()
SW._invalidate()
begin("on", until="10:05")
OL.settings_coll.docs[0]["fast"] = "off"       # switched off elsewhere a moment ago
drive(2, HI + 2)
check("switched off a moment before the order: no order", ANGEL.posts == [] and claims() == [])
begin("on", until="10:05")
ANGEL.cash = 1000.0
drive(3, HI + 2)
check("no money: no order and NO claim", ANGEL.posts == [] and claims() == [] and "needs about" in rec()["why"], rec()["why"])
ANGEL.cash = 100000.0
paper_long()
drive(12, HI + 2, desk=True)
check("so the paper record is still copied minutes later", len(buys()) == 1)
begin("on", until="10:05")
quotes, ANGEL.quotes = ANGEL.quotes, {}
drive(1, 25680.0)
ANGEL.quotes.pop(NIFTY_TOK, None)
price(HI + 2, rest=False)
drive(0.3)
check("Angel gives no quote: tried three times, no order, no claim", ANGEL.posts == [] and claims() == []
      and rec()["state"] == "aside", rec().get("why"))
begin("on", until="10:05")
OL.positions_coll.docs.append({"_id": "OL-old", "book": BOOK, "status": "OPEN", "opened_on": DAY, "qty_open": 130})
drive(2, HI + 2)
check("the strategy holds a position: no second one", ANGEL.posts == [] and "still holds" in rec()["why"])
begin("on", until="10:05")
ANGEL.mode = "refuse"
drive(2, HI + 2, orders=True)
paper_long()
drive(12, HI + 2, desk=True)
check("Angel refuses the order: not sent again by the copy, as today", len(ANGEL.sent()) == 1
      and positions()[0]["status"] == "VOID")
begin("on", until="10:05")
ANGEL.mode = "lost"
drive(4, HI + 2, orders=True)
paper_long()
drive(12, HI + 2, desk=True, orders=True)
check("Angel's reply is lost: found by its tag, one order", len(ANGEL.sent()) == 1 and positions()[0]["status"] == "OPEN")

section("THE FAST EXIT")


def held(fast_exit=True, mode="on"):
    """130 bought at the touch at 10:05, the paper trade there, the price at 25705."""
    begin(mode, fast_exit=fast_exit, until="10:05")
    drive(2, HI + 2, orders=True)
    pid = paper_long()
    drive(12, HI + 5, desk=True, orders=True)
    assert positions()[0]["status"] == "OPEN" and positions()[0]["qty_open"] == 130
    ANGEL.posts.clear()
    return pid


def sent_at(kind, side=None):
    return [d["at"] for d in OL.events_coll.docs if d["kind"] == kind and (side is None or d.get("side") == side)]




def step(t=OL._now(), hhmm="11:00", looked=5.0, cancels=0, looks=0, **p):
    """what_next at second 100.0 of a clock on which the last look was `looked` s ago."""
    ago = lambda s: t - timedelta(seconds=s)  # noqa: E731
    pos = {"status": "OPEN", "exit_working": True, "exit_orders": [{
        "placed_at": ago(p.pop("sent", 0.0)), "order_id": p.pop("order_id", "A1"),
        "cancel_sent_at": ago(p["cancel"]) if p.get("cancel") is not None else None}]}
    p.pop("cancel", None)
    if "entry" in p:
        pos = {"status": "PENDING", "entry": {"placed_at": ago(p.pop("entry"))}}
    return FAST.what_next({**pos, **p}, {"cancels": cancels, "looks": looks, "looked": 100.0 - looked}, t, 100.0, hhmm)


check("a sale that waits: looked at after 0.6 s, cancelled after 1.2 s", [step(sent=x) for x in (0.5, 0.6, 1.1, 1.2)]
      == [None, "look", "look", "cancel"])
check("after the cancel: looked at after 0.4 s, cancelled again after 3 s", [step(sent=9, cancel=x) for x in (0.3, 0.4, 2.9, 3.0)]
      == [None, "look", "look", "cancel"])
check("never two looks within a second, nor a cancel without an order id, nor one from 15:17 on, nor a 16th",
      [step(sent=0.8, looked=1.0), step(sent=2, order_id=None), step(sent=2, hhmm="15:17"), step(sent=2, cancels=15)]
      == [None, "look", "look", "look"])
check("a refused sale waits for the engine's own time", step(exit_working=False, exit_reason="target",
      next_exit_at=OL._now() + timedelta(seconds=9)) is None and step(exit_working=False, exit_reason="target") == "look")
check("an entry is looked at from 0.6 to 10 s", [step(entry=x) for x in (0.5, 0.6, 10.0, 10.1)] == [None, "look", "look", None])

pid = held(fast_exit=False)
ANGEL.mode = "open"
close_paper(pid)
drive(45, HI + 5, desk=True, orders=True)
s = sent_at("order", "SELL")
check("fast_exit off: looked at after 20 s and priced again at the desk's own rhythm, as today",
      (s[1] - s[0]).total_seconds() >= 20, [(b - a).total_seconds() for a, b in zip(s, s[1:])])

pid = held()
ANGEL.mode = "open"
close_paper(pid)
quote(CE, 100.0)
while not sells():
    drive(0.1, HI + 5, desk=True)
quote(CE, 80.0)                                 # the price falls away under the order
ANGEL.mode = "complete"
drive(3, HI + 5, orders=True)
s, c = sent_at("order", "SELL"), sent_at("cancel")
check("on: cancelled after 1.2 s and sold again at the new price within about 2 s", len(s) == 2 and len(c) == 1
      and 1.1 <= (c[0] - s[0]).total_seconds() <= 1.5 and (s[1] - s[0]).total_seconds() <= 2.2,
      [(x - s[0]).total_seconds() for x in (c[0], s[1])] if len(s) > 1 and c else (s, c))
check("the new limit is 5% under the new bid", sells()[1]["price"] == "75.50" and sells()[1]["quantity"] == "130", sells()[1])
drive(3, HI + 5, orders=True)
check("closed, at Angel's fill, one position's worth sold", positions()[0]["status"] == "CLOSED"
      and sum(int(o["filledshares"]) for o in ANGEL.orders if o["transactiontype"] == "SELL") == 130)

pid = held()
ANGEL.mode = "partial"                          # 65 of 130 sold, the rest waits
close_paper(pid)
while not sells():
    drive(0.1, HI + 5, desk=True)
ANGEL.mode = "complete"
drive(4, HI + 5, orders=True)
check("half filled: after the cancel only the other half is sold", [p["quantity"] for p in sells()] == ["130", "65"]
      and positions()[0]["status"] == "CLOSED" and sum(f["qty"] for f in positions()[0]["exit_fills"]) == 130,
      [p["quantity"] for p in sells()])


class LateCancel(FakeAngel):
    """The order is filled while the cancel travels; Angel then refuses the cancel."""
    share = 1.0

    async def _post(self, path, payload):
        if path.endswith("cancelOrder"):
            self.posts.append((path, dict(payload)))
            row = next(o for o in self.orders if o["orderid"] == payload["orderid"])
            left = int(row["quantity"]) - int(row["filledshares"])
            take = int(left * self.share)
            row["filledshares"] = str(int(row["filledshares"]) + take)
            row["averageprice"] = row["price"]
            row["status"] = "complete" if take == left else "cancelled"
            if take == left:
                raise AngelAPIError("Angel error: order is already complete")
            return {"status": True, "data": {"orderid": payload["orderid"]}}
        return await super()._post(path, payload)


for share, want in ((1.0, ["130"]), (0.5, ["130", "65"])):
    pid = held()
    ANGEL.__class__, ANGEL.mode, ANGEL.share = LateCancel, "open", share
    close_paper(pid)
    while not sells():
        drive(0.1, HI + 5, desk=True)
    ANGEL.mode = "complete"
    drive(4, HI + 5, orders=True)
    check(f"the cancel comes too late, {share:.0%} was filled on the way: " + ("no second sale" if share == 1 else "only the rest is sold"),
          [p["quantity"] for p in sells()] == want and positions()[0]["status"] == "CLOSED",
          ([p["quantity"] for p in sells()], positions()[0]["status"]))

pid = held()
real_book, ANGEL.mode = ANGEL.order_book, "open"


async def no_book():
    raise AngelAPIError("Angel returned non-JSON (403)")
close_paper(pid)
while not sells():
    drive(0.1, HI + 5, desk=True)
ANGEL.order_book, ANGEL.mode = no_book, "complete"
drive(15, HI + 5, desk=True, orders=True)
check("no order book to read: the order is cancelled, but nothing new is sent on a guess", len(sells()) == 1)
ANGEL.order_book = real_book
drive(3, HI + 5, orders=True)
check("when it can be read again, the rest goes out", len(sells()) == 2 and positions()[0]["status"] == "CLOSED")



class DeadCancel(FakeAngel):
    """No cancel gets through to Angel."""

    async def _post(self, path, payload):
        if path.endswith("cancelOrder"):
            self.posts.append((path, dict(payload)))
            raise TimeoutError("connect timed out")
        return await super()._post(path, payload)


def selling(mode):
    """held(), the paper trade is closed, and the desk has just sent its sale into a market of this mode."""
    pid = held()
    ANGEL.mode = mode
    close_paper(pid)
    while not sells():
        drive(0.1, HI + 5, desk=True)


selling("open")
run(FAST._cancel_waiting(positions()[0]["_id"], {"cancels": 0, "looks": 0, "looked": -1e9}, "10:06"))
check("the order was replaced while this waited for the lock: the new one is not cancelled", ANGEL.sent("cancelOrder") == [])
ANGEL.__class__ = DeadCancel
drive(6.5, HI + 5, orders=True)
c = sent_at("cancel")
check("no cancel gets through: tried again every 3 s, and nothing new is sent beside the old order", len(sells()) == 1
      and len(c) == 2 and (c[1] - c[0]).total_seconds() >= 3.0, [x.time().isoformat() for x in c])
selling("open")
drive(1.4, HI + 5, orders=True)
check("(a cancel has gone out)", len(ANGEL.sent("cancelOrder")) == 1 and len(sells()) == 1)
new_process()
run(FAST.refresh())
ANGEL.mode = "complete"
drive(3, HI + 5, orders=True)
check("a restart between the cancel and the new order: sold, once", len(sells()) == 2 and len(ANGEL.sent("cancelOrder")) == 1
      and positions()[0]["status"] == "CLOSED")
selling("lost")
drive(2, HI + 5, orders=True)
check("sold, but Angel's reply is lost: found by its tag, nothing is sent twice", len(sells()) == 1
      and positions()[0]["status"] == "CLOSED")
selling("unreached")
drive(100, HI + 5, desk=True, orders=True)
check("the sale never arrived and nobody can know: no second one on a guess for two minutes, as today", len(sells()) == 1
      and ANGEL.sent("cancelOrder") == [])
ANGEL.mode = "complete"
drive(40, HI + 5, desk=True, orders=True)
check("then it is sent again, once", len(sells()) == 2 and positions()[0]["status"] == "CLOSED")
selling("open")
SW.desk_switches_collection.docs.append({"_id": "option_live", "enabled": False})
SW._invalidate()
ANGEL.mode = "complete"
drive(3, HI + 5, orders=True)
check("Main Control off: an exit goes on, as today", positions()[0]["status"] == "CLOSED")
SW.desk_switches_collection.docs.clear()
SW._invalidate()
pid = held(fast_exit=False)
run(FAST.set_fast("FP-01|NIFTY", fast_exit=True))
ANGEL.mode = "open"
close_paper(pid)
while not sells():
    drive(0.1, HI + 5, desk=True)
drive(8, HI + 5, orders=True)
check("another strategy's fast exit does not touch this one's order", ANGEL.sent("cancelOrder") == [])

pid = held()
ANGEL.mode = "open"
close_paper(pid)
drive(75, HI + 5, desk=True, orders=True)
n = len(ANGEL.sent("cancelOrder"))
check("never filled: at most 15 quick rounds, then the desk's own rhythm (Angel takes 1,000 order requests an hour)",
      FAST.MAX_CANCELS <= n <= FAST.MAX_CANCELS + 3, n)
check("and never two working sales", sum(1 for o in ANGEL.orders if o["transactiontype"] == "SELL" and o["status"] == "open") == 1)

pid = held()
at("15:17", sec=2)
ANGEL.mode = "open"
OL.positions_coll.docs[0]["close_requested"] = True
run(OL.tick())
drive(15, HI + 5, orders=True)
check("from 15:17 the last order is left to work: no order can follow it after 15:18", len(sells()) == 1
      and ANGEL.sent("cancelOrder") == [])

pid = held()
drive(4, HI + 5, orders=True)
price(HI + 26.5)
at_target = CLOCK["t"]
drive(1.0, None, orders=True)
check("the live index at the target: sold at once, not at the next 10 s tick", len(sells()) == 1
      and positions()[0]["exit_reason"] == "target" and (sent_at("order", "SELL")[0] - at_target).total_seconds() <= 0.3)
pid = held()
drive(4, HI + 5, orders=True)
price(HI + 26.5, rest=False)                    # only the stream says so; Angel's quote does not
drive(8, None, orders=True)
check("the stream alone sells nothing: the engine's own quote decides", sells() == [])

section("THE EXIT RACE, 400 RANDOM MARKETS")


class Exchange(FakeAngel):
    """Angel with time in it. Every call takes time. A sale fills lot by lot while the bid is at its limit; the bid gaps
    down as the first sale is sent, falls on, and flickers, with moments in which it jumps back up. A cancel arrives
    later, may be lost on the way, or its reply is. The order book and the position book show a change late, and each is
    refused when it is asked twice in a second."""

    def __init__(self, seed, qty):
        super().__init__()
        self.qty, path = qty, random.Random(f"path {seed}")       # the market is the same for both ways of selling
        self.rnd = rnd = random.Random(seed)
        self.asked, self.pending, self.done_to = {}, [], now_s()
        self.lag = {"order": rnd.choice((0.0, 0.1, 0.4, 1.0)), "pos": rnd.choice((0.0, 0.3, 1.2, 2.5))}
        self.lose = rnd.choice((0.0, 0.0, 0.2))
        gap, fall, noise = path.choice((0, 3, 5, 8, 12)), path.choice((0.0, 0.5, 2.0)), path.choice((0.3, 1.5, 3.0))
        up = path.choice((0.0, 0.01, 0.03))
        self.step = lambda k: (100.0 if path.random() < up else
                               100.0 - gap - fall * min(k * 0.05, 6.0) + path.uniform(-noise, noise))
        self.path: list[float] = []
        self.t0, self.over, self.late, self.refused = None, [], 0, {"order": 0, "pos": 0}

    def bid(self, t):
        if self.t0 is None:
            return 100.0
        k = max(0, int((t - self.t0) / 0.05))
        while len(self.path) <= k:
            self.path.append(round(self.step(len(self.path)), 2))
        return self.path[k]

    def live(self):
        while self.done_to < now_s() - 1e-9:
            self.done_to = t = min(now_s(), self.done_to + 0.05)
            for at_, o in [x for x in self.pending if x[0] <= t]:
                self.pending.remove((at_, o))
                if o["status"] == "open":
                    self.mark(o, t, "cancelled", int(o["filledshares"]))
            for o in self.orders:
                if o["transactiontype"] == "SELL" and o["status"] == "open" and self.bid(t) >= float(o["price"]):
                    f = int(o["filledshares"]) + 65
                    self.late += any(x[1] is o for x in self.pending)       # filled while its cancel was on the way
                    self.mark(o, t, "complete" if f == int(o["quantity"]) else "open", f)
            self.watch(t)

    def mark(self, o, t, status, filled):
        n, old = filled - int(o["filledshares"]), int(o["filledshares"])
        px = (old * float(o["averageprice"]) + n * self.bid(t)) / filled if n else o["averageprice"]
        o.update(status=status, filledshares=str(filled), averageprice=px)
        o.setdefault("log", []).append((t, status, filled, px))

    def watch(self, t):
        """The promise: sold plus still on offer is never more than what was bought."""
        s = [o for o in self.orders if o["transactiontype"] == "SELL"]
        sold = sum(int(o["filledshares"]) for o in s)
        offered = sum(int(o["quantity"]) - int(o["filledshares"]) for o in s if o["status"] == "open")
        if sold + offered > self.qty or sum(o["status"] == "open" for o in s) > 1:
            self.over.append((t, sold, offered))

    def takes(self, a=0.03, b=0.12):
        advance(self.rnd.uniform(a, b))
        self.live()

    def limited(self, what):
        last, self.asked[what] = self.asked.get(what, -1e9), now_s()
        if now_s() - last < 1.0:
            self.refused[what] += self.t0 is not None
            raise AngelAPIError("Angel returned non-JSON (403)")

    async def full_quote(self, req):
        self.takes()
        b = self.bid(now_s())
        self.quotes[token_of(CE)] = {"ltp": b, "bid": b, "ask": b + 0.5}
        return await super().full_quote(req)

    async def _post(self, path, payload):
        self.takes()
        if path.endswith("cancelOrder"):
            self.posts.append((path, dict(payload)))
            o = next(x for x in self.orders if x["orderid"] == payload["orderid"])
            x = self.rnd.random()
            if x < self.lose / 2:
                raise TimeoutError("connect timed out")                       # it never reached Angel
            if o["status"] != "open":
                raise AngelAPIError("Angel error: order is already complete")
            self.pending.append((now_s() + self.rnd.uniform(0.0, 0.5), o))
            self.takes()
            if x < self.lose:
                raise TimeoutError("read timed out")                          # it did, the reply is lost
            return {"status": True, "data": {"orderid": payload["orderid"]}}
        self.mode = "open"
        out = await super()._post(path, payload)
        self.orders[-1]["log"] = [(now_s(), "open", 0, 0.0)]
        if payload["transactiontype"] == "SELL" and self.t0 is None:
            self.t0 = now_s()
        self.watch(now_s())
        self.takes()
        return out

    def seen(self, o, lag):
        if "log" not in o:
            return o
        x = [e for e in o["log"] if e[0] <= now_s() - lag] or [o["log"][0]]
        return {**{k: v for k, v in o.items() if k != "log"}, "status": x[-1][1], "filledshares": str(x[-1][2]),
                "averageprice": x[-1][3]}

    async def order_book(self):
        self.takes()
        self.limited("order")
        return [self.seen(o, self.lag["order"]) for o in self.orders]

    async def broker_positions(self):
        self.takes()
        self.limited("pos")
        net = sum(int(self.seen(o, self.lag["pos"])["filledshares"]) * (1 if o["transactiontype"] == "BUY" else -1)
                  for o in self.orders)
        return [{"tradingsymbol": CE, "producttype": "INTRADAY", "exchange": "NFO", "netqty": str(net)}]

    async def trade_book(self):
        self.takes()
        return []


async def one_exit(seed, fast_exit):
    """A position of 1 to 6 lots, the owner presses Close; both loops run until it is sold or 150 s are over."""
    global ANGEL
    lots = random.Random(f"lots {seed}").randint(1, 6)
    qty = lots * 65
    fresh()
    new_process()
    await FAST.set_fast(BOOK, fast_exit=fast_exit)
    at("11:00")
    index("NIFTY", HI + 5)
    old, ANGEL = ANGEL, Exchange(seed, qty)
    ANGEL.quotes = old.quotes
    OL.angel_client = ANGEL
    t = FAST.paper_trade(BOOK, DAY, epoch("10:05"), 1, HI, HI, LO)
    ANGEL.orders.append({"orderid": "B1", "ordertag": "OLB1", "tradingsymbol": CE, "transactiontype": "BUY",
                         "quantity": str(qty), "price": 120.0, "producttype": "INTRADAY", "status": "complete",
                         "filledshares": str(qty), "averageprice": 120.0, "text": ""})
    doc = (await OL.find_contract("NIFTY", "2026-12-15", 25700.0, "CE"))[0]
    OL.positions_coll.docs.append({
        "_id": "OL-1", "book": BOOK, "acct": "AX-03", "mkt": "NIFTY", "claim": "copy|x", "paper_id": t["id"], "paper": t,
        "basis": "index", "underlying": "NIFTY", "contract": doc, "leg": "BUY", "lots": lots, "qty": qty, "qty_open": qty,
        "entry": {"tag": "OLB1", "order_id": "B1", "placed_at": OL._now()}, "entry_price": 120.0, "status": "OPEN",
        "opened_on": DAY, "opened_at": OL._now(), "close_requested": True})
    paper_long()
    start = next_tick = next_pass = now_s()
    while now_s() - start < 150 and positions()[0]["status"] == "OPEN":
        t = min(next_tick, next_pass)
        if t > now_s():
            advance(t - now_s())
            ANGEL.live()
        if next_tick <= next_pass:
            await OL.tick()
            next_tick = now_s() + OL.TICK_S
        else:
            next_pass = now_s() + await FAST.order_pass()
    sales = [o for o in ANGEL.orders if o["transactiontype"] == "SELL"]
    last = max([e[0] for o in sales for e in o["log"] if e[1] == "complete" or e[2]] or [now_s()])
    return {"over": ANGEL.over, "sold": sum(int(o["filledshares"]) for o in sales), "qty": qty, "orders": len(sales),
            "s": last - (ANGEL.t0 or start), "status": positions()[0]["status"], "requests": len(ANGEL.posts),
            "late": ANGEL.late, "refused": ANGEL.refused, "part": sum(0 < int(o["filledshares"]) < int(o["quantity"]) for o in sales),
            "booked": sum(f["qty"] for f in positions()[0].get("exit_fills") or []),
            "px": sum(int(o["filledshares"]) * float(o["averageprice"]) for o in sales) / qty}


async def many(n, fast_exit):
    return [await one_exit(k, fast_exit) for k in range(n)]


N = 400
quick, slow = run(many(N, True)), run(many(N, False))
check("never more sold or on offer than the position, never two working sales", not any(r["over"] for r in quick + slow),
      [r["over"][:1] for r in quick + slow if r["over"]][:3])
check("every position is sold completely, once, and every lot is booked",
      all(r["sold"] == r["booked"] == r["qty"] and r["status"] == "CLOSED" for r in quick),
      [(k, r) for k, r in enumerate(quick) if not (r["sold"] == r["booked"] == r["qty"] and r["status"] == "CLOSED")][:3])
n_part, n_late = (sum(r[k] > 0 for r in quick) for k in ("part", "late"))
n_ref = sum(sum(r["refused"].values()) > 0 for r in quick)
check(f"the hard cases were there: part fills in {n_part}, a fill while the cancel travelled in {n_late}, a book refused "
      f"in {n_ref} of {N}", min(n_part, n_late, n_ref) >= 10)
again = [k for k in range(N) if slow[k]["orders"] > 1]
mid = lambda x: sorted(x)[len(x) // 2]  # noqa: E731
a, b = mid([quick[k]["s"] for k in again]), mid([slow[k]["s"] for k in again])
check(f"where the first order was not enough ({len(again)} of {N}): from the first order to all sold, median {a:.1f} s "
      f"instead of {b:.1f} s", a < 6 < b and len(again) >= 60)
check("few order requests: far from Angel's limits", max(r["requests"] for r in quick) <= 60, max(r["requests"] for r in quick))

section("THE API")

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.api.deps import get_current_user  # noqa: E402
from app.api.routes import option_live as routes  # noqa: E402

begin("off", until="09:16")
api = FastAPI()
api.include_router(routes.router)
api.dependency_overrides[get_current_user] = lambda: {"email": "test"}
client = TestClient(api)
URL = "/api/option-live/strategy"
r = client.post(URL, json={"book": BOOK, "fast": "on"})
check("fast on without the words REAL MONEY is refused", r.status_code == 400 and run(FAST.read_modes())[BOOK]["fast"] == "off")
r = client.post(URL, json={"book": BOOK, "fast_exit": True})
check("so is fast_exit", r.status_code == 400 and run(FAST.read_modes())[BOOK]["fast_exit"] is False)
r = client.post(URL, json={"book": BOOK, "fast": "shadow"})
check("shadow sends nothing and needs no words", r.status_code == 200 and r.json() == {"book": BOOK, "fast": "shadow",
                                                                                      "fast_exit": False}, r.text[:200])
r = client.post(URL, json={"book": BOOK, "fast": "on", "confirm": "REAL MONEY"})
check("with the words it is on", r.status_code == 200 and r.json()["fast"] == "on")
r = client.post(URL, json={"book": BOOK, "fast": "off"})
check("off needs no words", r.status_code == 200 and r.json()["fast"] == "off")
check("anything else is refused", client.post(URL, json={"book": BOOK, "fast": "yes"}).status_code == 422
      and client.post(URL, json={"book": BOOK}).status_code == 400
      and client.post(URL, json={"book": "FP-01|NIFTY", "fast": "shadow"}).status_code == 400
      and client.post(URL, json={"book": "ZZ-99|NIFTY", "fast": "off"}).status_code == 400)
r = client.post(URL, json={"book": BOOK, "lots": 3})
check("the page's own calls answer as before", r.status_code == 200 and set(r.json()) == {"book", "on", "lots", "updated_at"},
      r.text[:200])
r = client.get("/api/option-live/fast")
check("GET /fast shows the settings and the days", r.status_code == 200 and r.json()["settings"][BOOK]["fast"] == "off"
      and r.json()["days"] == [], r.text[:200])

print(f"\n{'ALL PASSED' if not FAILURES else f'{len(FAILURES)} FAILED: ' + '; '.join(FAILURES)}")
sys.exit(1 if FAILURES else 0)
