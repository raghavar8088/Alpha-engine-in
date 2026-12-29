"""When the accounts BT25-01 to BT25-20 begin: all at the same minute, flat before it, nothing back-filled."""

from datetime import datetime

START = "2026-12-29T18:10:00+00:00"
START_T = int(datetime.fromisoformat(START).timestamp())
