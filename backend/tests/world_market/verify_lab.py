"""Verify the BTC Strategy Lab (app.services.world_market.lab and /api/wmi/lab) with an in-memory MongoDB. No network.

Run:  python backend/tests/world_market/verify_lab.py            (quick strategy verification)
      WMI_LAB_FULL=1 python backend/tests/world_market/verify_lab.py   (the engine's full verification, ~3 min)

Nothing here touches a real database: mongomock (sync) and mongomock_motor (async) share one in-memory client; the
app's auth dependency (whose module opens the production client at import) is replaced by a stub first.

What this pins down:
  isolation  the lab imports no order, broker-account or credential code; its engine needs only a database URL
  selftest   every strategy passes the contract checks on synthetic markets; indicators have no look-ahead; the
             paper broker's arithmetic (sizing, book-walk fills, fees + GST, stops, targets, breakeven, partials,
             funding, resting orders, time limits, the cost guard)
  engine     two synthetic days through the real engine minute by minute (prints, bars, strategies, routing, the
             desk's limits at every minute, funding settlements, the leaderboard); trade accounting adds up per book
  restart    a new engine restores trades, equity and open positions; missed minutes replayed against them
  feed       Delta's public messages of 1 Jan 2027 (new names, short keys) reach the order book, the tape with the
             right aggressor side, mark, funding and open interest; a refused channel is a lost feed, not a quiet one
  risk       max positions, opposite and same-direction exposure, open-risk cap, strategy cooldown, desk pause, daily
             loss halt (lifted the next IST day), drawdown halt (only the owner's resume lifts it); settings clamped
  commands   emergency close of every paper position; resume
  research   first look marks the base as read; a new card becomes a verified new version; a duplicate is refused;
             a card without a template is listed; a flagged record gets one improvement version, the original kept
  api        every read answers; writes need the write key; a toggle and a command reach the engine's collections"""

from __future__ import annotations

import asyncio
import math
import os
import re
import sys
import time
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]                    # backend/
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parent / "strategy-service"))
os.environ.setdefault("WMI_MONGO_URL", "mongodb://in-memory-test")
os.environ["WMI_MONGO_DB"] = "wmi_lab_test"
os.environ.pop("FACTORY_MONGO_URL", None)

_deps = types.ModuleType("app.api.deps")


async def _user():
    return {"email": "test@local"}


_deps.get_current_user = _user
sys.modules["app.api.deps"] = _deps

import mongomock  # noqa: E402
from mongomock_motor import AsyncMongoMockClient  # noqa: E402

from app.services.world_market.lab import config as C  # noqa: E402
from app.services.world_market.lab import engine as EN  # noqa: E402
from app.services.world_market.lab import research as R  # noqa: E402
from app.services.world_market.lab import selftest as T  # noqa: E402
from app.services.world_market.lab import stats as ST  # noqa: E402
from app.services.world_market.lab import strategies as S  # noqa: E402
from app.services.world_market.lab.market import next_funding  # noqa: E402
from app.services.world_market.lab.risk import DeskRisk, clamp_settings  # noqa: E402

FAILS: list[str] = []
PASSES = 0


def ok(name: str, cond, detail=""):
    global PASSES
    if cond:
        PASSES += 1
    else:
        FAILS.append(f"{name}: {detail}")
        print(f"  FAIL {name}: {detail}")


# ---------------------------------------------------------------------------------------------- isolation
def test_isolation():
    print("isolation")
    bad = re.compile(r"(place_?order|smartapi|angel|api_secret|api_key|private_key|delta_live|premium_live|live_trading|"
                     r"/v2/orders|X-WMI-Key|credentials)", re.I)
    lab = ROOT / "app" / "services" / "world_market" / "lab"
    for f in sorted(lab.glob("*.py")):
        src = f.read_text(encoding="utf-8")
        for m in re.finditer(r"^\s*(?:from|import)\s+([\w.]+)", src, re.M):
            mod = m.group(1)
            ok(f"{f.name} imports only safe modules", not bad.search(mod) and "trading_engine" not in mod and
               "broker_service" not in mod, mod)
        ok(f"{f.name} has no order endpoint", "/v2/orders" not in src and "place_order" not in src)
    env_reads = set(re.findall(r"os\.getenv\(\"(\w+)\"", (lab / "engine.py").read_text(encoding="utf-8") +
                               (lab / "config.py").read_text(encoding="utf-8")))
    ok("the engine reads only its DB URL and WS URL from the environment", env_reads <= {"WMI_MONGO_URL", "WMI_LAB_WS_URL"},
       str(env_reads))


