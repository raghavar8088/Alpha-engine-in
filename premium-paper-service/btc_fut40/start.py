"""When the accounts BT40-01 to BT40-20 begin: all at the same minute, flat before it, nothing back-filled."""

from datetime import datetime

START = "2026-12-30T17:05:00+00:00"
START_T = int(datetime.fromisoformat(START).timestamp())
