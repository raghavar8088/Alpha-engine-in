"""The export process: python -m app.services.strategy_export.worker <job id>

Started by jobs.kick(); never by the web process' own event loop. It lowers its own priority, offers itself first to
the kernel's out-of-memory killer and caps its address space, reads the job, builds the file and records the result.
"""

from __future__ import annotations

import asyncio
import logging
import os
import sys
import time
import traceback

from . import jobs, sheets, sources, spec, writers

# the address-space cap: the biggest real export (848 Premium accounts, 22,692 trades, full report) peaked at
# 311 MB virtual / 216 MB resident on the box (8 Dec 2026); the backend container is 3 GiB with ~1 GiB in use
MEM_CAP_MB = int(os.getenv("STRATEGY_EXPORT_MEM_MB", "1536"))
PHASES = {"read": (2, 55), "build": (55, 62), "write": (62, 99)}


class Cancelled(Exception):
    pass


def _protect() -> None:
    try:
        os.nice(10)                      # Linux: below the web process
    except (AttributeError, OSError):
        pass
    try:                                 # Linux: run only on CPU time no other process wants (trading always first)
        os.sched_setscheduler(0, os.SCHED_IDLE, os.sched_param(0))
    except (AttributeError, OSError):
        pass
    try:
        with open("/proc/self/oom_score_adj", "w") as fh:
            fh.write("1000")             # the first process the kernel kills when memory runs out
    except OSError:
        pass
    try:
        import resource
        cap = MEM_CAP_MB * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_AS, (cap, cap))
    except (ImportError, ValueError, OSError):
        pass


def main(jid: str) -> int:
    _protect()
    logging.basicConfig(level=logging.WARNING)
    m = jobs.read(jid)
    if not m:
        return 2
    cancel_flag = jobs.meta_path(jid)[:-5] + ".cancel"
    last = [0.0]

    def check() -> None:
        if os.path.exists(cancel_flag):
            raise Cancelled()

    def progress(stage: str, phase: str, done: int, total: int | None) -> None:
        check()
        now = time.time()
        if now - last[0] < 0.7 and not (total and done >= total):
            return
        last[0] = now
        lo, hi = PHASES[stage]
        frac = (done / total) if total else 0.5
        pct = lo + (hi - lo) * max(0.0, min(1.0, frac))
        mm = jobs.read(jid) or m
        mm["progress"] = {"phase": phase, "done": done, "total": total, "pct": round(pct, 1)}
        jobs.write(mm)

    req = m["request"]
    part = os.path.join(jobs._dir(), f"{jid}.part")
    try:
        ds = asyncio.run(sources.load(req, lambda ph, d, t: progress("read", ph, d, t)))
        progress("build", "Computing the metrics", 0, 1)
        today = spec.today_ist().isoformat()
        b, built = sheets.build(ds, req, today)
        progress("build", "Computing the metrics", 1, 1)
        fmt = req["format"]
        name = spec.file_name(req, "xlsx" if fmt == "xlsx" else "zip" if fmt == "csv" else "json")
        wp = lambda ph, d, t: progress("write", ph, d, t)  # noqa: E731
        if fmt == "xlsx":
            rows = writers.write_xlsx(built, part, ds.currency, wp, check)
            out = part
        elif fmt == "csv":
            out, rows = writers.write_csv(built, part + ".zip", wp, check)
            if out.endswith(".csv"):
                name = name[:-4] + ".csv"
        else:
            meta = {"module": ds.module, "source": ds.source_label, "mode": ds.mode, "currency": ds.currency,
                    "exported_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ds.snapshot_at)),
                    "range": req["range"], "filters": req["filters"], "selection": req["select"]["mode"],
                    "percent_columns": "percent numbers (12.5 means 12.5%)", "timezone": "IST (UTC+05:30)"}
            rows = writers.write_json(built, part, meta, wp, check)
            out = part
        final = os.path.join(jobs._dir(), f"{jid}__{name}")
        os.replace(out, final)
        mm = jobs.read(jid) or m
        n_str = len(b.keys)
        mm.update(status="done", finished_at=time.time(), file=name, path=final, size=os.path.getsize(final),
                  records=len(b.trades) + len(b.opens), rows=rows,
                  strategies=(b.name(b.keys[0]) if n_str == 1 else f"{n_str} strategies"),
                  progress={"phase": "Ready", "pct": 100, "done": rows, "total": rows})
        jobs.write(mm)
        return 0
    except Cancelled:
        _drop(part)
        mm = jobs.read(jid) or m
        mm.update(status="cancelled", finished_at=time.time(), progress={"phase": "Cancelled", "pct": 0})
        jobs.write(mm)
        _drop(cancel_flag)
        return 0
    except sources.ExportError as exc:
        return _fail(jid, m, part, str(exc))
    except MemoryError:
        return _fail(jid, m, part, "too large to build in memory: narrow the date range or the strategies")
    except Exception as exc:  # noqa: BLE001 - every failure is recorded on the job, with the trace in its log
        traceback.print_exc()
        return _fail(jid, m, part, f"{type(exc).__name__}: {str(exc)[:300]}")


def _drop(part: str) -> None:
    for p in (part, part + ".zip", part + ".csv"):
        try:
            os.remove(p)
        except OSError:
            pass


def _fail(jid: str, m: dict, part: str, msg: str) -> int:
    _drop(part)
    mm = jobs.read(jid) or m
    mm.update(status="failed", finished_at=time.time(), error=msg)
    jobs.write(mm)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else ""))
