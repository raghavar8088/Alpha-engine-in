"""When the accounts BTF-11 to BTF-20 begin: all at the same minute, flat before it, nothing back-filled."""

from datetime import datetime

START = "2026-12-29T15:45:00+00:00"
START_T = int(datetime.fromisoformat(START).timestamp())
