"""High Grade Gold, accounts 41 to 60: the twenty best accounts of round 2,550 of the gold swing search, paper traded forward on Delta's XAUTUSD (30 Dec 2026).

The owner's ask (30 Dec 2026, with the line of round 2,550 of the table): "put this round top 20 strategies to paper trading in the premium strategies module".
HGG-41 is place 1 of that round and HGG-60 is place 20. HGG-01 to HGG-40 (rounds 1,480 and 2,405 of the same search) stay as they are. Places 1, 2 and 15 are the
very same accounts as HGG-21, HGG-22 and HGG-35 and make the same trades; the other seventeen are changed versions of the accounts before them. They made +844% to
+1,922% on the two years they were chosen on (26 December 2024 - 24 December 2026). Nothing here is proven. Never re-tune them.

The engine is high_grade_gold.py itself, loaded a fourth time with the rows of high_grade_gold_r2550_rows.py and the two chart rules that high_grade_gold_more.py
adds. Its state, its signals and its files are its own, so the first forty never see it. Nothing here can reach an exchange."""

from __future__ import annotations

import hashlib
import importlib.util
import sys

import high_grade_gold as _FIRST
import high_grade_gold_more as _MORE
import high_grade_gold_r2550_rows as _ROWS

STATE_ID = FOLDER = "high_grade_gold_r2550"


def _engine():
    spec = importlib.util.spec_from_file_location("high_grade_gold_fourth", _FIRST.__file__)
    X = importlib.util.module_from_spec(spec)
    sys.modules["high_grade_gold_fourth"] = X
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
    """The fourth engine's own copy of gold_tuned.py: E.tuned keeps its copy under one name, which stays the first ten's."""
    mine, name = "high_grade_gold_fourth_tuned", "high_grade_gold_tuned"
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
