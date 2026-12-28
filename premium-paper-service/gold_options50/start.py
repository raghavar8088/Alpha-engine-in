"""The minute from which the fifty gold option buyers trade on paper (the desk's settings read it too). Nothing before it is back-filled."""

import os
from datetime import datetime

START = "2026-12-28T23:00:00+00:00"                                   # 29 Dec 2026, 04:30 Indian time: the first full gold day after the deploy
START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_GOB_START", START)).timestamp())
