"""The twenty gold option buyers of round 266 (gold_options266) without any stored price: their registration, their frozen rules, and that the four sets stay
apart. The money of a trade is the fifty's and is tested in test_gold_options50.py.      python test_gold_options266.py, or pytest."""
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
from gold_options70.desk import TEN
from gold_options246.desk import TWENTY as R246
from gold_options266 import names, start
from gold_options266.desk import TWENTY
from gold_options266.rows import ACCOUNTS

HERE = Path(__file__).parent
FROZEN = "0538dab93d186f2a3c0a0800442927f99c2ff3ccbf8d9282183e9c2130e65a8b"


def test_registered():
    mine = [a for a in C.ACCOUNTS if a.source == C.GR266]
    assert [a.id for a in mine] == [f"GR266-{i:02d}" for i in range(1, 21)] == list(names.IDS) == list(TWENTY.ids)
    assert [line for _, line, _ in names.ROWS] == [a[0] for a in ACCOUNTS] and len({a[0] for a in ACCOUNTS}) == 20
    assert all(tuple(a.books) == (("XAUT_OPT", "V0"),) for a in mine)
    assert settings.GR266_START_T == start.START_T == TWENTY.start and segments._start_of("XAUT_OPT", mine[0]).timestamp() == start.START_T
    assert 'getattr(C, "GR266", None)' in Path(dx_desk.__file__).read_text(encoding="utf8")                                  # the desk's own option step leaves them alone


def test_never_tuned():
    assert len(ACCOUNTS) == 20 and sum(len(parts) for *_, parts in ACCOUNTS) == 100 and len(TWENTY.parts) == 93
    assert hashlib.sha256(repr([(a, r, [tuple(p) for p in parts]) for a, r, parts in ACCOUNTS]).encode()).hexdigest() == FROZEN


def test_every_rule_is_known():
    for P in TWENTY.parts:
        assert isinstance(P, Part) and P.rule in K.HOME and P.rule in ("FS07", "FS08", "G30", "SB-06", "TL-02", "TS-04~1h", "YI-22")
        assert P.hours == 0 or S.HOURS[P.hours]
        assert 0 <= P.opt_target <= 5 and P.opt_stop >= 0 and P.leave in (0, 1, 2) and P.side in (0, 1, 2, 3)


def test_the_four_sets_stay_apart():
    sets = (K.FIFTY, TEN, R246, TWENTY)
    assert len({i for s in sets for i in s.ids}) == 100 and len({s.source for s in sets}) == len({s.group for s in sets}) == 4
    assert TWENTY.source == C.GR266 and R246.source == C.GR246 and TEN.source == C.GR70 and K.FIFTY.source == C.GOB
    assert not {repr((r, parts)) for _, r, parts in ACCOUNTS} & {repr((r, parts)) for _, r, parts in R246.accounts}                     # no account twice
    texts = [(HERE / f).read_text(encoding="utf8") for f in ("gold_options266/go266.sh", "gold_options246/go246.sh", "gold_options70/go70.sh", "gold_options50/go50.sh")]
    for what in (r"\nN=(\S+)", r"\nH=(\S+)", r"_data/_data/(\w+)", r"python -m (\S+)"):
        assert len({re.search(what, x).group(1) for x in texts}) == 4, what


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"):
            f()
            print("ok", name)
