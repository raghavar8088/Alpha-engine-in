"""The Premium Strategies page's ready-made files (fast_board): what they hold, what a run reads again, and a read in the middle of the desk's own writing."""
import copy
import gzip
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "fast_board"))
import board  # noqa: E402
import factors  # noqa: E402
import pack  # noqa: E402


class Rows(list):
    def batch_size(self, _n):
        return self

    def sort(self, *_a):
        return self


class Table:
    def __init__(self, rows, log):
        self.rows, self.log = rows, log

    def find(self, q, fields):
        ids = q.get("acct", {}).get("$in") if q else None
        if "r_net" in fields:                       # the one-lot tabs' own reading (test_one_lot.py)
            return Rows([])
        if q and "$regex" in q.get("acct", {}):     # the versions' accounts (factors.py)
            return Rows([])
        self.log.append(sorted(ids) if ids is not None else "all")
        drop = {k for k, v in fields.items() if v == 0}
        return Rows({k: v for k, v in copy.deepcopy(r).items() if k not in drop or k == "_id"} for r in self.rows if ids is None or r["acct"] in ids)

    def find_one(self, _q):
        return copy.deepcopy(self.rows[0]) if self.rows else None


class Desk:
    """Three accounts: A on NIFTY options (index records switched to the option), B on Bitcoin and gold, C without a trade."""

    def __init__(self):
        self.log = []
        t = lambda acct, mkt, date, pnl, **k: {"acct": acct, "mkt": mkt, "date": date, "pnl": pnl, "open": False, "sealed": True, **k}  # noqa: E731
        self.trades = [t("A", "NIFTY", "2026-12-28", 999.0), t("A", "NIFTY_IXO", "2026-12-28", 100.12345), t("A", "NIFTY_IXO", "2026-12-28", -40.0),
                       t("A", "NIFTY_IXO", "2026-12-29", 0.00001), t("A", "NIFTY_IXO", "2026-12-29", 5.0, open=True), t("A", "NIFTY_IXO", "2026-12-29", 7.0, skip="size"),
                       t("B", "BTC", "2026-12-28", 50.0), t("B", "XAU", "2026-12-28", -20.0)]
        acct = lambda i, closed, realised: {"_id": i, "name": i, "source": "s", "capital": 1000000, "equity": 1000000 + realised, "closed": closed, "realised": realised,  # noqa: E731
                                            "unrealised": 0.0, "curve": [1], "positions": [1], "by_market": [1], "variants": [1]}
        self.accounts = [acct("A", 3, 60.12346), acct("B", 2, 30.0), acct("C", 0, 0.0)]
        book = lambda mkt, seg, pnl: {"mkt": mkt, "segment": seg, "market": mkt, "pnl": pnl, "unrealised": 0.0, "state": "waiting"}  # noqa: E731
        self.status = {"_id": "status", "as_option": ["NIFTY"], "segments": {"in_options": {"pnl": 1}, "crypto": {"pnl": 2}, "gold": {"pnl": 3}},
                       "books": {"A": [book("NIFTY", "in_options", 60.12346)], "B": [book("BTC", "crypto", 50.0), book("XAU", "gold", -20.0)], "C": [book("NIFTY", "in_options", 0.0)]}}

    premium_accounts = property(lambda s: Table(s.accounts, []))
    premium_trades = property(lambda s: Table(s.trades, s.log))
    premium_meta = property(lambda s: Table([s.status], []))

    def close(self, pnl, days_only=False):
        self.trades.append({"acct": "B", "mkt": "BTC", "date": "2026-12-29", "pnl": pnl, "open": False, "sealed": True})
        if not days_only:
            self.book(pnl)

    def book(self, pnl):
        self.accounts[1]["closed"] += 1
        self.accounts[1]["realised"] += pnl
        self.status["books"]["B"][0]["pnl"] += pnl


def read(folder, name):
    with gzip.open(os.path.join(folder, f"{name}.bin"), "rt", encoding="utf-8") as f:
        return json.load(f)


def days(p, acct, mkt):
    k = p["bookK"].index("mkt") + 1
    n = next(i for i, b in enumerate(p["books"]) if b[0] == acct and b[k] == mkt)
    f = p["days"][n]
    return [(p["dates"][f[i]], *f[i + 1: i + 8]) for i in range(0, len(f), 8)]


