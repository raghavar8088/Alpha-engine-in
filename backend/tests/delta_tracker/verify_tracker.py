"""Verify the Delta P&L & Activity Tracker (app.services.delta_tracker, 5 Dec 2026) against a simulated Delta Exchange.
No network, no database.

Run:  python backend/tests/delta_tracker/verify_tracker.py

Delta is FAKED AT THE HTTP LAYER (an httpx MockTransport under the tracker's own read-only client), so the real code
signs every request, pages Delta's cursors and parses every answer as Delta sends it (numbers quoted). The desks'
records are the harness's in-memory collections, under the real desk registry (premium_live.DESKS) and the real
client order ids. Every write is counted per collection, and Delta's order client (delta_rest.Delta.request, which
every order, cancel and leverage change of the desks goes through) is replaced by one that fails the run if called.

Pinned: the account matched, the app holding more than Delta, Delta more than the app, opposite sides; the BTCUSD and
ETHUSD mismatches of 4-5 Dec 2026 rebuilt from orders sent outside the app (the cause found and marked confirmed);
several strategies on one product (one netted row, no P&L counted twice); partial fills; a missing stop; a duplicate
exit; a refused entry; Delta refusing the keys; Delta's rate limit; a restart; the database failing; history that
starts after a mismatch began ("Unresolved - insufficient evidence"); exact P&L, fees and funding; the wallet chain;
copies deduped; IST midnight; the speed on a large account; that nothing here can trade; and that a strategy deleted from
a desk is gone from every tab, while the account's figures and the comparison with Delta stay as they were; and that the
options desks' positions, orders and expiries are known as this app's own, while a real fault in them still shows.
"""

import asyncio
import inspect
import json
import os
import re
import sys
import tempfile
import time
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

os.environ["MONGO_URL"] = "mongodb://127.0.0.1:1/?serverSelectionTimeoutMS=200"
os.environ["DELTA_TRACKER_LOOP"] = "0"
os.environ["DELTA_TRACKER_SYNC_GAP_S"] = "0"
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "gold_desk"))
from _harness import Coll, check, finish, section  # noqa: E402

import httpx  # noqa: E402

from app.services import delta_rest as DR  # noqa: E402
from app.services import delta_options_live as OD  # noqa: E402
from app.services import premium_live as PL  # noqa: E402
from app.services.delta_tracker import activity, core, health, live, options, pnl, recon, runner, sync  # noqa: E402
from app.api.routes import delta_tracker as routes  # noqa: E402

UTC = timezone.utc
_tmp = Path(tempfile.mkdtemp(prefix="dtk_"))
(_tmp / "secrets").write_text("DELTA_API_KEY=test-key\nDELTA_API_SECRET=test-secret\n", encoding="utf-8")
DR.SECRETS_FILE = _tmp / "secrets"
for k in ("DELTA_API_KEY", "DELTA_API_SECRET"):
    os.environ.pop(k, None)

ORDER_CALLS = []


async def _no_orders(self, method, path, body=None, signed=True):     # every order the desks could send goes here
    ORDER_CALLS.append((method, path))
    raise AssertionError(f"the tracker reached Delta's order client: {method} {path}")


DR.Delta.request = _no_orders

CV = {"BTCUSD": "0.001", "ETHUSD": "0.01", "XAUTUSD": "0.001"}
PID = {"BTCUSD": 27, "ETHUSD": 3136, "XAUTUSD": 131253}
TEST_IP = "203.0.113.7"            # a documentation address (RFC 5737), standing in for a phone's
SERVER_IP = "198.51.100.20"        # another (RFC 5737), standing in for this server's: no real address in this file
NOW = time.time()


