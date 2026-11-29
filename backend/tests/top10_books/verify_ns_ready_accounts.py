"""End-to-end check of NIFTY 50 Option Scalping's "Ready to live strategies" account (29 Nov 2026): fifteen strategies
the owner picked off this page's paper accounts, each trading Rs 50,000 of its own (app.services.top10_books,
group "ready-live"), with an in-memory Mongo. Needs `mongomock-motor` (pip --target is fine); run from the repo root:
    python backend/tests/top10_books/verify_ns_ready_accounts.py
Real: top10_books (picked books, the NIFTY scalp loader, sizing, groups/accounts/group_positions), plan_book,
angel_fees.option_round_trip, nifty_scalp_strategies.CATALOG (the ids), the routes module. Stubbed: app.core.db
(in-memory), intraday_v2_strategies, deps."""
import asyncio
import sys
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "shared"))
from mongomock_motor import AsyncMongoMockClient  # noqa: E402

DB = AsyncMongoMockClient()["test"]


class _DbModule(types.ModuleType):
    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return DB[name]


dbmod = _DbModule("app.core.db")
dbmod.db = DB
sys.modules["app.core.db"] = dbmod
sys.modules["app.services.intraday_v2_strategies"] = types.ModuleType("app.services.intraday_v2_strategies")
deps = types.ModuleType("app.api.deps")


async def get_current_user():
    return {}


deps.get_current_user = get_current_user
sys.modules[deps.__name__] = deps

from app.services import top10_books as t10  # noqa: E402
from app.services.nifty_scalp_strategies import CATALOG_BY_ID  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:  # noqa: BLE001
    pass

fails: list[str] = []


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + (f"   [{detail}]" if detail and not cond else ""))
    if not cond:
        fails.append(name)


IST = timezone(timedelta(hours=5, minutes=30))
NOW = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
START = NOW - timedelta(hours=3)
LOT = 65
CAP = 50_000
READY_KEYS = [f"ready{n}_50k" for n in range(1, 16)]
# The owner's thirteen screenshots of 29 Nov 2026, in order; four strategies were on two or three of them.
SHOTS = [
    "TTM Squeeze Release · 4 hours",          # Prime Premium Strategies · ₹2 lakh (and Paper book #2)
    "Fibonacci 61.8% Bounce · 10 minutes",    # Top 25 #2
    "Parabolic SAR Flip · 10 minutes",        # #3
    "Outside Bar Reversal · 5 minutes",       # #4
    "Donchian Slow Break · 10 minutes",       # #5
    "Morning / Evening Star · 10 minutes",    # #8
    "Round Number Break · 1 minute",          # #10
    "Outside Bar Reversal · 10 minutes",      # #11
    "Prior Extreme Breakout · 10 minutes",    # #12 (and both Top 10 books)
    "Morning / Evening Star · 1 hour",        # #17 (and Rank 16-20)
    "Fibonacci 61.8% Bounce · 15 minutes",    # #18 (and Rank 16-20)
    "Outside Bar Reversal · 30 minutes",      # #20
    "Outside Bar Reversal · 1 hour",          # #21
    "RSI Divergence · 1 hour",                # Paper book #4
    "CCI Zero Cross · 1 minute",              # Rank 26-30
]


def day(dt):
    return dt.replace(tzinfo=timezone.utc).astimezone(IST).date().isoformat()


def npos(pid, sid, entry, t_open, *, token, status="OPEN", exit_=None, t_close=None, ltp=None):
    d = {"position_id": pid, "strategy_id": sid, "strategy_name": sid, "angel_token": token,
         "symbol": f"NIFTY02DEC26{token}CE", "lot_size": LOT, "lots": 1, "entry_premium": entry,
         "exit_premium": None, "ltp": ltp, "status": status, "expiry": "2026-12-02",
         "opened_at": t_open, "opened_on": day(t_open), "closed_at": None, "closed_on": None, "exit_reason": None}
    if status == "CLOSED":
        d.update({"exit_premium": exit_, "closed_at": t_close, "closed_on": day(t_close), "exit_reason": "target"})
    return d


