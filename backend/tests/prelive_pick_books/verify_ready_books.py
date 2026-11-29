"""End-to-end check of Index Option Buying's "Ready to Live Strategies · ₹50k each" paper account (29 Nov 2026,
app.services.prelive_pick_books, book ready50k) with an in-memory Mongo. Needs `pip install mongomock-motor motor
fastapi httpx`; run from the repo root:
    python backend/tests/prelive_pick_books/verify_ready_books.py
The book trades ten strategies from TWO desks - four from the NIFTY 50 tournament (prelive_positions / prelive_trades)
and six from the Strategy Factory tab (factory_desk_positions) - each on its own Rs 50,000.
Real: prelive_pick_books, top10_books (its prelive loader, _option_parent, _row, _close_fields), plan_book,
angel_fees.option_round_trip, the routes module. Stubbed: app.core.db (in-memory), factory_desks (only its POSITIONS
collection), intraday_v2_strategies, deps."""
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
    def __getattr__(self, name):          # any `*_collection` the imported modules ask for
        if name.startswith("__"):
            raise AttributeError(name)
        return DB[name]


dbmod = _DbModule("app.core.db")
dbmod.db = DB
sys.modules["app.core.db"] = dbmod
v2 = types.ModuleType("app.services.intraday_v2_strategies")
sys.modules[v2.__name__] = v2
fd = types.ModuleType("app.services.factory_desks")
fd.POSITIONS = DB["factory_desk_positions"]          # in production: the tab's own MongoDB
sys.modules[fd.__name__] = fd
deps = types.ModuleType("app.api.deps")


async def get_current_user():
    return {}


deps.get_current_user = get_current_user
sys.modules[deps.__name__] = deps

from app.services import prelive_pick_books as pb          # noqa: E402
from app.services.angel_fees import option_round_trip      # noqa: E402

fails: list[str] = []


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + (f"   [{detail}]" if detail and not cond else ""))
    if not cond:
        fails.append(name)


def utc_naive(dt):
    return dt.astimezone(timezone.utc).replace(tzinfo=None)


NOW = utc_naive(datetime.now(timezone.utc)).replace(microsecond=0)
START = NOW - timedelta(hours=3)
IST = timezone(timedelta(hours=5, minutes=30))
LOT = 65
CAP = 50_000
BOOK = "ready50k"
TOURNAMENT = ["intra_ha_reversal@15m", "intra_adx_di@15m", "intra_orb30@15m", "it_fake_breakout@15m"]
FACTORY = ["SF0107", "SF0329", "SF0473", "SF0400", "SF0369", "SF0182"]


def day(dt):
    return dt.replace(tzinfo=timezone.utc).astimezone(IST).date().isoformat()


def iso(t):
    return t.replace(tzinfo=timezone.utc).isoformat()     # the daemon's open rows keep an ISO string


def fpos(pid, sid, entry, t_open, *, token="45396", status="OPEN", exit_=None, t_close=None, mark=None,
         desk="index-buying", kind="option_buy"):
    """A Strategy Factory tab position, as factory_desks writes it."""
    d = {"position_id": pid, "desk": desk, "strategy_id": sid, "strategy_name": sid, "kind": kind,
         "timeframe": "15m", "symbol": "NIFTY", "signal_side": "BUY", "side": "BUY",
         "legs": [{"token": token, "tradingsymbol": f"NIFTY02DEC26{token}CE", "strike": 26200.0, "option_type": "CE",
                   "expiry": "2026-12-02", "side": "BUY", "entry": entry}],
         "lots": 1, "lot_size": LOT, "entry_px": entry, "capital_deployed": round(entry * LOT, 2), "status": status,
         "opened_at": t_open, "opened_on": day(t_open), "closed_at": None, "closed_on": None, "exit_reason": None}
    if mark is not None:
        d["mark_legs"] = [mark]
    if status == "CLOSED":
        d.update({"exit_legs": [exit_], "closed_at": t_close, "closed_on": day(t_close), "exit_reason": "target"})
    return d


def tpos(key, t_open, premium, ask, *, sid="50001", mark=None):
    """An open NIFTY 50 tournament position (prelive_positions), as the prelive-service daemon writes it."""
    return {"key": key, "entry_ts": iso(t_open), "entry_premium": premium, "entry_ask": ask,
            "mark": mark if mark is not None else premium, "security_id": sid, "strike": 26200, "option_type": "CE",
            "expiry": "2026-12-02", "lot_size": LOT}


