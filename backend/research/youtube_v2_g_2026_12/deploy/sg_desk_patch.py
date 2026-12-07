"""Adds Version 2 list G (channels 26-100 of the owner's first 100-channel Indian list) - and the list-J strategies coded
after list J's release - to the Premium paper desk's files in a folder, ON TOP of list J's patch (catalog.YC6B_*): catalog,
settings, cycle, segments, research, the batch-1 test and (optionally) docker/Dockerfile.premium. The books join the
Version 2 source (youtube_v2 = catalog.YC6, the same switches and board) as catalog.YC6G_IDS with their own start
(settings.YC6G_START_T, env PREMIUM_YC6G_START): list J's 112 live accounts (YC6B_STRATEGIES) are not touched. Every edit
is anchored on a line the desk has today and the script refuses to run twice. LF line endings are kept.

    python -I sg_desk_patch.py <premium-paper-service dir> <start ISO, e.g. 2026-12-08T03:45:00Z> [Dockerfile]

The accounts: every list-G strategy (sg_strategies.NEW) and every list-J strategy not in the desk's YC6B_STRATEGIES."""

from __future__ import annotations

import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import sg_strategies as SGS  # noqa: E402  (imports sj_strategies first)

SJS = SGS.SJS
J_LINE = ("for _sid, _name, _ch, _mkts in YC6B_STRATEGIES:\n"
          "    ACCOUNTS.append(_a(_sid, YC6, _name, _ch, *[(YC2_BOOK_MARKET.get(_m, _m), \"V0\") for _m in _mkts]))\n")


def _edit(path: Path, pairs: list[tuple[str, str]], marker: str) -> None:
    s = path.read_bytes().decode("utf-8")
    if marker in s:
        raise SystemExit(f"{path.name}: already patched ({marker!r} found)")
    if "\r\n" in s:
        raise SystemExit(f"{path.name}: has CRLF line endings; patch the LF copy")
    for old, new in pairs:
        n = s.count(old)
        if n != 1:
            raise SystemExit(f"{path.name}: anchor found {n} times: {old[:90]!r}")
        s = s.replace(old, new)
    path.write_bytes(s.encode("utf-8"))
    print("patched", path.name)


def deployed_j(catalog_text: str) -> list[str]:
    a = catalog_text.index("YC6B_STRATEGIES = (\n")
    b = catalog_text.index("\n)\n", a)
    return re.findall(r"^    \('(J\d+-\d+)'", catalog_text[a:b], re.M)


def ids(catalog_text: str) -> tuple[list[str], list[str]]:
    live = set(deployed_j(catalog_text))
    late_j = [s for s in SJS.NEW if s not in live]
    gone = sorted(live - set(SJS.NEW))
    if gone:
        raise SystemExit(f"live list-J ids missing from the registry (never remove a live book): {gone}")
    return late_j, list(SGS.NEW)


def catalog_block(late_j: list[str], g: list[str]) -> str:
    rows = []
    for sid in late_j + g:
        rec = SGS.YS.STRATEGIES[sid]
        rows.append(f"    ({sid!r}, {rec.name!r}, {rec.chan!r}, {tuple(rec.markets)!r}),")
    return (
        "# Version 2, list G (backend/research/youtube_v2_g_2026_12, 6-8 Dec 2026): channels 26-100 of the owner's first\n"
        "# 100-channel Indian list, read like list J (captions or Whisper on the owner's PC), every complete method written as\n"
        "# exact rules (cards/<video>.txt), reviewed independently (card vs video vs code), checked for look-ahead and fills,\n"
        "# not backtested (the owner asked for none); plus the list-J strategies coded after list J's release (their first rows\n"
        "# below). The same Version 2 source and switches; Rs 10 lakh each, flat until settings.YC6G_START_T.\n"
        "YC6G_STRATEGIES = (\n" + "\n".join(rows) + "\n)\n"
        "YC6G_IDS = frozenset(_r[0] for _r in YC6G_STRATEGIES)\n"
        "for _sid, _name, _ch, _mkts in YC6G_STRATEGIES:\n"
        "    ACCOUNTS.append(_a(_sid, YC6, _name, _ch, *[(YC2_BOOK_MARKET.get(_m, _m), \"V0\") for _m in _mkts]))\n")


