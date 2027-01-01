"""Telegram Live Trading Indian Option: its API, its place in Main Control and its paper record.

Run:  python backend/tests/telegram_live/verify_wiring.py

The engine is a small fake here (verify_engine.py tests the real one); no Mongo, no Angel, no network.
"""

import asyncio
import base64
import gzip
import json
import sys
import tempfile
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "instrument_search"))
for p in ("broker-clients", "shared", "backtesting-service"):
    sys.path.insert(0, str(ROOT / p))
from _stub_infra import stub_infra  # noqa: E402

stub_infra()

FAILURES: list[str] = []


def check(label, ok, detail=""):
    print(f"  {'PASS' if ok else 'FAIL'}  {label}{(' - ' + str(detail)[:200]) if detail != '' else ''}")
    if not ok:
        FAILURES.append(label)


def section(title):
    print(f"\n{title}\n{'-' * len(title)}")


# ── a fake engine ─────────────────────────────────────────────────────────────────────────────────────────────────────
E = types.ModuleType("app.services.telegram_live_engine")
E.MAX_LOTS = 20
E.TelegramLiveError = type("TelegramLiveError", (RuntimeError,), {})
SEEN: list = []


def _say(name, answer):
    async def f(*a, **k):
        SEEN.append((name, a, k))
        return answer
    return f


async def _set_channel(channel, on=None, lots=None, follow_exits=None):
    SEEN.append(("set_channel", channel, on, lots, follow_exits))
    if channel != "SMOC_Trading":
        raise E.TelegramLiveError(f"{channel} is not one of this desk's channels")
    return {"on": bool(on), "lots": lots or 1, "follow_exits": follow_exits is not False}


async def _request_close(position_id):
    SEEN.append(("request_close", position_id))
    if position_id != "TL-1":
        raise E.TelegramLiveError("no open position with that id")
    return {"ran": True}


E.summary, E.positions, E.daily = _say("summary", {"channels": []}), _say("positions", []), _say("daily", [])
E.order_log, E.calls, E.close_all = _say("order_log", []), _say("calls", []), _say("close_all", {"positions": 0})
E.set_channel, E.request_close = _set_channel, _request_close
sys.modules["app.services.telegram_live_engine"] = E
import app.services  # noqa: E402

app.services.telegram_live_engine = E

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.api.deps import get_current_user  # noqa: E402
from app.api.routes import telegram_live as routes  # noqa: E402

section("THE API")
api = FastAPI()
api.include_router(routes.router)
api.dependency_overrides[get_current_user] = lambda: {"email": "test"}
client = TestClient(api)
B = "/api/telegram-live"
for path, key in (("summary", "channels"), ("positions?status=open", "positions"), ("calls", "calls"), ("daily", "days"),
                  ("orders", "orders")):
    r = client.get(f"{B}/{path}")
    check(f"GET {path}", r.status_code == 200 and key in r.json(), r.text)
check("the filters reach the engine", client.get(f"{B}/calls?channel=Buls7&limit=7").status_code == 200
      and SEEN[-1] == ("calls", ("Buls7", 7), {}), SEEN[-1])
check("an unknown status is refused", client.get(f"{B}/positions?status=any").status_code == 422)


def post(path, **body):
    del SEEN[:]
    return client.post(f"{B}/{path}", json=body)


r = post("channel", channel="SMOC_Trading", on=True)
check("switching ON without the phrase is refused, nothing reaches the engine", r.status_code == 400 and not SEEN, r.text)
r = post("channel", channel="SMOC_Trading", on=True, confirm="yes")
check("... and with another word", r.status_code == 400 and not SEEN)
r = post("channel", channel="SMOC_Trading", on=True, lots=2, confirm="real money")
check("with the phrase it is ON", r.status_code == 200 and r.json()["on"] is True and r.json()["channel"] == "SMOC_Trading"
      and SEEN == [("set_channel", "SMOC_Trading", True, 2, None)], r.text)
r = post("channel", channel="SMOC_Trading", on=False)
check("switching OFF needs no phrase", r.status_code == 200 and r.json()["on"] is False)
r = post("channel", channel="SMOC_Trading", follow_exits=False)
check("its exit messages can be switched off alone", r.status_code == 200 and SEEN[0][-1] is False, r.text)
r = post("channel", channel="SMOC_Trading")
check("nothing to change is refused", r.status_code == 400 and not SEEN)
for n in (0, 21, 1.5, "x"):
    check(f"lots {n} are refused", post("channel", channel="SMOC_Trading", lots=n).status_code == 422 and not SEEN)
