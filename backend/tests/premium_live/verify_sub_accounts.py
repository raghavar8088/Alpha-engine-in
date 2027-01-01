"""8 Dec 2026, the owner: "create two more tabs, the Premium Crypto Desk and the Premium Gold Desk ... configure the new
Delta Exchange sub-accounts for the real-money trading ... same like the current desks are working ... for the gold one
sub-account and the crypto another ... do not change anything in the existing live trading", with a key file for each.

Two desks on Delta sub-accounts of their own (premium_live.Desk.account, ACCOUNTS), empty at first ("Empty, I'll send
lists"); the lists came that night (9 Dec): six of the bitcoin desk's books on the Premium Crypto Desk, eleven of the
gold desk's on the Premium Gold Desk, and the next night TNU-02 there too (the gold Set 01's own pick). What this pins
down:
- the registry: the two desks LAST, OFF at first, their own collections, order-id salts and key files; the owner's two
  lists, each the other desk's own picks unchanged, at 1 lot each (lots are per account); the six desks on the original
  account as they were (their order, owners, keys);
- each sub-account signs with its OWN key file only (never the environment's keys), and a desk on the original account
  with the original client, as before;
- going live on a sub-account desk: refused while its key file is missing, while it holds the original account's key, or
  while its key reads the original account (user id); a user id Delta does not give is only a warning (STAYS_ON);
- with a strategy listed on a sub-account desk AND on a desk of the original account: one real trade on EACH account
  (one real trade a signal is among the desks of one account), each order on its own account, each account's books
  check, caution and fixes its own, the lot size and the trade history its own;
- gold (XAUTUSD, the hybrid product): each account's own resting stops, safety stop (its own owner) and the watcher
  closing each trade on its own account;
- the caches keyed per account (Delta's 100-order refusals, the product locks, the gap checks), the original account's
  keys exactly as before;
- the page's account controls (close the unmanaged, match) on the account the tab names; the routes take `desk`;
- the Delta P&L tracker (it reads the original account only) leaves the two desks out.

Run:  python backend/tests/premium_live/verify_sub_accounts.py
It reuses verify_premium_live's fake exchange (faked at the HTTP layer: one fake a Delta account here), clock and
helpers - no network, no database.
"""

import asyncio
import os
import sys
import tempfile
import types
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify_premium_live as V  # noqa: E402  (the fake exchange, the clock, the helpers; its main() does not run)

try:
    import fastapi  # noqa: F401
except ImportError:                                   # a stand-in, as verify_books_fix: decorators return the function
    fa = types.ModuleType("fastapi")

    class HTTPException(Exception):
        def __init__(self, status_code=500, detail=None):
            super().__init__(detail)
            self.status_code, self.detail = status_code, detail

    class APIRouter:
        def __init__(self, *a, **k):
            self.routes, self.prefix = [], k.get("prefix", "")

        def _deco(self, method, path, *a, **k):
            def wrap(fn):
                self.routes.append(types.SimpleNamespace(path=self.prefix + path, methods={method}, endpoint=fn))
                return fn
            return wrap

        def get(self, path, *a, **k):
            return self._deco("GET", path)

        def post(self, path, *a, **k):
            return self._deco("POST", path)

        def on_event(self, *a, **k):
            return lambda fn: fn

    fa.APIRouter, fa.HTTPException = APIRouter, HTTPException
    fa.Body = fa.Depends = fa.Query = lambda *a, **k: None
    fa.Response = object
    sys.modules["fastapi"] = fa
    deps = types.ModuleType("app.api.deps")
    deps.get_current_user = lambda: {}
    sys.modules["app.api.deps"] = deps

from fastapi import HTTPException  # noqa: E402
from app.api.routes import premium_paper as R  # noqa: E402

M, DR = V.M, V.DR
check, section, finish = V.check, V.section, V.finish
BTC, GOLD = V.SPECS["BTCUSD"]["id"], V.SPECS["XAUTUSD"]["id"]
WORDS = "REAL MONEY"
ROUTER = M.D                                          # the module's own client: one a Delta account
MAIN_UID, C_UID, G_UID = "50000001", "61000001", "61000002"
DEFAULT_FILES = {a: M.ACCOUNTS[a]["secrets"] for a in M.ACCOUNTS}
KEYS = Path(tempfile.mkdtemp(prefix="psub_"))
SIX = ["gold", "crypto", "premium_gold", "premium_btc", "premium_set01", "premium_gold_set01"]