def deployed_g(catalog_text: str) -> list[str]:
    a = catalog_text.index("YC6G_STRATEGIES = (\n")
    b = catalog_text.index("\n)\n", a)
    return re.findall(r"^    \('([A-Z]\d+-\d+)'", catalog_text[a:b], re.M)


def refresh(d: Path) -> tuple[list[str], list[str]]:
    """A desk that already carries list G, BEFORE its start (settings.YC6G_START_T): only catalog.py's YC6G_STRATEGIES
    tuple is replaced by the registry's current list (new accounts start flat at the same minute); every other desk file
    stays as it is. Refuses to drop an account the desk already has."""
    from datetime import datetime, timezone
    st = (d / "settings.py").read_text(encoding="utf-8")
    m = re.search(r'PREMIUM_YC6G_START", "([^"]+)"', st)
    if not m:
        raise SystemExit("settings.py: YC6G_START_T's default not found")
    start = datetime.fromisoformat(m.group(1).replace("Z", "+00:00"))
    if datetime.now(timezone.utc) >= start:
        raise SystemExit(f"list G's start ({m.group(1)}) has passed: a refresh now would replay the new books from it - "
                         "give them a start of their own instead")
    p = d / "catalog.py"
    s = p.read_bytes().decode("utf-8")
    if "\r\n" in s:
        raise SystemExit("catalog.py has CRLF line endings; refresh the LF copy")
    live = set(deployed_g(s))
    late_j, g = ids(s)
    gone = sorted(live - set(late_j + g))
    if gone:
        raise SystemExit(f"YC6G accounts on the desk missing from the registry (never remove a deployed book): {gone}")
    head = "YC6G_STRATEGIES = (\n"
    a = s.index(head)
    b = s.index("\n)\n", a) + 3
    new = catalog_block(late_j, g)
    na = new.index(head)
    nb = new.index("\n)\n", na) + 3
    p.write_bytes((s[:a] + new[na:nb] + s[b:]).encode("utf-8"))
    print(f"refreshed catalog.py: YC6G {len(live)} -> {len(late_j) + len(g)} accounts (the other desk files already carry list G)")
    return late_j, g


