"""The Crypto and Gold tabs' trades at one lot and 10x (fast_board/one_lot.py): the figures of a trade, the margin held, and what a run reads again."""
import gzip
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "fast_board"))
import board  # noqa: E402
import one_lot  # noqa: E402

FEE = 0.00059


def fut(entry, exit_, t0, t1, side=1, mkt="BTCUSD", acct="A", **k):
    """A record as the desk writes it: its result per coin is the price's move less the fee on both sides."""
    move = side * (exit_ - entry)
    net = move - FEE * (entry + exit_)
    return {"acct": acct, "mkt": mkt, "sym": mkt, "side": side, "date": "2026-12-01", "entry_t": t0, "exit_t": t1, "entry": entry, "exit": exit_, "unit": 100.0,
            "r_net": net / 100, "r_gross": move / 100, "open": t1 is None, "sealed": True, "rate": 93.5, "reason": "x", "qty": 7, "pnl": 123.0, **k}


def test_one_trade_is_one_lot_whatever_its_size_was():
    f = one_lot.figures([fut(50000.0, 51000.0, 0, 100)])
    assert f["gross"] == pytest.approx(1.0) and f["cost"] == pytest.approx(0.05959) and f["net"] == pytest.approx(0.94041)
    assert f["held"] == f["used"] == pytest.approx(5.0)            # 0.001 BTC = $50, a tenth of it
    assert one_lot.figures([fut(2000.0, 2100.0, 0, 100, mkt="ETHUSD")])["held"] == pytest.approx(2.0)      # 0.01 ETH = $20


def test_margin_adds_up_only_while_positions_are_held_together():
    after = [fut(50000.0, 50000.0, 0, 100), fut(40000.0, 40000.0, 100, 200)]
    assert one_lot.figures(after)["held"] == pytest.approx(5.0) and one_lot.figures(after)["used"] == pytest.approx(9.0)
    together = [fut(50000.0, 50000.0, 0, 101), fut(40000.0, 40000.0, 100, None)]
    assert one_lot.figures(together)["held"] == pytest.approx(9.0)
    assert one_lot.figures([fut(50000.0, 50000.0, 5, 5), fut(40000.0, 40000.0, 50, 60)])["held"] == pytest.approx(5.0)      # in and out within one candle


def test_fall_follows_the_order_the_trades_closed():
    up, down = fut(50000.0, 52000.0, 0, 300), fut(50000.0, 49000.0, 10, 200)
    assert one_lot.figures([up, down])["fall"] == pytest.approx(-one_lot.net_of(down))      # the loss closed first, below the start
    later = {**down, "exit_t": 400}
    assert one_lot.figures([up, later])["fall"] == pytest.approx(-one_lot.net_of(down))
    assert one_lot.figures([up])["fall"] == 0


def test_a_trade_closed_in_parts_takes_the_records_result():
    t = fut(50000.0, 50000.0, 0, 10)
    t.update(r_gross=5.0, r_net=4.4)                                # half of it was sold 1,000 higher; the last part left at the entry
    f = one_lot.figures([t])
    assert f["gross"] == pytest.approx(0.5) and f["cost"] == pytest.approx(0.06) and f["net"] == pytest.approx(0.44)


def test_an_option_blocks_what_its_record_says():
    o = {**fut(400.0, 600.0, 0, 10, mkt="BTC_OPT"), "unit": 0.4, "r_net": 0.45, "r_gross": 0.5, "margin_unit": 0.4}
    f = one_lot.figures([o])
    assert (f["net"], f["gross"], f["held"]) == (pytest.approx(0.18), pytest.approx(0.2), pytest.approx(0.4))


class Cursor(list):
    def batch_size(self, _n):
        return self


class Desk:
    def __init__(self, rows):
        self.rows, self.asked = rows, []
        self.premium_trades = self

    def find(self, q, _f):
        self.asked.append(q["acct"]["$in"])
        return Cursor(t for t in self.rows if t["acct"] in q["acct"]["$in"] and ("mkt" not in q or t["mkt"] in q["mkt"]["$in"]))


