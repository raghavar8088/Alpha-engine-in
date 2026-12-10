"""Adds the gold scalping list (YGS = "youtube_gold_scalp") to a copy of the Premium paper desk, set by set.

Set 1 (the first run) adds the source next to the YouTube 100 lines (YG100) in catalog.py, cycle.py, settings.py,
segments.py and research.py, plus the Dockerfile COPY line: the source, its accounts, a start per set, the fresh-bar
rule and its entry switches (premium_meta "ygs_controls"; cycle._ygs_gate / _ygs_idle_books, the shape of the
YouTube 100's). A later set (2..10) only appends that set's rows to the catalog and its start to settings.

Anchors on exact lines, keeps each file's line endings, refuses to add a set twice, and checks every anchor before
writing anything (all files or none). The registry (gsc_strategies) is the source of truth for the rows.

    python -I gsc_desk_patch.py <premium-paper-service dir> <set n> <start ISO, e.g. 2026-12-10T23:00:00+00:00> [<Dockerfile.premium>]
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PKG = HERE.name
sys.path.insert(0, str(HERE))


def _rows(set_no: int) -> list:
    import gsc_strategies as GS                                  # noqa: E402  (the registry is the source of truth)
    vids = json.loads((HERE / "catalogue" / "videos.json").read_text(encoding="utf-8"))
    rows = [r for r in GS._NEW if (vids.get(r.video) or {}).get("set") == set_no]
    if not rows:
        raise SystemExit(f"set {set_no}: no coded strategy")
    return rows


def catalog_set_block(set_no: int, nl: str, first: bool) -> str:
    rows = "".join(f"    ({r.sid!r}, {r.name!r}, {r.chan!r}, {tuple(r.markets)!r}),{nl}" for r in _rows(set_no))
    name = f"YGS_SET{set_no:02d}"
    head = ""
    if first:
        head = (
            f"# Gold scalping list (backend/research/{PKG}, 10 Dec 2026): the owner's 100-video list of gold scalping{nl}"
            f"# sources, read in sets of about ten channels. Each complete method is written as exact rules (read/<video>.json:{nl}"
            f"# E stated, I inferred, each with its video time; the A rules the code assumed are in each record's assume list),{nl}"
            f"# checked for look-ahead and fills, version v1, backtested on five years of spot gold (gsc_backtest.py). A video an{nl}"
            f"# earlier collection already trades is linked to that book, never booked twice. Each set trades from its own start{nl}"
            f"# (settings.ygs_start(set)), flat at the start, Rs 10 lakh each, on Delta Exchange's XAUTUSD candles with simulated{nl}"
            f"# orders only; new entries obey their own switches (cycle._ygs_gate, premium_meta ygs_controls), exits never do.{nl}"
            f"YGS = \"youtube_gold_scalp\"{nl}"
            f"YC_SOURCES = YC_SOURCES + (YGS,){nl}"
            f"YGS_STRATEGIES: tuple = (){nl}"
            f"YGS_SET: dict = {{}}                                   # strategy id -> the set it came in (its start){nl}"
        )
    return (
        f"{head}{name} = ({nl}{rows}){nl}"
        f"YGS_STRATEGIES = YGS_STRATEGIES + {name}{nl}"
        f"YGS_SET.update({{_r[0]: {set_no} for _r in {name}}}){nl}"
        f"for _sid, _name, _ch, _mkts in {name}:{nl}"
        f"    ACCOUNTS.append(_a(_sid, YGS, _name, _ch, *[(YC2_BOOK_MARKET.get(_m, _m), \"V0\") for _m in _mkts])){nl}"
    )


GATE = '''def _ygs_windows(db, a) -> list:
    """The 'off' windows that apply to a gold scalping list book: the collection's master switch plus its own."""
    ctl = db.premium_meta.find_one({"_id": "ygs_controls"}) or {}
    return list((ctl.get("master") or {}).get("off") or []) + list(((ctl.get("books") or {}).get(a.id) or {}).get("off") or [])


def _ygs_gate(db, a, market: str, docs: list[dict]) -> list[dict]:
    """Gold scalping list entry switches (premium_meta _id "ygs_controls", the shape of "yg100_controls": {"master":
    {"off": [[from_t, to_t or None], ...]}, "books": {sid: {"off": [...]}}}): a trade this desk has not recorded yet is
    not taken when its entry falls inside an 'off' window of the master switch or of its own. Recorded trades always
    stay, so their stops, targets and forced exits run unchanged. No document means every switch is on."""
    if a.source != getattr(C, "YGS", None) or not docs:
        return docs
    wins = _ygs_windows(db, a)
    if not wins:
        return docs
    known = {d["_id"] for d in db.premium_trades.find({"book": f"{a.id}|{market}"}, {"_id": 1})}

    def off(t) -> bool:
        return any(w[0] <= t and (w[1] is None or t < w[1]) for w in wins)
    return [d for d in docs if d["_id"] in known or not off(d["entry_t"])]


