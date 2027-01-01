"""TRL-10: an hourly bitcoin sell learned from the live streams of the YouTube channel The Trade Room, one account paper traded forward on Delta's
BTCUSD perpetual (26 Dec 2026).

The owner's ask (26 Dec 2026), on its backtest: "yes, add TRL-10 to the paper desk". It is one of sixteen rules written from twenty of the channel's
videos (D:/intraday_ai_data/trade_room). Its settings were chosen on 2017 - 2022, and of the sixteen only this one also made money on the years kept
back for one last test: January 2023 - 24 December 2026, 137 trades, +18.0% at 1% a trade after Delta's charges, 19.7% down at its worst. Luck does as
well 15 times in 100: not proven, so only the trades from settings.TRL_START_T on test it. Never tune it.

The rule, sells only (the study's code/grid.py, trade for trade):
  candles   1 hour and 4 hours by the UTC clock, days by the UTC date; on each an EMA 9 and an EMA 15 of the closes
  trend     EMA 9 under EMA 15 on the last finished 4-hour candle and on the hour itself; the hour closes under both EMAs of the last finished day
  signal    the hour closes red and under both of its EMAs, and the hour before it had not closed under both
  in        sold at the open of the next minute, which must come within ten minutes, from 8:30 am to noon in New York: so after the hours that end at
            9, 10 and 11 am there (7:30, 8:30 and 9:30 pm in India, an hour earlier while New York is on summer time), every day of the week
  stop      0.02% of the price over the highest price of the last eight hours, never moved; no trade when it is under 0.06% or over 6% away
  out       at three times the stop's distance, at the stop, or at the close of 4:50 pm in New York
  limits    one trade at a time, three a New York day, no more on a day on which one has made its risk or more
A minute that reaches both the stop and the target counts as the stop; one that opens beyond the stop is filled at its open. The study also closed a
trade just before a hole of 90 minutes in the prices: none of its 311 trades met one and nobody could do that live, so it is left out.

The money: Rs 10 lakh, 1% of the account lost at the stop (catalog.MONEY, as every bitcoin account without a size of its own), results reinvested.
Charges are the study's 0.14% of the price for in and out (Delta's fees with GST, and slippage), and the funding Delta paid, which the study left out.

Nothing here can reach an exchange."""

from __future__ import annotations

from datetime import datetime, time as clock, timezone
from zoneinfo import ZoneInfo

import numpy as np

ACCT, MARKET = "TRL-10", "BTCUSD"
NEW_YORK = ZoneInfo("America/New_York")
HOUR, FOUR, DAY = 3600, 14400, 86400
FIRST_IN, LAST_IN, OUT = 510, 720, 1010                  # minutes of the New York day: in from 8:30 am and before noon, out at the close of 4:50 pm
BUF, NEAR, FAR, HIGHS, TIMES, A_DAY = 0.0002, 0.0006, 0.06, 8, 3.0, 3
COST = 0.0014                                            # of the price, in and out
EIGHT, FUND_RATE = 8 * HOUR, 0.01                        # Delta exchanges funding at 00, 08 and 16 UTC; percent per 8 hours where no rate is stored
WARM, LEAST = 190 * DAY, 120 * DAY                       # minutes from so long before the start: the averages are then the study's to a millionth of a dollar


def ema(x: np.ndarray, n: int) -> np.ndarray:
    """From the first close on, as in the study."""
    a, e, out = 2.0 / (n + 1), float(x[0]), []
    for v in x.tolist():
        e += a * (v - e)
        out.append(e)
    return np.array(out)