def book(closed, open_=0, pnl=1.0, seg="crypto", mkt="BTCUSD"):
    return {"mkt": mkt, "segment": seg, "closed": closed, "open": open_, "pnl": pnl, "unrealised": 0.0}


def read(path):
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return json.load(f)


def test_a_run_has_every_crypto_trade_once_and_reads_only_what_changed(tmp_path):
    desk = Desk([fut(50000.0, 51000.0, 0, 100), fut(50000.0, 51000.0, 5, 6, skip="account empty"), fut(50000.0, 49000.0, 0, 9, acct="B"),
                 fut(4000.0, 4100.0, 0, 9, acct="B", mkt="XAUUSD"), fut(50000.0, 50500.0, 300, None, acct="C")])
    status = {"books": {"A": [book(1)], "B": [book(1), book(1, seg="gold", mkt="XAUUSD")], "C": [book(0, 1)], "D": [book(0)]}}
    out = str(tmp_path)
    assert "4 books, not matching yet 0" in board.write_one_lot(desk, out, status, False, 1000)
    f = read(tmp_path / "o_t996.bin")
    row = {r[0]: dict(zip(f["keys"], r[1:])) for r in f["rows"]}
    assert set(row) == {"A|BTCUSD", "B|BTCUSD", "C|BTCUSD", "D|BTCUSD"} and [row[k]["closed"] for k in sorted(row)] == [1, 1, 0, 0]
    assert f["fx"] == 93.5 and len(f["open"]) == 1 and len(f["closed"]) == 2 and row["C|BTCUSD"]["openNet"] > 0
    assert [len(x) for x in read(tmp_path / "o_t997.bin")["books"]["A|BTCUSD"]] == [0, 1]
    board.write_one_lot(desk, out, status, False, 1100)
    assert desk.asked[-1] == ["C"]                                  # it holds a position: its open result moves
    assert read(tmp_path / "o_t996.bin")["rows"] == f["rows"]
    board.write_one_lot(desk, out, status, True, 1200)
    assert desk.asked[-1] == ["A", "B", "C", "D"]


def test_trades_written_before_the_board_wait_for_it(tmp_path):
    desk = Desk([fut(50000.0, 51000.0, 0, 100)])
    status = {"books": {"A": [book(1)]}}
    board.write_one_lot(desk, str(tmp_path), status, False, 1000)
    desk.rows.append(fut(50000.0, 52000.0, 200, 300))
    status["books"]["A"] = [book(1, pnl=1.01)]                      # read again, but the board does not count the second trade yet
    assert "not matching yet 1" in board.write_one_lot(desk, str(tmp_path), status, False, 1100)
    assert read(tmp_path / "o_t996.bin")["rows"][0][1] == 1
    status["books"]["A"] = [book(2, pnl=3.0)]
    assert "not matching yet 0" in board.write_one_lot(desk, str(tmp_path), status, False, 1200)
    assert read(tmp_path / "o_t996.bin")["rows"][0][1] == 2


def test_a_fault_here_never_stops_the_tabs_files(tmp_path):
    assert board.write_one_lot(None, str(tmp_path), {"books": {"A": [book(1)]}}, False, 1).startswith("one lot crypto NOT written")


def test_gold_is_a_thousandth_of_an_ounce():
    f = one_lot.figures([fut(3600.0, 3700.0, 0, 9, mkt="XAUTUSD")])
    assert f["gross"] == pytest.approx(0.1) and f["held"] == pytest.approx(0.36)


def test_gold_options_recorded_per_lot_and_per_ounce_come_out_the_same():
    lot = {**fut(20.0, 30.0, 0, 9, mkt="XAUT_OPT"), "unit": 0.02, "r_net": 0.45, "r_gross": 0.5, "margin_unit": 0.02}
    ounce = {**lot, "unit": 20.0, "margin_unit": None}
    a, b = one_lot.figures([lot]), one_lot.figures([ounce])
    for k in ("net", "gross", "held", "used"):
        assert a[k] == pytest.approx(b[k])
    assert a["net"] == pytest.approx(0.009) and a["held"] == pytest.approx(0.02)