class AcctDelta(V.FakeDelta):
    """One Delta account: verify_premium_live's fake exchange, its balances naming the account's user id."""

    def __init__(self, uid: str | None):
        super().__init__()
        self.uid = uid

    async def request(self, method, path, body=None, signed=True):
        r = await super().request(method, path, body, signed)
        if method == "GET" and path.split("?")[0] == "/v2/wallet/balances" and self.uid is not None:
            r = [dict(x, user_id=int(self.uid)) for x in r]
        return r


def key_files(crypto: str | None = "DELTA_API_KEY=ck\nDELTA_API_SECRET=cs\n",
              gold: str | None = "DELTA_API_KEY=gk\nDELTA_API_SECRET=gs\n") -> None:
    """The two sub-accounts' key files (None: the file is missing), as the owner's files are written (CRLF too)."""
    for acct, text in (("crypto_sub", crypto), ("gold_sub", gold)):
        f = KEYS / acct
        if text is None:
            f.unlink(missing_ok=True)
        else:
            f.write_bytes(text.replace("\n", "\r\n").encode())
        M.ACCOUNTS[acct]["secrets"] = str(f)


def scene(sub_picks: dict | None = None, sub_live: tuple = ()):
    """A fresh scenario on three fake accounts: the original one (the six desks: gold and bitcoin desks live, as
    verify_premium_live's fresh() leaves them) and the two sub-accounts. `sub_picks`: {desk: (picks)} for the test;
    `sub_live`: the sub-account desks already live (their products' leverage confirmed, as going live leaves it)."""
    db = V.fresh()
    fm, fc, fg = AcctDelta(MAIN_UID), AcctDelta(C_UID), AcctDelta(G_UID)
    fc.oid, fg.oid = 5000, 9000                       # each account's own order ids (Delta's are unique anyway)
    M._CLIENTS.clear()
    M._CLIENTS.update({"": fm, "crypto_sub": fc, "gold_sub": fg})
    M.D = ROUTER
    for k in ("premium_crypto_desk", "premium_gold_desk"):    # fresh() brings back the owner's lists (9 Dec): a scene
        M.DESKS[k] = replace(M.DESKS[k], picks=())          # starts with the two desks empty and lists what it tests
    for k, picks in (sub_picks or {}).items():
        M.DESKS[k] = replace(M.DESKS[k], picks=tuple(picks))
    for k in sub_live:
        getattr(db, M.DESKS[k].state_coll).docs.append(
            {"_id": "state", "mode": "live", "since": V.CLOCK[0] - 3600, "errors_in_row": 0, "pin_fails": [],
             "products": {s: {"leverage": 10} for s in V.SPECS}})
    for a in [a for a in M._BOOKS_ACC if a]:
        del M._BOOKS_ACC[a]
    M._BOOKS.update(at=0.0, out=None, seen={})
    M._OUTSIDE.clear()
    M._SUB_VIEW.clear()
    M._SUB_TASKS.clear()
    db.live_books_fixes = V.Coll("bf")
    return db, fm, fc, fg


def tr(db, desk, tid):
    return next((d for d in getattr(db, M.DESKS[desk].trades_coll).docs if d["_id"] == tid), None)


def size(f, pid):
    return (f.pos.get(pid) or {}).get("size", 0)


