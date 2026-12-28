"""When the Top 50 BTC Options accounts begin: all at the same minute, flat before it, nothing back-filled."""

from datetime import datetime

START = "2026-12-28T20:00:00+00:00"
START_T = int(datetime.fromisoformat(START).timestamp())
