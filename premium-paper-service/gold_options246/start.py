"""The minute from which the twenty gold option buyers of round 246 trade on paper (the desk's settings read it too). Nothing before it is back-filled."""

import os
from datetime import datetime

START = "2026-12-30T17:50:00+00:00"                                   # 30 Dec 2026, 23:20 Indian time: a few minutes after the deploy
START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_GR246_START", START)).timestamp())
