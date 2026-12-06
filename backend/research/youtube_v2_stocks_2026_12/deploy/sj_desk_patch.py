"""Adds Version 2 batch 2 (list J: the owner's 100-channel Indian stock-intraday list) to the Premium paper desk's files
in a folder: catalog, settings, cycle, segments, research, the batch-1 test and (optionally) docker/Dockerfile.premium.
The books join the Version 2 source (youtube_v2 = catalog.YC6, the same switches and board) with their own ids
(catalog.YC6B_IDS) and their own start (settings.YC6B_START_T). Every edit is anchored on a line the desk has today and
the script refuses to run twice. LF line endings are kept. The new names are read with getattr / a module attribute where
a pass might meet an older file mid-copy (copy settings.py first and catalog.py last).

    python -I sj_desk_patch.py <premium-paper-service dir> <start ISO, e.g. 2026-12-07T03:45:00+00:00> [Dockerfile]

The accounts come from sj_strategies (one Rs 10 lakh account per coded strategy)."""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import sj_strategies as SS  # noqa: E402


def _edit(path: Path, pairs: list[tuple[str, str]], marker: str) -> None:
    s = path.read_bytes().decode("utf-8")
    if marker in s:
        raise SystemExit(f"{path.name}: already patched ({marker!r} found)")
    if "\r\n" in s:
        raise SystemExit(f"{path.name}: has CRLF line endings; patch the LF copy (git show <ref>:<path>)")
    for old, new in pairs:
        n = s.count(old)
        if n != 1:
            raise SystemExit(f"{path.name}: anchor found {n} times: {old[:90]!r}")
        s = s.replace(old, new)
    path.write_bytes(s.encode("utf-8"))
    print("patched", path.name)


def catalog_block() -> str:
    rows = []
    for sid in SS.NEW:
        rec = SS.YS.STRATEGIES[sid]
        rows.append(f"    ({sid!r}, {rec.name!r}, {rec.chan!r}, {tuple(rec.markets)!r}),")
    return (
        "# Version 2, batch 2 (backend/research/youtube_v2_stocks_2026_12, 4-6 Dec 2026): the owner's 100-channel Indian\n"
        "# stock-intraday list (list J), each video read from its captions (or transcribed on the owner's PC with Whisper)\n"
        "# and every complete method written as exact rules (cards/<video>.txt: E stated in the video with its time and\n"
        "# quote, A assumed), checked for look-ahead and fills, version v1, not backtested (the owner asked for none). The same\n"
        "# Version 2 source and switches as batch 1; Rs 10 lakh each, flat until settings.YC6B_START_T, on the desk's NSE\n"
        "# stock pools, NIFTY / Bank Nifty minutes and NSE daily bars.\n"
        "YC6B_STRATEGIES = (\n" + "\n".join(rows) + "\n)\n"
        "YC6B_IDS = frozenset(_r[0] for _r in YC6B_STRATEGIES)\n"
        "for _sid, _name, _ch, _mkts in YC6B_STRATEGIES:\n"
        "    ACCOUNTS.append(_a(_sid, YC6, _name, _ch, *[(YC2_BOOK_MARKET.get(_m, _m), \"V0\") for _m in _mkts]))\n")


SJ_CONTEXT = '''        if {"sj_morning", "sj_nifty"} & needs:                # Version 2 batch 2 (list J): the morning cross-section
            try:                                              # of the pool and NIFTY's minutes (sj_lib.contexts)
                import settings as _ST
                import sj_lib as SJL
                sjpool = ([x for x in (panel.market(i) for i in range(len(panel.names))) if x is not None]
                          if "sj_morning" in needs else None)
                sjnf = (F.index_market("NIFTY", _ST.YC6B_START_DATE - timedelta(days=10), F.today_bars("index").get("NIFTY"), now)[0]
                        if "sj_nifty" in needs else None)
                ctx.update(SJL.contexts(needs, pool=sjpool, nifty=sjnf))
            except Exception:  # noqa: BLE001 - a missing context only leaves its books without setups
                log.exception("list J stock context")
'''


def refresh(d: Path) -> None:
    """A desk that already carries batch 2 (a follow-up deploy before the paper start): only catalog.py's
    YC6B_STRATEGIES tuple is replaced by the registry's current list; every other desk file stays as it is."""
    p = d / "catalog.py"
    s = p.read_bytes().decode("utf-8")
    if "\r\n" in s:
        raise SystemExit("catalog.py has CRLF line endings; refresh the LF copy")
    head = "YC6B_STRATEGIES = (\n"
    if s.count(head) != 1:
        raise SystemExit(f"catalog.py: {head.strip()!r} found {s.count(head)} times")
    a = s.index(head)
    b = s.index("\n)\n", a) + 3
    new = catalog_block()
    na = new.index(head)
    nb = new.index("\n)\n", na) + 3
    p.write_bytes((s[:a] + new[na:nb] + s[b:]).encode("utf-8"))
    print(f"refreshed catalog.py: {len(SS.NEW)} list-J accounts (the other desk files already carry batch 2)")


