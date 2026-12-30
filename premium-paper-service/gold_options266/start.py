"""The minute from which the twenty gold option buyers of round 266 trade on paper (the desk's settings read it too). Nothing before it is back-filled."""

import os
from datetime import datetime

START = "2026-12-30T19:35:00+00:00"                                   # 31 Dec 2026, 01:05 Indian time: a few minutes after the deploy
START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_GR266_START", START)).timestamp())
