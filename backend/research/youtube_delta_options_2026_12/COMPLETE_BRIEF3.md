# List 3: list-2 videos whose rules the coder completed (the owner's ask, 11 Dec 2026)

The owner, on the list-2 videos read as `incomplete`, `ambiguous` or `concept`: "can't you add complete rules by
yourself?". These books take each video's structure as the speaker gives it and fill every gap with ONE fixed policy
(below), the same for every book, never chosen per video to look good. Every filled rule is marked `C:` in the book's
`assume` tuple, and the page says these books' rules were completed by the coder, not the speaker. Nothing is tuned on
any result and nothing is backtested (the owner: "do not do the backtest, skip the backtesting").

Not built (the page says why): pure explainers with no structure (option basics, platform or product tours, panels,
a "don't trade this" lesson); one-off fragments with no structure (a trade update, a close-out review, an exit-only
lesson, one discretionary stock trade). A position that needs a spot BTC leg (covered call, collar) was first left out
too; since CODE_BRIEF_L3.md (11 Dec 2026) it is built as its put-call-parity twin on options alone (P1-P7), in list 4 as
in list 3.

## The completion policy (C rules)

Keep everything the speaker states (an E rule, said, or an I rule, read from his worked trade) and the list-2 shared
assumptions (`A:` in dx_strategies.py's docstring and dx_export.py's SHARED). Fill only what is missing:

- C1 entry clock: BTC books open at 17:35 IST (just after Delta's 17:30 settlement); a weekly book on Friday 17:35 IST
  on the expiry nearest 7 days; a daily book every day at 17:35 on the next day's expiry; a longer book whenever flat,
  at 17:35 IST, on the expiry its days name. XAUT books open at 21:35 IST (after the 21:30 XAUT settlement). A speaker's
  own time or day always wins.
- C2 a "view" entry (bullish / bearish / sideways by judgement, a chart read by eye, a forecast): no filter: the
  structure opens on the C1 schedule.
- C3 strikes "by eye" or only in a worked example: the example's distances from its spot kept as shares of the price
  (or its delta, when the speaker gives one); a probability-in-the-money of p% = the strike nearest p delta.
- C4 a range (16-20 delta, 30-45 days, 50-75%): its first value (the list-2 rule).
- C5 a credit structure with no exit: out when it costs 50% of the credit (target) or 2x the credit (stop), checked
  every minute on the mid; else held to expiry. A speaker's own target or stop is kept and only the missing one filled.
- C6 a debit structure with no exit: out when it is worth 2x the debit (target) or half of it (stop); else expiry.
- C7 a mixed / ratio / multi-expiry structure with no exit: out at 50% of its best possible result at expiry
  (ProfitShare, TP 0.5), or when its loss reaches the risk the desk sized it on (1 R, 1% of the account); else expiry.
- C8 adjustments, rolls, partial exits and re-entries: not traded (the structure is held under its exits).
- C9 the underlying: SPX, SPY, XSP, IWM, QQQ, RUT, NIFTY, BANKNIFTY, SENSEX, single stocks and ETH -> BTC; GLD, MCX gold
  and gold on other exchanges -> XAUT. Point distances become the same share of the price.
- C10 no expiry given: BTC the listed expiry nearest 30 days; XAUT the later of its two listed expiries.
- C11 no wing width: the wing is the listed strike nearest 5% of the price beyond the short strike (BTC), 1.5% (XAUT).
- C12 a same-day (0DTE) book with no clock: opens 6.5 hours before the expiry (11:00 IST, the US 9:30 a.m. open kept
  6.5 h before its 4 p.m. close; Indian books: 11:15 IST, 9:15 kept before 15:30); out at 17:20 IST if it has a time
  exit, else at the settlement.
- C13 days beyond what the desk records (65 days): the farthest listed expiry within 65 days.
- C14 sizing: the desk's own (1% of the account at risk per unit; `Sized` for uncovered structures).

## How a part is written

Each part file (`list3/part_<X>.py`) is a fragment appended to the end of `dx_strategies.py` (before nothing: after the
registry), so it uses that module's names directly (no imports beyond `math`, `dataclasses`, `datetime` already
there). It holds the classes (named `C<nn>` for DXB-<nn>, `CG<nn>` for DXG-<nn>; private helpers prefixed `_<X>_`)
and a list `R3_<X> = [Rec(...), ...]`. Each Rec: the video id `<id>#0` (or `#n` for the n-th strategy in the reading's
`strategies` list), the channel as the reading gives it, the und / market, the class, the one-sentence rule (the page's
account name, the full completed rule), and `assume`: the A rules (mappings) and C rules (fills) that apply, each
spelled out for this book (for example `"C: no exit in the video: out at 50% / 200% of the credit (C5)"`).

Seeded history: `SEED = {"symbol": ".DEXBTUSD" | ".DEXAUTUSD", "resolution": "1h" | "1d", "bars": n}`; add
`"ohlc": True` to get `[t, open, high, low, close]` rows instead of `[t, close]` in `ctx.s["h"]` (Delta's daily candles
start at 00:00 UTC). The synthetic checks have no seed: such books warm up on the synthetic minutes.
