"""The 665 strategies of the 592 NIFTY option videos (package yt592): the list, the wiring and the engine's own safety rules. python test_yt592.py"""
import os
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace as NS

import catalog as C
import settings as S
from yt592 import book as B, run as R


def test_every_account_has_its_rule():
    reg, bad = R.strategies(); mine = [a for a in C.ACCOUNTS if a.source == C.YN]
    assert not bad and len(mine) >= 665 and {R.sid_of(a.id) for a in mine} == set(reg)
    assert len({a.id for a in C.ACCOUNTS}) == len(C.ACCOUNTS)                 # an id shared by two studies would stop every desk pass
    for a in mine: assert a.books == ((("NIFTY_OPT" if reg[R.sid_of(a.id)].KIND == "buy" else "NIFTY_OPTS"), "V0"),)
    assert all(s.NOTES for s in reg.values())


def test_flat_before_the_start():
    with tempfile.TemporaryDirectory() as t:
        s = NS(DATA=Path(t), YN_START_DATE=S.YN_START_DATE, YN_START_T=S.YN_START_T, YN_LATE_S=S.YN_LATE_S)
        assert R.run(None, [], None, None, datetime(2026, 12, 27, 12, tzinfo=timezone.utc), {}, set(), F=None, II=None, O=None, L=None, R=None, S=s) == (0, None)


def test_a_lost_state_is_an_error_never_a_fresh_start():
    with tempfile.TemporaryDirectory() as t:
        f = Path(t); assert R.load_state(f) is None
        R.save_state(f, {"v": 1, "day": "2026-12-28", "books": {}}); assert R.load_state(f)["day"] == "2026-12-28"
        R.keep_copy(f, "2026-12-28"); (f / "state.json").unlink()
        try: R.load_state(f)
        except RuntimeError: return
        raise AssertionError("a lost state must not start again")


def test_margin_of_sold_options():
    leg = lambda cp, K, side, px: {"cp": cp, "K": K, "side": side, "in": px, "lots": 1}
    spread = B.margin({"legs": [leg(1, 26000, -1, 100.0), leg(1, 26100, 1, 60.0)], "it": {"ref": 26000}})
    assert abs(spread - 65 * 60) < 1e-6                                       # 100 points between the strikes less the 40 received
    assert B.margin({"legs": [leg(1, 26000, -1, 100.0)], "it": {"ref": 26000}}) > 1_00_000


if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"): f(); print("ok", k)