def go(d, out, **k):
    d.log.clear()
    return board.run(d, str(out), now=lambda: 1000.0, wait=k.pop("wait", lambda _s: None), **k)


def test_what_a_file_holds(tmp_path):
    go(Desk(), tmp_path)
    p = read(tmp_path, "o_t990")
    assert p["at"] == 1000 and p["tab"] == "indian" and [r[p["accK"].index("id")] for r in p["acc"]] == ["A", "C"]
    assert not {"curve", "positions", "by_market", "variants"} & set(p["accK"])
    # the option records under the strategy's own market; the index records, the open and the skipped ones are not counted; a tiny gain stays a gain
    assert days(p, "A", "NIFTY") == [("2026-12-28", 60.1235, 2, 1, 1, 100.1235, 40, 0), ("2026-12-29", 0.0001, 1, 1, 0, 0.0001, 0, 0)]
    assert days(p, "C", "NIFTY") == [] and list(p["status"]["segments"]) == ["in_options"]
    # an account on two tabs comes with both its books on each of them
    assert days(read(tmp_path, "o_t991"), "B", "XAU") == [("2026-12-28", -20, 1, 0, 1, 0, 20, 0)] == days(read(tmp_path, "o_t992"), "B", "XAU")
    assert read(tmp_path, "o_t993")["acc"] == []
    assert not [f for f in os.listdir(tmp_path) if f.endswith(".tmp")]


def test_the_parts_that_pages_of_their_own_read(tmp_path):
    d = Desk()
    d.status["stock_calls"] = {"data": {"gz": "H4sI"}, "checked": "2026-12-31", "problem": None}
    go(d, tmp_path)
    assert read(tmp_path, "o_t994") == {"v": 1, "at": 1000, "part": d.status["stock_calls"]}
    assert read(tmp_path, "o_t995") == {"v": 1, "at": 1000, "part": None}            # the desk has none yet
    assert "stock_calls" not in read(tmp_path, "o_t990")["status"] and set(board.PART) == set(pack.OTHER_MODULES)


def test_only_changed_accounts_are_read_again(tmp_path):
    d = Desk()
    go(d, tmp_path)
    assert d.log == ["all"]
    go(d, tmp_path)
    assert d.log == []
    d.close(12.5)
    go(d, tmp_path)
    assert d.log == [["B"]] and days(read(tmp_path, "o_t991"), "B", "BTC")[-1] == ("2026-12-29", 12.5, 1, 1, 0, 12.5, 0, 0)
    d.trades[-1]["sealed"] = False                  # a provisional day is read until it is sealed, though no figure changes
    go(d, tmp_path, full=True)
    assert days(read(tmp_path, "o_t991"), "B", "BTC")[-1][-1] == 1
    d.trades[-1]["sealed"] = True
    go(d, tmp_path)
    assert d.log == [["B"]] and days(read(tmp_path, "o_t991"), "B", "BTC")[-1][-1] == 0


def test_an_index_market_switched_to_options_is_read_whole(tmp_path):
    d = Desk()
    go(d, tmp_path)
    d.status["as_option"] = []
    d.accounts[0].update(closed=1, realised=999.0)
    d.status["books"]["A"][0]["pnl"] = 999.0
    go(d, tmp_path)
    assert d.log == ["all"] and days(read(tmp_path, "o_t990"), "A", "NIFTY") == [("2026-12-28", 999, 1, 1, 0, 999, 0, 0)]


def test_a_read_while_the_desk_writes_is_done_again(tmp_path):
    d = Desk()
    go(d, tmp_path)
    d.trades.append({"acct": "B", "mkt": "BTC", "date": "2026-12-29", "pnl": 300.0, "open": False, "sealed": True})
    d.accounts[1]["closed"] += 1                    # the account is written, its book's profit comes a moment later
    d.accounts[1]["realised"] += 300.0
    waits = []

    def wait(s):
        waits.append(s)
        d.status["books"]["B"][0]["pnl"] = 350.0

    line = go(d, tmp_path, wait=wait)
    p = read(tmp_path, "o_t991")
    assert len(waits) == 1 and "do not add up 0" in line and sum(x[1] for x in days(p, "B", "BTC")) == 350


