"""Adds the Version 2 books (source youtube_v2 = catalog.YC6) to the Premium paper desk's files in a folder:
catalog, settings, cycle, segments, runner, research and (optionally) docker/Dockerfile.premium. Every edit is anchored
on a line the desk has today and the script refuses to run twice. LF line endings are kept.

    python -I v2_desk_patch.py <premium-paper-service dir> <start ISO, e.g. 2026-12-02T03:30:00+00:00> [Dockerfile]

The accounts come from v2_strategies (one Rs 10 lakh account per coded strategy; option sellers hold NIFTY_OPTS)."""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import v2_strategies as VS  # noqa: E402


def _edit(path: Path, pairs: list[tuple[str, str]], marker: str) -> None:
    s = path.read_bytes().decode("utf-8")
    if marker in s:
        raise SystemExit(f"{path.name}: already patched ({marker!r} found)")
    for old, new in pairs:
        n = s.count(old)
        if n != 1:
            raise SystemExit(f"{path.name}: anchor found {n} times: {old[:80]!r}")
        s = s.replace(old, new)
    path.write_bytes(s.encode("utf-8"))
    print("patched", path.name)


def _book_markets(rec) -> tuple:
    if "NIFTY_OPT" in rec.markets:
        return ("NIFTY_OPTS",) if rec.sid in VS.SELL_BOOK else ("NIFTY_OPT",)
    return tuple(rec.markets)


def catalog_block() -> str:
    rows = []
    for sid in VS.NEW:
        rec = VS.YS.STRATEGIES[sid]
        rows.append(f"    ({sid!r}, {rec.name!r}, {rec.chan!r}, {_book_markets(rec)!r}),")
    return (
        "# Version 2 (backend/research/youtube_v2_2026_11, 29 Nov - 1 Dec 2026): the owner's 100-channel Indian list\n"
        "# (list G; batch 1 = channels 1-25), each video read from its captions with the Trading Video Lab and every\n"
        "# complete method written as exact rules (cards/<video>.txt: E stated in the video with its time, A assumed),\n"
        "# checked for look-ahead and fills, version v1, not backtested (the owner asked for no backtests). Rs 10 lakh each,\n"
        "# flat at settings.YC6_START_T, on the desk's own feeds; option books on the recorded NIFTY chain (NIFTY_OPT bought,\n"
        "# NIFTY_OPTS sold with a margin near SPAN). New entries obey the Version 2 switches (cycle._v2_gate); exits never do.\n"
        "YC6 = \"youtube_v2\"\n"
        "YC_SOURCES = YC_SOURCES + (YC6,)\n"
        "MONEY[\"NIFTY_OPTS\"] = Money(\"index\", margin=20.0, lot=65, max_open=2)   # sold options: about 20x the premium (~SPAN)\n"
        "LABEL[\"NIFTY_OPTS\"] = \"Nifty options sold (recorded quotes)\"\n"
        "YC6_STRATEGIES = (\n" + "\n".join(rows) + "\n)\n"
        "for _sid, _name, _ch, _mkts in YC6_STRATEGIES:\n"
        "    ACCOUNTS.append(_a(_sid, YC6, _name, _ch, *[(YC2_BOOK_MARKET.get(_m, _m), \"V0\") for _m in _mkts]))\n")


GATE = '''

def _v2_gate(db, a, market: str, docs: list[dict]) -> list[dict]:
    """Version 2 entry switches (premium_meta _id "v2_controls", the same shape as "ycg2_controls": {"master": {"off":
    [[from_t, to_t or None], ...]}, "books": {sid: {"off": [...]}}}): a trade this desk has not recorded yet is not taken
    when its entry falls inside an 'off' window of the master switch or of its own. Recorded trades always stay, so their
    stops, targets and forced exits (15:10 for Indian intraday) run unchanged. No document means every switch is on."""
    if a.source != getattr(C, "YC6", None) or not docs:
        return docs
    ctl = db.premium_meta.find_one({"_id": "v2_controls"}) or {}
    wins = list((ctl.get("master") or {}).get("off") or []) + list(((ctl.get("books") or {}).get(a.id) or {}).get("off") or [])
    if not wins:
        return docs
    known = {d["_id"] for d in db.premium_trades.find({"book": f"{a.id}|{market}"}, {"_id": 1})}

    def off(t) -> bool:
        return any(w[0] <= t and (w[1] is None or t < w[1]) for w in wins)
    return [d for d in docs if d["_id"] in known or not off(d["entry_t"])]
'''

