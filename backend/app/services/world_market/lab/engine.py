"""The BTC Strategy Lab engine: one asyncio process, 24x7, in its own container (alpha-engine-wmi-lab) with nothing
in its environment but the module's database URL. PAPER ONLY - there is no order, account or key code to reach.

    python -m app.services.world_market.lab.engine            # run for ever
    python -m app.services.world_market.lab.engine --selftest # verify every strategy and the broker, then exit

Loop: the websocket feeds the book, the tape and the tickers (every trade print checks stops, targets and resting
orders); 4 s after each minute the closed 1-minute candle is read from REST and every timeframe that closed with it
runs its strategies; every second the clock checks time limits, funding settlements, the desk's risk and owner
commands; slow pollers refresh references (ETH, gold, Nasdaq futures, USD/INR), on-chain data and the research.

Forward only: warm-up history fills indicators, but a strategy acts only on bars that close AFTER the engine is live.
Restart recovery: open positions are restored and the minutes the engine missed are replayed against them (stops,
targets, resting orders, time limits, funding) before anything new is opened."""

from __future__ import annotations

import asyncio
import json
import logging
import math
import os
import signal as _signal
import socket
import sys
import time
import traceback
from collections import defaultdict
from datetime import datetime, timezone

from .. import config as WC
from . import config as C
from . import research as R
from . import stats as ST
from . import strategies as S
from .broker import BookState, Broker, Sink
from .feed import Feed, coinmetrics, mempool, rest_candles, yahoo_bars
from .market import MarketData, intelligence, ist_day, macro_events, next_funding
from .risk import DeskRisk, clamp_settings

log = logging.getLogger("wmi_lab")
UTC = timezone.utc
OWNER = f"{socket.gethostname()}:{os.getpid()}"
FRESH_BAR_S = 150          # a closed bar older than this when it arrives updates indicators but never trades


def now_dt():
    return datetime.now(UTC)


def _jsonable(x):
    try:
        json.dumps(x)
        return True
    except (TypeError, ValueError):
        return False


def _restore_state(st: dict) -> dict:
    out = {}
    for k, v in (st or {}).items():
        if k == "_once":
            out[k] = [tuple(_tuplify(e)) if isinstance(e, list) else e for e in v]
        elif k == "imb":
            out[k] = [tuple(e) for e in v]
        elif isinstance(v, list):
            out[k] = tuple(_tuplify(v))
        else:
            out[k] = v
    return out


def _tuplify(v):
    return [tuple(_tuplify(e)) if isinstance(e, list) else e for e in v]


# --------------------------------------------------------------------------------------------- persistence
class WriteQueue:
    """Batched writes (flushed every second from a thread): the engine never waits on the database."""

    def __init__(self):
        import threading
        self.lock = threading.Lock()
        self.upserts: dict[tuple[str, str], dict | None] = {}
        self.inserts: dict[str, list] = defaultdict(list)

    def put(self, coll: str, doc: dict):
        with self.lock:
            self.upserts[(coll, doc["_id"])] = doc

    def delete(self, coll: str, _id: str):
        with self.lock:
            self.upserts[(coll, _id)] = None

    def insert(self, coll: str, doc: dict):
        with self.lock:
            self.inserts[coll].append(doc)

    def pending(self) -> bool:
        with self.lock:
            return bool(self.upserts or self.inserts)

    def flush(self, db) -> int:
        from pymongo import DeleteOne, InsertOne, ReplaceOne
        with self.lock:
            ups, self.upserts = self.upserts, {}
            ins, self.inserts = self.inserts, defaultdict(list)
        ops: dict[str, list] = defaultdict(list)
        for (coll, _id), doc in ups.items():
            ops[coll].append(DeleteOne({"_id": _id}) if doc is None else ReplaceOne({"_id": _id}, doc, upsert=True))
        for coll, docs in ins.items():
            ops[coll].extend(InsertOne(d) for d in docs)
        n = 0
        for coll, o in ops.items():
            try:
                db[coll].bulk_write(o, ordered=True)
                n += len(o)
            except Exception as exc:  # noqa: BLE001 - duplicates on a replayed insert are harmless
                log.warning("write to %s: %s", coll, str(exc)[:300])
        return n


class EngineSink(Sink):
    def __init__(self, eng: "Engine"):
        self.e = eng

    def pos(self, p):
        self.e.q.put(C.COLL["positions"], dict(p))

    def pos_gone(self, pid):
        self.e.q.delete(C.COLL["positions"], pid)

    def trade(self, tr):
        self.e.on_trade_closed(tr)

    def order(self, o):
        self.e.q.insert(C.COLL["orders"], {**o, "at": now_dt()})

    def log(self, level, msg, **kw):
        self.e.log(level, msg, **kw)