r = post("channel", channel="another", lots=1)
check("an unknown channel is refused with the reason", r.status_code == 400 and "not one of" in r.text, r.text)
check("Close", post("positions/TL-1/close").status_code == 200)
check("Close on an unknown position is a 404", post("positions/TL-9/close").status_code == 404)
check("Close all without the phrase is refused", post("close-all").status_code == 400 and not SEEN)
r = post("close-all", confirm="REAL MONEY")
check("Close all switches the channels off too", r.status_code == 200 and SEEN == [("close_all", (), {"switch_off": True})], SEEN)
r = post("close-all", confirm="REAL MONEY", switch_off=False)
check("... unless asked not to", SEEN == [("close_all", (), {"switch_off": False})], SEEN)

section("MAIN CONTROL")
from app.services import desk_switches as sw  # noqa: E402
from app.services.module_registry import REGISTRY, is_exit, pages_for, resolve  # noqa: E402

m = REGISTRY.get("telegram_live")
check("registered, drains, REAL MONEY", bool(m) and m.drains and m.href == "/telegram-live-trading"
      and m.positions == ("app.services.telegram_live_engine:open_count",) and "telegram_live" in sw.REAL_MONEY)
check("the other real-money desks are still marked", {"live_trading", "delta_live", "option_live"} <= sw.REAL_MONEY)
check("its API is its own", resolve(f"{B}/summary") == "telegram_live" and resolve("/api/telegram-signals") == "telegram_signals"
      and resolve("/api/option-live/summary") == "option_live")
check("its page is its own", pages_for("/telegram-live-trading") == ["telegram_live"], pages_for("/telegram-live-trading"))
check("Close and Close all pass while it is OFF", is_exit("POST", f"{B}/positions/TL-1/close") and is_exit("POST", f"{B}/close-all"))
check("switching a channel on does not", not is_exit("POST", f"{B}/channel"))

section("THE PAPER RECORD")
from app.services import telegram_live_paper as P  # noqa: E402

CALLS = [{"c": "A", "t": "2026-12-28T09:20", "x": {"s": "tp", "pl": 7.5, "xt": "2026-12-28T09:31"}},
         {"c": "A", "t": "2026-12-28T11:20", "x": {"s": "sl", "pl": -20.0, "xt": "2026-12-28T12:00"}},
         {"c": "A", "t": "2026-12-30T09:20", "x": {"s": "end", "pl": 2.0, "xt": "2026-12-30T15:20"}},
         {"c": "A", "t": "2026-12-31T09:20", "x": {"s": "open", "pl": 50.0}},
         {"c": "A", "t": "2026-12-31T09:25", "x": {"s": "none", "w": "ran"}}, {"c": "B", "t": "2026-12-31T09:25"}]


def pack(d):
    return base64.b64encode(gzip.compress(json.dumps(d).encode()))


with tempfile.TemporaryDirectory() as tmp:
    P.FILE = Path(tmp) / "4.jpg"
    clock = [1000.0]
    P.time = types.SimpleNamespace(monotonic=lambda: clock[0])
    check("no file: nothing, and no fault", asyncio.run(P.records()) == {})
    P.FILE.write_bytes(pack({"at": "x", "days": 30, "channels": [], "calls": CALLS}))
    check("kept for five minutes", asyncio.run(P.records()) == {})
    clock[0] += 301
    r = asyncio.run(P.records())
    a = r.get("A") or {}
    check("only closed trades count", set(r) == {"A"} and (a["trades"], a["wins"], a["days"]) == (3, 2, 2), a)
    check("percent, and rupees of Rs 10 lakh a signal", (a["win_rate"], a["avg_pct"], a["net_pnl"]) == (66.7, -3.5, -105000.0), a)
    check("its days", (a["from"], a["to"]) == ("2026-12-28", "2026-12-30"))
    P.FILE.write_bytes(b"half a file")
    clock[0] += 301
    check("a damaged file: the last good record stays", asyncio.run(P.records()).get("A") == a)

print(f"\n{'ALL PASSED' if not FAILURES else f'{len(FAILURES)} FAILED: ' + '; '.join(FAILURES)}")
sys.exit(1 if FAILURES else 0)