def main(folder: str, start_iso: str, dockerfile: str | None = None) -> tuple[list[str], list[str]]:
    d = Path(folder)
    cat = (d / "catalog.py").read_text(encoding="utf-8")
    if "YC6B_STRATEGIES" not in cat:
        raise SystemExit("list J's patch is not on this desk (YC6B_STRATEGIES missing): list G goes on top of it")
    if "YC6G_STRATEGIES" in cat:
        return refresh(d)                              # a top-up before list G's start: the catalog only
    late_j, g = ids(cat)
    if not g:
        raise SystemExit("no list-G strategy is registered")
    _edit(d / "settings.py", [(
        "YC6B_START_DATE = min(datetime.fromtimestamp(YC6B_START_T, IST).date(), datetime.fromtimestamp(YC6B_START_T, timezone.utc).date())\n",
        "YC6B_START_DATE = min(datetime.fromtimestamp(YC6B_START_T, IST).date(), datetime.fromtimestamp(YC6B_START_T, timezone.utc).date())\n"
        "# Version 2, list G (catalog.YC6G_IDS; backend/research/youtube_v2_g_2026_12) and the list-J books coded after list J's\n"
        "# release: flat until this minute, then forward on real data (no backtests, the owner's instruction).\n"
        f"YC6G_START_T = int(datetime.fromisoformat(os.getenv(\"PREMIUM_YC6G_START\", \"{start_iso}\")).timestamp())\n"
        "YC6G_START_DATE = min(datetime.fromtimestamp(YC6G_START_T, IST).date(), datetime.fromtimestamp(YC6G_START_T, timezone.utc).date())\n")],
        "YC6G_START_T")
    _edit(d / "research.py", [(
        "import sj_strategies as SJS  # noqa: E402,F401  (adds Version 2 batch 2, list J, to YCS.STRATEGIES)\n",
        "import sj_strategies as SJS  # noqa: E402,F401  (adds Version 2 batch 2, list J, to YCS.STRATEGIES)\n"
        "sys.path.insert(0, str(RESEARCH / \"youtube_v2_g_2026_12\"))\n"
        "import sg_strategies as SGS  # noqa: E402,F401  (adds Version 2 list G to YCS.STRATEGIES)\n")],
        "sg_strategies")
    _edit(d / "segments.py", [(
        "        if acct.id in getattr(C, \"YC6B_IDS\", ()):              # batch 2 (list J) has its own start\n",
        "        if acct.id in getattr(C, \"YC6G_IDS\", ()):              # list G (+ late list-J books) has its own start\n"
        "            import settings as _ST\n"
        "            return datetime.fromtimestamp(_ST.YC6G_START_T, timezone.utc)\n"
        "        if acct.id in getattr(C, \"YC6B_IDS\", ()):              # batch 2 (list J) has its own start\n")],
        "YC6G_IDS")
    _edit(d / "cycle.py", [(
        "        if a.id in getattr(C, \"YC6B_IDS\", ()):              # Version 2 batch 2 (list J): its own start\n",
        "        if a.id in getattr(C, \"YC6G_IDS\", ()):              # Version 2 list G (+ late list-J books): its own start\n"
        "            import settings as _ST\n"
        "            return _ST.YC6G_START_T, _ST.YC6G_START_DATE\n"
        "        if a.id in getattr(C, \"YC6B_IDS\", ()):              # Version 2 batch 2 (list J): its own start\n")],
        "YC6G_IDS")
    _edit(d / "catalog.py", [(J_LINE, J_LINE + catalog_block(late_j, g))], "YC6G_STRATEGIES")
    t6 = d / "test_yc6.py"
    if t6.exists():
        _edit(t6, [("a.id not in getattr(C, \"YC6B_IDS\", ())}   # batch 1 only\n",
                    "a.id not in getattr(C, \"YC6B_IDS\", ()) and a.id not in getattr(C, \"YC6G_IDS\", ())}   # batch 1 only\n")],
              "YC6G_IDS")
    t6b = d / "test_yc6b.py"
    if t6b.exists():
        _edit(t6b, [("b1 = {a.id for a in C.ACCOUNTS if a.source == C.YC6 and a.id not in C.YC6B_IDS}\n",
                     "b1 = {a.id for a in C.ACCOUNTS if a.source == C.YC6 and a.id not in C.YC6B_IDS"
                     " and a.id not in getattr(C, \"YC6G_IDS\", ())}\n")],
              "YC6G_IDS")
    if dockerfile:
        df = Path(dockerfile)
        line = [ln for ln in df.read_text(encoding="utf-8").splitlines() if "youtube_v2_stocks_2026_12/sj_lib.py" in ln][0]
        files = " ".join(f"backend/research/youtube_v2_g_2026_12/{n}" for n in
                         ["sg_strategies.py"] + [f"{w}.py" for w in SGS.WORKERS if (HERE.parent / f"{w}.py").exists()])
        _edit(df, [(line + "\n", line + "\nCOPY " + files + " /app/backend/research/youtube_v2_g_2026_12/\n")],
              "youtube_v2_g_2026_12")
    print(f"YC6G: {len(late_j)} late list-J + {len(g)} list-G accounts; start {start_iso}")
    return late_j, g


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
