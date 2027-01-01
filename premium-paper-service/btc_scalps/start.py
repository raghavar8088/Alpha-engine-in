"""When the 84 accounts of the bitcoin scalps begin: all at the same minute, flat before it, nothing back-filled."""

import os
from datetime import datetime

START = os.getenv("PREMIUM_B45_START") or "2027-01-01T11:00:00+00:00"
START_T = int(datetime.fromisoformat(START).timestamp())
