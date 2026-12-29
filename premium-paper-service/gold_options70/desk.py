"""The ten gold option buyers of round 70 on paper (30 Dec 2026).                         python -m gold_options70.desk

The owner's ask of 30 Dec 2026: "now put the 70th round top 10 strategies for paper trading in the premium strategy module". They are the ten best of the
study "every day in profit" after its round 70: 35 lakh versions searched on 2023 and 2024. None is proven. On 2025, which the search had not seen, all ten
lost money; on Delta's own prices of 24 July to 18 December 2026 nine of the ten did. Only the trades from start.START on test them. Never re-tune them.

The program is the fifty's (gold_options50/desk.py), with these accounts, their own start, their own folder and their own job (go70.sh, every five minutes)."""

import sys

from gold_options50 import desk as K
from gold_options70.names import IDS
from gold_options70.rows import ACCOUNTS
from gold_options70.start import START_T

TEN = K.Set("gold_option_r70", "gold_options70", IDS, ACCOUNTS, START_T)

if __name__ == "__main__":
    sys.exit(K.main(TEN))
