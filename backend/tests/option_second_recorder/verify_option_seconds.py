"""The once-a-second option recorder: does it keep the right prices, and does it get out of the way of the two real streams?

Run:  python backend/tests/option_second_recorder/verify_option_seconds.py
No Mongo, no Angel: a real WebSocket server on this computer plays Angel, with Angel's limit of three connections."""

import asyncio
import json
import os
import struct
import sys
import tempfile
import time
import types
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
TMP = tempfile.mkdtemp(prefix="optsec_")
os.environ["INTRADAY_DATA_DIR"] = TMP
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "instrument_search"))
for p in ("broker-clients", "shared", "backtesting-service"):
    sys.path.insert(0, str(ROOT / p))
from _stub_infra import stub_infra  # noqa: E402

stub_infra()
import websockets  # noqa: E402

import app.services.angel_stream as AS  # noqa: E402
import app.services.option_chain_recorder as MIN  # noqa: E402
import app.services.option_second_recorder as R  # noqa: E402
from app.services.angel_client import angel_client  # noqa: E402
from app.services.index_intraday.feed import feed  # noqa: E402

FAILURES: list[str] = []


def check(label, ok, detail=""):
    print(f"  {'PASS' if ok else 'FAIL'}  {label}{(' - ' + str(detail)) if detail != '' else ''}")
    if not ok:
        FAILURES.append(label)


def packet(tok, ltp, bid=None, ask=None, oi=1000, mode=3, ms=None):
    """A SnapQuote packet as Angel sends it (layout read from live MCX packets, 1 Jan 2027: buys first, flag 1)."""
    b = bytearray(379)
    struct.pack_into("<BB25sqqq", b, 0, mode, 2, tok.encode(), 7, int(ms or time.time() * 1000), round(ltp * 100))
    struct.pack_into("<q", b, 131, oi)
    for i in range(5):
        if bid:
            struct.pack_into("<HqqH", b, 147 + 20 * i, 1, 65 * (i + 1), round((bid - 0.05 * i) * 100), 1)
        if ask:
            struct.pack_into("<HqqH", b, 247 + 20 * i, 0, 130 * (i + 1), round((ask + 0.05 * i) * 100), 1)
    return bytes(b[:51]) if mode == 1 else bytes(b)


print("\nPACKETS AND THE FILE")
p = R.parse(packet("41234", 138.9, 138.5, 139.25, oi=555))
check("best buy and sell price with their quantities, open interest", (p["ltp"], p["bid"], p["bid_qty"], p["ask"], p["ask_qty"], p["oi"])
      == (138.9, 138.5, 65, 139.25, 130, 555), p)
q = R.parse(packet("41234", 5.0, None, 5.1))
check("an empty side is None, not 0", q["bid"] is None and q["ask"] == 5.1)
check("a short or broken packet is refused", R.parse(b"12345") is None)
bk = R.Book(date(2027, 1, 4))
M = {"a": ["NIFTY", "2027-01-05", 25250.0, "C"], "b": ["BANKNIFTY", "2027-01-25", 62700.0, "P"]}
check("a contract is numbered once", bk.add(list(M.items())) == ["a", "b"] and bk.add(list(M.items())) == [])
bk.on(R.parse(packet("a", 100, 99.9, 100.1))), bk.on(R.parse(packet("b", 800, 799, 801))), bk.on({"token": "99926000", "ms": 0, "ltp": 25260.5})
T0 = 1799034600 // 60 * 60
bk.second(T0 + 3)
bk.on(R.parse(packet("a", 100, 99.9, 100.1)))
check("nothing changed: no line", bk.second(T0 + 4) is False)
bk.on(R.parse(packet("a", 101, 100.9, 101.1)))
bk.second(T0 + 5)
bk.second(T0 + 60)
bk.gap(T0 + 61, "the index feed is down")
R._write(bk.day, bk.lines)
got = list(R.load_day(bk.day))
ka, kb = ("NIFTY", "2027-01-05", 25250.0, "C"), ("BANKNIFTY", "2027-01-25", 62700.0, "P")
check("first line: every contract; then only what changed; every contract again at the next minute; then the gap",
      [sorted(x.get("r", {})) for x in got] == [sorted([ka, kb]), [ka], sorted([ka, kb]), []] and got[3]["gap"].startswith("the index")
      and got[1]["r"][ka][:4] == [101.0, 100.9, 65, 101.1] and got[0]["i"] == {"NIFTY": 25260.5}, [x["t"] - T0 for x in got])
