# The job of NIFTY Scalps, round 270 (NS270-01 to NS270-20)

Paper only. It runs every five minutes of a session in a small container of its own and writes `result.json`, which `nifty_scalps270.py` takes into the desk's ledger.

- `live.py`, `walk10.py`, `trial.py`, `versions.json`: this job's own files. `versions.json` was fixed on 30 Dec 2026 and is never changed.
- `walk10.py` plays one version through a session as the search of rounds 246 on does: 50 or 75% of the day's money in a trade (at most 27 lots), the day stops at +10% and at the version's loss limit.
- All other programs (`engine.py`, `fam.py`, `lib.py`, `quotes.py`, `sig1.py`, `sig2.py` and `nscalp/`) are exactly those of `../nifty_scalps50_job` and `../nscalp`; the kit holds a copy of them beside `live.py`.
- `ns270.sh` starts one run, `ns270.cron` holds its lines of the timetable.
