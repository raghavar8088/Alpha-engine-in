"""The ten gold option buyers of round 70 (gold_options70) without any stored price: their registration, their frozen rules, and that they and the fifty stay
apart. The money of a trade is the fifty's and is tested in test_gold_options50.py.      python test_gold_options70.py, or pytest."""
import hashlib
import re
from pathlib import Path

import catalog as C
import dx_desk
import segments
import settings
from gold_options50 import desk as K
from gold_options50 import signals as S
from gold_options50.rows import P as Part
from gold_options70 import names, start
from gold_options70.desk import TEN
from gold_options70.rows import ACCOUNTS

HERE = Path(__file__).parent
FROZEN = "8c4e16b4e45e586199c9e500012c73e7bcabcd66a196c3fc2daae05ca8e95581"
FIFTY = "ec402426f1b177e9d5d5b849517b759340fcbfbb58d6502a9cd5ccc4f6dd5731"


def frozen(accounts) -> str:
    return hashlib.sha256(repr([(a, r, [tuple(p) for p in parts]) for a, r, parts in accounts]).encode()).hexdigest()


def test_registered():
    mine = [a for a in C.ACCOUNTS if a.source == C.GR70]
    assert [a.id for a in mine] == [f"GR70-{i:02d}" for i in range(1, 11)] == list(names.IDS) == list(TEN.ids)
    assert [line for _, line, _ in names.ROWS] == [a[0] for a in ACCOUNTS]
    assert all(tuple(a.books) == (("XAUT_OPT", "V0"),) for a in mine)
    assert settings.GR70_START_T == start.START_T == TEN.start and segments._start_of("XAUT_OPT", mine[0]).timestamp() == start.START_T
    assert 'getattr(C, "GR70", None)' in Path(dx_desk.__file__).read_text(encoding="utf8")                                   # the desk's own option step leaves them alone


def test_never_tuned():
    assert len(ACCOUNTS) == 10 and sum(len(parts) for *_, parts in ACCOUNTS) == 50 and len(TEN.parts) == 44
    assert frozen(ACCOUNTS) == FROZEN and frozen(K.ACCOUNTS) == FIFTY


def test_every_rule_is_known():
    for P in TEN.parts:
        assert isinstance(P, Part) and P.rule in K.HOME and P.rule in ("FS07", "FS08", "G30", "SB-06", "TS-04~1h", "XP-01", "YI-22")
        assert P.hours == 0 or S.HOURS[P.hours]


def test_the_two_sets_stay_apart():
    assert not set(TEN.ids) & set(K.FIFTY.ids) and TEN.source == C.GR70 != K.FIFTY.source == C.GOB and TEN.group != K.FIFTY.group
    assert K.FIFTY == ("gold_option_top50", "gold_options50", tuple(f"GOB-{i:02d}" for i in range(1, 51)), K.ACCOUNTS, settings.GOB_START_T)
    mine, theirs = ((HERE / f).read_text(encoding="utf8") for f in ("gold_options70/go70.sh", "gold_options50/go50.sh"))
    one = lambda text, what: re.search(what, text).group(1)
    for what in (r"--name (\S+)", r"\nN=(\S+)", r"\nH=(\S+)", r"_data/_data/(\w+)", r"python -m (\S+)"):
        assert what.startswith("--name") or one(mine, what) != one(theirs, what), what


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"):
            f()
            print("ok", name)