V2_CONTEXT = '''    ctx, picks = X9.CONTEXT(days)
    try:                                                      # the Version 2 option books (v2_opt.CONTEXT)
        import v2_opt as V2O
        c2, p2 = V2O.CONTEXT(days)
        ctx.update(c2)
        for _d, _ks in p2.items():
            picks.setdefault(_d, set()).update(_ks)
    except Exception as exc:  # noqa: BLE001 - the Version 2 context must never stop the other option books
        log.exception("v2 option context")
        errors["v2 option context"] = str(exc)[:200]
'''


def main(folder: str, start_iso: str, dockerfile: str | None = None) -> None:
    d = Path(folder)
    _edit(d / "catalog.py", [("BY_ID = {a.id: a for a in ACCOUNTS}\n", catalog_block() + "BY_ID = {a.id: a for a in ACCOUNTS}\n")],
          'YC6 = "youtube_v2"')
    s_anchor = [ln for ln in (d / "settings.py").read_text(encoding="utf-8").splitlines() if ln.startswith("YCG2_START_DATE")][0]
    _edit(d / "settings.py", [(s_anchor + "\n", s_anchor + "\n"
          "# Version 2 (catalog.YC6_STRATEGIES; backend/research/youtube_v2_2026_11): the owner's 100-channel Indian list,\n"
          "# flat until this minute, then every book trades forward on real data (no backtests, the owner's instruction).\n"
          f"YC6_START_T = int(datetime.fromisoformat(os.getenv(\"PREMIUM_YC6_START\", \"{start_iso}\")).timestamp())\n"
          "YC6_START_DATE = min(datetime.fromtimestamp(YC6_START_T, IST).date(), datetime.fromtimestamp(YC6_START_T, timezone.utc).date())\n")],
          "YC6_START_T")
    _edit(d / "cycle.py", [
        ("from settings import YCG2_START_DATE, YCG2_START_T  # noqa: E402\n",
         "from settings import YCG2_START_DATE, YCG2_START_T  # noqa: E402\nfrom settings import YC6_START_DATE, YC6_START_T  # noqa: E402\n"),
        ("def _yc_start(a) -> tuple[int, date]:\n",
         "def _yc_start(a) -> tuple[int, date]:\n    if a.source == getattr(C, \"YC6\", None):\n        return YC6_START_T, YC6_START_DATE\n"),
        ('getattr(C, "YC5", None), getattr(C, "YCG2", None)) or not docs:\n        return docs\n    known',
         'getattr(C, "YC5", None), getattr(C, "YCG2", None), getattr(C, "YC6", None)) or not docs:\n        return docs\n    known'),
        ("\n\ndef _save_book(db, a, market, trades, m, overnight, start, final, live_day):\n",
         GATE + "\n\ndef _save_book(db, a, market, trades, m, overnight, start, final, live_day):\n"),
        ("    docs = _ycg2_gate(db, a, market, docs)\n",
         "    docs = _ycg2_gate(db, a, market, docs)\n    docs = _v2_gate(db, a, market, docs)\n"),
        ('    opt_books = [b for b in books if b[1] == "NIFTY_OPT"]',
         '    opt_books = [b for b in books if b[1] in ("NIFTY_OPT", "NIFTY_OPTS")]'),
        ('    books = [b for b in books if b[1] != "NIFTY_OPT"]', '    books = [b for b in books if b[1] not in ("NIFTY_OPT", "NIFTY_OPTS")]'),
        ("    ctx, picks = X9.CONTEXT(days)\n", V2_CONTEXT),
        ("            docs = _fresh_only(db, a, market, R.take_slots(docs, C.MONEY[market].max_open))\n",
         "            docs = _v2_gate(db, a, market, _fresh_only(db, a, market, R.take_slots(docs, C.MONEY[market].max_open)))\n"),
        ("            docs = _fresh_only(db, a, mk, R.take_slots(collected[(a.id, mk)], C.MONEY[mk].max_open))\n",
         "            docs = _v2_gate(db, a, mk, _fresh_only(db, a, mk, R.take_slots(collected[(a.id, mk)], C.MONEY[mk].max_open)))\n"),
        ('            docs = _fresh_only(db, a, "NSED", R.take_slots(collected[a.id], C.MONEY["NSED"].max_open))\n',
         '            docs = _v2_gate(db, a, "NSED", _fresh_only(db, a, "NSED", R.take_slots(collected[a.id], C.MONEY["NSED"].max_open)))\n'),
    ], "_v2_gate")
    seg = (d / "segments.py").read_text(encoding="utf-8")
    feed_line = [ln for ln in seg.splitlines() if ln.startswith("FEED_OF = ")][0]
    _edit(d / "segments.py", [
        (feed_line + "\n", feed_line + "\nSEGMENT[\"NIFTY_OPTS\"] = \"in_options\"          # Version 2's sold option books\n"
         "FEED_OF[\"NIFTY_OPTS\"] = \"NIFTY_OPT\"\n"),
        ("from settings import YCG2_START_T  # noqa: E402\n", "from settings import YCG2_START_T  # noqa: E402\nfrom settings import YC6_START_T  # noqa: E402\n"),
        ("def _start_of(mk: str, acct=None) -> datetime:\n",
         "def _start_of(mk: str, acct=None) -> datetime:\n    if acct is not None and acct.source == getattr(C, \"YC6\", None):\n"
         "        return datetime.fromtimestamp(YC6_START_T, timezone.utc)\n"),
        ('    yc2 = a.source in (getattr(C, "YC2", None), getattr(C, "YC3", None), getattr(C, "YC4", None), getattr(C, "YC5", None), getattr(C, "YCG2", None))',
         '    yc2 = a.source in (getattr(C, "YC2", None), getattr(C, "YC3", None), getattr(C, "YC4", None), getattr(C, "YC5", None), getattr(C, "YCG2", None), getattr(C, "YC6", None))'),
        ('            if a.source in (getattr(C, "YC2", None), getattr(C, "YC3", None), getattr(C, "YC4", None), getattr(C, "YC5", None), getattr(C, "YCG2", None)):',
         '            if a.source in (getattr(C, "YC2", None), getattr(C, "YC3", None), getattr(C, "YC4", None), getattr(C, "YC5", None), getattr(C, "YCG2", None), getattr(C, "YC6", None)):'),
    ], "YC6_START_T")
    _edit(d / "runner.py", [
        ('        sym = m.name if market in ("NSE15", "NSE5", "NSED", "NIFTY_OPT") else market',
         '        sym = m.name if market in ("NSE15", "NSE5", "NSED", "NIFTY_OPT", "NIFTY_OPTS") else market'),
        ('POOLS = {"NSE15", "NSE5", "NSED", "MIRROR15", "VWAP", "NIFTY_OPT"}', 'POOLS = {"NSE15", "NSE5", "NSED", "MIRROR15", "VWAP", "NIFTY_OPT", "NIFTY_OPTS"}'),
        ('YC_RULES_MARKET = {"XAUTUSD": "XAUUSD"}', 'YC_RULES_MARKET = {"XAUTUSD": "XAUUSD", "NIFTY_OPTS": "NIFTY_OPT"}'),
    ], '"NIFTY_OPTS"')
    res = (d / "research.py").read_text(encoding="utf-8")
    anchor = [ln for ln in res.splitlines() if ln.startswith("import gv_strategies as GVS")][0]
    _edit(d / "research.py", [(anchor + "\n", anchor + "\n"
          "sys.path.insert(0, str(RESEARCH / \"youtube_v2_2026_11\"))\n"
          "import v2_strategies as V2S  # noqa: E402,F401  (adds the Version 2 strategies to YCS.STRATEGIES)\n")], "v2_strategies")
    if dockerfile:
        df = Path(dockerfile)
        line = [ln for ln in df.read_text(encoding="utf-8").splitlines() if "youtube_gold_v2_2026_11/gv_gold.py" in ln][0]
        _edit(df, [(line + "\n", line + "\nCOPY backend/research/youtube_v2_2026_11/v2_strategies.py backend/research/youtube_v2_2026_11/v2_india.py "
                    "backend/research/youtube_v2_2026_11/v2_gold.py backend/research/youtube_v2_2026_11/v2_opt.py "
                    "/app/backend/research/youtube_v2_2026_11/\n")], "youtube_v2_2026_11")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