def test_what_really_does_not_add_up_is_written_and_counted(tmp_path):
    d = Desk()
    d.status["books"]["B"][0]["pnl"] = 5000.0
    waits = []
    assert "do not add up 1" in go(d, tmp_path, wait=waits.append)
    assert sum(x[1] for x in days(read(tmp_path, "o_t991"), "B", "BTC")) == 50 and waits == [board.PAUSE] * board.TRIES
    waits.clear()                                   # it is known now: read again at every run, never waited for again
    assert "do not add up 1" in go(d, tmp_path, wait=waits.append) and waits == [] and d.log == [["B"]]
    d.status["books"]["B"][0]["pnl"] = 50.0         # put right by the desk: at once as it should be
    assert "do not add up 0" in go(d, tmp_path, wait=waits.append) and waits == []


def test_a_long_pass_of_the_desk_is_waited_for(tmp_path):
    """Trades first, the figures 35 seconds later: the file holds both of the same moment."""
    d = Desk()
    go(d, tmp_path)
    d.trades.append({"acct": "B", "mkt": "BTC", "date": "2026-12-29", "pnl": 300.0, "open": False, "sealed": False})
    d.accounts[1]["closed"] += 1
    d.accounts[1]["realised"] += 300.0
    waits = []

    def wait(s):
        waits.append(s)
        if sum(waits) == 35:
            d.status["books"]["B"][0]["pnl"] = 350.0

    assert "do not add up 0" in go(d, tmp_path, wait=wait) and sum(waits) == 35
    p = read(tmp_path, "o_t991")
    k = p["bookK"].index("pnl") + 1
    assert sum(x[1] for x in days(p, "B", "BTC")) == 350 == next(b[k] for b in p["books"] if b[0] == "B" and b[p["bookK"].index("mkt") + 1] == "BTC")


def test_days_stay_with_the_figures_they_belong_to(tmp_path):
    """A pass of four minutes: its trades are there at once, the figures at its end. Until then the days of the figures shown, without waiting."""
    d = Desk()
    d.trades.append({"acct": "B", "mkt": "BTC", "date": "2026-12-29", "pnl": 10.0, "open": False, "sealed": False})
    d.accounts[1]["closed"] += 1
    d.accounts[1]["realised"] += 10.0
    d.status["books"]["B"][0]["pnl"] += 10.0
    waits = []
    assert "do not add up 0" in go(d, tmp_path, wait=waits.append)
    was = days(read(tmp_path, "o_t991"), "B", "BTC")
    d.trades.append({"acct": "B", "mkt": "BTC", "date": "2026-12-29", "pnl": 300.0, "open": False, "sealed": False})
    for full in (False, True, False):
        assert "do not add up 0" in go(d, tmp_path, wait=waits.append, full=full) and waits == []
        assert days(read(tmp_path, "o_t991"), "B", "BTC") == was
    d.accounts[1]["closed"] += 1
    d.accounts[1]["realised"] += 300.0
    d.status["books"]["B"][0]["pnl"] += 300.0
    assert "do not add up 0" in go(d, tmp_path, wait=waits.append) and waits == []
    assert days(read(tmp_path, "o_t991"), "B", "BTC")[-1][:3] == ("2026-12-29", 310, 2)


def test_empty_records_leave_the_last_files(tmp_path):
    d = Desk()
    go(d, tmp_path)
    was = (tmp_path / "o_t990.bin").read_bytes()
    d.accounts = []
    with pytest.raises(SystemExit):
        go(d, tmp_path)
    assert (tmp_path / "o_t990.bin").read_bytes() == was


def test_a_broken_memory_is_a_full_read(tmp_path):
    d = Desk()
    (tmp_path / board.MEMORY).write_bytes(b"not a file of mine")
    go(d, tmp_path)
    assert d.log == ["all"]


def test_names_the_app_hands_out():
    import re
    ok = re.compile(r"(?:status|[ov]_(?:now|hist|t[0-9]{1,3}))\.bin")      # backend/app/api/routes/premium_paper.py _VERSIONS_FILE
    names = [*board.NAME.values(), *board.PART.values()]
    assert all(ok.fullmatch(f"{n}.bin") for n in names) and len(set(names)) == len(names) and not ok.fullmatch(board.MEMORY)
    assert set(board.NAME) == set(pack.TABS)


