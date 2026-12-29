"""When the accounts BT30-01 to BT30-20 begin: all at the same minute, flat before it, nothing back-filled."""

from datetime import datetime

START = "2026-12-29T20:05:00+00:00"
START_T = int(datetime.fromisoformat(START).timestamp())
