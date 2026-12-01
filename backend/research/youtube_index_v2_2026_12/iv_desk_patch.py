"""Adds the Index option buying Version 2 source (YCI2 = "youtube_index_v2") to a copy of the Premium paper desk:
catalog.py, cycle.py, settings.py, segments.py and research.py, plus the Dockerfile COPY line. Its anchors are chosen so
it works on a desk with or without Gold Version 2 (YCG2) and never touches a line the Gold Version 2 patch anchors on:
either can be applied first. Keeps each file's line endings, refuses a second run, and checks every anchor before
writing anything (all files or none).

The YCI2 books run in their own function (cycle._run_iv2): the recorded NIFTY option chain, the strategies' own
context (iv_opt.CONTEXT), at most two contracts open, new entries only on fresh minutes and inside the Version 2
switches (cycle._yci2_gate). Every other book runs exactly as before.

    python -I iv_desk_patch.py <premium-paper-service dir> <start ISO, e.g. 2026-12-01T05:30:00+00:00> [<Dockerfile.premium>]
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def catalog_block(nl: str) -> str:
    import iv_strategies as IS                                  # noqa: E402  (the registry is the source of truth)
    rows = "".join(f"    ({r.sid!r}, {r.name!r}, {r.chan!r}, {tuple(r.markets)!r}),{nl}" for r in IS._NEW)
    return (
        f"# Index option buying, Version 2 (backend/research/youtube_index_v2_2026_12, 1 Dec 2026): the owner's 100-channel{nl}"
        f"# list for NIFTY 50, Bank Nifty and Sensex option buying; the videos read from their captions, each complete method{nl}"
        f"# written as exact rules (iv_spec.py: E stated, I inferred, A assumed, each stated rule with its video time),{nl}"
        f"# checked for look-ahead and fills and backtested on the recorded chain, version v1. They trade from{nl}"
        f"# settings.YCI2_START_T, flat at the start, Rs 10 lakh each, on the app's recorded NIFTY option quotes (buys at the{nl}"
        f"# ask, sales at the bid) with simulated orders only, in their own run (cycle._run_iv2); new entries obey the{nl}"
        f"# Version 2 switches (cycle._yci2_gate), exits never do.{nl}"
        f"YCI2 = \"youtube_index_v2\"{nl}"
        f"YC_SOURCES = YC_SOURCES + (YCI2,){nl}"
        f"YCI2_STRATEGIES = ({nl}{rows}){nl}"
        f"for _sid, _name, _ch, _mkts in YCI2_STRATEGIES:{nl}"
        f"    ACCOUNTS.append(_a(_sid, YCI2, _name, _ch, *[(_m, \"V0\") for _m in _mkts])){nl}"
    )


RUN = '''

def _yci2_gate(db, a, market: str, docs: list[dict]) -> list[dict]:
    """Index option buying Version 2 entry switches (premium_meta _id "yci2_controls": {"master": {"off": [[from_t,
    to_t or None], ...]}, "books": {sid: {"off": [...]}}}): a trade this desk has not recorded yet is not taken when its
    entry falls inside an 'off' window of the master switch or of its own. Recorded trades always stay, so their stops,
    targets and forced exits run unchanged. No document means every switch is on."""
    if a.source != getattr(C, "YCI2", None) or not docs:
        return docs
    ctl = db.premium_meta.find_one({"_id": "yci2_controls"}) or {}
    wins = list((ctl.get("master") or {}).get("off") or []) + list(((ctl.get("books") or {}).get(a.id) or {}).get("off") or [])
    if not wins:
        return docs
    known = {d["_id"] for d in db.premium_trades.find({"book": f"{a.id}|{market}"}, {"_id": 1})}

    def off(t) -> bool:
        return any(w[0] <= t and (w[1] is None or t < w[1]) for w in wins)
    return [d for d in docs if d["_id"] in known or not off(d["entry_t"])]


def _iv2_fresh(db, a, market: str, docs: list[dict]) -> list[dict]:
    """Like the channel books: a trade this desk has not recorded before is taken only if its entry minute is recent
    (settings.YC2_LATE_S for the index group); quotes that arrive late feed indicators and exits, never new entries."""
    if not docs:
        return docs
    known = {d["_id"] for d in db.premium_trades.find({"book": f"{a.id}|{market}"}, {"_id": 1})}
    late = time.time() - YC2_LATE_S.get(C.MONEY[market].group, 1200)
    return [d for d in docs if d["entry_t"] >= late or d["_id"] in known]


def _run_iv2(db, books, live_day, final, errors: dict, touched: set) -> tuple[int, int | None]:
    """The Index option buying Version 2 books (source youtube_index_v2) on the recorded NIFTY option chain: the
    strategies' own context (iv_opt.CONTEXT: which contracts each one watches, and for the index-chart rules when each
    position opens and closes, using only the snapshots known at each minute) over the chain from two weeks before the
    books' first unsealed day (indicator history), each picked contract-day run through the channel books' engine,
    at most MONEY.max_open contracts at once, new entries only on fresh minutes and inside the Version 2 switches. Buys
    fill at the recorded ask, sales at the bid. With no chain at all nothing is replayed (a missing file never erases a
    book). Returns (documents written, the time of the last recorded snapshot)."""
    import iv_opt as IV
    import ze_opt as O
    first = min(b[3] for b in books)
    try:
        days = O.load_days(since=first - timedelta(days=14))
    except Exception as exc:  # noqa: BLE001
        log.exception("option chain (index v2)")
        errors["feed NIFTY_OPT"] = str(exc)[:200]
        return 0, None
    if not days:
        errors["feed NIFTY_OPT"] = f"no recorded option chain since {first - timedelta(days=14)} in {O.CHAIN_DIR}"
        return 0, None
    last_t = int(days[-1].t[-1]) if len(days[-1].t) else None
    ctx, picks = IV.CONTEXT(days)
    pool = [m for m in O.pool_of(days, picks) if m.chain_date >= first.isoformat()]
    caches = {id(m): {} for m in pool}
    n_docs = 0
    for a, market, v, start in books:
        try:
            docs = []
            for m in pool:
                if m.chain_date < start.isoformat():
                    continue
                tr, _ = R.run_yc(a.id, market, m, caches[id(m)], {"ctx": ctx}, since_t=_yc_start(a)[0])
                docs += [d for d in R.yc_docs(tr, m, a.id, market, False, live_day) if d["date"] >= start.isoformat()]
            docs = _iv2_fresh(db, a, market, R.take_slots(docs, C.MONEY[market].max_open))
            docs = _yci2_gate(db, a, market, docs)
            n_docs += L.persist(db, a.id, market, docs, start.isoformat(), final, False)
            touched.add(a.id)
        except Exception as exc:  # noqa: BLE001 - one broken book must not stop the others
            log.exception("%s %s", a.id, market)
            errors[f"{a.id}|{market}"] = str(exc)[:200]
    return n_docs, last_t

'''


def _once(text: str, old: str, new: str, what: str) -> str:
    n = text.count(old)
    if n != 1:
        raise SystemExit(f"anchor {what}: found {n} times (need exactly 1)")
    return text.replace(old, new)


def patch(desk: Path, start: str, dockerfile: Path | None) -> None:
    files = {n: desk / n for n in ("settings.py", "research.py", "catalog.py", "cycle.py", "segments.py")}
    raw = {n: p.read_bytes() for n, p in files.items()}
    if any(b"YCI2" in b for b in raw.values()):
        raise SystemExit("already patched (YCI2 found): refusing a second run")
    out = {}
    for n, b in raw.items():
        nl = "\r\n" if b.count(b"\r\n") > b.count(b"\n") // 2 else "\n"
        t = b.decode("utf-8")
        L = lambda s: s.replace("\n", nl)  # noqa: E731
        if n == "settings.py":
            line = next(x for x in t.split(nl) if x.startswith("YC5_START_DATE = "))
            add = L("\n# Index option buying, Version 2 (catalog.YCI2_STRATEGIES; backend/research/youtube_index_v2_2026_12): the\n"
                    "# owner's 100-channel index option-buying list. The books trade forward from their activation, flat at the start,\n"
                    "# entering only on fresh minutes like the other channel books; nothing before it is back-filled.\n"
                    f"YCI2_START_T = int(datetime.fromisoformat(os.getenv(\"PREMIUM_YCI2_START\", \"{start}\")).timestamp())\n"
                    "YCI2_START_DATE = min(datetime.fromtimestamp(YCI2_START_T, IST).date(), datetime.fromtimestamp(YCI2_START_T, timezone.utc).date())")
            t = _once(t, line, line + add, "settings YC5_START_DATE")
        elif n == "research.py":
            line = next(x for x in t.split(nl) if x.startswith("import zg_strategies as ZGS"))
            add = L("\nsys.path.insert(0, str(RESEARCH / \"youtube_index_v2_2026_12\"))\n"
                    "import iv_strategies as IVS  # noqa: E402,F401  (adds the Index option buying Version 2 strategies to YCS.STRATEGIES)")
            t = _once(t, line, line + add, "research zg import")
        elif n == "catalog.py":
            by = "BY_ID = {a.id: a for a in ACCOUNTS}"
            t = _once(t, by, catalog_block(nl) + by, "catalog BY_ID")
        elif n == "cycle.py":
            imp = "from settings import YC5_START_DATE, YC5_START_T  # noqa: E402"
            t = _once(t, imp, imp + nl + "from settings import YCI2_START_DATE, YCI2_START_T  # noqa: E402", "cycle import")
            ys = "def _yc_start(a) -> tuple[int, date]:" + nl
            t = _once(t, ys, ys + L("    if a.source == getattr(C, \"YCI2\", None):\n        return YCI2_START_T, YCI2_START_DATE\n"),
                      "cycle _yc_start")
            ib = "    books = [(a, mk, v, _from(db, a, mk)) for a, mk, v in C.books_in(\"index\")]" + nl
            t = _once(t, ib, ib + L("    iv_books = [b for b in books if b[0].source == getattr(C, \"YCI2\", None)]   # Version 2: _run_iv2\n"
                                    "    books = [b for b in books if b[0].source != getattr(C, \"YCI2\", None)]\n"), "cycle run_index books")
            call = "        n_docs += n_opt" + nl
            t = _once(t, call, call + L("    if iv_books:                      # the Version 2 books must never stop the others\n"
                                        "        try:\n"
                                        "            n_iv, iv_to = _run_iv2(db, iv_books, mk[\"NIFTY\"][1], final, errors, touched)\n"
                                        "            n_docs += n_iv\n"
                                        "            opt_to = opt_to or iv_to\n"
                                        "        except Exception as exc:  # noqa: BLE001\n"
                                        "            log.exception(\"index v2\")\n"
                                        "            errors[\"index v2\"] = str(exc)[:200]\n"), "cycle run_index call")
            sec = "# ── NSE stocks, intraday"
            k = t.count(sec)
            if k != 1:
                raise SystemExit(f"anchor cycle NSE section: found {k} times")
            t = t.replace(sec, L(RUN.lstrip("\n")) + nl + sec)
        elif n == "segments.py":
            imp = "from settings import YC5_START_T  # noqa: E402"
            t = _once(t, imp, imp + nl + "from settings import YCI2_START_T  # noqa: E402", "segments import")
            so = "def _start_of(mk: str, acct=None) -> datetime:" + nl
            t = _once(t, so, so + L("    if acct is not None and acct.source == getattr(C, \"YCI2\", None):\n"
                                    "        return datetime.fromtimestamp(YCI2_START_T, timezone.utc)\n"), "segments _start_of")
            tup = "getattr(C, \"YC2\", None), getattr(C, \"YC3\", None),"
            k = t.count(tup)
            if k < 2:
                raise SystemExit(f"anchor segments YC tuples: found {k} (need 2 or more)")
            t = t.replace(tup, "getattr(C, \"YC2\", None), getattr(C, \"YCI2\", None), getattr(C, \"YC3\", None),")
        out[n] = t.encode("utf-8")
    df_new = None
    if dockerfile is not None:
        d = dockerfile.read_bytes()
        if b"youtube_index_v2_2026_12" not in d:
            nl = "\r\n" if b"\r\n" in d else "\n"
            t = d.decode("utf-8")
            zl = next(x for x in t.split(nl) if x.startswith("COPY backend/research/youtube_gold_2026_11/"))
            t = _once(t, zl, zl + nl + "COPY backend/research/youtube_index_v2_2026_12/iv_opt.py "
                      "backend/research/youtube_index_v2_2026_12/iv_strategies.py /app/backend/research/youtube_index_v2_2026_12/",
                      "Dockerfile zg COPY")
            df_new = t.encode("utf-8")
    for n, b in out.items():                                    # every anchor held: now write, via temp + replace
        tmp = files[n].with_suffix(".py.ivtmp")
        tmp.write_bytes(b)
        os.replace(tmp, files[n])
    if df_new is not None:
        tmp = dockerfile.with_name(dockerfile.name + ".ivtmp")
        tmp.write_bytes(df_new)
        os.replace(tmp, dockerfile)
    print("patched:", ", ".join(out), "+ Dockerfile" if df_new is not None else "")


if __name__ == "__main__":
    patch(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]) if len(sys.argv) > 3 else None)
