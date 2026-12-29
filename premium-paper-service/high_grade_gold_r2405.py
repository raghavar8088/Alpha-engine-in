"""High Grade Gold, accounts 21 to 40: the twenty best accounts of round 2,405 of the gold swing search, paper traded forward on Delta's XAUTUSD (30 Dec 2026).

The owner's ask (30 Dec 2026): "now put the 2405 rounds top 20 strategies for paper trading in the premium strategy module". HGG-21 is place 1 of that round and
HGG-40 is place 20. HGG-01 to HGG-20 are the twenty best of round 1,480 of the same search and stay as they are; none of the new twenty is one of them, although
about four in ten versions inside them are the same. They made +844% to +1,922% on the two years they were chosen on (26 December 2024 - 24 December 2026).
Nothing here is proven. Never re-tune them.

The engine is high_grade_gold.py itself, loaded a third time with the rows of high_grade_gold_r2405_rows.py and the two chart rules that high_grade_gold_more.py
adds. Its state, its signals and its files are its own, so the first twenty never see it. Nothing here can reach an exchange."""

from __future__ import annotations

import hashlib
import importlib.util
import sys

import high_grade_gold as _FIRST
import high_grade_gold_more as _MORE
import high_grade_gold_r2405_rows as _ROWS

STATE_ID = FOLDER = "high_grade_gold_r2405"


def _engine():
    spec = importlib.util.spec_from_file_location("high_grade_gold_third", _FIRST.__file__)
    X = importlib.util.module_from_spec(spec)
    sys.modules["high_grade_gold_third"] = X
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
    """The third engine's own copy of gold_tuned.py: E.tuned keeps its copy under one name, which stays the first ten's."""
    mine, name = "high_grade_gold_third_tuned", "high_grade_gold_tuned"
    if mine not in sys.modules:
        kept = sys.modules.pop(name, None)
        try:
            sys.modules[mine] = _tuned()
        finally:
            sys.modules.pop(name, None)
            if kept is not None:
                sys.modules[name] = kept
    return sys.modules[mine]


E.tuned = tuned
new_state, advance, documents, signal, Pass = E.new_state, E.advance, E.documents, E.signal, E.Pass