def _ygs_idle_books(db, books: list) -> set:
    """(account id, market) of the gold scalping list books switched off right now (the master switch or their own)
    that have nothing left to manage - no trade still unsealed. They are not replayed at all and do not widen the replay
    window of the market's other books; replayed again from the cycle the switch is back on (entries inside the 'off'
    window stay refused by _ygs_gate). One read of the switches per call; when in doubt every book runs as usual."""
    ys = [(b[0], b[1]) for b in books if b[0].source == getattr(C, "YGS", None)]
    if not ys:
        return set()
    try:
        ctl = db.premium_meta.find_one({"_id": "ygs_controls"}) or {}
        now = time.time()

        def off(w) -> bool:
            return any(x[0] <= now and (x[1] is None or now < x[1]) for x in ((w or {}).get("off") or []))
        master = off(ctl.get("master"))
        own = ctl.get("books") or {}
        return {(a.id, mk) for a, mk in ys
                if (master or off(own.get(a.id)))
                and db.premium_trades.count_documents({"book": f"{a.id}|{mk}", "sealed": False}, limit=1) == 0}
    except Exception:  # noqa: BLE001
        return set()


'''


def _once(text: str, old: str, new: str, what: str) -> str:
    n = text.count(old)
    if n != 1:
        raise SystemExit(f"anchor {what}: found {n} times (need exactly 1)")
    return text.replace(old, new)


def patch(desk: Path, set_no: int, start: str, dockerfile: Path | None) -> None:
    import gsc_strategies as GS
    from datetime import datetime
    datetime.fromisoformat(start)                                 # "+00:00", not "Z" (fromisoformat on the desk)
    files = {n: desk / n for n in ("settings.py", "research.py", "catalog.py", "cycle.py", "segments.py")}
    raw = {n: p.read_bytes() for n, p in files.items()}
    first = b"YGS_STRATEGIES" not in raw["catalog.py"]
    if f"YGS_SET{set_no:02d} = (".encode() in raw["catalog.py"]:
        raise SystemExit(f"set {set_no} is already on this desk: refusing a second run")
    if first and set_no != 1:
        raise SystemExit("the source is not on this desk yet: add set 1 first")
    if not first and set_no == 1:
        raise SystemExit("set 1 is already on this desk")
    out = {}
    for n, b in raw.items():
        nl = "\r\n" if b.count(b"\r\n") > b.count(b"\n") // 2 else "\n"
        t = b.decode("utf-8")
        L = lambda s: s.replace("\n", nl)  # noqa: E731
        if n == "settings.py":
            if first:
                line = next(x for x in t.split(nl) if x.startswith("YG100_START_DATE = "))
                add = L(f"\n# Gold scalping list (catalog.YGS_STRATEGIES; backend/research/{PKG}): the owner's 100-video list of\n"
                        "# 10 Dec 2026, read in sets. Each set's books trade forward from that set's activation (PREMIUM_YGS_START_<set>),\n"
                        "# flat at the start, entering only on fresh bars like the other channel books; nothing before it is back-filled.\n"
                        "YGS_STARTS = {\n"
                        f"    1: int(datetime.fromisoformat(os.getenv(\"PREMIUM_YGS_START_1\", \"{start}\")).timestamp()),\n"
                        "}\n\n\n"
                        "def ygs_start(set_no: int):\n"
                        "    \"\"\"(start epoch, start date) of a gold scalping list set (the date as the other sources count it).\"\"\"\n"
                        "    t = YGS_STARTS.get(set_no) or YGS_STARTS[1]\n"
                        "    return t, min(datetime.fromtimestamp(t, IST).date(), datetime.fromtimestamp(t, timezone.utc).date())")
                t = _once(t, line, line + add, "settings YG100_START_DATE")
            else:
                close = L("    1: int(datetime.fromisoformat(os.getenv(\"PREMIUM_YGS_START_1\", ")
                k = t.index(close)
                end = t.index(nl + "}" + nl, k)
                t = t[:end] + nl + f"    {set_no}: int(datetime.fromisoformat(os.getenv(\"PREMIUM_YGS_START_{set_no}\", \"{start}\")).timestamp())," + t[end:]
        elif n == "research.py":
            if first:
                line = next(x for x in t.split(nl) if x.startswith("import g100_strategies as G100S"))
                add = L(f"\nsys.path.insert(0, str(RESEARCH / \"{PKG}\"))\n"
                        "import gsc_strategies as GSCS  # noqa: E402,F401  (adds the gold scalping list's strategies to YCS.STRATEGIES)")
                t = _once(t, line, line + add, "research g100 import")
        elif n == "catalog.py":
            if first:
                loop = L("for _sid, _name, _ch, _mkts in YG100_STRATEGIES:\n"
                         "    ACCOUNTS.append(_a(_sid, YG100, _name, _ch, *[(YC2_BOOK_MARKET.get(_m, _m), \"V0\") for _m in _mkts]))\n")
                t = _once(t, loop, loop + catalog_set_block(set_no, nl, True), "catalog YG100 loop")
            else:
                prev = max(k for k in range(1, set_no) if f"YGS_SET{k:02d} = (" in t)
                loop = L(f"for _sid, _name, _ch, _mkts in YGS_SET{prev:02d}:\n"
                         "    ACCOUNTS.append(_a(_sid, YGS, _name, _ch, *[(YC2_BOOK_MARKET.get(_m, _m), \"V0\") for _m in _mkts]))\n")
                t = _once(t, loop, loop + catalog_set_block(set_no, nl, False), f"catalog YGS set {prev} loop")
        elif first and n == "cycle.py":
            ys = L("    if a.source == getattr(C, \"YG100\", None):\n        return YG100_START_T, YG100_START_DATE\n")
            t = _once(t, ys, L("    if a.source == getattr(C, \"YGS\", None):            # gold scalping list: each set from its own start\n"
                               "        import settings as _ST\n"
                               "        return _ST.ygs_start(getattr(C, \"YGS_SET\", {}).get(a.id, 1))\n") + ys, "cycle _yc_start")
            fo = "getattr(C, \"YG50\", None), getattr(C, \"YG100\", None)) or not docs:"
            t = _once(t, fo, "getattr(C, \"YG50\", None), getattr(C, \"YG100\", None), getattr(C, \"YGS\", None)) or not docs:", "cycle _fresh_only tuple")
            v2 = "def _v2_gate(db, a, market: str, docs: list[dict]) -> list[dict]:"
            t = _once(t, v2, L(GATE) + v2, "cycle _v2_gate def")
            call = "    docs = _yg100_gate(db, a, market, docs)"
            t = _once(t, call, call + nl + "    docs = _ygs_gate(db, a, market, docs)", "cycle _save_book call")
            idle = "            | _yg100_idle_books(db, window if window is not None else mine))"
            t = _once(t, idle, "            | _yg100_idle_books(db, window if window is not None else mine)" + nl
                      + "            | _ygs_idle_books(db, window if window is not None else mine))   # and the gold scalping list's", "cycle idle")
        elif first and n == "segments.py":
            so = L("    if acct is not None and acct.source == getattr(C, \"YG100\", None):\n")
            t = _once(t, so, L("    if acct is not None and acct.source == getattr(C, \"YGS\", None):   # gold scalping list: its set's start\n"
                               "        import settings as _ST\n"
                               "        return datetime.fromtimestamp(_ST.ygs_start(getattr(C, \"YGS_SET\", {}).get(acct.id, 1))[0], timezone.utc)\n") + so,
                      "segments _start_of")
            tup = "getattr(C, \"YG50\", None), getattr(C, \"YG100\", None))"
            k = t.count(tup)
            if k < 2:
                raise SystemExit(f"anchor segments YG100 tuples: found {k} (need 2 or more)")
            t = t.replace(tup, "getattr(C, \"YG50\", None), getattr(C, \"YG100\", None), getattr(C, \"YGS\", None))")
        out[n] = t.encode("utf-8")
    df_new = None
    if dockerfile is not None:
        d = dockerfile.read_bytes()
        nl = "\r\n" if b"\r\n" in d else "\n"
        t = d.decode("utf-8")
        srcs = " ".join(f"backend/research/{PKG}/{f}" for f in GS.CODE_FILES)
        new_line = f"COPY {srcs} /app/backend/research/{PKG}/"
        if PKG in t:                                              # a later set: the COPY line lists the new modules too
            old = next(x for x in t.split(nl) if x.startswith(f"COPY backend/research/{PKG}/"))
            if old != new_line:
                t = _once(t, old, new_line, "Dockerfile gsc COPY")
                df_new = t.encode("utf-8")
        else:
            zl = next(x for x in t.split(nl) if x.startswith("COPY backend/research/youtube_gold_100_2026_12/"))
            t = _once(t, zl, zl + nl + new_line, "Dockerfile g100 COPY")
            df_new = t.encode("utf-8")
    for n, b in out.items():                                    # every anchor held: now write, via temp + replace
        if b == raw[n]:
            continue
        tmp = files[n].with_suffix(".py.gsctmp")
        tmp.write_bytes(b)
        os.replace(tmp, files[n])
    if df_new is not None:
        tmp = dockerfile.with_name(dockerfile.name + ".gsctmp")
        tmp.write_bytes(df_new)
        os.replace(tmp, dockerfile)
    print(f"set {set_no}: patched", ", ".join(n for n in out if out[n] != raw[n]), "+ Dockerfile" if df_new is not None else "")


if __name__ == "__main__":
    patch(Path(sys.argv[1]), int(sys.argv[2]), sys.argv[3], Path(sys.argv[4]) if len(sys.argv) > 4 else None)