# ---------------------------------------------------------------------------------------------- selftest
def test_selftest():
    print("selftest")
    b = T.verify_broker()
    ok("broker arithmetic", b["ok"], b["why"])
    ok("broker checks run", len(b["checks"]) >= 30, str(len(b["checks"])))
    ok("no indicator look-ahead", not T.lookahead_check())
    t = time.time()
    res = T.verify_specs(list(S.CATALOG), quick=not os.getenv("WMI_LAB_FULL"))
    bad = {k: v["why"] for k, v in res.items() if not v["ok"]}
    ok("every strategy passes verification", not bad, str(bad)[:400])
    ok("48 strategies in the catalogue", len(S.CATALOG) == 48, str(len(S.CATALOG)))
    ok("ids are unique", len({s.sid for s in S.CATALOG}) == len(S.CATALOG))
    ok("all 25 categories covered", {s.cat for s in S.CATALOG} == {k for k, _ in S.CATEGORIES},
       str({k for k, _ in S.CATEGORIES} - {s.cat for s in S.CATALOG}))
    for sp in S.CATALOG:
        miss = [k for k in ("long_entry", "short_entry", "confirmation", "stop", "target", "rr", "trailing", "breakeven",
                            "sizing", "leverage", "exit", "max_hold", "avoid") if not sp.rules.get(k)]
        ok(f"{sp.sid} states every rule", not miss, str(miss))
        ok(f"{sp.sid} cites research", len(sp.research) >= 2)
    print(f"  verification took {time.time() - t:.0f} s")


# ---------------------------------------------------------------------------------------------- engine sim
CLOCK = [0.0]


def _fake_time():
    return CLOCK[0]


