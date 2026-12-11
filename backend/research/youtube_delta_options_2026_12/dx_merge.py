"""Appends a batch of coded part files to dx_strategies.py and prints the catalog rows for them (11 Dec 2026).

    python -I dx_merge.py list4      # list 4: list-2 videos whose rules the coder completed (parts R3_<X>)
    python -I dx_merge.py list3      # list 3: the owner's channels 51-100 (parts RL3_<X>, COMPLETED_L3_<X>)
    python -I dx_merge.py rows <list4|list3>   # only print the catalog rows (after the merge)

Each part (list4/part_<X>.py, rows51_100/part_<X>.py) is a fragment written to sit after the registry at the end of
dx_strategies.py (COMPLETE_BRIEF3.md, CODE_BRIEF_L3.md). The merge appends them in file order under a header, then
the list's own set of ids (LIST4, or LIST3 with its completed books joined to COMPLETED) and the registry update.
It refuses to run twice (the header is the marker) and checks that every new id is new and every class name unique.
"""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DS_F = HERE / "dx_strategies.py"

LISTS = {
    "list4": dict(dir="list4", reg="R3_", done=None, header=(
        "# ---------------------------------------------------------------------------------------------------------\n"
        "# List 4 (11 Dec 2026, the owner: \"can't you add complete rules by yourself?\"): list-2 videos read as\n"
        "# incomplete, ambiguous or concept whose structure the coder completed under one fixed policy\n"
        "# (COMPLETE_BRIEF3.md, C1-C14; every fill marked \"C:\" in the book's assume). Paper only, from their own start\n"
        "# (settings.dxo_start(4)); not backtested.\n"
        "# ---------------------------------------------------------------------------------------------------------\n"),
        tail="LIST4 = {{r.sid for r in {regs}}}\nCOMPLETED = set(globals().get(\"COMPLETED\", set())) | LIST4\n"
             "STRATEGIES.update({{r.sid: r for r in {regs}}})\n"),
    "list3": dict(dir="rows51_100", reg="RL3_", done="COMPLETED_L3_", header=(
        "# ---------------------------------------------------------------------------------------------------------\n"
        "# List 3 (11 Dec 2026): the owner's channels 51-100 (catalogue/picks3.tsv). Complete readings coded as the\n"
        "# speaker's rules; incomplete or ambiguous ones completed under the same fixed policy (COMPLETE_BRIEF3.md, C1-C14)\n"
        "# and, for positions that hold the underlying, put-call parity (CODE_BRIEF_L3.md, P1-P7). Paper only, from\n"
        "# settings.dxo_start(3); not backtested.\n"
        "# ---------------------------------------------------------------------------------------------------------\n"),
        tail="LIST3 = {{r.sid for r in {regs}}}\nCOMPLETED = set(globals().get(\"COMPLETED\", set())) | {dones}\n"
             "STRATEGIES.update({{r.sid: r for r in {regs}}})\n"),
}


def _parts(cfg) -> list[Path]:
    d = HERE / cfg["dir"]
    parts = sorted(d.glob("part_*.py"))
    if not parts:
        raise SystemExit(f"no part files in {d}")
    return parts


def _names(src: str) -> tuple[set, set]:
    """Top-level class / function / assignment names of a source text."""
    tree = ast.parse(src)
    cls, other = set(), set()
    for n in tree.body:
        if isinstance(n, ast.ClassDef):
            cls.add(n.name)
        elif isinstance(n, ast.FunctionDef):
            other.add(n.name)
        elif isinstance(n, ast.Assign):
            for t in n.targets:
                if isinstance(t, ast.Name):
                    other.add(t.id)
    return cls, other


def merge(name: str) -> None:
    cfg = LISTS[name]
    src = DS_F.read_text(encoding="utf-8")
    if cfg["header"].splitlines()[1] in src:
        raise SystemExit(f"{name} is already merged into dx_strategies.py")
    base_cls, base_other = _names(src)
    parts = _parts(cfg)
    texts, regs, dones = [], [], []
    seen_cls = set(base_cls)
    for p in parts:
        t = p.read_text(encoding="utf-8").replace("\r\n", "\n").strip("\n") + "\n"
        cls, other = _names(t)
        clash = (cls & seen_cls) | (other & base_other)
        if clash:
            raise SystemExit(f"{p.name}: names already defined: {sorted(clash)}")
        seen_cls |= cls
        x = p.stem.split("_", 1)[1]
        if f"{cfg['reg']}{x}" not in other:
            raise SystemExit(f"{p.name} has no {cfg['reg']}{x}")
        regs.append(f"{cfg['reg']}{x}")
        if cfg["done"]:
            dones.append(f"set(globals().get('{cfg['done']}{x}', set()))")
        texts.append(f"# ----- {cfg['dir']}/{p.name} -----\n{t}")
    tail = cfg["tail"].format(regs=" + ".join(regs), dones=" | ".join(dones) or "set()")
    new = src.rstrip("\n") + "\n\n\n" + cfg["header"] + "\n" + "\n\n".join(texts) + "\n\n" + tail
    compile(new, str(DS_F), "exec")
    DS_F.write_text(new, encoding="utf-8", newline="\n")
    print(f"merged {len(parts)} parts ({', '.join(regs)}) into dx_strategies.py")


def rows(name: str) -> None:
    sys.path.insert(0, str(HERE))
    import dx_strategies as DS
    ids = getattr(DS, {"list4": "LIST4", "list3": "LIST3"}[name])
    for sid, r in DS.STRATEGIES.items():
        if sid in ids:
            print(f"    ({sid!r}, {r.name!r}, {r.channel!r}, ({r.mkt!r},)),")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["rows"]:
        rows(a[1])
    else:
        merge(a[0])
