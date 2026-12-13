"""Wave H: the list-J and list-G strategies coded after list G's start (settings.YC6G_START_T) join the Premium paper desk
as catalog.YC6H_IDS with their OWN start (settings.YC6H_START_T, env PREMIUM_YC6H_START), ON TOP of list J's (YC6B) and
list G's (YC6G) patches: every deployed account stays as it is. Edits: settings, segments, cycle, catalog and the two
batch tests; research.py and the Dockerfile already import / copy both packages. Anchored edits, LF only, refuses to run
twice; on a desk that already has wave H it only refreshes the YC6H list, and only before its start.

    python -I sh_desk_patch.py <premium-paper-service dir> <start ISO: the deploy time>"""

from __future__ import annotations

import re
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import sg_desk_patch as G  # noqa: E402  (registry imports: sg_strategies -> sj_strategies)

SGS, SJS = G.SGS, G.SJS
G_LINE = ("for _sid, _name, _ch, _mkts in YC6G_STRATEGIES:\n"
          "    ACCOUNTS.append(_a(_sid, YC6, _name, _ch, *[(YC2_BOOK_MARKET.get(_m, _m), \"V0\") for _m in _mkts]))\n")


def block_ids(text: str, name: str) -> list[str]:
    a = text.index(f"{name} = (\n")
    b = text.index("\n)\n", a)
    return re.findall(r"^    \('([A-Z]\d+-\d+)'", text[a:b], re.M)


def wave_ids(cat: str) -> list[str]:
    live = set(block_ids(cat, "YC6B_STRATEGIES")) | set(block_ids(cat, "YC6G_STRATEGIES"))
    every = list(SJS.NEW) + list(SGS.NEW)
    gone = sorted(live - set(every))
    if gone:
        raise SystemExit(f"deployed accounts missing from the registries (never remove a deployed book): {gone}")
    return [s for s in every if s not in live]


def catalog_block(ids: list[str]) -> str:
    rows = [f"    ({s!r}, {SGS.YS.STRATEGIES[s].name!r}, {SGS.YS.STRATEGIES[s].chan!r}, {tuple(SGS.YS.STRATEGIES[s].markets)!r}),"
            for s in ids]
    return (
        "# Version 2, wave H (13 Dec 2026): list-J and list-G strategies coded after list G's start, read from Whisper\n"
        "# transcripts, each reviewed independently (card vs video vs code), checked for look-ahead and fills, not backtested.\n"
        "# The same Version 2 source and switches; Rs 10 lakh each, flat until settings.YC6H_START_T.\n"
        "YC6H_STRATEGIES = (\n" + "\n".join(rows) + "\n)\n"
        "YC6H_IDS = frozenset(_r[0] for _r in YC6H_STRATEGIES)\n"
        "for _sid, _name, _ch, _mkts in YC6H_STRATEGIES:\n"
        "    ACCOUNTS.append(_a(_sid, YC6, _name, _ch, *[(YC2_BOOK_MARKET.get(_m, _m), \"V0\") for _m in _mkts]))\n")


def refresh(d: Path) -> list[str]:
    st = (d / "settings.py").read_text(encoding="utf-8")
    m = re.search(r'PREMIUM_YC6H_START", "([^"]+)"', st)
    if not m:
        raise SystemExit("settings.py: YC6H_START_T's default not found")
    if datetime.now(timezone.utc) >= datetime.fromisoformat(m.group(1).replace("Z", "+00:00")):
        raise SystemExit(f"wave H's start ({m.group(1)}) has passed: new books need a wave of their own")
    p = d / "catalog.py"
    s = p.read_bytes().decode("utf-8")
    live_h = set(block_ids(s, "YC6H_STRATEGIES"))
    cat_wo_h = s
    ids = [x for x in wave_ids(cat_wo_h)]
    gone = sorted(live_h - set(ids))
    if gone:
        raise SystemExit(f"YC6H accounts missing from the registries: {gone}")
    head = "YC6H_STRATEGIES = (\n"
    a = s.index(head)
    b = s.index("\n)\n", a) + 3
    new = catalog_block(ids)
    na = new.index(head)
    nb = new.index("\n)\n", na) + 3
    p.write_bytes((s[:a] + new[na:nb] + s[b:]).encode("utf-8"))
    print(f"refreshed catalog.py: YC6H {len(live_h)} -> {len(ids)} accounts")
    return ids