def iso(t: float) -> str:
    return datetime.fromtimestamp(t, UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


# ── the fake exchange ────────────────────────────────────────────────────────────────────────────────────────────


class FakeEx:
    def __init__(self):
        self.positions = {}                 # sym -> dict
        self.open_orders = []
        self.fills, self.orders, self.txs = [], [], []
        self.marks = {"BTCUSD": "42000", "ETHUSD": "1330", "XAUTUSD": "3750"}
        self.balance = Decimal("300")
        self.requests = []                  # (method, path?query, signed)
        self.fail = {}                      # path -> HTTP status
        self.n429 = 0
        self.funding = {"BTCUSD": "0.0064", "ETHUSD": "0.007", "XAUTUSD": "0.005"}

    def handler(self, request: httpx.Request) -> httpx.Response:
        u = urlsplit(str(request.url))
        path = u.path
        params = {k: v[0] for k, v in parse_qs(u.query).items()}
        signed = "signature" in request.headers
        self.requests.append((request.method, path + ("?" + u.query if u.query else ""), signed))
        if request.method != "GET":
            return httpx.Response(405, json={"success": False, "error": {"code": "not_get"}})
        if self.n429:
            self.n429 -= 1
            return httpx.Response(429, headers={"X-RATE-LIMIT-RESET": "5000"}, json={"success": False})
        for p, code in self.fail.items():
            if path.startswith(p):
                return httpx.Response(code, json={"success": False, "error": {"code": "unauthorized" if code == 401 else "x"}})
        if signed and request.headers.get("api-key") != "test-key":
            return httpx.Response(401, json={"success": False, "error": {"code": "invalid_api_key"}})
        res, meta = None, {}
        if path == "/v2/positions/margined":
            res = [dict(p) for p in self.positions.values() if p["size"]]
        elif path == "/v2/orders" and params.get("states"):
            res = list(self.open_orders)
        elif path == "/v2/wallet/balances":
            upnl = sum((Decimal(p["unrealized_pnl"]) for p in self.positions.values() if p["size"]), Decimal(0))
            res = [{"asset_symbol": "USD", "balance": str(self.balance), "available_balance": str(self.balance - 20),
                    "position_margin": "20", "order_margin": "0", "blocked_margin": "0", "commission": "0.1",
                    "balance_inr": str(self.balance * 85)}]
            meta = {"net_equity": str(self.balance + upnl)}
        elif path.startswith("/v2/tickers/"):
            sym = path.rsplit("/", 1)[1]
            res = {"symbol": sym, "mark_price": self.marks[sym], "close": float(self.marks[sym]),
                   "spot_price": self.marks[sym], "funding_rate": self.funding[sym], "contract_value": CV[sym],
                   "timestamp": int(time.time() * 1e6), "product_id": PID[sym],
                   "quotes": {"best_bid": self.marks[sym], "best_ask": self.marks[sym]}}
        elif path.startswith("/v2/products/"):
            sym = path.rsplit("/", 1)[1]
            if sym not in CV:
                return httpx.Response(404, json={"success": False, "error": {"code": "not_found"}})
            res = {"id": PID[sym], "symbol": sym, "contract_value": CV[sym], "tick_size": "0.5",
                   "contract_unit_currency": sym[:3], "contract_type": "perpetual_futures",
                   "settling_asset": {"symbol": "USD"}, "taker_commission_rate": "0.0005", "maker_commission_rate": "0.0002"}
        elif path in ("/v2/fills", "/v2/orders/history", "/v2/wallet/transactions"):
            rows = {"/v2/fills": self.fills, "/v2/orders/history": self.orders, "/v2/wallet/transactions": self.txs}[path]
            res, meta = self.page(rows, params)
        elif path.startswith("/v2/orders/"):
            oid = path.rsplit("/", 1)[1]
            o = next((o for o in self.orders + self.open_orders if str(o["id"]) == oid), None)
            if o is None:
                return httpx.Response(404, json={"success": False, "error": {"code": "not_found"}})
            res = o
        elif path == "/v2/history/candles":
            sym = params["symbol"].split(":")[-1]
            s, e = int(params["start"]), int(params["end"])
            step = {"1m": 60, "5m": 300, "15m": 900, "30m": 1800, "1h": 3600, "4h": 14400, "1d": 86400}[params["resolution"]]
            px = float(self.marks[sym])
            res = [{"time": t, "open": px, "high": px * 1.01, "low": px * 0.99, "close": px}
                   for t in range(s - s % step, e, step)]
        else:
            return httpx.Response(404, json={"success": False, "error": {"code": "no_route"}})
        return httpx.Response(200, json={"success": True, "result": res, "meta": meta})

    @staticmethod
    def page(rows, params):
        rows = sorted(rows, key=lambda r: -core.us_of(r["created_at"]))
        if params.get("start_time"):
            rows = [r for r in rows if core.us_of(r["created_at"]) >= int(params["start_time"])]
        if params.get("end_time"):
            rows = [r for r in rows if core.us_of(r["created_at"]) <= int(params["end_time"])]
        off = int(params["after"][2:]) if params.get("after") else 0
        n = int(params.get("page_size") or 100)
        chunk = rows[off:off + n]
        return chunk, {"after": f"o:{off + n}" if off + n < len(rows) else None}

    # ── building the account ──
    def position(self, sym, size, entry, liq=None):
        mark = Decimal(self.marks[sym])
        upnl = Decimal(size) * (mark - Decimal(str(entry))) * Decimal(CV[sym])
        self.positions[sym] = {"product_symbol": sym, "product_id": PID[sym], "size": size, "entry_price": str(entry),
                               "mark_price": str(mark), "liquidation_price": str(liq) if liq else None,
                               "margin": str(abs(Decimal(size)) * mark * Decimal(CV[sym]) / 10), "unrealized_pnl": str(upnl),
                               "realized_pnl": "0", "realized_funding": "0", "created_at": iso(NOW - 86400),
                               "updated_at": iso(NOW - 60), "product": {"contract_value": CV[sym], "symbol": sym}}


class FakeDB:
    def __init__(self):
        object.__setattr__(self, "_c", {})

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        c = self._c.get(name)
        if c is None:
            c = self._c[name] = Coll(name)
        return c

    def writes(self):
        return {k: c.writes for k, c in self._c.items()}


EX = FakeEx()
DB = FakeDB()
core.C._http = httpx.AsyncClient(transport=httpx.MockTransport(lambda r: EX.handler(r)), headers=dict(DR.UA))
core.db = lambda: DB
OID = [5000]


def reset(ex=None, db=None):
    """A fresh exchange and database, and every in-memory cache of the tracker emptied (as after a restart)."""
    global EX, DB
    EX = ex or FakeEx()
    DB = db or FakeDB()
    core.db = lambda: DB
    for s in live._SLOTS.values():
        s.data, s.at, s.ok_at, s.err, s.err_at = None, 0.0, None, None, None
    live._SPECS.clear()
    live._GAP_SEEN.clear()
    recon._DATA.update(at=0.0, data=None)
    recon._CACHE.update(at=0.0, out=None)
    pnl._DS.update(at=0.0, data=None)
    core.CIDS.at = 0.0
    core.CIDS.by24, core.CIDS.fixes = {}, {}
    health._OBS.update(deep_at=0.0, modes=None)
    routes._HEALTH.update(at=0.0, out=None)
    activity._EXTREMES.clear()
    core.C.cool_until = 0.0
    core.C.stats.update(auth_ok=None, auth_at=None)


def cid(desk, tid, suffix=""):
    return core.cid_base(core.desks()[desk].cid_salt, tid)[:30 - len(suffix)] + suffix


def add_order(t, sym, side, size, client_id, *, otype="market_order", stype=None, stop_px=None, limit_px=None,
              src="api", ip=SERVER_IP, state="closed", unfilled=0, avg=None, osrc=None, oid=None, resting=False):
    OID[0] += 1
    oid = oid or str(OID[0])
    o = {"id": int(oid), "created_at": iso(t), "updated_at": iso(t + 0.5), "client_order_id": client_id,
         "product_symbol": sym, "product_id": PID[sym], "side": side, "size": size, "unfilled_size": unfilled,
         "state": state, "order_type": otype, "stop_order_type": stype, "stop_price": stop_px, "limit_price": limit_px,
         "average_fill_price": avg, "paid_commission": "0.01", "reduce_only": bool(stype), "time_in_force": "gtc",
         "stop_trigger_method": "mark_price" if stype else None, "cancellation_reason": None, "bracket_order": None,
         "meta_data": {"source": src, "ip": ip, **({"order_source": osrc} if osrc else {})}}
    (EX.open_orders if resting else EX.orders).append(o)
    return oid


FID = [0]


def add_fill(t, sym, side, size, price, oid, pos_after, fee=None, src="api", unfilled_after=0):
    FID[0] += 1
    fee = fee if fee is not None else str((Decimal(size) * Decimal(str(price)) * Decimal(CV[sym]) * Decimal("0.0005")
                                           * Decimal("1.18")).quantize(Decimal("0.00000001")))
    f = {"id": f"f{FID[0]:06d}", "size": str(size), "product_symbol": sym, "product_id": PID[sym], "role": "taker",
         "side": side, "price": str(price), "commission": fee, "order_id": str(oid), "created_at": iso(t),
         "fill_type": "normal", "settling_asset_symbol": "USD", "notional": str(Decimal(size) * Decimal(str(price)) * Decimal(CV[sym])),
         "product": {"symbol": sym, "contract_value": CV[sym]},
         "meta_data": {"new_position": {"size": pos_after, "liquidation_price": "1"}, "source": src,
                       "order_type": "market_order", "rack_commission_without_gst": str((Decimal(fee) / Decimal("1.18")).quantize(Decimal("0.00000001"))),
                       "order_size": str(size), "order_unfilled_size": str(unfilled_after), "mark": str(price)}}
    EX.fills.append(f)
    return f


TX = [0]


def add_tx(t, kind, amount, balance=None, sym=None, **meta):
    TX[0] += 1
    EX.txs.append({"uuid": f"t{TX[0]:06d}", "created_at": iso(t), "transaction_type": kind, "amount": str(amount),
                   "balance": None if balance is None else str(balance), "asset_symbol": "USD", "product_symbol": sym,
                   "meta_data": meta})


def trade(desk, tid, acct, sym, side, contracts, fill, opened, *, status="open", closed=None, exit_price=None,
          pnl_usd=None, stop_id=None, stop_app=None, legs=None, reason=None, close_reason=None, fees=None, plan_px=None):
    d = core.desks()[desk]
    doc = {"_id": tid, "acct": acct, "mkt": sym, "name": f"{acct} test strategy", "product": sym, "mode": "live",
           "side": side, "contracts": contracts, "status": status, "fill": fill, "opened_at": opened,
           "created_at": opened - 2, "updated_at": closed or opened, "paper_entry": fill, "paper_entry_t": opened - 30,
           "stop": fill * (0.98 if side > 0 else 1.02), "target": fill * (1.04 if side > 0 else 0.96),
           "plan": {"price": plan_px or fill, "contracts": contracts, "margin_usd": round(fill * contracts * float(CV[sym]) / 10, 4)},
           "entry_fee": 0.01, "entry_order": {"id": None},
           "legs": legs if legs is not None else {"stop": str(fill * 0.98), "stop_id": stop_id, "stop_app": stop_app}}
    if status == "closed":
        doc.update(closed_at=closed, exit_price=exit_price, pnl_usd=pnl_usd, close_reason=close_reason or "target",
                   fees=fees, day_closed=core.ist_day(closed))
    if status in ("error", "skipped"):
        doc.update(reason=reason, fill=None, opened_at=None)
    getattr(DB, d.trades_coll).docs.append(doc)
    return doc


async def copy_all(pages=3):
    """What the background pass does: every stream copied (forward, then the backfill to the end), fills linked."""
    for name in ("orders", "fills", "tx"):
        await sync.forward(DB, name)
        for _ in range(50):
            if await sync.backfill(DB, name, pages):
                break
    for _ in range(5):
        await sync.link_fills(DB)


def states(mode="live"):
    for k, d in core.desks().items():
        getattr(DB, d.state_coll).docs.append({"_id": "state", "mode": mode if k != "premium_set01" else "off",
                                               "last_cycle_at": time.time() - 5, "errors_in_row": 0, "pick_cfg": {},
                                               "pick_log": []})


# ── the scenarios ────────────────────────────────────────────────────────────────────────────────────────────────


async def s1_matched_and_netting():
    section("S1. Matched; several strategies on one product: one netted row, the trades inside, nothing counted twice")
    reset()
    states()
    live.GAP_SHOW_S = 0.0
    t0 = NOW - 3 * 3600
    a = trade("crypto", "TA|1", "TA-01", "BTCUSD", 1, 3, 41000.0, t0)
    b = trade("premium_btc", "TB|1", "TB-02", "BTCUSD", -1, 2, 41500.0, t0 + 60)
    o1 = add_order(t0, "BTCUSD", "buy", 3, cid("crypto", a["_id"]))
    add_fill(t0, "BTCUSD", "buy", 3, 41000.0, o1, 3)
    o2 = add_order(t0 + 60, "BTCUSD", "sell", 2, cid("premium_btc", b["_id"]))
    add_fill(t0 + 60, "BTCUSD", "sell", 2, 41500.0, o2, 1)
    sa = add_order(t0 + 1, "BTCUSD", "sell", 3, cid("crypto", a["_id"], "s"), otype="limit_order", stype="stop_loss_order",
                   stop_px="40180", limit_px="40000", state="pending", resting=True)
    sb = add_order(t0 + 61, "BTCUSD", "buy", 2, cid("premium_btc", b["_id"], "s"), otype="limit_order",
                   stype="stop_loss_order", stop_px="42330", limit_px="42500", state="pending", resting=True)
    a["legs"]["stop_id"], b["legs"]["stop_id"] = sa, sb
    EX.position("BTCUSD", 1, 40000.0)
    await copy_all()
    snap = await live.snapshot(force=True)
    row = next(r for r in snap["recon"] if r["product"] == "BTCUSD")
    check("BTCUSD: Delta +1, the two trades +3 and -2 net +1: matched", row["status"] == "matched" and row["diff"] == 0,
          row)
    pos = [p for p in snap["positions"] if p["product"] == "BTCUSD"]
    check("one position row for the product (never one per trade)", len(pos) == 1, len(pos))
    check("its breakdown holds both trades, each with its desk and strategy",
          sorted((b_["desk"], b_["strategy"]) for b_ in pos[0]["trades"]) == [("crypto", "TA-01"), ("premium_btc", "TB-02")],
          pos[0]["trades"])
    check("the account's open P&L is Delta's own figure, once", snap["account"]["unrealised"] == 2.0,
          snap["account"]["unrealised"])
    check("both trades protected by their own resting stops", all(b_["protection"]["state"] == "protected"
                                                                 for b_ in pos[0]["trades"]), pos[0]["trades"])
    rep = await recon.report(force=True)
    check("no mismatch now and none in the history", not rep["current"] and not rep["history"], rep["history"][:1])
    check("every fill attributed to its trade (both app)", all(k["kind"] == "app" for k in (await recon.shared())["join"]["kinds"]),
          [k["kind"] for k in (await recon.shared())["join"]["kinds"]])


async def s2_app_more_and_manual_btc():
    section("S2. BTCUSD 4-5 Dec 2026 rebuilt: 8 short trades, then a SELL 14 and a BUY 20 from the Delta mobile app")
    reset()
    states()
    live.GAP_SHOW_S = 0.0
    t0 = NOW - 20 * 3600
    trades = []
    pos = 0
    for i in range(8):
        desk = "crypto" if i < 5 else "premium_btc"
        tr = trade(desk, f"BT|{i}", f"BT-{i:02d}", "BTCUSD", -1, 1, 51000.0 + i, t0 + i * 60)
        o = add_order(t0 + i * 60, "BTCUSD", "sell", 1, cid(desk, tr["_id"]))
        pos -= 1
        add_fill(t0 + i * 60, "BTCUSD", "sell", 1, 51000.0 + i, o, pos)
        trades.append(tr)
    t_sell = NOW - 15 * 3600
    t_buy = t_sell + 1919
    o = add_order(t_sell, "BTCUSD", "sell", 14, "", otype="limit_order", limit_px="50664", src="mobile_app", ip=TEST_IP)
    add_fill(t_sell, "BTCUSD", "sell", 14, 50664.0, o, pos - 14, src="mobile_app")
    o = add_order(t_buy, "BTCUSD", "buy", 20, None, src="mobile_app", ip=TEST_IP)
    add_fill(t_buy, "BTCUSD", "buy", 20, 49781.0, o, pos - 14 + 20, src="mobile_app")
    EX.position("BTCUSD", -2, 49900.0)
    await copy_all()
    snap = await live.snapshot(force=True)
    row = next(r for r in snap["recon"] if r["product"] == "BTCUSD")
    check("now: Delta -2, the trades -8: a mismatch of +6", (row["delta"], row["app"], row["diff"], row["status"]) ==
          (-2, -8, 6, "mismatch"), row)
    check("6 contracts of the trades are not held (premium_live's _split)", row["unheld"] == 6 and row["unmanaged"] == 0,
          row)
    rep = await recon.report(force=True)
    cur = [c for c in rep["current"] if c["product"] == "BTCUSD"]
    check("one ongoing mismatch", len(cur) == 1, rep["current"])
    c = cur[0]
    check("it started at the SELL 14 (when the account left the records)", abs(c["start"] - t_sell) < 1e-3,
          (c["start"], t_sell))
    check("the steps: -14 then +20, both outside this app", [(s["delta"], s["cause"]) for s in c["steps"]] ==
          [(-14, "outside"), (20, "outside")], c["steps"])
    check("cause established from the orders: confirmed", c["confidence"] == "confirmed", (c["confidence"], c["verdict"]))
    check("the verdict names the source: the Delta mobile app", "Delta mobile app" in c["verdict"], c["verdict"])
    check("both outside orders listed with their sizes", sorted((o_["side"], o_["size"]) for o_ in c["outside_orders"]) ==
          [("buy", 20), ("sell", 14)], c["outside_orders"])
    check("the phone's address never shown in full", all(TEST_IP not in json.dumps(c, default=str) for _ in [0]),
          [o_["source"] for o_ in c["outside_orders"]])
    check("the affected trades: the 8 shorts the account no longer holds", c["affected_n"] == 8 and
          all(a_["side"] == -1 for a_ in c["affected"]), c["affected_n"])
    check("consequence and recommended action given (the tracker sends nothing)",
          "not held" in (c["consequence"] or "") and "never sends an order" in (c["action"] or ""), c["action"])
    check("exposure in USD: 6 x 0.001 x the mark", abs(c["exposure_usd"] - 6 * 0.001 * 42000) < 1e-6, c["exposure_usd"])
    g = await health.gather(DB)
    al = health.live_alerts(g)
    check("a mismatch alert for BTCUSD", "mismatch|BTCUSD" in al, sorted(al))
    deep = health.deep_alerts(rep, [], [], [], time.time())
    check("each outside order is a critical alert", sum(1 for k in deep if k.startswith("outside|")) == 2,
          sorted(deep))


async def s3_delta_more_and_manual_eth():
    section("S3. ETHUSD: 6 long trades; the phone sells 6, sells 35, buys 42; the trades' own stops close them: +1 left")
    reset()
    states()
    live.GAP_SHOW_S = 0.0
    t0 = NOW - 20 * 3600
    pos = 0
    trs = []
    for i in range(6):
        tr = trade("crypto", f"EL|{i}", f"EL-{i:02d}", "ETHUSD", 1, 1, 1500.0 + i, t0 + i * 30)
        o = add_order(t0 + i * 30, "ETHUSD", "buy", 1, cid("crypto", tr["_id"]))
        pos += 1
        add_fill(t0 + i * 30, "ETHUSD", "buy", 1, 1500.0 + i, o, pos)
        trs.append(tr)
    t1 = NOW - 16 * 3600
    for k_, (side, size, px) in enumerate((("sell", 6, 1553.0), ("sell", 35, 1552.15), ("buy", 42, 1468.5))):
        o = add_order(t1 + k_ * 53, "ETHUSD", side, size, "", src="mobile_app", ip=TEST_IP)
        pos += size if side == "buy" else -size
        add_fill(t1 + k_ * 53, "ETHUSD", side, size, px, o, pos, src="mobile_app")
    t2 = NOW - 6 * 3600
    for i, tr in enumerate(trs):
        o = add_order(t2 + i, "ETHUSD", "sell", 1, cid("crypto", tr["_id"], "s"), otype="limit_order",
                      stype="stop_loss_order", stop_px="1323", limit_px="1306")
        pos -= 1
        add_fill(t2 + i, "ETHUSD", "sell", 1, 1322.7, o, pos)
        tr.update(status="closed", closed_at=t2 + i, exit_price=1322.7, close_reason="venue stop",
                  pnl_usd=round((1322.7 - tr["fill"]) * 0.01 - 0.02, 4), fees=0.02, day_closed=core.ist_day(t2 + i))
    EX.position("ETHUSD", 1, 1468.5)
    await copy_all()
    snap = await live.snapshot(force=True)
    row = next(r for r in snap["recon"] if r["product"] == "ETHUSD")
    check("now: Delta +1, no trade open: a mismatch of +1, all of it unmanaged",
          (row["delta"], row["app"], row["diff"], row["unmanaged"]) == (1, 0, 1, 1), row)
    p = next(p for p in snap["positions"] if p["product"] == "ETHUSD")
    check("the position's source: outside this app", p["source"] == "outside", p["source"])
    rep = await recon.report(force=True)
    c = next(c for c in rep["current"] if c["product"] == "ETHUSD")
    check("started at the phone's SELL 6", abs(c["start"] - t1) < 1e-3, c["start"])
    check("steps -6, -35, +42 (all outside), and none for the trades' own stops",
          [(s["delta"], s["cause"]) for s in c["steps"]] == [(-6, "outside"), (-35, "outside"), (42, "outside")],
          [(s["delta"], s["cause"]) for s in c["steps"]])
    check("confirmed, from the orders", c["confidence"] == "confirmed", c["verdict"])
    rev = [d for d in rep["detections"] if d["kind"] == "reversal" and d.get("product") == "ETHUSD"]
    check("the BUY 42 reversed the account (-35 to +7): flagged, as an outside order's", len(rev) == 1 and
          rev[0]["severity"] == "critical", rev)
    check("no reversal flagged for the app's own fills", all("not sent by this app" in d["title"] for d in rev), rev)
    g = await health.gather(DB)
    al = health.live_alerts(g)
    check("alerts: the mismatch and the unexpected position", {"mismatch|ETHUSD", "unexpected|ETHUSD"} <= set(al),
          sorted(al))


async def s4_opposite_side():
    section("S4. Opposite sides: the trades +2, Delta -1")
    reset()
    states()
    live.GAP_SHOW_S = 0.0
    t0 = NOW - 3600
    tr = trade("crypto", "OP|1", "OP-01", "BTCUSD", 1, 2, 42000.0, t0)
    o = add_order(t0, "BTCUSD", "buy", 2, cid("crypto", tr["_id"]))
    add_fill(t0, "BTCUSD", "buy", 2, 42000.0, o, 2)
    o = add_order(t0 + 100, "BTCUSD", "sell", 3, None, src="web", ip=TEST_IP)
    add_fill(t0 + 100, "BTCUSD", "sell", 3, 42010.0, o, -1, src="web")
    EX.position("BTCUSD", -1, 42010.0)
    await copy_all()
    snap = await live.snapshot(force=True)
    row = next(r for r in snap["recon"] if r["product"] == "BTCUSD")
    check("held 0, unheld 2, unmanaged 1, difference -3", (row["held"], row["unheld"], row["unmanaged"], row["diff"]) ==
          (0, 2, 1, -3), row)
    rep = await recon.report(force=True)
    c = rep["current"][0]
    check("the website's SELL 3 explains it, confirmed", c["confidence"] == "confirmed" and "Delta website" in c["verdict"],
          c["verdict"])


async def s5_partial_missing_stop_orphan_duplicate():
    section("S5. Partial fills, a missing stop, an orphaned stop, a duplicate exit")
    reset()
    states()
    live.GAP_SHOW_S = 0.0
    t0 = NOW - 5 * 3600
    a = trade("gold", "GA|1", "GA-01", "XAUTUSD", 1, 5, 3700.2, t0, stop_id="999999")     # its stop is not resting
    o = add_order(t0, "XAUTUSD", "buy", 5, cid("gold", a["_id"]))
    add_fill(t0, "XAUTUSD", "buy", 3, 3700.0, o, 3, unfilled_after=2)
    add_fill(t0 + 1, "XAUTUSD", "buy", 2, 3700.5, o, 5)
    d = trade("gold", "GD|1", "GD-01", "XAUTUSD", 1, 2, 3710.0, t0 + 100, status="closed", closed=t0 + 900,
              exit_price=3720.0, pnl_usd=0.019, fees=0.001)
    o = add_order(t0 + 100, "XAUTUSD", "buy", 2, cid("gold", d["_id"]))
    add_fill(t0 + 100, "XAUTUSD", "buy", 2, 3710.0, o, 7)
    o = add_order(t0 + 900, "XAUTUSD", "sell", 2, cid("gold", d["_id"], "x"))
    add_fill(t0 + 900, "XAUTUSD", "sell", 2, 3720.0, o, 5)
    o = add_order(t0 + 901, "XAUTUSD", "sell", 2, cid("gold", d["_id"], "s"), otype="limit_order", stype="stop_loss_order",
                  stop_px="3690", limit_px="3680")
    add_fill(t0 + 901, "XAUTUSD", "sell", 2, 3719.0, o, 3)                                # the duplicate exit
    add_order(t0 + 902, "XAUTUSD", "sell", 2, cid("gold", d["_id"], "t"), otype="limit_order",
              stype="take_profit_order", stop_px="3800", limit_px="3800", state="pending", resting=True)   # orphan
    add_order(NOW - 30, "XAUTUSD", "buy", 4, "", otype="limit_order", limit_px="3740", state="open", unfilled=1,
              resting=True, src="mobile_app", ip=TEST_IP)
    EX.open_orders[-1]["size"], EX.open_orders[-1]["unfilled_size"] = 4, 1
    EX.position("XAUTUSD", 3, 3700.2)
    await copy_all()
    snap = await live.snapshot(force=True)
    p = next(p for p in snap["positions"] if p["product"] == "XAUTUSD")
    br = next(b for b in p["trades"] if b["trade_id"] == "GA|1")
    check("a trade whose stop is not resting and not watched: unprotected", br["protection"]["state"] == "unprotected",
          br["protection"])
    check("the position: unprotected (no stop covers it)", p["protection"] == "unprotected", p["protection"])
    row = next(r for r in snap["recon"] if r["product"] == "XAUTUSD")
    check("the account holds 3, the trades 5 (the duplicate exit sold 2 more)", (row["delta"], row["app"]) == (3, 5), row)
    check("the orphaned target counted", row["orphan_orders"] == 1, row)
    shared = await recon.shared(force=True)
    x = shared["join"]["per"][("gold", "GA|1")]
    check("the entry filled in two parts: size 5, VWAP 3700.2", x["E"] == 5 and x["entry_px"] == Decimal("3700.2"),
          (x["E"], x["entry_px"]))
    rep = await recon.report(force=True)
    dup = [d_ for d_ in rep["detections"] if d_["kind"] == "duplicate" and d_["trade_id"] == "GD|1"]
    check("the second exit found: a duplicate exit, critical", len(dup) == 1 and dup[0]["severity"] == "critical", dup)
    c = next(c for c in rep["current"] if c["product"] == "XAUTUSD")
    check("the mismatch's cause: the trade's own exits differ from its size, confirmed",
          c["by_cause"] == {"exit_size_differs": -2} and c["confidence"] == "confirmed", (c["by_cause"], c["confidence"]))
    g = await health.gather(DB)
    al = health.live_alerts(g)
    check("alerts: unprotected position (critical), orphaned order, partially filled order",
          al.get("unprotected|XAUTUSD", {}).get("severity") == "critical" and "orphan|XAUTUSD" in al
          and any(k.startswith("partial|") for k in al), sorted(al))


async def s6_refused_and_trace():
    section("S6. A refused entry; Trace Trade from the signal to the final P&L")
    reset()
    states()
    t0 = NOW - 7200
    trade("crypto", "RF|1", "RF-01", "BTCUSD", 1, 1, 42000.0, t0, status="error",
          reason="Delta refused the entry: insufficient_margin")
    tr = trade("crypto", "TR|1", "TR-01", "BTCUSD", 1, 3, 40000.5, t0 + 60, status="closed", closed=t0 + 3600,
               exit_price=40100.0, pnl_usd=0.1567, fees=0.14177789, plan_px=40000.0)
    o = add_order(t0 + 61, "BTCUSD", "buy", 3, cid("crypto", tr["_id"]))
    add_fill(t0 + 61, "BTCUSD", "buy", 3, 40000.5, o, 3, fee="0.07080089")
    o = add_order(t0 + 3600, "BTCUSD", "sell", 3, cid("crypto", tr["_id"], "t"), otype="limit_order",
                  stype="take_profit_order", stop_px="40100", limit_px="40100")
    add_fill(t0 + 3600, "BTCUSD", "sell", 3, 40100.0, o, 0, fee="0.07097700")
    await copy_all()
    out = await routes.tracker_orders(scope="failed", from_=None, to=None, product=None, desk=None, strategy=None, q=None,
                                      limit=100, before=None, _user={})
    body = json.loads(out.body)
    check("the refused entry is listed with Delta's reason", any(r["trade_id"] == "RF|1" and "insufficient_margin" in
                                                                 r["reason"] for r in body["orders"]), body)
    tc = await activity.trace("crypto", "TR|1")
    whats = [s_["what"] for s_ in tc["steps"]]
    check("trace: signal, desk, entry sent, entry filled, target filled, closed, in time order",
          whats[0] == "Signal" and "Entry sent to Delta" in whats and "Take-profit filled" in whats
          and whats.index("Entry filled") < whats.index("Take-profit filled"), whats)
    r = tc["row"]
    check("its P&L from Delta's fills, exactly: gross 0.2985, fees 0.14177789, net 0.15672211",
          (r["gross"], r["fees"], r["net"]) == (0.2985, 0.14177789, 0.15672211), (r["gross"], r["fees"], r["net"]))
    check("marked exchange-confirmed; the app's own figure beside it", r["basis"] == "confirmed" and r["app_net"] == 0.1567,
          (r["basis"], r["app_net"]))
    check("slippage against the plan: +0.5 on 40000 = 0.125 bps", r["slippage_bps"] == 0.125, r["slippage_bps"])
    check("MFE / MAE from Delta's candles", tc["extremes"] and tc["extremes"].get("mfe_usd") is not None, tc["extremes"])
    lb = pnl.strategies(await pnl.dataset(force=True), None, None)
    rf = next(x for x in lb if x["strategy"] == "RF-01")
    check("the leaderboard counts the refusal against its strategy", rf["rejected"] == 1 and rf["sent"] == 1, rf)


async def s7_auth_ratelimit_restart_db():
    section("S7. Delta refuses the keys; Delta's rate limit; a restart; the database failing")
    reset()
    states()
    EX.fail.update({"/v2/positions": 401, "/v2/orders": 401, "/v2/wallet": 401})      # keys refused: every signed read
    trade("crypto", "AU|1", "AU-01", "BTCUSD", 1, 2, 42000.0, NOW - 600)
    snap = await live.snapshot(force=True)
    row = next(r for r in snap["recon"] if r["product"] == "BTCUSD")
    check("positions never read: every product 'stale', never a false mismatch", row["status"] == "stale", row)
    check("the client knows the keys were refused", core.C.stats["auth_ok"] is False, core.C.stats["auth_ok"])
    g = await health.gather(DB)
    cs = {c["key"]: c for c in health.checks(g)}
    check("health: authentication critical", cs["auth"]["status"] == "critical", cs["auth"])
    al = health.live_alerts(g)
    check("alerts: keys refused and positions stale, and no mismatch from a read that failed",
          "api|auth" in al and "stale|positions" in al and not any(k.startswith("mismatch") for k in al), sorted(al))
    check("the error shown holds no key or signature", "test-key" not in json.dumps(snap["fresh"]) and
          "test-secret" not in json.dumps(snap["fresh"]), snap["fresh"]["positions"])
    EX.fail.clear()
    EX.n429 = 1
    before = len(EX.requests)
    try:
        await core.C.get("/v2/wallet/balances")
        hit = None
    except core.TrackerError as exc:
        hit = str(exc)
    check("a 429: refused with Delta's wait", hit and "rate limit" in hit, hit)
    check("Delta's reset (5 s) honoured", core.C.cool_until > time.time() + 3, core.C.cool_until - time.time())
    try:
        await core.C.get("/v2/wallet/balances")
    except core.TrackerError:
        pass
    check("while it lasts, no request is even sent", len(EX.requests) == before + 1, len(EX.requests) - before)
    core.C.cool_until = 0.0
    section("S7b. Restart: progress kept in dtk_state, nothing copied twice")
    reset()
    t0 = NOW - 4000
    for i in range(7):
        o = add_order(t0 + i * 600, "BTCUSD", "buy", 1, None, src="api", ip=SERVER_IP)
        add_fill(t0 + i * 600, "BTCUSD", "buy", 1, 42000.0, o, i + 1)
    sync.PAGE = 3
    await copy_all()
    n1 = await DB.dtk_fills.count_documents({})
    st1 = await sync.state(DB, "fills")
    db_kept, ex_kept = DB, EX
    reset(ex_kept, db_kept)                       # a restart: every cache gone, the database and Delta as they were
    for i in range(2):
        o = add_order(NOW - 100 + i, "BTCUSD", "sell", 1, None)
        add_fill(NOW - 100 + i, "BTCUSD", "sell", 1, 42100.0, o, 6 - i)
    req0 = len(EX.requests)
    await sync.forward(DB, "fills")
    n2 = await DB.dtk_fills.count_documents({})
    st2 = await sync.state(DB, "fills")
    check("before: 7 fills copied (pages of 3, to Delta's earliest)", n1 == 7 and st1.get("back_done"), (n1, st1))
    check("after the restart: only what is new read (from the kept progress), 9 in all, none twice",
          n2 == 9 and st2["newest_us"] > st1["newest_us"], (n2, st2.get("newest_us")))
    asked = [p for _m, p, _s in EX.requests[req0:] if p.startswith("/v2/fills")]
    check("the read started from the newest copied row (start_time), not from scratch",
          asked and all("start_time=" in p for p in asked), asked)
    await sync.forward(DB, "fills")
    check("the same pages read again change nothing", await DB.dtk_fills.count_documents({}) == 9,
          await DB.dtk_fills.count_documents({}))
    sync.PAGE = 500
    section("S7c. The database failing: answers, never a crash")

    class Broken(FakeDB):
        def __getattr__(self, name):
            if name.startswith("__"):
                raise AttributeError(name)

            class C_:
                def find(self, *a, **k):
                    raise RuntimeError("database unreachable")

                async def find_one(self, *a, **k):
                    raise RuntimeError("database unreachable")

                async def count_documents(self, *a, **k):
                    raise RuntimeError("database unreachable")
            return C_()
    reset(db=Broken())
    g = await health.gather(DB)
    cs = {c["key"]: c for c in health.checks(g)}
    check("health: the database critical, with why", cs["db"]["status"] == "critical" and "unreachable" in cs["db"]["detail"],
          cs["db"])
    out = await health.observe(DB)
    check("the monitoring pass survives it", isinstance(out, dict), out)
    resp = await routes.tracker_overview(_user={})
    check("the page's overview answers an error (HTTP 500), not a crash", resp.status_code in (500, 503),
          resp.status_code)


async def s8_missing_history():
    section("S8. A difference older than the copied history: Unresolved - insufficient evidence")
    reset()
    states()
    live.GAP_SHOW_S = 0.0
    t0 = NOW - 3600
    tr = trade("crypto", "MH|1", "MH-01", "BTCUSD", 1, 1, 42000.0, t0)
    o = add_order(t0, "BTCUSD", "buy", 1, cid("crypto", tr["_id"]))
    add_fill(t0, "BTCUSD", "buy", 1, 42000.0, o, 6)          # the account already held 5 before the history starts
    EX.position("BTCUSD", 6, 42000.0)
    await copy_all()
    rep = await recon.report(force=True)
    c = rep["current"][0]
    check("the gap of +5 already there when the history starts", c["from_before_history"] and
          rep["gap_at_history_start"].get("BTCUSD") == 5, (c["from_before_history"], rep["gap_at_history_start"]))
    check("shown as 'Unresolved — insufficient evidence', never guessed", c["confidence"] == "unresolved" and
          "Unresolved — insufficient evidence" in c["verdict"], c["verdict"])


def s9_daily_pnl_ist_midnight():
    section("S9. Daily P&L, exact: realised + fees + funding + unrealised change; deposits never P&L; IST midnight")
    D = "2026-11-10"
    b0, b1, b2 = core.day_start(D), core.day_start(core.next_day(D)), core.day_start(core.next_day(D, 2))
    cv = {"BTCUSD": Decimal("0.001")}

    def f(fid, t, signed, px, pos):
        return {"_id": fid, "at": t, "us": int(t * 1e6), "product": "BTCUSD", "signed": signed, "size": abs(signed),
                "side": "buy" if signed > 0 else "sell", "price": px, "fee": "0", "pos_after": pos}

    def tx(tid, t, kind, amount, bal, gst=None):
        return {"_id": tid, "at": t, "us": int(t * 1e6), "type": kind, "amount": amount, "balance": bal, "asset": "USD",
                "product": None if kind == "deposit" else "BTCUSD", "gst": gst}
    fills = [f("a", b0 + 4.5 * 3600, 10, "40000", 10), f("b", b0 + 9.5 * 3600, -4, "41000", 6)]
    txs = [tx("t0", b0 + 3.5 * 3600, "deposit", "1000", "1000"),
           tx("t1", b0 + 4.5 * 3600, "commission", "-0.236", "999.764", "-0.036"),
           tx("t2", b0 + 9.5 * 3600, "cashflow", "4", "1003.764"),
           tx("t3", b0 + 9.5 * 3600 + 0.001, "commission", "-0.09676", "1003.66724", "-0.01476"),
           tx("t4", b1 + 6.5 * 3600, "funding", "-0.05", "1003.61724")]
    marks = [{"sym": "BTCUSD", "at": b1, "mark": "40500"}, {"sym": "BTCUSD", "at": b2, "mark": "40000"}]
    live_pos = [{"product": "BTCUSD", "size": 6, "upnl": "1.2"}]
    rows = pnl.daily(txs, fills, marks, cv, live_pos, {"BTCUSD": Decimal("40200")}, b2 + 6 * 3600)
    r0, r1, r2 = rows
    check("three IST days", [r["day"] for r in rows] == [D, core.next_day(D), core.next_day(D, 2)], [r["day"] for r in rows])
    check("day 1: realised 4, fees -0.33276, unrealised change +3, net 6.66724 exactly",
          (r0["realised"], r0["fees"], r0["unreal_change"], r0["net"]) ==
          (Decimal("4"), Decimal("-0.33276"), Decimal("3.000"), Decimal("6.66724")),
          (r0["realised"], r0["fees"], r0["unreal_change"], r0["net"]))
    check("the deposit is not P&L (a flow)", r0["flow_in"] == Decimal("1000") and r0["net"] < 10, r0["flow_in"])
    check("GST from Delta's own figure on each fee", r0["gst"] == Decimal("-0.05076"), r0["gst"])
    check("day 2: the mark falls 500 on 6 contracts: -3; funding -0.05; net -3.05",
          (r1["unreal_change"], r1["funding"], r1["net"]) == (Decimal("-3.000"), Decimal("-0.05"), Decimal("-3.050")),
          (r1["unreal_change"], r1["funding"], r1["net"]))
    check("today: marked to the live mark only (yesterday's unrealised not counted again): +1.2",
          r2["net"] == Decimal("1.2000"), r2["net"])
    check("unrealised chained back from Delta's figure now: 0 at today's start, 3 at day 2's",
          (r2["u_start"], r1["u_start"]) == (Decimal("0.0000"), Decimal("3.000")), (r2["u_start"], r1["u_start"]))
    check("day 2's return on its starting equity (balance 1003.66724 + unrealised 3)",
          r1["ret_basis"] == "equity at 00:00 IST" and abs(r1["ret_pct"] - Decimal("-3.05") / Decimal("1006.66724") * 100)
          < Decimal("1e-20"), (r1["ret_basis"], r1["ret_pct"]))
    check("day 1 has no return: it started with nothing in the account (no divide by zero)", r0["ret_pct"] is None,
          r0["ret_pct"])
    edge = [f("e1", b1 - 1, 1, "40000", 7), f("e2", b1, 1, "40000", 8)]
    rows2 = pnl.daily([], fills + edge, marks, cv, [{"product": "BTCUSD", "size": 8, "upnl": "0"}],
                      {"BTCUSD": Decimal("40000")}, b1 + 60)
    check("23:59:59 IST belongs to that day, 00:00:00 IST to the next", (rows2[0]["fills"], rows2[1]["fills"]) == (3, 1),
          (rows2[0]["fills"], rows2[1]["fills"]))
    late = [tx("tx0", b0 + 3600, "cashflow", "2", "1002")] + txs
    rows3 = pnl.daily(late, fills, marks, cv, live_pos, {"BTCUSD": Decimal("40200")}, b2 + 6 * 3600)
    check("a trading transaction older than the first copied fill: that day's net unavailable, never zero",
          rows3[0]["net"] is None and rows3[0]["realised"] == Decimal("6") and rows3[0]["why_missing"],
          (rows3[0]["net"], rows3[0]["why_missing"]))
    ps = pnl.period_sums(rows, rows[-1]["day"])
    check("periods: today, yesterday, week, month and lifetime", ps["today"]["net"] == 1.2 and
          ps["yesterday"]["net"] == -3.05, (ps["today"]["net"], ps["yesterday"]["net"]))
    m = pnl.metrics(rows, [])
    check("max drawdown on cumulative net: -3.05", m["max_dd"] == -3.05, m["max_dd"])
    section("S9b. The wallet chain; funding shared by the trades that held the position")
    led = pnl.ledger_summary(txs, b0, b2)
    check("opening 0 + transactions = closing; no chain break", led["checks"]["matches_closing"] and
          led["checks"]["chain_breaks_n"] == 0 and led["closing"] == 1003.61724, led["checks"])
    check("deposits apart from trading P&L, and the two add up", led["excluded_from_pnl"] == 1000.0 and
          led["checks"]["equals_net"], (led["trading_pnl"], led["excluded_from_pnl"]))
    bad = txs[:3] + [tx("t3x", b0 + 9.5 * 3600 + 0.001, "commission", "-0.09676", "1003.70000")] + txs[4:]
    led2 = pnl.ledger_summary(bad, b0, b2)
    check("a balance that does not follow from the one before: a chain break, located", led2["checks"]["chain_breaks_n"]
          >= 1 and led2["checks"]["chain_breaks"][0]["id"] == "t3x", led2["checks"]["chain_breaks"][:1])
    j = {"fills": fills, "per": {
        ("crypto", "A"): {"t": {"product": "BTCUSD"}, "entered": True, "q": 4, "t_open": b0 + 4.5 * 3600, "t_close": None,
                          "closed": False},
        ("crypto", "B"): {"t": {"product": "BTCUSD"}, "entered": True, "q": 2, "t_open": b0 + 4.5 * 3600, "t_close": None,
                          "closed": False}}}
    share, left = pnl.funding_shares(j, [tx("fz", b1 + 3600, "funding", "-0.06", "1")])
    check("funding -0.06 on the account's +6: -0.04 and -0.02 to the trades of +4 and +2, nothing left over",
          (share[("crypto", "A")], share[("crypto", "B")], left["BTCUSD"]) == (Decimal("-0.04"), Decimal("-0.02"), Decimal("0.00")),
          (share, left))
    # a day whose fees pass half its gross: the day rows hold Decimals, and the alert must not mix them with floats
    al = health.deep_alerts({}, [], [{"day": D, "fees": Decimal("-2.5"), "gross": Decimal("3.0")}], [], b1)
    check("a day's fees above half its gross P&L: a warning (Decimal day rows)", f"fees|{D}" in al, sorted(al))
    al = health.deep_alerts({}, [], [{"day": D, "fees": Decimal("-2.5"), "gross": None}], [], b1)
    check("a day with no gross (unrealised unknown): no fee alert, no error", f"fees|{D}" not in al, sorted(al))
    # the drawdown in %: of the daily returns chained, so a deposit (or a history that starts on the deposit day) never
    # inflates it: +10%, -20%, +5% -> the index 1.10, 0.88, 0.924: the fall from 1.10 to 0.88 is -20%
    Z = Decimal(0)
    rows3 = [{"day": f"2026-11-1{i}", "net": n, "fills": 1, "ret_pct": r, "fees": Z, "funding": Z, "other_trading": Z,
              "gross": n, "realised_net": n, "gst": Z, "gst_known": True, "equity_start": e}
             for i, (n, r, e) in enumerate(((Decimal("0.1"), Decimal("10"), Decimal("1")),
                                            (Decimal("-0.22"), Decimal("-20"), Decimal("1.1")),
                                            (Decimal("0.044"), Decimal("5"), Decimal("0.88"))))]
    m3 = pnl.metrics(rows3, [])
    check("max drawdown %: -20 (time-weighted), and in dollars -0.22", (m3["max_dd_pct"], m3["max_dd"]) == (-20.0, -0.22),
          (m3["max_dd_pct"], m3["max_dd"]))


async def s10_routes_and_read_only():
    section("S10. Every tab's route answers on real-shaped data, and nothing here can trade")
    reset()
    states()
    live.GAP_SHOW_S = 0.0
    t0 = NOW - 20 * 3600
    for i in range(3):
        tr = trade("crypto", f"RO|{i}", f"RO-{i:02d}", "BTCUSD", -1, 1, 51000.0, t0 + i * 60)
        o = add_order(t0 + i * 60, "BTCUSD", "sell", 1, cid("crypto", tr["_id"]))
        add_fill(t0 + i * 60, "BTCUSD", "sell", 1, 51000.0, o, -(i + 1))
    # another program on this server (the same address, not this app's client order ids): a sell and a buy back
    for k_, (side, after) in enumerate((("sell", -4), ("buy", -3))):
        o = add_order(t0 + 500 + k_ * 60, "BTCUSD", side, 1, f"other-bot-{k_}", src="api", ip=SERVER_IP)
        add_fill(t0 + 500 + k_ * 60, "BTCUSD", side, 1, 51000.0, o, after)
    add_tx(t0 - 100, "deposit", "300", "300")
    add_tx(t0 + 30, "commission", "-0.03", "299.97", "BTCUSD", gst="-0.0045")
    add_tx(NOW - 3600, "funding", "-0.01", "299.96", "BTCUSD")
    EX.position("BTCUSD", -3, 51000.0)
    await copy_all()
    await runner.one_pass(DB, backfill=True, marks=True)
    w0 = {k: v for k, v in DB.writes().items()}
    calls = {
        "live": routes.tracker_live(force=True, _user={}),
        "overview": routes.tracker_overview(_user={}),
        "orders_open": routes.tracker_orders(scope="open", from_=None, to=None, product=None, desk=None, strategy=None,
                                             q=None, limit=100, before=None, _user={}),
        "orders_history": routes.tracker_orders(scope="history", from_=None, to=None, product=None, desk=None,
                                                strategy=None, q=None, limit=100, before=None, _user={}),
        "fills": routes.tracker_fills(from_=None, to=None, product=None, kind=None, desk=None, strategy=None, q=None,
                                      limit=100, before=None, _user={}),
        "trades": routes.tracker_trades(from_=None, to=None, kind="all", desk=None, strategy=None, product=None,
                                        basis=None, status=None, q=None, limit=100, _user={}),
        "analytics": routes.tracker_analytics(from_=None, to=None, _user={}),
        "strategies": routes.tracker_strategies(from_=None, to=None, _user={}),
        "strategy": routes.tracker_strategy(desk="crypto", acct="RO-00", mkt="BTCUSD", from_=None, to=None, _user={}),
        "timeline": routes.tracker_timeline(from_=core.next_day(core.ist_day(NOW), -1), to=None, groups=None, product=None, desk=None, strategy=None,
                                            q=None, severity=None, limit=200, before=None, _user={}),
        "trace": routes.tracker_trace(desk="crypto", id="RO|0", extremes=True, _user={}),
        "recon": routes.tracker_recon(_user={}),
        "ledger": routes.tracker_ledger(from_=None, to=None, kind=None, type=None, product=None, limit=100,
                                        before=None, _user={}),
        "health": routes.tracker_health(_user={}),
        "alerts": routes.tracker_alerts(status=None, severity=None, product=None, strategy=None, from_=None, to=None,
                                        limit=100, _user={}),
        "coverage": routes.tracker_coverage(_user={}),
    }
    bodies = {}
    for name, coro in calls.items():
        resp = await coro
        bodies[name] = (resp.status_code, json.loads(resp.body))
    bad = {k: v for k, v in bodies.items() if v[0] != 200}
    check("every tab's route answers 200", not bad, {k: v[1] for k, v in bad.items()})
    every = json.dumps(bodies)
    check("no address is ever shown in full: not this server's, not a phone's", SERVER_IP not in every and
          TEST_IP not in every, [ip for ip in (SERVER_IP, TEST_IP) if ip in every])
    fl_ = bodies["fills"][1]["fills"]
    mine_ = {f["source"] for f in fl_ if f["kind"] == "app"}
    other_ = {f["source"] for f in fl_ if f["kind"] == "outside"}
    check("this app's orders read 'API from this server'; another program here is outside, from this server too",
          mine_ == {"API from this server"} and other_ == {"API from this server"}, (mine_, other_))
    ov = bodies["overview"][1]
    check("the overview: ten quick answers, the account, P&L by period", len(ov.get("answers") or []) == 10 and
          ov["account"]["ok"] and "today" in ov["periods"], [a["q"] for a in ov.get("answers") or []])
    check("currency: Delta's own INR rate (balance_inr / balance = 85)", ov["currency"]["inr_rate"] == 85.0,
          ov["currency"])
    un = next((a for a in ov.get("answers") or [] if a["q"] == "Unknown or manual trades?"), {})
    check("'Unknown or manual trades?' names the other program's 2 orders, red", un.get("status") == "bad" and
          str(un.get("a", "")).startswith("2 order"), un)
    tl = bodies["timeline"][1]
    check("the timeline holds the trades' fills and the account's position changes",
          tl["counts"].get("fill", 0) >= 3 and tl["counts"].get("position", 0) >= 3, tl["counts"])
    w1 = DB.writes()
    others = {k: (w0.get(k, 0), v) for k, v in w1.items() if not k.startswith("dtk_") and v != w0.get(k, 0)}
    check("opening every tab wrote nothing but the tracker's own collections", not others, others)
    desk_colls = {d.trades_coll for d in core.desks().values()} | {d.state_coll for d in core.desks().values()}
    check("the desks' trades and states were never written by the tracker",
          all(DB.writes().get(c, 0) == w0.get(c, 0) for c in desk_colls), {c: DB.writes().get(c) for c in desk_colls})
    check("every request the tracker sent to Delta was a GET", EX.requests and all(m == "GET" for m, _p, _s in EX.requests),
          {m for m, _p, _s in EX.requests})
    check("Delta's order client (every order, cancel, leverage change) never reached", not ORDER_CALLS, ORDER_CALLS)
    methods = {m for r in routes.router.routes for m in getattr(r, "methods", set())}
    check("the tracker's routes: GET only", methods <= {"GET", "HEAD"}, methods)
    src = inspect.getsource(core.ReadOnlyDelta)
    sends = [w for w in (".post(", ".put(", ".patch(", ".delete(", ".request(", ".send(", ".stream(") if w in src]
    params = list(inspect.signature(core.ReadOnlyDelta.get).parameters)
    check('its Delta client sends nothing but GET: no other verb in it, no method argument, signs "GET" only',
          not sends and "http.get(" in src and params == ["self", "path", "signed", "paced"] and '"GET"' in src,
          (sends, params))
    pkg = Path(core.__file__).parent
    text = "\n".join(p.read_text(encoding="utf-8") for p in sorted(pkg.glob("*.py")))
    text += Path(routes.__file__).read_text(encoding="utf-8")
    banned = [r"\bset_mode\(", r"\bflatten\(", r"\bclose_trade\(", r"\bbook_closed\(", r"\bbook_all_closed\(",
              r"\bset_leverage\(", r"\b_place_legs\(", r"\b_cancel_leg\(", r"\b_close_own\(", r"\.market\(",
              r"\.bracket\(", r"\bstop_order\(", r"\bsafety_stop\(", r"\bcancel_order\(", r"\bcancel_stops\(",
              r"\bDelta\(", r"\bset_pick\(", r"\bset_risk\(", r"@router\.(post|put|patch|delete)"]
    found = [b for b in banned if re.search(b, text)]
    check("the tracker never calls a desk's or Delta's acting function (and has no write route)", not found, found)


def s11_speed():
    section("S11. Speed: a large account (20,000 fills, 5,000 trades) joined and reported in seconds")
    reset()
    states()
    t0 = NOW - 60 * 86400
    fills, trades_ = [], []
    pos = 0
    for i in range(5000):
        desk = ("crypto", "premium_btc", "gold")[i % 3]
        sym = "XAUTUSD" if desk == "gold" else "BTCUSD"
        tid = f"P|{i}"
        t = t0 + i * 1000
        trades_.append({"_id": tid, "desk": desk, "acct": f"S-{i % 40}", "mkt": sym, "product": sym, "side": 1,
                        "contracts": 2, "status": "closed", "fill": 100.0, "opened_at": t, "closed_at": t + 500,
                        "exit_price": 101.0, "pnl_usd": 0.001, "mode": "live", "plan": {"price": 100.0}})
        for k_, (signed, suf) in enumerate(((2, ""), (-2, "x"))):
            cid_ = core.cid_base(core.desks()[desk].cid_salt, tid)[:30 - len(suf)] + suf
            fills.append({"_id": f"F{i}-{k_}", "at": t + k_ * 500, "us": int((t + k_ * 500) * 1e6), "product": sym,
                          "side": "buy" if signed > 0 else "sell", "size": 2, "signed": signed,
                          "price": "100" if signed > 0 else "101", "fee": "0.0001", "linked": True, "cid": cid_,
                          "cid24": cid_[:24], "pos_after": 2 if signed > 0 else 0})
    for i in range(10000):
        t = t0 + 5000 * 1000 + i * 10
        fills.append({"_id": f"O{i}", "at": t, "us": int(t * 1e6), "product": "ETHUSD", "side": "buy", "size": 1,
                      "signed": 1 if i % 2 == 0 else -1, "price": "1500", "fee": "0.0001", "linked": True, "cid": None,
                      "cid24": None, "pos_after": 1 if i % 2 == 0 else 0})
    fills.sort(key=lambda f: f["us"])
    for tr in trades_:
        getattr(DB, core.desks()[tr["desk"]].trades_coll).docs.append(tr)
    asyncio.run(core.CIDS.refresh(DB, force=True))
    cv = {"BTCUSD": Decimal("0.001"), "XAUTUSD": Decimal("0.001"), "ETHUSD": Decimal("0.01")}
    a = time.perf_counter()
    out = recon.analyse(fills, trades_, cv, [], {}, time.time(), [])
    b = time.perf_counter()
    j = out["join"]
    rows = pnl.trade_rows(j, cv, {}, {}, time.time())
    days = pnl.daily([], fills, [], cv, [], {}, time.time())
    c = time.perf_counter()
    check(f"reconciliation of 20,000 fills and 5,000 trades in {b - a:.2f} s (under 10)", b - a < 10, b - a)
    check(f"trade rows and 60 days of daily P&L in {c - b:.2f} s (under 10)", c - b < 10 and len(rows) == 5000,
          (c - b, len(rows), len(days)))
    check("every app fill attributed to its trade", sum(1 for k in j["kinds"] if k["kind"] == "app") == 10000,
          sum(1 for k in j["kinds"] if k["kind"] == "app"))


async def s12_one_lot_rewrite():
    section("S12. One lot (9 Dec 2026): a trade rewritten at one contract is read as Delta traded it (live_lot1_fix)")
    reset()
    states()
    t0 = NOW - 3 * 3600
    # Delta: a 5-contract trade, 3700 -> 3710; the desk's record: the same trade rewritten at one contract
    efee, xfee = 5 * 3700 * 0.001 * 0.0005 * 1.18, 5 * 3710 * 0.001 * 0.0005 * 1.18
    net5 = 5 * 10 * 0.001 - efee - xfee
    tr = trade("gold", "OL|1", "OL-01", "XAUTUSD", 1, 1, 3700.0, t0, status="closed", closed=t0 + 600, exit_price=3710.0,
               pnl_usd=round(net5 / 5, 8), fees=round((efee + xfee) / 5, 8))
    tr.update(entry_fee=round(efee / 5, 8), exit_fee=round(xfee / 5, 8), lot_fix={"from": 5, "at": NOW - 60},
              plan={"price": 3700.0, "contracts": 1, "margin_usd": 0.37, "lots": 1})
    o = add_order(t0, "XAUTUSD", "buy", 5, cid("gold", tr["_id"]))
    add_fill(t0, "XAUTUSD", "buy", 5, 3700.0, o, 5)
    o = add_order(t0 + 600, "XAUTUSD", "sell", 5, cid("gold", tr["_id"], "x"))
    add_fill(t0 + 600, "XAUTUSD", "sell", 5, 3710.0, o, 0)
    await copy_all()
    await recon.shared(force=True)
    rep = await recon.report(force=True)
    size = [d for d in rep["detections"] if d["trade_id"] == "OL|1" and d["kind"] in ("quantity", "duplicate", "missing")]
    check("without its original: the one-lot record reads as a size mismatch (what the originals are for)",
          sorted(d["kind"] for d in size) == ["duplicate", "quantity"], [(d["kind"], d["detail"]) for d in size])
    orig = {"contracts": 5, "contracts_open": 5, "pnl_usd": round(net5, 8), "fees": round(efee + xfee, 8),
            "entry_fee": round(efee, 8), "exit_fee": round(xfee, 8),
            "plan": {"price": 3700.0, "contracts": 5, "margin_usd": 1.85, "lots": 5}}
    DB.live_lot1_fix.docs.append({"_id": "live_delta_trades|OL|1", "coll": "live_delta_trades", "trade_id": "OL|1",
                                  "from": 5, "at": NOW - 60, "orig": orig})
    shared = await recon.shared(force=True)
    x = shared["join"]["per"][("gold", "OL|1")]
    check("with it: read as 5 contracts, which its own fills open and close (confirmed)",
          (x["q"], x["E"], x["X"], x["confirmed"]) == (5, 5, -5, True), (x["q"], x["E"], x["X"], x["confirmed"]))
    t = next(t for t in shared["trades"] if t["_id"] == "OL|1")
    check("its original P&L, fees and plan read back; a field the tracker never reads (contracts_open) left out",
          t["pnl_usd"] == orig["pnl_usd"] and t["fees"] == orig["fees"] and t["plan"]["contracts"] == 5
          and "contracts_open" not in t, t)
    rep = await recon.report(force=True)
    left = [(d["kind"], d["title"]) for d in rep["detections"] if d["trade_id"] == "OL|1"]
    check("no detection of any kind left for it (size, price, fees, P&L)", not left, left)
    check("the desk's record itself untouched: still one contract, P&L at one lot",
          DB.live_delta_trades.docs[0]["contracts"] == 1 and DB.live_delta_trades.docs[0]["pnl_usd"] == round(net5 / 5, 8),
          DB.live_delta_trades.docs[0])
    check("the tracker wrote nothing to the desks' records or the originals",
          DB.live_delta_trades.writes == 0 and DB.live_lot1_fix.writes == 0,
          (DB.live_delta_trades.writes, DB.live_lot1_fix.writes))

    class _Down:
        def find(self, *_a, **_k):
            raise RuntimeError("database down")

    DB._c["live_lot1_fix"] = _Down()
    rows = [{"_id": "OL|1", "desk": "gold", "contracts": 1}]
    n = await recon.as_traded(DB, rows)
    check("the originals unreadable: the records as they are, never an error", n == 0 and rows[0]["contracts"] == 1,
          (n, rows))
    DB._c.pop("live_lot1_fix", None)
    n = await recon.as_traded(DB, rows)
    check("no originals at all (before any rewrite): nothing read back", n == 0 and rows[0]["contracts"] == 1, (n, rows))


async def every_tab(day_from):
    """Every tab's answer, as the page reads it."""
    w = dict(from_=day_from, to=None, _user={})
    calls = {
        "live": routes.tracker_live(force=True, _user={}), "overview": routes.tracker_overview(_user={}),
        "orders_open": routes.tracker_orders(scope="open", product=None, desk=None, strategy=None, q=None, limit=2000, before=None, **w),
        "orders_history": routes.tracker_orders(scope="history", product=None, desk=None, strategy=None, q=None, limit=2000, before=None, **w),
        "orders_failed": routes.tracker_orders(scope="failed", product=None, desk=None, strategy=None, q=None, limit=2000, before=None, **w),
        "fills": routes.tracker_fills(product=None, kind=None, desk=None, strategy=None, q=None, limit=3000, before=None, **w),
        "trades": routes.tracker_trades(kind="all", desk=None, strategy=None, product=None, basis=None, status=None, q=None, limit=5000, **w),
        "analytics": routes.tracker_analytics(**w), "strategies": routes.tracker_strategies(**w),
        "timeline": routes.tracker_timeline(groups=None, product=None, desk=None, strategy=None, q=None, severity=None, limit=1000, before=None, **w),
        "recon": routes.tracker_recon(_user={}),
        "ledger": routes.tracker_ledger(kind=None, type=None, product=None, limit=2000, before=None, **w),
        "health": routes.tracker_health(_user={}),
        "alerts": routes.tracker_alerts(status=None, severity=None, product=None, strategy=None, from_=None, to=None, limit=2000, _user={}),
    }
    out = {}
    for name, coro in calls.items():
        routes._HEALTH.update(at=0.0, out=None)
        r = await coro
        out[name] = json.loads(r.body) if r.status_code == 200 else {"status": r.status_code, "body": r.body.decode()}
    return out


async def s13_deleted_strategy():
    section("S13. A strategy deleted from a desk (25 Dec 2026): gone from every tab, the account's figures untouched")
    reset()
    desks0 = {k: PL.DESKS[k] for k in PL.DESKS}
    PL._db, db0 = (lambda: DB), PL._db
    states()
    live.GAP_SHOW_S = 0.0
    A, B = "H1-RIB", "RU-02"                       # A on the gold desk (deleted) and on Premium Gold (kept); B stays
    t0, day = NOW - 30 * 3600, core.next_day(core.ist_day(NOW), -3)
    pos, ids = [0], {"A": [], "keep": []}

    def one(desk, tid, acct, t, side, px, out_px=None, held=600, stop=False):
        """A real trade with its orders and fills on Delta, and what they moved in the wallet."""
        n = 1 if side > 0 else -1
        word, back = ("buy", "sell") if side > 0 else ("sell", "buy")
        cash = (out_px - px) * side * 0.001 if out_px else None
        f = lambda p: round(p * 0.001 * 0.0005 * 1.18, 8)
        tr = trade(desk, tid, acct, "XAUTUSD", side, 1, px, t, stop_app=px * 0.98, **({} if out_px is None else dict(
            status="closed", closed=t + held, exit_price=out_px, pnl_usd=round(cash - f(px) - f(out_px), 8),
            fees=round(f(px) + f(out_px), 8))))
        pos[0] += n
        o = [add_order(t, "XAUTUSD", word, 1, cid(desk, tid))]
        x = [add_fill(t, "XAUTUSD", word, 1, px, o[0], pos[0], fee=str(f(px)))["id"]]
        add_tx(t, "commission", -f(px), sym="XAUTUSD", gst="0")
        if out_px is not None:
            pos[0] -= n
            o.append(add_order(t + held, "XAUTUSD", back, 1, cid(desk, tid, "s" if stop else "x"), stype="stop_loss_order" if stop else None,
                               stop_px=out_px if stop else None))
            x.append(add_fill(t + held, "XAUTUSD", back, 1, out_px, o[1], pos[0], fee=str(f(out_px)))["id"])
            add_tx(t + held, "cashflow", round(cash, 8), sym="XAUTUSD")
            add_tx(t + held, "commission", -f(out_px), sym="XAUTUSD", gst="0")
        ids["A" if (desk, acct) == ("gold", A) else "keep"] += [tid, *o, *x]
        return tr
    add_tx(t0 - 5000, "deposit", "300", "300")
    one("gold", f"{A}|XAUTUSD|1", A, t0, 1, 3700.0, 3720.0)
    one("gold", f"{A}|XAUTUSD|2", A, t0 + 2000, -1, 3710.0, 3750.0, stop=True)
    one("gold", f"{A}|XAUTUSD|5", A, t0 + 2900, 1, 3700.0, 3701.0, held=300)      # ... and its exit filled twice: a mismatch
    pos[0] -= 1
    o = add_order(t0 + 3300, "XAUTUSD", "sell", 1, cid("gold", f"{A}|XAUTUSD|5", "x"))
    ids["A"] += [o, add_fill(t0 + 3300, "XAUTUSD", "sell", 1, 3701.0, o, pos[0], fee="0.0021")["id"]]
    one("gold", f"{B}|XAUTUSD|1", B, t0 + 4000, 1, 3705.0, 3712.0)
    one("premium_gold", f"{A}|XAUTUSD|7", A, t0 + 6000, 1, 3700.0, 3730.0)
    one("gold", f"{B}|XAUTUSD|2", B, t0 + 8000, 1, 3700.0)
    for tid, st, why in ((f"{A}|XAUTUSD|3", "error", "Delta refused the order"), (f"{A}|XAUTUSD|4", "skipped", "the order did not fill")):
        trade("gold", tid, A, "XAUTUSD", 1, 1, 3700.0, NOW - 900, status=st, reason=why)
        ids["A"].append(tid)
    o = add_order(t0 + 9000, "XAUTUSD", "sell", 1, "phone-1", src="mobile_app", ip=TEST_IP)      # an outside order
    add_fill(t0 + 9000, "XAUTUSD", "sell", 1, 3702.0, o, pos[0] - 1, src="mobile_app")
    EX.position("XAUTUSD", pos[0] - 1, 3700.0)
    for n_, (desk, acct, title) in enumerate((("gold", A, f"High slippage: {A} XAUTUSD"), ("gold", None, f"Unconfirmed execution: {A}"),
                                              ("gold", B, f"High slippage: {B} XAUTUSD"), ("premium_gold", A, f"High slippage: {A} XAUTUSD"),
                                              ("gold", None, "Engine stalled with positions open: Gold desk"))):
        who = {"severity": "warning", "title": title, "product": "XAUTUSD", "desk": desk, "strategy": acct}
        DB.dtk_alerts.docs.append({"_id": f"al{n_}", "key": f"al{n_}", "src": "test", "kind": "slippage", "first_seen": t0 + 100,
                                   "last_seen": t0 + 200, "resolved_at": None, "status": "active", "count": 1, **who})
        DB.dtk_events.docs.append({"_id": f"ev{n_}", "at": t0 + 100, "kind": "alert_raised", "group": "recon", **who})
    getattr(DB, core.desks()["gold"].state_coll).docs[0].update(
        pick_cfg={f"{A}|XAUTUSD": {"on": False, "contracts": 1}},
        pick_log=[{"key": f"{k}|XAUTUSD", "at": t0 + 50, "from": {"on": True, "contracts": 1}, "to": {"on": False, "contracts": 1}} for k in (A, B)])
    await copy_all()
    await runner.one_pass(DB, backfill=True, marks=True)
    was = await every_tab(day)
    gone_, kept_ = json.dumps("|".join(ids["A"])), ids["keep"]
    miss = [i for i in ids["A"] if i not in json.dumps(was)]
    check("before: the tabs show the strategy's trades, orders and fills", not miss, miss)

    r = await PL.delete_picks("gold", [f"{A}|XAUTUSD"], "DELETE")
    check("deleted from the gold desk with its 3 closed real trades", r["ok"] and r["trades"] == 3, r)
    now_ = await every_tab(day)                       # at once: no cache emptied here, no minute waited
    bad = {k: v for k, v in now_.items() if "status" in v and "body" in v}
    check("every tab still answers", not bad, bad)
    # a number id as a whole number only: a clock time's fraction (".150630") holds an id such as 5063 now and then
    whole = lambda i: re.compile(rf"(?<![\d.]){i}(?!\d|\.\d)" if i.isdigit() else re.escape(i))
    left = {i: [k for k, v in now_.items() if whole(str(i)).search(json.dumps(v))] for i in ids["A"]}
    check("no trade, order or fill of it on any tab, at once", not any(left.values()), {i: v for i, v in left.items() if v})

    def named(x, found, path=""):                     # every object that names the gold desk and the strategy
        if isinstance(x, dict):
            if x.get("desk") == "gold" and A in (str(x.get("strategy")), *re.findall(r"[\w-]+", str(x.get("title")))):
                found.append((path, x))
            for k, v in x.items():
                named(v, found, f"{path}.{k}")
        elif isinstance(x, list):
            for v in x:
                named(v, found, path)
        return found
    f0, f1 = named(was, []), named(now_, [])
    check("nothing names it on the gold desk any more: rows, events, alerts, switch log", len(f0) > 10 and not f1, (len(f0), f1[:3]))
    lost = [i for i in kept_ if i in json.dumps(was) and i not in json.dumps(now_)]
    check("the same strategy on Premium Gold, and the gold desk's other strategy, keep every trade, order and fill", kept_ and not lost, lost)
    own = lambda b: sorted((t["key"], t["net"], t["fees"], t["funding_est"]) for t in b["trades"]["trades"] if t["id"] in kept_)
    check("... with the same results", len(own(now_)) == 3 and own(was) == own(now_), (own(was), own(now_)))
    al = lambda b: sorted(a["id"] for a in b["alerts"]["alerts"] if a["id"].startswith("al"))
    check("its two stored alerts are gone, the other three stay, and the active count follows",
          al(was) == ["al0", "al1", "al2", "al3", "al4"] and al(now_) == ["al2", "al3", "al4"]
          and was["health"]["alerts_active"]["warning"] - now_["health"]["alerts_active"]["warning"] >= 2,
          (al(was), al(now_), was["health"]["alerts_active"], now_["health"]["alerts_active"]))
    acct = lambda b: (b["overview"]["periods"], b["overview"]["lifetime"]["net_total"], b["overview"]["account"]["balance"], b["analytics"]["days"],
                      b["analytics"]["by_product"], b["ledger"]["summary"], b["ledger"]["rows"], [x["ok"] for x in b["ledger"]["reconciliation"]])
    drop = lambda x: re.sub(r'"(at|held_s|mtm|u_end|u_start)": [^,}]+', "", json.dumps(x))
    check("the account's own figures (each day's P&L, the wallet and its ledger) are the same to the cent",
          drop(acct(was)) == drop(acct(now_)), [i for i, (p, q) in enumerate(zip(acct(was), acct(now_))) if drop(p) != drop(q)])
    rec = lambda b: ([(r["product"], r["app"], r["delta"], r["diff"], r["status"]) for r in b["recon"]["now"]], b["recon"]["gap_at_history_start"],
                     [(e["product"], e["start"], e["end"], e["max_gap"], e["gap"], e["verdict"], e["steps_n"]) for e in b["recon"]["history"]],
                     [o["order_id"] for o in b["recon"]["outside"]])
    step = lambda b: [s for e in b["recon"]["history"] for s in e["steps"] if s["cause"] == "exit_size_differs"]
    check("a mismatch one of its trades caused stays in the history, without its name", len(step(was)) == len(step(now_)) == 1
          and step(was)[0].get("strategy") == A and not {"strategy", "trade_id", "desk"} & set(step(now_)[0]), (step(was), step(now_)))
    iss = lambda b: [(d["kind"], d.get("desk"), d.get("strategy")) for d in b["recon"]["detections"]]
    check("the issue found on that trade is no longer listed", ("duplicate", "gold", A) in iss(was) and not [d for d in iss(now_) if d[1:] == ("gold", A)],
          (iss(was), iss(now_)))
    check("the comparison with Delta is the same: none of its old orders reads as an outside or unknown one", rec(was) == rec(now_)
          and len(now_["recon"]["outside"]) == 1 and now_["overview"]["activity"]["outside_orders_24h"] == was["overview"]["activity"]["outside_orders_24h"],
          (rec(was), rec(now_)))
    kinds = lambda b: sorted({f["kind"] for f in b["fills"]["fills"]})
    check("the fills left: this app's and the outside one, none unknown", kinds(now_) == ["app", "outside"], kinds(now_))
    s0, s1 = was["strategies"]["account_vs_strategies"], now_["strategies"]["account_vs_strategies"]
    a_net = sum(t["net"] for t in was["trades"]["trades"] if t["id"] in ids["A"] and t["status"] == "closed")
    check("the strategies' total loses exactly its result, the account's stays, and the page says how much was deleted, by no name",
          abs(s0["strategies_net"] - s1["strategies_net"] - a_net) < 2e-6 and s0["account_realised_net"] == s1["account_realised_net"]
          and s1["deleted_trades"] == 3 and abs(s1["deleted_net"] - a_net) < 2e-6 and "the 3 closed trades of strategies deleted" in s1["explained_by"]
          and "deleted" not in s0["explained_by"] and A not in s1["explained_by"], (s0, s1, a_net))
    check("trades counted today, refused today: without it", was["overview"]["activity"]["rejected_today"] == 1
          and now_["overview"]["activity"]["rejected_today"] == 0 and now_["orders_failed"]["n"] == 0 and was["orders_failed"]["n"] == 2,
          (was["overview"]["activity"], now_["overview"]["activity"]))
    r1 = await routes.tracker_trace(desk="gold", id=f"{A}|XAUTUSD|1", extremes=False, _user={})
    r2 = await routes.tracker_strategy(desk="gold", acct=A, mkt="XAUTUSD", from_=None, to=None, _user={})
    r3 = await routes.tracker_strategy(desk="premium_gold", acct=A, mkt="XAUTUSD", from_=None, to=None, _user={})
    check("its trace and its detail: not found; the other desk's: there", (r1.status_code, r2.status_code, r3.status_code) == (404, 404, 200),
          (r1.status_code, r2.status_code, r3.status_code))
    r = await routes.tracker_orders(scope="history", from_=day, to=None, product=None, desk=None, strategy=None, q=None, limit=3, before=None, _user={})
    p1 = json.loads(r.body)
    r = await routes.tracker_orders(scope="history", from_=day, to=None, product=None, desk=None, strategy=None, q=None, limit=2000,
                                    before=p1["next_before"], _user={})
    got = [x["id"] for x in p1["orders"] + json.loads(r.body)["orders"]]
    check("the order history pages past the hidden orders: all the others, once each", p1["more"] and len(p1["orders"]) == 3
          and got == [x["id"] for x in now_["orders_history"]["orders"]], (got, [x["id"] for x in now_["orders_history"]["orders"]]))

    section("S13b. A delete cut short; a strategy added back")
    half = dict(next(t for t in DB.live_delta_trades.docs if t["_id"] == f"{B}|XAUTUSD|1"))
    DB.live_deleted_strategies.docs.append({"_id": f"gold|trade|{half['_id']}", "kind": "trade", "desk": "gold", "trade_id": half["_id"],
                                            "key": f"{B}|XAUTUSD", "mode": "live", "status": "closed", "doc": half})
    PL._DELETES["gold"] += 1
    b = await every_tab(day)
    check("a trade copied but not yet taken off its desk is still shown, once, with its orders and fills",
          [t["id"] for t in b["trades"]["trades"]].count(half["_id"]) == 1 and own(b) == own(now_)
          and [x["id"] for x in b["orders_history"]["orders"]] == [x["id"] for x in now_["orders_history"]["orders"]]
          and b["fills"]["fills"] == now_["fills"]["fills"], own(b))
    DB.live_deleted_strategies.docs.pop()
    PL.DESKS["gold"] = desks0["gold"]                  # the strategy is on the desk again, with a trade made since
    PL._DELETES["gold"] += 1
    t = trade("gold", f"{A}|XAUTUSD|9", A, "XAUTUSD", 1, 1, 3700.0, NOW - 60)
    DB.dtk_alerts.docs.append({**DB.dtk_alerts.docs[0], "_id": "al9", "key": "al9", "first_seen": time.time() + 1})
    b = await every_tab(day)
    mine = [x["id"] for x in b["trades"]["trades"] if x["desk"] == "gold" and x["strategy"] == A]
    check("added back: its new trade and new alert show, none of the deleted ones", mine == [t["_id"]] and al(b) == ["al2", "al3", "al4", "al9"],
          (mine, al(b)))
    PL.DESKS.update(desks0)
    PL._DELETED.clear()
    PL._db = db0


# ── the options desks (28 Dec 2026) ──────────────────────────────────────────────────────────────────────────────

_REAL_TIME = time.time
OPOS: dict = {}                                       # contract -> what the account holds of it


def clock(t=None):
    """The time every module reads: `t`, running on from there (None: the real one)."""
    if t is None:
        time.time = _REAL_TIME
        return
    m0 = time.monotonic()
    time.time = lambda: t + (time.monotonic() - m0)


def contract(sym, mark):
    CV[sym], PID[sym] = "0.001", 170000 + len(PID)
    EX.marks[sym], EX.funding[sym] = str(mark), None


def opt_copy(desk, acct, pid, legs, lots=1, at=None):
    """A copy as delta_options_live makes it (its own functions), before any order: legs = [(contract, side, ratio)]."""
    d = OD.DESKS[desk]
    pick = next(p for p in d.picks if p.acct == acct)
    doc = {"_id": f"{acct}|{d.mkt}|{pid}", "entry_t": at - 60, "setup": "test", "entry": 100.0, "open": True,
           "legs": [{"sym": s, "side": sd, "ratio": r, "entry_t": at - 60, "exit_t": None} for s, sd, r in legs]}
    c = OD._new_copy(d, pick, doc, lots)
    c.update(created_at=at - 1, updated_at=at, capital_usd=10.0)
    DB.live_opt_trades.docs.append(c)
    return c


def opt_fill(c, i, qty, px, t, *, recorded=True, fee="0.002"):
    """One order of a leg: on Delta, and in the desk's record as delta_options_live._manage writes it."""
    x = c["legs"][i]
    oid = add_order(t, x["sym"], "buy" if qty > 0 else "sell", abs(qty),
                    OD._cid(c["_id"], i, len(x["fills"]) + int(x.get("tries") or 0)), otype="limit_order", limit_px=str(px))
    x["tries"] = int(x.get("tries") or 0) + 1
    OPOS[x["sym"]] = OPOS.get(x["sym"], 0) + qty
    add_fill(t, x["sym"], "buy" if qty > 0 else "sell", abs(qty), px, oid, OPOS[x["sym"]], fee=fee)
    if recorded:
        x["held"], x["cash"], x["fees"] = x["held"] + qty, x["cash"] - qty * px, x["fees"] + float(fee)
        x["fills"].append({"at": t + 0.3, "qty": qty, "price": px, "fee": float(fee), "id": oid})
        c.update(opened_at=c.get("opened_at") or t, filled=True)
    return oid


def opt_settle(sym, t, px, fee):
    """Delta settles a contract: one fill for the whole position, its order a code; and the order it writes for itself."""
    n = OPOS.get(sym, 0)
    if not n:
        return None
    side = "buy" if n < 0 else "sell"
    f = add_fill(t, sym, side, abs(n), px, uuid.uuid4().hex, 0, fee=fee, src=None)
    f["fill_type"] = "settlement"
    add_order(t, sym, side, abs(n), None, otype="limit_order", limit_px=str(px), src=None, ip=None)
    OPOS[sym] = 0
    EX.positions.pop(sym, None)
    return f


def opt_book(c, i, px, t, fee=0.0):
    """The desk books an expired leg, as delta_options_live._manage does (the fee its own estimate)."""
    x = c["legs"][i]
    h = x["held"]
    x["fees"], x["cash"] = x["fees"] + fee, x["cash"] + h * px
    x["fills"].append({"at": t, "qty": -h, "price": px, "fee": None, "id": None, "settle": True})
    x.update(settled=True, settle_px=px, settle_src="Delta's settlement price", held=0)


def opt_positions():
    for sym, n in OPOS.items():
        if n:
            EX.position(sym, n, float(EX.marks[sym]))


def opt_states(at, **live_):
    DB.live_opt_state.docs[:] = [
        {"_id": "opt_crypto", "mode": "live", "last_cycle_at": at - 5, "errors_in_row": 0, "paper_age_s": 60.0,
         "pick_cfg": {"DXB-07|BTC_OPT": {"lots": 1, "on": False}}, "added_picks": [], "pick_log": [], **live_},
        {"_id": "opt_gold", "mode": "off", "last_cycle_at": at - 9e5, "errors_in_row": 0}]


async def looks(t, beat=False):
    """The account, the alerts and the health checks as they are at time t (every cache emptied first); `beat`: every
    desk's pass and the copy of Delta's history ran just before it."""
    clock(t)
    if beat:
        opt_states(t)
        for k, d in core.desks().items():
            for st in getattr(DB, d.state_coll).docs:
                st["last_cycle_at"] = t - 5
        for st in DB.dtk_state.docs:
            if st.get("last_ok"):
                st["last_ok"] = t - 5
    reset(EX, DB)
    core.C.stats.update(auth_ok=True, auth_at=t, last_ok_at=t)
    snap = await live.snapshot(force=True)
    g = await health.gather(DB)
    rep = await recon.report(force=True)
    al = {**health.live_alerts(g), **health.deep_alerts(rep, [], [], [], t)}
    return snap, rep, al, {c["key"]: c for c in health.checks(g)}


async def s14_options_desks():
    section("S14. The options desks (28 Dec 2026): their positions, orders and trades known as this app's own")
    reset()
    states()
    OPOS.clear()
    live.GAP_SHOW_S = 0.0
    day = datetime.fromtimestamp(NOW + 2 * 86400, UTC).strftime("%d%m%y")
    late = datetime.fromtimestamp(NOW + 9 * 86400, UTC).strftime("%d%m%y")
    CALL, PUT, WING, FAR = f"C-BTC-52400-{day}", f"P-BTC-46800-{day}", f"C-BTC-54000-{day}", f"P-BTC-38000-{late}"
    for s, m in ((CALL, 90), (PUT, 45), (WING, 20), (FAR, 700)):
        contract(s, m)
    exp = OD.parse(CALL)[3]
    t0 = NOW - 5 * 3600
    a = opt_copy("opt_crypto", "DXB-17", 1, [(CALL, -1, 1), (PUT, -1, 1)], at=t0)
    opt_fill(a, 0, -1, 91.0, t0)
    opt_fill(a, 1, -1, 54.0, t0 + 1)
    b = opt_copy("opt_crypto", "DXB-16", 2, [(CALL, -1, 2), (WING, 1, 2)], at=t0 + 600)
    b["legs"][1]["tries"] = 3                          # three tries that did not fill: the next order's id counts them
    opt_fill(b, 1, 2, 22.0, t0 + 600)
    opt_fill(b, 0, -2, 95.0, t0 + 601)
    far = opt_copy("opt_crypto", "DXB-07", 3, [(FAR, -1, 1)], lots=2, at=t0 + 700)
    opt_fill(far, 0, -2, 800.0, t0 + 700)
    opt_fill(far, 0, 1, 750.0, t0 + 900)               # part closed: one of its two contracts bought back
    f = trade("crypto", "FU|1", "FU-01", "BTCUSD", 1, 1, 42000.0, t0)
    o = add_order(t0, "BTCUSD", "buy", 1, cid("crypto", f["_id"]))
    add_fill(t0, "BTCUSD", "buy", 1, 42000.0, o, 1)
    f["legs"]["stop_id"] = add_order(t0 + 1, "BTCUSD", "sell", 1, cid("crypto", f["_id"], "s"), otype="limit_order",
                                     stype="stop_loss_order", stop_px="41000", limit_px="40900", state="pending", unfilled=1,
                                     resting=True)
    EX.position("BTCUSD", 1, 42000.0)
    opt_positions()
    opt_states(NOW)
    await copy_all()
    snap, rep, al, cs = await looks(NOW)
    rec = {r["product"]: r for r in snap["recon"]}
    check("each contract: Delta = the desk's legs (CALL -3 from two strategies, WING +2, FAR -1 of a leg part closed)",
          {s: (rec[s]["app"], rec[s]["delta"], rec[s]["status"]) for s in (CALL, PUT, WING, FAR)} ==
          {CALL: (-3, -3, "matched"), PUT: (-1, -1, "matched"), WING: (2, 2, "matched"), FAR: (-1, -1, "matched")}, rec)
    pos = {p["product"]: p for p in snap["positions"]}
    check("each option 'watched' (its desk closes it from this server), never 'unprotected'; the futures trade 'protected'",
          [pos[s]["protection"] for s in (CALL, PUT, WING, FAR, "BTCUSD")] == ["watched"] * 4 + ["protected"],
          {s: p["protection"] for s, p in pos.items()})
    check("the position names its desk and strategies", (pos[CALL]["desks"], pos[CALL]["strategies"], pos[CALL]["source"]) ==
          (["opt_crypto"], ["DXB-16", "DXB-17"], "app"), pos[CALL])
    check("nothing to alert: no mismatch, no unexpected position, no outside order", not al, sorted(al))
    check("no mismatch in the history, no order outside this app, no issue found", not rep["history"] and not rep["outside"]
          and not rep["detections"], (rep["history"][:1], rep["outside"][:1], rep["detections"][:1]))
    check("health: the options desk's engine checked like the others, and healthy; the one that is off says so",
          cs["engine_opt_crypto"]["status"] == "healthy" and cs["engine_opt_gold"]["detail"] == "off, nothing open",
          (cs["engine_opt_crypto"], cs["engine_opt_gold"]))
    p_ = cs["protection"]
    check("'Positions protected': healthy, and it says plainly that no stop rests on Delta for the 4 options",
          p_["status"] == "healthy" and p_["value"] == "1 of 5 fully, 4 watched by this server" and
          "4 option positions: no stop rests on Delta" in p_["detail"], p_)
    exe = [c for c in cs.values() if c["group"] == "execution" and c["status"] in ("critical", "attention")]
    check("no execution check is red or orange", not exe, exe)
    ov = json.loads((await routes.tracker_overview(_user={})).body)
    ans = {x["q"]: x for x in ov["answers"]}
    check("the page's answers: App = Delta yes, no unknown trade, 'All protected?' still No with the reason, not red",
          (ans["App = Delta?"]["a"], ans["Unknown or manual trades?"]["a"], ans["All protected?"]["a"],
           ans["All protected?"]["status"]) == ("Yes", "None", "No", "warn")
          and "no stop rests on Delta" in ans["All protected?"]["detail"], ans)
    picks_on = sum(1 for p in OD.DESKS["opt_crypto"].picks) - 1        # DXB-07 is off
    check("the options desk's strategies that are on count as active", ov["activity"]["active_strategies"] ==
          sum(len(d.picks) for k, d in core.desks().items() if k != "premium_set01") + picks_on, ov["activity"])
    j = (await recon.shared())["join"]
    check("an order's role from its side: 5 entries and the one buy-back", sorted(k["role"] for k in j["kinds"] if k.get("opt")) ==
          ["close"] + ["entry"] * 5, [k for k in j["kinds"]])
    ds = await pnl.dataset(force=True)
    lb = {r["strategy"]: r for r in pnl.strategies(ds, None, None) if r["desk"] == "opt_crypto"}
    check("the leaderboard: a position of two legs is one trade; the desk's strategies listed, DXB-07 off with its trade open",
          (lb["DXB-16"]["open"], lb["DXB-16"]["contracts_open"], lb["DXB-07"]["status"], lb["DXB-07"]["open"], lb["DXB-04"]["trades"])
          == (1, 0, "off", 1, 0) and lb["DXB-17"]["recon"] == "matched", lb["DXB-16"])
    # FAR: sold 2 at 800, one bought back at 750, the other at the mark (700): (1600 - 750 - 700) x 0.001 - 0.004 of fees
    check("the open result of a leg part closed: its fills' cash and the rest at the mark, less fees",
          abs(lb["DXB-07"]["unrealised"] - 0.146) < 1e-9, lb["DXB-07"]["unrealised"])
    one = json.loads((await routes.tracker_strategy(desk="opt_crypto", acct="DXB-17", mkt=CALL, from_=None, to=None, _user={})).body)
    check("the strategy opens from a position row, which names the contract", (one.get("row") or {}).get("strategy") == "DXB-17"
          and len(one["trades"]) == 2, one.get("error"))
    tr = json.loads((await routes.tracker_trace(desk="opt_crypto", id=f"{b['_id']}|L2", extremes=False, _user={})).body)
    check("a leg's trace: its order (after three tries that did not fill), its fill and its record",
          [s_["what"] for s_ in tr["steps"]][:2] == ["Signal", "Copied by the options desk"] and
          {"Entry sent to Delta", "Entry filled", "Recorded open"} <= {s_["what"] for s_ in tr["steps"]}, tr["steps"])

    section("S14b. The options desk stalled, or the paper desk it copies silent: said, and red when nothing follows the exits")
    opt_states(NOW, last_cycle_at=NOW - 900)
    snap, _rep, al, cs = await looks(NOW)
    check("no pass for 15 minutes with options open: its engine critical, the options unprotected, alerts for both",
          cs["engine_opt_crypto"]["status"] == "critical" and cs["protection"]["status"] == "critical" and
          "engine|opt_crypto" in al and al[f"unprotected|{CALL}"]["severity"] == "critical" and
          "options desk that closes them not running" in al[f"unprotected|{CALL}"]["description"], sorted(al))
    opt_states(NOW, paper_age_s=2400.0)
    snap, _rep, al, cs = await looks(NOW)
    check("the paper desk silent 40 minutes: attention, with why", cs["engine_opt_crypto"]["status"] == "attention" and
          "silent 40 min" in cs["engine_opt_crypto"]["detail"], cs["engine_opt_crypto"])
    opt_states(NOW, errors_in_row=5, last_error="Delta refused the order", last_error_at=NOW - 60)
    _s, _r, _a, cs = await looks(NOW)
    was = cs["engine_opt_crypto"]["status"]
    opt_states(NOW, errors_in_row=5, last_error="Delta refused the order", last_error_at=NOW - 7200)
    _s, _r, _a, cs = await looks(NOW)
    check("five refused orders in a row now: degraded; the same count two hours old (only a fill resets it): healthy",
          (was, cs["engine_opt_crypto"]["status"]) == ("degraded", "healthy"), (was, cs["engine_opt_crypto"]))
    opt_states(NOW)

    section("S14c. A real fault in the options still shows: a hand trade, a contract nobody here holds, a lost fill")
    th = NOW - 1800
    o = add_order(th, PUT, "sell", 2, None, src="mobile_app", ip=TEST_IP)
    OPOS[PUT] -= 2
    add_fill(th, PUT, "sell", 2, 50.0, o, OPOS[PUT], src="mobile_app")
    STRANGER = f"C-BTC-60000-{late}"
    contract(STRANGER, 300)
    o = add_order(th + 60, STRANGER, "sell", 1, None, src="web", ip=TEST_IP)
    OPOS[STRANGER] = -1
    add_fill(th + 60, STRANGER, "sell", 1, 310.0, o, -1, src="web")
    ghost = opt_copy("opt_crypto", "DXB-73", 5, [(FAR, -1, 1)], at=th + 90)
    opt_fill(ghost, 0, -1, 690.0, th + 90)
    EX.fills.pop()                                                           # in the record, not on Delta
    EX.orders.pop()
    OPOS[FAR] += 1
    lost = opt_copy("opt_crypto", "DXB-04", 4, [(WING, -1, 1)], at=th + 120)
    opt_fill(lost, 0, -1, 21.0, th + 120, recorded=False)                    # filled on Delta, its answer lost
    opt_positions()
    await copy_all()
    snap, rep, al, cs = await looks(NOW)
    rec = {r["product"]: r for r in snap["recon"]}
    check("each difference seen: PUT -2, the stranger -1, WING -1 (not in the record), FAR +1 (not on Delta)",
          {s: rec[s]["diff"] for s in (PUT, STRANGER, WING, FAR)} == {PUT: -2, STRANGER: -1, WING: -1, FAR: 1} and
          rec[CALL]["status"] == "matched", {s: r["diff"] for s, r in rec.items()})
    check("alerts: the four mismatches, the unexpected position, both hand orders", {f"mismatch|{s}" for s in (PUT, STRANGER, WING, FAR)}
          | {f"unexpected|{STRANGER}"} <= set(al) and sum(1 for k in al if k.startswith("outside|")) == 2, sorted(al))
    cur = {c["product"]: c for c in rep["current"]}
    check("each with its cause: the phone's order confirmed; the lost fill; the fill Delta does not have unresolved",
          cur[PUT]["by_cause"] == {"outside": -2} and cur[PUT]["confidence"] == "confirmed" and
          cur[WING]["by_cause"] == {"option_fill_unrecorded": -1} and cur[WING]["confidence"] == "confirmed" and
          cur[FAR]["by_cause"] == {"option_fill_missing": 1} and cur[FAR]["confidence"] == "unresolved",
          {s: (c["by_cause"], c["confidence"]) for s, c in cur.items()})
    check("the lost fill and the missing one are issues found on their trades", sorted((d_["trade_id"], d_["severity"]) for d_ in
          rep["detections"]) == sorted([(f"{lost['_id']}|L1", "critical"), (f"{ghost['_id']}|L1", "critical")]), rep["detections"])
    check("a stranger's option is unprotected (red); PUT, part ours, 'partial'", cs["protection"]["status"] == "critical" and
          {p["product"]: p["protection"] for p in snap["positions"]}[PUT] == "partial" and f"unprotected|{STRANGER}" in al,
          {p["product"]: p["protection"] for p in snap["positions"]})
    check("the lost fill on this app's own order is not called an outside one", all(o_["product"] in (PUT, STRANGER) for o_ in
                                                                                  rep["outside"]), rep["outside"])

    section("S14d. Expiry: Delta settles the contract itself; the desk books it two minutes later")
    for oid_ in (PUT, STRANGER, WING, FAR):                                  # the account as it was before S14c
        EX.fills[:] = [f_ for f_ in EX.fills if not (f_["product_symbol"] == oid_ and core.us_of(f_["created_at"]) / 1e6 >= th - 1)]
        EX.orders[:] = [o_ for o_ in EX.orders if not (o_["product_symbol"] == oid_ and core.us_of(o_["created_at"]) / 1e6 >= th - 1)]
    DB.live_opt_trades.docs[:] = [a, b, far]
    for n_ in ("dtk_fills", "dtk_orders", "dtk_state"):
        getattr(DB, n_).docs.clear()
    long_ = opt_copy("opt_crypto", "DXB-04", 6, [(FLAT := f"P-BTC-44000-{day}", 1, 1)], at=t0 + 800)
    contract(FLAT, 5)
    opt_fill(long_, 0, 1, 6.0, t0 + 800)
    short_ = opt_copy("opt_crypto", "DXB-73", 7, [(FLAT, -1, 1)], at=t0 + 900)
    opt_fill(short_, 0, -1, 5.0, t0 + 900)                                    # the two cancel out: Delta holds none
    OPOS.update({CALL: -3, PUT: -1, WING: 2, FAR: -1, FLAT: 0})
    OPOS.pop(STRANGER, None)
    EX.positions = {k: v for k, v in EX.positions.items() if k == "BTCUSD"}
    opt_positions()
    # Delta: the call ends worth 150 (one fill of 3 for two strategies), the put and the wing worthless
    opt_settle(CALL, exp + 0.4, 150.0, "0.03")
    opt_settle(PUT, exp + 0.5, 0.0, "0")
    opt_settle(WING, exp + 0.6, 0.0, "0")
    clock(exp + 30)
    opt_states(exp + 30)
    EX.requests.clear()
    await copy_all()
    asked = [p for _m, p, _s in EX.requests if p.startswith("/v2/orders/") and not p.startswith("/v2/orders/history")]
    check("the expiries' codes are never asked for as orders (each was a failed read, every pass for a day)", not asked, asked)
    st_ = [f_ for f_ in DB.dtk_fills.docs if f_.get("fill_type") == "settlement"]
    check("... and are done with at once", len(st_) == 3 and all(f_["linked"] and not f_.get("order_missing") for f_ in st_), st_)
    snap, rep, al, cs = await looks(exp + 30, beat=True)
    rec = {r["product"]: r for r in snap["recon"]}
    check("30 s after the expiry, not booked yet: 'settling', no mismatch, no alert", {rec[s]["status"] for s in (CALL, PUT, WING)}
          == {"pending"} and not al and cs["unconfirmed"]["status"] == "healthy" and not rep["current"],
          ({s: rec[s]["status"] for s in rec}, sorted(al), rep["current"]))
    snap, rep, al, cs = await looks(exp + 700, beat=True)
    check("not booked after 11 minutes: that IS a fault (mismatch, not confirmed, found on the trade)",
          f"mismatch|{CALL}" in al and cs["unconfirmed"]["status"] == "critical" and
          any(d_["kind"] == "unconfirmed" and d_["trade_id"] == f"{a['_id']}|L1" for d_ in rep["detections"]), sorted(al))
    for c_, i, px in ((a, 0, 150.0), (a, 1, 0.0), (b, 0, 150.0), (b, 1, 0.0), (long_, 0, 0.0), (short_, 0, 0.0)):
        opt_book(c_, i, px, exp + 130, fee=0.012 * abs(c_["legs"][i]["held"]) if px else 0.0)       # its estimate of the fee
    for c_ in (a, b, long_, short_):
        c_.update(status="closed", closed_at=exp + 131, close_reason="its paper trade closed (expiry)")
    snap, rep, al, cs = await looks(exp + 400, beat=True)
    check("booked: all matched, no alert, no mismatch in the whole history, nothing found",
          all(r["status"] == "matched" for r in snap["recon"]) and not al and not rep["history"] and not rep["detections"],
          (sorted(al), rep["history"][:2], rep["detections"][:2]))
    ds = await pnl.dataset(force=True)
    legs_ = {r["id"]: r for r in ds["rows"] if r["desk"] == "opt_crypto"}
    ca, cb = legs_[f"{a['_id']}|L1"], legs_[f"{b['_id']}|L1"]
    check("the settlement shared by the legs that held it: each at Delta's price, its fee by size (0.01 and 0.02 of 0.03)",
          (ca["exit_px"], ca["exit_fee"], cb["exit_px"], cb["exit_fee"]) == (150.0, 0.01, 150.0, 0.02), (ca, cb))
    # a: sold 91, worth 150: -59 x 0.001 - 0.002 - 0.01 = -0.071; b: 2 x (95 - 150) x 0.001 - 0.002 - 0.02 = -0.132
    check("their results exact from Delta's fills, confirmed", (ca["net"], ca["basis"], cb["net"], cb["basis"]) ==
          (-0.071, "confirmed", -0.132, "confirmed") and ca["how"] == options.SETTLED, (ca["net"], cb["net"], ca["how"]))
    lb = {r["strategy"]: r for r in pnl.strategies(ds, None, None) if r["desk"] == "opt_crypto"}
    # DXB-17 = the call -0.071 and the put 54 x 0.001 - 0.002 = +0.052; DXB-16 = -0.132 and the wing -0.044 - 0.002
    check("one closed trade each, both legs in it", (lb["DXB-17"]["closed"], lb["DXB-17"]["net"], lb["DXB-16"]["closed"],
                                                    lb["DXB-16"]["net"]) == (1, -0.019, 1, -0.178), (lb["DXB-17"], lb["DXB-16"]))
    fl_ = [legs_[f"{c_['_id']}|L1"] for c_ in (long_, short_)]
    check("two legs that cancel out: Delta has nothing to settle; each closed from the record (estimated)",
          [(r["status"], r["basis"], r["net"]) for r in fl_] == [("closed", "estimated", -0.008), ("closed", "estimated", 0.003)],
          [(r["status"], r["basis"], r["net"]) for r in fl_])
    hist = json.loads((await routes.tracker_orders(scope="history", from_=core.ist_day(NOW - 86400), to=core.ist_day(exp), product=None, desk=None, strategy=None,
                                                   q=None, limit=500, before=None, _user={})).body)["orders"]
    check("the order Delta writes for itself at an expiry reads 'Settled by Delta at expiry', never 'outside this app'",
          sum(1 for o_ in hist if o_["role_text"] == "Settled by Delta at expiry") == 3 and
          not any(o_["kind"] == "outside" for o_ in hist), [(o_["kind"], o_["role_text"]) for o_ in hist])
    tl = await activity.timeline(NOW - 86400, exp + 400, limit=1000)
    ev = [e for e in tl["events"] if e["kind"] == "settled"]
    check("the timeline: three expiries told by their fills, nothing external or critical", len(ev) == 3 and
          not tl["counts"].get("external") and not any(e["severity"] == "critical" for e in tl["events"]), tl["counts"])
    check("an expiry of this app's own contracts is in no 'orders no strategy owns' list", not pnl.outside_rows(ds["join"]),
          pnl.outside_rows(ds["join"]))
    st_ = next(f_ for f_ in DB.dtk_fills.docs if f_.get("fill_type") == "settlement")
    st_.update(order_missing=True)                                           # as the ones copied before 28 Dec were marked
    _s, rep, al, _c = await looks(exp + 400, beat=True)
    check("an expiry copied before this fix ('order no longer served') is read as one too", not al and not rep["history"],
          (sorted(al), rep["history"][:1]))
    f_ = next(x for x in EX.fills if x["fill_type"] == "settlement" and x["product_symbol"] == CALL)
    f_.update(size="5")
    DB.dtk_fills.docs[:] = [d_ for d_ in DB.dtk_fills.docs if d_["_id"] != f_["id"]]
    DB.dtk_state.docs.clear()
    await copy_all()
    _s, rep, _a, _c = await looks(exp + 400)
    j = (await recon.shared())["join"]
    check("Delta settles more than the desks held (5, not 3): the 2 left over are seen", sorted(j["settle_left"].values()) ==
          [0, 0, 2] and any(h["by_cause"].get("settlement") == 2 for h in rep["history"]), (j["settle_left"], rep["history"][:1]))
    check("the desk's records never written; Delta asked with GET only, its order client never reached",
          DB.live_opt_trades.writes == 0 and DB.live_opt_state.writes == 0 and all(m == "GET" for m, _p, _s in EX.requests)
          and not ORDER_CALLS, (DB.live_opt_trades.writes, DB.live_opt_state.writes))
    DB.live_opt_trades.docs.append({"_id": "broken", "desk": "opt_crypto", "mode": "live", "status": "open", "legs": [{"i": 0}, None]})
    said = []
    warn, options.logger.warning = options.logger.warning, lambda *a_, **_k: said.append(a_)
    snap, _r, _a, _c = await looks(exp + 400)
    await looks(exp + 402)
    options.logger.warning = warn
    check("a record that cannot be read is left out, the page still answers, and the log says it once",
          bool(snap["positions"]) and len(said) == 1, (len(snap["positions"]), said))
    check("the read counters hold five busy minutes, both the same (at 300 and 100 they could only ever say '100 of 300')",
          core.C.lat.maxlen == core.C.fails.maxlen and core.C.fails.maxlen >= 3000, (core.C.lat.maxlen, core.C.fails.maxlen))
    clock()


async def main():
    await s1_matched_and_netting()
    await s2_app_more_and_manual_btc()
    await s3_delta_more_and_manual_eth()
    await s4_opposite_side()
    await s5_partial_missing_stop_orphan_duplicate()
    await s6_refused_and_trace()
    await s7_auth_ratelimit_restart_db()
    await s8_missing_history()
    s9_daily_pnl_ist_midnight()
    await s10_routes_and_read_only()
    await s12_one_lot_rewrite()
    await s13_deleted_strategy()
    await s14_options_desks()


if __name__ == "__main__":
    asyncio.run(main())
    s11_speed()
    finish()
