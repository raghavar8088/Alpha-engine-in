"""When the Top 20 BTC Options, Round 123 accounts begin: all at the same minute, flat before it, nothing back-filled."""

from datetime import datetime

START = "2026-12-30T19:20:00+00:00"
START_T = int(datetime.fromisoformat(START).timestamp())
