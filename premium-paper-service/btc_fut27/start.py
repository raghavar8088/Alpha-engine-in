"""When the accounts BT27-01 to BT27-20 begin: all at the same minute, flat before it, nothing back-filled."""

from datetime import datetime

START = "2026-12-29T19:05:00+00:00"
START_T = int(datetime.fromisoformat(START).timestamp())
