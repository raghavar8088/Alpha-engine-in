"""The twenty gold option buyers of round 246 on paper (30 Dec 2026).                    python -m gold_options246.desk

The owner's ask of 30 Dec 2026: "add these top 20 strategies of round 246 to paper trading in the premium strategies module". They are the 20 highest scores
after round 246 of the gold option search, at most one from each of its 100 lines. Rounds 227 to 246 looked for big winning days and small losing days (the
owner's goal of 10% a day) on 2025 and 2026, so what they made in those two years proves nothing. None is proven. Only the trades from start.START on test
them. Never re-tune them.

The program is the fifty's (gold_options50/desk.py), with these accounts, their own start, their own folder and their own job (go246.sh, every five minutes)."""

import sys

from gold_options50 import desk as K
from gold_options246.names import IDS
from gold_options246.rows import ACCOUNTS
from gold_options246.start import START_T

TWENTY = K.Set("gold_option_r246", "gold_options246", IDS, ACCOUNTS, START_T)

if __name__ == "__main__":
    sys.exit(K.main(TWENTY))