async def main():
    M._read_fx = V._fake_fx
    M.STAYS_ON = True                                 # production (1 Dec 2026)
    M.REQUIRE_PIN = False                             # the owner's choice (15 Nov)
    M.ONE_TRADE_A_SIGNAL = V.PROD_ONE                 # production: on
    M.APP_TARGET_PRODUCTS, M.APP_STOP_PRODUCTS = frozenset(), frozenset()   # S1-S6: every leg rests on Delta; S7 gold

    section("S1. The registry: two desks on sub-accounts of their own, last, with the owner's lists; the six as before")
    pc, pg = M.DESKS["premium_crypto_desk"], M.DESKS["premium_gold_desk"]
    check("the two desks come after the six on the original account, in their order; only the two Telegram desks of 1 Jan "
          "2027 (verify_telegram_desks.py) come after them",
          list(M.DESKS) == SIX + ["premium_crypto_desk", "premium_gold_desk", "tg_crypto", "tg_gold"], list(M.DESKS))
    check("their titles are the tabs' names", (pc.title, pg.title) == ("Premium Crypto Desk", "Premium Gold Desk"))
    def same(desk, src, books, part=slice(None)):  # the other desk's own picks, unchanged but for an explicit pick time
        d, s = M.DESKS[desk], M.DESKS[src]
        ps = d.picks[part]
        return ([(p.acct, p.mkt) for p in ps] == books
                and all(replace(p, picked_at=None) == replace(s.pick[(p.acct, p.mkt)], picked_at=None)
                        and p.picked_at == (s.pick[(p.acct, p.mkt)].picked_at or s.picked_at) for p in ps))
    check("the owner's bitcoin list (9 Dec): six of the bitcoin desk's books, its own picks, in the owner's order",
          same("premium_crypto_desk", "crypto", [(a, "BTCUSD") for a in ("DT-01", "TL-03", "DT-05", "SB-04", "PT-04",
                                                                         "TH-04")])
          and pc.products == ["BTCUSD"], [(p.acct, p.mkt) for p in pc.picks])
    check("the owner's gold list (9 Dec): eleven of the gold desk's books (five its Strategy Factory tab's), its own "
          "picks, in the owner's order; then TNU-02 (9 Dec, night), the gold Set 01's own pick - twelve",
          len(pg.picks) == 12
          and same("premium_gold_desk", "gold", [("SF0451", "XAUTUSD"), ("RU-02", "XAUTUSD"), ("SF0419", "XAUTUSD"),
                                                 ("CP-27", "XAUUSD"), ("RU-06", "XAUTUSD"), ("CP-22", "XAUUSD"),
                                                 ("SF0352", "XAUTUSD"), ("SF0228", "XAUTUSD"), ("SF0466", "XAUTUSD"),
                                                 ("YT-18", "XAUUSD"), ("DT-01", "XAUTUSD")], slice(0, 11))
          and same("premium_gold_desk", "premium_gold_set01", [("TNU-02", "XAUTUSD")], slice(11, None))
          and ("TNU-02", "XAUTUSD") not in M.DESKS["gold"].pick
          and pg.products == ["XAUTUSD"] and [p.acct for p in pg.picks if p.src == M.GOLD_SF]
          == ["SF0451", "SF0419", "SF0352", "SF0228", "SF0466"], [(p.acct, p.mkt) for p in pg.picks])
    LISTS = {"premium_crypto_desk": pc.picks, "premium_gold_desk": pg.picks}    # the scenes start empty (scene())
    check("each on its own sub-account; the six on the original one",
          (pc.account, pg.account) == ("crypto_sub", "gold_sub") and all(M.DESKS[k].account == "" for k in SIX))
    check("their own collections, order-id salts, follow every signal, a bitcoin and a gold desk's limits",
          (pc.state_coll, pc.trades_coll, pg.state_coll, pg.trades_coll)
          == ("live_pcdesk_state", "live_pcdesk_trades", "live_pgdesk_state", "live_pgdesk_trades")
          and (pc.cid_salt, pg.cid_salt) == ("pcdesk|", "pgdesk|") and pc.follow_all and pg.follow_all
          and (pc.max_lag_s, pg.max_lag_s) == (M.CRYPTO_MAX_LAG_S, M.GOLD_MAX_LAG_S) and pc.history_from is None)
    check("their key files: /app/backend/.delta_crypto_sub_secrets and .delta_gold_sub_secrets",
          DEFAULT_FILES == {"crypto_sub": "/app/backend/.delta_crypto_sub_secrets",
                            "gold_sub": "/app/backend/.delta_gold_sub_secrets"}, DEFAULT_FILES)
    check("the accounts, the original first; each account's first desk",
          M._accounts() == ["", "crypto_sub", "gold_sub"]
          and [M._lead(a) for a in M._accounts()] == ["gold", "premium_crypto_desk", "premium_gold_desk"])
    check("the original account's safety-stop owners as before: gold desk XAUTUSD, bitcoin desk BTCUSD",
          (M._owner("XAUTUSD"), M._owner("BTCUSD")) == ("gold", "crypto"))
    with M._use("premium_gold_desk"):
        peers_g = [d.key for d in M._peers()]
    check("the original account's desks: the six, and only they; a sub-account's: its own desk, and since 1 Jan 2027 the "
          "Telegram desk of its market after it",
          [d.key for d in M._peers()] == SIX and peers_g == ["premium_gold_desk", "tg_gold"], peers_g)
    check("the module's client is one a Delta account; the original account's is the original client (no key file)",
          isinstance(ROUTER, M._AccountClient) and M._client("") is not None
          and getattr(M._client(""), "_secrets_file", "x") is None)

    section("S2. A sub-account signs with its own key file only, never the environment's keys")
    key_files()
    os.environ["DELTA_API_KEY"], os.environ["DELTA_API_SECRET"] = "env-k", "env-s"
    s_main, s_c = DR.secrets(), DR.secrets(M.ACCOUNTS["crypto_sub"]["secrets"])
    os.environ.pop("DELTA_API_KEY")
    os.environ.pop("DELTA_API_SECRET")
    check("the original account: the environment's keys first, as before", s_main.get("DELTA_API_KEY") == "env-k")
    check("the crypto sub-account: its file's key (CRLF read), not the environment's",
          s_c.get("DELTA_API_KEY") == "ck" and s_c.get("DELTA_API_SECRET") == "cs", sorted(s_c))
    missing = KEYS / "nope"
    check("configured() reads the file it is given", DR.configured(M.ACCOUNTS["gold_sub"]["secrets"])
          and not DR.configured(missing) and DR.configured())
    try:
        await DR.Delta(secrets_file=missing).request("GET", "/v2/positions/margined")
        refused = None
    except DR.DeltaError as exc:
        refused = str(exc)
    check("a client whose key file is missing refuses every signed call before sending it",
          refused is not None and "not configured" in refused, refused)
    real = M.ACCOUNTS["crypto_sub"]["secrets"]
    M._CLIENTS.pop("crypto_sub", None)
    c = M._client("crypto_sub")
    check("each sub-account's own client, built on its own key file", c._secrets_file == real and c is not M._client(""))

    section("S3. Fresh: the two desks are OFF, empty; their tabs say whose keys and which account")
    key_files(crypto=None, gold=None)
    db, fm, fc, fg = scene()
    r = await V.cyc(db)
    sc, sg_ = await M.status("premium_crypto_desk"), await M.status("premium_gold_desk")
    check("the loop runs them OFF, doing nothing", r["premium_crypto_desk"]["mode"] == "off"
          and r["premium_gold_desk"]["mode"] == "off" and not r["premium_crypto_desk"]["entered"], r["premium_crypto_desk"])
    check("their status: OFF, no strategies, no trades, their own desk and title",
          sc["mode"] == "off" and sc["picks"] == [] and sc["open"] == [] and sc["recent"] == []
          and sc["desk"] == "premium_crypto_desk" and sc["title"] == "Premium Crypto Desk" and sg_["mode"] == "off")
    check("no key file yet: keys not set, and the sub-account block says so (never a key)",
          sc["keys"] is False and sc["subaccount"] == {"account": "crypto_sub", "title": M.ACCOUNTS["crypto_sub"]["title"],
                                                        "keys": False}, sc.get("subaccount"))
    sm = await M.status("crypto")
    check("a desk on the original account: no sub-account block, its keys as before",
          "subaccount" not in sm and sm["keys"] is True)
    r = await M.set_mode("live", confirm=WORDS, desk="premium_gold_desk")
    check("ON refused without its key file, naming the file; it stays OFF",
          not r["ok"] and "key file" in r["why"] and str(KEYS / "gold_sub") in r["why"]
          and (await M.status("premium_gold_desk"))["mode"] == "off", r)
    check("nothing was sent to any account", not fm.orders and not fc.calls and not fg.calls, (fc.calls, fg.calls))

    section("S3b. The owner's lists (9 Dec) on the two desks: listed, OFF, each strategy at 1 lot (lots per account)")
    db, fm, fc, fg = scene(LISTS)
    r1 = await M.set_pick("DT-05|BTCUSD", contracts=7, confirm=WORDS, desk="crypto")
    r2 = await M.set_pick("SF0451|XAUTUSD", contracts=70, confirm=WORDS, desk="gold")
    tid = V.paper(db, "DT-05", "BTCUSD", 1, 69000.0, 68650.0, None)
    await V.cyc(db)
    sc, sg_ = await M.status("premium_crypto_desk"), await M.status("premium_gold_desk")
    cfg = {f'{p["acct"]}|{p["mkt"]}': p["cfg"] for p in sc["picks"] + sg_["picks"]}
    check("their status lists the six and the twelve, in the owner's order, both desks OFF",
          [p["acct"] for p in sc["picks"]] == [p.acct for p in LISTS["premium_crypto_desk"]]
          and [p["acct"] for p in sg_["picks"]] == [p.acct for p in LISTS["premium_gold_desk"]]
          and sc["mode"] == sg_["mode"] == "off", (sc["mode"], sg_["mode"]))
    check("the original account's lots (DT-05 7 on the bitcoin desk, SF0451 70 on the gold desk) do not carry over: "
          "all eighteen at 1 lot and ON on the two desks; the shared-lot write stays among the six",
          r1["ok"] and r2["ok"] and len(cfg) == 18 and all(c["contracts"] == 1 and c["on"] for c in cfg.values())
          and all(a["desk"] in SIX for a in r1.get("also", []) + r2.get("also", [])), (r1, r2, cfg))
    check("a DT-05 signal while they are OFF: the bitcoin desk takes it on the original account, nothing reaches "
          "either sub-account", (tr(db, "crypto", tid) or {}).get("status") == "open"
          and tr(db, "premium_crypto_desk", tid) is None and not fc.orders and not fg.orders and not fc.pos
          and not fg.pos, ((tr(db, "crypto", tid) or {}).get("status"), fc.orders, fg.orders))

    section("S4. Going live: the sub-account's own key, never the original account's")
    key_files(crypto="DELTA_API_KEY=k\nDELTA_API_SECRET=s\n")        # verify_premium_live's original-account key
    db, fm, fc, fg = scene()
    r = await M.set_mode("live", confirm=WORDS, desk="premium_crypto_desk")
    sent = (list(fc.calls), list(fm.orders))
    check("the original account's key in the crypto file: refused, it stays OFF, nothing read or sent",
          not r["ok"] and "holds the key of the account the other desks trade" in r["why"] and sent == ([], [])
          and (await M.status("premium_crypto_desk"))["mode"] == "off", (r, sent))
    key_files()
    fc.uid = MAIN_UID
    r = await M.set_mode("live", confirm=WORDS, desk="premium_crypto_desk")
    check("its own key file, but the key reads the original account's user id: refused, OFF",
          not r["ok"] and MAIN_UID in r["why"] and (await M.status("premium_crypto_desk"))["mode"] == "off", r)
    fc.uid = C_UID
    n_main = len(fm.calls)
    r = await M.set_mode("live", confirm=WORDS, desk="premium_crypto_desk")
    st = await M.status("premium_crypto_desk")
    check("its own key, its own account: ON", r["ok"] and r["mode"] == "live" and st["mode"] == "live", r)
    check("the switch-on read the sub-account (wallet, positions) and only the original account's user id",
          ("GET", "/v2/positions/margined") in fc.calls and ("GET", "/v2/wallet/balances") in fc.calls
          and fm.calls[n_main:] == [("GET", "/v2/wallet/balances")] and not fm.orders, fm.calls[n_main:])
    check("its wallet is the sub-account's", (r.get("wallet") or {}).get("balance") == fc.balance, r.get("wallet"))
    check("the six desks' switches did not move", V.st_of(db, "crypto")["mode"] == "live"
          and V.st_of(db, "premium_btc").get("mode") in (None, "off"))
    fg.fail["wallet"] = "ambiguous"
    r = await M.set_mode("live", confirm=WORDS, desk="premium_gold_desk")
    check("Delta does not name the account (no answer): ON anyway, with the warning (STAYS_ON)",
          r["ok"] and r["mode"] == "live" and any("could not be checked" in w for w in r.get("warnings") or []), r)
    fg.fail.pop("wallet")
    await M.set_mode("off", desk="premium_gold_desk")
    await asyncio.sleep(0)
    M._SUB_VIEW.clear()
    st = await M.status("premium_crypto_desk")
    sv = st.get("subaccount") or {}
    check("its tab's sub-account block: keys set, the account's user id (its last four digits only), its wallet and "
          "what it holds (none)", sv.get("keys") is True and sv.get("uid") == ["…" + C_UID[-4:]] and (sv.get("wallet") or {}).get("balance") == fc.balance
          and sv.get("positions") == [] and sv.get("error") is None, sv)

    section("S5. One strategy on both accounts: one real trade on EACH account, each order on its own")
    th05 = M.DESKS["crypto"].pick[("TH-05", "BTCUSD")]
    db, fm, fc, fg = scene({"premium_crypto_desk": (th05,)}, sub_live=("premium_crypto_desk",))
    tid = V.paper(db, "TH-05", "BTCUSD", 1, 69000.0, 68650.0, None)
    await V.cyc(db)
    tm, ts = tr(db, "crypto", tid), tr(db, "premium_crypto_desk", tid)
    check("the bitcoin desk took its trade (the original account) and the Premium Crypto Desk its own (the sub-account)",
          tm and tm["status"] == "open" and ts and ts["status"] == "open" and ts["mode"] == "live",
          (tm and tm["status"], ts and (ts["status"], ts.get("reason"))))
    check("each account holds its own desk's contracts, nothing of the other's",
          size(fm, BTC) == tm["contracts"] and size(fc, BTC) == ts["contracts"] == 1 and not fg.pos,
          (size(fm, BTC), size(fc, BTC), fg.pos))
    with M._use("premium_crypto_desk"):
        cid_s = M._cid(tid)
    with M._use("crypto"):
        cid_m = M._cid(tid)
    check("the sub-account's order carries its own salted id; the original account's is as before",
          [o.get("client_order_id") for o in fc.orders] == [cid_s] and cid_m in [o.get("client_order_id") for o in fm.orders]
          and cid_s != cid_m, ([o.get("client_order_id") for o in fc.orders], cid_m))
    check("each trade's stop rests on its own account", ts["legs"].get("stop_id") in fc.stops
          and tm["legs"].get("stop_id") in fm.stops and ts["legs"].get("stop_id") not in fm.stops)
    with M._use("premium_crypto_desk"):
        net_s = await M._expected_net(db)
    net_m = await M._expected_net(db)
    check("each account's expected net counts its own desks' trades only",
          net_m.get("BTCUSD") == tm["contracts"] and net_s == {"BTCUSD": 1}, (net_m, net_s))
    for _ in range(3):
        V.advance(20)
        await V.cyc(db)
    bm, bs = await M.books_report(), await M.books_report(desk="premium_crypto_desk")
    check("both books checks match: no caution on either account; each its own positions",
          bm["ok"] is True and not bm["rows"] and bs["ok"] is True and not bs["rows"]
          and bs["account"] == {"BTCUSD": {"size": 1, "entry": bs["account"]["BTCUSD"]["entry"]}}
          and bm["account"]["BTCUSD"]["size"] == tm["contracts"], (bm, bs))
    s_sub, s_main = await M.status("premium_crypto_desk"), await M.status("crypto")
    check("the six desks' page figures are their own: the bitcoin desk's history and strategy-level books never name "
          "the sub-account desk",
          "premium_crypto_desk" not in ((s_main.get("history") or {}).get("desks") or [])
          and "premium_crypto_desk" not in ((s_main.get("strategy_level") or {}).get("books") or [])
          and s_main["totals"]["live"]["trades"] == 0 and len(s_main["open"]) == 1)
    check("the sub-account desk's page: its own trade, no other account's history",
          s_sub["history"] is None and [t["id"] for t in s_sub["open"]] == [tid]
          and (s_sub.get("strategy_level") or {}).get("books") == [], s_sub.get("history"))
    held = await M.days("crypto", "TH-05|BTCUSD")
    check("a strategy's trades list (View all details) on the bitcoin desk: the original account's desks only",
          "premium_crypto_desk" not in held.get("books", []), held.get("books"))
    V.close_paper(db, tid, "exit_signal", 69100.0)
    V.advance(20)
    await V.cyc(db)
    tm, ts = tr(db, "crypto", tid), tr(db, "premium_crypto_desk", tid)
    check("the paper exit closes each trade on its own account: both flat",
          tm["status"] == "closed" and ts["status"] == "closed" and not size(fm, BTC) and not size(fc, BTC),
          (tm["status"], ts["status"], fm.pos, fc.pos))

    section("S6. The lot size, the switch and one trade a signal stay on one account")
    r = await M.set_pick("TH-05|BTCUSD", contracts=3, confirm=WORDS, desk="premium_crypto_desk")
    lots = lambda k: M._cfg(V.st_of(db, k) if k in SIX else getattr(db, M.DESKS[k].state_coll).docs[0],  # noqa: E731
                            M.DESKS[k].pick[("TH-05", "BTCUSD")])["contracts"]
    check("3 lots on the Premium Crypto Desk: written there only (no other desk changed)",
          r["ok"] and r.get("also", []) == [] and lots("premium_crypto_desk") == 3 and lots("crypto") == 1, r)
    r = await M.set_pick("TH-05|BTCUSD", contracts=2, confirm=WORDS, desk="crypto")
    check("2 lots on the bitcoin desk: written on the Premium 7 book too (same account), never on the sub-account's",
          r["ok"] and [a["desk"] for a in r.get("also", [])] == ["premium_btc"] and lots("premium_crypto_desk") == 3
          and lots("premium_btc") == 2, r)
    check("the shared-lot sets: the original account's as before; none on a sub-account with one desk",
          "TH-05|BTCUSD" in M._shared_lot_keys("") and "premium_crypto_desk" not in M._shared_lot_keys("")["TH-05|BTCUSD"]
          and M._shared_lot_keys("crypto_sub") == {}, M._shared_lot_keys("crypto_sub"))
    r = await M.sync_shared_lots(db)
    check("the lots sync never reaches across accounts", lots("premium_crypto_desk") == 3 and lots("crypto") == 2, r)
    db.premium_meta.docs[:] = [d for d in db.premium_meta.docs if d["_id"] != M.LOTS_SYNC_ID]
    await M.set_pick("TH-05|BTCUSD", on=False, desk="crypto")
    tid2 = V.paper(db, "TH-05", "BTCUSD", 1, 69000.0, 68650.0, None, ago=5)
    V.advance(20)
    await V.cyc(db)
    check("TH-05 switched OFF on the bitcoin desk: the sub-account desk still takes its own signal, at its 3 lots",
          (tr(db, "crypto", tid2) or {}).get("status") in (None, "skipped")
          and (tr(db, "premium_crypto_desk", tid2) or {}).get("status") == "open"
          and tr(db, "premium_crypto_desk", tid2)["contracts"] == 3 and size(fc, BTC) == 3 and not size(fm, BTC),
          ((tr(db, "crypto", tid2) or {}).get("status"), (tr(db, "premium_crypto_desk", tid2) or {}).get("status"),
           fc.pos, fm.pos))

    section("S7. Gold, the hybrid product: each account's stops, safety stop and watcher its own")
    M.APP_TARGET_PRODUCTS, M.APP_STOP_PRODUCTS = V.PROD_APP_TARGET, V.PROD_APP_STOP
    yt = M.DESKS["gold"].pick[("YT-14", "XAUUSD")]
    db, fm, fc, fg = scene({"premium_gold_desk": (yt,)}, sub_live=("premium_gold_desk",))
    g = V.paper(db, "YT-14", "XAUUSD", 1, 3885.0, 3878.0, 3899.0)
    await V.cyc(db)
    tm, ts = tr(db, "gold", g), tr(db, "premium_gold_desk", g)
    check("the gold desk's copy on the original account, the Premium Gold Desk's on the gold sub-account",
          tm and tm["status"] == "open" and ts and ts["status"] == "open" and size(fm, GOLD) == tm["contracts"]
          and size(fg, GOLD) == ts["contracts"] and not fc.pos, (tm and tm.get("status"), ts and ts.get("status")))
    check("each copy's stop rests on its own account, its target watched here (as on the gold desk)",
          ts["legs"].get("stop_id") in fg.stops and tm["legs"].get("stop_id") in fm.stops
          and not ts["legs"].get("target_id") and ts["legs"].get("target_app"), ts["legs"])
    sg_state = getattr(db, "live_pgdesk_state").docs[0]
    check("each account's ONE safety stop, for its own net: the gold desk's on the original account, the Premium Gold "
          "Desk's (its owner there) on the sub-account",
          fm.safety_orders and fm.safety_orders[-1]["size"] == tm["contracts"] and fg.safety_orders
          and fg.safety_orders[-1]["size"] == ts["contracts"] and (sg_state.get("safety") or {}).get("XAUTUSD", {}).get("id")
          and (V.st_of(db, "gold").get("safety") or {}).get("XAUTUSD", {}).get("id"),
          (fm.safety_orders, fg.safety_orders))
    with M._use("premium_gold_desk"):
        own_g = M._owner("XAUTUSD")
        rows_g = [k for k, _t in await M._hybrid_rows(db, "XAUTUSD")]
    check("the sub-account's hybrid rows and owner are its own desk's", own_g == "premium_gold_desk"
          and rows_g == ["premium_gold_desk"] and [k for k, _t in await M._hybrid_rows(db, "XAUTUSD")] == ["gold"])
    for f in (fm, fg):
        f.set_price("XAUTUSD", 3899.5)
    M._LIVEQ.clear()
    M._WATCH_ROWS["at"] = 0.0
    n = await M._watch_once()
    tm, ts = tr(db, "gold", g), tr(db, "premium_gold_desk", g)
    check("the watcher: both targets reached, each trade closed on its own account",
          n == 2 and tm["status"] == "closed" and ts["status"] == "closed" and not size(fm, GOLD) and not size(fg, GOLD),
          (n, tm["status"], ts["status"], fm.pos, fg.pos))

    section("S7b. TNU-02 (9 Dec, night): the Premium Gold Desk's twelfth strategy trades real money on its sub-account")
    db, fm, fc, fg = scene({"premium_gold_desk": LISTS["premium_gold_desk"]}, sub_live=("premium_gold_desk",))
    t2 = V.paper(db, "TNU-02", "XAUTUSD", 1, 3885.0, 3878.0, 3899.0)
    await V.cyc(db)
    ts = tr(db, "premium_gold_desk", t2)
    sg_ = await M.status("premium_gold_desk")
    cfg_t = next((p["cfg"] for p in sg_["picks"] if (p["acct"], p["mkt"]) == ("TNU-02", "XAUTUSD")), None)
    check("listed at one lot and ON (the default) on the live desk", sg_["mode"] == "live"
          and cfg_t is not None and cfg_t["contracts"] == 1 and cfg_t["on"], (sg_["mode"], cfg_t))
    check("its signal: a real trade on the gold sub-account; the original account, where only the gold Set 01 (OFF "
          "here) lists it, takes nothing", ts and ts["status"] == "open" and ts["contracts"] >= 1
          and size(fg, GOLD) == ts["contracts"] and not size(fm, GOLD) and tr(db, "premium_gold_set01", t2) is None
          and tr(db, "gold", t2) is None, (ts and ts.get("status"), fg.pos, fm.pos))

    section("S8. The caches keyed per account; the original account's keys exactly as before")
    with M._use("premium_gold_desk"):
        M._FULL[M._ak("XAUTUSD")] = M._now()
        full_sub = M._venue_full("XAUTUSD")
        lk_sub = M._plock("XAUTUSD")
        ak_sub = M._ak("XAUTUSD")
    full_main = M._venue_full("XAUTUSD")
    check("Delta's 100-order refusal on the sub-account: its signals wait there; the original account's don't",
          full_sub and not full_main and ak_sub == "gold_sub:XAUTUSD" and "XAUTUSD" not in M._FULL, dict(M._FULL))
    check("a product lock a account: the original account's under the product's own key, as before",
          M._plock("XAUTUSD") is M._PLOCKS["XAUTUSD"] and lk_sub is not M._plock("XAUTUSD"))
    check("the books caches: the original account's is the one it always was", M._books_c() is M._BOOKS)
    M._FULL.clear()

    section("S9. The page's account controls act on the account its tab names")
    db, fm, fc, fg = scene({"premium_crypto_desk": (th05,)}, sub_live=("premium_crypto_desk",))
    fc.pos[BTC] = {"size": 2, "entry": 69000.0}           # 2 BTCUSD on the sub-account that no trade owns
    await M.books_report(desk="premium_crypto_desk")
    V.advance(31)
    M._books_c()["at"] = 0.0
    with M._use("premium_crypto_desk"):
        M._books_c()["at"] = 0.0
    bs, bm = await M.books_report(desk="premium_crypto_desk"), await M.books_report()
    row = next((x for x in bs["rows"] if x["product"] == "BTCUSD"), None)
    check("the sub-account's caution: BTCUSD +2 that no trade owns; the original account's: nothing",
          row and row["unmanaged"] == 2 and row["show"] and bm["ok"] is True and not bm["rows"], (row, bm["rows"]))
    r = await M.close_unmanaged("BTCUSD", 2, WORDS)
    check("without the tab's desk the close is the original account's: nothing to close there, nothing sent",
          not r["ok"] and not fm.orders and not fc.orders, r)
    r = await R.live_books_close({"product": "BTCUSD", "size": 2, "confirm": WORDS, "desk": "premium_crypto_desk"},
                                 _user={})
    check("from the Premium Crypto Desk's tab: ONE reduce-only sell of 2 on the sub-account; the original untouched",
          r["ok"] and [(o["side"], o["size"], o.get("reduce_only")) for o in fc.orders] == [("sell", 2, True)]
          and not fm.orders and not size(fc, BTC), (r, fc.orders))
    check("its fix is listed on that tab, never on the six desks' caution",
          [x["kind"] for x in (r.get("books") or {}).get("fixes", [])] == ["closed_on_delta"]
          and (r["books"]["fixes"][0].get("subaccount") == "crypto_sub")
          and (await M.books_report())["fixes"] == [], r.get("books"))
    rr = await R.live_books(desk="premium_crypto_desk", _user={})
    check("GET /live/books?desk=: that account's report", rr["fixes"] and rr["fixes"][0]["kind"] == "closed_on_delta")
    try:
        await R.live_books(desk="nodesk", _user={})
        code = None
    except HTTPException as exc:
        code = exc.status_code
    check("an unknown desk is 404", code == 404, code)
    r = await M.match_account("BTCUSD", "buy", 1, WORDS, desk="premium_crypto_desk")
    check("a match on a matched account is refused, nothing sent", not r["ok"] and "already matches" in r["why"]
          and len(fc.orders) == 1, r)

    section("S10. The Delta P&L tracker reads the original account only: the two desks are left out")
    try:
        from app.services.delta_tracker import core as T
        ks = list(T.desks())
    except Exception as exc:  # noqa: BLE001
        ks = [f"error: {exc}"]
    check("the tracker's desks: the six", ks == SIX, ks)

    finish()


if __name__ == "__main__":
    asyncio.run(main())
