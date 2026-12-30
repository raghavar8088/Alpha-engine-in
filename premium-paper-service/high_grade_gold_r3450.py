"""High Grade Gold, accounts 61 to 80: the twenty best accounts of round 3,450 of the gold swing search, paper traded forward on Delta's XAUTUSD (30 Dec 2026).

The owner's ask (30 Dec 2026): "add these top 20 strategies of round 3,450 to paper trading in the premium strategies module".
HGG-61 is place 1 of that round and HGG-80 is place 20. HGG-01 to HGG-60 (rounds 1,480, 2,405 and 2,550 of the same search) stay as they are; these twenty are
changed versions of the same twenty ideas, none of them the very same account as an earlier one. They made +904% to +1,904% on the two years they were chosen on
(26 December 2024 - 24 December 2026). On 2024, which the search had not seen, 14 of the 20 lost money (-4.5% on average, gold +27.2%). Nothing here is proven.
Never re-tune them.

The engine is high_grade_gold.py itself, loaded a fifth time with the rows of high_grade_gold_r3450_rows.py and the two chart rules that high_grade_gold_more.py
adds. Its state, its signals and its files are its own, so the first sixty never see it. Nothing here can reach an exchange."""

from __future__ import annotations

import hashlib
import importlib.util
import sys

import high_grade_gold as _FIRST
import high_grade_gold_more as _MORE
import high_grade_gold_r3450_rows as _ROWS

STATE_ID = FOLDER = "high_grade_gold_r3450"


def _engine():
    spec = importlib.util.spec_from_file_location("high_grade_gold_fifth", _FIRST.__file__)
    X = importlib.util.module_from_spec(spec)
    sys.modules["high_grade_gold_fifth"] = X
    spec.loader.exec_module(X)
    X.SIGNALS, X.MEMBERS, X.ACCOUNTS = _ROWS.SIGNALS, _ROWS.MEMBERS, _ROWS.ACCOUNTS
    X.IDS, X.STATE_ID = tuple(a for a, _ in _ROWS.ACCOUNTS), STATE_ID
    X.ROWS = hashlib.md5(repr((_ROWS.MEMBERS, _ROWS.ACCOUNTS, _ROWS.SIGNALS)).encode()).hexdigest()
    X.HOME, X.Market = dict(_MORE.E.HOME), _MORE.Market                                      # with the Ichimoku and the Hull rule
    return X


E = _engine()
IDS = E.IDS
_tuned = E.tuned


def tuned():
    """The fifth engine's own copy of gold_tuned.py: E.tuned keeps its copy under one name, which stays the first ten's. It also learns CP-16, the sweep of the
    previous day's and week's high and low: the desk's own rule (cp_strategies.cp16) with every number as it is."""
    mine, name = "high_grade_gold_fifth_tuned", "high_grade_gold_tuned"
    if mine not in sys.modules:
        kept = sys.modules.pop(name, None)
        try:
            X = sys.modules[mine] = _tuned()
            X.YC_FN.pop("CP-16", None)
            X.CP_FN = {**X.CP_FN, "CP-16": lambda M: (M.CS.STRATEGIES["CP-16"].fn, {"be": True})}
        finally:
            sys.modules.pop(name, None)
            if kept is not None:
                sys.modules[name] = kept
    return sys.modules[mine]


E.tuned = tuned
new_state, advance, documents, signal, Pass = E.new_state, E.advance, E.documents, E.signal, E.Pass