def definitions():
    keys = t10.book_keys("nifty-scalp")
    check("the 15 accounts come right after prime10L; the 59 earlier books are where they were",
          keys[59:74] == READY_KEYS and keys[57:59] == ["prime2L", "prime10L"] and keys[:4] == ["top2L", "top10L", "prem2L", "prem50k"],
          str(keys[56:62]))
    check("no other desk gains a book", all(t10.book_keys(k) == ["top2L", "top10L"] for k in t10.DESKS if k != "nifty-scalp"))
    g = t10.groups("nifty-scalp")
    check("groups(): ready-live = the 15 in order; the earlier groups keep their sizes",
          g.get("ready-live") == READY_KEYS and len(g.get("rank-band", [])) == 20 and len(g.get("paper-top4", [])) == 8
          and len(g.get("top25-each", [])) == 25, str({k: len(v) for k, v in g.items()}))
    picks = t10._NS_READY_PICKS
    check("15 picks, 15 different strategies, in the order of the owner's screenshots",
          len(picks) == 15 and len({p.key for p in picks}) == 15 and [p.name for p in picks] == SHOTS,
          str([p.name for p in picks][:3]))
    bad = [p.key for p in picks if p.key not in CATALOG_BY_ID or CATALOG_BY_ID[p.key].name != p.name]
    check("every id is that strategy in the desk's own catalog (ns_<tf>_<template index>), checked by name", not bad, str(bad))
    earlier = {p.key: p.name for p in (t10._NS_RANK_TOP50 + t10._NS_RANK_TOP25_1811 + t10._NS_PAPER_TOP4
                                       + t10._NS_PRIME_PICKS + t10.DESKS["nifty-scalp"].picks)}
    clash = [p.key for p in picks if p.key in earlier and earlier[p.key] != p.name]
    check("...and the same name wherever the earlier books hold the same id", not clash, str(clash))
    check("the four seen twice or more are in once each", sum(p.key == "ns_10m_44" for p in picks) == 1
          and sum(p.key == "ns_4h_28" for p in picks) == 1 and sum(p.key == "ns_1h_40" for p in picks) == 1
          and sum(p.key == "ns_15m_48" for p in picks) == 1)
    d = t10.DESKS["nifty-scalp"]
    bad = []
    for n, p in enumerate(picks, 1):
        k = f"ready{n}_50k"
        pb = t10.picked_book("nifty-scalp", k)
        ok = (pb is not None and pb.capital == CAP and pb.max_open == 1 and pb.picks == (p,) and pb.group == "ready-live"
              and pb.label == f"Ready to live · {t10._ns_short(p.name)} · ₹50k" and pb.picked_at == "2026-11-29T22:27:00+05:30"
              and pb.source == t10._NS_READY_SEEN[p.key] and pb.source
              and f"#{n} of the fifteen" in pb.pick_rule and f"Rank {p.rank} of 456" in pb.pick_rule
              and t10.position_cap(d, k) == CAP and t10.book_capital("nifty-scalp", k) == CAP)
        if not ok:
            bad.append(k)
    check("every account: one strategy, one slot, Rs 50,000, its label, where it was seen, its rank in the rule", not bad, str(bad))
    rsi = t10.picked_book("nifty-scalp", "ready14_50k")
    check("RSI Divergence 1h (down on the desk) says so; no other account does",
          rsi.picks[0].key == "ns_1h_12" and "down on the desk" in rsi.pick_rule
          and not any("down on the desk" in t10.picked_book("nifty-scalp", k).pick_rule for k in READY_KEYS if k != "ready14_50k"))
    check("labels read like the page", t10.picked_book("nifty-scalp", "ready1_50k").label == "Ready to live · TTM Squeeze Release 4h · ₹50k"
          and t10.picked_book("nifty-scalp", "ready15_50k").label == "Ready to live · CCI Zero Cross 1m · ₹50k")
    check("rupees in Indian grouping", t10._inr(718188.47) == "+₹7,18,188" and t10._inr(-168417.75) == "-₹1,68,418"
          and t10._inr(47842) == "+₹47,842" and t10._inr(500) == "+₹500" and t10._inr(12345678) == "+₹1,23,45,678",
          str([t10._inr(718188.47), t10._inr(-168417.75), t10._inr(12345678)]))
    check("the desk's own figures appear in the rule", "+₹7,18,188 (+359.1%)" in t10.picked_book("nifty-scalp", "ready1_50k").pick_rule
          and "-₹1,68,418 (-84.2%)" in rsi.pick_rule, t10.picked_book("nifty-scalp", "ready1_50k").pick_rule)
    p1 = t10.picked_book("nifty-scalp", "prime2L")
    check("the earlier books are unchanged (source stays empty, Prime keeps its two)",
          p1.source == "" and [p.key for p in p1.picks] == ["ns_5m_46", "ns_4h_28"]
          and t10.picked_book("nifty-scalp", "each2_2L").capital == 200_000)