# ------------------------------------------------------------------------------------------------- engine
class Engine:
    def __init__(self, db, network: bool = True):
        self.db = db
        self.network = network
        self.md = MarketData()
        self.q = WriteQueue()
        self.sink = EngineSink(self)
        self.settings = dict(C.DEFAULT_SETTINGS)
        self.switch: dict[str, bool] = {}           # strategy key -> owner ON/OFF
        self.specs: dict[str, S.Spec] = {}
        self.meta: dict[str, dict] = {}             # key -> {verified, status, activated_t, errors}
        self.books: dict[str, BookState] = {}
        self.trades: dict[str, list] = defaultdict(list)
        self.broker = Broker(self.book, self.sink, self.fx, self.md, time.time)
        self.risk = DeskRisk()
        self.states: dict[str, dict] = defaultdict(dict)
        self.intel: dict = {}
        self.flags: dict[str, bool] = {}
        self.started = time.time()
        self.live_from: float | None = None
        self.stop = False
        self.dirty_board = True
        self.next_fund = next_funding(time.time())
        self.rate_seen: float | None = None
        self.consec_err: dict[str, int] = defaultdict(int)
        self.recent_err: list = []
        self.last = defaultdict(float)
        self.feed = Feed(self.md, on_trade=self.on_print, on_log=lambda lvl, msg, **kw: self.log(lvl, msg, **kw))

    # ---- helpers ---------------------------------------------------------------------------------------------
    def log(self, level: str, msg: str, **kw):
        doc = {"t": time.time(), "at": now_dt(), "level": level, "msg": msg[:600], **{k: v for k, v in kw.items() if _jsonable(v)}}
        self.q.insert(C.COLL["logs"], doc)
        (log.warning if level in ("warn", "error") else log.info)(msg)

    def fx(self) -> float:
        f = self.settings.get("usd_inr_fixed")
        if f:
            return float(f)
        return float(self.md.usd_inr.get("rate") or C.USD_INR_FALLBACK)

    def book(self, bid: str) -> BookState:
        if bid not in self.books:
            bs = BookState(bid, float(self.settings["capital_inr"]))
            if bid == C.DESK:
                bs.on_close.append(self._desk_closed)
            self.books[bid] = bs
        return self.books[bid]

    @staticmethod
    def rec(key: str) -> str:
        return f"{C.REC}:{key}"

    def _desk_closed(self, tr: dict):
        for m in self.risk.on_trade(tr, self.settings, time.time()):
            self.log("warn", m, book=C.DESK)

    def on_trade_closed(self, tr: dict):
        self.trades[tr["book"]].append(tr)
        doc = dict(tr)
        doc["at"] = now_dt()
        self.q.insert(C.COLL["trades"], doc)
        self.dirty_board = True

    def spec_of(self, key: str) -> S.Spec | None:
        return self.specs.get(key)

    # ---- settings / strategies -------------------------------------------------------------------------------
    def load_settings(self):
        doc = self.db[C.COLL["settings"]].find_one({"_id": "settings"}) or {}
        st = dict(C.DEFAULT_SETTINGS)
        st.update({k: v for k, v in (doc.get("values") or {}).items() if k in C.DEFAULT_SETTINGS})
        cap_changed = st["capital_inr"] != self.settings.get("capital_inr")
        self.settings = st
        self.switch = {k: bool(v) for k, v in (doc.get("strategies") or {}).items()}
        if cap_changed:
            for b in self.books.values():
                b.capital = float(st["capital_inr"])

    def active(self, key: str) -> bool:
        m = self.meta.get(key) or {}
        return bool(m.get("verified")) and m.get("status") != "error" and self.switch.get(key, True)

    def register(self, spec: S.Spec, verification: dict, created_t: float | None = None):
        self.specs[spec.key] = spec
        ok = bool(verification.get("ok"))
        old = self.db[C.COLL["strategies"]].find_one({"_id": spec.key}, {"activated_t": 1, "created_t": 1}) or {}
        meta = {"verified": ok, "status": "active" if ok else "failed_verification",
                "activated_t": old.get("activated_t") or (time.time() if ok else None),
                "created_t": old.get("created_t") or created_t or time.time()}
        self.meta[spec.key] = meta
        doc = S.spec_doc(spec)
        doc.update(verification=verification, **meta, lab_version=C.LAB_VERSION, updated_t=time.time())
        self.q.put(C.COLL["strategies"], doc)

    def verify_and_register(self):
        from . import selftest as T
        specs = list(S.CATALOG) + R.load_versions(self.db, S.BY_ID)
        prev = self.db[C.COLL["engine"]].find_one({"_id": "selftest"}) or {}
        h = T.code_hash()
        keys = sorted(sp.key for sp in specs)
        cached = prev.get("full") or {}
        if prev.get("hash") == h and sorted(cached) == keys and all(v.get("ok") for v in cached.values()):
            results = cached               # same code, same strategies: the last full verification still holds
            self.log("info", f"strategy verification reused (code {h} unchanged since {datetime.fromtimestamp(prev.get('t', 0), UTC):%d %b %H:%M} UTC)")
        else:
            results = T.verify_specs(specs)
        for sp in specs:
            self.register(sp, results.get(sp.key) or {"ok": False, "why": "not verified"})
        bad = [k for k, v in results.items() if not v.get("ok")]
        self.log("info" if not bad else "warn", f"verified {len(specs) - len(bad)} of {len(specs)} strategies"
                 + (f"; failed: {', '.join(bad)}" if bad else ""))
        acct = T.verify_broker()
        self.q.put(C.COLL["engine"], {"_id": "selftest", "t": time.time(), "broker": acct, "hash": h,
                                      "strategies": {k: {"ok": v.get("ok"), "why": v.get("why")} for k, v in results.items()},
                                      "full": results})
        if not acct.get("ok"):
            self.log("error", f"broker self-test failed: {acct.get('why')} - no strategy may trade until it passes")
            for m in self.meta.values():
                m["verified"] = False

    # ---- restore ---------------------------------------------------------------------------------------------
    def restore(self):
        db = self.db
        for tr in db[C.COLL["trades"]].find({}, {"exits": 0, "fundings": 0, "feats": 0, "at": 0}).sort("exit_t", 1):
            self.trades[tr["book"]].append(tr)
            self.book(tr["book"]).closed(tr) if tr["book"] != C.DESK else self._restore_desk_trade(tr)
        pos = list(db[C.COLL["positions"]].find({}))
        self.broker.restore(pos)
        eng = db[C.COLL["engine"]].find_one({"_id": "risk"}) or {}
        self.risk = DeskRisk(eng.get("state"))
        sts = db[C.COLL["engine"]].find_one({"_id": "states"}) or {}
        for k, v in (sts.get("states") or {}).items():
            self.states[k] = _restore_state(v)
        hb = db[C.COLL["engine"]].find_one({"_id": "engine"}) or {}
        self.last_alive = float(hb.get("t") or 0)
        self.log("info", f"restored {sum(len(v) for v in self.trades.values())} closed trades and {len(pos)} open/pending positions")

    def _restore_desk_trade(self, tr):
        b = self.book(C.DESK)
        b.realised += tr["net_inr"]
        b.n += 1
        b.last_trade_t = tr["exit_t"]

    def replay_gap(self, rows: list[list[float]], fund_hist: list[tuple[int, float]]):
        """Minutes the engine did not see, replayed against the open positions with 1-minute candles: a stop inside
        a bar fills at the stop (at the open if the bar opened beyond it); stop before target when one bar holds
        both; resting orders fill when a bar trades through them; time limits close at the bar's close; funding
        settlements inside the gap are charged at the venue's rate for that hour."""
        if not self.broker.positions or not rows:
            return
        fmap = dict(fund_hist)
        n0 = len(self.broker.positions)
        for t, o, h, l, c, _v in rows:
            end = t + 60
            for T in range(int(t) // 3600 * 3600, int(end) + 1, 3600):
                if t <= T < end and (T // 3600) % 8 == 0:
                    rate = fmap.get(T - 3600, fmap.get(T, self.md.funding_rate))
                    if rate is not None:
                        self.broker.on_funding(T, float(rate), o)
            for p in list(self.broker.positions.values()):
                s = p["side"]
                if p["status"] == "pending":
                    if (p["limit"] - l if s > 0 else h - p["limit"]) >= C.TICK and t >= p["created_t"] - 60:
                        self.broker._fill_entry(p, p["limit"], end - 1, maker=True)
                        self.sink.pos(p)
                    elif end >= p["expires"]:
                        self.broker.close(p, "not filled in time (engine was down)")
                    continue
                if "entry_t" not in p:
                    continue
                if t + 60 <= p["entry_t"]:
                    continue
                p["hi"], p["lo"] = max(p["hi"], h), min(p["lo"], l)
                worst = l if s > 0 else h
                best = h if s > 0 else l
                if (worst - p["stop"]) * s <= 0:
                    px = o if (o - p["stop"]) * s <= 0 else p["stop"]
                    self.broker._exit(p, p["qty"], px, end - 1, "stop (filled while the engine was down)", maker=False)
                elif p["target"] is not None and (best - p["target"]) * s >= C.TICK:
                    self.broker._exit(p, p["qty"], p["target"], end - 1, "target (filled while the engine was down)", maker=True)
                elif end >= p["deadline"]:
                    self.broker._exit(p, p["qty"], c, end, "time limit (engine was down)", maker=False)
        self.log("info", f"replayed {len(rows)} missed minutes against {n0} positions; {len(self.broker.positions)} remain")

    # ---- the tape ---------------------------------------------------------------------------------------------
    def on_print(self, t: float, px: float):
        if self.live_from is None:
            return
        try:
            self.broker.on_trade(t, px)
        except Exception as exc:  # noqa: BLE001
            self.log("error", f"broker on_trade: {exc}")

    # ---- bars -------------------------------------------------------------------------------------------------
    async def warm_up(self):
        md, now = self.md, time.time()
        for tf in C.TF_ORDER:
            sec = C.TF[tf]
            end = (int(now) // sec) * sec - sec
            start = end - (C.KEEP_BARS[tf] - 1) * sec
            if tf == "1m":
                start = end - 2 * 86400 + 60
            try:
                rows = await asyncio.to_thread(rest_candles, C.SYMBOL, tf, start, end)
            except Exception as exc:  # noqa: BLE001
                self.log("warn", f"warm-up {tf}: {exc}")
                continue
            b = md.bars[tf]
            for r in rows:
                b.put(*r)
            self.log("info", f"warm-up: {len(rows)} closed {tf} bars")
        md.rest["last_ok"] = time.time()
        await self.refresh_history(first=True)

    async def refresh_history(self, first=False):
        md, now = self.md, int(time.time())
        try:
            oi1h = await asyncio.to_thread(rest_candles, f"OI:{C.SYMBOL}", "1h", now - 35 * 86400, now - 3600)
            oi5 = await asyncio.to_thread(rest_candles, f"OI:{C.SYMBOL}", "5m", now - 2 * 86400, now - 300)
            m = {r[0]: r[4] for r in oi1h}
            m.update({r[0]: r[4] for r in oi5})
            md.oi_hist = sorted(m.items())
            fr = await asyncio.to_thread(rest_candles, f"FUNDING:{C.SYMBOL}", "1h", now - 92 * 86400, now - 3600)
            md.funding_hist = [(r[0], r[4]) for r in fr]
            md.rest["last_ok"] = time.time()
            if first:
                self.log("info", f"history: {len(md.oi_hist)} open-interest and {len(md.funding_hist)} funding points")
        except Exception as exc:  # noqa: BLE001
            md.rest["errors"] = int(md.rest.get("errors") or 0) + 1
            md.rest["error"] = str(exc)[:200]
            self.log("warn", f"open-interest/funding history: {exc}")

    async def pull_minutes(self):
        md = self.md
        b1 = md.bars["1m"]
        now = time.time()
        end = (int(now) // 60) * 60 - 60
        start = (b1.last_t + 60) if b1.last_t else end - 3600
        if start > end:
            return
        rows = []
        for attempt in range(4):
            try:
                rows = await asyncio.to_thread(rest_candles, C.SYMBOL, "1m", start, end)
                md.rest["last_ok"] = time.time()
            except Exception as exc:  # noqa: BLE001
                md.rest["errors"] = int(md.rest.get("errors") or 0) + 1
                md.rest["error"] = str(exc)[:200]
                rows = []
            if rows and rows[-1][0] >= end:
                break
            await asyncio.sleep(3)
        if not rows:
            return
        have = {r[0]: r for r in rows}
        prev_c = b1.rows[-1][4] if b1.rows else rows[0][1]
        filled = []
        for t in range(int(start), int(rows[-1][0]) + 1, 60):
            r = have.get(t)
            if r is None:                     # a minute with no candle: flat at the last close, no volume
                r = [t, prev_c, prev_c, prev_c, prev_c, 0.0]
                filled.append(t)
            prev_c = r[4]
            closed = md.put_minute(*r)
            if not closed:
                continue
            if self.live_from is None:
                continue
            if math.isnan(md.flow.minute(int(t))[0]):
                self.bar_guard(r)              # the tape was not covered for this minute: check it from the candle
            if t + 60 >= self.live_from and time.time() - (t + 60) <= FRESH_BAR_S:
                await self.on_close(closed)
            else:
                for tf in closed:
                    self.broker.trail_update(tf, lambda x: md.bars[x])
        if filled:
            self.log("warn", f"{len(filled)} minute(s) had no candle from the venue and were filled flat")

    def bar_guard(self, r):
        t, o, h, l, c, _v = r
        for p in list(self.broker.positions.values()):
            if p["status"] != "open" or t < p["entry_t"]:
                continue
            s = p["side"]
            worst = l if s > 0 else h
            if (worst - p["stop"]) * s <= 0:
                px = o if (o - p["stop"]) * s <= 0 else p["stop"]
                self.broker._exit(p, p["qty"], px, t + 59, "stop (seen in the 1-minute candle; the tape was down)", maker=False)

    async def on_close(self, closed: list[str]):
        md, now = self.md, time.time()
        try:
            self.intel = intelligence(md, now)
        except Exception as exc:  # noqa: BLE001
            self.log("error", f"market intelligence: {exc}")
        for tf in closed:
            self.broker.trail_update(tf, lambda x: md.bars[x])
            self.run_exits(tf, now)
        cands = []
        for tf in closed:
            for sp in self.specs.values():
                if sp.tf == tf and sp.scan == "bar":
                    sig = self.evaluate(sp, now)
                    if sig is not None:
                        cands.append((sp, sig))
        for sp, sig in sorted(cands, key=lambda x: self.priority(x[0]), reverse=True):
            self.route(sp, sig, now)

    def run_exits(self, tf: str, now: float):
        for p in list(self.broker.positions.values()):
            sp = self.specs.get(p["key"])
            if not sp or sp.tf != tf or sp.exit_fn is None or p["status"] != "open":
                continue
            try:
                why = sp.exit_fn(S.Ctx(self.md, now, self.intel, self.states[sp.key]), sp.params, p)
            except Exception as exc:  # noqa: BLE001
                self.log("error", f"{sp.key} exit rule: {exc}")
                why = None
            if why:
                self.broker.close(p, why)

    def evaluate(self, sp: S.Spec, now: float) -> S.Signal | None:
        if not self.active(sp.key):
            return None
        try:
            sig = sp.fn(S.Ctx(self.md, now, self.intel, self.states[sp.key]), sp.params)
            self.consec_err[sp.key] = 0
            return sig
        except Exception as exc:  # noqa: BLE001 - one strategy's bug never stops the others
            self.consec_err[sp.key] += 1
            self.recent_err.append({"t": now, "key": sp.key, "err": f"{type(exc).__name__}: {str(exc)[:200]}"})
            del self.recent_err[:-30]
            if self.consec_err[sp.key] == 1:
                self.log("error", f"{sp.key}: {type(exc).__name__}: {exc}", key=sp.key,
                         trace=traceback.format_exc()[-1500:])
            if self.consec_err[sp.key] >= 20:
                self.meta[sp.key]["status"] = "error"
                self.log("error", f"{sp.key}: 20 failures in a row - stopped until the engine restarts", key=sp.key)
            return None

    def priority(self, sp: S.Spec) -> tuple:
        rows = self.trades.get(self.rec(sp.key)) or []
        exp = (sum(t["r"] for t in rows) / len(rows)) if len(rows) >= 10 else 0.0
        return (round(exp, 4), C.TF[sp.tf], sp.key)

    # ---- routing ----------------------------------------------------------------------------------------------
    def common_block(self, sp: S.Spec, now: float) -> str | None:
        st = self.settings
        if not st["master_on"]:
            return "master switch OFF"
        if not self.switch.get(sp.key, True):
            return "strategy switched OFF"
        h = self.md.health(now)
        if not h["live"]:
            return "data not live: " + "; ".join(h["why"])
        sp_bp = self.md.book.spread_bp
        if sp_bp is None or sp_bp > st["max_spread_bp"]:
            return f"spread {sp_bp if sp_bp is None else round(sp_bp, 2)} bp above the {st['max_spread_bp']} bp limit"
        bl = st["event_blackout_min"] * 60
        for e in self.md.events:
            if abs(now - e["t"]) <= bl:
                return f"inside the {st['event_blackout_min']}-minute blackout around {e['label']}"
        return None

    def route(self, sp: S.Spec, sig: S.Signal, now: float):
        regime = self.intel.get("regime")
        sid = f"{sp.key}|{int(now * 1000)}"
        doc = {"_id": sid, "t": now, "at": now_dt(), "key": sp.key, "sid": sp.sid, "name": sp.name, "cat": sp.cat,
               "tf": sp.tf, "side": sig.side, "entry": sig.entry, "ref": sig.ref, "limit": sig.limit, "stop": sig.stop,
               "target": sig.target, "rr": None if sig.rr is None else round(sig.rr, 3), "note": sig.note,
               "feats": sig.feats, "regime": regime, "price": self.md.price(), "spread_bp": self.md.book.spread_bp}
        block = self.common_block(sp, now)
        # the strategy's own forward record
        if block:
            doc["rec"] = {"action": "skipped", "why": block}
        elif not self.settings["records_on"]:
            doc["rec"] = {"action": "skipped", "why": "records switched OFF"}
        else:
            bid = self.rec(sp.key)
            if self.broker.has(bid, sp.key):
                doc["rec"] = {"action": "skipped", "why": "its record already holds a position"}
            else:
                bk = self.book(bid)
                eq = bk.equity(self.broker)
                p, why = self.broker.open(bid, sp, sig, risk_inr=eq * self.settings["risk_pct"] / 100,
                                          leverage=self.settings["leverage"], free_margin_inr=eq - bk.used_margin(self.broker),
                                          signal_id=sid, regime=regime, settings=self.settings)
                doc["rec"] = {"action": ("rested" if p and p["status"] == "pending" else "opened") if p else "skipped",
                              "why": why, "pos": p["_id"] if p else None, "qty": p["qty"] if p else None}
        # the shared desk
        if block:
            doc["desk"] = {"action": "skipped", "why": block}
        else:
            desk = self.book(C.DESK)
            eq = desk.equity(self.broker)
            dpos = self.broker.of_book(C.DESK)
            open_risk = sum(self.broker.open_risk_inr(p) for p in dpos)
            ok, why, allow = self.risk.gate(sp.key, sig.side, dpos, open_risk, eq, self.settings, now,
                                            flagged=self.flags.get(sp.key, False))
            if not ok:
                doc["desk"] = {"action": "skipped", "why": why}
            else:
                p, why2 = self.broker.open(C.DESK, sp, sig, risk_inr=allow, leverage=self.settings["leverage"],
                                           free_margin_inr=eq - desk.used_margin(self.broker), signal_id=sid,
                                           regime=regime, settings=self.settings)
                doc["desk"] = {"action": ("rested" if p and p["status"] == "pending" else "opened") if p else "skipped",
                               "why": why2 or why, "pos": p["_id"] if p else None, "qty": p["qty"] if p else None}
                if p:
                    self.log("info", f"desk {sp.key}: {'long' if sig.side > 0 else 'short'} {p['qty']} ct "
                                     f"({doc['desk']['action']}) - {sig.note[:160]}", book=C.DESK, key=sp.key)
        self.q.insert(C.COLL["signals"], doc)
        self.dirty_board = True

    # ---- the clock --------------------------------------------------------------------------------------------
    async def clock_loop(self):
        while not self.stop:
            await asyncio.sleep(1.0)
            now = time.time()
            try:
                self.tick(now)
            except Exception as exc:  # noqa: BLE001
                self.log("error", f"clock: {exc}", trace=traceback.format_exc()[-1500:])

    def tick(self, now: float):
        md = self.md
        if self.live_from is None:
            return
        # funding settlement: positions open at 00/08/16 UTC pay or receive the rate seen just before
        if now >= self.next_fund:
            T = self.next_fund
            rate = self.rate_seen if self.rate_seen is not None else md.funding_rate
            mark = md.mark or md.price()
            if rate is not None and mark:
                self.broker.on_funding(T, float(rate), float(mark))
                n = sum(1 for p in self.broker.positions.values() if p["status"] == "open")
                self.log("info", f"funding settlement {datetime.fromtimestamp(T, UTC):%H:%M} UTC at {rate:.5f}% "
                                 f"(mark {mark:,.1f}) applied to {n} open positions")
            self.next_fund = next_funding(now + 1)
        if md.funding_rate is not None and self.next_fund - now > 3:
            self.rate_seen = md.funding_rate
        self.broker.on_clock(now)
        if now - self.last["tickscan"] >= 2:
            self.last["tickscan"] = now
            for sp in self.specs.values():
                if sp.scan == "tick" and self.active(sp.key) and md.health(now)["live"]:
                    sig = self.evaluate(sp, now)
                    if sig is not None:
                        self.route(sp, sig, now)
        desk = self.book(C.DESK)
        eq = desk.equity(self.broker)
        for m in self.risk.mark(now, eq, self.settings):
            self.log("warn", m, book=C.DESK)
        if now - self.last["cmd"] >= 3:
            self.last["cmd"] = now
            asyncio.get_running_loop().create_task(self.commands())
        if now - self.last["hb"] >= 5:
            self.last["hb"] = now
            self.heartbeat(now)
        if now - self.last["settings"] >= 10:
            self.last["settings"] = now
            asyncio.get_running_loop().create_task(self._reload_settings())
        if now - self.last["intel"] >= 15:
            self.last["intel"] = now
            try:
                self.intel = intelligence(md, now)
                self.q.put(C.COLL["market"], {"_id": "now", **self.intel, "at": now_dt()})
            except Exception as exc:  # noqa: BLE001
                self.log("error", f"market intelligence: {exc}")
        if now - self.last["hist"] >= 300:
            self.last["hist"] = now
            self.snapshot(now)
        if now - self.last["board"] >= (60 if self.dirty_board else 300):
            self.last["board"] = now
            asyncio.get_running_loop().create_task(self.board(now))
        if now - self.last["states"] >= 60:
            self.last["states"] = now
            self.q.put(C.COLL["engine"], {"_id": "states", "t": now, "states": {
                k: {kk: vv for kk, vv in v.items() if _jsonable(vv)} for k, v in self.states.items()}})
            self.q.put(C.COLL["engine"], {"_id": "risk", "t": now, "state": self.risk.state()})

    async def _reload_settings(self):
        try:
            await asyncio.to_thread(self.load_settings)
        except Exception as exc:  # noqa: BLE001
            self.log("warn", f"settings: {exc}")

    def snapshot(self, now: float):
        it = self.intel or {}
        desk = self.book(C.DESK)
        eq = desk.equity(self.broker)
        fx = self.fx()
        unreal = sum(self.broker.mtm_usd(p) * fx for p in self.broker.of_book(C.DESK))
        self.q.put(C.COLL["equity"], {"_id": f"desk|{int(now)}", "book": C.DESK, "t": now, "at": now_dt(),
                                      "equity": round(eq, 2), "realised": round(desk.capital + desk.realised, 2),
                                      "unrealised": round(unreal, 2), "open": len(self.broker.of_book(C.DESK)),
                                      "peak": self.risk.peak, "day": ist_day(now)})
        self.q.put(C.COLL["market"], {"_id": f"h|{int(now)}", "t": now, "at": now_dt(), "price": it.get("price"),
                                      "regime": it.get("regime"), "vol": (it.get("volatility") or {}).get("state"),
                                      "atr1h_pct": (it.get("volatility") or {}).get("atr1h_pct"),
                                      "momentum": (it.get("momentum") or {}).get("state"),
                                      "pressure": (it.get("pressure") or {}).get("taker_buy_share_15m"),
                                      "funding": (it.get("funding") or {}).get("rate_pct_8h"),
                                      "oi": (it.get("open_interest") or {}).get("now_btc"),
                                      "squeeze": it.get("squeeze"), "spread_bp": (it.get("conditions") or {}).get("spread_bp")})

    def heartbeat(self, now: float):
        md = self.md
        desk = self.book(C.DESK)
        fx = self.fx()
        dpos = self.broker.of_book(C.DESK)
        eq = desk.equity(self.broker)
        tk = md.ticker or {}
        doc = {
            "_id": "engine", "t": now, "at": now_dt(), "owner": OWNER, "version": C.LAB_VERSION, "started": self.started,
            "live_from": self.live_from, "paper_only": True,
            "ws": {k: v for k, v in md.ws.items()}, "rest": dict(md.rest), "msgs": self.feed.msgs,
            "health": md.health(now),
            "feed": {"price": md.price(), "bid": md.book.bids[0][0] if md.book.ok else None,
                     "ask": md.book.asks[0][0] if md.book.ok else None, "spread_bp": md.book.spread_bp,
                     "book_age_s": round(md.book.age(now), 1), "book_levels": [len(md.book.bids), len(md.book.asks)],
                     "last_trade_age_s": round(now - md.flow.last_t, 1) if md.flow.last_t else None,
                     "mark": md.mark, "index": tk.get("spot"), "oi_btc": tk.get("oi"), "oi_usd": tk.get("oi_value_usd"),
                     "volume_24h": tk.get("volume"), "turnover_24h_usd": tk.get("turnover_usd"),
                     "funding_pct_8h": md.funding_rate, "predicted_funding": md.predicted_funding,
                     "next_funding_t": md.next_funding_t or self.next_fund,
                     "bars_1m_last": md.bars["1m"].last_t, "refs": {s: {"mark": (md.refs[s]["ticker"] or {}).get("mark"),
                                                                       "age_s": round(now - md.refs[s]["t"], 1) if md.refs[s]["t"] else None,
                                                                       "bars": len(md.refs[s]["bars"])} for s in md.refs},
                     "nasdaq": {"fresh": md.nq_fresh(now), "last_bar_t": md.nq["bars"].last_t, "bars": len(md.nq["bars"])},
                     "onchain_date": (md.onchain.get("latest") or {}).get("date"), "mempool_t": md.mempool.get("t")},
            "fx": {"usd_inr": fx, "source": "owner's fixed rate" if self.settings.get("usd_inr_fixed") else (md.usd_inr.get("source") or "fallback"),
                   "t": md.usd_inr.get("t")},
            "desk": {"equity": round(eq, 2), "capital": desk.capital, "realised": round(desk.realised, 2),
                     "unrealised": round(sum(self.broker.mtm_usd(p) * fx for p in dpos), 2), "positions": len(dpos),
                     "open_risk": round(sum(self.broker.open_risk_inr(p) for p in dpos), 2),
                     "margin": round(desk.used_margin(self.broker), 2), "day_open": self.risk.day_open,
                     "day_pnl": round(eq - (self.risk.day_open or eq), 2), "peak": self.risk.peak,
                     "risk": self.risk.state()},
            "records": {"positions": sum(1 for p in self.broker.positions.values() if p["book"] != C.DESK),
                        "books": sum(1 for b in self.books if b != C.DESK)},
            "strategies": {"total": len(self.specs), "verified": sum(1 for m in self.meta.values() if m.get("verified")),
                           "active": sum(1 for k in self.specs if self.active(k)),
                           "off": sum(1 for k in self.specs if not self.switch.get(k, True)),
                           "flagged": sum(1 for v in self.flags.values() if v),
                           "errors": [k for k, m in self.meta.items() if m.get("status") == "error"]},
            "recent_errors": self.recent_err[-10:], "settings": self.settings,
        }
        self.q.put(C.COLL["engine"], doc)

    # ---- owner commands -----------------------------------------------------------------------------------
    async def commands(self):
        try:
            cmds = await asyncio.to_thread(lambda: list(self.db[C.COLL["commands"]].find({"status": "new"}).sort("t", 1).limit(10)))
        except Exception as exc:  # noqa: BLE001
            self.log("warn", f"commands: {exc}")
            return
        for c in cmds:
            res = self.do_command(c)
            await asyncio.to_thread(self.db[C.COLL["commands"]].update_one, {"_id": c["_id"]},
                                    {"$set": {"status": "done", "done_t": time.time(), "result": res}})

    def do_command(self, c: dict) -> str:
        kind, now = c.get("cmd"), time.time()
        if kind == "close_all":
            scope = c.get("scope") or "all"
            ps = [p for p in self.broker.positions.values() if scope == "all" or p["book"] == C.DESK]
            n = sum(1 for p in ps if self.broker.close(p, "emergency close (owner)"))
            msg = f"emergency close: {n} paper position(s) closed or cancelled ({scope})"
            self.log("warn", msg)
            return msg
        if kind == "resume":
            msg = self.risk.resume(now, self.book(C.DESK).equity(self.broker))
            self.log("warn", msg)
            return msg
        if kind == "close":
            p = self.broker.positions.get(str(c.get("pos")))
            if not p:
                return "no such open position"
            self.broker.close(p, "closed by the owner")
            return f"closed {p['_id']}"
        return f"unknown command {kind!r}"

    # ---- leaderboard / analytics --------------------------------------------------------------------------
    async def board(self, now: float):
        try:
            docs = self.compute_board(now)       # in the loop: it reads live positions (a few ms per 1,000 trades)
            for d in docs:
                self.q.put(C.COLL["board"], d)
            self.dirty_board = False
        except Exception as exc:  # noqa: BLE001
            self.log("error", f"board: {exc}", trace=traceback.format_exc()[-1500:])

    def compute_board(self, now: float) -> list[dict]:
        cap = float(self.settings["capital_inr"])
        fx = self.fx()
        rows, all_rec = [], []
        desk_trades = self.trades.get(C.DESK) or []
        for key, sp in self.specs.items():
            tr = self.trades.get(self.rec(key)) or []
            all_rec.extend(tr)
            s = ST.summary(tr, cap)
            dtr = [t for t in desk_trades if t["key"] == key]
            ds = ST.summary(dtr, cap) if dtr else None
            flag = ST.flagged(s, C.FLAG_MIN_TRADES, C.FLAG_MAX_PF)
            self.flags[key] = flag
            m = self.meta.get(key) or {}
            pos = [p for p in self.broker.positions.values() if p["key"] == key]
            rp = next((p for p in pos if p["book"] == self.rec(key)), None)
            dp = next((p for p in pos if p["book"] == C.DESK), None)
            status = ("error" if m.get("status") == "error" else "unverified" if not m.get("verified") else
                      "off" if not self.switch.get(key, True) else "flagged" if flag else "active")
            act = m.get("activated_t")
            rows.append({
                "key": key, "sid": sp.sid, "version": sp.version, "name": sp.name, "cat": sp.cat,
                "cat_label": S.CAT_LABEL.get(sp.cat, sp.cat), "tf": sp.tf, "status": status, "on": self.switch.get(key, True),
                "origin": sp.origin, "parent": sp.parent, "capital": cap,
                "utilised_now": round(self.broker.margin_inr(rp), 2) if rp and rp["status"] == "open" else 0.0,
                "avg_margin": round(sum(t.get("margin_inr") or 0 for t in tr) / len(tr), 2) if tr else None,
                "days_live": round((now - act) / 86400, 2) if act else None, **s,
                "position": None if not rp else {"side": rp["side"], "qty": rp["qty"], "status": rp["status"],
                                                 "entry": rp.get("entry_px") or rp.get("limit"), "stop": rp["stop"],
                                                 "target": rp["target"], "pnl_inr": round(self.broker.mtm_usd(rp) * fx, 2)},
                "desk": None if not ds and not dp else {"trades": ds["trades"] if ds else 0, "net_inr": ds["net_inr"] if ds else 0,
                                                         "win_rate": ds["win_rate"] if ds else None,
                                                         "open": bool(dp)},
                "signals_note": None,
            })
        rows.sort(key=lambda r: (-(r["net_inr"] or 0), -(r["trades"] or 0), r["key"]))
        for i, r in enumerate(rows, 1):
            r["rank"] = i
        rec_days = ST.daily(all_rec, cap * max(1, len(self.specs)))
        matrix = defaultdict(dict)
        for t in all_rec:
            matrix[t["key"]][t["day"]] = round(matrix[t["key"]].get(t["day"], 0.0) + t["net_inr"], 2)
        desk = self.book(C.DESK)
        dsum = ST.summary(desk_trades, cap)
        ddays = ST.daily(desk_trades, cap)
        eq = desk.equity(self.broker)
        docs = [
            {"_id": "records", "t": now, "rows": rows, "capital_each": cap, "fx": fx,
             "totals": {"strategies": len(rows), "trades": len(all_rec), "net_inr": round(sum(t["net_inr"] for t in all_rec), 2),
                        "charges_inr": round(sum(t["charges_inr"] for t in all_rec), 2),
                        "profitable": sum(1 for r in rows if (r["net_inr"] or 0) > 0),
                        "losing": sum(1 for r in rows if (r["net_inr"] or 0) < 0)}},
            {"_id": "desk", "t": now, "summary": dsum, "daily": ddays, "monthly": ST.monthly(ddays, cap),
             "curve": ST.curve(desk_trades, cap), "equity": round(eq, 2), "capital": cap,
             "by_side": ST.breakdown(desk_trades, "side"), "by_regime": ST.breakdown(desk_trades, "regime"),
             "by_tf": ST.breakdown(desk_trades, "tf"), "by_cat": ST.breakdown(desk_trades, "cat"),
             "by_key": ST.breakdown(desk_trades, "key"), "by_reason": ST.breakdown(desk_trades, "reason")},
            {"_id": "analytics", "t": now, "records_daily": rec_days, "matrix": matrix,
             "by_side": ST.breakdown(all_rec, "side"), "by_regime": ST.breakdown(all_rec, "regime"),
             "by_tf": ST.breakdown(all_rec, "tf"), "by_cat": ST.breakdown(all_rec, "cat"),
             "by_reason": ST.breakdown(all_rec, "reason"), "by_key": ST.breakdown(all_rec, "key"),
             "diagnoses": {k: ST.diagnose(self.trades.get(self.rec(k)) or []) for k in self.specs}},
        ]
        for key in self.specs:
            tr = self.trades.get(self.rec(key)) or []
            if not tr:
                continue
            docs.append({"_id": f"rec|{key}", "t": now, "key": key, "daily": ST.daily(tr, cap),
                         "curve": ST.curve(tr, cap), "by_side": ST.breakdown(tr, "side"),
                         "by_regime": ST.breakdown(tr, "regime"), "by_reason": ST.breakdown(tr, "reason")})
        return docs

    # ---- slow pollers --------------------------------------------------------------------------------------
    async def slow_loop(self):
        while not self.stop:
            now = time.time()
            jobs = [("refs", 300, self.poll_refs), ("yahoo", 300, self.poll_yahoo), ("hist", 3600, self.refresh_history),
                    ("onchain", 6 * 3600, self.poll_onchain), ("mempool", 600, self.poll_mempool),
                    ("events", 3600, self.poll_events), ("research", 1800, self.poll_research),
                    ("cleanup", 6 * 3600, self.cleanup)]
            for name, every, fn in jobs:
                if now - self.last[f"slow_{name}"] >= every:
                    self.last[f"slow_{name}"] = now
                    try:
                        await fn()
                    except Exception as exc:  # noqa: BLE001
                        self.log("warn", f"{name}: {type(exc).__name__}: {str(exc)[:200]}")
            await asyncio.sleep(10)

    async def poll_refs(self):
        now = int(time.time())
        for sym in C.REFERENCE_SYMBOLS:
            b = self.md.refs[sym]["bars"]
            end = now // 300 * 300 - 300
            start = (b.last_t + 300) if b.last_t else end - 1999 * 300
            if start > end:
                continue
            rows = await asyncio.to_thread(rest_candles, sym, "5m", start, end)
            for r in rows:
                b.put(*r)

    async def poll_yahoo(self):
        now = time.time()
        rows, meta = await asyncio.to_thread(yahoo_bars, C.NASDAQ_SYMBOL, "5m", "5d")
        b = self.md.nq["bars"]
        for r in rows:
            if r[0] + 300 <= now:
                b.put(*r)
        self.md.nq["t"] = now
        fx_rows, fx_meta = await asyncio.to_thread(yahoo_bars, C.USDINR_SYMBOL, "5m", "1d")
        rate = fx_meta.get("regularMarketPrice") or (fx_rows[-1][4] if fx_rows else None)
        if rate and 50 < float(rate) < 200:
            self.md.usd_inr = {"rate": float(rate), "t": now, "source": "Yahoo Finance USDINR=X (market rate)"}

    async def poll_onchain(self):
        rows = await asyncio.to_thread(coinmetrics, 400)
        if not rows:
            return
        latest = {"date": rows[-1].get("time", "")[:10]}
        for m in C.ONCHAIN_METRICS:
            for r in reversed(rows):
                if r.get(m) not in (None, ""):
                    latest[m] = float(r[m])
                    latest[f"{m}_date"] = r["time"][:10]
                    break
        net = []
        for r in rows:
            try:
                net.append((r["time"][:10], float(r["FlowInExNtv"]) - float(r["FlowOutExNtv"])))
            except (KeyError, TypeError, ValueError):
                continue
        nf = {}
        if len(net) >= 60:
            hist = [v for _, v in net[-91:-1]]
            mu = sum(hist) / len(hist)
            sd = (sum((v - mu) ** 2 for v in hist) / len(hist)) ** 0.5
            nf = {"date": net[-1][0], "value": net[-1][1], "mean_90d": mu, "sd_90d": sd,
                  "z": (net[-1][1] - mu) / sd if sd > 0 else None}
        self.md.onchain = {"latest": latest, "netflow": nf, "t": time.time(),
                           "source": "CoinMetrics community API (daily; recent values may be revised)"}

    async def poll_mempool(self):
        m = await asyncio.to_thread(mempool)
        m["t"] = time.time()
        self.md.mempool = m

    async def poll_events(self):
        def read():
            return list(self.db[WC_COLL("events")].find({"kind": {"$in": ["fomc", "cpi"]}}, {"kind": 1, "at": 1, "status": 1}))
        ev = await asyncio.to_thread(read)
        self.md.events = macro_events([e for e in ev if e.get("status") not in ("cancelled",)])

    async def poll_research(self):
        specs = dict(self.specs)
        trades = {k: list(v) for k, v in self.trades.items()}
        out = await asyncio.to_thread(R.watch, self.db, specs, trades, dict(self.settings))
        for sp, verification in out.get("new_specs", []):
            self.register(sp, verification)
            self.log("info", f"research: new version {sp.key} ({sp.change}) - "
                             f"{'verified and trading on its own record' if verification.get('ok') else 'failed verification'}")

    async def cleanup(self):
        def run():
            cut = time.time() - C.MARKET_HISTORY_DAYS * 86400
            self.db[C.COLL["market"]].delete_many({"_id": {"$regex": "^h\\|"}, "t": {"$lt": cut}})
        await asyncio.to_thread(run)

    # ---- flush --------------------------------------------------------------------------------------------
    async def flush_loop(self):
        while True:
            await asyncio.sleep(1.0)
            try:
                await asyncio.to_thread(self.q.flush, self.db)
            except Exception as exc:  # noqa: BLE001
                log.warning("flush: %s", exc)
            if self.stop and not self.q.pending():
                return

    # ---- start --------------------------------------------------------------------------------------------
    def ensure_indexes(self):
        from pymongo import ASCENDING as A, DESCENDING as Dn
        specs = [("positions", [("book", A)], {}), ("trades", [("book", A), ("exit_t", A)], {}),
                 ("trades", [("key", A), ("exit_t", A)], {}), ("trades", [("day", A)], {}),
                 ("signals", [("t", Dn)], {}), ("signals", [("key", A), ("t", Dn)], {}),
                 ("orders", [("t", Dn)], {}), ("logs", [("t", Dn)], {}),
                 ("logs", [("at", A)], {"expireAfterSeconds": C.LOG_TTL_DAYS * 86400}),
                 ("equity", [("book", A), ("t", A)], {}), ("commands", [("status", A), ("t", A)], {}),
                 ("market", [("t", Dn)], {})]
        for coll, keys, opts in specs:
            try:
                self.db[C.COLL[coll]].create_index(keys, **opts)
            except Exception as exc:  # noqa: BLE001
                log.warning("index %s: %s", coll, exc)

    async def run(self):
        self.ensure_indexes()
        self.load_settings()
        flusher = asyncio.create_task(self.flush_loop())
        self.log("info", f"engine {C.LAB_VERSION} starting ({OWNER}); PAPER ONLY")
        await asyncio.to_thread(self.verify_and_register)
        self.restore()
        ws = asyncio.create_task(self.feed.ws_loop())
        await self.warm_up()
        await asyncio.gather(self.poll_events(), self.poll_refs(), self.poll_yahoo(), return_exceptions=True)
        for name in ("events", "refs", "yahoo", "hist"):
            self.last[f"slow_{name}"] = time.time()
        # minutes missed while the engine was down: replay them against the restored positions
        if self.broker.positions:
            since = getattr(self, "last_alive", 0) or min(p.get("entry_t") or p["created_t"] for p in self.broker.positions.values())
            b1 = [r[:6] for r in self.md.bars["1m"].rows if r[0] >= int(since) // 60 * 60]
            self.replay_gap(b1, self.md.funding_hist)
        for _ in range(30):                   # wait for the live book and tape before trading
            if self.md.health(time.time())["live"]:
                break
            await asyncio.sleep(1)
        self.live_from = time.time()
        self.next_fund = next_funding(self.live_from)
        self.log("info", f"live: {len(self.specs)} strategies, {sum(1 for k in self.specs if self.active(k))} active; "
                         f"data {'live' if self.md.health(time.time())['live'] else 'NOT live yet: ' + '; '.join(self.md.health(time.time())['why'])}")
        tasks = [ws, asyncio.create_task(self.minute_loop()), asyncio.create_task(self.clock_loop()),
                 asyncio.create_task(self.slow_loop())]
        try:
            await asyncio.gather(*tasks)
        finally:
            self.stop = True
            self.feed.stop = True
            for t in tasks:
                t.cancel()
            self.heartbeat(time.time())
            await flusher

    async def minute_loop(self):
        while not self.stop:
            now = time.time()
            nxt = (int(now) // 60 + 1) * 60 + C.BAR_SETTLE_S
            await asyncio.sleep(max(0.5, nxt - now))
            try:
                await self.pull_minutes()
            except Exception as exc:  # noqa: BLE001
                self.log("error", f"minute bars: {exc}", trace=traceback.format_exc()[-1500:])


def WC_COLL(key: str) -> str:
    from ..store import COLL
    return COLL[key]


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s", stream=sys.stdout)
    if "--selftest" in argv:
        from . import selftest as T
        res = T.verify_specs(list(S.CATALOG))
        acct = T.verify_broker()
        bad = {k: v for k, v in res.items() if not v.get("ok")}
        print(json.dumps({"strategies": len(res), "failed": bad, "broker": acct}, indent=1, default=str))
        return 0 if not bad and acct.get("ok") else 1
    url = os.getenv("WMI_MONGO_URL") or WC.DB_URL
    if not url:
        print("WMI_MONGO_URL is not set", file=sys.stderr)
        return 2
    from pymongo import MongoClient
    db = MongoClient(url, serverSelectionTimeoutMS=8000, maxPoolSize=6)[WC.DB_NAME]
    eng = Engine(db)
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    def _stop(*_a):
        eng.stop = True
        eng.feed.stop = True
        for t in asyncio.all_tasks(loop):
            t.cancel()

    for sig in (_signal.SIGTERM, _signal.SIGINT):
        try:
            loop.add_signal_handler(sig, _stop)
        except (NotImplementedError, RuntimeError):
            pass
    try:
        loop.run_until_complete(eng.run())
    except asyncio.CancelledError:
        pass
    finally:
        try:
            eng.q.flush(db)
        except Exception:  # noqa: BLE001
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
