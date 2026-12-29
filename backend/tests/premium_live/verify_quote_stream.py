"""Verify the desks' live quote stream (app.services.premium_live._stream) against a small local websocket server. No
network beyond 127.0.0.1.

Run:  python backend/tests/premium_live/verify_quote_stream.py

Pinned (30 Dec 2026): the subscription asked for (Delta's ob_l1 on its public address); a price message becomes the
product's latest bid / ask; other products', broken and crossed messages are ignored; a REFUSED subscription is an error
on the watcher's state, never silence; a connection without prices is opened again; the prices come back after that.
"""
import asyncio
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("MONGO_URL", "mongodb://127.0.0.1:27017/x")
os.environ.pop("DELTA_WS_URL", None)
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import websockets  # noqa: E402
from app.services import premium_live as L  # noqa: E402

FAILS = []


def ok(name: str, cond) -> None:
    print(("PASS  " if cond else "FAIL  ") + name)
    if not cond:
        FAILS.append(name)


async def until(cond, s: float = 5.0) -> bool:
    for _ in range(int(s / 0.02)):
        if cond():
            return True
        await asyncio.sleep(0.02)
    return bool(cond())


async def main() -> None:
    ok("Delta's public address", L.WS_URL == "wss://public-socket.india.delta.exchange")
    ok("one price message", L._l1({"type": "ob_l1", "sy": "XAUTUSD", "bp": "3546.93", "ap": "3546.95"}, "XAUTUSD") == (3546.93, 3546.95))
    for bad in ({"type": "ob_l1", "sy": "BTCUSD", "bp": "1", "ap": "2"}, {"type": "ob_l1", "sy": "XAUTUSD", "bp": "x", "ap": "2"},
                {"type": "ob_l1", "sy": "XAUTUSD", "ap": "2"}, {"type": "ob_l1", "sy": "XAUTUSD", "bp": "3", "ap": "2"},
                {"type": "ob_l1", "sy": "XAUTUSD", "bp": "0", "ap": "2"}, {"type": "subscriptions", "channels": [{"name": "ob_l1"}]}, [], None):
        ok(f"ignored: {str(bad)[:60]}", L._l1(bad, "XAUTUSD") is None)
    real_sleep = asyncio.sleep              # the module under test shares asyncio: its pauses are shortened below
    asked, conns, mode = [], [0], ["prices"]

    async def server(ws):
        conns[0] += 1
        try:
            asked.append(json.loads(await ws.recv()))
            if mode[0] == "refuse":
                await ws.send(json.dumps({"type": "subscriptions", "channels": [{"name": "ob_l1", "error": "subscription forbidden"}]}))
                await real_sleep(30)
            elif mode[0] == "silent":
                await ws.send(json.dumps({"type": "subscriptions", "channels": [{"name": "ob_l1", "symbols": ["XAUTUSD"]}]}))
                await real_sleep(30)
            for i in range(10 ** 6):
                await ws.send("not json")
                await ws.send(json.dumps({"type": "ob_l1", "sy": "XAUTUSD", "bp": str(3500 + i % 3), "ap": "3503.5"}))
                await real_sleep(0.02)
        except websockets.ConnectionClosed:
            pass


    async def quick(s, *a):
        await real_sleep(min(s, 0.05))
    async with websockets.serve(server, "127.0.0.1", 0) as srv:
        L.WS_URL = f"ws://127.0.0.1:{srv.sockets[0].getsockname()[1]}"
        L.STREAM_DEAD_S = 0.3
        for m in ("prices", "refuse", "silent"):
            mode[0], conns[0] = m, 0
            L._LIVEQ.clear(), L._WATCH["stream"].clear()
            L.asyncio.sleep = quick
            t = asyncio.create_task(L._stream("XAUTUSD"))
            try:
                if m == "prices":
                    ok("prices arrive", await until(lambda: (L._LIVEQ.get("XAUTUSD") or {}).get("src") == "stream"))
                    ok("asked for ob_l1 of the product", asked[-1]["payload"]["channels"] == [{"name": "ob_l1", "symbols": ["XAUTUSD"]}])
                    await real_sleep(0.3)
                    q = L._LIVEQ["XAUTUSD"]
                    ok("the extremes since the last look are kept", (q["lo_bid"], q["hi_bid"], q["ask"]) == (3500.0, 3502.0, 3503.5))
                    ok("no error, one connection", not L._WATCH["stream"]["XAUTUSD"].get("error") and conns[0] == 1)
                else:
                    word = "refused" if m == "refuse" else "no price"
                    ok(f"{m}: said on the watcher's state", await until(lambda: word in str((L._WATCH["stream"].get("XAUTUSD") or {}).get("error"))))
                    ok(f"{m}: connects again", await until(lambda: conns[0] >= 2))
                    ok(f"{m}: no price made up", "XAUTUSD" not in L._LIVEQ)
                    mode[0] = "prices"
                    ok(f"{m}: the prices come back", await until(lambda: "XAUTUSD" in L._LIVEQ))
            finally:
                t.cancel()
                await asyncio.gather(t, return_exceptions=True)
                L.asyncio.sleep = real_sleep


asyncio.run(main())
print(f"\n{len(FAILS)} failed" if FAILS else "\nall passed")
sys.exit(1 if FAILS else 0)
