"""The twenty gold strategies that made the most at 10x in one month, paper traded forward on Delta's XAUTUSD (25 Dec 2026).

The owner's ask (25 Dec 2026), on the table "Gold: top 20 of the last month at 10x" (25 Nov - 25 Dec 2026, $100 an account and $1,000 of gold a
trade): "add these strategies to paper trading". Each as it trades today, nothing tuned, on an account of its own (catalog.GOLD20_STRATEGIES):

  ten Factory strategies   the Strategy Factory's own decision code on closed bars of every Delta minute, weekends too, as gold_versions.py
                           replays it. Judged on finished bars only: the Gold Desk's tab now and then judges a 45-minute bar whose last
                           quarter it has not read to the end, and took seven of SF0117's 48 trades of that month so
  nine of this desk's      the paper trades their own books here have recorded
  CCI-R428                 its book here already trades the copy: its recorded trades as they are
  the copy                 of the other nineteen: gold_versions.copy_trade, the real-money engine's copy of a paper trade (its median delays, wait
                           rule and stop limit, Delta's fee, spread, slippage and funding), as that table was made
  the money                Rs 10 lakh, and Rs 1 crore of gold in every trade, after wins and losses alike, nothing reinvested (catalog.Money.
                           value_inr), as the table counted. What is left is watched on the worst price of every minute: at 0.5% of the position
                           the exchange closes it, and the account is over

The best twenty of one month out of hundreds: mostly luck. Of the twelve that a longer test covers before June 2026, three made money and nine
lost. Forward paper books, never approved for real money.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

import catalog as _CAT
import gold_versions as GV

MARKET = GV.MARKET
LEV = 10.0                                       # the position, in times of the account's first money
KEEP = 0.005                                     # Delta's maintenance margin on XAUTUSD, a share of the position
GONE = 1 + 5e-6                                  # a hair more than what is left: nothing remains to trade with
AS_RECORDED = frozenset({"CCI-R428"})            # its book records the copy, not the paper trade

BOOKS = {r[0]: GV.Book(r[0], (r[1],), "V0", {}, ()) for r in _CAT.GOLD20_STRATEGIES}
MEMBERS = tuple(b.members[0] for b in BOOKS.values())
FACTORY = tuple(s for s in MEMBERS if GV.is_sf(s))
NEW = tuple(s for s in FACTORY if s not in GV.MEMBERS)          # the other two are replayed by gold_versions.py already


def papers(m, folder: Path, recorded) -> dict:
    """{strategy: the paper trades it has made}. `folder`: where the Factory's signals are kept; `recorded(book)`: a book's trades on this desk."""
    B = {tf: GV.bars(m, tf) for tf in GV.TF_S}
    sig = {**GV.signals(m, B, folder / "signals.json"), **GV.signals(m, B, folder / "month_top20.json", sids=NEW)}
    out = {s: GV.factory_trades(s, sig[s], m, B[GV.TF_OF[s]]) for s in FACTORY}
    for s in MEMBERS:
        if s not in out:
            ds = recorded(next(f"{s}|{mk}" for mk, _v in _CAT.BY_ID[s].books if mk in ("XAUUSD", "XAUTUSD")))
            out[s] = as_recorded(ds, int(m.t[-1])) if s in AS_RECORDED else GV.desk_trades(s, ds)
    return out


def as_recorded(ds: list[dict], last_t: int) -> list[dict]:
    """The trades of a book that already trades the copy, as gold_versions.copy_trade gives them."""
    return [{"side": int(d["side"]), "entry_t": int(d["entry_t"]), "entry": float(d["entry"]), "stop": d.get("stop"), "target": d.get("target"),
             "exit_t": None if d.get("open") else int(d["exit_t"]), "mark_t": last_t if d.get("open") else int(d["exit_t"]), "exit": float(d["exit"]),
             "reason": d.get("reason"), "unit": float(d["unit"]), "gross": float(d["r_gross"]) * float(d["unit"]),
             "net": float(d["r_net"]) * float(d["unit"]), "open": bool(d.get("open")), "paper_t": int(d["entry_t"]), "paper_e": float(d["entry"])}
            for d in sorted(ds, key=lambda d: d["entry_t"])]


def tenfold(trades: list[dict], m) -> list[dict]:
    """The trades as an account of a tenth of each position lives through them, one at a time: the one that takes the last of its money is
    closed by the exchange. What comes after it finds the account empty (the ledger skips it)."""
    left, out = 1.0, []                          # of the account's first money
    for c in trades:
        if left > 0:
            s, e = c["side"], c["entry"]
            a, z = int(np.searchsorted(m.t, c["entry_t"])), len(m.t) if c["open"] else int(np.searchsorted(m.t, c["exit_t"]))
            worst = m.l[a:z] if s > 0 else m.h[a:z]
            hit = np.flatnonzero(left + LEV * s * (worst - e) / e <= LEV * KEEP)
            if len(hit) or left + LEV * c["net"] / e <= 0:
                k = a + int(hit[0]) if len(hit) else z
                at = e * (1 + s * (KEEP - left / LEV))
                t = int(m.t[min(k, len(m.t) - 1)])
                c = {**c, "exit_t": t, "mark_t": t, "exit": at, "reason": "liquidated", "gross": s * (at - e), "net": -left / LEV * GONE * e, "open": False}
            left += LEV * c["net"] / e
        out.append(c)
    return out


def run(acct: str, papers_: dict, m, fund: tuple, since_t: int, have, late: float) -> tuple[list[dict], dict]:
    """(ledger documents, the last signal for the page) of one account from since_t on. A trade the desk has not recorded yet (`have`: the ids of
    those it has) is taken only when it was entered at `late` or after; one it never took costs the account nothing."""
    b = BOOKS[acct]
    sid = b.members[0]
    if sid in AS_RECORDED:
        tr = [c for c in papers_[sid] if c["entry_t"] >= since_t]
        day, today = [c["entry_t"] // GV.DAY for c in tr], int(m.t[-1]) // GV.DAY
        fate = {"last_t": tr[-1]["entry_t"], "taken": True, "why": None, "today": day[-1] == today, "n_today": sum(d == today for d in day)} if tr else {}
    else:
        tr, fate = GV.run(b, papers_, m, fund, since_t)
    tr = [{**c, "sid": sid} for c in tr if f"{acct}|{MARKET}|{sid}|{c['paper_t']}|{c['side']}" in have or c["entry_t"] >= late]
    return GV.docs(b, tenfold(tr, m), m), fate
