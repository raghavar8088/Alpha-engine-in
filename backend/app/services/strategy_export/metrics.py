"""Every number of a report, computed from the trades alone.

Conventions (written out in the Data Definitions sheet):
  - a trade counts on its board's DAY (the leaderboard's own rule); a trading day is a day with at least one closed trade
  - Net P&L is the record's own P&L field; Gross and costs only where the record holds them (never re-estimated)
  - returns are on the strategy's capital basis; with no basis a return is None (N/A), never a guess
  - equity = capital + cumulative closed net P&L at each close; drawdown is measured on that curve
  - daily-return statistics use trading days only; annualised with 252 days (Indian markets) or 365 (24/7 venues)
"""

from __future__ import annotations

import math
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from statistics import mean, pstdev
from typing import Any, Iterable

IST = timezone(timedelta(hours=5, minutes=30))
WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
MIN_DAYS_RATIO = 10       # Sharpe / Sortino / Calmar need at least this many trading days


def ist(t: float | None) -> datetime | None:
    return datetime.fromtimestamp(t, IST) if t is not None else None


def _div(a: float | None, b: float | None) -> float | None:
    if a is None or b is None or b == 0:
        return None
    return a / b


def sort_key(t: dict) -> tuple:
    return (t.get("day") or "", t.get("exit_t") or 0.0, t.get("entry_t") or 0.0, t.get("trade_id") or "")


def _streaks(signs: Iterable[int]) -> tuple[int, int]:
    best_w = best_l = cur_w = cur_l = 0
    for s in signs:
        if s > 0:
            cur_w, cur_l = cur_w + 1, 0
        elif s < 0:
            cur_w, cur_l = 0, cur_l + 1
        else:
            cur_w = cur_l = 0
        best_w, best_l = max(best_w, cur_w), max(best_l, cur_l)
    return best_w, best_l


def _sign(x: float) -> int:
    return 1 if x > 1e-9 else -1 if x < -1e-9 else 0


def daily_series(trades: list[dict]) -> dict[str, dict]:
    """day -> {net, gross, fees, trades, wins, losses, deployed, seq: [net in close order]} (closed trades)."""
    out: dict[str, dict] = {}
    for t in sorted(trades, key=sort_key):
        d = t.get("day")
        if not d:
            continue
        x = out.setdefault(d, {"net": 0.0, "gross": 0.0, "gross_known": True, "fees": 0.0, "fees_known": 0,
                               "trades": 0, "wins": 0, "losses": 0, "deployed": None, "seq": []})
        net = float(t.get("net") or 0.0)
        x["net"] += net
        x["trades"] += 1
        x["wins"] += net > 0
        x["losses"] += net < 0
        x["seq"].append(net)
        if t.get("gross") is None:
            x["gross_known"] = False
        else:
            x["gross"] += t["gross"]
        if t.get("fees") is not None:
            x["fees"] += t["fees"]
            x["fees_known"] += 1
        dep = t.get("deployed")
        if dep is not None:
            x["deployed"] = max(x["deployed"] or 0.0, dep)
    return out


def drawdown(points: list[tuple[Any, float]], base: float) -> dict:
    """Max drawdown on an equity path that starts at `base`: amount, % of the peak, current, longest stretch under water
    (points), recovery of the deepest one (points from trough back to the old peak; None if not recovered)."""
    peak = base
    max_dd = 0.0
    max_pct = None
    trough = peak_val = None
    under = longest = 0
    for i, (_, eq) in enumerate(points):
        if eq >= peak:
            peak, under = eq, 0
        else:
            under += 1
            longest = max(longest, under)
        dd = peak - eq
        if dd > max_dd:
            max_dd, trough, peak_val = dd, i, peak
            max_pct = (100.0 * dd / peak) if peak > 0 else None
    cur = peak - points[-1][1] if points else 0.0
    rec = None
    if trough is not None:
        rec = next((j - trough for j in range(trough + 1, len(points)) if points[j][1] >= peak_val), None)
    return {"max": max_dd, "max_pct": max_pct, "current": cur,
            "current_pct": (100.0 * cur / peak) if peak > 0 else None, "underwater": longest, "recovery": rec}