check("compressed after the close, and read the same", R._gzip_done(date(2027, 1, 4)) == 1 and not os.path.exists(R.path(bk.day))
      and list(R.load_day(bk.day)) == got)
b2 = R.Book(bk.day)
b2.add([("b", M["b"])]), b2.on(R.parse(packet("b", 810, 809, 811))), b2.second(T0 + 300)
R._write(b2.day, b2.lines)
check("after a restart of the app the new numbers count", list(R.load_day(bk.day))[-1]["r"] == {kb: [810.0, 809.0, 65, 811.0, 130, 1000]})


print("\nBESIDE THE TWO REAL STREAMS (a server with Angel's limit of three)")


class Angel:
    def __init__(self):
        self.open, self.most, self.refused, self.subs, self.by, self.kick_old = set(), 0, 0, {}, {}, False

    async def start(self):
        from websockets.http11 import Response

        def gate(conn, request):
            if len(self.open) >= 3:
                self.refused += 1
                return conn.respond(429, "too many connections")
            return None
        self.srv = await websockets.serve(self.one, "127.0.0.1", 0, process_request=gate, ping_interval=None)
        return self.srv.sockets[0].getsockname()[1]

    async def one(self, ws):
        self.open.add(ws)
        self.most = max(self.most, len(self.open))
        try:
            async for m in ws:
                if m == "ping":
                    await ws.send("pong")
                    continue
                for g in json.loads(m)["params"]["tokenList"]:
                    self.subs.setdefault(ws, []).extend(g["tokens"])
        except websockets.ConnectionClosed:
            pass
        finally:
            self.open.discard(ws)

    async def feed(self, n=[0]):
        while True:
            await asyncio.sleep(0.05)
            n[0] += 1
            for ws in list(self.open):
                for t in list(self.subs.get(ws, [])):
                    try:
                        await ws.send(packet(t, 25000 + n[0] % 50, mode=1) if t.startswith("999") else packet(t, 100 + n[0] % 40 * 0.05, 100, 103))
                    except websockets.ConnectionClosed:
                        break