def main(folder: str, start_iso: str) -> list[str]:
    d = Path(folder)
    cat = (d / "catalog.py").read_text(encoding="utf-8")
    if "YC6G_STRATEGIES" not in cat:
        raise SystemExit("list G's patch is not on this desk: wave H goes on top of it")
    if "YC6H_STRATEGIES" in cat:
        return refresh(d)
    ids = wave_ids(cat)
    if not ids:
        raise SystemExit("no strategy beyond the deployed ones: nothing to deploy")
    G._edit(d / "settings.py", [(
        "YC6G_START_DATE = min(datetime.fromtimestamp(YC6G_START_T, IST).date(), datetime.fromtimestamp(YC6G_START_T, timezone.utc).date())\n",
        "YC6G_START_DATE = min(datetime.fromtimestamp(YC6G_START_T, IST).date(), datetime.fromtimestamp(YC6G_START_T, timezone.utc).date())\n"
        "# Version 2, wave H (catalog.YC6H_IDS): list-J / list-G strategies coded after list G's start; flat until this minute.\n"
        f"YC6H_START_T = int(datetime.fromisoformat(os.getenv(\"PREMIUM_YC6H_START\", \"{start_iso}\")).timestamp())\n"
        "YC6H_START_DATE = min(datetime.fromtimestamp(YC6H_START_T, IST).date(), datetime.fromtimestamp(YC6H_START_T, timezone.utc).date())\n")],
        "YC6H_START_T")
    G._edit(d / "segments.py", [(
        "        if acct.id in getattr(C, \"YC6G_IDS\", ()):              # list G (+ late list-J books) has its own start\n",
        "        if acct.id in getattr(C, \"YC6H_IDS\", ()):              # wave H has its own start\n"
        "            import settings as _ST\n"
        "            return datetime.fromtimestamp(_ST.YC6H_START_T, timezone.utc)\n"
        "        if acct.id in getattr(C, \"YC6G_IDS\", ()):              # list G (+ late list-J books) has its own start\n")],
        "YC6H_IDS")
    G._edit(d / "cycle.py", [(
        "        if a.id in getattr(C, \"YC6G_IDS\", ()):              # Version 2 list G (+ late list-J books): its own start\n",
        "        if a.id in getattr(C, \"YC6H_IDS\", ()):              # Version 2 wave H: its own start\n"
        "            import settings as _ST\n"
        "            return _ST.YC6H_START_T, _ST.YC6H_START_DATE\n"
        "        if a.id in getattr(C, \"YC6G_IDS\", ()):              # Version 2 list G (+ late list-J books): its own start\n")],
        "YC6H_IDS")
    G._edit(d / "catalog.py", [(G_LINE, G_LINE + catalog_block(ids))], "YC6H_STRATEGIES")
    for t, old in (("test_yc6.py", "and a.id not in getattr(C, \"YC6G_IDS\", ())}   # batch 1 only\n"),
                   ("test_yc6b.py", " and a.id not in getattr(C, \"YC6G_IDS\", ())}\n")):
        if (d / t).exists():
            new = old.replace('getattr(C, "YC6G_IDS", ())', 'getattr(C, "YC6G_IDS", ()) and a.id not in getattr(C, "YC6H_IDS", ())')
            G._edit(d / t, [(old, new)], "YC6H_IDS")
    print(f"YC6H: {len(ids)} accounts {' '.join(ids)}; start {start_iso}")
    return ids


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
