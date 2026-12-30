"""When the accounts BT425-01 to BT425-20 begin: all at the same minute, flat before it, nothing back-filled."""

from datetime import datetime

START = "2026-12-30T18:55:00+00:00"
START_T = int(datetime.fromisoformat(START).timestamp())
