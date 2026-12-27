"""P&L & Activity Tracker for the Delta Exchange India real-money account (5 Dec 2026, the owner's ask).

The owner asked for one place that shows everything happening on the Delta account and whether this app is
interacting with Delta correctly: balances, positions, orders, fills, the wallet ledger, P&L, every event, the app's
records against the account, each strategy's real results, the integration's health and alerts.

STRICTLY READ ONLY. Nothing in this package can place, change or cancel an order, change leverage or margin, switch a
desk or a strategy, or write to a desk's records:
- Its Delta client (core.ReadOnlyDelta) has a single request method, `get`, with no method argument: it can only send
  GET requests. It signs them with the desks' keys (delta_rest.secrets) on its OWN connection pool, pacing and failure
  counters, so a burst of history reads never queues behind or in front of an order.
- It reads the desks' records (premium_live's trade and state collections, live_books_fixes; the options desks'
  live_opt_trades and live_opt_state) with find() only, and premium_live's in-memory watcher state by reference only.
- It writes only its own collections (prefix dtk_): copies of Delta's fills, orders and wallet transactions (deduped by
  Delta's ids), mark prices at IST day boundaries, its own observed events and alerts. Deleting them loses nothing that
  cannot be read again from Delta.

WHAT IS AUTHORITATIVE (the owner's rules):
- Delta for the account: positions, fills, wallet transactions, balances.
- The app's records for ownership: which desk, strategy and trade an order belongs to (every order this app sends
  carries a client order id "p5" + a hash of the trade id, an option's "o5"; see core.CidMap), signals, intended
  orders, decisions.
- P&L kept apart: exchange-confirmed (Delta's fills and ledger), app-calculated (the trade records), estimated (a
  funding share or an exit booked with no order), each labelled.

MODULES: core (time, exact money, the read-only client, order attribution), sync (Delta's history copied incrementally,
paced, resumable), live (positions, open orders and wallet now), options (the options desks' records, read as trades by
all the others), recon (the account against the trades, over time, with evidence), pnl (P&L, analytics, strategies,
ledger), activity (the timeline, one trade's trace), health (the integration's checks and the alert centre).
"""

from app.services.delta_tracker.core import TrackerError  # noqa: F401
