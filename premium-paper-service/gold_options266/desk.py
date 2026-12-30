"""The twenty gold option buyers of round 266 on paper (31 Dec 2026).                    python -m gold_options266.desk

The owner's ask of 31 Dec 2026: "add these top 20 strategies of round 266 to paper trading in the premium strategies module". They are the 20 highest scores
after round 266 of the gold option search, at most one from each of its 100 lines; all twenty versions were made after round 246, so none is one of the twenty
of gold_options246, but eleven come from the same lines and are their close relatives. Rounds 227 to 266 looked for big winning days and small losing days (the
owner's goal of 10% a day) on 2025 and 2026, so what they made in those two years proves nothing. None is proven. Only the trades from start.START on test
them. Never re-tune them.

The program is the fifty's (gold_options50/desk.py), with these accounts, their own start, their own folder and their own job (go266.sh, every five minutes)."""

import sys

from gold_options50 import desk as K
from gold_options266.names import IDS
from gold_options266.rows import ACCOUNTS
from gold_options266.start import START_T

TWENTY = K.Set("gold_option_r266", "gold_options266", IDS, ACCOUNTS, START_T)

if __name__ == "__main__":
    sys.exit(K.main(TWENTY))