async def simulate(db, days: float = 2.0, seed: int = 21, kind: str = "up"):
    syn = T.Synth(seed, kind, 0.9, -2.0)
    md = syn.md
    eng = EN.Engine(db, network=False)
    eng.md = md
    eng.broker.md = md
    eng.feed.md = md
    eng.ensure_indexes()
    eng.load_settings()
    for sp in S.CATALOG:
        eng.register(sp, {"ok": True, "why": None})
    start = int(syn.t_end - days * 86400) // 60 * 60
    CLOCK[0] = start
    syn.cut(start)
    md.events = [e for e in md.events if e["label"] != "CPI synthetic"]
    md.flow.connected(start - 120)
    md.ws["connected"] = True
    eng.live_from = start
    eng.next_fund = next_funding(start)
    for k in ("cmd", "settings", "board", "slow"):
        eng.last[k] = 1e12
    a1 = syn.full["1m"]
    i0 = int((a1[:, 0] >= start).argmax())
    worst = {"positions": 0, "opposite": False, "risk_over": 0.0, "same": 0}
    eth = syn.eth
    for i in range(i0, len(a1)):
        t, o, h, l, c, v, _b, _s = a1[i]
        t = int(t)
        path = (o, l, h, c) if c >= o else (o, h, l, c)
        for k, px in enumerate(path):
            CLOCK[0] = t + 1 + 15 * k
            side = 1 if (k == 0 or px >= path[k - 1]) else -1
            md.flow.trade(CLOCK[0], float(px), float(max(1, v / 4)), side)
            eng.on_print(CLOCK[0], float(px))
        CLOCK[0] = t + 64
        md.book.set([(c - 0.5 * (k + 1), 300) for k in range(40)], [(c + 0.5 * k, 300) for k in range(40)], CLOCK[0], recv=CLOCK[0])
        md.ticker = {"oi": float(syn.oi[i]), "spot": float(c), "mark": float(c)}
        md.mark = float(c)
        md.funding_rate = float(syn.fund[min(len(syn.fund) - 1, int((t - syn.t1h[0]) // 3600))])
        md.next_funding_t = next_funding(CLOCK[0])
        if (t + 60) % 300 == 0:
            for arr, b in ((eth, md.refs["ETHUSD"]["bars"]), (syn.nq, md.nq["bars"])):
                j = int((arr[:, 0] <= t + 60 - 300).sum()) - 1
                if j >= 0:
                    b.put(*arr[j][:6])
        closed = md.put_minute(t, float(o), float(h), float(l), float(c), float(v))
        if closed:
            await eng.on_close(closed)
        eng.tick(CLOCK[0])
        dpos = eng.broker.of_book(C.DESK)
        worst["positions"] = max(worst["positions"], len(dpos))
        sides = {p["side"] for p in dpos}
        worst["opposite"] |= len(sides) > 1
        worst["same"] = max([worst["same"]] + [sum(1 for p in dpos if p["side"] == s) for s in sides])
        eq = eng.book(C.DESK).equity(eng.broker)
        orisk = sum(eng.broker.open_risk_inr(p) for p in dpos)
        worst["risk_over"] = max(worst["risk_over"], orisk / eq * 100 - eng.settings["max_open_risk_pct"])
    return eng, syn, worst


async def test_engine():
    print("engine (two synthetic days, minute by minute)")
    mc = mongomock.MongoClient()
    db = mc["wmi_lab_test"]
    real_time = time.time
    CLOCK[0] = real_time()                 # the fake clock starts now (synthetic markets end today)
    EN.time.time = _fake_time
    try:
        t0 = real_time()
        eng, syn, worst = await simulate(db)
        print(f"  simulated in {real_time() - t0:.0f} s")
        eng.q.flush(db)
        sigs = db[C.COLL["signals"]].count_documents({})
        trades = list(db[C.COLL["trades"]].find({}))
        ok("strategies produced signals", sigs >= 20, str(sigs))
        ok("trades were closed", len(trades) >= 10, str(len(trades)))
        ok("every signal says what each book did", db[C.COLL["signals"]].count_documents(
            {"rec.action": {"$exists": True}, "desk.action": {"$exists": True}}) == sigs)
        ok("desk never above 3 positions", worst["positions"] <= 3, str(worst))
        ok("desk never long and short at once", not worst["opposite"])
        ok("desk never more than 2 one way", worst["same"] <= 2, str(worst))
        ok("desk open risk within its cap", worst["risk_over"] <= 0.05, f"{worst['risk_over']:.3f}% over")
        for tr in trades:
            n = tr["gross_usd"] - tr["fees_usd"] - tr["gst_usd"] + tr["funding_usd"]
            if abs(n - tr["net_usd"]) > 1e-6 or tr["exit_t"] < tr["entry_t"] or not math.isfinite(tr["r"]):
                ok("trade accounting", False, tr["_id"])
                break
        else:
            ok("trade accounting", True)
        ok("charges = (fees + GST) x rate", all(abs(t["charges_inr"] - (t["fees_usd"] + t["gst_usd"]) * t["usd_inr"]) < 1e-6 for t in trades))
        for bid, bs in eng.books.items():
            s = sum(t["net_inr"] for t in trades if t["book"] == bid)
            if abs(s - bs.realised) > 1e-3:
                ok(f"book {bid} equity = its trades", False, f"{s} vs {bs.realised}")
                break
        else:
            ok("every book's equity = the sum of its trades", True)
        ok("desk traded", any(t["book"] == C.DESK for t in trades))
        ok("records traded", sum(1 for t in trades if t["book"] != C.DESK) >= 10)
        ok("funding settled on open positions", any(t.get("fundings") for t in trades) or
           any(p.get("fundings") for p in eng.broker.positions.values()))
        ok("orders logged for the desk only", all(o["book"] == C.DESK for o in db[C.COLL["orders"]].find({})))
        docs = eng.compute_board(CLOCK[0])
        recs = next(d for d in docs if d["_id"] == "records")
        ok("leaderboard lists every strategy", len(recs["rows"]) == len(eng.specs))
        ok("ranks are 1..n", [r["rank"] for r in recs["rows"]] == list(range(1, len(recs["rows"]) + 1)))
        need = ("trades", "wins", "losses", "win_rate", "gross_inr", "charges_inr", "net_inr", "return_pct", "trading_days",
                "profit_days", "loss_days", "avg_day_inr", "avg_day_pct", "max_dd_pct", "pf", "rr", "max_wins",
                "max_losses", "last_trade_t", "capital", "utilised_now", "status", "position", "on")
        ok("leaderboard columns present", all(k in recs["rows"][0] for k in need), str([k for k in need if k not in recs["rows"][0]]))
        desk = next(d for d in docs if d["_id"] == "desk")
        ok("desk analytics present", all(k in desk for k in ("daily", "monthly", "curve", "by_side", "by_regime", "by_tf")))
        from collections import Counter
        why = Counter()
        for sd in db[C.COLL["signals"]].find({}):
            why[("rec", sd["rec"]["action"], (sd["rec"].get("why") or "")[:50])] += 1
            why[("desk", sd["desk"]["action"], (sd["desk"].get("why") or "")[:50])] += 1
        print(f"  {sigs} signals, {len(trades)} trades ({sum(1 for t in trades if t['book'] == C.DESK)} desk), "
              f"{len(eng.broker.positions)} open at the end, max desk positions {worst['positions']}")
        for k, n in why.most_common(12):
            print(f"    {n:5d}  {k}")
        if os.getenv("WMI_LAB_DIAG"):
            per = Counter((sd["key"], sd["rec"]["action"], (sd["rec"].get("why") or "")[:40]) for sd in db[C.COLL["signals"]].find({}))
            for k, n in sorted(per.items()):
                print(f"      {n:4d} {k}")
            a1 = syn.full["1m"]
            print("  price path", a1[0, 4], a1[len(a1) // 2, 4], a1[-1, 4])
        hb = db[C.COLL["engine"]].find_one({"_id": "engine"})
        ok("heartbeat written", hb and hb["paper_only"] is True and hb["feed"]["price"])
        ok("market read stored", db[C.COLL["market"]].find_one({"_id": "now"}) is not None)

        # ---- restart: a new engine restores everything, then replays missed minutes
        print("restart and gap recovery")
        eng.q.flush(db)
        n_tr = sum(len(v) for v in eng.trades.values())
        n_pos = len(eng.broker.positions)
        eq_desk = eng.book(C.DESK).realised
        eng2 = EN.Engine(db, network=False)
        eng2.load_settings()
        eng2.restore()
        ok("trades restored", sum(len(v) for v in eng2.trades.values()) == n_tr, f"{n_tr}")
        ok("positions restored", len(eng2.broker.positions) == n_pos, f"{len(eng2.broker.positions)} vs {n_pos}")
        ok("desk equity restored", abs(eng2.book(C.DESK).realised - eq_desk) < 1e-6)
        if n_pos:
            p = next(iter(eng2.broker.positions.values()))
            if p["status"] == "open":
                s = p["side"]
                gap = [[CLOCK[0] + 60, p["stop"] + s * 5, p["stop"] + s * 6, p["stop"] - s * 20, p["stop"] - s * 10, 100]]
                gap[0][2], gap[0][3] = max(gap[0][1:5]), min(gap[0][1:5])
                eng2.md.book.set([(p["stop"] - 11, 500)], [(p["stop"] - 10, 500)], CLOCK[0])
                eng2.replay_gap(gap, [])
                ok("a stop inside a missed minute is filled at the stop", p["_id"] not in eng2.broker.positions and
                   abs(eng2.trades[p["book"]][-1]["exit_px"] - p["stop"]) < 1e-6, str(eng2.trades[p["book"]][-1]["exit_px"]))

        # ---- commands
        print("commands")
        n_open = len(eng.broker.positions)
        msg = eng.do_command({"cmd": "close_all", "scope": "all"})
        ok("emergency close closes every paper position", not eng.broker.positions, msg)
        ok("its message counts them", str(n_open) in msg, msg)
        eng.risk.dd_halt = {"t": 1}
        eng.do_command({"cmd": "resume"})
        ok("resume lifts the drawdown halt", eng.risk.dd_halt is None)
    finally:
        EN.time.time = real_time
    return db


# ---------------------------------------------------------------------------------------------- risk
def test_risk():
    print("risk")
    st = dict(C.DEFAULT_SETTINGS)
    r = DeskRisk()
    now = 1_800_000_000.0
    eq = 1_000_000.0
    p = lambda k, s: {"key": k, "side": s}  # noqa: E731
    ok("free desk accepts", r.gate("A", 1, [], 0, eq, st, now)[0])
    ok("duplicate refused", not r.gate("A", 1, [p("A", 1)], 5000, eq, st, now)[0])
    ok("max positions", not r.gate("D", 1, [p("A", 1), p("B", 1), p("C", 1)], 0, eq, st, now)[0])
    ok("opposite direction refused", not r.gate("B", -1, [p("A", 1)], 5000, eq, st, now)[0])
    ok("two one way is the limit", not r.gate("C", 1, [p("A", 1), p("B", 1)], 10000, eq, st, now)[0])
    g = r.gate("B", 1, [p("A", 1)], 12000, eq, st, now)
    ok("risk cut to the open-risk room", g[0] and abs(g[2] - 3000) < 1e-6, str(g))
    ok("no room under 25% of a trade's risk", not r.gate("B", 1, [p("A", 1)], 14000, eq, st, now)[0])
    for _ in range(3):
        r.on_trade({"key": "A", "net_inr": -100}, st, now)
    ok("3 losses: strategy cooldown", not r.gate("A", 1, [], 0, eq, st, now + 61 * 60)[0] and r.gate("A", 1, [], 0, eq, st, now + 241 * 60)[0])
    ok("3 losses: desk pause", not r.gate("Z", 1, [], 0, eq, st, now + 60)[0])
    ok("desk pause ends", r.gate("Z", 1, [], 0, eq, st, now + 61 * 60)[0])
    r = DeskRisk()
    r.mark(now, eq, st)
    r.mark(now + 60, eq * 0.979, st)
    ok("daily loss halts new entries", r.daily_halt is not None and not r.gate("A", 1, [], 0, eq, st, now + 120)[0])
    r.mark(now + 86400, eq * 0.979, st)
    ok("the next IST day lifts it", r.daily_halt is None)
    r.mark(now + 86400 + 60, eq * 0.899, st)
    ok("10% drawdown halts", r.dd_halt is not None)
    r.mark(now + 2 * 86400 + 60, eq * 0.95, st)
    ok("a new day does not lift the drawdown halt", r.dd_halt is not None)
    r.resume(now + 3 * 86400, eq * 0.95)
    ok("only resume lifts it", r.dd_halt is None and r.gate("A", 1, [], 0, eq, st, now + 3 * 86400 + 1)[0])
    st2 = dict(st, master_on=False)
    ok("master OFF refuses", not r.gate("A", 1, [], 0, eq, st2, now)[0])
    new, notes = clamp_settings(st, {"risk_pct": 9, "max_positions": 0.4, "master_on": 0, "bogus": 1, "usd_inr_fixed": None})
    ok("settings clamped", new["risk_pct"] == 2.0 and new["max_positions"] == 1 and new["master_on"] is False and "bogus" not in new,
       str(notes))


# ---------------------------------------------------------------------------------------------- research
def _seed_kb(db):
    import json
    kb = ROOT / "research" / "world_market_info" / "kb"
    from app.services.world_market.store import COLL
    for n in ("cards", "techniques", "claims"):
        d = json.loads((kb / f"{n}.json").read_text(encoding="utf-8"))
        items = d if isinstance(d, list) else d.get("items") or list(d.values())
        for x in items:
            x = dict(x)
            x["_id"] = x.pop("id", None) or x["_id"]
            x.setdefault("asset", "BTC")
            db[COLL[n]].replace_one({"_id": x["_id"]}, x, upsert=True)
    return COLL


def test_research():
    print("research")
    db = mongomock.MongoClient()["wmi_lab_research"]
    COLL = _seed_kb(db)
    specs = {s.key: s for s in S.CATALOG}
    out = R.watch(db, specs, {}, dict(C.DEFAULT_SETTINGS))
    ok("first look marks the research as read", out["first_run"] and not out["new_specs"])
    an = db[C.COLL["research"]].find_one({"_id": "analysis"})
    ok("analysis counts the research", an and an["counts"]["cards"] == 20 and an["counts"]["claims"] >= 90, str(an and an["counts"]))
    ok("every catalogue reference resolves", all(v["item"] for k, v in an["evidence"].items() if not k.startswith("exp.")),
       str([k for k, v in an["evidence"].items() if not v["item"] and not k.startswith("exp.")][:5]))
    card = dict(db[COLL["cards"]].find_one({"_id": "card.atr-expansion-1h"}))
    card["_id"] = "card.atr-expansion-1h-test2"
    card["normalized"] = dict(card["normalized"], signal="high - low >= 2.0 * atr(14)", stop="1.5 * atr(14)", target="3 * atr(14)")
    card["indicators"] = []
    db[COLL["cards"]].insert_one(card)
    dup = dict(card, _id="card.atr-dup")
    dup["normalized"] = dict(card["normalized"], signal="high - low >= 1.5 * atr(14)", stop="stop 1 x atr", target="target 2 x atr")
    db[COLL["cards"]].insert_one(dup)
    other = dict(card, _id="card.unknown-tech", technique="tec.something-new")
    db[COLL["cards"]].insert_one(other)
    out = R.watch(db, specs, {}, dict(C.DEFAULT_SETTINGS))
    keys = [s.key for s, _v in out["new_specs"]]
    ok("a new card becomes a new version", "BSL-29@v2" in keys, str(keys) + " " + str(out["notes"]))
    v2 = next((s for s, v in out["new_specs"] if s.key == "BSL-29@v2"), None)
    ok("its numbers parsed into the rule", v2 and v2.params["k"] == 2.0 and v2.params["stop_atr"] == 1.5 and v2.params["tgt_atr"] == 3.0,
       str(v2 and v2.params))
    ok("it passed verification", all(v.get("ok") for s, v in out["new_specs"]))
    seen = db[C.COLL["research"]].find_one({"_id": "seen"})["items"]
    ok("a duplicate card is refused", "duplicate" in seen["card.atr-dup"]["outcome"], seen["card.atr-dup"]["outcome"])
    ok("a card without a template is listed", "no rule template" in seen["card.unknown-tech"]["outcome"])
    ok("the base version is untouched", S.BY_ID["BSL-29"].params["k"] == 1.5)
    db[C.COLL["strategies"]].update_one({"_id": "BSL-29@v2"}, {"$set": {"origin": "research"}}, upsert=True)
    loaded = R.load_versions(db, S.BY_ID)
    ok("versions rebuild at start", any(s.key == "BSL-29@v2" and s.params["k"] == 2.0 for s in loaded))
    # improvement from a flagged record
    base = S.BY_ID["BSL-13"]
    trs = []
    for i in range(40):
        reg = "bullish" if i % 2 else "strong_bearish"
        net = 900 if reg == "bullish" else -1500
        trs.append({"key": base.key, "book": f"rec:{base.key}", "net_inr": net, "gross_inr": net + 50, "charges_inr": 50,
                    "funding_inr": 0, "side": 1, "day": f"2026-12-{1 + i % 5:02d}", "exit_t": 1e9 + i, "entry_t": 1e9 + i - 1,
                    "r": net / 5000, "hold_s": 600, "reason": "stop", "regime": reg, "mfe_r": 0.2, "tf": "15m", "cat": "x"})
    out = R.watch(db, specs, {f"rec:{base.key}": trs}, dict(C.DEFAULT_SETTINGS))
    imp = [s for s, v in out["new_specs"] if s.origin == "improvement"]
    ok("a flagged record gets one improvement version", len(imp) == 1 and imp[0].parent == base.key, str([s.key for s in imp]))
    if imp:
        ok("it skips the losing regime", "strong_bearish" in imp[0].mods.get("skip_regimes", []), str(imp[0].mods))
        ok("it is a new key with its own record", imp[0].key != base.key and imp[0].version >= 2)
        ok("its change is stated", "improvement of BSL-13@v1" in (imp[0].change or ""))


# ---------------------------------------------------------------------------------------------- api
def test_api(sync_db_client):
    print("api")
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.services.world_market import access as AC
    from app.services.world_market import store
    from app.api.routes import world_market as WMR
    adb = AsyncMongoMockClient(mock_mongo_client=sync_db_client)["wmi_lab_test"]
    sdb = sync_db_client["wmi_lab_test"]
    real = store.adb
    store.adb = lambda: adb
    try:
        key = "lab-test-key-0123456789"
        AC.set_key_sync(sdb, key)
        app = FastAPI()
        app.include_router(WMR.router)
        cl = TestClient(app)
        paths = ["overview", "market", "research", "strategies", "board", "signals", "positions", "trades", "trades?book=desk",
                 "daily", "performance", "risk", "logs", "orders", "settings"]
        for pth in paths:
            r = cl.get(f"/api/wmi/lab/{pth}")
            ok(f"GET /lab/{pth}", r.status_code == 200, f"{r.status_code} {r.text[:200]}")
        r = cl.get("/api/wmi/lab/strategies/BSL-29@v1")
        ok("GET a strategy", r.status_code == 200 and r.json().get("sid") == "BSL-29", r.text[:200])
        ok("the lab route is not captured by /{asset}", cl.get("/api/wmi/lab/overview").json().get("engine") is not None)
        r = cl.post("/api/wmi/lab/settings", json={"values": {"risk_pct": 0.4}})
        ok("a write without the key is refused", r.status_code == 403, str(r.status_code))
        r = cl.post("/api/wmi/lab/settings", json={"values": {"risk_pct": 0.4}}, headers={"X-WMI-Key": key})
        ok("settings with the key", r.status_code == 200 and r.json()["values"]["risk_pct"] == 0.4, r.text[:200])
        r = cl.post("/api/wmi/lab/strategies/BSL-29@v1/toggle", json={"on": False}, headers={"X-WMI-Key": key})
        ok("a strategy toggle", r.status_code == 200, r.text[:200])
        st = sdb[C.COLL["settings"]].find_one({"_id": "settings"})
        ok("the toggle reaches the engine's settings", st["strategies"]["BSL-29@v1"] is False and st["values"]["risk_pct"] == 0.4)
        r = cl.post("/api/wmi/lab/command", json={"cmd": "close_all"}, headers={"X-WMI-Key": key})
        ok("a command is queued", r.status_code == 200 and sdb[C.COLL["commands"]].find_one({"_id": r.json()["id"]})["status"] == "new")
        ok("an unknown command is refused", cl.post("/api/wmi/lab/command", json={"cmd": "buy"}, headers={"X-WMI-Key": key}).status_code == 422)
        ok("writes are audited", sdb["wmi_audit"].count_documents({"action": {"$regex": "^lab_"}}) >= 3)
    finally:
        store.adb = real


def test_feed():
    print("feed")
    from app.services.world_market.lab import config as C, feed as F
    from app.services.world_market.lab.market import MarketData
    md = MarketData()
    fd = F.Feed(md)
    now = time.time()
    md.flow.connected(now - 120)
    say = lambda m: fd.handle(F.old_form(m))
    say({"a": [["49479.0", "1336"], ["49479.5", "1634"]], "b": [["49478.5", "4071"], ["49478.0", "4946"]], "lts": int(now * 1e6), "sy": "BTCUSD", "ts": int(now * 1e6), "type": "ob_l2"})
    ok("the order book: best bid and ask, sizes", md.book.ok and md.book.bids[0] == (49478.5, 4071.0) and md.book.asks[1] == (49479.5, 1634.0), str(md.book.bids))
    for px, role, size in (("49479.0", "t", 5.0), ("49478.5", "m", 3.0), ("49479.0", "t", 2.0)):
        say({"p": px, "r": role, "s": size, "sy": "BTCUSD", "t": int(now * 1e6), "ts": int(now * 1e6), "type": "trades"})
    ok("r = t: the buyer was the taker, r = m: the seller", md.flow.window(now + 1, 60) == (7.0, 3.0, 3), str(md.flow.window(now + 1, 60)))
    ok("the last print", md.flow.last_px == 49479.0 and abs(md.flow.last_t - now) < 1)
    say({"p": "49474.5438121", "sy": "MARK:BTCUSD", "ts": 1, "type": "mark_price"})
    say({"fi": 28800, "fr": 0.010000000000000002, "nfr": 1798819200000000, "sy": "BTCUSD", "ts": 1, "type": "funding_rate"})
    ok("mark, funding and its next settlement", md.mark == 49474.5438121 and md.funding_rate == 0.010000000000000002 and md.next_funding_t == 1798819200 and md.predicted_funding is None)
    for sym in ("BTCUSD", "ETHUSD"):
        say({"d": [{"i": 27, "m": "49474.5", "m24hc": "-2.59", "ohlc": [50775.0, 51229.0, 48839.5, 49474.5], "oi": ["1132804", "7161674.59"], "pb": ["1", "2"],
                    "q": ["49472.5", "954", "49472", "4044", None], "s": sym, "to": [1014534032.17, 1014534032.17]}], "sp": "49496.6", "sy": sym, "ts": 1, "type": "ticker"})
    t = md.ticker
    ok("open interest: contracts become bitcoin", abs(t["oi"] - 1132.804) < 1e-9 and abs(t["oi_value_usd"] - 1132.804 * 49474.5) < 1e-3 and t["oi_contracts"] == 1132804.0, str(t["oi"]))
    ok("ticker: day, quotes, spot, turnover", (t["open"], t["high"], t["low"], t["close"], t["ask"], t["bid"], t["spot"], t["turnover_usd"]) == (50775.0, 51229.0, 48839.5, 49474.5, 49472.5, 49472.0, 49496.6, 1014534032.17), str(t))
    ok("a reference market's mark, without a made-up open interest", md.refs["ETHUSD"]["ticker"]["mark"] == 49474.5 and md.refs["ETHUSD"]["ticker"]["oi"] is None)
    say({"type": "heartbeat", "ts_origin": 1})
    ok("a heartbeat changes nothing", md.ticker is t)
    ok("accepted channels", F.refused({"channels": [{"name": c["name"], "symbols": c["symbols"]} for c in F.channels()], "type": "subscriptions"}) == [])
    ok("a refused channel is seen", F.refused({"channels": [{"error": "subscription forbidden on this invalid channel", "name": "l2_orderbook"}, {"name": "trades"}], "type": "subscriptions"})
       == ["l2_orderbook: subscription forbidden on this invalid channel"])
    ok("so is the plain error of the old address", F.refused({"message": "Subscription forbidden: Invalid channel array", "type": "error"}) == ["Subscription forbidden: Invalid channel array"])
    ok("the address of the public channels", C.WS_URL.startswith("wss://public-socket.") or "WMI_LAB_WS_URL" in os.environ)


def main() -> int:
    t = time.time()
    test_isolation()
    test_feed()
    test_risk()
    test_selftest()
    db = asyncio.run(test_engine())
    test_research()
    test_api(db.client)
    print(f"\n{PASSES} checks passed, {len(FAILS)} failed in {time.time() - t:.0f} s")
    for f in FAILS:
        print("  -", f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
