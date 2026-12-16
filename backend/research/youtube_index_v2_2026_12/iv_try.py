"""Checks of ONE Version 2 strategy on the recorded NIFTY chain, before it joins the others (counts only: nothing here
measures performance): the strategy's code is either a registered sid or a batch-3 snippet file (the code of one
strategy, run under the head of iv_b3.py; how a snippet is written: the head of iv_b3.py).

1. Smoke: legs or picks the context makes, signals, trades, exit reasons, entries by hour, per-day counts.
2. Determinism: the context built twice is identical.
3. Fills: every buy at or above the recorded ask of its entry minute, every sale at or below the bid of its exit minute,
   costs charged, nothing traded on the previous session's warm-up quotes (iv_checks.fills).
4. Look-ahead: the chain cut at random minutes (and at --at clock times on every day) as the desk sees it live; every
   signal and closed trade of the cut day known before the cut must equal the full run's, and each day's decisions built
   without the later days must equal the full walk's (iv_checks' rules).

    python -X utf8 -I iv_try.py <snippet.py | SID> [--cuts 40] [--seed 11] [--at 09:22,09:47] [--out file.json] [--legs 12]
                                [--head D:/tmp/iv2/s01/s01_head.py]
--head: a set snippet of the 20-set plan (13 Dec 2026) runs under its set's head (sNN_head.py), as a stand-in set
module that iv_opt.set_modules() returns with the real ones; without it, a batch-3 snippet under iv_b3's head.
"""

from __future__ import annotations

import json
import os
import random
import re
import sys
import time
import types
from collections import Counter
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ.setdefault("ZE_OPTCHAIN_DIR", "D:/intraday_ai_data/optchain_iv2")
HEAD = Path(os.getenv("IV_B3_HEAD") or "D:/tmp/iv2/b3/b3_head.py")


def _arg(argv, name, default=None):
    if name in argv:
        k = argv.index(name)
        return argv[k + 1] if k + 1 < len(argv) else default
    return default