def strategy_metrics(trades: list[dict], opens: list[dict], capital: float | None, annual: int,
                     today: str, active_days: int = 14) -> dict:
    tr = sorted(trades, key=sort_key)
    nets = [float(t.get("net") or 0.0) for t in tr]
    n = len(tr)
    wins = [x for x in nets if x > 0]
    losses = [x for x in nets if x < 0]
    realized = sum(nets)
    days = daily_series(tr)
    dkeys = sorted(days)
    dnet = [days[d]["net"] for d in dkeys]
    unreal = sum(float(o.get("unrealized") or 0.0) for o in opens)
    gross_known = n > 0 and all(t.get("gross") is not None for t in tr)
    fees_known = [t for t in tr if t.get("fees") is not None]
    fee_total = sum(t["fees"] for t in fees_known) if fees_known else None
    gross_total = sum(t["gross"] for t in tr) if gross_known else None
    first = dkeys[0] if dkeys else None
    last = dkeys[-1] if dkeys else None
    cal = (date.fromisoformat(last) - date.fromisoformat(first)).days + 1 if first and last else 0

    longs = [t for t in tr if (t.get("side") or 1) > 0]
    shorts = [t for t in tr if (t.get("side") or 1) < 0]

    def wr(xs: list[dict]) -> float | None:
        return 100.0 * sum(1 for t in xs if (t.get("net") or 0) > 0) / len(xs) if xs else None

    hold = [(t["exit_t"] - t["entry_t"]) / 3600.0 for t in tr
            if t.get("exit_t") is not None and t.get("entry_t") is not None and t["exit_t"] >= t["entry_t"]]
    tw, tl = _streaks(_sign(x) for x in nets)
    dw, dl = _streaks(_sign(x) for x in dnet)

    weeks: dict[str, float] = defaultdict(float)
    months: dict[str, float] = defaultdict(float)
    for d in dkeys:
        dd = date.fromisoformat(d)
        weeks[(dd - timedelta(days=dd.weekday())).isoformat()] += days[d]["net"]
        months[d[:7]] += days[d]["net"]

    base = capital or 0.0
    eq_pts = []
    cum = 0.0
    for t, x in zip(tr, nets):
        cum += x
        eq_pts.append((t.get("exit_t"), base + cum))
    ddi = drawdown(eq_pts, base) if eq_pts else {"max": 0.0, "max_pct": None, "current": 0.0, "current_pct": None,
                                                  "underwater": 0, "recovery": None}
    day_eq = []
    cum = 0.0
    for d in dkeys:
        cum += days[d]["net"]
        day_eq.append((d, base + cum))
    ddd = drawdown(day_eq, base) if day_eq else ddi
    if not capital:
        ddi["max_pct"] = ddi["current_pct"] = None

    rets = [x / capital for x in dnet] if capital else []
    vol = pstdev(rets) if len(rets) > 1 else None
    mu = mean(rets) if rets else None
    downs = [r for r in rets if r < 0]
    ddev = math.sqrt(sum(r * r for r in downs) / len(rets)) if rets and downs else None
    enough = len(rets) >= MIN_DAYS_RATIO
    sharpe = (mu / vol * math.sqrt(annual)) if enough and vol else None
    sortino = (mu / ddev * math.sqrt(annual)) if enough and ddev else None
    ret_pct = 100.0 * realized / capital if capital else None
    calmar = None
    if enough and mu is not None and ddi.get("max_pct"):
        calmar = (mu * annual * 100.0) / ddi["max_pct"]

    pos_days = sorted([x for x in dnet if x > 0], reverse=True)
    best_share = (pos_days[0] / sum(pos_days)) if pos_days else None
    win_days_pct = 100.0 * sum(1 for x in dnet if x > 0) / len(dnet) if dnet else None
    consistency = (win_days_pct * (1.0 - best_share)) if win_days_pct is not None and best_share is not None else None
    top5 = sorted(wins, reverse=True)[:5]
    rr_planned = [t["planned_rr"] for t in tr if t.get("planned_rr") is not None]
    risks = [t["planned_risk"] for t in tr if t.get("planned_risk") is not None]
    deployed = [t["deployed"] for t in tr + opens if t.get("deployed") is not None]
    recent_cut = (date.fromisoformat(today) - timedelta(days=active_days - 1)).isoformat()
    return {
        "first_day": first, "last_day": last, "trading_days": len(dkeys), "calendar_days": cal,
        "trades": n + len(opens), "closed": n, "open": len(opens),
        "wins": len(wins), "losses": len(losses), "breakeven": n - len(wins) - len(losses),
        "win_rate": 100.0 * len(wins) / n if n else None, "loss_rate": 100.0 * len(losses) / n if n else None,
        "gross_profit": sum(wins), "gross_loss": sum(losses), "realized": realized, "unrealized": unreal,
        "net": realized, "gross_total": gross_total, "fees_total": fee_total, "fees_known": len(fees_known),
        "return_pct": ret_pct, "avg_daily_pnl": _div(realized, len(dkeys)),
        "avg_daily_return": _div(ret_pct, len(dkeys)),
        "avg_weekly_return": (100.0 * mean(weeks.values()) / capital) if capital and weeks else None,
        "avg_monthly_return": (100.0 * mean(months.values()) / capital) if capital and months else None,
        "best_day": max(dnet) if dnet else None, "worst_day": min(dnet) if dnet else None,
        "best_trade": max(nets) if nets else None, "worst_trade": min(nets) if nets else None,
        "avg_trade": _div(realized, n), "avg_win": mean(wins) if wins else None,
        "avg_loss": mean(losses) if losses else None,
        "long_trades": len(longs), "short_trades": len(shorts), "long_win_rate": wr(longs), "short_win_rate": wr(shorts),
        "long_pnl": sum(float(t.get("net") or 0) for t in longs), "short_pnl": sum(float(t.get("net") or 0) for t in shorts),
        "max_win_streak": tw, "max_loss_streak": tl, "avg_hold_h": mean(hold) if hold else None,
        "trades_per_day": _div(n, len(dkeys)),
        "win_days": sum(1 for x in dnet if x > 0), "loss_days": sum(1 for x in dnet if x < 0),
        "flat_days": sum(1 for x in dnet if x == 0), "win_days_pct": win_days_pct,
        "loss_days_pct": 100.0 * sum(1 for x in dnet if x < 0) / len(dnet) if dnet else None,
        "max_win_days": dw, "max_loss_days": dl,
        "weeks": len(weeks), "profitable_weeks": sum(1 for v in weeks.values() if v > 0),
        "months": len(months), "profitable_months": sum(1 for v in months.values() if v > 0),
        "profit_factor": (sum(wins) / -sum(losses)) if losses else None,
        "pf_note": None if losses else ("no losing trade" if wins else "no closed trade"),
        "payoff": (mean(wins) / -mean(losses)) if wins and losses else None,
        "planned_rr": mean(rr_planned) if rr_planned else None, "expectancy": _div(realized, n),
        "max_dd": ddi["max"], "max_dd_pct": ddi["max_pct"], "current_dd": ddi["current"],
        "current_dd_pct": ddi["current_pct"], "dd_days": ddd["underwater"], "recovery_days": ddd["recovery"],
        "sharpe": sharpe, "sortino": sortino, "calmar": calmar,
        "recovery_factor": _div(realized, ddi["max"]) if ddi["max"] else None,
        "volatility": (100.0 * vol) if vol is not None else None, "max_risk": max(risks) if risks else None,
        "consistency": consistency, "top5_share": (100.0 * sum(top5) / sum(wins)) if wins else None,
        "max_deployed": max(deployed) if deployed else None,
        "avg_deployed": mean(deployed) if deployed else None,
        "cost_pct_gross": (100.0 * fee_total / gross_total) if fee_total is not None and gross_total and gross_total > 0 else None,
        "active": bool(opens) or bool(last and last >= recent_cut),
        "days": days, "weeks_map": dict(weeks), "months_map": dict(months),
    }