async def trading():
    N = DB["nifty_scalp_positions"]
    for b in t10.book_keys("nifty-scalp"):
        await t10.STATE.insert_one({"_id": f"start:nifty-scalp:{b}", "started_at": START, "desk": "nifty-scalp", "book": b})
    m = lambda x: NOW - timedelta(minutes=x)   # noqa: E731
    await N.insert_one(npos("r1", "ns_4h_28", 100.0, m(150), token="S1", ltp=110.0))            # TTM 4h, open
    await N.insert_one(npos("r2", "ns_10m_48", 100.0, m(140), token="S1", ltp=104.0))           # Fibonacci 10m, SAME option
    await N.insert_one(npos("r2b", "ns_10m_48", 90.0, m(130), token="S2", ltp=91.0))            # Fibonacci again, slot full
    await N.insert_one(npos("r14", "ns_1h_12", 50.0, m(120), token="S3", status="CLOSED",
                            exit_=40.0, t_close=m(100)))                                        # RSI 1h, a loss
    await N.insert_one(npos("r14b", "ns_1h_12", 60.0, m(90), token="S4", ltp=62.0))             # RSI again, after the loss
    await N.insert_one(npos("r15", "ns_1m_14", 40.0, m(110), token="S5", status="CLOSED",
                            exit_=60.0, t_close=m(95)))                                         # CCI 1m, a win
    await N.insert_one(npos("r15b", "ns_1m_14", 30.0, m(80), token="S6", ltp=33.0))             # CCI again, after the win
    await N.insert_one(npos("big", "ns_10m_31", 800.0, m(70), token="S7", ltp=800.0))           # one lot Rs 52,000 > Rs 50,000
    await N.insert_one(npos("x", "ns_5m_46", 70.0, m(60), token="S8", ltp=71.0))                # not one of the fifteen
    await N.insert_one(npos("old", "ns_10m_38", 80.0, START - timedelta(minutes=30), token="S9", ltp=85.0))  # before start
    out = await t10.sync(entries=True, only="nifty-scalp")
    errs = {k: v for k, v in out.items() if "error" in v}
    check("one pass over every book on the desk (74), no errors", len(out) == len(t10.book_keys("nifty-scalp")) == 74
          and not errs, str(errs)[:300])
    await t10.sync(entries=True, only="nifty-scalp")

    rows = [r async for r in t10.POSITIONS.find({})]
    by = {(r["book"], r["parent_position_id"]): r for r in rows}
    held = lambda b: {pid for (bk, pid) in by if bk == b}   # noqa: E731
    check("TTM 4h's trade is copied into its own Rs 50,000 only, among the fifteen",
          "r1" in held("ready1_50k") and not any("r1" in held(k) for k in READY_KEYS[1:]))
    r = by[("ready1_50k", "r1")]
    check("all-in whole lots on Rs 50,000: 7 lots of a Rs 6,500 lot", r["qty"] == CAP // (100 * LOT) == 7
          and r["capital_deployed"] == 7 * 6500, str(r["qty"]))
    check("two strategies hold the SAME option at once, each with its own money (no symbol_held across accounts)",
          "r2" in held("ready2_50k") and by[("ready1_50k", "r1")]["symbol"] == by[("ready2_50k", "r2")]["symbol"])
    sk = {(s["book"], s["key"]): s.get("skipped", {}) async for s in t10.SCORES.find({"desk": "nifty-scalp"})}
    check("one slot: while r2 is open, r2b is skipped and counted as full",
          "r2b" not in held("ready2_50k") and sk.get(("ready2_50k", "ns_10m_48"), {}).get("full") == 1,
          str(sk.get(("ready2_50k", "ns_10m_48"))))
    c = by.get(("ready14_50k", "r14"))
    check("RSI 1h's loss: 15 lots of a Rs 3,250 lot, closed at the desk's exit, charges on top of the loss",
          c is not None and c["qty"] == 15 and c["status"] == "CLOSED" and c["realized_pnl"] < (40 - 50) * LOT * 15 < 0,
          str(c and (c["qty"], c["realized_pnl"])))
    after = by.get(("ready14_50k", "r14b"))
    want = int(min(CAP, CAP + c["realized_pnl"]) // (60 * LOT)) if c else -1
    check("...after a loss it trades the cash it has left (10 lots of Rs 3,900 from about Rs 40,000)",
          after is not None and after["qty"] == want == 10, str(after and after["qty"]))
    w = by.get(("ready15_50k", "r15"))
    w2 = by.get(("ready15_50k", "r15b"))
    check("CCI 1m's win: 19 lots, then the profit is kept, not staked again (25 lots = Rs 50,000 // Rs 1,950)",
          w is not None and w["qty"] == 19 and w["realized_pnl"] > 0 and w2 is not None and w2["qty"] == CAP // (30 * LOT) == 25,
          str((w and w["qty"], w2 and w2["qty"])))
    check("a lot dearer than Rs 50,000 is skipped and counted as price_above_cap",
          "big" not in held("ready3_50k") and sk.get(("ready3_50k", "ns_10m_31"), {}).get("price_above_cap") == 1,
          str(sk.get(("ready3_50k", "ns_10m_31"))))
    check("a strategy outside the fifteen enters none of them", not any(pid == "x" for (bk, pid) in by if bk.startswith("ready")))
    check("no backfill: a trade opened before the start is not copied", "old" not in held("ready8_50k"))
    check("the same desk trade still reaches the earlier accounts (Top 25 #2 has r2)", "r2" in held("each2_2L"))

    accts = await t10.accounts("nifty-scalp", "ready-live")
    check("accounts('ready-live'): 15 summaries in order, each picked, in its group, with where it was seen",
          [a["book"] for a in accts] == READY_KEYS and all(a["group"] == "ready-live" and a["picked"] for a in accts)
          and all(a["picked_from"] == t10._NS_READY_SEEN[a["roster"][0]] for a in accts))
    a1 = accts[0]
    check("...each with Rs 50,000, one slot, its one strategy and its name",
          a1["desk_capital"] == CAP and a1["max_open_positions"] == 1 and a1["roster"] == ["ns_4h_28"]
          and a1["pick_names"] == ["TTM Squeeze Release · 4 hours"] and a1["open_positions"] == 1
          and a1["position_cap"] == CAP and a1["copying_since"] is not None)
    check("...an untouched account sits at Rs 50,000", accts[3]["equity"] == CAP and accts[3]["open_positions"] == 0
          and accts[3]["closed_positions"] == 0)
    tot = sum(a["equity"] for a in accts)
    real = sum(a["realized_pnl"] for a in accts)
    unreal = sum(a["unrealized_pnl"] for a in accts)
    check("the account adds up: Rs 7,50,000 + realised + unrealised", abs(tot - (15 * CAP + real + unreal)) < 0.05
          and sum(a["desk_capital"] for a in accts) == 750_000, str((tot, real, unreal)))
    other = await t10.summary("nifty-scalp", "each2_2L")
    check("an earlier account carries no picked_from", other["picked_from"] is None and other["book"] == "each2_2L")

    op = await t10.group_positions("nifty-scalp", "ready-live", "OPEN")
    cl = await t10.group_positions("nifty-scalp", "ready-live", "CLOSED")
    check("group_positions OPEN: the fifteen's open rows only, each with its book",
          {(p["book"], p["parent_position_id"]) for p in op}
          == {("ready1_50k", "r1"), ("ready2_50k", "r2"), ("ready14_50k", "r14b"), ("ready15_50k", "r15b")},
          str(sorted((p["book"], p["parent_position_id"]) for p in op)))
    check("...newest first", [p["parent_position_id"] for p in op] == ["r15b", "r14b", "r2", "r1"],
          str([p["parent_position_id"] for p in op]))
    check("group_positions CLOSED: the two closed trades, with dates as ISO strings",
          {(p["book"], p["parent_position_id"]) for p in cl} == {("ready14_50k", "r14"), ("ready15_50k", "r15")}
          and all(isinstance(p["closed_at"], str) and "_id" not in p for p in cl))
    check("group_positions of a group the desk lacks is empty", await t10.group_positions("nifty-scalp", "nope") == []
          and await t10.group_positions("zero-hero", "ready-live") == [])


def routes():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.api.routes import top10_books as r
    app = FastAPI()
    app.include_router(r.router)
    c = TestClient(app)
    a = c.get("/api/top10-books/nifty-scalp/accounts", params={"group": "ready-live"})
    check("GET /accounts?group=ready-live answers 15", a.status_code == 200 and a.json()["total"] == 15
          and a.json()["groups"]["ready-live"] == READY_KEYS, str(a.status_code))
    p = c.get("/api/top10-books/nifty-scalp/accounts/positions", params={"group": "ready-live", "status": "OPEN"})
    j = p.json() if p.status_code == 200 else {}
    check("GET /accounts/positions?group=ready-live answers the open rows of all fifteen",
          p.status_code == 200 and len(j.get("positions", [])) == 4 and j["status"] == "OPEN"
          and all(x["book"] in READY_KEYS for x in j["positions"]), str(p.status_code))
    p = c.get("/api/top10-books/nifty-scalp/accounts/positions", params={"group": "ready-live", "status": "closed"})
    check("...and the closed ones", p.status_code == 200 and len(p.json()["positions"]) == 2)
    n = c.get("/api/top10-books/nifty-scalp/accounts/positions", params={"group": "nope"})
    check("an unknown group answers 404, worded as /accounts words it", n.status_code == 404
          and n.json()["detail"] == "No 'nope' accounts on 'nifty-scalp'", str(n.status_code))
    z = c.get("/api/top10-books/zero-hero/accounts/positions", params={"group": "ready-live"})
    u = c.get("/api/top10-books/no-such-desk/accounts/positions", params={"group": "ready-live"})
    check("a desk without the group, or no such desk, answers 404", z.status_code == 404 and u.status_code == 404)
    s = c.get("/api/top10-books/nifty-scalp/summary", params={"book": "ready14_50k"}).json()
    check("summary of an account answers for THAT book", s["book"] == "ready14_50k"
          and s["label"] == "Ready to live · RSI Divergence 1h · ₹50k" and s["desk_capital"] == CAP
          and s["picked_from"] == "Paper book #4 · ₹2 lakh (₹3,46,535, +73.27%)")
    lb = c.get("/api/top10-books/nifty-scalp/leaderboard", params={"book": "ready9_50k"}).json()
    check("its leaderboard: the one strategy, picked at desk Rank 9 (80.9)", lb["book"] == "ready9_50k"
          and [x["key"] for x in lb["rows"]] == ["ns_10m_44"] and lb["rows"][0]["picked_rank"] == 9
          and lb["rows"][0]["picked_score"] == 80.9)
    d = c.get("/api/top10-books/desks").json()
    ns = next(x for x in d["desks"] if x["desk"] == "nifty-scalp")
    rb = [b for b in ns["desk_books"] if b["book"].startswith("ready")]
    check("/desks lists the fifteen with Rs 50,000 each", len(rb) == 15 and all(b["capital"] == CAP for b in rb))


async def main():
    definitions()
    await trading()
    routes()
    print(f"\n{'ALL PASS' if not fails else str(len(fails)) + ' FAILED: ' + ', '.join(fails)}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
