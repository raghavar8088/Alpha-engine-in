"""The minute from which the ten gold option buyers of round 70 trade on paper (the desk's settings read it too). Nothing before it is back-filled."""

import os
from datetime import datetime

START = "2026-12-29T19:45:00+00:00"                                   # 30 Dec 2026, 01:15 Indian time: a few minutes after the deploy
START_T = int(datetime.fromisoformat(os.getenv("PREMIUM_GR70_START", START)).timestamp())
