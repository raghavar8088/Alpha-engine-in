"""Stocks Intraday Top 10 (paper): today's finished five-minute candles from the app's backend -> live.json. sit.sh runs this inside the paper desk's
container, which knows the backend's address; it reads one page and writes one file, nothing else."""
import json
import os
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(os.getenv("STOCKS_TOP_DIR", "/data/premium/stocks_top"))
sys.path.insert(0, "/app/premium-paper-service")
from settings import APP_SECRET, BACKEND  # noqa: E402

now = datetime.now(timezone(timedelta(hours=5, minutes=30)))
req = urllib.request.Request(f"{BACKEND}/api/premium-paper/today-bars?group=stocks&fresh=1", headers={"x-app-secret": APP_SECRET} if APP_SECRET else {})
for wait in (0, 5, 15):
    time.sleep(wait)
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            rows = json.load(r).get("stocks") or {}
        break
    except Exception as exc:  # noqa: BLE001 - the backend may be restarting; the next run is five minutes away
        rows = None
        print("no candles from the backend:", type(exc).__name__)
if rows is not None:
    part = ROOT / "live.json.part"
    part.write_text(json.dumps({"day": now.date().isoformat(), "at": now.isoformat(timespec="seconds"), "stocks": rows}, separators=(",", ":")))
    part.replace(ROOT / "live.json")
    print(now.strftime("%H:%M:%S"), len(rows), "names,", sum(len(x) for x in rows.values()), "candles")