def load_snippet(path: Path, head_path: Path = HEAD):
    """The snippet run under the head of iv_b3.py as a module named iv_b3 (so iv_opt.CONTEXT finds its context
    function), or under a set's head (sNN_head.py) as the module iv_try_set (main() adds it to iv_opt.set_modules; the
    real iv_b3, which a set head imports from, stays): (module, sid, META). Its own top-level names must carry the
    strategy's prefix."""
    src = path.read_text(encoding="utf-8")
    metas = re.findall(r"^META_([A-Z0-9]+)\s*=", src, re.M)
    if len(metas) != 1:
        raise SystemExit(f"{path.name}: needs exactly one META_<SID> dict, found {metas}")
    P = metas[0]
    p = P.lower()
    own = re.findall(r"^(?:def|class)\s+(\w+)|^(\w+)\s*(?:,\s*\w+\s*)*=", src, re.M)
    names = {a or b for a, b in own}
    stray = sorted(n for n in names if not (n.startswith(f"_{p}") or n.startswith(p) or n.startswith(P) or n == f"META_{P}"))
    if stray:
        raise SystemExit(f"{path.name}: top-level names without the prefix {p}: {stray}")
    head = head_path.read_text(encoding="utf-8")
    name = "iv_try_set" if re.fullmatch(r"s\d\d_head\.py", head_path.name) else "iv_b3"
    mod = types.ModuleType(name)
    mod.__file__ = str(path)
    sys.modules[name] = mod
    exec(compile(head, str(head_path), "exec"), mod.__dict__)      # separately, so tracebacks give the snippet's own lines
    exec(compile(src, str(path), "exec"), mod.__dict__)
    meta = mod.__dict__[f"META_{P}"]
    sid = meta["sid"]
    if sid.replace("-", "").upper() != P:
        raise SystemExit(f"{path.name}: META sid {sid} does not match META_{P}")
    for need in (f"_{p}_ctx", p, f"{p}_x"):
        if need not in mod.__dict__:
            raise SystemExit(f"{path.name}: missing {need}")
    mod.CTX_FN = {sid: mod.__dict__[f"_{p}_ctx"]}
    return mod, sid, meta, p


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    argv = sys.argv[1:]
    if not argv:
        raise SystemExit(__doc__)
    target = argv[0]
    cuts = int(_arg(argv, "--cuts", 40))
    seed = int(_arg(argv, "--seed", 11))
    at = [x for x in (_arg(argv, "--at", "") or "").split(",") if x]
    n_legs = int(_arg(argv, "--legs", 12))
    snippet = Path(target) if target.endswith(".py") else None
    head_path = Path(_arg(argv, "--head") or HEAD)
    import iv_strategies as IS  # noqa: E402  (sets the import paths; registers the coded books)
    import iv_checks as C
    import iv_opt as OP
    import yc_strategies as YS
    import ze_opt as O
    if snippet is not None:
        mod, sid, meta, p = load_snippet(snippet, head_path)
        if sid in YS.STRATEGIES:
            raise SystemExit(f"{sid} is already registered: pick another id")
        if mod.__name__ == "iv_try_set":                           # a set snippet: one more set module for CONTEXT
            _real_sets = OP.set_modules
            OP.set_modules = lambda: [*_real_sets(), mod]
        lim = {"L3": IS.L3, "FREE": IS.FREE}[meta.get("limits", "L3")]
        rec = IS._r(sid, meta["name"], mod.__dict__[p], mod.__dict__[f"{p}_x"], IS.NIFTY, tuple(meta.get("tfs", (1,))), lim,
                    meta["chan"], meta["video"])
        rec.version = "v1"
        YS.STRATEGIES[sid] = rec
    else:
        sid = target
        if sid not in YS.STRATEGIES:
            raise SystemExit(f"{sid} is not registered")
    t0 = time.time()
    days = O.load_days()
    span = f"{days[0].date} to {days[-1].date} ({len(days)} recorded sessions)"
    print("chain:", span, f"[{time.time() - t0:.1f} s]", flush=True)

    # 1-2. context twice, smoke
    t0 = time.time()
    ctx1, picks1 = OP.CONTEXT(days, only={sid})
    t_ctx = time.time() - t0
    ctx2, _ = OP.CONTEXT(days, only={sid})
    def canon(x):
        if isinstance(x, dict):
            return {repr(k): canon(v) for k, v in x.items()}
        if isinstance(x, (list, tuple)):
            return [canon(v) for v in x]
        return x
    same = json.dumps(canon(ctx1.get(sid)), sort_keys=True, default=str) == json.dumps(canon(ctx2.get(sid)), sort_keys=True, default=str)
    mine = ctx1.get(sid) or {}
    n_legs_all = sum(len(v) if isinstance(v, list) else 1 for d in mine.values() for v in d.values())
    print(f"{sid}: context {t_ctx:.1f} s, {len(mine)} days with legs or picks, {n_legs_all} legs/picks; deterministic: {same}")
    shown = 0
    for date in sorted(mine):
        for key, v in mine[date].items():
            for leg in (v if isinstance(v, list) else [v]):
                if shown >= n_legs:
                    break
                if isinstance(leg, dict) and "t" in leg:
                    tin = time.strftime("%H:%M", time.gmtime(int(leg["t"]) + 19800))
                    tout = "-" if leg.get("t_out") is None else time.strftime("%H:%M", time.gmtime(int(leg["t_out"]) + 19800))
                    extra = {k: (round(x, 3) if isinstance(x, float) else x) for k, x in leg.items() if k not in ("t", "t_out")}
                    print(f"  {date} {tin}->{tout} {O.contract_name(key)} {extra}")
                else:
                    print(f"  {date} pick {O.contract_name(key)} {v}")
                shown += 1
    fs, ft, raw, _ = C.book(days, sid)
    reasons = Counter(t[6] for t in ft)
    per_day = Counter(t[1] for t in ft)
    hours = Counter(time.strftime("%H", time.gmtime(t[2] + 19800)) for t in ft)
    cps = Counter(t[0][-2:] for t in ft)
    late = [t for t in ft if time.gmtime(t[2] + 19800).tm_hour * 60 + time.gmtime(t[2] + 19800).tm_min >= 15 * 60 + 1]
    print(f"{sid}: {len(fs)} signals, {len(ft)} trades on {len(per_day)} of {len(days)} days (max {max(per_day.values()) if per_day else 0} a day); "
          f"exits {dict(reasons)}; entries by hour {dict(sorted(hours.items()))}; {dict(cps)}; entries after 15:00: {len(late)}")

    # 3. fills
    n_fill, fb = C.fills(raw)
    print(f"fills: {n_fill} trades, {len(fb)} problems {fb[:2] if fb else ''}")

    # 4. look-ahead
    rnd = random.Random(seed)
    plan = []
    for di, day in enumerate(days):
        for hm in at:
            h, mi = (int(x) for x in hm.split(":"))
            i = O.at_minute(day, h * 60 + mi)
            if i > 0:
                plan.append((di, int(day.t[i]) + 30))
    for _ in range(cuts):
        di = rnd.randrange(len(days))
        day = days[di]
        lo, hi = int(day.t[0]) + 5 * 60, int(day.t[-1]) - 5 * 60
        plan.append((di, rnd.randrange(lo, hi)))
    bad, n_pend = [{"day": d, "cut": "later days dropped"} for d in C.later_days(days, sid)], 0
    t0 = time.time()
    for di, cut_t in plan:
        day = days[di]
        cdays = days[:di] + [C.cut_day(day, cut_t)]
        lim_t = cut_t - 60
        cs, ct, _, cp = C.book(cdays, sid, day.date, since=day.date)
        n_pend += len(cp)
        orphan = {q for q in cp if not any(t[0] == q[0] and t[1] == q[1] and t[2] == q[2] and t[4] == q[3] for t in ft)}
        pend = {(q[0], q[1], q[2]) for q in cp}
        want_s = {s[:6] for s in fs if s[6] is not None and s[6] < lim_t and s[1] == day.date}
        got_s = {s[:6] for s in cs if s[6] is not None and s[6] < lim_t}
        want_t = {t for t in ft if t[3] < lim_t and t[1] == day.date and (t[0], t[1], t[2]) not in pend}
        got_t = {t for t in ct if t[3] < lim_t}
        if orphan or want_s != got_s or want_t != got_t:
            bad.append({"day": day.date, "cut": time.strftime("%H:%M", time.gmtime(cut_t + 19800)),
                        "signals_only_full": [list(map(str, x)) for x in sorted(want_s - got_s)[:3]],
                        "signals_only_cut": [list(map(str, x)) for x in sorted(got_s - want_s)[:3]],
                        "trades_only_full": [list(map(str, x)) for x in sorted(want_t - got_t)[:3]],
                        "trades_only_cut": [list(map(str, x)) for x in sorted(got_t - want_t)[:3]],
                        "orphan_pending": [list(map(str, x)) for x in sorted(orphan)[:3]]})
    print(f"look-ahead: {len(plan)} cuts in {time.time() - t0:.0f} s, {len(bad)} differ" + (f": {bad[:2]}" if bad else " - ok"))
    out = {"sid": sid, "chain": span, "context_s": round(t_ctx, 2), "deterministic": same, "legs": n_legs_all,
           "signals": len(fs), "trades": len(ft), "days_traded": len(per_day), "max_a_day": max(per_day.values()) if per_day else 0,
           "reasons": dict(reasons), "by_hour": dict(sorted(hours.items())), "sides": dict(cps), "after_1500": len(late),
           "fill_problems": len(fb), "cuts": len(plan), "seed": seed, "at": at, "lookahead_ok": not bad, "pending_at_cut": n_pend,
           "differs": bad[:5]}
    dest = _arg(argv, "--out")
    if dest:
        Path(dest).write_text(json.dumps(out, indent=1), encoding="utf-8")
        print("written", dest)
    ok = same and not fb and not bad
    print("RESULT:", "PASS" if ok else "FAIL")


if __name__ == "__main__":
    main()