def ttrade(key, t_open, premium, ask, exit_premium, bid, t_exit, *, sid="50001"):
    """A closed NIFTY 50 tournament trade (prelive_trades): entry time as a Mongo date, the bid it sold at."""
    return {"key": key, "entry_ts": t_open, "entry_premium": premium, "entry_ask": ask, "exit_premium": exit_premium,
            "exit_bid": bid, "exit_ts": t_exit, "security_id": sid, "strike": 26200, "option_type": "CE",
            "expiry": "2026-12-02", "lot_size": LOT, "session": day(t_open), "exit_reason": "target"}


def option_net(entry, exit_, lots, on):
    gross = (exit_ - entry) * LOT * lots
    fb = option_round_trip(entry, max(exit_, 0.0), lots, LOT, on=datetime.fromisoformat(on).date())
    return round(gross, 2), round(gross - fb.total, 2), fb.total


def lots_for(price):
    return int(CAP // (price * LOT))


def shape():
    b = pb.BOOKS.get(BOOK)
    check("ready50k exists, last of the books, with the owner's name", b is not None and pb.BOOK_KEYS[-1] == BOOK
          and b.label == "Ready to Live Strategies · ₹50k each", str(pb.BOOK_KEYS[-3:]))
    check("ten picks: the four tournament strategies, then the six Strategy Factory ones, numbered 1-10",
          [p.key for p in b.picks] == TOURNAMENT + FACTORY and [p.rank for p in b.picks] == list(range(1, 11)))
    check("Rs 50,000 for each strategy, one position at a time, its own account each",
          b.capital == CAP and b.slots == 1 and b.per_strategy and b.total_capital == 500_000
          and [a for a, _ in b.accounts()] == TOURNAMENT + FACTORY)
    check("every pick says where it was picked from", set(dict(b.picked_from)) == set(TOURNAMENT + FACTORY)
          and all(v for _, v in b.picked_from))
    names = {p.key: p.name for p in b.picks}
    check("the Factory picks carry the tab's names, as on the owner's screenshots",
          names["SF0107"] == "Engulfing Candle · 15m" and names["SF0329"] == "Trend Pullback to EMA · 15m"
          and names["SF0473"] == "Pullback + EMA + RSI + VWAP · 15m" and names["SF0400"] == "MACD Histogram Turn · 5m"
          and names["SF0369"] == "RSI Trend Regime (40/60) · 15m" and names["SF0182"] == "Three Soldiers / Crows · 1h")
    from app.services.prelive_pick_roster import SF546
    roster = {r[0]: r[5] for r in SF546}
    check("each Factory pick is that id on the tab's roster", all(roster.get(k) == names[k] for k in FACTORY))
    check("no other book changed: 28 before it, the bands still grouped",
          len(pb.BOOKS) == 29 and pb.BOOK_KEYS[:2] == ["best2L", "premium50k"] and pb.BOOK_KEYS[-2] == "sf_all_10L"
          and BOOK not in pb.groups().get("sf-bands", []))


async def copy():
    P, T, F = DB["prelive_positions"], DB["prelive_trades"], DB["factory_desk_positions"]
    await pb.STATE.insert_one({"_id": f"start:{BOOK}", "started_at": START, "book": BOOK})
    t = NOW - timedelta(minutes=120)
    # The tournament: intra_ha_reversal open (ask 101, mark 110); intra_orb30 opened and closed between two looks;
    # it_fake_breakout bought the SAME contract as SF0107 below; a Top 10 strategy that is not a pick; one from before the
    # start.
    await P.insert_many([
        tpos("intra_ha_reversal@15m", t, 100.0, 101.0, mark=110.0),
        tpos("it_fake_breakout@15m", t + timedelta(minutes=3), 120.0, 120.6, sid="50009", mark=118.0),
        tpos("ema_200_trend@15m", t, 80.0, 80.4, sid="50004"),                 # Top 10 #1, not a pick
        tpos("intra_adx_di@15m", START - timedelta(minutes=30), 90.0, 90.5, sid="50005"),   # before the start
    ])
    await T.insert_one(ttrade("intra_orb30@15m", t + timedelta(minutes=1), 60.0, 60.3, 75.0, 74.6,
                              NOW - timedelta(minutes=30), sid="50002"))
    # The tab: SF0107 on the same contract as it_fake_breakout's (token 50009) at the same time; SF0329 and SF0473 on one
    # trade together; SF0400 on an option too dear for one lot; SF0182 opened and closed; a strategy in no pick; another
    # tab's trade of a pick.
    await F.insert_many([
        fpos("fa", "SF0107", 120.0, t + timedelta(minutes=3), token="50009", mark=125.0),
        fpos("fb", "SF0329", 140.0, t + timedelta(minutes=10), token="45410", mark=150.0),
        fpos("fc", "SF0473", 140.0, t + timedelta(minutes=10), token="45410", mark=150.0),
        fpos("fd", "SF0400", 800.0, t + timedelta(minutes=12), token="45411"),          # Rs 52,000 a lot
        fpos("fe", "SF0182", 110.0, t + timedelta(minutes=15), token="45412", status="CLOSED", exit_=90.0,
             t_close=NOW - timedelta(minutes=20)),
        fpos("ff", "SF9999", 100.0, t + timedelta(minutes=16), token="45413"),
        fpos("fg", "SF0369", 100.0, t + timedelta(minutes=17), token="45414", desk="index-selling",
             kind="credit_spread"),
    ])

    out = await pb.sync(entries=True, only=BOOK)
    r = out.get(BOOK, {})
    check("first pass: ten accounts, those with work ran, no error", r.get("accounts") == 10 and not r.get("errors")
          and "error" not in r, str(r))
    out2 = await pb.sync(entries=True, only=BOOK)        # a copy opened in a pass is marked on the next
    check("second pass is clean", not out2[BOOK].get("errors") and "error" not in out2[BOOK], str(out2))
    rows = [x async for x in pb.POSITIONS.find({"book": BOOK})]
    by = {x["key"]: x for x in rows}
    check("copied: the picks' own trades on both desks, nothing else",
          sorted(by) == sorted(["intra_ha_reversal@15m", "intra_orb30@15m", "it_fake_breakout@15m",
                                "SF0107", "SF0329", "SF0473", "SF0182"]) and len(rows) == 7, str(sorted(by)))

    a = by.get("intra_ha_reversal@15m")
    la = lots_for(101.0)
    check("tournament pick: whole lots up to its own Rs 50,000, bought at the ask, in its own account",
          a is not None and a["qty"] == la and a["entry_px"] == 101.0 and a["account"] == "intra_ha_reversal@15m"
          and a["allocation"] == CAP and abs(a["capital_deployed"] - la * 101.0 * LOT) < 0.01
          and a["capital_deployed"] <= CAP and a["desk"] == "ready:index-buying", str(a and (a["qty"], la)))
    check("tournament pick: marked at the tournament's mark",
          a is not None and abs(a["unrealized_pnl"] - (110.0 - 101.0) * LOT * la) < 0.01, str(a and a["unrealized_pnl"]))
    o = by.get("intra_orb30@15m")
    lo = lots_for(60.3)
    g, n, fee = option_net(60.3, 74.6, lo, day(NOW - timedelta(minutes=30)))
    check("tournament trade opened and closed between looks: booked at the ask in, the bid out, Angel's card on its lots",
          o is not None and o["status"] == "CLOSED" and o["qty"] == lo and abs(o["gross_pnl"] - g) < 0.01
          and abs(o["realized_pnl"] - n) < 0.01 and abs(o["fees"] - round(fee, 2)) < 0.01,
          str(o and (o["qty"], o["gross_pnl"], o["realized_pnl"])) + f" vs {(lo, g, n)}")
    s7 = by.get("SF0107")
    l7 = lots_for(120.0)
    check("Factory pick: whole lots up to its own Rs 50,000 at the tab's fill, marked at the tab's mark",
          s7 is not None and s7["qty"] == l7 and s7["account"] == "SF0107" and s7["strategy_name"] == "Engulfing Candle · 15m"
          and abs(s7["unrealized_pnl"] - (125.0 - 120.0) * LOT * l7) < 0.01, str(s7 and (s7["qty"], l7)))
    check("a tournament and a Factory pick on the same contract at once: each in its own account",
          s7 is not None and by.get("it_fake_breakout@15m") is not None and s7["symbol"] == "50009"
          and by["it_fake_breakout@15m"]["symbol"] == "50009")
    check("SF0329 and SF0473 on one trade: each copied into its own account",
          by.get("SF0329") is not None and by.get("SF0473") is not None and by["SF0329"]["account"] == "SF0329"
          and by["SF0473"]["account"] == "SF0473" and by["SF0329"]["symbol"] == by["SF0473"]["symbol"] == "45410")
    s82 = by.get("SF0182")
    l82 = lots_for(110.0)
    g82, n82, _ = option_net(110.0, 90.0, l82, day(NOW - timedelta(minutes=20)))
    check("Factory trade opened and closed: booked at the tab's exit, a loss", s82 is not None
          and s82["status"] == "CLOSED" and s82["qty"] == l82 and abs(s82["realized_pnl"] - n82) < 0.01 and n82 < 0,
          str(s82 and s82["realized_pnl"]))
    sc = {x["key"]: x["skipped"] async for x in pb.SCORES.find({"book": BOOK})}
    check("an option above Rs 769 cannot buy one lot within Rs 50,000: skipped as price_above_cap",
          "SF0400" not in by and sc.get("SF0400", {}).get("price_above_cap") == 1, str(sc))

    # The desks close two positions: the tournament moves intra_ha_reversal's row to prelive_trades with its exit bid;
    # the tab closes SF0107.
    await P.delete_one({"key": "intra_ha_reversal@15m"})
    t_x = NOW - timedelta(minutes=5)
    await T.insert_one(ttrade("intra_ha_reversal@15m", t, 100.0, 101.0, 131.0, 130.4, t_x))
    await F.update_one({"position_id": "fa"}, {"$set": {"status": "CLOSED", "exit_legs": [126.0], "closed_at": t_x,
                                                        "closed_on": day(t_x), "exit_reason": "eod"}})
    await pb.sync(entries=True, only=BOOK)
    a2 = await pb.POSITIONS.find_one({"book": BOOK, "key": "intra_ha_reversal@15m"})
    ga, na, _ = option_net(101.0, 130.4, la, day(t_x))
    check("when the tournament closes, the copy closes at its exit bid", a2["status"] == "CLOSED"
          and abs(a2["realized_pnl"] - na) < 0.01 and abs(a2["gross_pnl"] - ga) < 0.01, str(a2.get("realized_pnl")))
    s7b = await pb.POSITIONS.find_one({"book": BOOK, "key": "SF0107"})
    g7, n7, _ = option_net(120.0, 126.0, l7, day(t_x))
    check("when the tab closes, the copy closes at the tab's exit", s7b["status"] == "CLOSED"
          and abs(s7b["realized_pnl"] - n7) < 0.01 and s7b["exit_reason"] == "eod", str(s7b.get("realized_pnl")))
    n_before = await pb.POSITIONS.count_documents({"book": BOOK})
    await pb.sync(entries=True, only=BOOK)
    check("passes are idempotent: no duplicate copies", await pb.POSITIONS.count_documents({"book": BOOK}) == n_before)

    # A strategy's next trade is sized on what its own account has left.
    t2 = NOW - timedelta(minutes=2)
    await F.insert_one(fpos("fh", "SF0182", 100.0, t2, token="45415"))
    await pb.sync(entries=True, only=BOOK)
    h = await pb.POSITIONS.find_one({"book": BOOK, "parent_position_id": "fh"})
    lh = int((CAP + n82) // (100.0 * LOT))
    check("after a loss the strategy's next position is sized on its own smaller cash", h is not None
          and h["qty"] == lh and lh < lots_for(100.0), str(h and h["qty"]) + f" vs {lh}")

    # The loader finds an open copy's parent on its own desk, even when the parent is older than the window.
    since = NOW + timedelta(days=1)
    tid = (await pb.POSITIONS.find_one({"book": BOOK, "key": "it_fake_breakout@15m"}))["parent_position_id"]
    got = await pb._load_ready(since, set(TOURNAMENT + FACTORY), [tid, "fb"])
    check("the loader routes each pointed parent to its own desk", sorted(p["position_id"] for p in got) == sorted([tid, "fb"])
          and "|" in tid, str([p["position_id"] for p in got]))
    got_t = await pb._load_ready(START, set(TOURNAMENT), [])
    got_f = await pb._load_ready(START, set(FACTORY), [])
    check("tournament keys read only the tournament, Factory ids only the tab",
          all("|" in p["position_id"] for p in got_t) and all("|" not in p["position_id"] for p in got_f)
          and {p["key"] for p in got_t} <= set(TOURNAMENT) and {p["key"] for p in got_f} <= set(FACTORY))

    s = await pb.summary(BOOK)
    rows = [x async for x in pb.POSITIONS.find({"book": BOOK})]
    realized = sum(x["realized_pnl"] for x in rows if x["status"] == "CLOSED")
    check("summary: Rs 50,000 each, Rs 5 lakh in all, one position per strategy, its own label and source",
          s["book"] == BOOK and s["desk_capital"] == 500_000 and s["per_strategy_capital"] == CAP
          and s["position_cap"] == CAP and s["max_open_positions"] == 10 and s["strategies"] == 10
          and s["per_strategy"] is True and s["board_ranks"] == list(range(1, 11))
          and s["source_label"] == "the two desks" and s["picked_at"] == pb.READY_PICKED_AT
          and s["caveat_title"].startswith("Chosen from the best rows"), str({k: s.get(k) for k in ("desk_capital", "label")}))
    check("summary adds up its accounts", abs(s["realized_pnl"] - realized) < 0.05, f"{s['realized_pnl']} vs {realized}")
    lb = await pb.leaderboard(BOOK)
    check("leaderboard: the ten in list order, each on its own Rs 50,000, with where it was picked from",
          [x["key"] for x in lb] == TOURNAMENT + FACTORY and all(x["allocation"] == CAP for x in lb)
          and all(x["picked_from"] for x in lb) and lb[0]["picked_from"].startswith("Top 10 Paper Trade"))
    r82 = next(x for x in lb if x["key"] == "SF0182")
    check("leaderboard: a strategy's return is on its own Rs 50,000",
          abs(r82["roi_pct"] - (r82["net_pnl"] + r82["unrealized_pnl"]) / CAP * 100) < 1e-3
          and abs(r82["equity"] - (CAP + r82["net_pnl"] + r82["unrealized_pnl"])) < 0.01)
    other = await pb.leaderboard("sf_top10")
    check("other books' rows have no picked_from", all(x["picked_from"] is None for x in other))


def routes():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.api.routes import prelive_pick_books as r
    app = FastAPI()
    app.include_router(r.router)
    c = TestClient(app)                                    # no `with`: the startup loop is not started
    s = c.get("/api/prelive-pick-books/summary", params={"book": BOOK})
    lb = c.get("/api/prelive-pick-books/leaderboard", params={"book": BOOK})
    pos = c.get("/api/prelive-pick-books/positions", params={"book": BOOK, "status": "ALL"})
    check("GET summary / leaderboard / positions of ready50k answer over HTTP", s.status_code == 200
          and lb.status_code == 200 and pos.status_code == 200 and s.json()["book"] == BOOK
          and s.json()["label"] == "Ready to Live Strategies · ₹50k each" and lb.json()["total"] == 10
          and len(pos.json()["positions"]) >= 7, f"{s.status_code} {lb.status_code} {pos.status_code}")
    books = r.pb.books()
    rb = books[-1]
    check("books(): ready50k last, Rs 5 lakh, its ten picks with where each was picked from", rb["book"] == BOOK
          and rb["capital"] == 500_000 and rb["per_strategy_capital"] == CAP and len(rb["picks"]) == 10
          and all(p["from"] for p in rb["picks"]))


async def everything():
    out = await pb.sync(entries=True)
    errs = {k: v for k, v in out.items() if "error" in v or v.get("errors")}
    check("a full pass over every book runs without an error", len(out) == len(pb.BOOKS) and not errs, str(errs)[:300])


async def main():
    shape()
    await copy()
    await everything()
    routes()
    print(f"\n{'ALL PASS' if not fails else str(len(fails)) + ' FAILED: ' + ', '.join(fails)}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
