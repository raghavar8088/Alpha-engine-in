"""The NIFTY option-buying strategies from new YouTube videos (package yt200): the list, the wiring and the safety rules. python test_yt200.py"""
import os
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace as NS

import sys

import catalog as C
import settings as S

sys.path.insert(0, str(Path(os.getenv("PREMIUM_REPO_ROOT") or Path(__file__).resolve().parents[1]) / "backend" / "research" / "youtube_channels11_2026_11"))
import yc_strategies as YC  # noqa: E402
from yt200 import run as R
from yt200.accounts import ROWS, SPARE


def test_every_account_has_its_rule():
    reg, bad = R.strategies(); mine = [a for a in C.ACCOUNTS if a.source == C.NB]
    assert not bad and mine and {R.sid_of(a.id) for a in mine} == set(reg) - set(SPARE) and set(SPARE) < set(reg)
    assert len({r[1] for r in ROWS}) == len(ROWS) == len(mine)                # one account a strategy
    assert len({a.id for a in C.ACCOUNTS}) == len(C.ACCOUNTS)                 # an id shared by two studies would stop every desk pass
    assert not {a.id for a in mine} & set(YC.STRATEGIES)
    assert all(a.books == (("NIFTY_OPT", "V0"),) and reg[R.sid_of(a.id)].KIND == "buy" and reg[R.sid_of(a.id)].NOTES for a in mine)


def test_every_account_starts_when_it_was_added():
    assert S.nb_start("NB-001") == S.nb_start("NB-400") == S.NB_START_T and S.nb_start("NB-401") == S.nb_start("NB-500") == S.NB5_START_T


def test_flat_before_the_start():
    with tempfile.TemporaryDirectory() as t:
        s = NS(DATA=Path(t), NB_START_DATE=S.NB_START_DATE, NB_START_T=S.NB_START_T, NB_LATE_S=S.NB_LATE_S)
        assert R.run(None, [], None, None, datetime(2026, 12, 27, 12, tzinfo=timezone.utc), {}, set(), F=None, II=None, O=None, L=None, R=None, S=s) == (0, None)


def test_a_lost_state_is_an_error_never_a_fresh_start():
    with tempfile.TemporaryDirectory() as t:
        f = Path(t); assert R.load_state(f) is None
        R.save_state(f, {"v": 1, "day": "2026-12-28", "books": {}}); assert R.load_state(f)["day"] == "2026-12-28"
        R.keep_copy(f, "2026-12-28"); (f / "state.json").unlink()
        try: R.load_state(f)
        except RuntimeError: return
        raise AssertionError("a lost state must not start again")


if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"): f(); print("ok", k)