def test_each_tab_has_its_own_files_and_only_its_own_books(tmp_path):
    desk = Desk([fut(50000.0, 51000.0, 0, 100), fut(3600.0, 3700.0, 0, 9, mkt="XAUTUSD"), opt(100.0, 110.0)])
    status = {"books": {"A": [book(1), book(1, seg="gold", mkt="XAUTUSD"), book(1, seg="in_options", mkt="NIFTY_OPT")]}}
    for seg in board.LOT_FILES:
        assert f"one lot {seg} 1 books, not matching yet 0" in board.write_one_lot(desk, str(tmp_path), status, False, 1, seg)
    assert read(tmp_path / "o_t996.bin")["rows"][0][0] == "A|BTCUSD" and read(tmp_path / "o_t998.bin")["rows"][0][0] == "A|XAUTUSD"
    assert len({n for v in board.LOT_FILES.values() for n in v}) == 9


def opt(entry, exit_, lots=1, mkt="NIFTY_OPT", side=1, cost=None, size=65, **more):
    """A NIFTY option trade of `lots` lots; `cost`: the whole trade's costs in rupees (None: one order in, one out, as Angel One charges)."""
    q = lots * size
    first, last = entry * q, exit_ * q
    fee = cost if cost is not None else 47.2 + 0.000445 * (first if side > 0 else last) + 0.001915 * (last if side > 0 else first)
    gross = side * (exit_ - entry)
    return {**fut(entry, exit_, 0, 9, mkt=mkt), "side": side, "unit": 1.0, "r_gross": gross, "r_net": gross - fee / q, "qty": q, "rate": 1.0, **more}


def india(trades, as_option=()):
    return list(one_lot.one_lot_india.records(trades, set(as_option)))


def test_ten_lots_of_a_trade_come_out_as_the_same_trade_at_one_lot():
    one, ten = (one_lot.figures(india([opt(100.0, 110.0, n)])) for n in (1, 10))
    for k in ("net", "gross", "cost", "held", "used"):
        assert one[k] == pytest.approx(ten[k])
    assert one["gross"] == pytest.approx(650.0) and one["held"] == pytest.approx(6500.0) and one["cost"] > 47.2


def test_costs_booked_for_every_lot_stay_and_a_small_win_can_be_a_loss_at_one_lot():
    f = one_lot.figures(india([opt(100.0, 110.0, 4, cost=400.0)]))
    assert f["cost"] == pytest.approx(100.0)
    f = one_lot.figures(india([opt(100.0, 100.8, 100)]))
    assert opt(100.0, 100.8, 100)["r_net"] > 0 and f["net"] < 0 and f["wins"] == 0


def test_legs_opened_together_keep_their_proportion():
    legs = [opt(50.0, 40.0, 2, "NIFTY_OPTS", 1, setup="fly - leg 1 of 2", margin_inr=130000.0), opt(30.0, 20.0, 4, "NIFTY_OPTS", -1, setup="fly - leg 2 of 2", margin_inr=0.0)]
    r = india(legs)
    assert [t["lots"] for t in r] == [1, 2] and one_lot.figures(r)["held"] == pytest.approx(65000.0)
    assert [t["lots"] for t in india([opt(50.0, 40.0, 3), opt(50.0, 40.0, 7)])] == [1, 1]


def test_a_sold_combination_without_a_recorded_margin_gets_the_desks_rule():
    r = india([opt(100.0, 90.0, 1, "NIFTY_OPTS", -1, setup="sale - leg 1 of 2", margin_inr=0.0), opt(4.0, 2.0, 1, "NIFTY_OPTS", 1, setup="sale - leg 2 of 2", margin_inr=0.0)])
    assert [round(t["margin_unit"]) for t in r] == [130000, 260]


def test_an_index_strategy_counts_its_option_trade_once():
    both = [opt(25000.0, 25100.0, 3, "NIFTY"), opt(150.0, 180.0, 3, "NIFTY_IXO"), opt(300.0, 330.0, 2, "BANKNIFTY_IXO", size=30)]
    r = india(both, ("NIFTY", "BANKNIFTY"))
    assert [(t["shown"], round(t["margin_unit"])) for t in r] == [("NIFTY", 9750), ("BANKNIFTY", 9000)]
