"""The holiday lists: the 2027 dates against the exchanges' circulars, the page's copy against the shared one, and what the
gates answer on those days. No network, no database.

    python backend/tests/market_calendar/verify_market_holidays.py

NSE: NSE/CMTR/78111 and NSE/FAOP/78112 of 22 December 2026, read from NSE's own PDFs on 1 January 2027.
MCX: MCX/TRD/719/2026 of 22 December 2026, as republished by Angel One, ICICI Direct and Geojit (the same in all three).
"""
import re
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "shared"), str(ROOT / "backend")]

from tradingai_shared import mcx_calendar as mcx, nse_calendar as nse  # noqa: E402
from app.services import market_calendar as gate  # noqa: E402

bad = 0


def check(what, ok, got=None):
    global bad
    bad += not ok
    print(("  ok    " if ok else "  FAIL  ") + what + ("" if ok or got is None else f": {got}"))


# the circulars, with the weekday each one prints
NSE_2027 = {"2027-01-26": "Tuesday", "2027-03-10": "Wednesday", "2027-03-22": "Monday", "2027-03-26": "Friday",
            "2027-04-14": "Wednesday", "2027-04-15": "Thursday", "2027-04-19": "Monday", "2027-05-17": "Monday",
            "2027-06-16": "Wednesday", "2027-10-29": "Friday"}
WEEKEND_2027 = ["2027-03-06", "2027-05-01", "2027-08-15", "2027-09-04", "2027-10-02", "2027-10-09", "2027-10-30", "2027-11-14", "2027-12-25"]
MCX_BOTH = {"2027-01-26", "2027-03-26", "2027-10-29"}          # both sessions shut
MCX_EVENING = {"2027-01-01"}                                   # the evening only

print("NSE")
year = lambda days, y: {d for d in days if d.startswith(y)}
check("2027 is the circular's ten weekdays", year(nse.NSE_HOLIDAYS, "2027") == set(NSE_2027), year(nse.NSE_HOLIDAYS, "2027") ^ set(NSE_2027))
check("each on the weekday the circular prints", all(date.fromisoformat(d).strftime("%A") == w for d, w in NSE_2027.items()))
check("the nine other holidays fall on a weekend", all(date.fromisoformat(d).weekday() >= 5 for d in WEEKEND_2027))
check("2026 is as it was: 16 days", len(year(nse.NSE_HOLIDAYS, "2026")) == 16)
check("the list covers all of 2027", nse.LIST_COVERS_THROUGH == date(2027, 12, 31))
days = [date(2027, 1, 1) + timedelta(days=i) for i in range(365)]
shut = [d for d in days if d.weekday() < 5 and not nse.is_listed_trading_day(d)]
check("a year of answers: the ten are shut, every other weekday is open", {d.isoformat() for d in shut} == set(NSE_2027))
check("the session before 26 January is Monday the 25th, the next one the 27th",
      nse.previous_trading_day(date(2027, 1, 27)) == date(2027, 1, 25) and nse.next_trading_day(date(2027, 1, 25)) == date(2027, 1, 27))
check("25 March is followed by Monday 29 March", nse.next_trading_day(date(2027, 3, 25)) == date(2027, 3, 29))

print("The gate every NSE desk asks")
at = lambda d, h, m: datetime.combine(date.fromisoformat(d), time(h, m), gate.IST)
check("shut at 10:30 on each of the ten", not any(gate.in_session(at(d, 10, 30)) for d in NSE_2027))
check("open at 10:30 on Monday 4 January", gate.in_session(at("2027-01-04", 10, 30)))
check("it names the day", gate.holiday_name(date(2027, 1, 26)) == "Republic Day")

print("MCX")
m27 = {d: v for d, v in mcx.MCX_HOLIDAYS.items() if d.startswith("2027")}
check("2027 is NSE's ten weekdays and 1 January", set(m27) == set(NSE_2027) | MCX_EVENING, set(m27) ^ set(NSE_2027))
check("both sessions shut on three days", {d for d, v in m27.items() if v[1] and v[2]} == MCX_BOTH)
check("only the evening shut on 1 January", {d for d, v in m27.items() if not v[1] and v[2]} == MCX_EVENING)
check("on the other seven the evening trades", sum(1 for v in m27.values() if v[1] and not v[2]) == 7)
check("1 January: open at 16:00, shut at 17:30", mcx.is_open(at("2027-01-01", 16, 0)) and not mcx.is_open(at("2027-01-01", 17, 30)))
check("10 March: shut at 11:00, open at 18:00", not mcx.is_open(at("2027-03-10", 11, 0)) and mcx.is_open(at("2027-03-10", 18, 0)))
check("26 January: shut all day", not mcx.is_trading_day(date(2027, 1, 26)))
check("New trades are allowed through 2027, not after", mcx.entry_calendar_known(at("2027-01-04", 10, 0))
      and mcx.entry_calendar_known(at("2027-12-31", 10, 0)) and not mcx.entry_calendar_known(at("2028-01-03", 10, 0)))
check("the list covers all of 2027", mcx.LIST_COVERS_THROUGH == date(2027, 12, 31))

print("The page's copy")
ts = (ROOT / "frontend/app/premium-strategies/tradingDays.ts").read_text(encoding="utf-8")
body = lambda name: set(re.findall(r'"(\d{4}-\d\d-\d\d)"', re.search(rf"const {name} = new Set\(\[(.*?)\]\)", ts, re.S).group(1)))
check("NSE: the same days as the shared list", body("NSE_HOLIDAYS") == set(nse.NSE_HOLIDAYS), body("NSE_HOLIDAYS") ^ set(nse.NSE_HOLIDAYS))
rules = (ROOT / "backend/app/services/gold_lab_rules.py").read_text(encoding="utf-8")
nyse = set(re.findall(r'"(\d{4}-\d\d-\d\d)"', re.search(r"NYSE_HOLIDAYS = frozenset\((.*?)\)\)", rules, re.S).group(1)))
check("New York: the same days as the gold desk's list, 2026 and 2027", body("US_HOLIDAYS") == {d for d in nyse if d < "2028"},
      body("US_HOLIDAYS") ^ {d for d in nyse if d < "2028"})

print(f"\n{'ALL PASSED' if not bad else f'{bad} FAILED'}")
sys.exit(bool(bad))
