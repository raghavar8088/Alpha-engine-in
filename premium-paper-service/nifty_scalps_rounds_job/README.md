# The job of the NIFTY Scalps rounds after 270 (NS290-01 to NS290-20 first)

Paper only. One job for all of these rounds: it runs every five minutes of a session in a small container of its own and writes `result.json`, which `nifty_scalps_rounds.py` takes into the desk's ledger, each round on its own.

- `sets/<round>.json`: the fixed versions of a round and the first day they trade. A file that is here is never changed; a later round is one more file.
- `live.py`, `walk10.py`, `trial.py`: this job's own programs. `walk10.py` plays one version through a session as the search of rounds 246 on does: 50 to 100% of the day's money in a trade (at most 27 lots), the day stops at +10% and at the version's loss limit.
- All other programs (`engine.py`, `fam.py`, `lib.py`, `quotes.py`, `sig1.py`, `sig2.py` and `nscalp/`) are exactly those of `../nifty_scalps50_job` and `../nscalp`; the kit holds a copy of them beside `live.py`.
- `nsr.sh` starts one run, `nsr.cron` holds its lines of the timetable.

To add a later round: its file in `sets/`, its list of accounts in `../nifty_scalps_rounds_rows.py`, and on the page one line each in `nsRounds.ts` and `NiftyScalpsRounds.tsx` with its data file. Nothing else changes.