class Tape:
    """Delta's finished minutes (t in seconds since 1970), their hours, and which hours are a signal and in the trend."""

    def __init__(self, t, o, h, l, c, fund: tuple = ((), ())):
        self.t, (self.o, self.h, self.l, self.c) = np.asarray(t, np.int64), (np.asarray(x, float) for x in (o, h, l, c))
        self.fund = np.asarray(fund[0], np.int64), np.asarray(fund[1], float)
        hour, z, O, H, C = self.candles(HOUR)
        four, _, _, _, C4 = self.candles(FOUR)
        _, zd, _, _, CD = self.candles(DAY)
        f, s = ema(C, 9), ema(C, 15)
        lo = np.minimum(f, s)
        self.end, self.next = hour + HOUR, z + 1         # when each hour ends, the first minute after it
        self.fresh = np.r_[False, (C[1:] < lo[1:]) & (C[:-1] >= lo[:-1]) & (C[1:] < O[1:])]
        q = np.searchsorted(four + FOUR, self.end, "right") - 1                                 # the last 4-hour candle finished by then
        d = np.searchsorted(zd, z) - 1                                                          # the day before the hour's
        ok = (q >= 0) & (d >= 0)
        self.trend = ok & (ema(C4, 9)[q] < ema(C4, 15)[q]) & (C < ema(CD, 9)[d]) & (C < ema(CD, 15)[d]) & (f < s)
        self.high = H

    def candles(self, sec: int) -> tuple:
        """(start, last minute's place, open, high, close) of every candle of `sec` seconds; the last one may not be finished."""
        k = self.t // sec
        a = np.flatnonzero(np.r_[True, k[1:] != k[:-1]])
        z = np.r_[a[1:], len(k)] - 1
        return k[a] * sec, z, self.o[a], np.maximum.reduceat(self.h, a), self.c[z]

    def setups(self, start: int, missed=lambda t: False) -> list[dict]:
        """Every signal in the hours above whose next minute is at `start` or later, the oldest first: `why` it was not taken, or None and the trade.
        `missed(minute)`: the desk was not there to sell in that minute, so the account stayed free for the next signal."""
        out, busy, day, taken, won = [], -1, None, 0, False
        for k in np.flatnonzero(self.fresh).tolist():
            i = int(self.next[k])
            if i >= len(self.t) or self.t[i] < start or not 0 <= self.t[i] - self.end[k] < 600:
                continue
            ny = datetime.fromtimestamp(int(self.t[i]), NEW_YORK)
            if not FIRST_IN <= ny.hour * 60 + ny.minute < LAST_IN:
                continue
            px = float(self.o[i])
            stop = float(self.high[max(k - HIGHS + 1, 0):k + 1].max()) + BUF * px
            if ny.date() != day and i > busy:
                day, taken, won = ny.date(), 0, False
            x = {"i": i, "px": px, "stop": stop, "why": None}
            if not self.trend[k]:
                x["why"] = "the 4-hour, daily and hourly averages do not all point down"
            elif not NEAR <= (stop - px) / px <= FAR:
                x["why"] = "its stop would be under 0.06% or over 6% away"
            elif i <= busy:
                x["why"] = "a trade is still open"
            elif won or taken >= A_DAY:
                x["why"] = "a trade of that day already made its risk or more" if won else "three trades that day already"
            elif missed(int(self.t[i])):
                x["why"] = "its minute reached the desk too late"
            else:
                x.update(self.follow(i, px, stop))
                busy, taken, won = x["j"], taken + 1, (px - x["out"]) / (stop - px) >= 1.0
            out.append(x)
        return out

    def follow(self, i: int, px: float, stop: float) -> dict:
        """How the trade sold at minute i's open ended: the minute, the price, the reason ("open" while it has not)."""
        day, goal = datetime.fromtimestamp(int(self.t[i]), NEW_YORK).date(), px - TIMES * (stop - px)
        e = int(np.searchsorted(self.t, int(datetime.combine(day, clock(OUT // 60, OUT % 60), NEW_YORK).timestamp())))      # 4:50 pm there
        over = e < len(self.t)
        if over and datetime.fromtimestamp(int(self.t[e]), NEW_YORK).date() != day:        # no price from 4:50 pm to midnight: that day's last one
            e -= 1
        e = min(e, len(self.t) - 1)
        up, down = np.flatnonzero(self.h[i:e + 1] >= stop), np.flatnonzero(self.l[i:e + 1] <= goal)
        if len(up) and not (len(down) and down[0] < up[0]):
            j = i + int(up[0])
            return {"j": j, "out": max(stop, float(self.o[j])), "end": "stop_gap" if self.o[j] > stop else "stop", "goal": goal}
        if len(down):
            return {"j": i + int(down[0]), "out": goal, "end": "target", "goal": goal}
        return {"j": e, "out": float(self.c[e]), "end": "time" if over else "open", "goal": goal}

    def funding(self, a: int, b: int) -> float:
        """The share of the entry price a sold bitcoin received (paid, if negative) at Delta's exchanges after second a up to second b."""
        got, (hours, rates) = 0.0, self.fund
        for x in range(a // EIGHT + 1, b // EIGHT + 1):
            j = int(np.searchsorted(hours, x * EIGHT, side="right")) - 1
            got += (float(rates[j]) if j >= 0 and x * EIGHT - int(hours[j]) < EIGHT else FUND_RATE) / 100.0
        return got

    def doc(self, x: dict) -> dict:
        """The ledger's row of a trade."""
        def num(q):
            return round(float(q), 6)

        def day(s):
            return datetime.fromtimestamp(s, timezone.utc).date().isoformat()

        t, tx, px, is_open = int(self.t[x["i"]]), int(self.t[x["j"]]), x["px"], x["end"] == "open"
        unit = x["stop"] - px
        gross = (px - x["out"]) / unit
        cost = (COST - self.funding(t, tx)) * px / unit
        return {"_id": f"{ACCT}|{MARKET}|{MARKET}|{t}|-1", "acct": ACCT, "book": f"{ACCT}|{MARKET}", "mkt": MARKET, "sym": MARKET, "variant": "V0", "setup": "sell",
                "side": -1, "date": day(t), "entry_t": t, "exit_t": None if is_open else tx, "exit_date": day(tx), "entry": num(px), "stop": num(x["stop"]),
                "target": num(x["goal"]), "exit": num(x["out"]), "reason": x["end"], "unit": num(unit), "r_net": num(gross - cost), "r_gross": num(gross),
                "cost_r": num(cost), "open": is_open, "last": num(self.c[-1]), "rank": None}

    def run(self, start: int, have: dict, late: float) -> tuple[list[dict], dict]:
        """(ledger rows, the latest signal for the page). `have`: {the account's recorded trades: sealed?}. A sealed trade is left as it is; one the desk has
        not recorded yet is taken only on fresh minutes (sold at `late`, seconds since 1970, or after)."""
        known = {int(i.split("|")[3]) for i in have}
        seen = self.setups(start, lambda t: t < late and t not in known)
        rows = [d for d in (self.doc(x) for x in seen if not x["why"]) if not have.get(d["_id"])]
        if not seen:
            return rows, {}
        today = int(self.t[-1]) // DAY
        days = [int(self.t[x["i"]]) // DAY for x in seen]
        return rows, {"last_t": int(self.t[seen[-1]["i"]]), "taken": seen[-1]["why"] is None, "why": seen[-1]["why"], "today": days[-1] == today,
                      "n_today": sum(d == today for d in days)}


def open_tape(feeds, fund: tuple, start: int) -> Tape:
    """The desk's own bitcoin minutes. `feeds`: its feeds module; `fund`: Delta's funding (hours, percent per 8 hours)."""
    t, *q = feeds._read_cols(feeds.DELTA_STORES[MARKET], feeds._ym(start - WARM), ("t", "o", "h", "l", "c"))
    if not len(t) or int(t[0]) > start - LEAST:
        raise RuntimeError("the desk's bitcoin minutes do not reach back 120 days before the start")
    return Tape(t, *q, fund)
