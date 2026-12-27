"""When the two hundred bitcoin strategies and their versions begin: all at the same minute, flat before it, nothing back-filled."""

from datetime import datetime

START = "2026-12-27T17:15:00+00:00"
START_T = int(datetime.fromisoformat(START).timestamp())