def test_each_books_squares_and_biggest_winners(tmp_path):
    d = Desk()
    for p in (10.0, 20.0, 30.0, 40.0, 60.0, 70.0, -5.0):
        d.close(p)
    go(d, tmp_path)
    p = read(tmp_path, "o_t991")
    k = p["bookK"].index("mkt") + 1
    x = {(b[0], b[k]): e for b, e in zip(p["books"], p["x"])}
    assert x["B", "BTC"] == [2500 + 100 + 400 + 900 + 1600 + 3600 + 4900 + 25, 70, 60, 50, 40, 30] and x["B", "XAU"] == [400]
    assert len(p["x"]) == len(p["books"])


def test_days_kept_from_before_the_two_columns_are_read_again(tmp_path):
    d = Desk()
    go(d, tmp_path)
    path = os.path.join(tmp_path, board.MEMORY)
    with gzip.open(path, "rt", encoding="utf-8") as f:
        m = json.load(f)
    for _stamp, mkts in m["acct"].values():
        for ds in mkts.values():
            for v in ds.values():
                del v[7:]
    with gzip.open(path, "wt", encoding="utf-8") as f:
        json.dump(m, f)
    go(d, tmp_path)
    assert d.log == ["all"] and max(len(e) for e in read(tmp_path, "o_t991")["x"]) == 2


def cols(rows):
    """[(account, rupees, held)] as the versions' own job writes them"""
    return {"a": [r[0] for r in rows], "p": [r[1] for r in rows], "h": [r[2] for r in rows], "skip": [0] * len(rows)}


def test_such_days_do_not_come_back_while_the_desk_writes(tmp_path):
    """The first live run (2 Jan 2027): the trades were ahead of the account's figures, and its days of the last run had no squares."""
    d = Desk()
    go(d, tmp_path)
    path = os.path.join(tmp_path, board.MEMORY)
    with gzip.open(path, "rt", encoding="utf-8") as f:
        m = json.load(f)
    for _stamp, mkts in m["acct"].values():
        for ds in mkts.values():
            for v in ds.values():
                del v[7:]
    with gzip.open(path, "wt", encoding="utf-8") as f:
        json.dump(m, f)
    d.trades.append({"acct": "B", "mkt": "BTC", "date": "2026-12-29", "pnl": 300.0, "open": False, "sealed": False})
    assert "do not add up 1" in go(d, tmp_path)
    assert all(len(e) >= 1 for e in read(tmp_path, "o_t991")["x"])


def test_the_versions_finished_trades(tmp_path):
    put = lambda name, x: board.write(os.path.join(tmp_path, f"{name}.bin"), gzip.compress(json.dumps(x).encode()))  # noqa: E731
    put("o_t299", {"seal": {"o": "s1", "v": "s1"}, "shards": {"o": 2, "v": 0}})
    put("o_t297", {"seal": "s1", "trades": [2, 1, 0], "pnl": [70, -5, 0]})
    put("v_t297", {"seal": "old", "trades": [], "pnl": []})
    put("o_t200", cols([(0, 100, 60), (0, -30, 60), (0, 500, -1)]))                     # the last one is still open
    put("o_t201", cols([(1, -5, 60)]))
    said = factors.write_all(Desk(), str(tmp_path), board.write, 7)
    assert read(tmp_path, "o_t972") == {"v": 1, "seal": "s1", "x": {"0": [10900, 100], "1": [25]}, "at": 7} and "crypto v waits" in said
    assert not os.path.isfile(os.path.join(tmp_path, "o_t973.bin"))
    put("o_t297", {"seal": "s2", "trades": [3, 1, 0], "pnl": [70, -5, 0]})
    put("o_t299", {"seal": {"o": "s2", "v": "s1"}, "shards": {"o": 2, "v": 0}})          # a trade that is not in the files yet: the old list stays
    factors.write_all(Desk(), str(tmp_path), board.write, 8)
    assert read(tmp_path, "o_t972")["seal"] == "s1"