def main(folder: str, start_iso: str, dockerfile: str | None = None) -> None:
    d = Path(folder)
    if not SS.NEW:
        raise SystemExit("no list-J strategy is registered")
    if "YC6B_STRATEGIES" in (d / "catalog.py").read_text(encoding="utf-8"):
        refresh(d)                                     # a follow-up deploy: the patch itself is already in
        return
    _edit(d / "settings.py", [(
        "YC6_START_DATE = min(datetime.fromtimestamp(YC6_START_T, IST).date(), datetime.fromtimestamp(YC6_START_T, timezone.utc).date())\n",
        "YC6_START_DATE = min(datetime.fromtimestamp(YC6_START_T, IST).date(), datetime.fromtimestamp(YC6_START_T, timezone.utc).date())\n"
        "# Version 2, batch 2 (catalog.YC6B_IDS; backend/research/youtube_v2_stocks_2026_12): the owner's 100-channel Indian\n"
        "# stock-intraday list (list J), flat until this minute, then forward on real data (no backtests, the owner's instruction).\n"
        f"YC6B_START_T = int(datetime.fromisoformat(os.getenv(\"PREMIUM_YC6B_START\", \"{start_iso}\")).timestamp())\n"
        "YC6B_START_DATE = min(datetime.fromtimestamp(YC6B_START_T, IST).date(), datetime.fromtimestamp(YC6B_START_T, timezone.utc).date())\n")],
        "YC6B_START_T")
    _edit(d / "research.py", [(
        "import v2_strategies as V2S  # noqa: E402,F401  (adds the Version 2 strategies to YCS.STRATEGIES)\n",
        "import v2_strategies as V2S  # noqa: E402,F401  (adds the Version 2 strategies to YCS.STRATEGIES)\n"
        "sys.path.insert(0, str(RESEARCH / \"youtube_v2_stocks_2026_12\"))\n"
        "import sj_strategies as SJS  # noqa: E402,F401  (adds Version 2 batch 2, list J, to YCS.STRATEGIES)\n")],
        "sj_strategies")
    _edit(d / "segments.py", [(
        "    if acct is not None and acct.source == getattr(C, \"YC6\", None):\n"
        "        return datetime.fromtimestamp(YC6_START_T, timezone.utc)\n",
        "    if acct is not None and acct.source == getattr(C, \"YC6\", None):\n"
        "        if acct.id in getattr(C, \"YC6B_IDS\", ()):              # batch 2 (list J) has its own start\n"
        "            import settings as _ST\n"
        "            return datetime.fromtimestamp(_ST.YC6B_START_T, timezone.utc)\n"
        "        return datetime.fromtimestamp(YC6_START_T, timezone.utc)\n")],
        "YC6B_IDS")
    _edit(d / "cycle.py", [
        ("    if a.source == getattr(C, \"YC6\", None):\n        return YC6_START_T, YC6_START_DATE\n",
         "    if a.source == getattr(C, \"YC6\", None):\n"
         "        if a.id in getattr(C, \"YC6B_IDS\", ()):              # Version 2 batch 2 (list J): its own start\n"
         "            import settings as _ST\n"
         "            return _ST.YC6B_START_T, _ST.YC6B_START_DATE\n"
         "        return YC6_START_T, YC6_START_DATE\n"),
        ("    except Exception:  # noqa: BLE001 - a missing context only leaves its book without setups\n"
         "        log.exception(\"11-channel stock context\")\n",
         SJ_CONTEXT +
         "    except Exception:  # noqa: BLE001 - a missing context only leaves its book without setups\n"
         "        log.exception(\"11-channel stock context\")\n"),
    ], "YC6B_IDS")
    _edit(d / "catalog.py", [(
        "for _sid, _name, _ch, _mkts in YC6_STRATEGIES:\n"
        "    ACCOUNTS.append(_a(_sid, YC6, _name, _ch, *[(YC2_BOOK_MARKET.get(_m, _m), \"V0\") for _m in _mkts]))\n",
        "for _sid, _name, _ch, _mkts in YC6_STRATEGIES:\n"
        "    ACCOUNTS.append(_a(_sid, YC6, _name, _ch, *[(YC2_BOOK_MARKET.get(_m, _m), \"V0\") for _m in _mkts]))\n"
        + catalog_block())],
        "YC6B_STRATEGIES")
    t6 = d / "test_yc6.py"
    if t6.exists():
        _edit(t6, [("ys = {a.id: a for a in C.ACCOUNTS if a.source == C.YC6}\n",
                    "ys = {a.id: a for a in C.ACCOUNTS if a.source == C.YC6 and a.id not in getattr(C, \"YC6B_IDS\", ())}   # batch 1 only\n")],
              "YC6B_IDS")
    if dockerfile:
        df = Path(dockerfile)
        line = [ln for ln in df.read_text(encoding="utf-8").splitlines() if "youtube_v2_2026_11/v2_strategies.py" in ln][0]
        files = " ".join(f"backend/research/youtube_v2_stocks_2026_12/{n}" for n in
                         ["sj_lib.py", "sj_strategies.py"] + [f"{w}.py" for w in SS.WORKERS if w != "sj_example" and (HERE.parent / f"{w}.py").exists()])
        _edit(df, [(line + "\n", line + "\nCOPY " + files + " /app/backend/research/youtube_v2_stocks_2026_12/\n")],
              "youtube_v2_stocks_2026_12")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