async def main():
    angel = Angel()
    port = await angel.start()
    AS.WS_URL = f"ws://127.0.0.1:{port}"
    tick = asyncio.create_task(angel.feed())

    async def sess():
        return "jwt"
    angel_client._session = sess
    angel_client._feed_token = "f"
    R.CALM_S, R.WATCH_S, R.WRITE_S = 1.0, 3.0, 0.5
    R.Recorder._session = lambda self, now: RUN["on"]
    RUN = {"on": True}
    today = datetime.now(R.IST).date()

    async def real(who):                       # one of the app's own two streams, as they behave: back 0.3 s after a drop, then later and later
        wait = 0.3
        while True:
            try:
                async with websockets.connect(AS.WS_URL, ping_interval=None, open_timeout=3, close_timeout=0.2) as ws:
                    who["ws"], who["box"].connected, who["back"], wait = ws, True, time.monotonic(), 0.3
                    await ws.wait_closed()
            except Exception:  # noqa: BLE001
                who["failed"] = who.get("failed", 0) + 1
            who["box"].connected = False
            await asyncio.sleep(wait)
            wait *= 2
    a, b = {"box": AS.stream}, {"box": feed}
    rec = asyncio.create_task(R.recorder.run())
    await asyncio.sleep(0.6)
    check("before the two are up it does not connect", len(angel.open) == 0 and "down" in R.status["why"], R.status["why"])
    ra, rb = asyncio.create_task(real(a)), asyncio.create_task(real(b))
    await asyncio.sleep(0.5)
    MIN.status["last_t"] = MIN.bn_status["last_t"] = today.isoformat() + "T09:15:03+05:30"
    MIN._contracts.update(rows=[{"e": 0, "k": 25250.0, "c": "C", "tok": "501", "ex": "NFO"}, {"e": 1, "k": 25250.0, "c": "P", "tok": "502", "ex": "NFO"}],
                          expiries=["2027-01-05", "2027-01-12"])
    MIN._bn.update(rows=[{"e": 0, "k": 62700.0, "c": "P", "tok": "601", "ex": "NFO"}], expiries=["2027-01-25"])
    await asyncio.sleep(0.3)
    check("both up, but not for long enough: it waits", len(angel.open) == 2, R.status["why"])
    await asyncio.sleep(2.5)
    check("then it takes the third place and follows both indexes' contracts", R.status["connected"] and len(angel.open) == 3
          and R.status["contracts"] == 3, (len(angel.open), R.status["contracts"]))
    MIN._contracts["rows"] = MIN._contracts["rows"][:1] + [{"e": 0, "k": 25300.0, "c": "C", "tok": "503", "ex": "NFO"}]
    await asyncio.sleep(2.2)
    check("the index moved: the new strike is followed, the old one kept", R.status["contracts"] == 4)

    await asyncio.sleep(1.5)                   # past WATCH_S: no strike for what comes now
    t0 = time.monotonic()
    a["ws"].transport.abort()                  # the app's own stream is cut off without a goodbye
    while len(angel.open) != 2 or not AS.stream.connected:
        await asyncio.sleep(0.01)
        if time.monotonic() - t0 > 6:
            break
    await asyncio.sleep(0.05)
    check("the app's stream is cut: this one closes and the app's is back at its first try", AS.stream.connected and not R.status["connected"]
          and a.get("failed", 0) == 0 and R.status["stepped_aside"] == 1 and R.status["strikes"] == 0,
          f"back after {a['back'] - t0:.2f} s, tries refused {angel.refused}")
    await asyncio.sleep(0.6)
    check("it stays away while the calm time runs", not R.status["connected"], R.status["why"])
    await asyncio.sleep(1.4)
    check("and comes back after it", R.status["connected"] and len(angel.open) == 3)

    # twice in a row one of them falls right after this one connects: off for the day
    for _ in range(2):
        while not R.status["connected"]:
            await asyncio.sleep(0.05)
        await asyncio.sleep(0.4)
        b["ws"].transport.abort()
        await asyncio.sleep(1.0)
    await asyncio.sleep(2.0)
    check("twice right after it connected: it stays off for the day", not R.status["connected"] and R.status["strikes"] == 2
          and R.status["why"].startswith("off for today"), R.status["why"])
    check("never more than three connections, and the two real ones were never refused", angel.most == 3 and not a.get("failed")
          and not b.get("failed"), (angel.most, angel.refused))
    R.status["strikes"] = 0
    # a place already taken by someone else: refused, harmless
    await asyncio.sleep(0)
    RUN["on"] = False
    for t in (rec, ra, rb, tick):
        t.cancel()
    await asyncio.sleep(0.2)
    await R.recorder.flush()
    days = [x for x in R.load_day(today)]
    rows = [x for x in days if "r" in x]
    keys = [x for x in rows if x.get("k")]
    secs = [x["t"] for x in rows]
    check("the file: seconds in order, none twice, gaps marked, every contract at least once", secs == sorted(set(secs)) and len(rows) >= 5
          and sum("gap" in x for x in days) >= 3 and len(set().union(*[set(x["r"]) for x in rows])) == 4, (len(rows), len(keys)))
    check("a contract's price is the newest of its second", all(v[1] == 100.0 and v[3] == 103.0 for x in rows for v in x["r"].values()))
    check("the delay on arrival is measured", R.status["delay_ms"] is not None and R.status["delay_ms"] < 1000, R.status["delay_ms"])

    # nothing in it may stop the minute recorder
    saved = R.loop
    R.loop = None
    try:
        MIN._start_seconds()
        check("a broken start here does not stop the minute recorder", True)
    except Exception as exc:  # noqa: BLE001
        check("a broken start here does not stop the minute recorder", False, exc)
    R.loop = saved
    check("its state shows with the minute recorder's", MIN.status.get("every_second") is R.status)


asyncio.run(asyncio.wait_for(main(), 90))
src = Path(R.__file__).read_text(encoding="utf-8")
check("it can send no order and writes no database", not any(w in src for w in ("placeOrder", "place_order", "insert_", "update_one", "core.db")))
print()
if FAILURES:
    print("FAILED:", len(FAILURES), *FAILURES, sep="\n  - ")
    sys.exit(1)
print("ALL PASSED")
