"""Risk limits and position sizing for ONE strategy account - pure functions, no I/O.

Each strategy is its own Rs 10 lakh account; nothing here ever reads another account.

  risk per trade      0.5% of current equity (Rs 5,000 at the start)
  daily loss limit    2% of the day's OPENING equity, counting realized P&L, open positions'
                      unrealized P&L and every charge; reaching it stops entries and closes the
                      account's open positions in an orderly way (fresh quotes, one by one)
  open positions      at most 5; trades a day at most 10; one position per stock
  position value      at most 25% of equity; all open risk to the stops at most 1.5% of equity
  losing streak       3 losses in a row -> no entries for 30 minutes
  reward to risk      at least 1.5, AFTER the round trip's charges and slippage
  leverage            1x unless Angel's margin calculator verified a lower margin for this stock

quantity = risk budget / (risk per share + slippage per share + charges per share), then capped
by cash (and verified margin), the position-value cap, the stock's liquidity, the open-risk cap
and what is left of the day's loss allowance. A quantity of zero is a rejection, never rounded up.
No averaging down, no adding to a loser, no martingale: an account never opens a second
position in a stock it holds, and never re-enters the same news setup.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class AccountState:
    strategy_id: str
    initial: float
    realized: float = 0.0           # all closed trades, net of charges
    unrealized: float = 0.0         # open positions, net of the charges to close them
    deployed: float = 0.0           # margin blocked by open positions
    opening_equity: float = 0.0     # equity at the start of today's session
    day_realized: float = 0.0
    day_unrealized: float = 0.0
    open_count: int = 0
    open_symbols: set = field(default_factory=set)
    open_risk: float = 0.0          # sum over open positions of qty x distance to the stop
    trades_today: int = 0
    loss_streak: int = 0
    last_loss_at: datetime | None = None
    halted_today: bool = False
    halt_reason: str | None = None
    entries_by_event: dict = field(default_factory=dict)
    failed_exits: int = 0

    @property
    def equity(self) -> float:
        return self.initial + self.realized + self.unrealized

    @property
    def available_cash(self) -> float:
        return self.initial + self.realized - self.deployed

    @property
    def day_pnl(self) -> float:
        return self.day_realized + self.day_unrealized


def daily_limit(state: AccountState, cfg: dict) -> dict:
    limit = state.opening_equity * float(cfg["daily_loss_pct"]) / 100.0
    pnl = state.day_pnl
    return {"limit": round(limit, 2), "day_pnl": round(pnl, 2), "hit": pnl <= -limit if limit > 0 else False,
            "warn": pnl <= -0.75 * limit if limit > 0 else False,
            "remaining": round(max(0.0, limit + pnl), 2)}


def cooldown_until(state: AccountState, cfg: dict):
    if state.loss_streak >= int(cfg["loss_streak"]) and state.last_loss_at is not None:
        from datetime import timedelta
        return state.last_loss_at + timedelta(minutes=float(cfg["cooldown_min"]))
    return None


def entry_blocks(state: AccountState, cfg: dict, symbol: str, group_id: str, now: datetime) -> list[str]:
    """Why this account may not open a new position now (empty: it may)."""
    out = []
    dl = daily_limit(state, cfg)
    if state.halted_today or dl["hit"]:
        out.append(f"daily loss limit reached ({dl['day_pnl']:,.0f} against -{dl['limit']:,.0f})")
    cu = cooldown_until(state, cfg)
    if cu is not None and now < cu:
        from app.services.news_intraday.config import IST
        out.append(f"cool-down after {state.loss_streak} losses in a row, until {cu.astimezone(IST).strftime('%H:%M')} IST")
    if state.open_count >= int(cfg["max_open"]):
        out.append(f"{state.open_count} positions open (max {int(cfg['max_open'])})")
    if state.trades_today >= int(cfg["max_trades_day"]):
        out.append(f"{state.trades_today} trades today (max {int(cfg['max_trades_day'])})")
    if symbol in state.open_symbols:
        out.append("already holding this stock")
    if state.entries_by_event.get(group_id, 0) >= int(cfg["max_entries_per_event"]):
        out.append("already traded this news")
    if state.failed_exits:
        out.append("an unresolved failed exit is outstanding")
    return out


@dataclass
class Sizing:
    qty: int
    risk_budget: float
    risk_ps: float
    slip_ps: float
    cost_ps: float
    caps: dict
    binding: str
    net_rr: float | None
    leverage: float
    margin: float
    reasons: list[str]

    def as_dict(self) -> dict:
        return {"qty": self.qty, "risk_budget": round(self.risk_budget, 2), "risk_ps": round(self.risk_ps, 4),
                "slip_ps": round(self.slip_ps, 4), "cost_ps": round(self.cost_ps, 4),
                "caps": {k: (None if v is None else int(v)) for k, v in self.caps.items()}, "binding": self.binding,
                "net_rr": None if self.net_rr is None else round(self.net_rr, 3), "leverage": self.leverage,
                "margin": round(self.margin, 2), "reasons": self.reasons}


def size(state: AccountState, cfg: dict, *, entry: float, stop: float, target_r: float, slip_bp: float,
         fee_fn, avg_bar_volume: float | None, leverage: float = 1.0, side: str = "BUY") -> Sizing:
    """How many shares, and why not more. `fee_fn(entry, exit, qty, side)` -> total charges."""
    reasons: list[str] = []
    eq = state.equity
    risk_ps = abs(entry - stop)
    slip_ps = entry * slip_bp / 1e4 * 2          # in at the entry, out at the stop
    caps: dict[str, float | None] = {}
    if risk_ps <= 0 or entry <= 0:
        return Sizing(0, 0, risk_ps, slip_ps, 0, caps, "invalid", None, leverage, 0.0, ["invalid stop distance"])
    dl = daily_limit(state, cfg)
    budget = eq * float(cfg["risk_per_trade_pct"]) / 100.0
    budget = min(budget, dl["remaining"])
    open_cap = eq * float(cfg["max_open_risk_pct"]) / 100.0 - state.open_risk
    budget = min(budget, max(0.0, open_cap))
    # charges per share at a first-guess size, then once more at the resulting size
    q0 = max(1, int(budget / (risk_ps + slip_ps))) if budget > 0 else 1
    stop_exit = stop
    cost_ps = fee_fn(entry, stop_exit, q0, side) / q0
    q_risk = math.floor(budget / (risk_ps + slip_ps + cost_ps)) if budget > 0 else 0
    if q_risk > 0:
        cost_ps = fee_fn(entry, stop_exit, q_risk, side) / q_risk
        q_risk = math.floor(budget / (risk_ps + slip_ps + cost_ps))
    caps["risk"] = q_risk
    lev = max(1.0, float(leverage))
    caps["position_value"] = math.floor(eq * float(cfg["max_position_pct"]) / 100.0 / entry)
    reserve = fee_fn(entry, entry, max(1, q_risk), side) if q_risk > 0 else 0.0
    caps["cash"] = math.floor(max(0.0, state.available_cash - reserve) * lev / entry)
    caps["liquidity"] = (math.floor(avg_bar_volume * float(cfg["liquidity_pct"]) / 100.0)
                         if avg_bar_volume else None)
    finite = {k: v for k, v in caps.items() if v is not None}
    qty = int(max(0, min(finite.values()))) if finite else 0
    binding = min(finite, key=lambda k: finite[k]) if finite else "none"
    if avg_bar_volume is None:
        reasons.append("no volume history: liquidity cap not applied")
    if qty <= 0:
        why = {"risk": "no risk budget left (daily allowance or open-risk cap)", "cash": "not enough cash",
               "position_value": "position-value cap", "liquidity": "too little volume"}.get(binding, binding)
        return Sizing(0, budget, risk_ps, slip_ps, cost_ps, caps, binding, None, lev, 0.0,
                      reasons + [f"quantity is zero: {why}"])
    cost_ps = fee_fn(entry, stop_exit, qty, side) / qty
    reward_ps = target_r * risk_ps - slip_ps / 2 - fee_fn(entry, entry + target_r * risk_ps * (1 if side == "BUY" else -1), qty, side) / qty
    loss_ps = risk_ps + slip_ps + cost_ps
    net_rr = reward_ps / loss_ps if loss_ps > 0 else None
    if net_rr is None or net_rr < float(cfg["min_rr"]):
        reasons.append(f"reward to risk after costs {0 if net_rr is None else net_rr:.2f} below {cfg['min_rr']}")
        return Sizing(0, budget, risk_ps, slip_ps, cost_ps, caps, "reward_to_risk", net_rr, lev, 0.0, reasons)
    margin = qty * entry / lev
    return Sizing(qty, budget, risk_ps, slip_ps, cost_ps, caps, binding, net_rr, lev, margin, reasons)