def portfolio_daily(per_day: dict[str, dict[str, dict]]) -> dict[str, dict]:
    """Every selected strategy's days added together (each trade is in exactly one strategy: no double count)."""
    out: dict[str, dict] = {}
    for days in per_day.values():
        for d, x in days.items():
            y = out.setdefault(d, {"net": 0.0, "trades": 0, "wins": 0, "losses": 0, "fees": 0.0})
            y["net"] += x["net"]
            y["trades"] += x["trades"]
            y["wins"] += x["wins"]
            y["losses"] += x["losses"]
            y["fees"] += x["fees"]
    return dict(sorted(out.items()))


def calendar_days(first: str, last: str, every_day: bool) -> list[str]:
    """first..last; for an Indian-market board Saturdays and Sundays (no session) are left out."""
    a, b = date.fromisoformat(first), date.fromisoformat(last)
    out = []
    while a <= b:
        if every_day or a.weekday() < 5:
            out.append(a.isoformat())
        a += timedelta(days=1)
    return out


def session_of(h: int) -> str:
    if 5 <= h < 12:
        return "Morning (05:00-12:00 IST)"
    if 12 <= h < 17:
        return "Afternoon (12:00-17:00 IST)"
    if 17 <= h < 21:
        return "Evening (17:00-21:00 IST)"
    return "Night (21:00-05:00 IST)"


def hold_bucket(h: float | None) -> str:
    if h is None:
        return "unknown (no entry or exit time)"
    for lim, name in ((0.25, "under 15 min"), (1, "15-60 min"), (4, "1-4 hours"), (24, "4-24 hours"), (168, "1-7 days")):
        if h < lim:
            return name
    return "over 7 days"


def group_stats(trades: list[dict]) -> dict:
    nets = [float(t.get("net") or 0.0) for t in trades]
    w = [x for x in nets if x > 0]
    lo = [x for x in nets if x < 0]
    return {"trades": len(nets), "win_rate": 100.0 * len(w) / len(nets) if nets else None, "net": sum(nets),
            "avg_profit": mean(w) if w else None, "avg_loss": mean(lo) if lo else None,
            "profit_factor": (sum(w) / -sum(lo)) if lo else None}


def correlation(a: dict[str, float], b: dict[str, float], min_common: int = 5) -> float | None:
    common = sorted(set(a) & set(b))
    if len(common) < min_common:
        return None
    xs, ys = [a[d] for d in common], [b[d] for d in common]
    mx, my = mean(xs), mean(ys)
    sx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    sy = math.sqrt(sum((y - my) ** 2 for y in ys))
    if not sx or not sy:
        return None
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / (sx * sy)
