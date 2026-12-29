# The job of NIFTY Scalps, round 100 (NS100-01 to NS100-10)

Paper only. It runs every five minutes of a session in a small container of its own and writes `result.json`, which `nifty_scalps100.py` takes into the desk's ledger.

- `live.py`, `trial.py`, `versions.json`: this job's own files. `versions.json` was fixed on 30 Dec 2026 and is never changed.
- All other programs (`engine.py`, `fam.py`, `lib.py`, `quotes.py`, `sig1.py`, `sig2.py`, `walk.py` and `nscalp/`) are exactly those of `../nifty_scalps50_job` and `../nscalp`; the kit holds a copy of them beside `live.py`.
- `ns100.sh` starts one run, `ns100.cron` holds its lines of the timetable.
