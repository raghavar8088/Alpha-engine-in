"""Real money on Delta Exchange India for Premium strategies: two desks on one engine (2026-11-13, split 2026-11-14).

DESKS. Each desk has its own picks, products, switch (off / shadow / live), daily loss stop, state and trade records;
they share the Delta account, its keys and the owner's PIN, and never trade the same product.
- gold (Premium Strategies > "Real money · Delta gold"): the five gold picks of 13 Nov, CP-06 (15 Nov), TL-04's gold
  book (16 Nov), and from 18 Nov thirteen more Premium gold books and six Gold Desk H1 templates, on XAUTUSD; the
  Gold Desk Strategy Factory's top 20 on 19 Nov; 49 more on 22 Nov; three more on 24 Nov; 152 more Factory
  strategies on 27 Nov; the other 90 Premium gold books on 28 Nov (344 in all).
  Its records are the original ones (live_delta_state / live_delta_trades).
- crypto (the "Delta Exchange Live Trading" module, 14 Nov): the bitcoin strategies the owner picked from the Crypto
  tab - TH-05, TL-04 and TH-01 on 14 Nov, TD-02 on 15 Nov, five more on 18 Nov - on BTCUSD, a $20 daily stop
  (live_crypto_state / live_crypto_trades); seven more bitcoin books and two ether books (ETHUSD) on 22 Nov, six
  more bitcoin books and two more ether books on 24 Nov (32 in
  all). From 15 Nov both desks trade one contract a trade (the owner can pick $1
  to $5 of risk instead) and copy a signal seen up to 10 minutes late.
  On 14 Nov the owner moved bitcoin here from the gold desk; the gold desk's earlier bitcoin picks (TH-01, TH-05, RU-04,
  TD-02, TD-03) left it, and any bitcoin trade it still had open would be managed by it to its close.

THE ORIGINAL DESK (13 Nov). The owner asked for five bitcoin and five gold strategies from Premium Strategies to trade
REAL money on Delta, and chose the size: $5 of risk a trade and a $20 daily loss stop. Before choosing, the owner was shown the record:
since 8 Nov the desk's 107 bitcoin books lost -397R over 585 trades and its 90 gold books -166R; of the ten below, six
lose in their own 2-year backtests (700-2,900 trades each) and four were never backtested; every backtested bitcoin
strategy in the module loses after Delta's fee but one with 24 trades. None is proven. This desk exists because the
owner chose to trade them anyway, at a size meant to be affordable to lose.

THE TEN are frozen as picked on 13 Nov 2026 at 23:00 IST: the five bitcoin and five gold paper books with the best
record since 8 Nov among those with at least five closed trades and a net profit, ranked by the t-stat of their net
R a trade (R = what a trade risks).

WHAT IT DOES. It copies the paper desk's trades of those ten (premium-paper-service's premium_trades, in the box's
local MongoDB) into real Delta orders. The paper desk decides every entry and exit, and this desk never re-scans:
- A paper entry is copied only if it is seen within its desk's lag limit of its entry time (MAX_LAG_S; the bitcoin
  desk's CRYPTO_MAX_LAG_S), the market is still within DRIFT_FRAC of a risk distance of the paper entry, and the price
  is strictly between the paper's stop and target. The order is a market order of one contract, the smallest order
  Delta allows (the default from 15 Nov; skipped if that one contract would lose more than the desk's RISK_USD at the
  stop), or, when the owner picks a dollar risk on the page (RISK_MIN_USD up to RISK_USD), sized so the
  paper's stop loses at most that: contracts = risk / (|price - stop| x contract value), and never more than
  MAX_NOTIONAL_USD of notional; then a trade whose single contract would lose more than that risk is skipped.
- The paper's own stop and target go on the venue right after the fill as the trade's OWN two orders (from 15 Nov:
  standalone stop orders of the trade's size, not reduce-only, their ids on the trade). If either is refused, the
  trade is closed at once and the desk switches itself off: a real trade never stays unprotected.
- When the paper trade closes, for any reason, or disappears, its legs are cancelled first and then the trade is
  closed at the market by its own size. When a leg fills first, the other is cancelled and the close is recorded
  from that leg; legs that filled beyond the trade (both, in a very fast move) are offset at the market at once.
- Every strategy of a desk may hold a trade at the same time (the owner's choice, 15 Nov). Delta keeps one netted
  position per product, so every cycle the desk checks that the account's position equals the sum of the desks'
  trades: a mismatch makes new entries wait, and one seen on three checks switches the desk off, touching nothing.
  A trade from before (one bracket on the whole position) is managed the old way, and nothing new enters its product
  while it is open.
- The daily loss stop: once today's (IST) closed plus open P&L reaches -DAILY_STOP_USD, no new entry until tomorrow.
- Before going live, leverage is set to LEVERAGE on both products and read back. Delta's defaults, 200x on BTCUSD and
  100x on XAUTUSD, liquidate inside the strategies' stops.

MODES
- off: no new trade; open positions are still managed to their close.
- shadow: every decision is made and logged with simulated fills at the quote, and no order is sent.
- live: real orders.
Going live also needs the words REAL MONEY in the request (the page sends them). The owner's PIN is asked for going
live, flattening and changing the size only when PREMIUM_LIVE_REQUIRE_PIN=1; the owner chose no PIN on 15 Nov.
Three venue errors in a row switch the desk off (a good answer from Delta starts the count again).

MAIN CONTROL (17 Nov 2026). Both desks are one module there, "delta_live", with the ON/OFF switch in the header of the
Delta Exchange Live Trading page. OFF stops new entries on both desks whatever their own mode, and leaves the mode as it
is: a trade already open is still managed to its close, exactly as in mode off. Once neither desk holds a trade the loop
stops running altogether until the switch is back ON, when each desk carries on in the mode it was left in. A signal
from the OFF stretch is then taken only as any late-seen signal is: inside the desk's lag and drift limits.

18 NOV 2026: MORE PICKS, AND A SECOND SOURCE. The owner sent the Premium leaderboard's bitcoin and gold rows and asked
for them on these desks: five bitcoin books (TH-06, DT-02, RU-06, NJ-47, RU-03) and thirteen gold ones (BB-11, PT-04,
RU-03, SB-06, RU-04, PR-12, TP-05, DT-01, DT-03, CD-02, CP-02, RU-05, FZ-02) join the books already here; DD-03 was in
the screenshots too but trades Ether, which neither desk trades. Records are frozen at 22:00 IST (NEW_PICKED_AT).
A second batch that night (records at 23:50 IST, NEW_PICKED_AT_2): gold BG-01, JR-04, TD-04, TC-11; bitcoin TH-04,
DT-01, TH-07, NJ-27, PT-04, SB-04 (DD-04 is Ether again). Every gold book reads Delta's XAUTUSD candles on the paper
desk, so all gold signals come from Delta's own data, as the bitcoin ones always did.
The page also gains a paper view (_paper_view): each pick's paper record and open trades now, and the latest paper
trades with this desk's decision on each, so the strategies' own trades show beside the real ones.
The owner also asked for six templates of the Gold Desk's H1 forward test (EMA Ribbon Compression, Round Number Break,
Donchian Breakout fast and slow, Pivot R1/S1 Break, Keltner Breakout; 4h, XAUTUSD). They are not Premium books: the
gold desk reads their positions from the Gold Desk itself (gold_desk_positions, venue delta, h1) and treats each one
as a paper trade with the id "H1|<position_id>" (_paper_h1). The H1 record itself is untouched: this desk only reads
it. Its liveness is the Gold Desk's own (gold_desk_state "delta" last_run_at), and when those positions cannot be read
the H1 trades wait - managed again on the next good read, their stop and target resting on Delta meanwhile - rather
than being closed as disappeared.

FOLLOW EVERY PAPER TRADE (19 Nov 2026, the gold desk). The owner asked that all 30 gold strategies take a real position
whenever their paper trade does, with nothing stopping the copy. That desk has follow_all: it reads every open paper
trade of its picks however long ago it entered (and every open H1 position), and copies it, with the paper's own stop
and target, at whatever the price is now:
- no lag limit and no drift limit, and a trade already open on paper when the desk was switched on is copied too;
- a copy that cannot go in yet WAITS (nothing recorded, tried again next cycle, the reason in _WAITING for the page)
  instead of being skipped for good: the price not inside the paper's stop and target with FOLLOW_PAD_TICKS and
  FOLLOW_PAD_FRAC of the risk to spare (so a market fill cannot land past a level, which would close the trade and
  switch the desk off), a silent paper desk or Gold Desk, no quote, a failed wallet read, the daily loss stop
  (tomorrow it copies what is still open), an older one-bracket trade on the product;
- a paper trade with no stop (PR-12's ladder) gets a protective stop GUARD_STOP_FRAC from the price, because a real
  trade never stands on Delta without one; it otherwise closes when its paper trade closes, as every copy does.
What still ends a copy for good: the paper trade closing first, a refused or unfilled order. The switches (this desk's
mode, Main Control) are untouched.
Later that evening the owner widened it: "all the gold and btc strategies can place trades at the same time ... no
stop for signal to convert into positions, only thing is, buy or sell with least money/lot". So BOTH desks follow every
paper trade, and a follow_all desk has no daily loss stop and no cap on what one contract may lose (at one contract,
the default size; a dollar risk picked on the page still sizes and caps as before). Too little free margin waits for
the next pass (the wallet is read once a pass and each entry takes its margin off it). With no cap on what a contract
may lose, a copy's stop is pulled in to MAX_STOP_FRAC (7%) of the price when the paper's is farther: at 10x Delta
liquidates about 9.5% against a position, so a farther stop would never be reached, and the trade's own stop order (not
reduce-only) could open a position after a liquidation.

19 NOV 2026: THE GOLD DESK'S STRATEGY FACTORY TOP 20, A THIRD SOURCE. The owner sent the Gold Desk "Strategy Factory ·
546" board and asked for its top 20 on real money. They are not Premium books: the gold desk reads their positions from
the tab itself (factory_desk_positions, desk gold, in the Factory's own store) and treats each one as a paper trade with
the id "SF|<position_id>" (_paper_sf), exactly as the H1 positions: its stop and target (levels of XAUTUSD itself), its
exit (stop, target or the tab's hold limit). Liveness = the tab's own cycle (factory_desk_state "cycle:gold" at); an
unreadable store leaves its trades waiting, never closed. Records frozen at NEW_PICKED_AT_3 (21:29 IST, the owner's
screenshot), in R; they match the board.

22 NOV 2026: THE OWNER'S THIRD LIST, AND ETHER. The owner sent the Premium Crypto and Gold tabs, the Gold Desk's H1
"Strategy records" and its Strategy Factory board, and asked for every strategy on them on real money ("if it is
already there, skip it"; the live rules unchanged). The screenshots held the boards' winning rows; a row already on
its desk was skipped. New:
- bitcoin desk: DT-05, TL-03, RU-04, KA-01, DD-01, TD-04, TC-04 (BTCUSD), and the ether books of DD-04 and BX-02 on
  Delta's ETHUSD perpetual (0.01 ETH a contract), the first time a desk trades a second product;
- gold desk: ten Premium gold books (CP-21, YT-18, TF-01, CP-01, FL-02, MH-01, DT-02, BG-08, RU-06, JR-03), the H1
  test's Prior Session High/Low Break, and 38 more of the Factory board's top 56 (ranks 17 and 34, hidden under the
  board's sticky header in the screenshots, are inside the 56 the owner scrolled through).
Records at NEW_PICKED_AT_4 (14:30 IST, the screenshots), by the methods above (each re-proven on a frozen record).
A product that joins a desk already live never went through going live, where leverage is set (_set_mode_one): its
leverage is confirmed at LEVERAGE before its first entry (_confirm_leverage), and its signals wait until it is.

23 NOV 2026: EACH STRATEGY'S OWN SIZE AND SWITCH, AND A RANK. The owner asked, for both desks' strategies tables, for a
Rank column, a lot size per strategy (today's one contract the default, with increase and decrease) and an ON/OFF per
strategy (ON the default). Kept in the desk's state as pick_cfg["acct|mkt"] (set_pick; the last changes in pick_log):
- lots: the contracts a new trade of that strategy takes in the desk's contract sizing ("min"), 1 up to LOTS_MAX of its
  product (about $700-1,000 of notional; MAX_NOTIONAL_USD still caps every trade). A dollar risk picked for the desk
  sizes by risk instead and ignores lots. A trade already open keeps the size it was given.
- on / off: OFF takes no new real trade for that strategy (on a follow_all desk its open paper trades wait, so switching
  it back ON copies what is still open, as switching the desk on does; one that closes meanwhile is recorded as skipped);
  a real trade already open is still managed to its close, exactly like the desk's own switch.
Raising the lots or switching a strategy back ON needs the words REAL MONEY in the request (the page asks once), and
the PIN when the server requires one (PREMIUM_LIVE_REQUIRE_PIN=1), as going live does; lowering or switching OFF needs
neither, as switching the desk off never does.
RANK (_rank): the strategies in order of their expected net R a trade, best first, from all a strategy's evidence: its
own backtest (the prior: its R a trade, trusted by its number of trades plus RANK_DRIFT_SD of drift; an untested one
starts at its desk's typical backtest), its whole paper record (trades closed before its pick count RANK_PRE_W: a good
record is what got it picked, so they are partly luck), and how its real Delta copies did against their own paper
twins (the gap, pulled toward the desk's). Shown with how likely the edge is above zero. Read only: it trades nothing.

24 NOV 2026: THE OWNER'S FOURTH LIST. The owner sent the Premium Crypto and Gold tabs again (28 bitcoin and ether rows,
31 gold rows) and asked for those strategies on real money, skipping any already here, with the desks' configuration
unchanged (every signal copied; each new strategy one contract and ON, the pick_cfg default). New:
- bitcoin desk: NJ-43, TD-03, NJ-28, SC-02, NJ-37 and DD-04's BITCOIN book (BTCUSD; its ether book has been here
  since 22 Nov - a pick is (account, market), so one strategy may hold a book on each product), and the ether books
  of DD-03 and BX-01 on ETHUSD (BX-02's is a different strategy);
- gold desk: JR-05, BG-05 and JR-01.
Records at NEW_PICKED_AT_5 (00:30 IST 24 Nov), by the Premium method above (re-proven on five frozen records first).
Backtests: TD-03, JR-05 and JR-01 have their own 2-year books (results/backtest.json of youtube_channels20, gold
on its XAUUSD book as JR-03's); the channels-11 and shortlist strategies were never backtested.

24 NOV 2026 (EVENING): A THIRD BOOK, "PREMIUM GOLD STRATEGIES" (premium_gold). The owner asked for the Gold Desk H1
test's six best paper records (EMA Ribbon Compression, Pivot R1/S1 Break, Donchian Breakout fast and slow, Round
Number Break, Keltner Breakout; all 4-hour) to trade in a SEPARATE book beside the gold desk ("a separate second
book"), each strategy at its own size, set in lots or in dollars of gold per trade on its own tab. The gold desk
keeps its own copies of the same strategies at its own lots, so each of their signals opens two real positions.
- Same engine and rules as the gold desk (follow_all: every signal copied, the H1 position's own stop and target on
  Delta, the 7% stop cap, a copy waits rather than being given up); its own state and trades (live_pgold_*), its own
  switch (it starts OFF), its own lots per strategy (pick_cfg), its own records and page.
- Two desks on one product, for the first time. Delta nets an account's position per product, and every desk already
  checks the account against the sum of EVERY desk's trades (_expected_net), so the books reconcile; a trade never
  touches another's contracts (it closes only its own size and cancels only its own legs). Added for it:
  * order ids: both books copy the same H1 position (one paper id), so this book hashes it with its own cid_salt;
    the two original desks keep cid_salt "", their ids exactly as before;
  * a mismatch on a product where ANOTHER desk has a trade in flight (entering or closing) only makes entries wait
    and never counts toward switching this desk off (_in_flight_elsewhere): one book's lost order answer must not
    switch the other off. The bitcoin and gold desks share no product, so nothing changes for them.
- Going live reads each product's leverage first and sets it only when it is not already LEVERAGE (the gold desk may
  hold XAUTUSD positions when this book arms); the end state is the same for every desk.
- The page converts lots to money: status() carries each product's latest price (_prices: the freshest mark of any
  desk's open trade, else one public ticker read a minute) and USD/INR (gold_desk.usd_inr, Yahoo INR=X).
Records at NEW_PICKED_AT_6 (20:30 IST 24 Nov) by the H1 method above (re-proven on three frozen H1 records first).

25 NOV 2026: DELTA'S 100 OPEN ORDERS A PRODUCT. Delta refuses any new order on a product once the account holds 100
open orders there ("max_orders_count_exceeded", limit 100): every resting stop and target counts, and a market order
being placed is refused too. Each copy kept two orders on Delta, so the gold desk and the Premium Gold book together
filled XAUTUSD's 100 at about 50 trades, and on 25 Nov the refusals switched the gold desk off six times, 01:41
to 22:09 IST (three refused entries in a row, or a refused stop or target). The owner chose both of these that night:
- A refusal for that limit is not a venue error. The signal is skipped and recorded as "Delta's 100-order limit
  full", and the desk stays on. Until a trade on that product closes (or VENUE_FULL_RETRY_S passes), the product's
  new signals are skipped the same way without being sent (_FULL, shared by the desks). A copy whose stop is refused
  for it after the fill is closed at once, as ever (never unprotected), and the desk stays on. Any other refusal is
  handled as before.
- On APP_TARGET_PRODUCTS (XAUTUSD) a trade keeps only its stop on Delta. This server closes it at the market once the
  bid (a long) or the ask (a short) reaches its target (_app_target_hit, every pass, also while its paper source
  cannot be read), cancelling the stop first, so the close itself always fits under the limit. One order a trade
  instead of two: room for about 100 trades. Trades already open hand their target over: the resting target is
  cancelled (CONVERT_PER_PASS a pass a desk) and watched by this server from then on; one found filled, wholly or in
  part, closes as the venue target. A target cancelled on Delta by anyone else is handed over too, never put back.
  Bitcoin and ether keep both orders on Delta.

27 NOV 2026: THE OWNER'S FIFTH LIST, THE FACTORY BOARD'S TOP 209. The owner sent the Gold Desk's "Strategy Factory
· 546" board (ranks 34 to 209, scrolled through), its "Factory Top 1-25" table and the H1 records, and asked for them
on real money, trading as the others do ("if already present skip, add the remaining"). Asked which ranks (one
screenful, 97-113, and the board's top 33 were not in the screenshots), the owner chose ranks 1-209. 57 of the 209
were already picks (ranks have moved since 22 Nov; SF0487, a pick, is now below 209 and stays), and every H1
template shown was already here, so 152 Factory strategies join, in board order, each at one contract and ON (the
pick_cfg default). Records at NEW_PICKED_AT_7 (00:15 IST 27 Nov) by the Factory method above, re-proven first on
four frozen records (SF0181 and SF0243 of 19 Nov, SF0344 and SF0476 of 22 Nov); every one's trade count equals the
board's. 49 of the 152 held an open tab position at the pick: this follow_all desk copies them on its first pass.
With 254 strategies on one product, Delta's 100 open orders on XAUTUSD (shared with the Premium Gold book, one stop a
trade) is the binding limit: a signal past it is skipped as "Delta's 100-order limit full" (25 Nov), never queued.

28 NOV 2026: HYBRID STOPS, THE WATCHER AND THE SAFETY STOP. The owner wants up to 500 gold strategies holding trades at
once, past Delta's 100 open orders a product, and asked that a target touched only for a moment is still taken (27 Nov
11:00 IST: a $12 spike inside one minute was missed between two 23-second passes, and ten Factory trades closed half an
hour later at the paper exit, about $20 an ounce below their targets). After a look at Delta's API (no documented
open-order cap; 20,000 rate units per 5 minutes; its "deadman switch" only CANCELS orders; one bracket per position;
the public l1_orderbook stream, measured at about one best bid / ask a second for XAUTUSD) the owner chose a hybrid, on
APP_STOP_PRODUCTS (XAUTUSD; bitcoin and ether unchanged):
- only the STOP_SLOTS (80) stops nearest the price rest on Delta, all desks on the product together; every other stop is
  watched by this server (legs.stop_app), like every target there. A new trade's stop rests on Delta while there is room
  (and is watched when Delta refuses it for the 100 orders, never closed for that); each cycle the rotation puts the
  watched stops that come near onto Delta and takes far ones off (ROTATE_HYST, at most ROTATE_PER_CYCLE each way);
- the watcher (watch(), beside loop()) keeps Delta's ob_l1 stream (l1_orderbook until 30 Dec 2026) and every WATCH_POLL_S looks at every open
  trade: a watched target or stop reached - judged on the highest / lowest bid and ask since its last look, so a spike
  counts - or the price GAP_HOLD_S past a resting stop's limit (a stop-limit Delta would not fill) closes the trade at
  the market at once. When the stream is silent it reads the REST ticker; the desk passes check the same every pass;
- one SAFETY STOP on Delta for the desks' whole net position on the product: a reduce-only stop-market on the mark
  price, SAFETY_BUFFER beyond the farthest stop on the losing side, so it never fires while this server runs but a big
  move cannot run to liquidation while it is away. A fill books every open trade on the product closed at its price
  (their own resting stops taken off first: they are not reduce-only); this is checked first in every cycle and before
  the watcher closes anything, since the position would be gone;
- every change to a live trade on such a product, or to its orders, holds the product's lock (_plock): the desk passes
  (a trade at a time, re-read under it), entries, the watcher, the rotation and the safety stop never act at once.

28 NOV 2026: THE OWNER'S SIXTH LIST, EVERY PREMIUM GOLD BOOK. The owner asked for all the gold strategies of the
Premium Strategies module on real money ("skip those already present, add all the remaining, do not miss any"), the
ones never backtested or without a paper trade yet included. The paper desk holds 127 gold books: 85 on market
XAUTUSD ("Gold (Delta XAUTUSD, 0.001 contracts)") and 42 on XAUUSD ("Gold (Delta XAUTUSD)"), both on Delta's XAUTUSD
candles (catalog.LABEL). 37 were already picks, so 90 join, each at one contract and ON (the pick_cfg default): 24 of
the 20-channel study, 19 of the channel shortlist, 17 of the crypto playlist, 16 of Gold strategies v2 (channels
21-40), 8 of Booming Bulls, 3 of the 11-channel study, 2 of The Trade Room and 1 of the top-20 study. The list was read
from the accounts' own market labels and checked against every gold trade's market key (108 books have traded gold, 19
never have). Nine of the 90 held an open paper trade, copied at once on the desk's first pass after the restart (VS-02,
DE-04, RU-07, RU-01, TL-01, TL-02, DT-06, PT-01, BO-01). Records at NEW_PICKED_AT_8 (00:40 IST 28 Nov) by the
Premium method above, re-proven first on five frozen records (JR-05, BG-05 and JR-01 of 24 Nov, JR-03 and BG-08 of 22
Nov). Backtests: the 20-channel books' own 2-year XAUUSD books (results/backtest.json, worded as the 17 before them);
the Booming Bulls and top-20 books the study's hold-out of the variant on paper (as BB-11, YT-14 and YT-18); the rest
were never backtested. The 27 Nov Factory names carried a mis-encoded middle dot (an A-circumflex before each one),
mended here: a pick's name is only shown and stamped on its trades, never matched. With 344 strategies on XAUTUSD,
more trades than the 80 resting slots may be open at once: the hybrid stops above cover that.

3 DEC 2026: MATCHING THE ACCOUNT FROM THE PAGE. At 19:51 IST the whole BTCUSD and ETHUSD positions were closed on
Delta's own site (reduce-only market buys of 9 BTCUSD and 2 ETHUSD, no client order id), while four trades here stayed
open, their own stops still resting on Delta (not reduce-only: one that fired would open a position nobody holds); and
XAUTUSD held 22 contracts no trade owned. The owner asked for both directions on the page:
- "positions closed on Delta: list those trades here and allow closing them here too" - book_closed: one open trade
  that Delta no longer holds is booked closed with NO order: its own stop and target on Delta are cancelled first, and
  its exit is the newest order on Delta not sent by this app that closed its side after it opened (the order history;
  every order this app sends has a client order id starting "p5"), else the market price then. It is allowed only
  when the account, read again under the product's lock, shows Delta does not hold it (_bookable: the trades' net
  differs from the account's and booking it moves the net toward the account's without passing it; trades of both
  sides that net to the account are all held). When Delta holds nothing on a product while the trades' net is not
  zero, book_all_closed books every open trade on it, on every desk (one at a time could stall with both sides open).
  Close now (2 Dec) refuses a trade when Delta holds none of the trades' side it is on (_side_unheld) and none of its
  own legs filled, since its market order would then open a position instead of closing one.
- "trades closed here but still open on Delta: an option to close them on Delta" - close_unmanaged: ONE reduce-only
  market order for contracts Delta holds beyond every desk's open trades (_split), never more than that number read
  again first, so it can only take the account toward the trades, never open or flip a position.
Neither acts while a trade on the product is being entered or closed (the account may not show it yet). Both need the
words REAL MONEY (and the PIN when the server requires one), change no switch, and are logged (live_books_fixes, which
the page lists; nothing that trades reads it). books_report gives each row the split, the trades with whether each may
be booked, the outside order and the close order. The same night TL-03's paper exit closed its two copies with market
buys on an account that held no BTCUSD, opening 2 contracts, so the account read +4 against the trades' +1 and TH-04's
short (closed by the 19:51 buy) no longer showed as missing: such a trade is now listed as `maybe`, only when the
order history shows an order not sent by this app that closed its side after it opened (_maybe_book).

4 DEC 2026: MATCH THE ACCOUNT TO THE TRADES. The owner, on XAUTUSD at 10:03 IST: "trades in the application and delta
exchange are not matching, fix this". Delta held -26 and the trades -48: the same 22 contracts Delta has held beyond the
trades since 1 Dec (+192 against +170 the night before), now that the trades' net is short. _split reads a gap only by
the nets' signs, so the page called them 22 short contracts "closed on Delta", with no order on Delta to show for it,
and offered to book shorts. A gap with no such order is contracts no trade owns netted into the position. The fix the
caution has named since 1 Dec (`fix`) is to trade the difference on Delta, and match_account now sends it from the
page: ONE market order of the difference (_match_order), reduce-only whenever it only takes the position toward flat,
else a plain market order (it then opens or adds the contracts the trades already hold and the account does not).
Refused unless the difference, read again under the product's lock with no trade on it entering or closing, is
exactly the side and size the page showed. No trade, switch or P&L here changes; it is logged like the others.
books_report gives each row `match` (that order) and, with `unheld`, `history_read` (the order history was read: an
`outside` of None then means no order closed them).

5 DEC 2026: A FIFTH BOOK, "PREMIUM STRATEGIES SET 01" (premium_set01), THE BITCOIN DESK'S THIRD TAB. The owner sent
twelve rows of the Premium Strategies board's Crypto tab (every one in profit on paper) and asked for them on real money
as a new group, "Premium Strategies Set 01", skipping any already here. Eight are the bitcoin desk's own picks on BTCUSD
(DT-05, RU-06, TH-05, SC-02, TH-06, DT-02, SB-04, DT-01; DT-05, TH-05 and DT-02 are also in the Premium 7 book), so they
stay where they are, at the switches and lots the owner set there (on 5 Dec five of them were switched OFF on the
bitcoin desk). The other four are this book: TD-11 and CP-14 on BTCUSD, and the ETHER books of SA-02 and DD-01 on ETHUSD
(DD-01's bitcoin book is a bitcoin desk pick; a pick is (account, market)).
- Same engine and rules as the Premium 7 book: follow_all (every paper trade copied, however late, with its own stop and
  target on Delta, the 7% stop cap), one contract a strategy until its lots are changed; its own state and trades
  (live_pset01_*), switch (it starts OFF), lots, notes, records and tab. Order ids salted "pset01|", as every book that
  shares a product. No history_from: none of the four has traded on another desk.
- Its products are the bitcoin desk's, so the account check (_expected_net, books_report) sums its trades with that
  desk's and the Premium 7 book's, and each trade closes only its own contracts. Going live reads both products'
  leverage and sets 10x only where it is not already.
- Added LAST in DESKS: every other desk's loop order and order ids, and the hybrid products' owner (_owner), unchanged.
- The paper desk is told the four (live_priority): its quick pass runs TD-11's bitcoin book (a channel book); CP-14 (a
  Crypto-playlist book) and the two ether books run in every full pass, as the bitcoin desk's ether books do.
Records at NEW_PICKED_AT_9 (17:30 IST 5 Dec) by the Premium method above, re-proven first on three frozen records (TH-05,
DT-05 and DD-04's ether book) through the app's read API: closed paper trades with qty > 0. TD-11's board shows 9 trades:
one more was taken on paper past the sizing limits (paper_qty, qty 0), which no real-money desk copies. None of the four
was ever backtested (Channel shortlist and Crypto playlist strategies).

5 DEC 2026 (NIGHT): A SIXTH BOOK, THE GOLD DESK'S OWN "PREMIUM STRATEGIES SET 01" (premium_gold_set01), ITS THIRD TAB.
The owner sent twenty gold rows of the Premium Strategies board and asked for them on the gold desk as a group named
"Premium Strategies Set 01", skipping any already there; nineteen were (the gold desk copies every Premium gold book),
and the owner then asked: "even if already there the strategies add in this set also, show all the trades history
related to these existing strategies". So:
- All twenty, in the board's rank order (YT-18, CP-22, CP-27 and CP-24 on their XAUUSD market key, the others on
  XAUTUSD; product XAUTUSD for all), with the gold desk's own name and backtest note for each of its nineteen.
- history_from="gold": its page shows each strategy's real record and real trades on the gold desk (at the pick 203
  closed and 1 open, under HISTORY_TRADES_N), read only; this book's own trades, results and P&L stay its own, so the
  page's account totals count each real trade once.
- Same engine and rules as the Premium Gold book: follow_all, its own state and trades (live_pgset01_*), switch (it
  starts OFF), lots, notes and tab; order ids salted "pgset01|". With both books on, each of the nineteen's signals
  opens a copy in each book, at each book's lots - as the Premium Gold book's six H1 strategies already do.
- XAUTUSD is a hybrid product: this book's stops share the 80 resting slots, and its targets the app's watch, with
  every other gold book (all desks on the product together); the gold desk keeps the one safety stop (added LAST, so
  _owner and every other desk's loop order are unchanged). The account check sums every gold book.
- The paper desk is told TNU-02's book (the one new Premium book: 165 in all); the nineteen were told already.
Records at NEW_PICKED_AT_10 (22:30 IST 5 Dec) by the Premium method, re-proven first on 14 of the gold desk's 19
frozen records of the same strategies; the other five, all of the 28 Nov batch (CP-22, CP-27, CP-24, TS-04, TP-02),
now count one or two more trades closed before their freeze - trades of the morning of 27 Nov that batch did not have.

5 DEC 2026 (NIGHT, LATER): ONE LOT SIZE PER STRATEGY ON EVERY DESK, AND EVERY DESK'S HISTORY OF ITS STRATEGIES ON THE
OTHERS. The owner: "I want the same lot size for the strategies; even if the desks are separate the lot should be the
same: wherever I change the lot, it should change wherever the strategy is listed", "as of now, if a strategy at any
desk holds the highest changed lot size, keep that in the remaining desks where that strategy is listed", and "the
trade history will be shared on each desk if the strategy is part of that desk". So:
- A strategy two or more desks list (the same "acct|mkt", so the same product) has ONE lot size: set_pick writes a
  change on every such desk (each logs it, `via` the desk it was set on), and a change that raises it on any of them
  needs the words, as a raise always does. Only the lot size: each desk keeps its own ON/OFF switch (switching it off
  in one desk is how a signal trades in one desk only), and a trade already open keeps its size.
- sync_shared_lots, from the first pass after the deploy (cycle), gives every shared strategy the highest lot size any
  of its desks holds - once for each set of shared strategies (premium_meta live_lots_shared records it), so a new
  desk or pick is brought in line and a later change is never undone. On 5 Dec: the bitcoin desk and the Premium 7
  book (DT-05, TH-05, DT-02 and the others both list), the two gold books' six H1 templates, the gold desk and the
  gold Set 01's nineteen.
- _history: every desk shows its strategies' real trades on every other desk that lists them, each row with its desk
  (`book`); "others" when they come from more than one. Read only, apart from the desk's own record, as before.

5 DEC 2026 (NIGHT, LAST): ONE REAL TRADE A SIGNAL ACROSS THE BOOKS. Asked whether a strategy in three books at 7 lots
opens one 7 or three, the owner chose ONE trade of 7 lots in all. So a paper trade of a strategy several desks list goes
to the first desk in DESKS order that is live with the strategy ON (the gold desk before the Premium Gold book and the
gold Set 01; the bitcoin desk before the Premium 7 book); every other desk listing it copies nothing of it - its page
shows the signal "on another book" and the trade in its history (_history). A desk that decided not to take it (the
strategy OFF there, a skip) never blocks the next. Trades already open in two books when this went in are managed to
their close as before. ONE_TRADE_A_SIGNAL (env PREMIUM_LIVE_ONE_TRADE_A_SIGNAL, default on); off, each desk copies its own.

8 DEC 2026: TWO DESKS ON DELTA SUB-ACCOUNTS OF THEIR OWN, "PREMIUM CRYPTO DESK" AND "PREMIUM GOLD DESK". The owner:
"create two more tabs, the Premium Crypto Desk and the Premium Gold Desk ... configure the new Delta Exchange
sub-accounts for the real-money trading ... same like the current desks are working ... for the gold one sub-account
and the crypto another ... do not change anything in the existing live trading", with a key file for each
sub-account. Asked which strategies they start with, the owner chose "Empty, I'll send lists". So:
- Desk.account names the Delta account a desk trades: "" the account every desk traded until now (a sub-account
  since 5 Dec, its keys in delta_rest's SECRETS_FILE), else one of ACCOUNTS - "crypto_sub" (the Premium
  Crypto Desk) and "gold_sub" (the Premium Gold Desk), each signing with its own key file
  (/app/backend/.delta_crypto_sub_secrets and .delta_gold_sub_secrets) and never with the environment's keys.
- D, the client every call here uses, is the current desk's account's (_AccountClient): a desk on the original account
  gets the original client, exactly as before.
- Delta nets each product into one position per account, and counts its 100 open orders a product per account. So
  every check of an account counts the desks on that account only (_peers): the books check and the page's caution
  (_expected_net, books_report and what the page fixes from it), the hybrid stops' 80 resting slots, the safety stop
  and its owner (_owner), the watcher's safety check, the trades in flight, the 100-order refusals (_FULL), the
  product locks (_plock), the gap checks and the order history's outside orders - each cache keyed per account
  (_ak: the original account's keys exactly as before). One real trade a signal, the shared lot size and the shared
  trade history are among the desks of one account too: a strategy listed on a sub-account desk and on a desk of the
  original account trades in both (two accounts), at each desk's own lots, each page showing its own account's trades.
- The two desks started with no strategies and OFF. The owner's lists came that night (9 Dec): six of the bitcoin
  desk's books on the Premium Crypto Desk, eleven of the gold desk's on the Premium Gold Desk, each that desk's own
  pick unchanged (PREMIUM_CRYPTO_DESK_PICKS, PREMIUM_GOLD_DESK_PICKS). Each desk has its own switch, lots, state and
  trades (live_pcdesk_*, live_pgdesk_*), order ids salted "pcdesk|" / "pgdesk|", added LAST in DESKS: every other
  desk's loop order, order ids and each product's safety-stop owner stay as they were. The page's "what Delta holds"
  boxes for a sub-account (`subaccount` in its status: its keys set, its user id, its wallet) are read at most once a
  minute.
- Going live on a sub-account desk is refused only when its key is not its own: the original account's key, or a key
  that reads the same Delta account (user id) as the original account's - its trades would then mix with the six
  desks' own on one netted position. A user id Delta does not give is a warning, as STAYS_ON has it.
- Nothing changes for the six desks on the original account: the same client, the same desks in every check, the
  same caches and locks, the same records and page figures.

9 DEC 2026 (NIGHT): TNU-02 ON THE PREMIUM GOLD DESK. The owner, with a screenshot of its row on the Premium Strategies
Gold board: "add this strategy to the premium gold desk tab strategies list ... this strategy also should trade with
the real money like existing strategies in the desk". TNU-02 (Trading Nut, the Version 2 gold list) is on no gold desk
book, so the desk's twelfth strategy is the gold Set 01's own pick, unchanged (its paper book, record at its pick and
backtest note): one lot and ON, the pick_cfg default, on a desk the owner keeps ON - so its signals trade real money on
the gold sub-account from the first cycle, its lots the owner's to set on the page. Nothing else changes.

9 DEC 2026 (NIGHT): TWO MORE ON THE GOLD SET 01. The owner sent two rows of the Premium Strategies board, XS-04 (the
YouTube 50 list) and ARA-01 (the Version 2 gold list), and asked for them on the gold desk's "Premium Strategies Set
01". Neither is on any other book. They are added LAST in PREMIUM_GOLD_SET01_PICKS, with their own pick time
(NEW_PICKED_AT_11, 23:45 IST) and records by the Premium method; the twenty, the book's settings and every other desk
are unchanged. The book is live: from the deploy on, each strategy's signals open real trades here at its own lots (1
until the owner changes them) - one real trade a signal, and this is the only book listing them. The paper desk is told
their two books (live_priority, 167 Premium books).

10 DEC 2026: STRATEGIES ADDED FROM THE PREMIUM STRATEGIES PAGE. The owner asked for a control on the Premium Strategies
page's Crypto and Gold leaderboards that adds a strategy to this module: a gold one to the Main Desk (the gold desk) or
the Premium Gold Desk, a crypto one to the Premium Crypto Desk; and the same on the Main Desk's strategy rows, a gold one
to the Premium Gold Desk and a crypto one to the Premium Crypto Desk (there a Gold Desk H1 or Strategy Factory strategy
too: added only as another desk's pick of it, its template with it, as the Premium Gold Desk's five Factory ones were).
So a strategy ("acct|mkt", the leaderboard row's and the desk table's own key) can be added to one of PAGE_DESKS with no
deploy (add_pick; POST /live/desk/{desk}/add-pick). It is kept
in that desk's state (added_picks: the pick as it was made, with added_at, the time) and joins the desk's list LAST: at
once on this server, and after a restart at the first pass or page read (_load_added). It is the pick a deploy would
have added:
- a Premium paper book on a product the desk trades: a gold book (paper market XAUTUSD or XAUUSD) on Delta's XAUTUSD, a
  bitcoin or ether book on BTCUSD or ETHUSD (ether joins the Premium Crypto Desk as it joined the bitcoin desk on 22
  Nov: its leverage is confirmed before its first entry);
- its name, backtest note, record and pick time those of another desk's pick of it, when one has it (a strategy's data
  the same in every set that lists it); else its paper account's name, "never backtested here" (the rank counts it
  untested) and its record now by the Premium method (closed paper trades with qty > 0, in R), its pick time the add;
- ON, at one lot as every new pick - but at the lot size the strategy has on another desk of the same Delta account (one
  lot size a strategy), and at the size the page names when it names one (written on every desk of the account that
  lists the strategy, as set_pick writes it);
- it needs the words REAL MONEY (and the PIN when the server requires one): from the desk's next pass its signals are
  real orders, and on these follow_all desks a paper trade of it open now is copied too.
Removed from the page (remove_pick): only a strategy the page added, and only while no trade of it is open on that desk
(switch it OFF in the desk's table, and remove it once the trade has closed). A change waits for the desk's pass in
progress to end (its lock), so a pass never sees its list change. The desks' own lists, switches and every other rule
are unchanged; GET /live/page-picks tells the page what the four desks list.

10 DEC 2026 (LATER): A DESK, THE OTHER OR BOTH. The owner: "if gold strategy is there, I can add it to only the main gold
desk, or only to the premium gold desk, or I can add it to both; same for crypto BTC strategies" - a checkbox for each
desk, changed at any time. So the bitcoin desk (the Main Desk's "Delta Exchange Live Trading", on the original account)
takes page-added bitcoin and ether books too (PAGE_DESKS), as the gold desk takes gold ones. The page ticks and unticks:
ticking adds the strategy (add_pick), or switches it ON where it is listed and OFF (set_pick: the words and the PIN as
ever); unticking removes one the page added (remove_pick), or switches it OFF (a desk's own, or one with a trade open
there, which then closes as ever). Ticked on both desks of a market it trades on both Delta accounts: a real trade on
each a signal, at each desk's own lots (lots are shared, and one real trade a signal holds, only within one account).

24 DEC 2026: A STRATEGY FACTORY STRATEGY NO DESK LISTS. The owner's "do it" to four Factory strategies on both gold desks.
Until now add_pick took a strategy of the Gold Desk's "Strategy Factory · 546" tab only as another desk's pick of it, so one
that no desk had ever listed was refused. It now takes any of the 546 on a gold desk by its id and the tab's market
("SF0023|XAUTUSD"): the pick every other Factory strategy is (GOLD_SF, its template its id), its name the Factory
catalogue's, its record its own closed tab positions now (_sf_new). The rest is every page-added strategy's: the words, ON at
one lot, the desk's lock, kept over a restart, remove_pick. No strategy joins a desk by itself.

1 JAN 2027: DELTA LIVE TELEGRAM TRADING (the owner: the signals of the Telegram channels they add, as real positions; two
desks, crypto on the Premium Crypto Desk's sub-account and gold on the Premium Gold Desk's). Two more desks, LAST in DESKS,
OFF at first and empty: "tg_crypto" and "tg_gold". A channel stands where the others have a strategy (src TELEGRAM); its
signals come from telegram_delta.py (papers), each target of a signal its own trade. Everything else is the engine's as it
is. What only these two desks have: the crypto desk's products follow its signals' coins (Desk.coins); a signal is taken
within 10 minutes of its entry price or left, never past half way to its first target, never across a wide spread; a stop
is pulled in further on a coin Delta would liquidate earlier; a stop-limit the price jumped past is closed at the market on
every coin; a silent signal reader closes nothing. No other desk's rules, trades or order ids change.
"""

from __future__ import annotations

import asyncio
import contextlib
import contextvars
import hashlib
import hmac
import json
import logging
import math
import os
import re
import time
from dataclasses import asdict, dataclass, fields as dataclass_fields, replace as dataclass_replace
from datetime import datetime, timedelta, timezone
from statistics import NormalDist

from app.services import delta_rest as DR
from app.services import telegram_delta as TG
from app.services.delta_rest import Delta, DeltaError, Product, fmt_tick

logger = logging.getLogger("premium_live")

IST = timezone(timedelta(hours=5, minutes=30))
RISK_USD = float(os.getenv("PREMIUM_LIVE_RISK_USD", "5"))              # the gold desk
DAILY_STOP_USD = float(os.getenv("PREMIUM_LIVE_DAILY_STOP_USD", "20"))
CRYPTO_RISK_USD = float(os.getenv("PREMIUM_CRYPTO_RISK_USD", "5"))       # the crypto desk (the owner's choice, 14 Nov)
CRYPTO_DAILY_STOP_USD = float(os.getenv("PREMIUM_CRYPTO_DAILY_STOP_USD", "20"))
MAX_NOTIONAL_USD = float(os.getenv("PREMIUM_LIVE_MAX_NOTIONAL_USD", "2500"))
LEVERAGE = int(os.getenv("PREMIUM_LIVE_LEVERAGE", "10"))
MAX_LAG_S = int(os.getenv("PREMIUM_LIVE_MAX_LAG_S", "300"))
CRYPTO_MAX_LAG_S = int(os.getenv("PREMIUM_CRYPTO_MAX_LAG_S", "600"))   # the bitcoin desk (the owner's choice, 15 Nov)
GOLD_MAX_LAG_S = int(os.getenv("PREMIUM_GOLD_MAX_LAG_S", "600"))       # the gold desk too, when it went live (15 Nov)
SIZING_DEFAULT = os.getenv("PREMIUM_LIVE_SIZING", "min")   # "min": one contract a trade, the owner's choice on 15 Nov
REQUIRE_PIN = os.getenv("PREMIUM_LIVE_REQUIRE_PIN", "0").strip() == "1"   # the owner chose no PIN on 15 Nov
RISK_MIN_USD = 1.0             # the lowest risk a trade the owner can pick on the page; the highest is the desk's own
PRIORITY_REFRESH_S = 600       # the books named to the paper desk (live_priority) are re-written at least this often
DRIFT_FRAC = float(os.getenv("PREMIUM_LIVE_DRIFT_FRAC", "0.30"))
TICK_S = int(os.getenv("PREMIUM_LIVE_TICK_S", "20"))
MISSING_GRACE_S = 300          # a paper trade gone this long is treated as closed
DESK_STALE_S = 1200            # the paper desk silent this long: no new entry
DESK_DEAD_S = 3600             # ... this long: open positions are closed (nothing can manage them)
# A desk that follows EVERY paper trade (the gold desk, the owner's ask on 19 Nov 2026; see FOLLOW EVERY PAPER TRADE)
FOLLOW_PAD_TICKS = 5           # it enters only with the price this many ticks inside the paper's stop and target ...
FOLLOW_PAD_FRAC = 0.10         # ... and this share of the paper's risk, so a market fill cannot land past a level
GUARD_STOP_FRAC = 0.03         # a paper trade with no stop at all (PR-12's ladder): its real copy's stop, 3% away
MAX_STOP_FRAC = 0.07           # a copy's stop is never farther than this from its price: at LEVERAGE 10x Delta liquidates
#                                a position about 9.5% against it, so a farther stop would never be reached (and the
#                                trade's own stop order, not reduce-only, could later open a position nobody holds)
MARGIN_BUFFER = 1.25           # free balance needed: margin x this
# Delta's 100 open orders a product (25 Nov 2026, see 25 NOV 2026 above)
APP_TARGET_PRODUCTS = frozenset(x.strip().upper() for x in os.getenv("PREMIUM_LIVE_APP_TARGET", "XAUTUSD").split(",")
                                if x.strip())   # their trades keep only the stop on Delta; this server takes the target
VENUE_FULL = "Delta's 100-order limit full"
APP_TARGET_WHY = "target reached, closed by the app"
VENUE_FULL_RETRY_S = 120       # after that refusal a product's new signals are skipped unsent until a trade on it
#                                closes, or this long has passed
CONVERT_PER_PASS = 10          # open trades whose resting target is handed to this server, at most this many a pass
TARGET_QUOTE_TTL_S = 5         # the target check's quote: one read a product per pass, shared by the desks
# Hybrid stops (28 Nov 2026, see 28 NOV 2026 above): on these products a trade's stop rests on Delta only while it is
# among the STOP_SLOTS nearest the price (all desks on the product together); the others are this server's to watch
APP_STOP_PRODUCTS = frozenset(x.strip().upper() for x in os.getenv("PREMIUM_LIVE_APP_STOP", "XAUTUSD").split(",")
                              if x.strip())
STOP_SLOTS = int(os.getenv("PREMIUM_LIVE_STOP_SLOTS", "80"))   # resting trade stops a product, under Delta's 100 orders
ROTATE_PER_CYCLE = 10          # resting stops moved (taken off or put on Delta) a cycle, at most, each way
ROTATE_HYST = 0.75             # a watched stop takes a resting one's place only when nearer than this share of its distance
APP_STOP_WHY = "stop reached, closed by the app"
GAP_STOP_WHY = "the price jumped past its stop's limit, closed by the app"
GAP_HOLD_S = 2.0               # the price past a resting stop's limit this long: closed by the app at the market
SAFETY_WHY = "Delta's safety stop for the whole position"
SAFETY_BUFFER = 0.005          # the safety stop sits this share beyond the farthest stop on the losing side ...
SAFETY_MOVE = 0.0025           # ... and is moved only when that level changes by more than this share (or the size or side)
WATCH_POLL_S = 1.0             # the watcher checks every open trade's stop and target this often
WATCH_TRADES_TTL_S = 2.0       # ... reading the open trades from the database at most this often
STREAM_STALE_S = 6.0           # Delta's live quote stream silent this long: the watcher reads the REST ticker instead (4 s until 30 Dec 2026)
STREAM_DEAD_S = 15.0           # ... and connected but silent this long (Delta repeats an unchanged price every 5 s): connect again
# 30 Dec 2026: Delta's public address and its ob_l1 channel (a best bid / ask every 100 ms). The old address refuses
# l1_orderbook since Delta retired its public channels there, so the watcher had been reading the REST ticker.
WS_URL = os.getenv("DELTA_WS_URL", "wss://public-socket.india.delta.exchange").strip()
# Each strategy's own size (23 Nov 2026): the contracts a new trade takes in contract sizing, 1 (the default, the size
# every trade had before) up to its product's cap here - about $700-1,000 of notional at late-November prices.
LOTS_DEFAULT = 1
LOTS_MAX = {"BTCUSD": 10, "ETHUSD": 30, "XAUTUSD": 250}
PICK_LOG_N = 200               # the last changes to the strategies' sizes and switches kept in the desk's state
# Strategies added from the Premium Strategies page (10 Dec 2026, add_pick): the desks that take them, each with the
# Delta products a page-added strategy may trade there, and each paper market's Delta product. The bitcoin desk (the
# Main Desk's, on the original account) joined later that evening: a crypto strategy to it, to the Premium Crypto Desk
# or to both, as a gold one to the gold desk, the Premium Gold Desk or both.
PAGE_DESKS: dict[str, tuple[str, ...]] = {"gold": ("XAUTUSD",), "crypto": ("BTCUSD", "ETHUSD"),
                                          "premium_gold_desk": ("XAUTUSD",),
                                          "premium_crypto_desk": ("BTCUSD", "ETHUSD")}
PAGE_PRODUCT = {"XAUTUSD": "XAUTUSD", "XAUUSD": "XAUTUSD", "BTCUSD": "BTCUSD", "ETHUSD": "ETHUSD"}
PAGE_ADDED_MAX = 500           # page-added strategies one desk keeps: a bound on its state document, not on trading
PAGE_NAME_MAX = 240            # characters of a name the page sends, used only when the server knows none
PAGE_KEY_MAX = 80              # characters of a strategy's key ("acct|mkt")
# The rank (23 Nov 2026, _rank): expected net R a trade from the backtest, the paper record and the real copies.
# 29 Nov 2026 (the owner: "apply this ranking"): tier first - a luck check of the record since the pick - then that
# expected R; a backtest discounted harder; warnings, paper risk, overlap and dollars a day beside it (see _rank).
RANK_BT_KEEP = 0.5             # the share of a backtest's difference from its desk's average backtest that carries into
#                                live trading (studies find live results well below their backtests)
RANK_DRIFT_SD = 0.15           # how far (R a trade) a backtest's edge may drift before live trading, beyond its own noise
RANK_UNTESTED_SD = 0.20        # an untested strategy's prior spread around its desk's typical backtest
RANK_POOLED_SD = 0.15          # the H1 templates: only their pooled backtest is known
RANK_PRE_W = 0.25              # paper trades closed before the pick count this much: their record is why it was picked
RANK_SD_MIN, RANK_SD_MAX, RANK_SD_N = 0.7, 4.0, 8   # a record's own R spread once it has RANK_SD_N trades, kept in range
RANK_SD_DEFAULT = 1.3          # ... and before that, its desk's median (this when no record has enough trades)
RANK_R_CLIP = 10.0             # one trade counts at most this many R either way
RANK_GAP_K = 10.0              # real-vs-paper gap: a strategy's own pairs weigh against this many of the desk's
RANK_GAP_CLIP = 5.0
RANK_PROVEN_P, RANK_PROMISING_P = 0.95, 0.80   # the chance after luck for Proven and for Promising ...
RANK_PROVEN_N = 30             # ... each with at least this many paper trades since the pick
RANK_RECENT_N = 100            # "fading": its last 100 trades (the last half under 200) against the ones before ...
RANK_FADE_MIN_N = 20           # ... judged from this many trades
RANK_WEEKS_MIN = 4             # "uneven": judged from this many IST weeks with a trade
RANK_COST_MIN_N = 10           # "double costs": judged from this many trades whose costs the paper desk recorded
RANK_LIKE_DAYS = 30            # "overlap": daily net R over the last 30 IST days ...
RANK_LIKE_MIN_DAYS = 5         # ... of strategies with trades on at least this many of them ...
RANK_LIKE_CORR = 0.7           # ... moving with an ON strategy's at this correlation or more
RANK_TPD_DAYS = 30             # trades a day: over the last 30 days (fewer when the record is shorter)
RANK_RISK_N = 30               # dollars at risk a trade: the median of its last 30 paper trades at today's size
ERRORS_TO_STOP = 3
# 1 Dec 2026, the owner: "at whatever condition I want to turn it on ... let it on, rest I will take care". A desk the
# owner switches ON stays ON: nothing switches it off by itself any more - not venue errors in a row, not the account's
# position differing from the desks' trades, not a refused stop or target - and switching on is never refused for those.
# Each of them is still written to the page (last_error, shown as "Last venue message"), and every protective action
# still happens (a copy whose stop is refused is closed at once; an opposite position is left untouched). A mismatch no
# longer makes new entries wait either. Only the owner's own switch (OFF) or Flatten turns a desk off.
# PREMIUM_LIVE_STAYS_ON=0 brings back the old behaviour (switch off after ERRORS_TO_STOP, refuse to arm on a mismatch).
STAYS_ON = os.getenv("PREMIUM_LIVE_STAYS_ON", "1").strip() != "0"
# 5 Dec 2026 (the owner): a signal of a strategy several books list opens ONE real trade, on the first live book with it
# ON; off ("0"), every book copies its own as before
ONE_TRADE_A_SIGNAL = os.getenv("PREMIUM_LIVE_ONE_TRADE_A_SIGNAL", "1").strip() != "0"
PIN_TRIES = 5                 # wrong PINs an hour before going live is locked for the hour
GST = 0.18                     # on Delta India's fees (shadow estimates only; live uses Delta's own figures)
PICKED_AT = "2026-11-13T23:00:00+05:30"        # the gold desk
CRYPTO_PICKED_AT = "2026-11-14T09:44:00+05:30"
NEW_PICKED_AT = "2026-11-18T22:00:00+05:30"   # the 18 Nov additions on both desks: their records are as of this time
NEW_PICKED_AT_2 = "2026-11-18T23:50:00+05:30"  # ... and the second batch the owner sent that night
PREMIUM, GOLD_H1 = "premium", "gold_h1"        # a pick's source: the Premium paper desk, or the Gold Desk's H1 test
H1_ID = "H1|"                                  # a Gold Desk H1 position, as a paper trade id: "H1|<position_id>"
GOLD_SF = "gold_sf"                            # ... or the Gold Desk's Strategy Factory tab (19 Nov)
SF_ID = "SF|"                                  # a Strategy Factory tab position, as a paper trade id: "SF|<position_id>"
NEW_PICKED_AT_3 = "2026-11-19T21:29:00+05:30"  # the Factory board's top 20 the owner sent: their records as of this time
NEW_PICKED_AT_4 = "2026-11-22T14:30:00+05:30"  # the owner's 22 Nov screenshots (both desks): their records as of this time
NEW_PICKED_AT_5 = "2026-11-24T00:30:00+05:30"  # the owner's 24 Nov screenshots (both desks): their records as of this time
NEW_PICKED_AT_6 = "2026-11-24T20:30:00+05:30"  # the Premium Gold book's six (24 Nov evening): their records as of this time
NEW_PICKED_AT_7 = "2026-11-27T00:15:00+05:30"  # the Factory board's top 209 (27 Nov): the 152 new ones' records as of this time
NEW_PICKED_AT_8 = "2026-11-28T00:40:00+05:30"  # every other Premium gold book (28 Nov): the 90 new ones' records as of this time
NEW_PICKED_AT_9 = "2026-12-05T17:30:00+05:30"  # Premium Strategies Set 01 (the owner's 5 Dec screenshots): their records as of this time
NEW_PICKED_AT_10 = "2026-12-05T22:30:00+05:30"  # the gold desk's own Set 01 (5 Dec, night): its twenty records then
NEW_PICKED_AT_11 = "2026-12-09T23:45:00+05:30"  # two more on the gold Set 01 (9 Dec, night): their records then
TG_PICKED_AT = "2027-01-01T10:00:00+05:30"     # the two Telegram desks (1 Jan 2027): each channel has its own added_at
CONFIRM = "REAL MONEY"
# 8 Dec 2026: the Delta accounts the desks trade (see the module docstring). "" is the account every desk traded until
# then (a sub-account since 5 Dec: its keys in delta_rest's SECRETS_FILE, or the environment); each other
# is a sub-account of its own, its keys in its own file only.
ACCOUNTS: dict[str, dict] = {
    "crypto_sub": {"title": "the Premium Crypto Desk's sub-account",
                   "secrets": os.getenv("DELTA_CRYPTO_SUB_SECRETS", "/app/backend/.delta_crypto_sub_secrets")},
    "gold_sub": {"title": "the Premium Gold Desk's sub-account",
                 "secrets": os.getenv("DELTA_GOLD_SUB_SECRETS", "/app/backend/.delta_gold_sub_secrets")},
}
_CLIENTS: dict[str, Delta] = {}


def _client(acct: str = "") -> Delta:
    """One account's Delta client: the original one for "" (as before), else the sub-account's, signing with its own key
    file only."""
    c = _CLIENTS.get(acct)
    if c is None:
        c = _CLIENTS[acct] = Delta(secrets_file=ACCOUNTS[acct]["secrets"]) if acct else Delta()
    return c


class _AccountClient:
    """`D`, the Delta client every call here uses: the current desk's account's (8 Dec 2026). A desk on the original
    account gets the original client, exactly as before; a desk on a sub-account, that sub-account's."""

    def __getattr__(self, name: str):
        return getattr(_client(_acc()), name)


D = _AccountClient()


@dataclass(frozen=True)
class Pick:
    acct: str
    mkt: str            # the paper desk's market key
    product: str        # the Delta perpetual it trades
    name: str
    trades: int         # its paper record at the pick: closed trades since 8 Nov
    sum_r: float        # net R
    t: float            # t-stat of the net R a trade
    win: int            # % of trades won
    backtest: str       # what its own 2-year backtest said
    picked_at: str | None = None    # its own pick time, when it joined the desk after the others (its record's time)
    src: str = PREMIUM              # where its trades come from: PREMIUM (premium_trades), GOLD_H1 (the Gold Desk's H1
    #                                 test) or GOLD_SF (the Gold Desk's Strategy Factory tab)
    template: str | None = None     # GOLD_H1: the Gold Desk's strategy_template; GOLD_SF: the Factory's strategy_id
    added_at: str | None = None     # 10 Dec 2026: when it was added from the Premium Strategies page (kept in the desk's
    #                                 state, added_picks); None: the code lists it


_H1_BACKTEST = ("pooled only: the nine H1 templates together earned +12.2 bp a trade net on Delta's 2026 data "
                "(1,045 trades), the data they were found in; no single template survives the luck correction")


def _h1(code: str, template: str, name: str, trades: int, sum_r: float, t: float, win: int,
        at: str = NEW_PICKED_AT) -> Pick:
    """A Gold Desk H1 template on the gold desk (18 Nov 2026). Record = its closed H1 positions at its pick time `at`,
    in R (realised P&L over |entry - stop| x quantity)."""
    return Pick(code, "XAUTUSD", "XAUTUSD", f"Gold Desk H1: {name}", trades, sum_r, t, win, _H1_BACKTEST,
                at, GOLD_H1, template)


_SF_GRADED = ("factory only: graded by the Strategy Factory's own backtest, whose replay reads future 4-hour bars; "
              "none of the 546 is validated")
_SF_BACKTEST = _SF_GRADED + ", and its forward paper record on the Gold Desk picked it"


def _sf(sid: str, name: str, trades: int, sum_r: float, t: float, win: int, at: str = NEW_PICKED_AT_3) -> Pick:
    """A strategy of the Gold Desk's "Strategy Factory · 546" tab on the gold desk (19 Nov 2026). Record = its closed
    tab positions at its pick time `at`, in R (realised P&L over what its sleeve loses at its stop)."""
    return Pick(sid, "XAUTUSD", "XAUTUSD", f"Gold Desk Strategy Factory: {name}", trades, sum_r, t, win, _SF_BACKTEST,
                at, GOLD_SF, sid)


GOLD_PICKS: tuple[Pick, ...] = (
    Pick("RU-02", "XAUTUSD", "XAUTUSD", "Stochastic below 20, then a MACD cross, 1.5R (30-minute)", 5, 2.73, 1.47, 60,
         "loses: -0.06R a trade over 795 trades (t -1.6)"),
    Pick("CP-23", "XAUUSD", "XAUTUSD", "Inducement", 8, 5.29, 1.33, 62, "never backtested"),
    Pick("YT-14", "XAUUSD", "XAUTUSD", "MA fan + engulfing / three-line strike, RSI 50", 13, 5.19, 1.15, 62,
         "loses: -0.14R a trade over 2,317 trades"),
    Pick("DR-01", "XAUTUSD", "XAUTUSD", "EMA 200 side + counter-trend-line breakout, 1:2 (15-minute)", 15, 5.27, 0.88, 53,
         "loses: -0.26R a trade over 1,467 trades (t -7.3)"),
    Pick("CP-05", "XAUUSD", "XAUTUSD", "Turning-point zones (3 touches)", 8, 3.74, 0.86, 50, "never backtested"),
    # added by the owner on 15 Nov 2026 from the Gold tab's ranking; record = its gold paper trades at 13:40 IST
    Pick("CP-06", "XAUUSD", "XAUTUSD", "Triple top / triple bottom", 3, 1.44, 0.37, 67, "never backtested",
         "2026-11-15T13:40:00+05:30"),
    # added by the owner on 16 Nov 2026 from the Gold tab: TL-04's GOLD book (its bitcoin book stays on the crypto desk;
    # a pick is (account, market), so the two never meet). Record = its XAUTUSD paper trades at 23:33 IST.
    Pick("TL-04", "XAUTUSD", "XAUTUSD", "EMA 200 + RSI 50 + engulfing, stop two candles, 2R", 14, 3.13, 0.61, 43,
         "loses: -0.035R a trade over 1,304 trades (t -1.0)", "2026-11-16T23:33:00+05:30"),
    # added by the owner on 18 Nov 2026 from the Premium leaderboard's gold rows; records = their gold paper trades at
    # 22:00 IST (closed, by the same method as above). Backtests: each one's own 2-year gold book, where it has one.
    Pick("BB-11", "XAUUSD", "XAUTUSD", "Forex 10:00 IST range trap", 4, 4.79, 1.61, 75,
         "loses: -0.30R a trade over 582 trades (its no-void-rule variant R1, the one on paper)", NEW_PICKED_AT),
    Pick("PT-04", "XAUTUSD", "XAUTUSD", "4-hour inside-bar breakout in the trend, 2R", 4, 4.70, 1.60, 75,
         "loses: -0.19R a trade over 260 trades (t -2.3)", NEW_PICKED_AT),
    Pick("RU-03", "XAUTUSD", "XAUTUSD", "Opposite RSI: RSI through 70/30 with ADX 25 in the EMA 200 trend, 1.5R", 4, 3.99,
         3.80, 100, "earns: +0.044R a trade over 316 trades (t 0.8), not significant", NEW_PICKED_AT),
    Pick("SB-06", "XAUUSD", "XAUTUSD", "Gold liquidity sweep at a tested level, pause-candle or rejection trigger", 3, 4.57,
         1.14, 67, "never backtested", NEW_PICKED_AT),
    Pick("RU-04", "XAUTUSD", "XAUTUSD", "Williams fractal breakout in the 200 MA trend, 1.5R", 8, 2.96, 0.99, 62,
         "earns: +0.039R a trade over 832 trades (t 1.1), not significant", NEW_PICKED_AT),
    Pick("PR-12", "XAUTUSD", "XAUTUSD", "Gold: 4-hour Supertrend ladder with counter-scalps", 0, 0.0, 0.0, 0,
         "never backtested", NEW_PICKED_AT),
    Pick("TP-05", "XAUTUSD", "XAUTUSD", "9:30 displacement ORB without the session filter", 1, 1.93, 0.0, 100,
         "loses: -0.30R a trade over 265 trades (t -3.8)", NEW_PICKED_AT),
    Pick("DT-01", "XAUTUSD", "XAUTUSD", "MACD cross in the EMA 100 trend, swing stop, 1.5R (1-hour)", 3, 1.94, 0.77, 67,
         "earns: +0.12R a trade over 223 trades (t 1.4), not significant", NEW_PICKED_AT),
    Pick("DT-03", "XAUTUSD", "XAUTUSD", "Stochastic oversold, RSI 50, MACD cross, 1.5R (30-minute)", 6, 1.67, 0.53, 50,
         "loses: -0.023R a trade over 347 trades (t -0.4)", NEW_PICKED_AT),
    Pick("CD-02", "XAUTUSD", "XAUTUSD", "200 EMA side and slope, pullback touching the EMA, engulfing close, 2R (one minute, "
         "Asia session)", 6, 1.42, 0.36, 50, "never backtested", NEW_PICKED_AT),
    Pick("CP-02", "XAUUSD", "XAUTUSD", "Power-candle breakout of the last swing", 10, 1.84, 0.38, 40, "never backtested",
         NEW_PICKED_AT),
    Pick("RU-05", "XAUTUSD", "XAUTUSD", "RSI through 70 (30) with Supertrend agreeing, Supertrend stop, 1.5R", 1, 1.48, 0.0,
         100, "never backtested", NEW_PICKED_AT),
    Pick("FZ-02", "XAUTUSD", "XAUTUSD", "Gold London first FVG inversion (15-minute)", 3, 1.20, 0.56, 33,
         "loses: -0.18R a trade over 179 trades (t -2.0)", NEW_PICKED_AT),
    # the owner's second batch that night (23:50 IST): four more gold books. JR-04's t (2 trades of almost the same R)
    # is what the method gives and means nothing; the page shows no t under five trades.
    Pick("BG-01", "XAUUSD", "XAUTUSD", "Gold: 1-hour structure, 15-minute sweep at the point of interest", 7, 3.23, 0.79,
         57, "never backtested", NEW_PICKED_AT_2),
    Pick("JR-04", "XAUTUSD", "XAUTUSD", "9:30-9:35 range, retest close outside, stop at the midpoint, 2R", 2, 3.74, 1193.17,
         100, "loses: -0.13R a trade over 343 trades (t -1.8)", NEW_PICKED_AT_2),
    Pick("TD-04", "XAUTUSD", "XAUTUSD", "UT Bot + linear-regression candles trend ride (1-hour)", 7, 1.09, 0.56, 43,
         "loses: -0.014R a trade over 620 trades (t -0.6)", NEW_PICKED_AT_2),
    Pick("TC-11", "XAUTUSD", "XAUTUSD", "RSI (14) divergence at a lower low (higher high), a close beyond the high (low) "
         "between the swings, 2R", 0, 0.0, 0.0, 0, "never backtested", NEW_PICKED_AT_2),
    # and six templates of the Gold Desk's H1 forward test (its "Strategy records" table), read from the Gold Desk
    _h1("H1-RIB", "ema_ribbon", "EMA Ribbon Compression · 4h", 12, 5.57, 1.00, 50),
    _h1("H1-RND", "round_number_break", "Round Number Break · 4h", 20, 3.06, 0.45, 40),
    _h1("H1-DCF", "donchian_fast", "Donchian Breakout (fast) · 4h", 16, 5.02, 0.82, 44),
    _h1("H1-PIV", "pivot_break", "Pivot R1/S1 Break · 4h", 20, 4.08, 0.58, 40),
    _h1("H1-DCS", "donchian_slow", "Donchian Breakout (slow) · 4h", 5, 1.30, 0.34, 40),
    _h1("H1-KLT", "keltner_break", "Keltner Breakout · 4h", 14, 0.95, 0.17, 36),
    # the owner's 19 Nov pick: the Gold Desk "Strategy Factory · 546" board's Rank 1-20 at 21:29 IST, read from the tab's
    # own positions (factory_desk_positions, desk gold); the records match the board (trades, % won, net P&L)
    _sf("SF0181", "Three Soldiers / Crows · 45m", 42, 25.64, 1.94, 48),
    _sf("SF0020", "Triple Top / Bottom · 30m", 43, 21.51, 1.58, 42),
    _sf("SF0245", "Prior Session High/Low Break · 45m", 29, 23.06, 2.27, 52),
    _sf("SF0013", "Double Top / Bottom · 45m", 40, 21.41, 1.83, 45),
    _sf("SF0182", "Three Soldiers / Crows · 1h", 33, 11.51, 1.17, 42),
    _sf("SF0331", "Trend Pullback to EMA · 45m", 31, 21.96, 1.89, 42),
    _sf("SF0346", "Rectangle / Trading Range Break · 30m", 23, 7.03, 1.89, 65),
    _sf("SF0213", "Donchian Breakout (fast) · 45m", 25, 16.45, 1.73, 48),
    _sf("SF0324", "Opening Range Breakout · 45m", 47, 8.90, 0.76, 45),
    _sf("SF0022", "Triple Top / Bottom · 1h", 28, 9.58, 0.96, 39),
    _sf("SF0219", "Donchian Breakout (slow) · 15m", 41, 14.37, 1.12, 39),
    _sf("SF0497", "S/R Flip Retest + Volume · 30m", 29, 8.52, 0.74, 38),
    _sf("SF0021", "Triple Top / Bottom · 45m", 28, 19.12, 1.82, 46),
    _sf("SF0251", "Round Number Break · 30m", 20, 13.32, 1.74, 60),
    _sf("SF0370", "RSI Trend Regime (40/60) · 30m", 19, 18.89, 2.58, 63),
    _sf("SF0542", "Rectangle + Volume + ATR · 30m", 19, 7.71, 2.65, 68),
    _sf("SF0205", "Heikin Ashi Flip · 45m", 32, 7.40, 0.78, 41),
    _sf("SF0228", "Keltner Breakout · 30m", 33, 5.95, 0.59, 36),
    _sf("SF0426", "Parabolic SAR Flip · 30m", 24, 14.14, 1.77, 54),
    _sf("SF0243", "Prior Session High/Low Break · 15m", 78, 17.38, 1.14, 41),
    # the owner's 22 Nov screenshots (records at NEW_PICKED_AT_4, 14:30 IST): ten more gold books from the Premium Gold
    # tab (backtests: each one's own 2-year gold book where it has one; YT-18's is its hold-out, as YT-14's) ...
    Pick("CP-21", "XAUUSD", "XAUTUSD", "Breaker block", 15, 1.68, 0.30, 40, "never backtested", NEW_PICKED_AT_4),
    Pick("YT-18", "XAUUSD", "XAUTUSD", "Heikin-Ashi colour change + RSI 50", 16, 6.37, 0.79, 50,
         "loses: -0.14R a trade over 1,960 hold-out trades (t -3.5)", NEW_PICKED_AT_4),
    Pick("TF-01", "XAUTUSD", "XAUTUSD", "Fibonacci confluence continuation, -0.272 target (15-minute)", 29, 4.39, 0.41, 34,
         "loses: -0.21R a trade over 1,374 trades (t -4.7)", NEW_PICKED_AT_4),
    Pick("CP-01", "XAUUSD", "XAUTUSD", "Trend pullback at the 5th point", 16, 3.30, 0.60, 38, "never backtested",
         NEW_PICKED_AT_4),
    Pick("FL-02", "XAUTUSD", "XAUTUSD", "Williams Alligator: the 5-minute candle clear of all three lines and engulfing, "
         "with the 1-hour EMA 50, 1R", 11, 4.12, 1.33, 73, "never backtested", NEW_PICKED_AT_4),
    Pick("MH-01", "XAUTUSD", "XAUTUSD", "Gold 8 PM New York hourly candle: reversal or continuation", 6, 2.37, 0.57, 50,
         "earns: +0.087R a trade over 451 trades (t 1.3), not significant", NEW_PICKED_AT_4),
    Pick("DT-02", "XAUTUSD", "XAUTUSD", "MACD + Parabolic SAR + EMA 200, stop at the dot, 1:1 (30-minute)", 12, 2.20, 0.58,
         58, "earns: +0.015R a trade over 680 trades (t 0.4), not significant", NEW_PICKED_AT_4),
    Pick("BG-08", "XAUUSD", "XAUTUSD", "Candle range theory on 15 minutes", 110, 13.01, 0.47, 31, "never backtested",
         NEW_PICKED_AT_4),
    Pick("RU-06", "XAUTUSD", "XAUTUSD", "Zero-lag MACD cross below/above zero in the 200 EMA trend, pullback stop, 1.5R", 10,
         1.00, 0.27, 50, "never backtested", NEW_PICKED_AT_4),
    Pick("JR-03", "XAUTUSD", "XAUTUSD", "9:30-9:35 range, 1-minute FVG break, market entry, 2R", 8, 2.24, 0.49, 50,
         "loses: -0.13R a trade over 499 trades (t -2.1)", NEW_PICKED_AT_4),
    # ... the H1 test's Prior Session High/Low Break (its ranks 7 and 8, both losing, were not in the screenshots) ...
    _h1("H1-PSB", "prior_session_break", "Prior Session High/Low Break · 4h", 26, 0.68, 0.09, 35, NEW_PICKED_AT_4),
    # ... and the Factory board's top 56 not already here (38; the 18 others of the 56 are above), in board order
    _sf("SF0345", "Rectangle / Trading Range Break · 15m", 49, 10.45, 1.64, 65, NEW_PICKED_AT_4),
    _sf("SF0298", "Break of Structure · 15m", 28, 14.43, 1.53, 50, NEW_PICKED_AT_4),
    _sf("SF0541", "Rectangle + Volume + ATR · 15m", 38, 7.65, 1.35, 66, NEW_PICKED_AT_4),
    _sf("SF0315", "Support / Resistance Flip · 30m", 30, 9.10, 0.84, 40, NEW_PICKED_AT_4),
    _sf("SF0347", "Rectangle / Trading Range Break · 45m", 19, 8.27, 2.50, 79, NEW_PICKED_AT_4),
    _sf("SF0337", "Previous Week High/Low Break · 15m", 20, 10.66, 1.89, 65, NEW_PICKED_AT_4),
    _sf("SF0220", "Donchian Breakout (slow) · 30m", 25, 20.53, 1.78, 44, NEW_PICKED_AT_4),
    _sf("SF0466", "Breakout + Volume + HTF Trend · 30m", 28, 13.73, 1.24, 39, NEW_PICKED_AT_4),
    _sf("SF0221", "Donchian Breakout (slow) · 45m", 20, 15.46, 1.61, 45, NEW_PICKED_AT_4),
    _sf("SF0332", "Trend Pullback to EMA · 1h", 21, 19.29, 2.05, 48, NEW_PICKED_AT_4),
    _sf("SF0244", "Prior Session High/Low Break · 30m", 47, 21.84, 1.61, 43, NEW_PICKED_AT_4),
    _sf("SF0325", "Opening Range Breakout · 1h", 38, 9.67, 1.06, 45, NEW_PICKED_AT_4),
    _sf("SF0449", "CCI Breakout · 15m", 43, 2.49, 0.27, 42, NEW_PICKED_AT_4),
    _sf("SF0488", "Structure Break + Volume + HTF · 15m", 20, 12.98, 1.47, 50, NEW_PICKED_AT_4),
    _sf("SF0465", "Breakout + Volume + HTF Trend · 15m", 59, 13.34, 0.90, 36, NEW_PICKED_AT_4),
    _sf("SF0230", "Keltner Breakout · 1h", 24, 6.53, 0.82, 42, NEW_PICKED_AT_4),
    _sf("SF0467", "Breakout + Volume + HTF Trend · 45m", 16, 16.74, 2.01, 56, NEW_PICKED_AT_4),
    _sf("SF0474", "Pullback + EMA + RSI + VWAP · 30m", 51, 18.29, 1.38, 41, NEW_PICKED_AT_4),
    _sf("SF0246", "Prior Session High/Low Break · 1h", 28, 13.22, 1.39, 46, NEW_PICKED_AT_4),
    _sf("SF0498", "S/R Flip Retest + Volume · 45m", 20, 14.65, 1.52, 45, NEW_PICKED_AT_4),
    _sf("SF0476", "Pullback + EMA + RSI + VWAP · 1h", 20, 15.65, 1.74, 45, NEW_PICKED_AT_4),
    _sf("SF0314", "Support / Resistance Flip · 15m", 72, 22.72, 1.38, 40, NEW_PICKED_AT_4),
    _sf("SF0402", "MACD Histogram Turn · 30m", 33, 9.83, 1.15, 48, NEW_PICKED_AT_4),
    _sf("SF0487", "Structure Break + Volume + HTF · 5m", 51, 4.47, 0.36, 33, NEW_PICKED_AT_4),
    _sf("SF0229", "Keltner Breakout · 45m", 26, 10.09, 1.12, 42, NEW_PICKED_AT_4),
    _sf("SF0090", "Diamond · 5m", 42, 2.50, 0.16, 38, NEW_PICKED_AT_4),
    _sf("SF0316", "Support / Resistance Flip · 45m", 22, 14.85, 1.65, 45, NEW_PICKED_AT_4),
    _sf("SF0212", "Donchian Breakout (fast) · 30m", 52, 9.00, 0.67, 35, NEW_PICKED_AT_4),
    _sf("SF0014", "Double Top / Bottom · 1h", 32, 9.25, 0.99, 44, NEW_PICKED_AT_4),
    _sf("SF0543", "Rectangle + Volume + ATR · 45m", 15, 6.51, 2.07, 80, NEW_PICKED_AT_4),
    _sf("SF0004", "Head & Shoulders · 30m", 13, 12.88, 1.71, 54, NEW_PICKED_AT_4),
    _sf("SF0222", "Donchian Breakout (slow) · 1h", 12, 12.67, 1.60, 50, NEW_PICKED_AT_4),
    _sf("SF0344", "Rectangle / Trading Range Break · 5m", 154, -4.11, -0.37, 56, NEW_PICKED_AT_4),
    _sf("SF0451", "CCI Breakout · 45m", 15, 9.29, 1.38, 53, NEW_PICKED_AT_4),
    _sf("SF0119", "Hammer / Shooting Star · 4h", 10, 10.04, 2.14, 70, NEW_PICKED_AT_4),
    _sf("SF0395", "MACD Signal Cross · 45m", 13, 8.86, 1.48, 54, NEW_PICKED_AT_4),
    _sf("SF0268", "TTM Squeeze · 45m", 10, 18.45, 3.31, 80, NEW_PICKED_AT_4),
    _sf("SF0475", "Pullback + EMA + RSI + VWAP · 45m", 35, 16.57, 1.38, 37, NEW_PICKED_AT_4),
    # the owner's 24 Nov screenshots of the Gold tab (records at NEW_PICKED_AT_5, 00:30 IST): three more gold books; the
    # screenshots' other 28 were already here. Backtests: each one's own 2-year gold book (XAUUSD) where it has one.
    Pick("JR-05", "XAUTUSD", "XAUTUSD", "9:30-9:35 range, 1-minute FVG pullback + engulfing, 3R", 8, 1.98, 0.33, 38,
         "loses: -0.30R a trade over 197 trades (t -2.7)", NEW_PICKED_AT_5),
    Pick("BG-05", "XAUUSD", "XAUTUSD", "Gold supply/demand zone with an EMA 8 cross and an engulfing", 1, 0.79, 0.0, 100,
         "never backtested", NEW_PICKED_AT_5),
    Pick("JR-01", "XAUTUSD", "XAUTUSD", "First Candle Rule: 9:30-9:45 range, FVG limit, candle-1 stop, 2R", 5, 0.44, 0.12,
         40, "loses: -0.15R a trade over 341 trades (t -2.2)", NEW_PICKED_AT_5),
    # the owner's 27 Nov pick: the Gold Desk Factory board's ranks 1-209 not already above (152; records at
    # NEW_PICKED_AT_7, 00:15 IST), in board order from rank 13 (SF0520) to rank 209 (SF0234)
    _sf("SF0520", "VWAP Reclaim + Volume + HTF · 30m", 36, 16.41, 1.58, 44, NEW_PICKED_AT_7),
    _sf("SF0352", "EMA Crossover (fast) · 5m", 79, 1.42, 0.11, 44, NEW_PICKED_AT_7),
    _sf("SF0450", "CCI Breakout · 30m", 24, 11.89, 1.58, 50, NEW_PICKED_AT_7),
    _sf("SF0418", "Supertrend Flip · 30m", 17, 11.24, 1.61, 53, NEW_PICKED_AT_7),
    _sf("SF0371", "RSI Trend Regime (40/60) · 45m", 20, 12.25, 1.41, 45, NEW_PICKED_AT_7),
    _sf("SF0427", "Parabolic SAR Flip · 45m", 24, 6.11, 0.75, 42, NEW_PICKED_AT_7),
    _sf("SF0283", "ATR Expansion Thrust · 30m", 39, 9.19, 0.90, 44, NEW_PICKED_AT_7),
    _sf("SF0276", "EMA Ribbon Compression · 45m", 29, 9.30, 0.92, 38, NEW_PICKED_AT_7),
    _sf("SF0111", "Engulfing Candle · 4h", 12, 9.11, 1.95, 67, NEW_PICKED_AT_7),
    _sf("SF0207", "Heikin Ashi Flip · 4h", 12, 12.25, 1.92, 58, NEW_PICKED_AT_7),
    _sf("SF0227", "Keltner Breakout · 15m", 98, 13.90, 0.69, 36, NEW_PICKED_AT_7),
    _sf("SF0284", "ATR Expansion Thrust · 45m", 20, 3.53, 0.41, 45, NEW_PICKED_AT_7),
    _sf("SF0452", "CCI Breakout · 1h", 12, 5.19, 0.88, 50, NEW_PICKED_AT_7),
    _sf("SF0393", "MACD Signal Cross · 15m", 48, 8.41, 0.80, 46, NEW_PICKED_AT_7),
    _sf("SF0330", "Trend Pullback to EMA · 30m", 64, 19.75, 1.31, 38, NEW_PICKED_AT_7),
    _sf("SF0468", "Breakout + Volume + HTF Trend · 1h", 15, 8.36, 1.16, 47, NEW_PICKED_AT_7),
    _sf("SF0292", "HH/HL Structure Shift · 45m", 16, 7.48, 0.92, 38, NEW_PICKED_AT_7),
    _sf("SF0419", "Supertrend Flip · 45m", 11, 9.55, 1.41, 55, NEW_PICKED_AT_7),
    _sf("SF0266", "TTM Squeeze · 15m", 37, 5.29, 0.44, 35, NEW_PICKED_AT_7),
    _sf("SF0354", "EMA Crossover (fast) · 30m", 11, 8.97, 1.69, 55, NEW_PICKED_AT_7),
    _sf("SF0429", "Parabolic SAR Flip · 4h", 9, 11.60, 2.23, 67, NEW_PICKED_AT_7),
    _sf("SF0285", "ATR Expansion Thrust · 1h", 29, 2.85, 0.33, 38, NEW_PICKED_AT_7),
    _sf("SF0428", "Parabolic SAR Flip · 1h", 20, 5.05, 0.68, 40, NEW_PICKED_AT_7),
    _sf("SF0522", "VWAP Reclaim + Volume + HTF · 1h", 19, 3.83, 0.55, 42, NEW_PICKED_AT_7),
    _sf("SF0435", "Stochastic Cross · 45m", 21, 1.26, 0.21, 48, NEW_PICKED_AT_7),
    _sf("SF0417", "Supertrend Flip · 15m", 30, 1.64, 0.19, 40, NEW_PICKED_AT_7),
    _sf("SF0534", "Fib 61.8% + RSI + HTF Trend · 30m", 11, 4.25, 0.74, 64, NEW_PICKED_AT_7),
    _sf("SF0307", "Change of Character · 30m", 11, 7.15, 1.14, 45, NEW_PICKED_AT_7),
    _sf("SF0301", "Break of Structure · 1h", 13, 12.36, 1.78, 62, NEW_PICKED_AT_7),
    _sf("SF0361", "Golden / Death Cross · 15m", 15, 4.20, 0.61, 47, NEW_PICKED_AT_7),
    _sf("SF0188", "Morning / Evening Star · 30m", 34, 1.13, 0.12, 35, NEW_PICKED_AT_7),
    _sf("SF0293", "HH/HL Structure Shift · 1h", 7, 17.06, 4.02, 86, NEW_PICKED_AT_7),
    _sf("SF0308", "Change of Character · 45m", 8, 6.96, 1.39, 62, NEW_PICKED_AT_7),
    _sf("SF0005", "Head & Shoulders · 45m", 8, 11.94, 1.97, 62, NEW_PICKED_AT_7),
    _sf("SF0269", "TTM Squeeze · 1h", 8, 7.74, 1.22, 50, NEW_PICKED_AT_7),
    _sf("SF0300", "Break of Structure · 45m", 12, 5.63, 0.91, 50, NEW_PICKED_AT_7),
    _sf("SF0267", "TTM Squeeze · 30m", 19, 4.89, 0.56, 32, NEW_PICKED_AT_7),
    _sf("SF0002", "Head & Shoulders · 5m", 145, -40.78, -1.73, 29, NEW_PICKED_AT_7),
    _sf("SF0006", "Head & Shoulders · 1h", 8, 5.83, 1.06, 50, NEW_PICKED_AT_7),
    _sf("SF0257", "Bollinger Squeeze Release · 5m", 82, -25.36, -1.59, 33, NEW_PICKED_AT_7),
    _sf("SF0261", "Bollinger Squeeze Release · 1h", 6, 13.29, 3.38, 83, NEW_PICKED_AT_7),
    _sf("SF0496", "S/R Flip Retest + Volume · 15m", 86, 3.98, 0.22, 31, NEW_PICKED_AT_7),
    _sf("SF0206", "Heikin Ashi Flip · 1h", 43, 7.16, 0.66, 35, NEW_PICKED_AT_7),
    _sf("SF0490", "Structure Break + Volume + HTF · 45m", 7, 9.32, 1.83, 71, NEW_PICKED_AT_7),
    _sf("SF0376", "RSI Overbought / Oversold Reversal · 5m", 64, -74.89, -2.52, 39, NEW_PICKED_AT_7),
    _sf("SF0150", "Marubozu Continuation · 1h", 12, 3.49, 0.52, 42, NEW_PICKED_AT_7),
    _sf("SF0260", "Bollinger Squeeze Release · 45m", 6, 11.00, 1.94, 67, NEW_PICKED_AT_7),
    _sf("SF0388", "RSI Divergence · 1h", 7, 1.09, 0.19, 43, NEW_PICKED_AT_7),
    _sf("SF0108", "Engulfing Candle · 30m", 83, 9.68, 0.73, 42, NEW_PICKED_AT_7),
    _sf("SF0183", "Three Soldiers / Crows · 4h", 16, 6.84, 1.00, 44, NEW_PICKED_AT_7),
    _sf("SF0282", "ATR Expansion Thrust · 15m", 64, -7.77, -0.62, 39, NEW_PICKED_AT_7),
    _sf("SF0038", "Descending Triangle · 1h", 6, 7.93, 1.75, 67, NEW_PICKED_AT_7),
    _sf("SF0259", "Bollinger Squeeze Release · 30m", 16, 0.99, 0.13, 31, NEW_PICKED_AT_7),
    _sf("SF0483", "Squeeze + Momentum + Volume · 1h", 5, 12.55, 2.81, 80, NEW_PICKED_AT_7),
    _sf("SF0355", "EMA Crossover (fast) · 45m", 9, 3.23, 0.69, 56, NEW_PICKED_AT_7),
    _sf("SF0508", "Engulfing + VWAP + Volume · 4h", 10, 2.68, 0.50, 40, NEW_PICKED_AT_7),
    _sf("SF0442", "Williams %R Reversal · 30m", 14, 1.38, 0.27, 50, NEW_PICKED_AT_7),
    _sf("SF0491", "Structure Break + Volume + HTF · 1h", 7, 8.04, 1.47, 57, NEW_PICKED_AT_7),
    _sf("SF0444", "Williams %R Reversal · 1h", 5, 6.28, 9.34, 100, NEW_PICKED_AT_7),
    _sf("SF0278", "EMA Ribbon Compression · 4h", 5, 6.43, 1.32, 60, NEW_PICKED_AT_7),
    _sf("SF0481", "Squeeze + Momentum + Volume · 30m", 10, 1.92, 0.28, 30, NEW_PICKED_AT_7),
    _sf("SF0309", "Change of Character · 1h", 4, 4.93, 1.54, 75, NEW_PICKED_AT_7),
    _sf("SF0231", "Keltner Breakout · 4h", 12, 7.12, 1.22, 50, NEW_PICKED_AT_7),
    _sf("SF0482", "Squeeze + Momentum + Volume · 45m", 5, 9.51, 1.52, 60, NEW_PICKED_AT_7),
    _sf("SF0179", "Three Soldiers / Crows · 15m", 165, -14.72, -0.71, 35, NEW_PICKED_AT_7),
    _sf("SF0512", "Pin Bar + Trend + ADX · 30m", 5, 5.40, 1.10, 60, NEW_PICKED_AT_7),
    _sf("SF0214", "Donchian Breakout (fast) · 1h", 28, 2.71, 0.30, 36, NEW_PICKED_AT_7),
    _sf("SF0189", "Morning / Evening Star · 45m", 22, 2.05, 0.27, 36, NEW_PICKED_AT_7),
    _sf("SF0211", "Donchian Breakout (fast) · 15m", 121, 0.53, 0.03, 35, NEW_PICKED_AT_7),
    _sf("SF0489", "Structure Break + Volume + HTF · 30m", 9, 2.80, 0.54, 44, NEW_PICKED_AT_7),
    _sf("SF0523", "VWAP Reclaim + Volume + HTF · 4h", 9, 4.75, 0.88, 44, NEW_PICKED_AT_7),
    _sf("SF0299", "Break of Structure · 30m", 16, 3.67, 0.56, 38, NEW_PICKED_AT_7),
    _sf("SF0124", "Inverted Hammer · 30m", 7, 3.19, 0.59, 57, NEW_PICKED_AT_7),
    _sf("SF0363", "Golden / Death Cross · 45m", 4, 4.01, 1.16, 75, NEW_PICKED_AT_7),
    _sf("SF0037", "Descending Triangle · 45m", 3, 6.94, 31.30, 100, NEW_PICKED_AT_7),
    _sf("SF0410", "ADX / DI Cross · 30m", 17, 3.22, 0.47, 41, NEW_PICKED_AT_7),
    _sf("SF0453", "CCI Breakout · 4h", 3, 6.99, 9.87, 100, NEW_PICKED_AT_7),
    _sf("SF0420", "Supertrend Flip · 1h", 6, 2.47, 0.62, 50, NEW_PICKED_AT_7),
    _sf("SF0372", "RSI Trend Regime (40/60) · 1h", 11, 6.57, 1.03, 45, NEW_PICKED_AT_7),
    _sf("SF0473", "Pullback + EMA + RSI + VWAP · 15m", 121, -6.32, -0.30, 31, NEW_PICKED_AT_7),
    _sf("SF0500", "S/R Flip Retest + Volume · 4h", 6, 6.40, 1.14, 50, NEW_PICKED_AT_7),
    _sf("SF0396", "MACD Signal Cross · 1h", 13, 3.40, 0.56, 38, NEW_PICKED_AT_7),
    _sf("SF0076", "Cup & Handle · 30m", 4, 5.23, 0.95, 50, NEW_PICKED_AT_7),
    _sf("SF0091", "Diamond · 15m", 4, 2.54, 0.87, 75, NEW_PICKED_AT_7),
    _sf("SF0012", "Double Top / Bottom · 30m", 79, 2.69, 0.18, 33, NEW_PICKED_AT_7),
    _sf("SF0323", "Opening Range Breakout · 30m", 98, 6.26, 0.41, 40, NEW_PICKED_AT_7),
    _sf("SF0158", "Inside Bar Breakout · 1h", 13, 0.08, 0.01, 31, NEW_PICKED_AT_7),
    _sf("SF0397", "MACD Signal Cross · 4h", 3, 4.07, 1.14, 67, NEW_PICKED_AT_7),
    _sf("SF0156", "Inside Bar Breakout · 30m", 14, 2.14, 0.31, 36, NEW_PICKED_AT_7),
    _sf("SF0019", "Triple Top / Bottom · 15m", 115, -4.90, -0.26, 31, NEW_PICKED_AT_7),
    _sf("SF0036", "Descending Triangle · 30m", 2, 4.52, 19.66, 100, NEW_PICKED_AT_7),
    _sf("SF0254", "Round Number Break · 4h", 5, 3.34, 0.96, 60, NEW_PICKED_AT_7),
    _sf("SF0535", "Fib 61.8% + RSI + HTF Trend · 45m", 6, 0.86, 0.24, 50, NEW_PICKED_AT_7),
    _sf("SF0215", "Donchian Breakout (fast) · 4h", 10, 5.73, 1.06, 50, NEW_PICKED_AT_7),
    _sf("SF0338", "Previous Week High/Low Break · 30m", 12, 0.20, 0.06, 50, NEW_PICKED_AT_7),
    _sf("SF0015", "Double Top / Bottom · 4h", 12, 4.71, 0.78, 42, NEW_PICKED_AT_7),
    _sf("SF0190", "Morning / Evening Star · 1h", 20, 1.87, 0.23, 30, NEW_PICKED_AT_7),
    _sf("SF0394", "MACD Signal Cross · 30m", 22, 9.64, 1.22, 41, NEW_PICKED_AT_7),
    _sf("SF0163", "Multi Inside Bar Compression · 15m", 8, -0.43, -0.08, 25, NEW_PICKED_AT_7),
    _sf("SF0364", "Golden / Death Cross · 1h", 2, 1.79, 1.25, 100, NEW_PICKED_AT_7),
    _sf("SF0545", "Rectangle + Volume + ATR · 4h", 3, 1.10, 0.55, 67, NEW_PICKED_AT_7),
    _sf("SF0362", "Golden / Death Cross · 30m", 7, 5.48, 0.94, 43, NEW_PICKED_AT_7),
    _sf("SF0149", "Marubozu Continuation · 45m", 13, 0.38, 0.06, 38, NEW_PICKED_AT_7),
    _sf("SF0389", "RSI Divergence · 4h", 2, 1.18, 0.33, 50, NEW_PICKED_AT_7),
    _sf("SF0180", "Three Soldiers / Crows · 30m", 77, 3.64, 0.24, 34, NEW_PICKED_AT_7),
    _sf("SF0506", "Engulfing + VWAP + Volume · 45m", 24, 6.98, 0.81, 42, NEW_PICKED_AT_7),
    _sf("SF0318", "Support / Resistance Flip · 4h", 7, 4.68, 0.84, 43, NEW_PICKED_AT_7),
    _sf("SF0175", "Outside Bar Reversal · 4h", 9, -0.79, -0.18, 33, NEW_PICKED_AT_7),
    _sf("SF0291", "HH/HL Structure Shift · 30m", 14, -0.41, -0.06, 29, NEW_PICKED_AT_7),
    _sf("SF0413", "ADX / DI Cross · 4h", 4, 5.20, 1.42, 75, NEW_PICKED_AT_7),
    _sf("SF0411", "ADX / DI Cross · 45m", 12, 1.98, 0.34, 42, NEW_PICKED_AT_7),
    _sf("SF0191", "Morning / Evening Star · 4h", 4, 2.80, 0.71, 50, NEW_PICKED_AT_7),
    _sf("SF0159", "Inside Bar Breakout · 4h", 7, 0.75, 0.14, 29, NEW_PICKED_AT_7),
    _sf("SF0262", "Bollinger Squeeze Release · 4h", 2, 2.01, 0.48, 50, NEW_PICKED_AT_7),
    _sf("SF0092", "Diamond · 30m", 2, 1.87, 0.47, 50, NEW_PICKED_AT_7),
    _sf("SF0381", "RSI Overbought / Oversold Reversal · 4h", 2, -0.16, -0.07, 50, NEW_PICKED_AT_7),
    _sf("SF0421", "Supertrend Flip · 4h", 2, 1.73, 0.48, 50, NEW_PICKED_AT_7),
    _sf("SF0055", "Rising / Falling Wedge · 4h", 2, 2.09, 0.51, 50, NEW_PICKED_AT_7),
    _sf("SF0165", "Multi Inside Bar Compression · 45m", 4, 3.85, 0.84, 50, NEW_PICKED_AT_7),
    _sf("SF0216", "Donchian Breakout (fast) · 1d", 1, 2.98, 0.00, 100, NEW_PICKED_AT_7),
    _sf("SF0016", "Double Top / Bottom · 1d", 1, 2.98, 0.00, 100, NEW_PICKED_AT_7),
    _sf("SF0232", "Keltner Breakout · 1d", 1, 2.98, 0.00, 100, NEW_PICKED_AT_7),
    _sf("SF0167", "Multi Inside Bar Compression · 4h", 1, 3.11, 0.00, 100, NEW_PICKED_AT_7),
    _sf("SF0492", "Structure Break + Volume + HTF · 4h", 1, 1.32, 0.00, 100, NEW_PICKED_AT_7),
    _sf("SF0302", "Break of Structure · 4h", 1, 1.32, 0.00, 100, NEW_PICKED_AT_7),
    _sf("SF0349", "Rectangle / Trading Range Break · 4h", 4, 0.41, 0.16, 50, NEW_PICKED_AT_7),
    _sf("SF0116", "Hammer / Shooting Star · 30m", 79, 7.83, 0.54, 39, NEW_PICKED_AT_7),
    _sf("SF0501", "S/R Flip Retest + Volume · 1d", 1, 2.12, 0.00, 100, NEW_PICKED_AT_7),
    _sf("SF0319", "Support / Resistance Flip · 1d", 1, 1.86, 0.00, 100, NEW_PICKED_AT_7),
    _sf("SF0192", "Morning / Evening Star · 1d", 1, 1.61, 0.00, 100, NEW_PICKED_AT_7),
    _sf("SF0120", "Hammer / Shooting Star · 1d", 1, 1.13, 0.00, 100, NEW_PICKED_AT_7),
    _sf("SF0461", "Flag + Volume + HTF Trend · 4h", 1, 2.88, 0.00, 100, NEW_PICKED_AT_7),
    _sf("SF0078", "Cup & Handle · 1h", 1, 4.49, 0.00, 100, NEW_PICKED_AT_7),
    _sf("SF0077", "Cup & Handle · 45m", 1, 4.05, 0.00, 100, NEW_PICKED_AT_7),
    _sf("SF0039", "Descending Triangle · 4h", 1, 2.31, 0.00, 100, NEW_PICKED_AT_7),
    _sf("SF0063", "Bull / Bear Flag · 4h", 1, 1.91, 0.00, 100, NEW_PICKED_AT_7),
    _sf("SF0199", "Pin Bar at Extreme · 4h", 1, 2.35, 0.00, 100, NEW_PICKED_AT_7),
    _sf("SF0151", "Marubozu Continuation · 4h", 1, 2.06, 0.00, 100, NEW_PICKED_AT_7),
    _sf("SF0537", "Fib 61.8% + RSI + HTF Trend · 4h", 1, 2.37, 0.00, 100, NEW_PICKED_AT_7),
    _sf("SF0457", "Flag + Volume + HTF Trend · 15m", 1, 3.82, 0.00, 100, NEW_PICKED_AT_7),
    _sf("SF0110", "Engulfing Candle · 1h", 42, 3.94, 0.40, 38, NEW_PICKED_AT_7),
    _sf("SF0059", "Bull / Bear Flag · 15m", 1, 2.58, 0.00, 100, NEW_PICKED_AT_7),
    _sf("SF0067", "Pennant · 15m", 1, 2.58, 0.00, 100, NEW_PICKED_AT_7),
    _sf("SF0093", "Diamond · 45m", 1, 2.37, 0.00, 100, NEW_PICKED_AT_7),
    _sf("SF0164", "Multi Inside Bar Compression · 30m", 6, 1.54, 0.30, 33, NEW_PICKED_AT_7),
    _sf("SF0100", "Broadening Formation · 30m", 2, 0.35, 0.13, 50, NEW_PICKED_AT_7),
    _sf("SF0101", "Broadening Formation · 45m", 1, 1.47, 0.00, 100, NEW_PICKED_AT_7),
    _sf("SF0533", "Fib 61.8% + RSI + HTF Trend · 15m", 31, -11.50, -1.25, 32, NEW_PICKED_AT_7),
    _sf("SF0123", "Inverted Hammer · 15m", 1, 0.93, 0.00, 100, NEW_PICKED_AT_7),
    _sf("SF0130", "Hanging Man · 5m", 2, 5.55, 0.93, 50, NEW_PICKED_AT_7),
    _sf("SF0317", "Support / Resistance Flip · 1h", 22, 8.46, 0.83, 32, NEW_PICKED_AT_7),
    _sf("SF0234", "Bollinger %B Extreme · 5m", 1, 1.30, 0.00, 100, NEW_PICKED_AT_7),
    # the owner's 28 Nov ask (records at NEW_PICKED_AT_8, 00:40 IST): every other gold book of the Premium paper
    # desk, 90, so all 127 are here, the never-backtested and the not-yet-traded ones too; each study's books in
    # code order. Backtests: the 20-channel books' own 2-year XAUUSD books; Booming Bulls and the top-20 study:
    # the hold-out of the variant on paper; the rest were never backtested
    # ... the 20-channel study (24)
    Pick("DE-04", "XAUTUSD", "XAUTUSD",
         "Gold 4-hour Supertrend (10, 4), long only, 30% add on a 40-bar breakout",
         0, 0.00, 0.00, 0,
         "earns: +0.96R a trade over 57 trades (t 2.0), not significant among the study's many tests", NEW_PICKED_AT_8),
    Pick("DR-02", "XAUTUSD", "XAUTUSD",
         "Gold 1-minute EMA 200 reclaim with the 15-minute side, 1:2",
         68, -12.77, -1.05, 37, "loses: -0.26R a trade over 2,798 trades (t -10.3)", NEW_PICKED_AT_8),
    Pick("DT-06", "XAUTUSD", "XAUTUSD",
         "First New York 4-hour range fakeout fade, 2R",
         24, -7.93, -1.30, 29, "loses: -0.18R a trade over 1,051 trades (t -4.8)", NEW_PICKED_AT_8),
    Pick("DT-07", "XAUTUSD", "XAUTUSD",
         "SLC: 4-hour structure, fresh 5-minute zone, stochastic hook, 2R",
         0, 0.00, 0.00, 0, "loses: -0.79R a trade over 13 trades (t -3.4)", NEW_PICKED_AT_8),
    Pick("DT-08", "XAUTUSD", "XAUTUSD",
         "Manipulation: swing sweep + inverse FVG, 2R",
         42, -17.39, -2.03, 31, "loses: -0.30R a trade over 1,757 trades (t -9.6)", NEW_PICKED_AT_8),
    Pick("FZ-01", "XAUTUSD", "XAUTUSD",
         "Gold 8 PM / 9 PM New York Midas model (15-minute sweep, 1-minute shift)",
         9, 0.92, 0.22, 33, "loses: -0.18R a trade over 523 trades (t -3.4)", NEW_PICKED_AT_8),
    Pick("MH-02", "XAUTUSD", "XAUTUSD",
         "15-minute fake-out with a 1-minute flip entry",
         44, -28.34, -2.98, 16, "loses: -0.23R a trade over 2,128 trades (t -6.4)", NEW_PICKED_AT_8),
    Pick("MH-03", "XAUTUSD", "XAUTUSD",
         "Asian liquidity sweep into a PD array, 1-minute FVG entry",
         0, 0.00, 0.00, 0, "loses: -1.04R a trade over 7 trades (t -134.0)", NEW_PICKED_AT_8),
    Pick("PT-01", "XAUTUSD", "XAUTUSD",
         "Gold stop hunt at a tested level with the 1-hour trend, 2R",
         88, -30.02, -2.15, 33, "loses: -0.35R a trade over 3,998 trades (t -17.3)", NEW_PICKED_AT_8),
    Pick("PT-02", "XAUTUSD", "XAUTUSD",
         "Gold RSI divergence + engulfing with the 1-hour trend, 2R",
         10, -4.51, -0.97, 30, "loses: -0.32R a trade over 233 trades (t -3.7)", NEW_PICKED_AT_8),
    Pick("PT-03", "XAUTUSD", "XAUTUSD",
         "Sweep and flip: Asian range swept at the London open (15-minute)",
         0, 0.00, 0.00, 0, "loses: -0.48R a trade over 86 trades (t -2.9)", NEW_PICKED_AT_8),
    Pick("RU-01", "XAUTUSD", "XAUTUSD",
         "MACD crossover beyond zero in the EMA 200 trend, swing stop, 1.5R (1-hour)",
         1, 1.48, 0.00, 100, "earns: +0.14R a trade over 115 trades (t 1.2), not significant", NEW_PICKED_AT_8),
    Pick("TD-01", "XAUTUSD", "XAUTUSD",
         "9/20 EMA cross at a tested level with trend and discount, 1.5R",
         1, -1.19, 0.00, 0, "loses: -0.13R a trade over 117 trades (t -1.2)", NEW_PICKED_AT_8),
    Pick("TD-02", "XAUTUSD", "XAUTUSD",
         "9/15 EMA cross filtered by the SMI (7, 2, 2)",
         43, -28.81, -3.04, 14, "loses: -0.25R a trade over 1,988 trades (t -5.7)", NEW_PICKED_AT_8),
    Pick("TD-03", "XAUTUSD", "XAUTUSD",
         "UT Bot pair + Schaff Trend Cycle, 2R (15-minute)",
         16, -4.06, -0.93, 31, "loses: -0.11R a trade over 728 trades (t -2.6)", NEW_PICKED_AT_8),
    Pick("TD-05", "XAUTUSD", "XAUTUSD",
         "ADX/DI with a 200 EMA retest, 2R (15-minute)",
         1, -1.07, 0.00, 0, "loses: -0.14R a trade over 64 trades (t -1.1)", NEW_PICKED_AT_8),
    Pick("TL-01", "XAUTUSD", "XAUTUSD",
         "MACD cross beyond zero in the EMA 200 trend, stop past the EMA 200, 1.5R",
         0, 0.00, 0.00, 0, "loses: -0.081R a trade over 102 trades (t -0.7)", NEW_PICKED_AT_8),
    Pick("TL-02", "XAUTUSD", "XAUTUSD",
         "Bollinger (30, 2) + RSI (13) mean reversion to the middle band",
         23, -11.06, -2.36, 26, "loses: -0.13R a trade over 725 trades (t -2.9)", NEW_PICKED_AT_8),
    Pick("TP-01", "XAUTUSD", "XAUTUSD",
         "Gold range + impulsive FVG + discount + EMA 200 (5-minute)",
         3, -2.45, -3.22, 0, "loses: -0.014R a trade over 143 trades (t -0.1)", NEW_PICKED_AT_8),
    Pick("TP-01H", "XAUTUSD", "XAUTUSD",
         "Gold range + impulsive FVG + discount + EMA 200 (1-hour)",
         0, 0.00, 0.00, 0, "earns: +0.60R a trade over 12 trades (t 1.7), not significant", NEW_PICKED_AT_8),
    Pick("TP-02", "XAUTUSD", "XAUTUSD",
         "Gold sweep of a tested level + minor trend-line break, EMA 200 side",
         34, -9.40, -1.16, 32, "loses: -0.18R a trade over 1,260 trades (t -5.1)", NEW_PICKED_AT_8),
    Pick("TP-03", "XAUTUSD", "XAUTUSD",
         "Asian range, London push, New York reversal on the 9:30 displacement ORB",
         0, 0.00, 0.00, 0, "loses: -0.41R a trade over 29 trades (t -1.9)", NEW_PICKED_AT_8),
    Pick("TP-04", "XAUTUSD", "XAUTUSD",
         "New York 15-minute ORB, limit at edge / midline / far side by impulse",
         3, -3.80, -9.07, 0, "loses: -0.43R a trade over 207 trades (t -4.3)", NEW_PICKED_AT_8),
    Pick("TS-04", "XAUTUSD", "XAUTUSD",
         "Gold: previous-day wick zones, 15-minute sweep and close-through",
         13, -2.22, -0.42, 31, "loses: -0.10R a trade over 580 trades (t -1.9)", NEW_PICKED_AT_8),
    # ... Booming Bulls (8)
    Pick("BB-07", "XAUUSD", "XAUTUSD",
         "Liquidity sweep of previous-day high/low",
         11, -3.92, -0.83, 27,
         "loses: -0.16R a trade over 667 hold-out trades (t -3.0; its variant S1, the one on paper)", NEW_PICKED_AT_8),
    Pick("BB-08", "XAUUSD", "XAUTUSD",
         "Previous-day high/low trap after 10:00 IST",
         4, -5.07, -17.31, 0, "loses: -0.26R a trade over 466 hold-out trades (t -4.9)", NEW_PICKED_AT_8),
    Pick("BB-09", "XAUUSD", "XAUTUSD",
         "Value-area (volume profile) trap",
         6, -3.62, -1.18, 17,
         "loses: -0.15R a trade over 700 hold-out trades (t -3.0; its variant R2, the one on paper)", NEW_PICKED_AT_8),
    Pick("BB-10", "XAUUSD", "XAUTUSD",
         "Gold 11:30-12:30 IST range sweep",
         12, -2.84, -0.55, 33, "loses: -0.31R a trade over 655 hold-out trades (t -6.1)", NEW_PICKED_AT_8),
    Pick("BB-12", "XAUUSD", "XAUTUSD",
         "400 EMA trap (15m)",
         0, 0.00, 0.00, 0, "loses: -0.19R a trade over 172 hold-out trades (t -2.3)", NEW_PICKED_AT_8),
    Pick("BB-13", "XAUUSD", "XAUTUSD",
         "'Prop-firm' inside-body breakout",
         11, -5.99, -1.91, 27,
         "loses: -0.099R a trade over 501 hold-out trades (t -2.2; its variant R1, the one on paper)", NEW_PICKED_AT_8),
    Pick("BB-16", "XAUUSD", "XAUTUSD",
         "Retracement-zone (Fibonacci 50-61.8%) sweep",
         2, -2.49, -32.35, 0,
         "loses: -0.20R a trade over 256 hold-out trades (t -2.1; its variant S2, the one on paper)", NEW_PICKED_AT_8),
    Pick("BB-17", "XAUUSD", "XAUTUSD",
         "Order-block 50% trap",
         24, -9.49, -1.44, 25,
         "loses: -0.19R a trade over 1,461 hold-out trades (t -5.4; its variant S1, the one on paper)",
         NEW_PICKED_AT_8),
    # ... the top-20 study (1)
    Pick("YT-11", "XAUUSD", "XAUTUSD",
         "Momentum loss into a swing level",
         2, -2.12, -33.32, 0,
         "loses: -0.23R a trade over 115 hold-out trades (t -2.1; its variant R1, the one on paper)", NEW_PICKED_AT_8),
    # ... the channel shortlist (19)
    Pick("BV-01", "XAUTUSD", "XAUTUSD",
         "Williams Alligator side and a close beyond the last fractal, fractal trailing stop, out under the teeth",
         3, -0.22, -0.11, 33, "never backtested", NEW_PICKED_AT_8),
    Pick("DX-01", "XAUTUSD", "XAUTUSD",
         "Limit at 70% of a structure-breaking impulse, stop at 100%, half at 38.2% with break-even, rest at 10%",
         26, -9.43, -1.37, 38, "never backtested", NEW_PICKED_AT_8),
    Pick("JO-01", "XAUTUSD", "XAUTUSD",
         "Ichimoku edge to edge: a close inside the cloud from one side targets the other edge",
         0, 0.00, 0.00, 0, "never backtested", NEW_PICKED_AT_8),
    Pick("NK-02", "XAUTUSD", "XAUTUSD",
         "Daily gold: SMA 20 over SMA 50 and RSI (7) at 30 or below (mirror), 10-day-low stop trailed to new swing "
         "lows",
         0, 0.00, 0.00, 0, "never backtested", NEW_PICKED_AT_8),
    Pick("PL-06", "XAUTUSD", "XAUTUSD",
         "Backtrader dip test: buy after two lower daily closes in a row, sell five days later, three-ATR guard stop",
         1, -1.00, 0.00, 0, "never backtested", NEW_PICKED_AT_8),
    Pick("RU-07", "XAUTUSD", "XAUTUSD",
         "RSI under 30, then the first candle closing well above the Bollinger middle band, stop below the lower "
         "band, 1.5R",
         5, -1.62, -0.86, 40, "never backtested", NEW_PICKED_AT_8),
    Pick("SK-01", "XAUTUSD", "XAUTUSD",
         "Exhaustive four-candle leg past the previous impulse's level, limit back at the level with the 20 MA, 2R",
         0, 0.00, 0.00, 0, "never backtested", NEW_PICKED_AT_8),
    Pick("TC-04", "XAUTUSD", "XAUTUSD",
         "5-minute EMA 100 trend, a close outside the opposite Bollinger Band (20, 1) back inside within 3 bars, 3R",
         8, -4.30, -1.08, 12, "never backtested", NEW_PICKED_AT_8),
    Pick("TC-05", "XAUTUSD", "XAUTUSD",
         "Daily Bollinger (20, 2.5) spike and snap-back, next day's 15-minute engulfing candle with the EMA 50 trail",
         0, 0.00, 0.00, 0, "never backtested", NEW_PICKED_AT_8),
    Pick("TC-08", "XAUTUSD", "XAUTUSD",
         "Daily fakeout: a new 20-day high (low), a close back past the prior day's low (high), next open, 2R",
         0, 0.00, 0.00, 0, "never backtested", NEW_PICKED_AT_8),
    Pick("TC-10", "XAUTUSD", "XAUTUSD",
         "15-minute pullback against the 4-hour EMA 50 with an RSI (14) divergence, a strong close through, 2R",
         0, 0.00, 0.00, 0, "never backtested", NEW_PICKED_AT_8),
    Pick("TC-13", "XAUTUSD", "XAUTUSD",
         "Central pivot rejection with the pivot trend: a pin at the daily pivot, a strong candle away, S1/S2 target",
         2, -2.12, -98.90, 0, "never backtested", NEW_PICKED_AT_8),
    Pick("TK-07", "XAUTUSD", "XAUTUSD",
         "Stochastic (14, 3, 3) divergence in the EMA 50/200 trend, %K back out of the zone, limit at the retest, 2R",
         2, 0.77, 0.24, 50, "never backtested", NEW_PICKED_AT_8),
    Pick("TK-08", "XAUTUSD", "XAUTUSD",
         "Daily Stochastic RSI %K/%D cross with the daily EMA 50 side, two-ATR stop, out on the opposite cross",
         0, 0.00, 0.00, 0, "never backtested", NEW_PICKED_AT_8),
    Pick("TL-06", "XAUTUSD", "XAUTUSD",
         "Range breakout confirmed by a momentum candle, stop past the level, half at 1.5R, rest on the Chandelier "
         "flip",
         1, -1.05, 0.00, 0, "never backtested", NEW_PICKED_AT_8),
    Pick("TQ-02", "XAUTUSD", "XAUTUSD",
         "EMA 50 / 200 cross, the first touch of the EMA 50 and a candle back beyond it, 2 ATR stop, 1.5R",
         57, -37.79, -4.37, 26, "never backtested", NEW_PICKED_AT_8),
    Pick("TT-02", "XAUTUSD", "XAUTUSD",
         "Daily break of the highest high above the 50 EMA, a 4-hour candle combination at the broken level, 2R",
         0, 0.00, 0.00, 0, "never backtested", NEW_PICKED_AT_8),
    Pick("VS-02", "XAUTUSD", "XAUTUSD",
         "4-hour gold: SMA 9 over EMA 20 confirmed by the next close, 2 ATR stop trailed at EMA 20 - 1 ATR (long "
         "only)",
         0, 0.00, 0.00, 0, "never backtested", NEW_PICKED_AT_8),
    Pick("VS-03", "XAUTUSD", "XAUTUSD",
         "Gold weekend gap of 0.15% or more: a 1-hour close beyond the 6-bar box toward it, target last week's close",
         1, 1.61, 0.00, 100, "never backtested", NEW_PICKED_AT_8),
    # ... the crypto playlist (17)
    Pick("CP-03", "XAUUSD", "XAUTUSD",
         "Range ping-pong and range breakout",
         12, -8.00, -2.45, 8, "never backtested", NEW_PICKED_AT_8),
    Pick("CP-07", "XAUUSD", "XAUTUSD",
         "Head and shoulders / inverted",
         13, -10.70, -6.98, 0, "never backtested", NEW_PICKED_AT_8),
    Pick("CP-08", "XAUUSD", "XAUTUSD", "Flag and pole", 13, -3.48, -0.74, 23, "never backtested", NEW_PICKED_AT_8),
    Pick("CP-09", "XAUUSD", "XAUTUSD",
         "Trap of a swing level",
         19, -8.17, -1.49, 21, "never backtested", NEW_PICKED_AT_8),
    Pick("CP-10", "XAUUSD", "XAUTUSD",
         "Retest of a broken level",
         17, -6.01, -1.10, 24, "never backtested", NEW_PICKED_AT_8),
    Pick("CP-12", "XAUUSD", "XAUTUSD",
         "Current-day high/low sweep",
         10, -5.59, -1.79, 10, "never backtested", NEW_PICKED_AT_8),
    Pick("CP-13", "XAUUSD", "XAUTUSD",
         "15m order block entered on a 5m FVG",
         6, -6.67, -1.80, 17, "never backtested", NEW_PICKED_AT_8),
    Pick("CP-16", "XAUUSD", "XAUTUSD",
         "ICT previous-day / week high-low sweep",
         15, -0.68, -0.16, 27, "never backtested", NEW_PICKED_AT_8),
    Pick("CP-17", "XAUUSD", "XAUTUSD",
         "Fair value gap, third touch",
         14, -11.99, -2.68, 14, "never backtested", NEW_PICKED_AT_8),
    Pick("CP-18", "XAUUSD", "XAUTUSD",
         "Order block at its 50%",
         18, -37.96, -3.18, 17, "never backtested", NEW_PICKED_AT_8),
    Pick("CP-20", "XAUUSD", "XAUTUSD",
         "Inverse fair value gap",
         18, -14.73, -4.69, 6, "never backtested", NEW_PICKED_AT_8),
    Pick("CP-22", "XAUUSD", "XAUTUSD",
         "CISD after a liquidity sweep",
         19, -0.39, -0.06, 32, "never backtested", NEW_PICKED_AT_8),
    Pick("CP-24", "XAUUSD", "XAUTUSD", "SMT divergence", 22, -0.44, -0.07, 32, "never backtested", NEW_PICKED_AT_8),
    Pick("CP-25", "XAUUSD", "XAUTUSD",
         "Optimal trade entry (0.705-0.79)",
         18, -3.89, -0.73, 22, "never backtested", NEW_PICKED_AT_8),
    Pick("CP-26", "XAUUSD", "XAUTUSD", "Turtle soup", 17, -9.96, -1.84, 24, "never backtested", NEW_PICKED_AT_8),
    Pick("CP-27", "XAUUSD", "XAUTUSD", "Unicorn model", 11, 0.89, 0.21, 27, "never backtested", NEW_PICKED_AT_8),
    Pick("CP-28", "XAUUSD", "XAUTUSD",
         "Silver bullet (19:30-20:30 IST)",
         1, -0.08, 0.00, 0, "never backtested", NEW_PICKED_AT_8),
    # ... Gold strategies v2 (channels 21-40) (16)
    Pick("AF-03", "XAUTUSD", "XAUTUSD",
         "Gold inside-day break: the first 15-minute close beyond the inside day's high (low), stop beyond that "
         "candle, target the mother day's high (low) or 2R",
         1, -1.10, 0.00, 0, "never backtested", NEW_PICKED_AT_8),
    Pick("AF-04", "XAUTUSD", "XAUTUSD",
         "COMEX-hours break of a prior-day high (low) tested at least twice: a fresh 5-minute close beyond it, stop "
         "under the last 30 minutes, target last week's high (low) or 2R",
         0, 0.00, 0.00, 0, "never backtested", NEW_PICKED_AT_8),
    Pick("BO-01", "XAUTUSD", "XAUTUSD",
         "Anchored VWAP from the last 4-hour swing in a 4-hour trend: a 15-minute candle that retests it against the "
         "trend and closes back, target the last swing or 2R",
         1, -1.04, 0.00, 0, "never backtested", NEW_PICKED_AT_8),
    Pick("BO-02", "XAUTUSD", "XAUTUSD",
         "False breakout of a daily key level (previous day's high / low, last daily swing): back inside within an "
         "hour, entry at the level, stop 2 pips beyond the tail, 4R",
         2, -4.19, -2.17, 0, "never backtested", NEW_PICKED_AT_8),
    Pick("CA-01", "XAUTUSD", "XAUTUSD",
         "New York open: the overnight volume profile against the session's at 10:00; when value has moved, a limit "
         "at the overnight point of control, target the session value area's far edge",
         0, 0.00, 0.00, 0, "never backtested", NEW_PICKED_AT_8),
    Pick("CA-02", "XAUTUSD", "XAUTUSD",
         "Yesterday's premium is today's discount: the session value area low reaches the previous regular session's "
         "value area high (mirror); a limit there, stop at yesterday's point of control",
         0, 0.00, 0.00, 0, "never backtested", NEW_PICKED_AT_8),
    Pick("HF-01", "XAUTUSD", "XAUTUSD",
         "Sweep, break, retest in the 1-hour trend: a 5-minute sweep of the last swing, a close through the swing on "
         "the other side, a limit at half of that leg; target the last 1-hour swing or 2R (kill zones)",
         0, 0.00, 0.00, 0, "never backtested", NEW_PICKED_AT_8),
    Pick("MA-02", "XAUTUSD", "XAUTUSD",
         "Daily Heikin Ashi direction; a 1-hour Heikin Ashi candle with no wick against it and a bigger body, beyond "
         "the previous day's extreme; held until an opposite-colour candle (swing)",
         2, -1.59, -1.76, 0, "never backtested", NEW_PICKED_AT_8),
    Pick("MA-03", "XAUTUSD", "XAUTUSD",
         "5-minute scalp: smoothed MAs 21/50/200 fanned out, RSI on the trend's side, a three-line strike; stop twice "
         "the engulfing candle, out on an RSI divergence or after six candles",
         2, 0.63, 1.13, 100, "never backtested", NEW_PICKED_AT_8),
    Pick("MA-04", "XAUTUSD", "XAUTUSD",
         "RSI (14) leaves 70 / 30 and closes back inside on 15 minutes: trade toward the middle, stop beyond the "
         "swing it made, 2R",
         5, -2.44, -0.82, 20, "never backtested", NEW_PICKED_AT_8),
    Pick("PF-01", "XAUTUSD", "XAUTUSD",
         "Claudia's 30-minute engulfing zone: a 5-minute pull back into the candle's body, then two highs (lows) "
         "broken; stop beyond the pull back, target the previous high (low) or 2R",
         9, -1.54, -0.45, 33, "never backtested", NEW_PICKED_AT_8),
    Pick("RU-10", "XAUTUSD", "XAUTUSD",
         "Donchian Channel (20) with the 200 EMA on 30 minutes: the upper band's new high after the lower band's new "
         "low (mirror), stop just beyond the other band, 1.5R",
         0, 0.00, 0.00, 0, "never backtested", NEW_PICKED_AT_8),
    Pick("TO-01", "XAUTUSD", "XAUTUSD",
         "Daily 9-period MA side; a 1-hour Bollinger Band (20, 2) touch at the previous swing, a $15 stop beyond it, "
         "1:5 (Delta XAUUSD)",
         0, 0.00, 0.00, 0, "never backtested", NEW_PICKED_AT_8),
    Pick("TQ-05", "XAUTUSD", "XAUTUSD",
         "Triple Supertrend (12/3, 11/2, 10/1) with the Stochastic RSI and the 200 EMA on 1 hour: a cross out of 20 "
         "(80) with two Supertrends agreeing, stop at the second line, 1.5R",
         1, -1.02, 0.00, 0, "never backtested", NEW_PICKED_AT_8),
    Pick("TU-01", "XAUTUSD", "XAUTUSD",
         "After 8:30 New York an hour sweeps the previous day's high (low) and closes back inside; a 5-minute fair "
         "value gap in the premium (discount); stop on the intermediate high, 2R",
         0, 0.00, 0.00, 0, "never backtested", NEW_PICKED_AT_8),
    Pick("TU-02", "XAUTUSD", "XAUTUSD",
         "Fractal model: an hour sweeps the previous hour's high (low) and closes back inside; in the next two hours "
         "a 5-minute close through the run that made the extreme; stop there, 2R (London and New York morning)",
         5, -4.65, -5.18, 0, "never backtested", NEW_PICKED_AT_8),
    # ... the 11-channel study (3)
    Pick("BG-02", "XAUUSD", "XAUTUSD",
         "The liquidation candle scalp, 2R",
         140, -36.73, -2.12, 35, "never backtested", NEW_PICKED_AT_8),
    Pick("BG-03", "XAUUSD", "XAUTUSD",
         "1-minute scalp: 15-minute point of interest, 1-minute sweep zone retest",
         113, -148.10, -5.29, 29, "never backtested", NEW_PICKED_AT_8),
    Pick("TH-03", "XAUUSD", "XAUTUSD",
         "Renko + Ichimoku dual system, gold",
         0, 0.00, 0.00, 0, "never backtested", NEW_PICKED_AT_8),
    # ... The Trade Room (2)
    Pick("TR-03", "XAUTUSD", "XAUTUSD",
         "Momentum candle through the EMA 9 and 15: a limit at its 50%, the stop beyond it, 1:2 (15 minutes)",
         21, -9.61, -1.60, 24, "never backtested", NEW_PICKED_AT_8),
    Pick("TR-04", "XAUTUSD", "XAUTUSD",
         "TR-01's EMA 9/15 three-candle scalp on Delta gold and bitcoin (15 minutes)",
         20, -7.85, -1.27, 25, "never backtested", NEW_PICKED_AT_8),
)
# picked by the owner on 14 Nov 2026 from the Crypto tab; records = their bitcoin paper trades at 09:44 IST
CRYPTO_PICKS: tuple[Pick, ...] = (
    Pick("TH-05", "BTCUSD", "BTCUSD", "EMA 50/200 trend, pullback to EMA 50 with RSI 40-55", 9, 8.41, 1.00, 44,
         "never backtested"),
    Pick("TL-04", "BTCUSD", "BTCUSD", "EMA 200 + RSI 50 + engulfing, stop two candles, 2R", 15, 3.58, 0.67, 47,
         "loses: -0.31R a trade over 2,134 trades (t -11.1)"),
    Pick("TH-01", "BTCUSD", "BTCUSD", "Bitcoin 6 PM session: anchored VWAP + EMA 25, the N pattern", 9, 9.55, 0.49, 11,
         "never backtested"),
    # added by the owner on 15 Nov 2026 from the Crypto tab; record = its bitcoin paper trades at 13:40 IST
    Pick("TD-02", "BTCUSD", "BTCUSD", "9/15 EMA cross filtered by the SMI (7, 2, 2)", 7, 20.0, 0.94, 43,
         "loses: -0.37R a trade over 998 trades (t -3.5)", "2026-11-15T13:40:00+05:30"),
    # added by the owner on 18 Nov 2026 from the Premium leaderboard's bitcoin rows; records = their bitcoin paper trades
    # at 22:00 IST
    Pick("TH-06", "BTCUSD", "BTCUSD", "Bitcoin 07:15-07:30 IST range breakout, stop at mid-range", 9, 5.29, 1.12, 78,
         "never backtested", NEW_PICKED_AT),
    Pick("DT-02", "BTCUSD", "BTCUSD", "MACD + Parabolic SAR + EMA 200, stop at the dot, 1:1 (30-minute)", 15, 4.36, 1.21, 73,
         "loses: -0.18R a trade over 1,170 trades (t -6.0)", NEW_PICKED_AT),
    Pick("RU-06", "BTCUSD", "BTCUSD", "Zero-lag MACD cross below/above zero in the 200 EMA trend, pullback stop, 1.5R", 9,
         5.30, 1.58, 67, "never backtested", NEW_PICKED_AT),
    Pick("NJ-47", "BTCUSD", "BTCUSD", "Smoothed Heikin Ashi retest, 1:3", 4, 3.57, 0.77, 50, "never backtested",
         NEW_PICKED_AT),
    Pick("RU-03", "BTCUSD", "BTCUSD", "Opposite RSI: RSI through 70/30 with ADX 25 in the EMA 200 trend, 1.5R", 7, 3.32,
         1.24, 57, "loses: -0.081R a trade over 417 trades (t -1.7)", NEW_PICKED_AT),
    # the second batch (23:50 IST): six more bitcoin books. DT-01's t (4 trades of almost the same R) means nothing.
    Pick("TH-04", "BTCUSD", "BTCUSD", "Renko + Ichimoku dual system, bitcoin", 0, 0.0, 0.0, 0, "never backtested",
         NEW_PICKED_AT_2),
    Pick("DT-01", "BTCUSD", "BTCUSD", "MACD cross in the EMA 100 trend, swing stop, 1.5R (1-hour)", 4, 5.68, 65.44, 100,
         "loses: -0.11R a trade over 281 trades (t -1.5)", NEW_PICKED_AT_2),
    Pick("TH-07", "BTCUSD", "BTCUSD", "Three-way confirmation on 30 minutes", 1, 4.96, 0.0, 100, "never backtested",
         NEW_PICKED_AT_2),
    Pick("NJ-27", "BTCUSD", "BTCUSD", "20-candle channel breakout with EMA 200 and ATR stops, 4 hours", 1, 3.03, 0.0, 100,
         "never backtested", NEW_PICKED_AT_2),
    Pick("PT-04", "BTCUSD", "BTCUSD", "4-hour inside-bar breakout in the trend, 2R", 1, 1.90, 0.0, 100,
         "loses: -0.20R a trade over 270 trades (t -2.3)", NEW_PICKED_AT_2),
    Pick("SB-04", "BTCUSD", "BTCUSD", "200 EMA retest with a confirmation candle", 1, 1.80, 0.0, 100, "never backtested",
         NEW_PICKED_AT_2),
    # the owner's 22 Nov screenshots of the Crypto tab (records at NEW_PICKED_AT_4, 14:30 IST): seven bitcoin books ...
    Pick("DT-05", "BTCUSD", "BTCUSD", "15-minute Chaikin Money Flow side + MACD cross, 1.5R", 24, 4.44, 0.76, 54,
         "loses: -0.26R a trade over 1,540 trades (t -9.2)", NEW_PICKED_AT_4),
    Pick("TL-03", "BTCUSD", "BTCUSD", "DEMA 200 + Supertrend (12, 3), exit on the opposite signal", 10, 6.51, 0.91, 50,
         "loses: -0.22R a trade over 1,313 trades (t -5.2)", NEW_PICKED_AT_4),
    Pick("RU-04", "BTCUSD", "BTCUSD", "Williams fractal breakout in the 200 MA trend, 1.5R", 21, 1.58, 0.32, 43,
         "loses: -0.16R a trade over 1,178 trades (t -5.3)", NEW_PICKED_AT_4),
    Pick("KA-01", "BTCUSD", "BTCUSD", "Break of the previous hour/day high or low after a staircase approach, two closes, "
         "swing stop, 1R", 5, 1.19, 0.74, 60, "never backtested", NEW_PICKED_AT_4),
    Pick("DD-01", "BTCUSD", "BTCUSD", "Over-extended RSI: RSI (14) crossing above 70 with the SSL trend and the TDFI, 1% "
         "stop, half at 1%, rest at 2%", 10, 4.23, 1.23, 60, "never backtested", NEW_PICKED_AT_4),
    Pick("TD-04", "BTCUSD", "BTCUSD", "UT Bot + linear-regression candles trend ride (1-hour)", 16, 0.86, 0.35, 38,
         "loses: -0.12R a trade over 929 trades (t -5.8)", NEW_PICKED_AT_4),
    Pick("TC-04", "BTCUSD", "BTCUSD", "5-minute EMA 100 trend, a close outside the opposite Bollinger Band (20, 1) back "
         "inside within 3 bars, 3R", 10, 1.65, 0.27, 40, "never backtested", NEW_PICKED_AT_4),
    # ... and two ether books, on Delta's ETHUSD perpetual (their bitcoin books are not picks)
    Pick("DD-04", "ETHUSD", "ETHUSD", "Bollinger 1-2-3: above the upper band, under the lower, rejected at the middle, "
         "break of the 1-3 line, 1.5R", 9, 4.38, 1.31, 56, "never backtested", NEW_PICKED_AT_4),
    Pick("BX-02", "ETHUSD", "ETHUSD", "TradingView Pivot Reversal (4, 2) on 1-hour bars: stop orders at the latest pivots, "
         "stop and reverse", 10, 2.04, 0.35, 30, "never backtested", NEW_PICKED_AT_4),
    # the owner's 24 Nov screenshots of the Crypto tab (records at NEW_PICKED_AT_5, 00:30 IST): six more bitcoin books,
    # DD-04's among them (its ether book is above; a pick is (account, market)) ...
    Pick("NJ-43", "BTCUSD", "BTCUSD", "Williams Alligator pullback to the teeth", 11, 2.69, 0.58, 55, "never backtested",
         NEW_PICKED_AT_5),
    Pick("TD-03", "BTCUSD", "BTCUSD", "UT Bot pair + Schaff Trend Cycle, 2R (15-minute)", 21, 1.38, 0.24, 48,
         "loses: -0.20R a trade over 1,092 trades (t -5.5)", NEW_PICKED_AT_5),
    Pick("NJ-28", "BTCUSD", "BTCUSD", "Fibonacci OTE: a 0.618 tap with an FVG", 8, 0.57, 0.13, 50, "never backtested",
         NEW_PICKED_AT_5),
    Pick("SC-02", "BTCUSD", "BTCUSD", "Cumulative delta divergence: a higher high (lower low) with a lower (higher) "
         "session CVD, close through, 2R", 3, 4.01, 3.76, 100, "never backtested", NEW_PICKED_AT_5),
    Pick("NJ-37", "BTCUSD", "BTCUSD", "The New York open fair value gap", 3, 2.49, 0.85, 67, "never backtested",
         NEW_PICKED_AT_5),
    Pick("DD-04", "BTCUSD", "BTCUSD", "Bollinger 1-2-3: above the upper band, under the lower, rejected at the middle, "
         "break of the 1-3 line, 1.5R", 8, 1.03, 0.31, 50, "never backtested", NEW_PICKED_AT_5),
    # ... and two more ether books on ETHUSD (their bitcoin books are not picks)
    Pick("DD-03", "ETHUSD", "ETHUSD", "Hull MA cross with the Awesome Oscillator and CMF above zero, T3 (300) and TDFI "
         "filters, 3 ATR stop, 1.3R", 27, 1.04, 0.26, 37, "never backtested", NEW_PICKED_AT_5),
    Pick("BX-01", "ETHUSD", "ETHUSD", "First green Heikin Ashi candle with MFI (14) at 20 or below, out on the first red "
         "one after MFI 80 (long only)", 5, 3.97, 0.83, 60, "never backtested", NEW_PICKED_AT_5),
)
# 28 Nov 2026: the owner's seven BTC books in a separate second tab, following
# premium_gold. The original crypto picks, settings and ledger remain unchanged.
_CRYPTO_PREVIOUS_PICKS = CRYPTO_PICKS
_BTC_SELECTION = ("DT-05", "TH-05", "TL-03", "DT-02", "TH-01", "PV-04", "TD-02")
_BTC_AVAILABLE = {p.acct: p for p in _CRYPTO_PREVIOUS_PICKS if p.product == "BTCUSD"}
_BTC_AVAILABLE["PV-04"] = Pick(
    "PV-04", "BTCUSD", "BTCUSD",
    "No-bias SMC scalp: daily levels, two 1-hour candles, 15-minute sweep and break",
    0, 0.0, 0.0, 0,
    "loses: -0.157R a trade over 386 trades (t -3.32); frozen paper R snapshot not captured; see current paper record",
    "2026-11-28T19:32:00+05:30",
)
PREMIUM_BTC_PICKS = tuple(_BTC_AVAILABLE[acct] for acct in _BTC_SELECTION)
# The original BTC/ETH desk keeps every existing pick and its stored settings.
CRYPTO_PICKS = _CRYPTO_PREVIOUS_PICKS

# 24 Nov 2026 (evening), the owner's ask: the Gold Desk H1 test's six best paper records as a SEPARATE real-money book,
# "Premium Gold Strategies", beside the gold desk (which keeps its own copies of them). In the order of the Gold Desk's
# "Strategy records" ranking; records = their closed H1 positions at NEW_PICKED_AT_6 (20:30 IST), in R.
PREMIUM_GOLD_PICKS: tuple[Pick, ...] = (
    _h1("H1-RIB", "ema_ribbon", "EMA Ribbon Compression · 4h", 12, 5.57, 1.00, 50, NEW_PICKED_AT_6),
    _h1("H1-PIV", "pivot_break", "Pivot R1/S1 Break · 4h", 23, 7.22, 0.95, 43, NEW_PICKED_AT_6),
    _h1("H1-DCF", "donchian_fast", "Donchian Breakout (fast) · 4h", 20, 7.02, 1.03, 45, NEW_PICKED_AT_6),
    _h1("H1-RND", "round_number_break", "Round Number Break · 4h", 22, 3.99, 0.56, 41, NEW_PICKED_AT_6),
    _h1("H1-DCS", "donchian_slow", "Donchian Breakout (slow) · 4h", 7, 2.34, 0.54, 43, NEW_PICKED_AT_6),
    _h1("H1-KLT", "keltner_break", "Keltner Breakout · 4h", 17, 3.98, 0.64, 41, NEW_PICKED_AT_6),
)
# 25 Dec 2026, the owner: "remove the deleted strategies from the ... notes also". No fixed note names a strategy or counts
# them: _now_note writes what is on the desk now, and STRATEGY_NOTES' lines show only while their strategy is on it.
GOLD_NOTES = (
    "Real money on gold strategies the owner picked from 13 Nov 2026 on, from three places: the Premium paper desk's gold "
    "books, the Gold Desk's H1 test and its Strategy Factory board. The size is the owner's choice: one contract a trade, "
    "the smallest order Delta allows (or $1 to $5 of risk picked on this page).",
    "Most were picked after a few good paper trades; on 28 Nov every Premium gold book not here yet joined, whatever its "
    "record. The H1 templates were tested only as a family, and the Factory strategies only by the Factory's own backtest, "
    "whose replay reads future 4-hour bars.",
    "Every one of them trades on Delta's own live data: the paper desk reads gold from Delta's XAUTUSD one-minute "
    "candles (not from COMEX or Yahoo), the Gold Desk's H1 test and its Strategy Factory tab trade Delta's XAUTUSD, and "
    "the real orders go to Delta's XAUTUSD perpetual.",
    "EVERY signal becomes a real position (the owner's ask, 19 Nov): an open paper trade of any strategy here is "
    "copied, however late this desk sees it and however far the price has moved from the paper entry, including trades already "
    "open when the desk was switched on, with the paper's own stop and target. There is no daily loss stop and no cap on "
    "what one contract may lose: the only rule is the size, one contract.",
    "A copy waits, and is tried again every cycle, while the price is not at least a little inside the paper's stop and "
    "target (5 ticks and a tenth of its risk, so a fill cannot land past a level), while its source is silent, while "
    "Delta gives no quote, or while the wallet has too little free margin; it is never given up for being late. A paper "
    "trade that closes before it is copied is not copied, and the switches (this desk's and Main Control) still apply.",
    "A paper trade with no stop at all gets a protective stop 3% from its fill, so no "
    "real trade is ever without a stop; it otherwise closes when its paper trade does. A stop farther than 7% from the "
    "price is pulled in to 7%: at 10x leverage Delta liquidates a position about 9.5% against it.",
    "The H1 templates' trades are the Gold Desk's own H1 positions (4-hour bars, held up to ten days), and the "
    "Factory strategies' are the positions of the Gold Desk's Strategy Factory tab ($1,111 paper sleeves on closed bars "
    "of 5 minutes to 4 hours); both are copied the same way, and this desk only reads them.",
    "One gold contract is 0.001 XAUT (about $4 of gold), so a trade of one contract loses cents at its stop.",
    "All of them can hold a trade at the same time (from 15 Nov), each its own trade, and Delta shows their sum as one gold "
    "position. From 28 Nov Delta's 100 open orders on XAUTUSD no longer cap how many: only the 80 stops nearest the "
    "price rest on Delta (below).",
    "This desk trades gold (XAUTUSD) only; the bitcoin desk is beside it on the Delta Exchange Live Trading page. Each "
    "has its own switch.",
    "Stops and targets (from 28 Nov): the 80 stops nearest the price, of this desk and the Premium Gold book together, "
    "rest on Delta itself, so they hold even if this server goes down; every other stop, and every target, is watched "
    "by this server on Delta's live gold price (about once a second), and the trade is closed at the market the moment "
    "its stop or target is reached. As the price moves, the stops it nears are put on Delta and far ones taken off.",
    "One safety stop on Delta covers the whole gold position: reduce-only, on the mark price, just beyond the "
    "farthest stop on the losing side, so it never fires while this server runs; if this server is away, a big move "
    "cannot run to liquidation. If it ever fires, every open trade is booked closed at its price.",
    "Delta allows an account 100 open orders on XAUTUSD, shared with the Premium Gold book; the resting stops are kept "
    "to 80 so entries find room. Should they still be full, a new signal is skipped and recorded as \"Delta's "
    "100-order limit full\"; live trading stays on, and new signals go through again as trades close.",
    "Leverage is set to 10x on XAUTUSD before going live; positions are capped at $2,500 of notional.",
    "Fees and funding are Delta's own, read from its fills. Profit and loss are in US dollars.",
)
CRYPTO_NOTES = (
    "Real money on strategies the owner picked from 14 Nov 2026 on, from the Premium Strategies board: bitcoin books on "
    "Delta's BTCUSD and ether books on its ETHUSD. The size is the owner's choice: one contract a trade, the smallest order "
    "Delta allows (or $1 to $5 of risk picked on this page). Most had only a few paper trades when they were picked.",
    "EVERY signal becomes a real position (the owner's ask, 19 Nov): each real trade is the paper desk's trade on "
    "Delta's live BTCUSD (or ETHUSD) candles, its entry, stop, target and exit, copied however late this desk sees it "
    "and however far the price has moved, including trades already open when the desk was switched on. There is no "
    "daily loss stop and no cap on what one contract may lose: the only rule is the size, one contract (0.001 BTC, or "
    "0.01 ETH).",
    "A copy waits, and is tried again every cycle, while the price is not at least a little inside the paper's stop and "
    "target, while the paper desk is silent, while Delta gives no quote, or while the wallet has too little free margin: "
    "each open bitcoin contract holds about a tenth of its notional (about $6) as margin, an ether contract about $2. "
    "A paper trade that closes before it is copied is not copied.",
    "A stop farther than 7% from the price is pulled in to 7% on Delta: at "
    "10x leverage Delta liquidates a position about 9.5% against it, so a farther stop could never be reached. A paper "
    "trade with no stop gets one 3% away.",
    "All of them can hold a trade at the same time (from 15 Nov): each trade is its own order with its own stop and "
    "target on Delta, and Delta shows their sum as one position a product (one bitcoin, one ether).",
    "Each trade's stop and target live on Delta itself, so it stays protected if this server goes down.",
    "Leverage is set to 10x on BTCUSD before going live, and confirmed at 10x on ETHUSD before its first trade; "
    "positions are capped at $2,500 of notional.",
    "Fees and funding are Delta's own, read from its fills. Profit and loss are in US dollars.",
    "This desk and the gold desk (beside it on this page, and on Premium Strategies > Real money · Delta gold) share the "
    "Delta account and its keys; each has its own switch.",
)
PREMIUM_GOLD_NOTES = (
    "Real money on strategies of the Gold Desk's H1 test, picked by the owner from 24 Nov 2026 on from its Strategy "
    "records, all on 4-hour bars. A separate book with its own switches, trades and results. Since 5 Dec a signal opens "
    "one real trade only, on the first live book that has its strategy ON, the gold desk before this one: to trade a "
    "strategy here, switch it off there.",
    "The H1 test's templates were tested only as a family (pooled, +12.2 bp a trade net on Delta's 2026 data, the data "
    "they were found in); those picked had its best paper records then.",
    "Size: each strategy's own lots, 1 until changed in this book's table. One lot is 0.001 XAUT, about $3.6 of gold "
    "at $3,600 an ounce, and at 10x it holds a tenth of that as margin; the page shows any lots in dollars and rupees. "
    "Every trade is capped at $2,500 of notional and at the product's most lots a trade.",
    "EVERY signal becomes a real position, as on the gold desk: an open H1 position of its strategies is copied however late "
    "this book sees it, with that position's own stop (a stop more than 7% away is pulled in to 7%) and its target, "
    "both handled as on the gold desk. "
    "A copy waits while the price is not inside its stop and target with room, while the Gold Desk is silent, while Delta "
    "gives no quote, or while the wallet has too little free margin. No daily loss stop.",
    "This book starts OFF: its own switch, on this tab, turns it on (one confirmation). The gold desk's switch does not "
    "move it, nor this one the gold desk.",
    "Delta shows all of the account's XAUTUSD trades, both books', as one position; each book checks the account against "
    "the sum of both, and each trade closes only its own contracts. From 28 Nov the two books share 80 stops resting "
    "on Delta (the nearest the price); this server watches the others and every target, and one safety stop on Delta "
    "covers the whole gold position. Should Delta's 100 open orders on XAUTUSD still be full, a new signal is skipped "
    "and recorded as \"Delta's 100-order limit full\", and the book stays on.",
    "Fees and funding are Delta's own, read from its fills. Profit and loss are in US dollars.",
)
# 5 Dec 2026, the owner's ask: the Premium Strategies board's Crypto rows they sent, on real money as a group of their
# own, "Premium Strategies Set 01", skipping any already here. Eight of the twelve are the bitcoin desk's own picks
# (DT-05, RU-06, TH-05, SC-02, TH-06, DT-02, SB-04 and DT-01 on BTCUSD); these four are new: two bitcoin books and two
# ether books (DD-01's bitcoin book is the bitcoin desk's; a pick is (account, market)). Records = their closed paper
# trades with qty > 0 at NEW_PICKED_AT_9 (17:30 IST), in R, by the Premium method; none was ever backtested.
PREMIUM_SET01_PICKS: tuple[Pick, ...] = (
    Pick("TD-11", "BTCUSD", "BTCUSD", "First pullback to the previous session's point of control after price moves "
         "away, 1:1 at 15% of ADR", 8, 0.64, 0.22, 62, "never backtested", NEW_PICKED_AT_9),
    Pick("CP-14", "BTCUSD", "BTCUSD", "Order-flow absorption", 15, 5.52, 1.15, 60, "never backtested", NEW_PICKED_AT_9),
    Pick("SA-02", "ETHUSD", "ETHUSD", "KAMA trend on 15 minutes and 4 hours, ADX over 50, choppiness under 50, narrow "
         "bands, 2.5 ATR, 10-bar wait", 5, 2.74, 1.37, 80, "never backtested", NEW_PICKED_AT_9),
    Pick("DD-01", "ETHUSD", "ETHUSD", "Over-extended RSI: RSI (14) crossing above 70 with the SSL trend and the TDFI, 1% "
         "stop, half at 1%, rest at 2%", 35, 1.37, 0.21, 40, "never backtested", NEW_PICKED_AT_9),
)
PREMIUM_SET01_NOTES = (
    "Real money on strategies you picked from 5 Dec 2026 on from the Premium Strategies board's Crypto tab, as a group of "
    "their own: bitcoin books on Delta's BTCUSD and ether books on its ETHUSD. Rows you sent that were already on the "
    "bitcoin desk were not added here: they trade there, at that desk's switches. Most had only a few paper trades when "
    "they were picked.",
    "EVERY signal becomes a real position, as on the bitcoin desk: an open paper trade of its strategies is copied however "
    "late this book sees it and however far the price has moved, with the paper's own stop and target on Delta (a stop "
    "more than 7% away is pulled in to 7%). A copy waits while the price is not inside its stop and target with room, "
    "while the paper desk is silent, while Delta gives no quote, or while the wallet has too little free margin. No "
    "daily loss stop.",
    "Size: each strategy's own lots, 1 until changed in this book's table (one bitcoin contract is 0.001 BTC, one "
    "ether contract 0.01 ETH); every trade is capped at $2,500 of notional and at the product's most lots a trade.",
    "This book starts OFF: its own switch, on this tab, turns it on (one confirmation). The bitcoin desk's switch does "
    "not move it, nor this one the bitcoin desk.",
    "Delta shows all of the account's BTCUSD trades, and all of its ETHUSD trades, as one position each: this book, the "
    "bitcoin desk and the Premium 7 book are checked together against the account, and each trade closes only its own "
    "contracts.",
    "Fees and funding are Delta's own, read from its fills. Profit and loss are in US dollars.",
)
# 5 Dec 2026 (night), the owner's ask: twenty gold rows of the Premium Strategies board as the gold desk's own group
# "Premium Strategies Set 01" - first "skip any already there" (nineteen were: the gold desk copies every Premium gold
# book), then "even if already there, add them in this set also, show all the trades history". So all twenty, in the
# board's rank order; the gold desk's own name and backtest note for each of its nineteen. Records = closed paper trades
# with qty > 0 at NEW_PICKED_AT_10 (22:30 IST), in R, by the Premium method.
PREMIUM_GOLD_SET01_PICKS: tuple[Pick, ...] = (
    Pick("YT-18", "XAUUSD", "XAUTUSD", "Heikin-Ashi colour change + RSI 50",
         36, 4.28, 0.47, 47, "loses: -0.14R a trade over 1,960 hold-out trades (t -3.5)", NEW_PICKED_AT_10),
    Pick("TNU-02", "XAUTUSD", "XAUTUSD", "Gold 15-minute range: a close outside it trades the breakout, a sweep that"
         " closes back inside trades the rejection; target the next two-candle liquidity",
         6, 4.29, 2.96, 83, "never backtested", NEW_PICKED_AT_10),
    Pick("TC-11", "XAUTUSD", "XAUTUSD", "RSI (14) divergence at a lower low (higher high), a close beyond the high "
         "(low) between the swings, 2R",
         2, 2.79, 2.35, 100, "never backtested", NEW_PICKED_AT_10),
    Pick("RU-02", "XAUTUSD", "XAUTUSD", "Stochastic below 20, then a MACD cross, 1.5R (30-minute)",
         26, 9.84, 2.1, 65, "loses: -0.06R a trade over 795 trades (t -1.6)", NEW_PICKED_AT_10),
    Pick("FL-02", "XAUTUSD", "XAUTUSD", "Williams Alligator: the 5-minute candle clear of all three lines and "
         "engulfing, with the 1-hour EMA 50, 1R",
         38, 3.71, 0.62, 58, "never backtested", NEW_PICKED_AT_10),
    Pick("FZ-02", "XAUTUSD", "XAUTUSD", "Gold London first FVG inversion (15-minute)",
         9, 6.34, 1.55, 56, "loses: -0.18R a trade over 179 trades (t -2.0)", NEW_PICKED_AT_10),
    Pick("CP-22", "XAUUSD", "XAUTUSD", "CISD after a liquidity sweep",
         29, 17.94, 2.32, 55, "never backtested", NEW_PICKED_AT_10),
    Pick("RU-03", "XAUTUSD", "XAUTUSD", "Opposite RSI: RSI through 70/30 with ADX 25 in the EMA 200 trend, 1.5R",
         14, 6.14, 1.68, 64, "earns: +0.044R a trade over 316 trades (t 0.8), not significant", NEW_PICKED_AT_10),
    Pick("TL-04", "XAUTUSD", "XAUTUSD", "EMA 200 + RSI 50 + engulfing, stop two candles, 2R",
         54, 6.19, 0.67, 48, "loses: -0.035R a trade over 1,304 trades (t -1.0)", NEW_PICKED_AT_10),
    Pick("CP-27", "XAUUSD", "XAUTUSD", "Unicorn model",
         18, 8.85, 1.55, 44, "never backtested", NEW_PICKED_AT_10),
    Pick("DT-03", "XAUTUSD", "XAUTUSD", "Stochastic oversold, RSI 50, MACD cross, 1.5R (30-minute)",
         11, 4.85, 1.25, 64, "loses: -0.023R a trade over 347 trades (t -0.4)", NEW_PICKED_AT_10),
    Pick("RU-06", "XAUTUSD", "XAUTUSD", "Zero-lag MACD cross below/above zero in the 200 EMA trend, pullback stop, "
         "1.5R",
         19, 6.35, 1.21, 58, "never backtested", NEW_PICKED_AT_10),
    Pick("DT-01", "XAUTUSD", "XAUTUSD", "MACD cross in the EMA 100 trend, swing stop, 1.5R (1-hour)",
         8, 4.36, 1.19, 62, "earns: +0.12R a trade over 223 trades (t 1.4), not significant", NEW_PICKED_AT_10),
    Pick("CP-24", "XAUUSD", "XAUTUSD", "SMT divergence",
         30, 3.38, 0.44, 37, "never backtested", NEW_PICKED_AT_10),
    Pick("RU-04", "XAUTUSD", "XAUTUSD", "Williams fractal breakout in the 200 MA trend, 1.5R",
         22, 7.09, 1.53, 59, "earns: +0.039R a trade over 832 trades (t 1.1), not significant", NEW_PICKED_AT_10),
    Pick("MH-01", "XAUTUSD", "XAUTUSD", "Gold 8 PM New York hourly candle: reversal or continuation",
         15, 6.8, 1.15, 53, "earns: +0.087R a trade over 451 trades (t 1.3), not significant", NEW_PICKED_AT_10),
    Pick("TS-04", "XAUTUSD", "XAUTUSD", "Gold: previous-day wick zones, 15-minute sweep and close-through",
         23, 5.14, 0.7, 43, "loses: -0.10R a trade over 580 trades (t -1.9)", NEW_PICKED_AT_10),
    Pick("TF-01", "XAUTUSD", "XAUTUSD", "Fibonacci confluence continuation, -0.272 target (15-minute)",
         58, 4.81, 0.33, 31, "loses: -0.21R a trade over 1,374 trades (t -4.7)", NEW_PICKED_AT_10),
    Pick("DT-02", "XAUTUSD", "XAUTUSD", "MACD + Parabolic SAR + EMA 200, stop at the dot, 1:1 (30-minute)",
         29, 2.57, 0.46, 55, "earns: +0.015R a trade over 680 trades (t 0.4), not significant", NEW_PICKED_AT_10),
    Pick("TP-02", "XAUTUSD", "XAUTUSD", "Gold sweep of a tested level + minor trend-line break, EMA 200 side",
         50, -14.22, -1.47, 32, "loses: -0.18R a trade over 1,260 trades (t -5.1)", NEW_PICKED_AT_10),
    # 9 Dec 2026 (night), the owner's ask: two more rows of the Premium Strategies board in this set, on no other book -
    # XS-04 (Trading Journal, the YouTube 50 list) and ARA-01 (Ara Kerbabian, the Version 2 gold list). Records =
    # closed paper trades with qty > 0 at NEW_PICKED_AT_11 (23:45 IST), in R, by the Premium method (re-proven on
    # TNU-02's frozen record: 6, +4.29, 2.96, 83%). XS-04's note is its own five-year backtest on that list's page.
    Pick("XS-04", "XAUTUSD", "XAUTUSD", "Gold 1-minute EMA 50/100/150 fanned and sloped: pullback through the 50 "
         "testing the 100 (never the 150), buy (sell) the first candle back past the 50; stop just beyond the "
         "pullback, 1.5R",
         8, 3.5, 0.95, 75, "loses: -0.82R a trade over 3,357 trades (t -35.4), costs 0.85R a trade", NEW_PICKED_AT_11),
    Pick("ARA-01", "XAUTUSD", "XAUTUSD", "4-hour premium / discount side, a 15-minute sweep of a major high (low), a "
         "break of structure with an imbalance; a limit at the 71% retracement, stop at the leg's high (low), target "
         "its low (high)",
         5, 5.26, 1.34, 60, "never backtested", NEW_PICKED_AT_11),
)
PREMIUM_GOLD_SET01_NOTES = (
    "Real money on gold strategies you picked from 5 Dec 2026 on from the Premium Strategies board, as a group of their "
    "own, all on Delta's XAUTUSD. For those the gold desk has too, their real trades there are shown on this tab as well, "
    "read only.",
    "A separate book with its own switches, trades and results. Since 5 Dec a signal opens one real trade only, on the "
    "first live book that has its strategy ON, the gold desk before this one: to trade a strategy here, switch it off "
    "there.",
    "Size: each strategy's own lots, 1 until changed in this book's table (one lot is 0.001 XAUT); every trade is "
    "capped at $2,500 of notional and at the product's most lots a trade.",
    "EVERY signal becomes a real position, as on the gold desk: an open paper trade of its strategies is copied "
    "however late this book sees it, with the paper's own stop (a stop more than 7% away is pulled in to 7%) and its target, "
    "both handled as on the gold desk. A copy waits while the price is not inside its stop and target with room, "
    "while the paper desk is silent, while Delta gives no quote, or while the wallet has too little free margin. No "
    "daily loss stop.",
    "This book starts OFF: its own switch, on this tab, turns it on (one confirmation). The gold desk's switch does "
    "not move it, nor this one the gold desk.",
    "Delta shows all of the account's XAUTUSD trades - the gold desk's, the Premium Gold book's and this book's - as "
    "one position; each book checks the account against the sum of all, and each trade closes only its own contracts."
    " The books share 80 stops resting on Delta (the nearest the price); this server watches the others and every "
    "target, and one safety stop on Delta covers the whole gold position. Should Delta's 100 open orders on XAUTUSD "
    "be full, a new signal is skipped and recorded as \"Delta's 100-order limit full\", and the book stays on.",
    "Fees and funding are Delta's own, read from its fills. Profit and loss are in US dollars.",
)


# 8 Dec 2026: the two desks on Delta sub-accounts of their own (see the module docstring), empty at first ("Empty, I'll
# send lists"). The lists came that night (9 Dec, about 00:00 IST): screenshots of the owner's rows on the gold desk and
# on the bitcoin desk, "add this ... for the Premium Gold Desk tab" and "... for the Premium crypto Desk tab, this
# strategies should trade with the real money". Each is that desk's own pick, unchanged - its paper book and source, name,
# backtest note and record at its pick there, with that pick's time (a strategy's data the same in every set that lists
# it, 6 Dec) - in the owner's order.
SUB_PICKED_AT = "2026-12-08T23:30:00+05:30"


def _picks_of(picks: tuple[Pick, ...], at: str, books: tuple[tuple[str, str], ...]) -> tuple[Pick, ...]:
    """Another desk's picks of these (account, market) books, as they are there; one without a pick time of its own gets
    that desk's (`at`): the time of its record."""
    by = {(p.acct, p.mkt): p for p in picks}
    return tuple(Pick(**{**asdict(by[b]), "picked_at": by[b].picked_at or at}) for b in books)


PREMIUM_CRYPTO_DESK_PICKS: tuple[Pick, ...] = _picks_of(CRYPTO_PICKS, CRYPTO_PICKED_AT, tuple(
    (a, "BTCUSD") for a in ("DT-01", "TL-03", "DT-05", "SB-04", "PT-04", "TH-04")))
PREMIUM_GOLD_DESK_PICKS: tuple[Pick, ...] = _picks_of(GOLD_PICKS, PICKED_AT, (
    ("SF0451", "XAUTUSD"), ("RU-02", "XAUTUSD"), ("SF0419", "XAUTUSD"), ("CP-27", "XAUUSD"), ("RU-06", "XAUTUSD"),
    ("CP-22", "XAUUSD"), ("SF0352", "XAUTUSD"), ("SF0228", "XAUTUSD"), ("SF0466", "XAUTUSD"), ("YT-18", "XAUUSD"),
    ("DT-01", "XAUTUSD"))) + _picks_of(PREMIUM_GOLD_SET01_PICKS, NEW_PICKED_AT_10, (
    # 9 Dec 2026, night: the owner's TNU-02, "like existing strategies in the desk" - the gold Set 01's own pick (the
    # only gold book it is on), unchanged
    ("TNU-02", "XAUTUSD"),))
_SUB_NOTES = (
    "Its own switch (it starts OFF), lots, trades, results and account check. The other desks' switches never move it, "
    "nor its switch theirs.",
    "A strategy listed here and on a desk of the other account trades in both (two accounts), at each desk's own lots: "
    "one real trade a signal, the shared lot size and the shared trade history apply only among desks on one Delta "
    "account.",
    "Fees and funding are Delta's own, read from its fills. Profit and loss are in US dollars.",
)
PREMIUM_CRYPTO_DESK_NOTES = (
    "Real money on its own Delta Exchange India sub-account (the crypto sub-account; its API keys in their own file on "
    "the server): nothing this desk does reaches the account the bitcoin desk, the gold desk and their books trade, "
    "and nothing they do reaches this one.",
    "Its strategies: the bitcoin ones you sent on 9 Dec 2026 from your rows on the bitcoin desk, each as it was there (the "
    "same paper book, record at its pick and backtest note), and those you added since.",
    "EVERY signal becomes a real position, as on the bitcoin desk: an open paper trade of its strategies is copied however late "
    "this desk sees it and however far the price has moved, with the paper's own stop and target on Delta (a stop more "
    "than 7% away is pulled in to 7%). A copy waits while the price is not inside its stop and target with room, while "
    "the paper desk is silent, while Delta gives no quote, or while the wallet has too little free margin. No daily "
    "loss stop.",
    "Size: each strategy's own lots on this desk, 1 until changed in its table (one bitcoin contract is 0.001 BTC); the "
    "bitcoin desk's lots do not carry over (lots are per Delta account). 10x leverage; every trade is capped at $2,500 "
    "of notional and at the product's most lots a trade.",
    *_SUB_NOTES,
)
PREMIUM_GOLD_DESK_NOTES = (
    "Real money on its own Delta Exchange India sub-account (the gold sub-account; its API keys in their own file on "
    "the server): nothing this desk does reaches the account the gold desk, the bitcoin desk and their books trade, "
    "and nothing they do reaches this one.",
    "Its strategies: the gold ones you sent on 9 Dec 2026, each as it was on the desk it came from (the same paper book or "
    "Strategy Factory position, record at its pick and backtest note), and those you added since; all on Delta's XAUTUSD. "
    "The Factory ones are graded only by the Factory's own backtest, whose replay reads future 4-hour bars.",
    "EVERY signal becomes a real position, as on the gold desk: an open paper trade (or Factory position) of its "
    "strategies is copied however late this desk sees it, with its own stop (a stop more than 7% away is pulled in to 7%) and its "
    "target: on XAUTUSD the 80 stops nearest the price rest on Delta, this server watches the others and every target, "
    "and one safety stop covers the account's gold position. A copy waits while the price is not inside its stop and "
    "target with room, while the paper desk is silent, while Delta gives no quote, or while the wallet has too little "
    "free margin. No daily loss stop.",
    "Size: each strategy's own lots on this desk, 1 until changed in its table (one lot is 0.001 XAUT); the gold desk's "
    "lots do not carry over (lots are per Delta account). 10x leverage; every trade is capped at $2,500 of notional and "
    "at the product's most lots a trade.",
    "The gold sub-account must be an isolated (or cross) margin account: a portfolio-margin account cannot trade gold.",
    *_SUB_NOTES,
)


@dataclass(frozen=True)
class Desk:
    key: str
    title: str
    picks: tuple[Pick, ...]
    state_coll: str
    trades_coll: str
    risk_usd: float
    daily_stop_usd: float
    picked_at: str
    notes: tuple[str, ...]
    max_lag_s: int = MAX_LAG_S      # a paper entry seen later than this after its entry time is skipped
    follow_all: bool = False        # True: every open paper trade is copied, however late or far (lag/drift unused)
    cid_salt: str = ""              # hashed into its client order ids: a desk copying another's paper trades needs one
    history_from: str | None = None  # a second book: the desk whose real trades of its strategies its page shows (28 Nov)
    account: str = ""               # the Delta account it trades (8 Dec 2026): "" the original one, else one of ACCOUNTS
    coins: tuple[str, ...] = ()     # products beside its picks' (1 Jan 2027: the Telegram crypto desk's signals' coins)

    @property
    def pick(self) -> dict:
        return {(p.acct, p.mkt): p for p in self.picks}

    @property
    def products(self) -> list[str]:
        return sorted({p.product for p in self.picks} | set(self.coins))


DESKS: dict[str, Desk] = {
    "gold": Desk("gold", "Real money · Delta gold", GOLD_PICKS, "live_delta_state", "live_delta_trades", RISK_USD,
                 DAILY_STOP_USD, PICKED_AT, GOLD_NOTES, GOLD_MAX_LAG_S, follow_all=True),
    "crypto": Desk("crypto", "Delta Exchange Live Trading", CRYPTO_PICKS, "live_crypto_state", "live_crypto_trades",
                   CRYPTO_RISK_USD, CRYPTO_DAILY_STOP_USD, CRYPTO_PICKED_AT, CRYPTO_NOTES, CRYPTO_MAX_LAG_S,
                   follow_all=True),
    # 24 Nov 2026: a second gold book beside the gold desk, on the same product (see the module docstring)
    "premium_gold": Desk("premium_gold", "Premium Gold Strategies", PREMIUM_GOLD_PICKS, "live_pgold_state",
                         "live_pgold_trades", RISK_USD, DAILY_STOP_USD, NEW_PICKED_AT_6, PREMIUM_GOLD_NOTES,
                         GOLD_MAX_LAG_S, follow_all=True, cid_salt="pgold|"),
    "premium_btc": Desk("premium_btc", "Premium 7 Strategies", PREMIUM_BTC_PICKS,
                        "live_pbtc_state", "live_pbtc_trades", CRYPTO_RISK_USD,
                        CRYPTO_DAILY_STOP_USD, "2026-11-28T19:38:00+05:30",
                        ("A separate bitcoin book with its own switches, notes, trades and results; it starts OFF. "
                         "Since 5 Dec a signal opens one real trade only, on the first live book that has its strategy "
                         "ON, the bitcoin desk before this one: to trade a strategy here, switch it off there.",),
                        CRYPTO_MAX_LAG_S, follow_all=True, cid_salt="pbtc|", history_from="crypto"),
    # 5 Dec 2026: the bitcoin desk's third tab, the owner's "Premium Strategies Set 01" (two bitcoin and two ether
    # books); LAST, so every other desk's loop order and each product's safety-stop owner (_owner) stay as they were
    "premium_set01": Desk("premium_set01", "Premium Strategies Set 01", PREMIUM_SET01_PICKS, "live_pset01_state",
                          "live_pset01_trades", CRYPTO_RISK_USD, CRYPTO_DAILY_STOP_USD, NEW_PICKED_AT_9,
                          PREMIUM_SET01_NOTES, CRYPTO_MAX_LAG_S, follow_all=True, cid_salt="pset01|"),
    # 5 Dec 2026 (night): the gold desk's third tab, its own "Premium Strategies Set 01" - twenty Premium gold books,
    # nineteen of them the gold desk's too (history_from shows their real trades there); LAST, so every other desk's
    # loop order and XAUTUSD's safety-stop owner (_owner: the gold desk) stay as they were
    "premium_gold_set01": Desk("premium_gold_set01", "Premium Strategies Set 01", PREMIUM_GOLD_SET01_PICKS,
                               "live_pgset01_state", "live_pgset01_trades", RISK_USD, DAILY_STOP_USD,
                               NEW_PICKED_AT_10, PREMIUM_GOLD_SET01_NOTES, GOLD_MAX_LAG_S, follow_all=True,
                               cid_salt="pgset01|", history_from="gold"),
    # 8 Dec 2026: two desks on Delta sub-accounts of their own (ACCOUNTS; see the module docstring), LAST: every other
    # desk's loop order, order ids and each product's safety-stop owner stay as they were. Their strategies: the owner's
    # lists of 9 Dec (PREMIUM_CRYPTO_DESK_PICKS, PREMIUM_GOLD_DESK_PICKS).
    "premium_crypto_desk": Desk("premium_crypto_desk", "Premium Crypto Desk", PREMIUM_CRYPTO_DESK_PICKS,
                                "live_pcdesk_state", "live_pcdesk_trades", CRYPTO_RISK_USD, CRYPTO_DAILY_STOP_USD,
                                SUB_PICKED_AT, PREMIUM_CRYPTO_DESK_NOTES, CRYPTO_MAX_LAG_S, follow_all=True,
                                cid_salt="pcdesk|", account="crypto_sub"),
    "premium_gold_desk": Desk("premium_gold_desk", "Premium Gold Desk", PREMIUM_GOLD_DESK_PICKS, "live_pgdesk_state",
                              "live_pgdesk_trades", RISK_USD, DAILY_STOP_USD, SUB_PICKED_AT, PREMIUM_GOLD_DESK_NOTES,
                              GOLD_MAX_LAG_S, follow_all=True, cid_salt="pgdesk|", account="gold_sub"),
    # 1 Jan 2027: Delta Live Telegram Trading (see the module docstring and telegram_delta.py), LAST on each sub-account, so
    # its safety stop's owner stays the Premium desk. Their channels are added from the Telegram Signals page.
    TG.CRYPTO: Desk(TG.CRYPTO, "Telegram Crypto Desk", (), "live_tgcrypto_state", "live_tgcrypto_trades", CRYPTO_RISK_USD,
                    CRYPTO_DAILY_STOP_USD, TG_PICKED_AT, TG.NOTES[TG.CRYPTO], TG.LATE_S, follow_all=True,
                    cid_salt="tgcrypto|", account="crypto_sub", coins=("BTCUSD",)),
    TG.GOLD: Desk(TG.GOLD, "Telegram Gold Desk", (), "live_tggold_state", "live_tggold_trades", RISK_USD, DAILY_STOP_USD,
                  TG_PICKED_AT, TG.NOTES[TG.GOLD], TG.LATE_S, follow_all=True, cid_salt="tggold|", account="gold_sub",
                  coins=("XAUTUSD",)),
}
if set(DESKS["gold"].products) & set(DESKS["crypto"].products):
    raise RuntimeError("two desks may never trade the same product")
_DESK_LIST = list(DESKS.values())
for _i, _a in enumerate(_DESK_LIST):                # desks sharing a product (24 Nov) must never share order ids
    for _b in _DESK_LIST[_i + 1:]:
        if set(_a.products) & set(_b.products) and _a.cid_salt == _b.cid_salt:
            raise RuntimeError(f"the {_a.key} and {_b.key} desks share a product, so they need different cid_salt")
for _k, _desk in DESKS.items():
    if len(_desk.pick) != len(_desk.picks):
        raise RuntimeError(f"the {_k} desk names one book twice")
    if any(p.src in (GOLD_H1, GOLD_SF) and not p.template for p in _desk.picks):
        raise RuntimeError(f"the {_k} desk has an H1 or Factory pick without its template")
    if any("." in f"{p.acct}|{p.mkt}" or f"{p.acct}|{p.mkt}".startswith("$") for p in _desk.picks):
        raise RuntimeError(f"the {_k} desk has a pick whose key cannot be a stored field name (pick_cfg)")
    if _desk.account and _desk.account not in ACCOUNTS:      # 8 Dec 2026
        raise RuntimeError(f"the {_k} desk names an unknown Delta account {_desk.account!r}")
_COLLS = [c for _desk in DESKS.values() for c in (_desk.state_coll, _desk.trades_coll)]
if len(set(_COLLS)) != len(_COLLS):
    raise RuntimeError("two desks share a state or trades collection")
# The desk the current task works for. The loop and every API call set it (_use); the default is the gold desk, so
# a caller that names no desk gets the original one.
_CUR: contextvars.ContextVar[str] = contextvars.ContextVar("premium_live_desk", default="gold")


def _d() -> Desk:
    return DESKS[_CUR.get()]


@contextlib.contextmanager
def _use(key: str):
    if key not in DESKS:
        raise KeyError(key)
    tok = _CUR.set(key)
    try:
        yield DESKS[key]
    finally:
        _CUR.reset(tok)


# ── the Delta account of the current desk (8 Dec 2026; see the module docstring) ─────────────────────────────────────
def _acc() -> str:
    """The current desk's Delta account: "" the original one."""
    return _d().account


def _peers() -> list[Desk]:
    """The desks on the current desk's Delta account, in DESKS order: every check of an account (its netted positions,
    its orders, its safety stop, one real trade a signal, the shared lot sizes and trade history) counts these and no
    other. On the original account, the six desks it always had."""
    a = _acc()
    return [d for d in DESKS.values() if d.account == a]


def _ak(key: str) -> str:
    """A cache key of the current desk's account: the key itself on the original account (every cache exactly as
    before), else prefixed with the sub-account."""
    a = _acc()
    return f"{a}:{key}" if a else key


def _lead(acct: str) -> str:
    """The first desk on an account: its account-level work (the safety stops, the books) runs in that desk's name."""
    return next(k for k, d in DESKS.items() if d.account == acct)


def _accounts() -> list[str]:
    """Every account a desk trades: the original one first, then the others in DESKS order."""
    out: list[str] = []
    for d in DESKS.values():
        if d.account not in out:
            out.append(d.account)
    return out


def _keys_ok() -> bool:
    """Are the current desk's account's Delta keys set on this server? (The original account's read as before.)"""
    a = _acc()
    return DR.configured() if not a else DR.configured(ACCOUNTS[a]["secrets"])


def _sc(db):
    """This desk's state collection."""
    return getattr(db, _d().state_coll)


def _tc(db):
    """This desk's trade records."""
    return getattr(db, _d().trades_coll)


OPEN_STATUSES = ("entering", "open", "closing")
MODULE = "delta_live"          # its key in Main Control (module_registry)


async def open_count() -> int:
    """Trades still open on either desk: Main Control's probe for STOPPING (manage them) versus PAUSED (skip the loop).

    Raises when the database cannot answer, which Main Control reads as "may still hold something" and keeps managing."""
    db = _db()
    if db is None:
        return 0
    n = 0
    for desk in DESKS.values():
        n += int(await getattr(db, desk.trades_coll).count_documents({"status": {"$in": list(OPEN_STATUSES)}}))
    return n

# -- small helpers -------------------------------------------------------------------------------------


def _now() -> float:
    return time.time()


def _day(t: float | None = None) -> str:
    return datetime.fromtimestamp(t if t is not None else _now(), IST).date().isoformat()


def _db():
    """The box's local MongoDB that holds the paper desk (premium_paper._database); None when not configured."""
    from app.api.routes.premium_paper import _database
    return _database()


def _cid(trade_id: str, suffix: str = "") -> str:
    """A client order id Delta keeps beside its own: the paper trade's id, hashed (Delta allows 32 characters). A desk
    that copies the same paper trades as another (the Premium Gold book, 24 Nov) salts the hash, so the two books'
    orders never share an id; the two original desks have no salt, their ids exactly as before."""
    return ("p5" + hashlib.sha1((_d().cid_salt + trade_id).encode()).hexdigest())[:30 - len(suffix)] + suffix


def _side(side: int) -> str:
    return "buy" if side > 0 else "sell"


def _fee(notional: float, rate: float) -> float:
    return abs(notional) * rate * (1 + GST)


def _sizing(st: dict) -> str:
    """"min" (one contract a trade, the smallest order: the default from 15 Nov) or "risk" (sized to the owner's dollar
    risk). A dollar risk chosen before the one-contract choice existed (risk_set_at, no sizing) counts as "risk"."""
    s = st.get("sizing")
    if s in ("min", "risk"):
        return s
    return "risk" if st.get("risk_set_at") else SIZING_DEFAULT


def _risk(st: dict) -> float:
    """The most a new trade of this desk may lose at its stop: the owner's choice on the page (RISK_MIN_USD up to the
    desk's own risk), or the desk's own risk until one is chosen."""
    try:
        r = float(st.get("risk_usd"))
    except (TypeError, ValueError):
        return _d().risk_usd
    return min(max(r, RISK_MIN_USD), _d().risk_usd) if math.isfinite(r) else _d().risk_usd


def _trade_risk(t: dict) -> float:
    """The risk a trade was sized for, for its R (records from before 15 Nov were all sized at the desk's own)."""
    try:
        r = float((t.get("plan") or {}).get("risk_set_usd") or 0)
    except (TypeError, ValueError):
        r = 0.0
    return r if r > 0 else _d().risk_usd


def _pkey(p: Pick) -> str:
    """A strategy's key in the desk's state and on the page: "acct|mkt" (a pick is an account and its market)."""
    return f"{p.acct}|{p.mkt}"


def _lots_max(product: str) -> int:
    return int(LOTS_MAX.get(product, LOTS_DEFAULT))


def _cfg(st: dict, p: Pick) -> dict:
    """A strategy's own size and switch (23 Nov 2026): {"contracts", "on", "at"}; the defaults (one contract, ON) until
    the owner changes them. A stored size outside 1..LOTS_MAX (a cap lowered later) is read inside it."""
    c = (st.get("pick_cfg") or {}).get(_pkey(p)) or {}
    try:
        n = int(c.get("contracts", LOTS_DEFAULT))
    except (TypeError, ValueError):
        n = LOTS_DEFAULT
    return {"contracts": min(max(n, 1), _lots_max(p.product)), "on": c.get("on") is not False, "at": c.get("at")}


async def _state(db) -> dict:
    st = await _sc(db).find_one({"_id": "state"})
    if st is None:
        st = {"_id": "state", "mode": "off", "since": _now(), "errors_in_row": 0, "pin_fails": [], "products": {},
              "created_at": _now()}
        await _sc(db).update_one({"_id": "state"}, {"$setOnInsert": {k: v for k, v in st.items() if k != "_id"}},
                                             upsert=True)
        st = await _sc(db).find_one({"_id": "state"}) or st
    return st


async def _set_state(db, **fields) -> None:
    await _sc(db).update_one({"_id": "state"}, {"$set": {**fields, "updated_at": _now()}}, upsert=True)


async def _set_trade(db, tid: str, **fields) -> None:
    await _tc(db).update_one({"_id": tid}, {"$set": {**fields, "updated_at": _now()}})


async def _venue_ok(db, st: dict) -> None:
    """Delta answered: the count of venue errors IN A ROW starts again. (Before 15 Nov only an entry or arming reset it,
    so scattered timeouts added up until a desk switched itself off.)"""
    if st.get("errors_in_row"):
        st["errors_in_row"] = 0
        await _set_state(db, errors_in_row=0)


async def _venue_error(db, st: dict, what: str) -> None:
    n = int(st.get("errors_in_row") or 0) + 1
    st["errors_in_row"] = n
    fields = {"errors_in_row": n, "last_error": what, "last_error_at": _now()}
    if n >= ERRORS_TO_STOP and st.get("mode") == "live" and not STAYS_ON:
        fields.update(mode="off", switched_off=f"{n} venue errors in a row: {what}")
        st["mode"] = "off"
    await _set_state(db, **fields)
    logger.warning("[premium live %s] %s", _d().key, what)


async def _switch_off(db, st: dict, why: str) -> None:
    """What used to switch the desk off. Under STAYS_ON (the owner, 1 Dec 2026) it is a warning on the page only: the
    desk keeps its mode, and the caller's own protective action (closing the trade at once) still runs."""
    if STAYS_ON:
        await _set_state(db, last_error=f"(the desk stays on) {why}", last_error_at=_now())
        logger.error("[premium live %s] would have switched off, stays on: %s", _d().key, why)
        return
    st["mode"] = "off"
    await _set_state(db, mode="off", switched_off=why, last_error=why, last_error_at=_now())
    logger.error("[premium live %s] switched off: %s", _d().key, why)


_FULL: dict[str, float] = {}       # product -> when Delta last refused an order there for its 100-order limit
_TQ: dict[str, dict] = {}          # product -> its last quote for the target check (TARGET_QUOTE_TTL_S)
_CONVERTED: dict[str, int] = {}    # desk -> targets handed to this server this pass (CONVERT_PER_PASS)


def _cap_refusal(exc: BaseException) -> bool:
    """Delta's refusal once the account holds 100 open orders on the product (seen 24-25 Nov 2026)."""
    return "max_orders_count_exceeded" in str(exc)


def _venue_full(sym: str) -> bool:
    """Has Delta refused an order on this product for its 100-order limit since a trade on it last closed, within
    VENUE_FULL_RETRY_S? Its new signals are then skipped without being sent (25 Nov 2026)."""
    at = _FULL.get(_ak(sym))
    if at is not None and _now() - at > VENUE_FULL_RETRY_S:
        _FULL.pop(_ak(sym), None)
        at = None
    return at is not None


async def _products(db, st: dict, extra: set | None = None) -> dict[str, Product]:
    """The desk's products' specs from Delta (plus any product a still-open trade holds), cached in the state; never a
    default (sizes differ a thousandfold)."""
    cached = st.get("products") or {}
    out: dict[str, Product] = {}
    for sym in sorted(set(_d().products) | set(extra or ())):
        c = cached.get(sym)
        if c and _now() - float(c.get("at") or 0) < 6 * 3600:
            out[sym] = Product(int(c["id"]), sym, float(c["contract_value"]), float(c["tick"]),
                               float(c["maintenance_pct"]), float(c["taker_rate"]))
            continue
        p = await D.product(sym)
        out[sym] = p
        cached[sym] = {**asdict(p), "at": _now(), "leverage": (c or {}).get("leverage")}
    st["products"] = cached
    await _set_state(db, products=cached)
    return out


async def _desk_age(db) -> float:
    """Seconds since the paper desk last wrote its status (it does after every cycle)."""
    s = await db.premium_meta.find_one({"_id": "status"}, {"segments_at": 1})
    try:
        at = datetime.fromisoformat(str((s or {}).get("segments_at")))
        return _now() - (at if at.tzinfo else at.replace(tzinfo=timezone.utc)).timestamp()
    except (TypeError, ValueError):
        return float("inf")


async def _paper(db, since: float, ids: list[str]) -> dict[str, dict]:
    """The desk's picks' sized paper trades that entered since `since`, plus any an open real trade points at (kept
    even when its book is no longer a pick, so a trade from before a re-pick is still managed to its close). A desk that
    follows every paper trade (follow_all) also reads every one still open, however long ago it entered."""
    want = set(ids)
    accts = sorted({p.acct for p in _d().picks if p.src == PREMIUM})
    ors: list[dict] = [{"acct": {"$in": accts}, "entry_t": {"$gte": int(since) - _d().max_lag_s}},
                       {"_id": {"$in": [i for i in ids if not (i.startswith(H1_ID) or i.startswith(SF_ID))]}}]
    if _d().follow_all:
        ors.append({"acct": {"$in": accts}, "open": True})
    q = {"qty": {"$gt": 0}, "$or": ors}
    out = {}
    async for t in db.premium_trades.find(q):
        if t["_id"] in want or (t.get("acct"), t.get("mkt")) in _d().pick:
            out[t["_id"]] = t
    return out


# -- the second source: the Gold Desk's H1 positions (18 Nov 2026) --------------------------------------


def _h1_coll():
    """The Gold Desk's positions, in the app's main database (a function, so a test can swap it)."""
    from app.core.db import gold_positions_collection
    return gold_positions_collection


def _h1_state_coll():
    from app.core.db import gold_state_collection
    return gold_state_collection


def _ts(v) -> float | None:
    """A stored time as epoch seconds; a naive datetime is UTC (how the database hands it back)."""
    if v is None:
        return None
    if isinstance(v, datetime):
        return (v if v.tzinfo else v.replace(tzinfo=timezone.utc)).timestamp()
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _h1_picks() -> dict[str, Pick]:
    """This desk's H1 picks by the Gold Desk template they copy."""
    return {p.template: p for p in _d().picks if p.src == GOLD_H1 and p.template}


def is_h1(trade_id: str) -> bool:
    return str(trade_id).startswith(H1_ID)


def _h1_as_paper(pos: dict, pick: Pick | None) -> dict:
    """A Gold Desk H1 position in the shape of a paper trade: what _enter and the managers read."""
    status = str(pos.get("status") or "").upper()
    void = bool(pos.get("void")) or status == "VOID"
    side = str(pos.get("side") or "").upper()
    reason = "void" if void else pos.get("exit_reason")
    return {"_id": H1_ID + str(pos["position_id"]), "src": GOLD_H1,
            "acct": pick.acct if pick else f"H1-{pos.get('strategy_template')}", "mkt": pick.mkt if pick else "XAUTUSD",
            "side": 1 if side in ("BUY", "LONG", "1") else -1,
            "entry": float(pos.get("entry_price") or 0.0), "stop": float(pos.get("stoploss") or 0.0),
            "target": float(pos["target"]) if pos.get("target") else None,
            "entry_t": _ts(pos.get("opened_at")) or 0.0, "open": status == "OPEN" and not void,
            "exit": float(pos["exit_price"]) if pos.get("exit_price") is not None else None,
            # the Gold Desk says "stoploss"; the paper desk's word (which shadow mode reads) is "stop"
            "reason": "stop" if reason == "stoploss" else reason,
            "setup": pos.get("strategy_template"), "qty": float(pos.get("qty") or 0.0)}


async def _paper_h1(since: float, ids: list[str]) -> dict[str, dict]:
    """The desk's H1 picks' positions opened since `since`, plus any an open real trade points at. Raises when the
    Gold Desk cannot be read: the caller then leaves the H1 trades waiting (never closed for a failed read)."""
    picks = _h1_picks()
    held = [i[len(H1_ID):] for i in ids if is_h1(i)]
    if not picks and not held:
        return {}
    ors: list[dict] = []
    if picks:
        ors.append({"strategy_template": {"$in": sorted(picks)},
                    "opened_at": {"$gte": datetime.fromtimestamp(int(since) - _d().max_lag_s, timezone.utc)}})
        if _d().follow_all:                        # every open position of the picks, however old (19 Nov)
            ors.append({"strategy_template": {"$in": sorted(picks)}, "status": "OPEN"})
    if held:
        ors.append({"position_id": {"$in": held}})
    out = {}
    async for pos in _h1_coll().find({"venue": "delta", "h1": True, "symbol": "XAUTUSD", "$or": ors}):
        t = _h1_as_paper(pos, picks.get(pos.get("strategy_template")))
        out[t["_id"]] = t
    return out


async def _h1_age() -> float:
    """Seconds since the Gold Desk's Delta venue last ran its cycle (gold_desk_state "delta" last_run_at)."""
    s = await _h1_state_coll().find_one({"_id": "delta"}, {"last_run_at": 1})
    at = _ts((s or {}).get("last_run_at"))
    return _now() - at if at else float("inf")


# -- the third source: the Gold Desk's Strategy Factory tab (19 Nov 2026) -----------------------------------

SF_DESK = "gold"                               # the Factory tab whose positions the gold desk copies
_SF_FIELDS = {"position_id": 1, "strategy_id": 1, "strategy_name": 1, "signal_side": 1, "side": 1, "entry_px": 1,
              "under_entry": 1, "stop": 1, "target": 1, "opened_at": 1, "status": 1, "exit_px": 1, "exit_reason": 1,
              "pattern": 1, "capital_deployed": 1, "closed_at": 1, "under_ltp": 1, "realized_pnl": 1, "signal_bar_ts": 1}


def _sf_coll():
    """The Factory tabs' positions, in the Factory's own store (a function, so a test can swap it)."""
    from app.services.factory_desks import POSITIONS
    return POSITIONS


def _sf_state_coll():
    from app.services.factory_desks import STATE
    return STATE


def _sf_picks() -> dict[str, Pick]:
    """This desk's Factory picks by strategy_id."""
    return {p.template: p for p in _d().picks if p.src == GOLD_SF and p.template}


def is_sf(trade_id: str) -> bool:
    return str(trade_id).startswith(SF_ID)


def _sf_as_paper(pos: dict, pick: Pick | None) -> dict:
    """A Factory tab position in the shape of a paper trade. Its stop and target are levels of XAUTUSD itself (the tab
    trades the perpetual both sides at 1x); qty = its sleeve in ounces, for its R."""
    status = str(pos.get("status") or "").upper()
    side = str(pos.get("signal_side") or pos.get("side") or "").upper()
    entry = float(pos.get("entry_px") or pos.get("under_entry") or 0.0)
    reason = pos.get("exit_reason")
    return {"_id": SF_ID + str(pos["position_id"]), "src": GOLD_SF,
            "acct": pick.acct if pick else str(pos.get("strategy_id")), "mkt": pick.mkt if pick else "XAUTUSD",
            "side": 1 if side == "BUY" else -1, "entry": entry, "stop": float(pos.get("stop") or 0.0),
            "target": float(pos["target"]) if pos.get("target") else None,
            "entry_t": _ts(pos.get("opened_at")) or 0.0, "open": status == "OPEN",
            "exit": float(pos["exit_px"]) if pos.get("exit_px") is not None else None,
            "reason": "stop" if reason == "stoploss" else reason,
            "setup": pos.get("pattern") or pos.get("strategy_name"),
            "bar_t": _ts(pos.get("signal_bar_ts")),     # its signal candle: how the fast lane knows it (30 Dec 2026)
            "qty": float(pos.get("capital_deployed") or 0.0) / entry if entry else 0.0}


async def _paper_sf(since: float, ids: list[str]) -> dict[str, dict]:
    """The desk's Factory picks' positions opened since `since` (every open one on a follow_all desk), plus any an open
    real trade points at. Raises when the Factory's store cannot be read: the caller then leaves those trades waiting."""
    picks = _sf_picks()
    held = [i[len(SF_ID):] for i in ids if is_sf(i)]
    if not picks and not held:
        return {}
    ors: list[dict] = []
    if picks:
        ors.append({"strategy_id": {"$in": sorted(picks)},
                    "opened_at": {"$gte": datetime.fromtimestamp(int(since) - _d().max_lag_s, timezone.utc)}})
        if _d().follow_all:
            ors.append({"strategy_id": {"$in": sorted(picks)}, "status": "OPEN"})
    if held:
        ors.append({"position_id": {"$in": held}})
    out = {}
    async for pos in _sf_coll().find({"desk": SF_DESK, "symbol": "XAUTUSD", "$or": ors}, _SF_FIELDS):
        t = _sf_as_paper(pos, picks.get(pos.get("strategy_id")))
        out[t["_id"]] = t
    return out


async def _sf_age() -> float:
    """Seconds since the Gold Desk's Strategy Factory tab last finished a cycle (factory_desk_state "cycle:gold" at)."""
    s = await _sf_state_coll().find_one({"_id": f"cycle:{SF_DESK}"}, {"at": 1})
    at = _ts((s or {}).get("at"))
    return _now() - at if at else float("inf")


# -- the page's paper view (18 Nov 2026): each strategy's own paper trades beside what this desk did with them ----

PAPER_TTL_S = 30.0             # the paper view is re-read at most this often a desk (the page polls every 15 s)
SIGNALS_N = 60                 # the latest paper trades the page lists, each with this desk's decision on it
_PAPER_CACHE: dict[str, tuple[float, dict]] = {}
_PAPER_FIELDS = {"acct": 1, "mkt": 1, "side": 1, "entry_t": 1, "entry": 1, "stop": 1, "target": 1, "open": 1, "exit": 1,
                 "exit_t": 1, "reason": 1, "r_net": 1, "last": 1, "unit": 1, "qty": 1, "cost_r": 1}
_REAL_FIELDS = {"status": 1, "reason": 1, "close_reason": 1, "pnl_usd": 1, "unrealised_usd": 1, "contracts": 1, "mode": 1}


def _sign(v) -> int:
    try:
        return 1 if int(v or 0) > 0 else -1
    except (TypeError, ValueError):
        return -1


def _r_now(t: dict) -> float | None:
    """An open paper trade's R at its last mark: side x (last - entry) / its risk a unit."""
    try:
        unit = float(t.get("unit") or abs(float(t["entry"]) - float(t["stop"])))
        if not unit or t.get("last") is None:
            return None
        return round(_sign(t.get("side")) * (float(t["last"]) - float(t["entry"])) / unit, 2)
    except (TypeError, ValueError, KeyError):
        return None


async def _paper_rows(db) -> list[dict]:
    """Every sized paper trade of this desk's picks: premium_trades, and the H1 picks' Gold Desk positions read the same
    way (their R = realised P&L over |entry - stop| x quantity; a voided position has none)."""
    rows: list[dict] = []
    prem = sorted({p.acct for p in _d().picks if p.src == PREMIUM})
    if prem:
        async for t in db.premium_trades.find({"acct": {"$in": prem}, "qty": {"$gt": 0}}, _PAPER_FIELDS):
            if (t.get("acct"), t.get("mkt")) in _d().pick:
                rows.append(t)
    picks = _h1_picks()
    if picks:
        async for pos in _h1_coll().find({"venue": "delta", "h1": True, "symbol": "XAUTUSD",
                                          "strategy_template": {"$in": sorted(picks)}}):
            t = _h1_as_paper(pos, picks.get(pos.get("strategy_template")))
            unit = abs(t["entry"] - t["stop"])
            closed = str(pos.get("status") or "").upper() == "CLOSED" and not pos.get("void")
            t.update(exit_t=_ts(pos.get("closed_at")), last=pos.get("ltp"), unit=unit,
                     r_net=float(pos.get("realized_pnl") or 0.0) / (unit * t["qty"]) if closed and unit and t["qty"] else None)
            rows.append(t)
    sfp = _sf_picks()
    if sfp:                                    # the Factory picks' tab positions, read the same way (19 Nov)
        async for pos in _sf_coll().find({"desk": SF_DESK, "symbol": "XAUTUSD", "strategy_id": {"$in": sorted(sfp)}},
                                         _SF_FIELDS):
            t = _sf_as_paper(pos, sfp.get(pos.get("strategy_id")))
            unit = abs(t["entry"] - t["stop"])
            closed = str(pos.get("status") or "").upper() == "CLOSED"
            t.update(exit_t=_ts(pos.get("closed_at")), last=pos.get("under_ltp"), unit=unit,
                     r_net=float(pos.get("realized_pnl") or 0.0) / (unit * t["qty"]) if closed and unit and t["qty"] else None)
            rows.append(t)
    if TG.on(_d().key):                        # the channels' signals, one row each (1 Jan 2027)
        rows += await TG.rows(db)
    return rows


async def _paper_view(db, st: dict) -> dict | None:
    """What the page shows of the paper side: each pick's paper record and open trades now (every sized trade since
    the paper desk started it), and the latest SIGNALS_N paper trades with this desk's decision on each - copied (and
    how it went), skipped and why, or none (the desk was off, or the trade came before it was switched on). Read only;
    cached PAPER_TTL_S a desk; None when the paper side cannot be read (the rest of the page still shows)."""
    hit = _PAPER_CACHE.get(_d().key)
    if hit and _now() - hit[0] < PAPER_TTL_S:
        return hit[1]
    try:
        rows = await _paper_rows(db)
        if st.get("fast_used"):                      # 30 Dec 2026: rows whose signal the fast lane took under its own id
            from app.services import fast_door
            await fast_door.view(db, rows)
        per: dict[str, dict] = {}
        # each closed paper trade (exit time, R, id, cost R, entry, risk a unit), for the rank; not shown
        rs: dict[str, list] = {}
        for t in rows:
            key = f"{t.get('acct')}|{t.get('mkt')}"
            x = per.setdefault(key, {"trades": 0, "wins": 0, "sum_r": 0.0, "open": [], "last_t": None})
            et = float(t.get("entry_t") or 0)
            x["last_t"] = max(x["last_t"] or 0.0, et) or None
            if t.get("open"):
                x["open"].append({"id": t["_id"], "side": _sign(t.get("side")), "entry": t.get("entry"),
                                  "stop": t.get("stop"), "target": t.get("target"), "entry_t": et, "r_now": _r_now(t)})
            elif t.get("r_net") is not None:
                r = float(t["r_net"])
                x["trades"] += 1
                x["wins"] += 1 if r > 0 else 0
                x["sum_r"] += r
                if math.isfinite(r):
                    entry = _fnum(t.get("entry"))
                    unit = _fnum(t.get("unit"))
                    if not unit and entry is not None and _fnum(t.get("stop")) is not None:
                        unit = abs(entry - _fnum(t.get("stop")))
                    rs.setdefault(key, []).append((float(t.get("exit_t") or t.get("entry_t") or 0), r, t["_id"],
                                                   _fnum(t.get("cost_r")), entry, unit))
        for x in per.values():
            x["sum_r"] = round(x["sum_r"], 2)
            x["open"].sort(key=lambda o: -o["entry_t"])
        rows.sort(key=lambda t: -float(t.get("entry_t") or 0))
        latest = rows[:SIGNALS_N]
        tg = await TG.real(db, [t["_id"] for t in latest]) if TG.on(_d().key) else {}
        real = {d["_id"]: d async for d in _tc(db).find({"_id": {"$in": [t["_id"] for t in latest]}}, _REAL_FIELDS)}
        elsewhere = await _held_elsewhere(db, [t["_id"] for t in latest])   # 5 Dec 2026: held on another book
        since, mode = float(st.get("since") or 0), st.get("mode")
        follow, waits = _d().follow_all, _WAITING.get(_d().key, {})
        signals = []
        for t in latest:
            et, d = float(t.get("entry_t") or 0), real.get(t["_id"])
            if t.get("src") == TG.TELEGRAM:
                desk = TG.decision(t, tg, st, waits, _now())
            elif d is not None:
                why = d.get("close_reason") if d.get("status") in ("closed", "closing") else d.get("reason")
                desk = {"status": d.get("status"), "why": why, "pnl_usd": d.get("pnl_usd"), "mode": d.get("mode"),
                        "unrealised_usd": d.get("unrealised_usd"), "contracts": d.get("contracts")}
            elif t["_id"] in elsewhere:
                desk = {"status": "elsewhere", "book": elsewhere[t["_id"]],
                        "why": f"held on {_book_name(elsewhere[t['_id']])}: one real trade a signal across the books "
                               "that list this strategy"}
            elif mode not in ("live", "shadow"):
                desk = {"status": "off", "why": "this desk is off"}
            elif follow and t.get("open") and t["_id"] in waits:
                desk = {"status": "waiting", "why": waits[t["_id"]]["why"]}
            elif follow and t.get("open"):
                desk = {"status": "pending", "why": "being copied"}       # however old: this desk copies every open one
            elif since and et < since:
                desk = {"status": "before", "why": "before this desk was switched on"}
            elif follow:
                desk = {"status": "missed", "why": "closed on paper before this desk copied it"}
            else:
                desk = {"status": "pending", "why": "being decided"}
            closed = not t.get("open") and t.get("r_net") is not None
            signals.append({"id": t["_id"], "acct": t.get("acct"), "mkt": t.get("mkt"), "src": t.get("src", PREMIUM),
                            "side": _sign(t.get("side")), "entry_t": et, "entry": t.get("entry"), "stop": t.get("stop"),
                            "target": t.get("target"), "open": bool(t.get("open")), "exit": t.get("exit"),
                            "exit_t": t.get("exit_t"), "reason": t.get("reason"),
                            "r": round(float(t["r_net"]), 2) if closed else None,
                            "r_now": _r_now(t) if t.get("open") else None, "desk": desk,
                            **({"tg": t["tg"]} if t.get("tg") else {})})
        view = {"per": per, "signals": signals, "at": _now(), "paper_age_s": round(await _desk_age(db), 1), "rs": rs}
        if _h1_picks():
            view["gold_desk_age_s"] = round(await _h1_age(), 1)
        if _sf_picks():
            view["factory_age_s"] = round(await _sf_age(), 1)
    except Exception:  # noqa: BLE001 - the page then shows the desk without its paper side
        logger.warning("[premium live] the paper view could not be read", exc_info=True)
        return None
    _PAPER_CACHE[_d().key] = (_now(), view)
    return view


# -- P&L -----------------------------------------------------------------------------------------------


def _pnl(side: int, entry: float, exit_: float, contracts: int, cv: float, fees: float) -> float:
    return round(side * (exit_ - entry) * contracts * cv - fees, 4)


async def _exit_from_fills(t: dict, product: Product, fallback_price: float | None, fallback_fee: float | None) -> dict:
    """The exit as Delta recorded it: the fills on the product after the entry that are not the entry order's own."""
    try:
        rows = await D.fills(product.id, float(t.get("opened_at") or _now()) - 5)
    except DeltaError:
        rows = []
    entry_id = str((t.get("entry_order") or {}).get("id") or "")
    close_side = "sell" if t["side"] > 0 else "buy"
    ex = [f for f in rows if f["order_id"] != entry_id and str(f.get("side")).lower() == close_side and f["size"] > 0]
    size = sum(f["size"] for f in ex)
    if size >= t["contracts"]:
        take, left, px, fee = [], t["contracts"], 0.0, 0.0
        for f in sorted(ex, key=lambda f: str(f.get("created_at"))):
            n = min(left, f["size"])
            px += f["price"] * n
            fee += f["commission"] * n / f["size"]
            left -= n
            if left <= 0:
                break
        return {"price": px / t["contracts"], "fee": fee, "basis": "fills"}
    if fallback_price:
        return {"price": fallback_price, "fee": fallback_fee if fallback_fee is not None
                else _fee(fallback_price * t["contracts"] * product.contract_value, product.taker_rate), "basis": "order"}
    # nothing read: the stop's limit, the worst the bracket allowed, so the daily stop errs on the safe side
    worst = float((t.get("legs") or {}).get("stop_limit") or t["stop"])
    return {"price": worst, "fee": _fee(worst * t["contracts"] * product.contract_value, product.taker_rate),
            "basis": "estimated (no fills read)"}


async def _record_close(db, t: dict, ex: dict, reason: str, product: Product, extra_pnl: float = 0.0) -> None:
    """`extra_pnl`: what offsetting legs that filled beyond the trade's size made or cost; part of its result."""
    fees = float(t.get("entry_fee") or 0.0) + float(ex["fee"] or 0.0)
    pnl = round(_pnl(t["side"], float(t["fill"]), float(ex["price"]), int(t["contracts"]), product.contract_value, fees)
                + extra_pnl, 4)
    await _set_trade(db, t["_id"], status="closed", exit_price=round(float(ex["price"]), 6 if float(ex["price"]) >= 0.01 else 12),
                     exit_fee=round(float(ex["fee"]), 6),
                     exit_basis=ex["basis"], fees=round(fees, 6), pnl_usd=pnl, r=round(pnl / _trade_risk(t), 3),
                     close_reason=reason, closed_at=_now(), day_closed=_day(), unrealised_usd=0.0,
                     **({"extra_pnl": extra_pnl} if extra_pnl else {}))
    _FULL.pop(_ak(product.symbol), None)        # a trade on the product closed: room on Delta again (25 Nov)


async def _day_pnl(db, mode: str, positions: dict | None) -> float:
    """Today's (IST) closed P&L plus the open trades' marks, in USD, for one mode."""
    total = 0.0
    async for t in _tc(db).find({"mode": mode, "day_closed": _day(), "status": "closed"}, {"pnl_usd": 1}):
        total += float(t.get("pnl_usd") or 0.0)
    async for t in _tc(db).find({"mode": mode, "status": {"$in": ["open", "closing"]}}, {"unrealised_usd": 1}):
        total += float(t.get("unrealised_usd") or 0.0)
    return round(total, 4)


# -- managing what is open -------------------------------------------------------------------------------


async def _manage_bracket(db, st: dict, t: dict, paper: dict | None, positions: dict, products: dict, desk_age: float) -> None:
    """A trade from before 15 Nov: its one bracket covers the whole position, so the position is the trade."""
    product = products[t["product"]]
    pos = positions.get(product.id)
    size = int(pos["size"]) if pos else 0
    if t["status"] == "entering":
        # left half-done (the process stopped between the order and its record)
        if _now() - float(t.get("created_at") or 0) < 90:
            return
        if size and (size > 0) == (t["side"] > 0) and t.get("adoptable", True):
            await _set_trade(db, t["_id"], status="open", contracts=abs(size), fill=pos["entry"], opened_at=_now(),
                             recovered=True)
            t.update(status="open", contracts=abs(size), fill=pos["entry"])
            try:
                legs = await D.bracket(product, _side(t["side"]), pos["entry"], float(t["stop"]),
                                       float(t["target"]) if t.get("target") else None)
                await _set_trade(db, t["_id"], legs=_legs(legs))
            except DeltaError as exc:
                await _set_trade(db, t["_id"], status="closing", close_reason=f"bracket refused on recovery: {exc}")
                await _switch_off(db, st, f"{t['acct']}: bracket refused on recovery ({exc})")
            return
        await _set_trade(db, t["_id"], status="skipped", reason="entry not confirmed by Delta")
        return
    if size == 0:
        # flat on the venue: its bracket (or anyone) closed it
        try:
            await D.cancel_stops(product.id)
        except DeltaError:
            pass
        ex = await _exit_from_fills(t, product, None, None)
        lv = t.get("legs") or {}
        why = "venue stop" if lv.get("stop") and _near(ex["price"], float(lv["stop"]), float(t["fill"])) else \
              "venue target" if lv.get("target") and _near(ex["price"], float(lv["target"]), float(t["fill"])) else "closed on Delta"
        await _record_close(db, t, ex, why, product)
        return
    if (size > 0) != (t["side"] > 0):
        await _switch_off(db, st, f"{product.symbol}: the account's position is opposite to {t['acct']}'s trade; "
                                  "not touched - check Delta")
        return
    reason = None
    if t["status"] == "closing":
        reason = t.get("close_reason") or "closing"
    elif paper is None:
        gone = float(t.get("paper_missing_since") or 0)
        if not gone:
            await _set_trade(db, t["_id"], paper_missing_since=_now())
        elif _now() - gone > MISSING_GRACE_S:
            reason = "the paper trade disappeared"
    elif not paper.get("open"):
        reason = f"paper exit: {paper.get('reason') or 'closed'}"
    elif desk_age > DESK_DEAD_S:
        reason = "the paper desk stopped updating"
    if reason is None:
        mark = float(pos.get("mark") or 0.0)
        u = _pnl(t["side"], float(t["fill"]), mark, abs(size), product.contract_value, float(t.get("entry_fee") or 0.0)) if mark else 0.0
        fields = {"mark": mark, "unrealised_usd": u, "contracts_open": abs(size)}
        if paper is not None:
            fields["paper_missing_since"] = None       # seen again: the grace clock starts over
        await _set_trade(db, t["_id"], **fields)
        return
    try:
        o = await D.market(product.id, abs(size), "sell" if t["side"] > 0 else "buy", reduce_only=True,
                           client_order_id=_cid(t["_id"], "x"))
    except DeltaError as exc:
        await _set_trade(db, t["_id"], status="closing", close_reason=reason)
        await _venue_error(db, st, f"{t['acct']}: close refused ({exc})")
        return
    try:
        await D.cancel_stops(product.id)
    except DeltaError:
        pass
    ex = await _exit_from_fills(t, product, o.get("avg_price") or None, o.get("commission"))
    await _record_close(db, t, ex, reason, product)


async def _manage_live(db, st: dict, t: dict, paper: dict | None, positions: dict, products: dict, desk_age: float,
                       resting: dict | None) -> None:
    """A live trade: with its own stop and target on Delta (from 15 Nov), or one from before whose bracket covers the
    whole position (managed the old way)."""
    if _own(t):
        if resting is None:                     # the resting orders could not be read this cycle: next cycle
            return
        await _manage_own(db, st, t, paper, positions, products[t["product"]], desk_age, resting.get(t["product"], {}))
    else:
        await _manage_bracket(db, st, t, paper, positions, products, desk_age)


# -- each trade's own legs (15 Nov 2026) ---------------------------------------------------------------------------
# Every strategy of a desk may hold a trade at the same time (the owner's choice, 15 Nov). Delta keeps one netted
# position per product and one bracket per position, so each trade carries its own stop and target: standalone stop
# orders of its own size, not reduce-only (one trade's leg may have to open or flip the net position), their ids on
# the trade. A leg that fills ends the trade and the other leg is cancelled. When the desk closes a trade it cancels
# both legs FIRST and then closes at the market only what is still held, so its own order and a leg never both close
# the same contracts. Legs that filled beyond the trade's size (both, in a very fast move) are offset at once. Every
# cycle the account's position is checked against the sum of the desks' trades (_check_books).


def _own(t: dict) -> bool:
    return t.get("protect") == "own"


async def _leg_order(product: Product, side: str, size: int, kind: str, trigger: float, limit: float, cid: str) -> dict:
    """Place one leg; an answer that was lost is looked up by its client id (it may exist without our knowing)."""
    try:
        return await D.stop_order(product, side, size, kind, trigger, limit, client_order_id=cid)
    except DeltaError as exc:
        if not exc.ambiguous:
            raise
        try:
            o = await D.order_by_client_id(cid)
        except DeltaError:
            raise exc from None
        if not o.get("id") or o.get("state") == "cancelled":
            raise
        return {**o, "stop_price_sent": fmt_tick(trigger, product.tick), "limit_price_sent": fmt_tick(limit, product.tick)}


async def _place_legs(db, tid: str, product: Product, side: int, contracts: int, fill: float, stop: float,
                      target: float | None) -> dict:
    """The trade's own stop (and target) on Delta, each saved on the trade as soon as it is placed. Raises DeltaError;
    the caller then closes the trade (a leg already placed is on the trade, so it is cancelled with it). On
    APP_TARGET_PRODUCTS the target is not an order: it is kept as legs["target_app"] for this server to watch."""
    long_ = side > 0
    if (long_ and stop >= fill) or (not long_ and stop <= fill):
        raise DeltaError(f"legs: the stop {stop} is on the wrong side of the fill {fill}")
    if target is not None and ((long_ and target <= fill) or (not long_ and target >= fill)):
        raise DeltaError(f"legs: the target {target} is on the wrong side of the fill {fill}")
    if abs(fill - stop) < 2 * product.tick:
        raise DeltaError("legs: the stop is under two ticks from the fill")
    out = "sell" if long_ else "buy"
    slip = max(abs(fill - stop) * 0.20, 2 * product.tick)     # the stop's limit sits past its trigger (see delta_rest)
    limit = stop - slip if long_ else stop + slip
    legs = {"stop": fmt_tick(stop, product.tick), "stop_limit": fmt_tick(limit, product.tick), "stop_id": None,
            "target": None, "target_id": None}
    if product.symbol in APP_STOP_PRODUCTS and await _resting_stops(db, product.symbol) >= STOP_SLOTS:
        # 28 Nov 2026: the product's resting stops are all taken by trades nearer theirs: this one is watched by this
        # server (the rotation puts it on Delta once it is among the nearest)
        legs.update(stop_app=legs["stop"], stop_app_at=_now())
    else:
        try:
            s = await _leg_order(product, out, contracts, "stop_loss_order", stop, limit, _cid(tid, "s"))
        except DeltaError as exc:
            if not (product.symbol in APP_STOP_PRODUCTS and _cap_refusal(exc)):
                raise
            _FULL[_ak(product.symbol)] = _now()     # Delta's 100 orders full after all: watched, never unprotected
            legs.update(stop_app=legs["stop"], stop_app_at=_now())
        else:
            legs.update(stop=s["stop_price_sent"], stop_limit=s["limit_price_sent"], stop_id=s["id"])
    await _set_trade(db, tid, legs=legs)
    if target is not None and product.symbol in APP_TARGET_PRODUCTS:
        # 25 Nov 2026: this server takes the target (Delta's 100 open orders a product): one order a trade, its stop
        legs.update(target_app=fmt_tick(target, product.tick))
        await _set_trade(db, tid, legs=legs)
    elif target is not None:
        tp = await _leg_order(product, out, contracts, "take_profit_order", target, target, _cid(tid, "t"))
        legs.update(target=tp["stop_price_sent"], target_id=tp["id"])
        await _set_trade(db, tid, legs=legs)
    return legs


def _leg_kind(o: dict) -> str:
    """"filled" (wholly or partly) | "cancelled" | "resting" | "unknown", from an order read back."""
    s = o.get("state") or ""
    if o.get("filled") or s == "closed":
        return "filled"
    if s == "cancelled":
        return "cancelled"
    if s in ("open", "pending"):
        return "resting"
    return "unknown"


async def _leg(product: Product, oid: str | None, resting: dict) -> tuple[str, dict]:
    """A leg's state: from the cycle's list of resting orders, else read back by its id."""
    if not oid:
        return "none", {}
    if oid in resting:
        o = resting[oid]
        return ("filled" if o.get("filled") else "resting"), o
    try:
        o = await D.order(oid)
    except DeltaError:
        return "unknown", {}
    return _leg_kind(o), o


async def _cancel_leg(product: Product, oid: str) -> tuple[str, dict]:
    """Cancel one leg and say how it ended. Delta refuses to cancel an order that already filled or is gone
    ("open_order_not_found"), so a refusal is answered by reading the order back."""
    try:
        o = await D.cancel_order(product.id, oid)
    except DeltaError:
        try:
            o = await D.order(oid)
        except DeltaError:
            return "unknown", {}
    k = _leg_kind(o)
    if k == "filled" and o.get("state") in ("open", "pending"):
        return "unknown", o                  # partly filled and still resting: not settled yet
    return k, o


async def _market_once(db, st: dict, t: dict, product: Product, size: int, side: str, tag: str) -> dict | None:
    """A market order a trade sends to close ("x") or to offset legs that filled beyond it ("f"), sent once: the
    result is kept on the trade, and an answer that was lost is looked up by its client id before anything is sent
    again. None when it did not go through this cycle."""
    cid = _cid(t["_id"], tag)
    prev = (t.get("orders") or {}).get(tag) or {}
    if prev.get("filled"):
        return prev
    if prev.get("ambiguous"):
        try:
            o = await D.order_by_client_id(cid)
            if o.get("filled"):
                await _set_trade(db, t["_id"], **{f"orders.{tag}": o})
                return o
        except DeltaError:
            pass                                    # not found: it never went through
    try:
        o = await D.market(product.id, size, side, client_order_id=cid)
    except DeltaError as exc:
        await _set_trade(db, t["_id"], **{f"orders.{tag}": {"ambiguous": exc.ambiguous, "error": str(exc)[:200]}})
        if _cap_refusal(exc):                       # Delta's 100 orders full (25 Nov): tried again next pass
            _FULL[_ak(product.symbol)] = _now()
            logger.warning("[premium live %s] %s: %s, its market order waits for room", _d().key, t["acct"], VENUE_FULL)
            return None
        await _venue_error(db, st, f"{t['acct']}: market order refused ({exc})")
        return None
    await _set_trade(db, t["_id"], **{f"orders.{tag}": o})
    if not o.get("filled"):
        await _venue_error(db, st, f"{t['acct']}: the market order did not fill")
        return None
    return o


async def _close_own(db, st: dict, t: dict, product: Product, reason: str, resting: dict) -> bool:
    """Close a trade that has its own legs: cancel both legs first, close at the market only what is still held, and
    offset at once anything its legs filled beyond its size. True when the trade is closed; False leaves it closing,
    tried again next cycle (nothing more is sent while a leg cannot be settled)."""
    n = int(t.get("contracts") or 0)
    legs = t.get("legs") or {}
    out = "sell" if t["side"] > 0 else "buy"
    if t.get("status") != "closing" or t.get("close_reason") != reason:
        await _set_trade(db, t["_id"], status="closing", close_reason=reason)
    got: list[dict] = []
    for k in ("stop", "target"):
        oid = legs.get(f"{k}_id")
        if not oid:
            continue
        kind, o = await _leg(product, oid, resting)
        if kind in ("resting", "unknown") or (kind == "filled" and o.get("state") in ("open", "pending")):
            kind, o = await _cancel_leg(product, oid)
        if kind in ("resting", "unknown"):
            await _venue_error(db, st, f"{t['acct']}: its {k} on Delta could not be cancelled or read")
            return False
        if kind == "filled":
            got.append(o)
    qty = sum(int(o["filled"]) for o in got)
    value = sum(float(o.get("avg_price") or 0.0) * int(o["filled"]) for o in got)
    fee = sum(float(o.get("commission") or 0.0) for o in got)
    if qty < n:
        o = await _market_once(db, st, t, product, n - qty, out, "x")
        if o is None:
            return False
        qty += int(o["filled"])
        value += float(o.get("avg_price") or 0.0) * int(o["filled"])
        fee += float(o.get("commission") or 0.0)
    extra, extra_pnl = qty - n, 0.0
    if extra > 0:
        # its legs filled more than it held (both, in a very fast move): the overshoot is taken back at once
        o = await _market_once(db, st, t, product, extra, _side(t["side"]), "f")
        if o is None:
            return False
        avg = value / qty
        extra_pnl = round(-t["side"] * (float(o.get("avg_price") or avg) - avg) * extra * product.contract_value
                          - float(o.get("commission") or 0.0), 6)
    price = value / qty if qty else float(t.get("fill") or 0.0)
    await _record_close(db, t, {"price": price, "fee": fee, "basis": "fills"}, reason, product, extra_pnl)
    return True


async def _replace_leg(db, t: dict, product: Product, k: str) -> None:
    """Put back, once, a leg that was cancelled on Delta by someone other than this desk."""
    legs = dict(t.get("legs") or {})
    n, out = int(t["contracts"]), ("sell" if t["side"] > 0 else "buy")
    if k == "stop":
        stop = float(t["stop"])
        slip = max(abs(float(t["fill"]) - stop) * 0.20, 2 * product.tick)
        o = await _leg_order(product, out, n, "stop_loss_order", stop, stop - slip if t["side"] > 0 else stop + slip,
                             _cid(t["_id"], "s2"))
        legs.update(stop_id=o["id"], stop_replaced=True)
    else:
        target = float(t["target"])
        o = await _leg_order(product, out, n, "take_profit_order", target, target, _cid(t["_id"], "t2"))
        legs.update(target_id=o["id"], target_replaced=True)
    await _set_trade(db, t["_id"], legs=legs)


async def _settle_entry(db, st: dict, t: dict, product: Product) -> None:
    """An entry whose answer was lost (or whose record stopped half-way): Delta is asked for it by its client id."""
    if _now() - float(t.get("created_at") or 0) < 60:
        return
    try:
        o = await D.order_by_client_id(_cid(t["_id"]))
    except DeltaError:
        o = None
    if o and o.get("filled"):
        fill = float(o.get("avg_price") or (t.get("plan") or {}).get("price") or 0.0)
        n = int(o["filled"])
        await _set_trade(db, t["_id"], status="open", contracts=n, fill=fill, entry_fee=float(o.get("commission") or 0.0),
                         entry_order=o, opened_at=_now(), recovered=True)
        try:
            await _place_legs(db, t["_id"], product, t["side"], n, fill, float(t["stop"]),
                              float(t["target"]) if t.get("target") else None)
        except DeltaError as exc:
            t = await _tc(db).find_one({"_id": t["_id"]})
            if _cap_refusal(exc):               # Delta's 100 orders full (25 Nov): closed at once, the desk stays on
                await _close_own(db, st, t, product, f"closed at once: {VENUE_FULL} on {product.symbol}, no room "
                                                     "for its stop", {})
                _FULL[_ak(product.symbol)] = _now()
                return
            await _switch_off(db, st, f"{t['acct']}: its stop or target was refused on recovery ({exc})")
            await _close_own(db, st, t, product, f"stop or target refused on recovery: {exc}", {})
        return
    if (o is not None and not o.get("filled")) or _now() - float(t.get("created_at") or 0) > 300:
        await _set_trade(db, t["_id"], status="skipped", reason="entry not confirmed by Delta")


def _lane_first(t: dict) -> dict | None:
    """30 Dec 2026: the fast lane's marks on a trade it opened whose paper trade has not been seen yet, else None."""
    f = t.get("fast")
    return f if f and f.get("at") and not f.get("paper_at") else None


async def _manage_own(db, st: dict, t: dict, paper: dict | None, positions: dict, product: Product, desk_age: float,
                      resting: dict) -> None:
    """One trade with its own stop and target on Delta."""
    if t["status"] == "entering":
        await _settle_entry(db, st, t, product)
        return
    if t["status"] == "closing":
        await _close_own(db, st, t, product, t.get("close_reason") or "closing", resting)
        return
    legs = t.get("legs") or {}
    state = {k: await _leg(product, legs[f"{k}_id"], resting) for k in ("stop", "target") if legs.get(f"{k}_id")}
    hit = [k for k, (kind, _o) in state.items() if kind == "filled"]
    if hit:
        why = "venue stop and target" if len(hit) > 1 else f"venue {hit[0]}"
        await _close_own(db, st, t, product, why, resting)
        return
    lost = [k for k, (kind, _o) in state.items() if kind == "cancelled"]
    if lost:
        k = lost[0]
        if k == "target" and product.symbol in APP_TARGET_PRODUCTS:
            await _target_to_app(db, t, product)      # 25 Nov: never put back; this server watches it from now
            return
        if k == "stop" and product.symbol in APP_STOP_PRODUCTS:
            await _stop_to_app(db, t, product)        # 28 Nov: watched from now; the rotation may put it back on Delta
            logger.info("[premium live %s] %s: its stop was cancelled on Delta; watched by the app", _d().key,
                        t.get("acct"))
            return
        if legs.get(f"{k}_replaced"):
            await _close_own(db, st, t, product, f"its {k} was cancelled on Delta again", resting)
            return
        try:
            await _replace_leg(db, t, product, k)
        except DeltaError as exc:
            await _close_own(db, st, t, product, f"its {k} was cancelled on Delta and could not be put back ({exc})",
                             resting)
        return
    if legs.get("target_id") and product.symbol in APP_TARGET_PRODUCTS \
            and _CONVERTED.get(_d().key, 0) < CONVERT_PER_PASS:
        # a trade from before 25 Nov: its resting target is handed to this server, freeing its order on Delta
        _CONVERTED[_d().key] = _CONVERTED.get(_d().key, 0) + 1
        kind, _o = await _cancel_leg(product, legs["target_id"])
        if kind == "filled":                        # it filled (wholly or in part) first: the venue target
            await _close_own(db, st, t, product, "venue target", resting)
            return
        if kind == "cancelled":
            await _target_to_app(db, t, product)
            t = await _tc(db).find_one({"_id": t["_id"]}) or t
        # anything else (not read): tried again next pass, its target still resting on Delta meanwhile
    reason = None
    if paper is None:
        gone = float(t.get("paper_missing_since") or 0)
        first = _lane_first(t)
        if not gone:
            await _set_trade(db, t["_id"], paper_missing_since=_now())
        elif _now() - gone > (MISSING_GRACE_S if first is None else max(MISSING_GRACE_S, first.get("grace_s") or 0)):
            reason = "the paper trade disappeared" if first is None else LANE_ONLY
    elif not paper.get("open"):
        reason = paper.get("exit_why") or f"paper exit: {paper.get('reason') or 'closed'}"
    elif desk_age > DESK_DEAD_S:
        reason = "the paper desk stopped updating"
    if reason is None:                              # a target (25 Nov) or a stop (28 Nov) this server watches
        reason = await _app_exit(t, product)
    if reason is not None:
        await _close_own(db, st, t, product, reason, resting)
        return
    mark = float((positions.get(product.id) or {}).get("mark") or 0.0)
    if not mark:                                   # the net position can be flat while trades are open
        try:
            mark = float((await D.ticker(product.symbol))["mark"])
        except DeltaError:
            mark = 0.0
    n = int(t.get("contracts") or 0)
    u = _pnl(t["side"], float(t["fill"]), mark, n, product.contract_value, float(t.get("entry_fee") or 0.0)) if mark else 0.0
    fields = {"mark": mark, "unrealised_usd": u, "contracts_open": n}
    if paper is not None:
        fields["paper_missing_since"] = None
    await _set_trade(db, t["_id"], **fields)


async def _target_to_app(db, t: dict, product: Product) -> None:
    """The trade's target becomes this server's to watch, with no target order on Delta any more (25 Nov 2026)."""
    legs = dict(t.get("legs") or {})
    level = legs.get("target") or (fmt_tick(float(t["target"]), product.tick) if t.get("target") else None)
    legs.update(target=None, target_id=None, target_app=level, target_app_at=_now())
    await _set_trade(db, t["_id"], legs=legs)
    t["legs"] = legs
    logger.info("[premium live %s] %s: its target %s is watched by the app, no longer an order on Delta",
                _d().key, t.get("acct"), level)


async def _target_quote(product: Product) -> dict | None:
    """One quote a product per TARGET_QUOTE_TTL_S, shared by the desks' target checks; None when Delta gives none."""
    q = _TQ.get(product.symbol)
    if q is not None and _now() - float(q["read_at"]) <= TARGET_QUOTE_TTL_S:
        return q
    try:
        q = {**(await D.ticker(product.symbol)), "read_at": _now()}
    except DeltaError:
        return None
    _TQ[product.symbol] = q
    return q


# -- hybrid stops and the watcher (28 Nov 2026) ---------------------------------------------------------------------
# On APP_STOP_PRODUCTS (gold) only the STOP_SLOTS stops nearest the price rest on Delta (legs.stop_id); the rest are
# this server's to watch (legs.stop_app), like every target there (legs.target_app). The watcher (watch()) reads Delta's
# live best bid / ask (the ob_l1 stream, ten times a second; the REST ticker when the stream is silent) and
# closes a trade at the market the moment its watched stop or target is reached, or when the price has jumped past a
# resting stop's limit (a stop-limit Delta would not fill). Each cycle the rotation keeps the resting stops on the
# trades nearest to being stopped, and one reduce-only stop on Delta covers the desks' whole net position beyond the
# farthest stop on its losing side (the safety stop), in case this server is away. Every change to a live trade on such
# a product, or to its orders, holds the product's lock (_plock); a trade is re-read under it before anything acts.

_PLOCKS: dict[str, asyncio.Lock] = {}
_LIVEQ: dict[str, dict] = {}       # product -> the latest best bid / ask, and the extremes since the watcher last looked
_GAP_SEEN: dict[str, float] = {}   # trade id -> when the price was first seen past its resting stop's limit
_WATCH: dict = {"at": 0.0, "closed": 0, "errors": 0, "last_error": None, "rest_at": 0.0, "stream": {}}
_WATCH_ROWS: dict = {"at": 0.0, "rows": []}
_STREAM_TASKS: dict[str, asyncio.Task] = {}


def _plock(sym: str) -> asyncio.Lock:
    """The product's lock: the desks' passes (a trade at a time), entries, the watcher, the rotation and the safety
    stop all hold it while they change a live trade on the product or its orders, so two never act on one trade."""
    k = _ak(sym)                                    # 8 Dec 2026: a lock per account (the original one's as before)
    lk = _PLOCKS.get(k)
    if lk is None:
        lk = _PLOCKS[k] = asyncio.Lock()
    return lk


def _watched() -> frozenset:
    """The products whose trades this server closes at a watched stop or target."""
    return APP_STOP_PRODUCTS | APP_TARGET_PRODUCTS


def _quote_in(sym: str, bid: float, ask: float, src: str) -> None:
    """A best bid / ask for a product (the stream's, or a REST read): kept as the latest, with the extremes since the
    watcher last looked, so a touch between two of its checks is not lost."""
    q = _LIVEQ.get(sym)
    if q is None or q.get("used"):
        q = {"lo_bid": bid, "hi_bid": bid, "lo_ask": ask, "hi_ask": ask}
    else:
        q = {**q, "lo_bid": min(q["lo_bid"], bid), "hi_bid": max(q["hi_bid"], bid),
             "lo_ask": min(q["lo_ask"], ask), "hi_ask": max(q["hi_ask"], ask)}
    q.update(bid=bid, ask=ask, at=_now(), src=src, used=False)
    _LIVEQ[sym] = q


async def _quote_now(product: Product) -> dict | None:
    """The freshest best bid / ask: the stream's while it is live, else the REST ticker (one read a product per
    TARGET_QUOTE_TTL_S, shared). None when Delta gives none."""
    q = _LIVEQ.get(product.symbol)
    if q is not None and _now() - float(q.get("at") or 0) <= STREAM_STALE_S:
        return q
    t = await _target_quote(product)
    if t is None:
        return None
    return {"bid": t["bid"], "ask": t["ask"], "lo_bid": t["bid"], "hi_bid": t["bid"], "lo_ask": t["ask"],
            "hi_ask": t["ask"], "at": float(t["read_at"]), "src": "rest"}


def _exit_due(t: dict, q: dict, extremes: bool = True) -> str | None:
    """Why this server must close a live trade now, or None: its watched target reached (a long's bid at or above it,
    a short's ask at or below - the prices its market close fills at), its watched stop reached (a long's bid at or
    below it, a short's ask at or above), or the price past its RESTING stop's limit for GAP_HOLD_S on a hybrid
    product (a stop-limit Delta would not fill). `extremes`: judge by the highest / lowest bid and ask since the
    watcher last looked, so a spike between two checks counts."""
    legs = t.get("legs") or {}
    long_ = int(t["side"]) > 0
    hb, lb = (q["hi_bid"], q["lo_bid"]) if extremes else (q["bid"], q["bid"])
    ha, la = (q["hi_ask"], q["lo_ask"]) if extremes else (q["ask"], q["ask"])
    tgt = legs.get("target_app")
    if tgt and ((long_ and hb >= float(tgt)) or (not long_ and la <= float(tgt))):
        return APP_TARGET_WHY
    sa = legs.get("stop_app")
    if sa and not legs.get("stop_id") and ((long_ and lb <= float(sa)) or (not long_ and ha >= float(sa))):
        return APP_STOP_WHY
    lim = legs.get("stop_limit")
    if legs.get("stop_id") and lim and (t.get("product") in APP_STOP_PRODUCTS or TG.is_tg(t["_id"])):
        if (long_ and q["bid"] < float(lim)) or (not long_ and q["ask"] > float(lim)):
            first = _GAP_SEEN.setdefault(_ak(t["_id"]), _now())
            if _now() - first >= GAP_HOLD_S:
                return GAP_STOP_WHY
        else:
            _GAP_SEEN.pop(_ak(t["_id"]), None)
    return None


async def _app_exit(t: dict, product: Product) -> str | None:
    """The desk pass's own check of a trade's watched stop and target (the watcher's, every pass, in case it is not
    running): the latest quote, not the extremes (those are the watcher's)."""
    legs = t.get("legs") or {}
    if not (legs.get("target_app") or legs.get("stop_app")
            or (legs.get("stop_id") and legs.get("stop_limit")
                and (product.symbol in APP_STOP_PRODUCTS or TG.is_tg(t["_id"])))):
        return None
    q = await _quote_now(product)
    if q is None:                                   # no quote this pass: the next pass looks again
        return None
    return _exit_due(t, q, extremes=False)


def _l1(m, sym: str) -> tuple[float, float] | None:
    """A stream message's best bid and ask for the product, or None when it is not one. A refused subscription raises:
    Delta answers it with an error inside an ordinary message and then stays silent, so it must not pass unseen."""
    if not isinstance(m, dict):
        return None
    if m.get("type") == "subscriptions":
        bad = [str(c.get("error")) for c in m.get("channels") or [] if isinstance(c, dict) and c.get("error")]
        if bad:
            raise RuntimeError("Delta refused the subscription: " + "; ".join(bad)[:120])
        return None
    if m.get("type") != "ob_l1" or m.get("sy") != sym:
        return None
    try:
        bid, ask = float(m["bp"]), float(m["ap"])
    except (TypeError, ValueError, KeyError):
        return None
    return (bid, ask) if 0 < bid <= ask else None


async def _stream(sym: str, syms: tuple[str, ...] = (), sink=None) -> None:
    """Delta's public best bid / ask stream for one product (ob_l1, ten messages a second) into _LIVEQ. Reconnects for
    ever, pausing longer each time; without the websockets package it stops (the REST ticker serves).
    `syms` with `sink` (30 Dec 2026, the fast lane's door): one connection for these products, each price to
    sink(product, bid, ask) and never into _LIVEQ; `sym` is then only its name in _WATCH."""
    try:
        import websockets
    except Exception:  # noqa: BLE001
        logger.warning("[premium live] no websockets package: the watcher reads Delta's REST ticker instead")
        return
    pause, warned = 2.0, 0.0
    while True:
        try:
            async with websockets.connect(WS_URL, open_timeout=15, ping_interval=20, ping_timeout=20, close_timeout=5,
                                          max_size=2 ** 20) as ws:
                await ws.send(json.dumps({"type": "subscribe", "payload": {
                    "channels": [{"name": "ob_l1", "symbols": list(syms or (sym,))}]}}))
                _WATCH["stream"][sym] = {"connected_at": _now(), "error": None}
                while True:
                    try:
                        raw = await asyncio.wait_for(ws.recv(), timeout=STREAM_DEAD_S)
                    except (asyncio.TimeoutError, TimeoutError):
                        raise RuntimeError(f"connected, but no price for {STREAM_DEAD_S:.0f} s") from None
                    try:
                        m = json.loads(raw)
                    except (TypeError, ValueError):
                        continue
                    one = m["sy"] if syms and isinstance(m, dict) and m.get("sy") in syms else sym
                    q = _l1(m, one)
                    if q is not None:
                        pause = 2.0
                        if sink is not None:
                            sink(one, q[0], q[1])
                        else:
                            _quote_in(sym, q[0], q[1], "stream")
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - the stream must outlive any one failure; the REST ticker serves
            _WATCH["stream"][sym] = {"error": str(exc)[:160], "at": _now()}
            if _now() - warned > 300:
                logger.warning("[premium live] %s quote stream down (%s): the watcher reads the REST ticker", sym, exc)
                warned = _now()
        await asyncio.sleep(pause)
        pause = min(pause * 2, 60.0)


async def _watch_rows(db) -> list:
    """Every desk's open live trades on the watched products, as (desk, trade), read at most every WATCH_TRADES_TTL_S."""
    if _now() - float(_WATCH_ROWS["at"]) < WATCH_TRADES_TTL_S:
        return _WATCH_ROWS["rows"]
    rows = []
    for d in DESKS.values():
        prods = [p for p in d.products if p in _watched()]
        if prods:
            async for t in getattr(db, d.trades_coll).find({"mode": "live", "status": "open", "product": {"$in": prods}}):
                if _own(t):
                    rows.append((d.key, t))
    _WATCH_ROWS.update(at=_now(), rows=rows)
    return rows


async def _watch_close(db, desk: str, tid: str, sym: str, q: dict) -> bool:
    """Close one trade the watcher found due: under the product's lock, re-read first (a pass may have closed it, or
    the rotation changed its legs), then judged again on the same quote."""
    with _use(desk):                                # 8 Dec 2026: the desk first, so the lock is its account's
        async with _plock(sym):
            t = await _tc(db).find_one({"_id": tid})
            if t is None or t.get("status") != "open" or t.get("mode") != "live" or not _own(t):
                return False
            why = _exit_due(t, q)
            if why is None:
                return False
            st = await _state(db)
            try:
                product = (await _products(db, st, {sym}))[sym]
            except (DeltaError, KeyError) as exc:
                _WATCH.update(errors=_WATCH["errors"] + 1, last_error=f"{sym}: product spec unavailable ({exc})"[:200])
                return False
            done = await _close_own(db, st, t, product, why, {})
            logger.info("[premium live %s] %s %s: %s (bid %s, ask %s)%s", desk, t.get("acct"), sym, why, q["bid"],
                        q["ask"], "" if done else "; the close is retried every cycle")
            return done


async def _watch_once() -> int:
    """One look by the watcher: every open live trade on the watched products against the latest quote (the stream's,
    or the REST ticker when the stream is silent); each one due is closed at the market at once. Before closing
    anything on a product it makes sure the safety stop has not fired there (the position would be gone). Returns how
    many it closed."""
    db = _db()
    if db is None or not _watched():
        return 0
    rows = await _watch_rows(db)
    _WATCH["at"] = _now()
    closed = 0
    for sym in sorted({t["product"] for _k, t in rows}):
        q = _LIVEQ.get(sym)
        if q is None or _now() - float(q.get("at") or 0) > STREAM_STALE_S:
            try:
                tk = await D.ticker(sym)
            except DeltaError as exc:
                _WATCH.update(errors=_WATCH["errors"] + 1, last_error=f"{sym}: no quote ({exc})"[:200])
                continue
            _quote_in(sym, tk["bid"], tk["ask"], "rest")
            _WATCH["rest_at"] = _now()
            q = _LIVEQ[sym]
        snap = dict(q)
        q["used"] = True                            # the next quote starts new extremes

        def due_on(k: str, t: dict) -> bool:        # 8 Dec 2026: judged in its desk's name (its account's gap checks)
            with _use(k):
                return _exit_due(t, snap) is not None
        due = [(k, t["_id"]) for k, t in rows if t["product"] == sym and due_on(k, t)]
        if not due:
            continue
        for acct in [a for a in _accounts() if any(DESKS[k].account == a for k, _i in due)]:
            # 8 Dec 2026: each account's safety stop for its own trades (the original account's alone until then)
            with _use(_lead(acct)):
                if sym in APP_STOP_PRODUCTS and await _safety(db, sym, maintain=False) == "fired":
                    continue                        # booked at the safety stop's fill: nothing left to close
            for k, tid in due:
                if DESKS[k].account == acct and await _watch_close(db, k, tid, sym, snap):
                    closed += 1
    if closed:
        _WATCH_ROWS["at"] = 0.0                     # read the trades again next time
        _WATCH["closed"] += closed
    return closed


async def watch() -> None:
    """The watcher (28 Nov 2026), started beside loop(): Delta's live quote stream for every watched product, and every
    WATCH_POLL_S a look at every open trade's watched stop and target. It only ever closes trades, so it runs whatever
    the desks' switches and Main Control say (a desk that is off still has its open trades managed to their close)."""
    await asyncio.sleep(10)
    for sym in sorted(_watched()):
        if sym not in _STREAM_TASKS:
            _STREAM_TASKS[sym] = asyncio.create_task(_stream(sym))
    warned = 0.0
    while True:
        try:
            await _watch_once()
        except Exception as exc:  # noqa: BLE001 - the watcher must outlive any one bad look
            _WATCH.update(errors=_WATCH["errors"] + 1, last_error=str(exc)[:200])
            if _now() - warned > 60:
                logger.warning("[premium live] the watcher's look failed", exc_info=True)
                warned = _now()
        await asyncio.sleep(WATCH_POLL_S)


def _level(t: dict) -> float | None:
    """A trade's stop as it stands: on Delta, or watched."""
    legs = t.get("legs") or {}
    v = legs.get("stop") or legs.get("stop_app")
    try:
        return float(v) if v else None
    except (TypeError, ValueError):
        return None


async def _hybrid_rows(db, sym: str, statuses=("open",)) -> list:
    """Every desk's live trades on the product with their own legs, as (desk, trade) - the desks on the current desk's
    account (8 Dec 2026)."""
    rows = []
    for d in _peers():
        if sym in d.products:
            async for t in getattr(db, d.trades_coll).find({"mode": "live", "product": sym,
                                                            "status": {"$in": list(statuses)}}):
                if _own(t):
                    rows.append((d.key, t))
    return rows


async def _resting_stops(db, sym: str) -> int:
    """The product's trade stops resting on Delta now, all desks together (entering, open or closing)."""
    return sum(1 for _k, t in await _hybrid_rows(db, sym, OPEN_STATUSES) if (t.get("legs") or {}).get("stop_id"))


def _owner(sym: str) -> str:
    """The desk whose state keeps the product's safety stop: the first desk trading it (on the current desk's account,
    8 Dec 2026). For a product with a safety stop never a Telegram desk (1 Jan 2027): the Premium desk of its account keeps
    it even with an empty list, so the stop's record never moves between two desks."""
    k = next(d.key for d in _peers() if sym in d.products)
    return _lead(_acc()) if TG.on(k) and sym in APP_STOP_PRODUCTS else k


async def _hybrid_product(db, sym: str) -> Product | None:
    with _use(_owner(sym)):
        st = await _state(db)
        try:
            return (await _products(db, st, {sym}))[sym]
        except (DeltaError, KeyError):
            return None


async def _stop_to_app(db, t: dict, product: Product) -> None:
    """A stop taken off Delta (by the rotation, or cancelled there by someone else): watched by this server from now."""
    legs = dict(t.get("legs") or {})
    legs.update(stop_id=None, stop_app=legs.get("stop"), stop_app_at=_now())
    await _set_trade(db, t["_id"], legs=legs)
    t["legs"] = legs
    _WATCH_ROWS["at"] = 0.0                         # the watcher reads the trades again at its next look


async def _stop_on(db, desk: str, t: dict, product: Product, q: dict) -> bool:
    """Put a watched stop on Delta (the rotation). Never when the price is already at it: the watcher closes that
    trade."""
    with _use(desk):
        legs = dict(t.get("legs") or {})
        lvl = _level(t)
        n, long_ = int(t.get("contracts") or 0), int(t["side"]) > 0
        if lvl is None or n < 1 or (long_ and q["bid"] <= lvl) or (not long_ and q["ask"] >= lvl):
            return False
        lim = legs.get("stop_limit")
        slip = max(abs(float(t.get("fill") or lvl) - lvl) * 0.20, 2 * product.tick)
        limit = float(lim) if lim else (lvl - slip if long_ else lvl + slip)
        k = int(legs.get("stop_n") or 0) + 1
        try:
            o = await _leg_order(product, "sell" if long_ else "buy", n, "stop_loss_order", lvl, limit,
                                 _cid(t["_id"], f"r{k}"))
        except DeltaError as exc:
            if _cap_refusal(exc):
                _FULL[_ak(product.symbol)] = _now()
            logger.warning("[premium live %s] %s: its stop could not be put on Delta (%s); still watched", desk,
                           t.get("acct"), exc)
            return False
        legs.update(stop=o["stop_price_sent"], stop_limit=o["limit_price_sent"], stop_id=o["id"], stop_app=None,
                    stop_n=k)
        await _set_trade(db, t["_id"], legs=legs)
        _WATCH_ROWS["at"] = 0.0                     # the watcher reads the trades again at its next look
        return True


async def _stop_off(db, desk: str, t: dict, product: Product) -> bool:
    """Take a resting stop off Delta (the rotation). False when it filled (the desk's pass closes the trade as a
    venue stop) or could not be read (tried again next cycle)."""
    with _use(desk):
        kind, _o = await _cancel_leg(product, (t.get("legs") or {})["stop_id"])
        if kind != "cancelled":
            return False
        await _stop_to_app(db, t, product)
        return True


async def _rotate(db, sym: str) -> dict:
    """Keep the product's resting stops on the trades nearest to being stopped (28 Nov 2026): free slots (of
    STOP_SLOTS) take the nearest watched stops; then a watched stop nearer than ROTATE_HYST of the farthest resting
    stop's distance swaps with it, that one taken off Delta first. At most ROTATE_PER_CYCLE each way a cycle; a stop the
    price has already reached is never moved (the watcher, or Delta, closes that trade)."""
    out = {"on": 0, "off": 0}
    async with _plock(sym):
        rows = await _hybrid_rows(db, sym)
        if not rows:
            return out
        product = await _hybrid_product(db, sym)
        q = await _quote_now(product) if product is not None else None
        if q is None:
            return out
        mid = (q["bid"] + q["ask"]) / 2

        def dist(t):                                # how far the price is from the trade's stop, a share of the price
            lvl = _level(t)
            return None if lvl is None else (mid - lvl) / mid * (1 if int(t["side"]) > 0 else -1)
        rest = sorted([(dist(t), k, t) for k, t in rows if (t.get("legs") or {}).get("stop_id") and dist(t) is not None
                       and dist(t) > 0], key=lambda x: -x[0])                       # farthest first
        held = sorted([(dist(t), k, t) for k, t in rows if not (t.get("legs") or {}).get("stop_id")
                       and (t.get("legs") or {}).get("stop_app") and dist(t) is not None and dist(t) > 0],
                      key=lambda x: x[0])                                           # nearest first
        free = STOP_SLOTS - await _resting_stops(db, sym)
        while held and free > 0 and out["on"] < ROTATE_PER_CYCLE:
            _d_, k, t = held.pop(0)
            if await _stop_on(db, k, t, product, q):
                out["on"] += 1
                free -= 1
            elif _venue_full(sym):
                return out
        while held and rest and out["on"] < ROTATE_PER_CYCLE and out["off"] < ROTATE_PER_CYCLE:
            dh, kh, th = held[0]
            dr, kr, tr = rest[0]
            if not dh < dr * ROTATE_HYST:
                break
            rest.pop(0)
            if not await _stop_off(db, kr, tr, product):
                continue                            # filled or unread: this one stays; the next farthest is tried
            out["off"] += 1
            held.pop(0)
            if await _stop_on(db, kh, th, product, q):
                out["on"] += 1
            else:
                break
    if out["on"] or out["off"]:
        logger.info("[premium live] %s: %d stops put on Delta, %d taken off (the nearest %d rest there)", sym,
                    out["on"], out["off"], STOP_SLOTS)
    return out


async def _safety_fired(db, sym: str, product: Product, cur: dict, o: dict) -> str:
    """The safety stop filled: Delta closed the desks' position at once, so this server was away or too slow. Every
    desk's trade still open on the product is booked closed at that fill, with no order sent; each one's own resting
    stop is taken off first (it is not reduce-only, and would open a position nobody holds)."""
    fill = float(o.get("avg_price") or 0.0) or float(cur.get("level") or 0.0)
    rows = await _hybrid_rows(db, sym, ("open", "closing"))
    held = sum(int(t.get("contracts") or 0) for _k, t in rows) or 1
    fee = float(o.get("commission") or 0.0)
    for k, t in rows:
        with _use(k):
            for leg in ("stop", "target"):
                oid = (t.get("legs") or {}).get(f"{leg}_id")
                if oid:
                    await _cancel_leg(product, oid)
            await _record_close(db, t, {"price": fill, "fee": fee * int(t.get("contracts") or 0) / held,
                                        "basis": "safety stop"}, SAFETY_WHY, product)
    with _use(_owner(sym)):
        st = await _state(db)
        await _set_state(db, safety={**(st.get("safety") or {}), sym: {}},
                         safety_fired={"product": sym, "at": _now(), "price": fill, "trades": len(rows)})
    _WATCH_ROWS["at"] = 0.0
    logger.warning("[premium live] %s: the safety stop filled at %s; %d trades booked closed there", sym, fill, len(rows))
    return "fired"


async def _safety(db, sym: str, maintain: bool = True) -> str:
    """The safety stop (28 Nov 2026): ONE reduce-only stop-market on Delta for the whole net position the desks'
    trades hold on the product, triggered on the mark price, SAFETY_BUFFER beyond the farthest stop on the position's
    losing side - so while this server runs it never fires (each trade is closed at its own stop first), and if this
    server is away a big move cannot run to liquidation. Reduce-only: it can only close a position, never open one.
    First: did it fire? (then every trade is booked at its fill: "fired"). Then, with `maintain`, it is put where the
    trades now say, moved only when its side or size changes or its level moves more than SAFETY_MOVE. Returns
    "fired", "ok" or "error"."""
    async with _plock(sym):
        product = await _hybrid_product(db, sym)
        if product is None:
            return "error"
        with _use(_owner(sym)):
            st = await _state(db)
            cur = dict((st.get("safety") or {}).get(sym) or {})
            if cur.get("id"):
                kind, o = await _leg(product, cur["id"], {})
                if kind == "filled":
                    return await _safety_fired(db, sym, product, cur, o)
                if kind == "unknown":
                    return "error"
                if kind == "cancelled":             # taken off on Delta by someone else, or Delta's own doing
                    cur = {}
            if not maintain:
                return "ok"
            rows = await _hybrid_rows(db, sym, ("open", "closing"))
            net = sum(int(t["side"]) * int(t.get("contracts") or 0) for _k, t in rows)
            want = None
            if net:
                q = await _quote_now(product)
                if q is None:
                    return "error"
                mid = (q["bid"] + q["ask"]) / 2
                lose = [lv for _k, t in rows if int(t["side"]) * net > 0 and (lv := _level(t)) is not None]
                if net > 0:
                    lvl = min(min(lose, default=mid) * (1 - SAFETY_BUFFER), mid * (1 - SAFETY_BUFFER))
                else:
                    lvl = max(max(lose, default=mid) * (1 + SAFETY_BUFFER), mid * (1 + SAFETY_BUFFER))
                want = {"side": "sell" if net > 0 else "buy", "size": abs(net), "level": float(fmt_tick(lvl, product.tick))}
            if cur.get("id") and want and cur.get("side") == want["side"] and int(cur.get("size") or 0) == want["size"] \
                    and abs(float(cur.get("level") or 0) - want["level"]) <= want["level"] * SAFETY_MOVE:
                return "ok"                         # where it should be
            if cur.get("id"):
                kind, o = await _cancel_leg(product, cur["id"])
                if kind == "filled":
                    return await _safety_fired(db, sym, product, cur, o)
                if kind != "cancelled":
                    return "error"
            safety = dict(st.get("safety") or {})
            if want is None:
                if (st.get("safety") or {}).get(sym):
                    await _set_state(db, safety={**safety, sym: {}})
                return "ok"
            k = int((st.get("safety_n") or {}).get(sym) or 0) + 1
            try:
                o = await D.safety_stop(product, want["side"], want["size"], want["level"],
                                        client_order_id=_cid(f"safety|{sym}", f"z{k}"))
            except DeltaError as exc:
                if _cap_refusal(exc):
                    _FULL[_ak(sym)] = _now()
                await _set_state(db, safety={**safety, sym: {}}, safety_n={**(st.get("safety_n") or {}), sym: k})
                logger.warning("[premium live] %s: the safety stop could not be placed (%s)", sym, exc)
                return "error"
            await _set_state(db, safety={**safety, sym: {"id": o["id"], **want, "level": float(o["stop_price_sent"]),
                                                         "at": _now()}},
                             safety_n={**(st.get("safety_n") or {}), sym: k})
            return "ok"


async def _expected_net(db) -> dict[str, int]:
    """Contracts the desks' live trades hold, signed, by product symbol, across every desk: what the account's netted
    positions should be. Entries still in flight are not counted. 8 Dec 2026: the desks on the current desk's account.
    """
    out: dict[str, int] = {}
    for d in _peers():
        async for t in getattr(db, d.trades_coll).find({"mode": "live", "status": {"$in": ["open", "closing"]}},
                                                       {"product": 1, "side": 1, "contracts": 1}):
            out[t["product"]] = out.get(t["product"], 0) + int(t["side"]) * int(t.get("contracts") or 0)
    return out


async def _legacy_products(db) -> set[str]:
    """Products where a trade from before 15 Nov is open (its one bracket covers the whole position): no new entry
    there until it closes. (On the current desk's account, 8 Dec 2026.)"""
    out = set()
    for d in _peers():
        async for t in getattr(db, d.trades_coll).find({"mode": "live", "status": {"$in": ["entering", "open", "closing"]}},
                                                       {"product": 1, "protect": 1}):
            if t.get("protect") != "own":
                out.add(t["product"])
    return out


async def _in_flight_elsewhere(db) -> set[str]:
    """This desk's products on which ANOTHER desk has a live trade in flight (entering: its answer lost and being
    looked for; closing: its close sent, not yet recorded). The account may already differ from every desk's records
    there, so a mismatch on such a product only makes entries wait (24 Nov 2026, two books on XAUTUSD). Empty for
    desks that share no product (the bitcoin and gold desks)."""
    mine = set(_d().products)
    out: set[str] = set()
    for d in _peers():                              # 8 Dec 2026: the desks on this desk's account
        if d.key == _d().key or not mine & set(d.products):
            continue
        async for t in getattr(db, d.trades_coll).find({"mode": "live", "status": {"$in": ["entering", "closing"]}},
                                                       {"product": 1}):
            if t.get("product") in mine:
                out.add(t["product"])
    return out


async def _check_books(db, st: dict, products: dict, positions: dict) -> dict[str, bool]:
    """Does the account's position on each of this desk's products equal the sum of the desks' trades on it? A
    mismatch can be Delta's lag (its positions can take up to 10 s) or a trade in flight, so new entries just wait;
    seen on three checks in a row (about a minute), the desk switches off and touches nothing: someone looks at Delta."""
    want = await _expected_net(db)
    flight = await _in_flight_elsewhere(db)        # another desk's trade in flight: wait, never counted (24 Nov)
    if _DOOR is not None:
        flight |= _DOOR.in_flight()                 # nor an order of the fast lane sent a moment ago (30 Dec 2026)
    out, bad, nums = {}, [], []
    for sym in _d().products:
        p = products.get(sym)
        if p is None:
            continue
        have = int((positions.get(p.id) or {}).get("size") or 0)
        out[sym] = have == want.get(sym, 0)
        if not out[sym] and sym not in flight:
            bad.append(f"{sym}: the account holds {have:+d} contracts, the trades {want.get(sym, 0):+d}")
            nums.append((sym, have, want.get(sym, 0)))
        if STAYS_ON:
            out[sym] = True                         # the owner, 1 Dec 2026: entries never wait on a mismatch
    n = int(st.get("mismatch_checks") or 0) + 1 if bad else 0
    if n != int(st.get("mismatch_checks") or 0):
        st["mismatch_checks"] = n
        await _set_state(db, mismatch_checks=n, mismatch="; ".join(bad) or None)
    if STAYS_ON:
        if bad and n == ERRORS_TO_STOP and st.get("mode") == "live":   # once a streak, after about a minute
            fixes = [await _mismatch_why(db, s, h, w) for s, h, w in nums]
            await _set_state(db, last_error=f"the account's position has not matched the desks' trades for {n} checks; "
                                            f"the desk stays on (the owner's choice): {'; '.join(fixes)}",
                             last_error_at=_now())
            logger.warning("[premium live %s] position mismatch, stays on: %s", _d().key, "; ".join(bad))
        return out
    if bad and n >= ERRORS_TO_STOP and st.get("mode") == "live":
        await _switch_off(db, st, f"the account's position has not matched this desk's trades for {n} checks "
                                  f"({'; '.join(bad)}): nothing was touched - check Delta")
    return out


# ── the books, for the page's caution (1 Dec 2026) ─────────────────────────────────────────────────────────────────
BOOKS_TTL_S = 20.0          # one signed positions read, shared by the page's four desk calls, at most this often
BOOKS_SHOW_AFTER_S = 30.0   # a difference is a caution once it has lasted this long (Delta's positions can lag ~10 s)
BOOKS_FLIGHT_S = 120.0      # a trade entering or closing for less than this makes its product "settling", not a caution
_BOOKS: dict = {"at": 0.0, "out": None, "seen": {}}
_BOOKS_LOCK = asyncio.Lock()
# 8 Dec 2026: one report per Delta account - the original account's is the two above, exactly as before
_BOOKS_ACC: dict[str, dict] = {"": _BOOKS}
_BOOKS_LOCKS: dict[str, asyncio.Lock] = {"": _BOOKS_LOCK}


def _books_c() -> dict:
    """The current desk's account's books report cache."""
    a = _acc()
    c = _BOOKS_ACC.get(a)
    if c is None:
        c = _BOOKS_ACC[a] = {"at": 0.0, "out": None, "seen": {}}
    return c


def _books_lock() -> asyncio.Lock:
    a = _acc()
    lk = _BOOKS_LOCKS.get(a)
    if lk is None:
        lk = _BOOKS_LOCKS[a] = asyncio.Lock()
    return lk


async def books_report(db=None, desk: str | None = None) -> dict:
    """The owner, 1 Dec 2026: "if anything is not matching with this module's trades, show it there at the top, like a
    caution". For every product a desk trades: what the account holds on Delta against the sum of every desk's open
    live trades (what _check_books compares), whatever the desks' modes. Read only - it never sends an order.

    A product with a trade entering or closing (for under BOOKS_FLIGHT_S) is "settling", never a caution; a difference
    is one (`show`) once it has lasted BOOKS_SHOW_AFTER_S. `fix` is the order on Delta that makes the account match
    the trades; `left` is what the account keeps, managed by no desk, once those trades have closed if nothing is done
    (every close moves the netted position by the trade's own contracts, so the gap never closes by itself).

    3 Dec 2026 (the owner: closed on Delta -> list those trades and close them here; closed here but open on Delta ->
    close them on Delta): each row also carries _split's figures; with `unheld`, `book` - every open trade on the
    product, oldest first, with whether book_closed may book it (`bookable`) - and `outside`, the newest order on Delta
    not sent by this app that closed that side; with `unmanaged`, `close` - the reduce-only order close_unmanaged
    sends. `fixes`: what the owner matched from the page, newest first. `actions`: this server has both controls.
    Without `unheld`, a trade may still have been closed on Delta (a later order opened as much again): `book` then
    lists, as `maybe`, only trades with evidence in Delta's order history (_maybe_book). 4 Dec 2026: every row also
    carries `match`, the one order match_account sends to make the account hold what the trades hold, and with `unheld`
    `history_read` (False: the order history could not be read, so `outside` None says nothing).

    5 Dec 2026 (the owner: Delta's own figure under the page's "Open now"): `account` is Delta's own net position
    per product as read here, {"size", "entry"} (its average entry; a product Delta holds none of is absent), and
    None when Delta did not answer. With it the page splits Open now the way Delta books it: what Delta shows as
    unrealized, what Delta already realized from these same trades when opposite ones netted (contract value x
    (size x entry - the open trades' signed contracts x fill), whatever the price) and the trades' entry fees.

    8 Dec 2026: the report of ONE Delta account - `desk`'s, else the current desk's (the original account's when none is
    named): its positions against the trades of the desks on it, its own cache and its own fixes."""
    if desk is not None:
        if desk not in DESKS:
            return {"at": _now(), "ok": None, "rows": [], "why": f"unknown desk {desk!r}"}
        if DESKS[desk].account != _acc():
            with _use(desk):
                return await books_report(db)
    bk = _books_c()
    async with _books_lock():
        now = _now()
        if bk["out"] is not None and now - bk["at"] < BOOKS_TTL_S:
            return bk["out"]
        db = db if db is not None else _db()
        if db is None or not _keys_ok():
            return {"at": now, "ok": None, "rows": [], "why": "not configured"}
        per: dict[str, dict] = {}
        settling: set[str] = set()
        held_rows: dict[str, list] = {}                  # product -> [(desk, trade)]: its open trades, for `book`
        for d in _peers():
            async for t in getattr(db, d.trades_coll).find(
                    {"mode": "live", "status": {"$in": list(OPEN_STATUSES)}},
                    {"product": 1, "side": 1, "contracts": 1, "status": 1, "updated_at": 1, "created_at": 1,
                     "acct": 1, "mkt": 1, "fill": 1, "opened_at": 1, "mark": 1, "unrealised_usd": 1, "legs": 1,
                     "stop": 1, "target": 1, "protect": 1}):
                sym = t.get("product")
                if not sym:
                    continue
                if t.get("status") in ("entering", "closing") and \
                        now - float(t.get("updated_at") or t.get("created_at") or 0) < BOOKS_FLIGHT_S:
                    settling.add(sym)
                if t.get("status") == "entering":       # not on the account yet (as _expected_net)
                    continue
                x = per.setdefault(sym, {}).setdefault(d.key, {"desk": d.key, "title": d.title, "net": 0, "trades": 0})
                x["net"] += int(t["side"]) * int(t.get("contracts") or 0)
                x["trades"] += 1
                held_rows.setdefault(sym, []).append((d.key, t))
        try:
            pos = await D.positions()
        except DeltaError as exc:
            out = {**(bk["out"] or {"rows": []}), "at": now, "ok": None, "why": f"Delta did not answer: {exc}"[:240],
                   "account": None}                # never an old read beside a failed one
            bk.update(at=now, out=out)
            return out
        have: dict[str, int] = {}
        account: dict[str, dict] = {}                  # Delta's own net position per product, for the page (5 Dec)
        for v in pos.values():
            if v.get("symbol"):
                have[v["symbol"]] = have.get(v["symbol"], 0) + int(v.get("size") or 0)
                account[v["symbol"]] = {"size": have[v["symbol"]], "entry": float(v.get("entry") or 0.0) or None}
        seen: dict = bk["seen"]
        rows = []
        for sym in sorted({s for d in _peers() for s in d.products} | set(per)):
            h = have.get(sym, 0)
            w = sum(x["net"] for x in per.get(sym, {}).values())
            if h == w:
                seen.pop(sym, None)
                continue
            diff = w - h
            if seen.get(sym, (None,))[0] != diff:       # the same gap keeps its start while trades open and close
                seen[sym] = (diff, now)
            since = seen[sym][1]
            busy = sym in settling
            row = {"product": sym, "account": h, "trades": w, "diff": diff, "left": h - w,
                   "desks": sorted(per.get(sym, {}).values(), key=lambda x: x["desk"]), "since": since,
                   "settling": busy, "show": (not busy) and now - since >= BOOKS_SHOW_AFTER_S,
                   "fix": f"{'buy' if diff > 0 else 'sell'} {abs(diff)} {sym} on Delta"}
            sp = _split(h, w)
            row.update(sp)
            row["match"] = _match_order(h, w)           # the one order on Delta that makes them match (4 Dec 2026)
            if sp["unmanaged"]:                         # Delta holds contracts no trade owns: closed on Delta
                row["close"] = {"side": "sell" if h > 0 else "buy", "size": sp["unmanaged"], "reduce_only": True}
            mine = sorted(held_rows.get(sym, []), key=lambda kt: _opened(kt[1]))
            if sp["unheld"]:                            # trades Delta no longer holds: booked closed here
                row["book"] = [_book_row(k, t, h, w) for k, t in mine]
                row["outside"], row["history_read"] = await _outside_read(
                    db, sym, min((_opened(t) for _k, t in mine), default=now), sp["unheld_side"])
            else:
                await _maybe_book(db, row, sym, mine, h, w)
            rows.append(row)
        out = {"at": now, "ok": not any(r["show"] for r in rows), "rows": rows, "why": None, "actions": True,
               "match": True, "fixes": await _fixes(db), "account": account}
        bk.update(at=now, out=out)
        return out


async def _books_safe(db) -> dict | None:
    """books_report for the page: never lets it break what the page reads."""
    try:
        return await books_report(db)
    except Exception:                                  # noqa: BLE001
        logger.exception("premium live: the books report failed")
        return None


# ── matching the account from the page (3 Dec 2026; see the module docstring) ───────────────────────────────────────
OUTSIDE_CLOSE = "closed on Delta outside this app"
OUTSIDE_TTL_S = 120.0         # the page's read of a product's order history is reused this long
OUTSIDE_MAX_S = 7 * 86400     # ... and looks back at most this far (and at most OUTSIDE_PAGES pages of 500 orders)
OUTSIDE_PAGES = 4
FIXES_COLL = "live_books_fixes"   # what the owner matched from the page: the page lists it, nothing that trades reads it
FIXES_SHOW_S = 7 * 86400
FIXES_SHOW_N = 40
_OUTSIDE: dict[str, dict] = {}   # product -> {"at", "since", "orders"}: the order history's outside orders, cached


def _sgn(v: int) -> int:
    return (v > 0) - (v < 0)


def _split(have: int, want: int) -> dict:
    """The account's net position on a product (`have`) against the sum of the desks' open trades on it (`want`), split
    three ways - Delta nets a product into one position, so only the nets are known: `held`, the trades' contracts the
    account holds; `unheld` (on `unheld_side`), the trades' contracts it does not hold - closed on Delta outside this
    app; `unmanaged` (on `unmanaged_side`), contracts the account holds that no trade owns."""
    held = min(abs(have), abs(want)) if have * want > 0 else 0
    return {"held": held, "unheld": abs(want) - held, "unheld_side": _sgn(want) if abs(want) > held else 0,
            "unmanaged": abs(have) - held, "unmanaged_side": _sgn(have) if abs(have) > held else 0}


def _bookable(have: int, want: int, side: int, contracts: int) -> bool:
    """May this trade be booked closed with no order? Only when the account shows Delta does not hold it: the trades'
    net differs from the account's, and booking this one moves it toward the account's without passing it. (Trades on
    both sides that net to what the account holds are all held, whatever each one's side: Delta nets them.)"""
    c, gap = int(side) * int(contracts), int(want) - int(have)
    return int(contracts) > 0 and gap != 0 and c * gap > 0 and abs(c) <= abs(gap)


def _side_unheld(have: int, want: int, side: int) -> bool:
    """Delta holds none of the trades' side this trade is on: the trades' net is on its side and the account holds
    nothing there (nothing at all, or only the other side). Closing it with a market order would then open or grow a
    position instead of closing one (Close now refuses it, unless its own stop or target has filled)."""
    sp = _split(int(have), int(want))
    return sp["unheld"] > 0 and sp["held"] == 0 and sp["unheld_side"] == _sgn(int(side))


def _match_order(have: int, want: int) -> dict | None:
    """The ONE market order on Delta that makes the account (`have`) hold what the desks' trades hold (`want`), 4 Dec
    2026: the side and size of the difference, and whether it can go reduce-only - only when it takes the position
    toward flat without passing it (with `unmanaged` alone that is close_unmanaged's order). Otherwise it opens or adds
    the contracts the trades hold and the account does not (a short the trades hold that Delta's netted position hides
    behind contracts no trade owns, as XAUTUSD's 22 since 1 Dec). None when they already match."""
    have, want = int(have), int(want)
    diff = want - have
    if not diff:
        return None
    return {"side": "buy" if diff > 0 else "sell", "size": abs(diff),
            "reduce_only": have != 0 and _sgn(diff) == -_sgn(have) and abs(diff) <= abs(have)}


def _opened(t: dict) -> float:
    return float(t.get("opened_at") or t.get("created_at") or 0)


def _held_on(positions: dict, product: Product) -> int:
    return int((positions.get(product.id) or {}).get("size") or 0)


def _book_row(desk: str, t: dict, have: int, want: int) -> dict:
    """One open trade on a product with a gap, for the page's list (books_report's `book`)."""
    legs = t.get("legs") or {}
    n, side = int(t.get("contracts") or 0), int(t["side"])
    return {"desk": desk, "id": t["_id"], "acct": t.get("acct"), "mkt": t.get("mkt"), "side": side, "contracts": n,
            "fill": t.get("fill"), "opened_at": t.get("opened_at") or t.get("created_at"), "status": t.get("status"),
            "mark": t.get("mark"), "unrealised_usd": t.get("unrealised_usd"),
            "stop": legs.get("stop") or legs.get("stop_app") or t.get("stop"),
            "target": legs.get("target") or legs.get("target_app") or t.get("target"),
            "orders_on_delta": sum(1 for k in ("stop_id", "target_id") if legs.get(k)),
            "bookable": t.get("status") == "open" and _own(t) and _bookable(have, want, side, n),
            "side_unheld": _side_unheld(have, want, side)}


async def _pid_of(db, sym: str) -> int:
    """A product's id on Delta: from a desk's cached specs, else Delta's public product read."""
    for d in DESKS.values():
        if sym in d.products:
            st = await getattr(db, d.state_coll).find_one({"_id": "state"}) or {}
            c = (st.get("products") or {}).get(sym) or {}
            if c.get("id"):
                return int(c["id"])
    return int((await D.product(sym)).id)


async def _outside_orders(db, sym: str, since: float, fresh: bool = False, pages: int = OUTSIDE_PAGES) -> list[dict]:
    """The filled orders on a product since `since` that this app did not send (no client order id starting "p5": an
    order placed by hand on Delta's site, or Delta's own), newest first, from at most `pages` pages of the history. The
    page's read is reused OUTSIDE_TTL_S (when it reached as far back, over as many pages); `fresh` (a booking) reads
    again. Raises DeltaError."""
    c = _OUTSIDE.get(_ak(sym))                      # 8 Dec 2026: the account's own order history
    if not fresh and c is not None and _now() - c["at"] < OUTSIDE_TTL_S and c["since"] <= since \
            and int(c.get("pages") or 0) >= pages:
        return c["orders"]
    since = max(since, _now() - OUTSIDE_MAX_S)
    rows = await D.order_history(await _pid_of(db, sym), since - 5, pages=pages)
    orders = [o for o in rows if not str(o.get("client_order_id") or "").startswith("p5")
              and int(o.get("filled") or 0) > 0 and float(o.get("avg_price") or 0) > 0]
    orders.sort(key=lambda o: -(o.get("at") or 0))
    _OUTSIDE[_ak(sym)] = {"at": _now(), "since": since, "orders": orders, "pages": pages}
    return orders


def _outside_for(orders: list[dict], side: int, opened: float) -> dict | None:
    """The newest of those orders that could have closed a trade of `side` opened at `opened`: on the closing side,
    placed after it opened."""
    out = "sell" if int(side) > 0 else "buy"
    c = [o for o in orders if str(o.get("side") or "").lower() == out and float(o.get("at") or 0) >= opened - 2]
    return max(c, key=lambda o: float(o.get("at") or 0)) if c else None


def _outside_view(o: dict) -> dict:
    return {k: o.get(k) for k in ("id", "side", "size", "filled", "avg_price", "commission", "at", "created_at",
                                   "reduce_only", "order_type")}


async def _maybe_book(db, row: dict, sym: str, mine: list, have: int, want: int) -> None:
    """3 Dec 2026 (night): the account holds MORE than the trades on its own side, yet a trade here may still be one
    closed on Delta - a later order opened as much again (TL-03's closes at its paper exit bought 2 BTCUSD on an account
    that held none, after a hand buy at 19:51 had closed TH-04's short, so the account read +4 against the trades' +1).
    Delta nets the product, so only evidence tells: a trade on the side whose booking moves the trades toward the account
    (_bookable) is listed, as `maybe`, only when an order on Delta not sent by this app closed that side after it opened
    (the order history's latest page: about 8 hours of the gold desks' orders). Without such an order nothing is listed
    (the gold desks' many shorts against XAUTUSD's unowned longs are not suspects)."""
    side = _sgn(want - have)
    cand = [(k, t) for k, t in mine if t.get("status") == "open" and _own(t) and int(t["side"]) == side
            and _bookable(have, want, side, int(t.get("contracts") or 0))]
    if not cand:
        return
    try:
        orders = await _outside_orders(db, sym, min(_opened(t) for _k, t in cand), pages=1)
    except Exception:                                  # noqa: BLE001 - an extra for the page
        logger.warning("[premium live] %s: Delta's order history could not be read for the page", sym, exc_info=True)
        return
    ev = {t["_id"]: o for _k, t in cand if (o := _outside_for(orders, side, _opened(t))) is not None}
    if not ev:
        return
    book = [_book_row(k, t, have, want) for k, t in mine]
    for x in book:
        x["bookable"] = bool(x["bookable"]) and x["id"] in ev
    row.update(book=book, maybe=True, outside=_outside_view(max(ev.values(), key=lambda o: float(o.get("at") or 0))))


async def _outside_read(db, sym: str, since: float, side: int) -> tuple[dict | None, bool]:
    """For the page: the newest outside order that closed trades of `side` on the product since `since`, and whether
    the order history could be read at all (None with True = read, and no order not sent by this app closed them);
    never raises."""
    try:
        o = _outside_for(await _outside_orders(db, sym, since), side, since)
    except Exception:                                  # noqa: BLE001 - an extra for the page
        logger.warning("[premium live] %s: Delta's order history could not be read for the page", sym, exc_info=True)
        return None, False
    return (None if o is None else _outside_view(o)), True


async def _outside_safe(db, sym: str, since: float, side: int) -> dict | None:
    """For the page: the newest outside order that closed trades of `side` on the product since `since`; never raises."""
    return (await _outside_read(db, sym, since, side))[0]


def _hm(t: float | None) -> str:
    return datetime.fromtimestamp(float(t), IST).strftime("%d %b %H:%M IST") if t else "an unknown time"


async def _outside_exit(db, t: dict, product: Product, orders: list | None = None) -> dict:
    """The exit of a trade closed on Delta outside this app: the newest outside order on its closing side after it
    opened (from `orders`, else read fresh), its price and its commission's share; else the price a market close would
    get now (the bid for a long, the ask for a short) and the taker fee, said so; else its last mark."""
    n, side = int(t.get("contracts") or 0), int(t["side"])
    if orders is None:
        try:
            orders = await _outside_orders(db, product.symbol, _opened(t), fresh=True)
        except Exception:                              # noqa: BLE001 - the history is a help, never a blocker
            logger.warning("[premium live] %s: Delta's order history could not be read", product.symbol, exc_info=True)
            orders = []
    o = _outside_for(orders, side, _opened(t))
    if o is not None:
        filled, px = int(o["filled"]), float(o["avg_price"])
        fee = float(o.get("commission") or 0.0) * min(n, filled) / filled
        if n > filled:                                  # a smaller order than the trade: the rest at the taker rate
            fee += _fee(px * (n - filled) * product.contract_value, product.taker_rate)
        return {"price": px, "fee": round(fee, 8), "order": _outside_view(o),
                "basis": f"Delta order {o['id']} not sent by this app ({o.get('side')} {filled} at {px:g}, "
                         f"{_hm(o.get('at'))})"}
    try:
        q = await D.ticker(product.symbol)
        px, basis = float(q["bid"] if side > 0 else q["ask"]), ("the market price when booked: no order on Delta "
                                                                "that closed it was found")
    except DeltaError:
        px, basis = float(t.get("mark") or t.get("fill") or 0.0), "its last mark: Delta could not be read"
    return {"price": px, "fee": _fee(px * n * product.contract_value, product.taker_rate), "order": None,
            "basis": basis}


def _batch_exit(o: dict | None, px_now: float, t: dict, product: Product, net_side: int) -> dict:
    """The exit of one trade in book_all_closed: ONE price for every trade on the product - the outside order that left
    Delta holding none (on the side that closes the trades' net), else the market's mid then - so trades of both sides
    book together exactly what the account realised (contracts that offset each other were never on Delta, so their
    pair's result is the same at any common price). That order's commission is shared by the trades on the side it
    closed, by contracts; the other side's trades paid none."""
    n, side = int(t.get("contracts") or 0), int(t["side"])
    if o is not None:
        filled = int(o["filled"])
        fee = float(o.get("commission") or 0.0) * min(n, filled) / filled if side == net_side else 0.0
        return {"price": float(o["avg_price"]), "fee": round(fee, 8), "order": _outside_view(o),
                "basis": f"Delta order {o['id']} not sent by this app ({o.get('side')} {filled} at "
                         f"{float(o['avg_price']):g}, {_hm(o.get('at'))}), which left Delta holding none; one price for "
                         f"every trade on {product.symbol}"}
    return {"price": px_now, "fee": _fee(px_now * n * product.contract_value, product.taker_rate) if side == net_side
            else 0.0, "order": None, "basis": f"the market's mid price when booked, one price for every trade on "
                                              f"{product.symbol}: no order on Delta that closed them was found"}


async def _in_flight(db, sym: str) -> str | None:
    """A live trade on the product being entered or closed on Delta right now (for under BOOKS_FLIGHT_S, as the page's
    "settling"): the account may not show it yet, so nothing is decided against the account until it settles. On the
    current desk's account (8 Dec 2026)."""
    now = _now()
    for d in _peers():
        async for t in getattr(db, d.trades_coll).find({"mode": "live", "product": sym,
                                                        "status": {"$in": ["entering", "closing"]}},
                                                       {"acct": 1, "status": 1, "updated_at": 1, "created_at": 1}):
            if now - float(t.get("updated_at") or t.get("created_at") or 0) < BOOKS_FLIGHT_S:
                return f"{t.get('acct')} ({d.title}) is {t.get('status')} on Delta right now"
    return None


async def _log_fix(db, doc: dict) -> None:
    """One thing the owner matched from the page, for the page's list (never read by anything that trades)."""
    coll = getattr(db, FIXES_COLL, None)
    if coll is None:
        return
    at = _now()
    if _acc():                                      # 8 Dec 2026: a sub-account's fixes name it (the original's as before;
        doc = {**doc, "subaccount": _acc()}         # "account" is the position the account held)
    try:                                            # one paper trade can be booked on two desks in the same instant
        await coll.insert_one({"_id": f"{doc.get('kind')}|{doc.get('desk') or ''}|{doc.get('id') or doc.get('product')}|"
                                      f"{at:.6f}|{os.urandom(3).hex()}", "at": at, **doc})
    except Exception:                                  # noqa: BLE001 - the action is done; only its log line failed
        logger.exception("premium live: the page's fix could not be logged")


async def _fixes(db) -> list[dict]:
    """The latest things the owner matched from the page (FIXES_SHOW_S back, at most FIXES_SHOW_N), newest first: the
    current desk's account's (8 Dec 2026; the original account's fixes carry no "subaccount")."""
    coll = getattr(db, FIXES_COLL, None)
    if coll is None:
        return []
    try:
        rows = [r async for r in coll.find({"at": {"$gte": _now() - FIXES_SHOW_S}, "subaccount": _acc() or None}).sort(
            "at", -1).limit(FIXES_SHOW_N)]
    except Exception:                                  # noqa: BLE001 - an extra for the page
        logger.warning("premium live: the page's fixes could not be read", exc_info=True)
        return []
    for r in rows:
        r.pop("_id", None)
    return rows


def _is_lev(v) -> bool:
    try:
        return int(round(float(v))) == LEVERAGE
    except (TypeError, ValueError):
        return False


async def _confirm_leverage(db, st: dict, products: dict) -> dict[str, bool]:
    """Is each of this desk's products at LEVERAGE on Delta? Going live sets it on every product the desk has then
    (_set_mode_one) and the state keeps it; a product that joins a desk already live (22 Nov 2026: ether on the bitcoin
    desk) never went through that, so it is read here before its first entry and, if Delta does not already say
    LEVERAGE, set and read back, once. A product not confirmed takes no new entry this pass (its signals wait); a
    failed call counts as a venue error, and the next pass tries again."""
    cached = st.get("products") or {}
    out: dict[str, bool] = {}
    for sym in _d().products:
        p = products.get(sym)
        if p is None:
            continue
        if _is_lev((cached.get(sym) or {}).get("leverage")):
            out[sym] = True
            continue
        try:
            got = await D.leverage(p.id)
            if not _is_lev(got):
                await D.set_leverage(p.id, LEVERAGE)
                got = await D.leverage(p.id)
        except DeltaError as exc:
            await _venue_error(db, st, f"{sym}: its leverage could not be confirmed at {LEVERAGE}x ({exc})")
            out[sym] = False
            continue
        out[sym] = _is_lev(got)
        if out[sym]:
            cached.setdefault(sym, {})["leverage"] = LEVERAGE
            st["products"] = cached
            await _set_state(db, products=cached)
            logger.info("[premium live %s] %s leverage confirmed at %sx before its first entry", _d().key, sym, LEVERAGE)
        else:
            await _set_state(db, last_error=f"{sym}: leverage reads {got}x, not {LEVERAGE}x: its signals wait",
                             last_error_at=_now())
    return out


def _near(px: float, level: float, entry: float) -> bool:
    return abs(px - level) <= max(abs(entry - level) * 0.35, 1e-9)


def _legs(legs: dict) -> dict:
    sl, tp = legs.get("stop_loss_order") or {}, legs.get("take_profit_order") or {}
    return {"stop": sl.get("stop_price"), "stop_limit": sl.get("limit_price"), "target": tp.get("stop_price")}


async def _manage_shadow(db, t: dict, paper: dict | None, desk_age: float, products: dict) -> None:
    product = products[t["product"]]
    reason, at = None, None
    if paper is None:
        gone = float(t.get("paper_missing_since") or 0)
        if not gone:
            await _set_trade(db, t["_id"], paper_missing_since=_now())
            return
        if _now() - gone > MISSING_GRACE_S:
            reason = "the paper trade disappeared"
    elif not paper.get("open"):
        reason = f"paper exit: {paper.get('reason') or 'closed'}"
        if paper.get("reason") in ("stop", "target", "be_stop", "stop_gap") and paper.get("exit"):
            at = float(paper["exit"])           # a venue bracket would have filled about there
    elif desk_age > DESK_DEAD_S:
        reason = "the paper desk stopped updating"
    if reason is None and t["status"] != "closing":
        try:
            q = await D.ticker(product.symbol)
            mark = q["bid"] if t["side"] > 0 else q["ask"]
            u = _pnl(t["side"], float(t["fill"]), mark, int(t["contracts"]), product.contract_value,
                     float(t.get("entry_fee") or 0.0))
            fields = {"mark": mark, "unrealised_usd": u}
            if paper is not None:
                fields["paper_missing_since"] = None
            await _set_trade(db, t["_id"], **fields)
        except DeltaError:
            pass
        return
    if at is None:
        try:
            q = await D.ticker(product.symbol)
            at = q["bid"] if t["side"] > 0 else q["ask"]
        except DeltaError:
            return
    ex = {"price": at, "fee": _fee(at * int(t["contracts"]) * product.contract_value, product.taker_rate), "basis": "simulated"}
    await _record_close(db, t, ex, reason or "closing", product)


# -- entries -------------------------------------------------------------------------------------------


_WAITING: dict[str, dict[str, dict]] = {}   # desk -> paper trade id -> why its copy waits (follow_all desks; memory only)


async def _enter(db, st: dict, pick: Pick, paper: dict, products: dict, busy: set, day_pnl: float,
                 desk_age: float, cache: dict | None = None, door=None) -> str:
    """Decide one new paper trade, once. Returns what happened, for the cycle's report. On a desk that follows every
    paper trade (follow_all), a copy that cannot go in yet WAITS instead (nothing is recorded, it is tried again next
    cycle, and the reason is kept in _WAITING for the page): see FOLLOW EVERY PAPER TRADE.
    `door` (30 Dec 2026, None in every pass): the fast lane asks. Every rule here is the same, but its "no" decides
    nothing and leaves no record (the 20 s copy decides as ever), and in shadow it stops right before the order."""
    tid, mode = paper["_id"], st["mode"]
    follow = _d().follow_all
    waits = _WAITING.setdefault(_d().key, {})
    side = 1 if int(paper.get("side") or 0) > 0 else -1
    stop = float(paper.get("stop") or 0.0)
    target = float(paper["target"]) if paper.get("target") else None
    entry = float(paper.get("entry") or 0.0)
    base = {"_id": tid, "acct": pick.acct, "mkt": pick.mkt, "product": pick.product, "name": pick.name, "mode": mode,
            "side": side, "paper_entry": entry, "paper_entry_t": paper.get("entry_t"), "stop": stop, "target": target,
            "setup": paper.get("setup"), "day": _day(), "created_at": _now(), "protect": "own"}
    tg = paper.get("src") == TG.TELEGRAM              # a part of a Telegram signal (1 Jan 2027)
    if tg:
        base["signal"] = paper.get("signal")

    async def skip(why: str, **extra) -> str:
        if door is not None:
            return f"left: {why}"
        waits.pop(tid, None)
        try:
            await _tc(db).insert_one({**base, **extra, "status": "skipped", "reason": why})
        except Exception:  # noqa: BLE001 - decided by an earlier pass
            pass
        return f"skipped: {why}"

    async def hold(why: str, **extra) -> str:
        """Not yet: a follow_all desk waits and tries again next cycle; any other desk skips, as it always has."""
        if not follow or door is not None:
            return await skip(why, **extra)
        waits[tid] = {"why": why, "at": _now()}
        return f"waiting: {why}"

    cfg = _cfg(st, pick)
    if not cfg["on"]:
        # switched off by the owner (23 Nov): no new real trade. A follow_all desk keeps its open paper trades waiting,
        # so switching the strategy back on copies what is still open (as switching the desk on does).
        if not paper.get("open"):
            return await skip("closed on paper while this strategy was switched off")
        return await hold("this strategy is switched off: no new real trade until it is switched on")
    lag = _now() - float(paper.get("entry_t") or 0)
    if not paper.get("open"):
        return await skip("over before it could be taken" if tg else "closed on paper before it could be copied")
    if tg and lag > TG.LATE_S:
        return await skip(f"not in within {TG.LATE_S // 60} minutes of its entry price"
                          + (f": {waits[tid]['why']}" if tid in waits else ""))
    if not follow and lag > _d().max_lag_s:
        return await skip(f"seen {lag / 60:.0f} min after its entry (limit {_d().max_lag_s // 60})", lag_s=round(lag))
    guard = follow and stop <= 0 and entry > 0       # no stop on paper: the copy carries a protective one (19 Nov)
    if (stop <= 0 and not guard) or entry <= 0:
        return await skip("no stop on the paper trade")
    if not follow and day_pnl <= -_d().daily_stop_usd:    # a follow_all desk has no daily stop (the owner, 19 Nov)
        return await skip(f"daily loss stop reached ({day_pnl:+.2f} USD today)")
    if tg and desk_age > TG.READER_STALE_S:
        return await hold("the reader of the channels is silent")
    if desk_age > DESK_STALE_S:
        who = {GOLD_H1: "the Gold Desk", GOLD_SF: "the Gold Desk's Strategy Factory tab"}.get(paper.get("src"),
                                                                                           "the paper desk")
        return await hold(f"{who} has not updated for over 20 minutes")
    product = products[pick.product]
    if mode == "live" and pick.product in busy:
        return await hold(f"{pick.product} holds an older trade whose one bracket covers the whole position")
    cache = {} if cache is None else cache          # one cycle's quotes (and a failed wallet read), shared by its entries
    try:
        q = cache.get(("quote", product.symbol)) or await D.ticker(product.symbol)
    except DeltaError as exc:
        return await hold(f"no quote ({exc})")
    cache[("quote", product.symbol)] = q
    px = q["ask"] if side > 0 else q["bid"]
    most = MAX_STOP_FRAC
    if tg:
        most = TG.stop_share(product.maintenance_pct, LEVERAGE, MAX_STOP_FRAC)
        if q["ask"] - q["bid"] > TG.SPREAD_MAX * px:
            return await hold(f"the buyers' price {q['bid']} and the sellers' {q['ask']} are too far apart", price=px)
        if paper.get("limit") and side * (px - float(paper["limit"])) > 0:
            return await hold(f"price {px} is already more than half way to the first target", price=px)
    if guard:
        stop = round(px * (1 - GUARD_STOP_FRAC) if side > 0 else px * (1 + GUARD_STOP_FRAC), 6 if px >= 0.01 else 12)
        base.update(stop=stop, paper_stop=None, guard_stop=True)
    elif follow and side * (px - stop) > most * px:
        # with no cap on what one contract may lose, the liquidation distance is the limit: pulled in to 7%
        base.update(paper_stop=stop, stop_capped=True)
        stop = round(px * (1 - most) if side > 0 else px * (1 + most), 6 if px >= 0.01 else 12)
        base["stop"] = stop
    lo, hi = (stop, target if target else math.inf) if side > 0 else (target if target else 0.0, stop)
    if follow:
        # however late, however far: only the price must still sit inside both levels, with room for the fill
        pad = max(FOLLOW_PAD_TICKS * product.tick, FOLLOW_PAD_FRAC * abs((px if guard else entry) - stop))
        if tg:          # toward its target a signal has its own limit (above): a far stop must not rule out a near target
            near = FOLLOW_PAD_TICKS * product.tick
            if not (lo + pad < px < hi - near if side > 0 else lo + near < px < hi - pad):
                return await hold(f"price {px} is too near the stop loss or the target", price=px)
        elif not lo + pad < px < hi - pad:
            return await hold(f"price {px} is not inside the stop and the target with room to fill "
                              f"({pad:.2f} from each)", price=px)
    else:
        if not lo < px < hi:
            return await skip(f"price {px} is no longer between the stop and the target", price=px)
        if abs(px - entry) > DRIFT_FRAC * abs(entry - stop):
            return await skip(f"price moved {abs(px - entry) / abs(entry - stop):.0%} of the risk away from the paper "
                              "entry", price=px)
    if follow:
        base["late_s"] = round(lag)
    sizing = _sizing(st)
    one = abs(px - stop) * product.contract_value           # what a single contract loses at the stop
    lots = cfg["contracts"]
    if tg:                      # its size was worked out for the whole signal and shared out over the targets
        lots = by_risk = int(paper.get("contracts") or 0)
        risk = one * by_risk if by_risk else _risk(st)
    elif sizing == "min":       # the strategy's own lots: one contract (the smallest order) unless the owner chose more
        #                         (23 Nov); the desk's own risk caps it, except on a follow_all desk (19 Nov)
        if one * lots > _d().risk_usd and not follow:
            what = "one contract" if lots == 1 else f"{lots} contracts"
            return await skip(f"{what} would lose ${one * lots:.2f} at its stop, more than the ${_d().risk_usd:.2f} cap "
                              "a trade", price=px)
        risk, by_risk = one * lots, lots
    else:
        risk = _risk(st)
        by_risk = math.floor(risk / one)
    by_cap = math.floor(MAX_NOTIONAL_USD / (px * product.contract_value))
    contracts = min(by_risk, by_cap)
    if contracts < 1:
        why = (f"one contract would lose ${one:.2f} at its stop, more than the ${risk:.2f} a trade you set" if by_risk < 1
               else "under one contract within the notional cap")
        return await skip(why, price=px)
    notional = contracts * product.contract_value * px
    plan = {"price": px, "contracts": contracts, "risk_usd": round(one * contracts, 6), "risk_set_usd": round(risk, 6),
            "sizing": sizing, "notional_usd": round(notional, 2), "margin_usd": round(notional / LEVERAGE, 2),
            "capped": by_cap < by_risk, "lots": lots if sizing == "min" else None}

    if mode == "shadow":
        waits.pop(tid, None)
        fee = _fee(notional, product.taker_rate)
        await _tc(db).insert_one({**base, "status": "open", "plan": plan, "contracts": contracts, "fill": px,
                                               "entry_fee": round(fee, 6), "opened_at": _now(), "unrealised_usd": -fee})
        return f"shadow entry: {contracts} {pick.product} at {px}"

    if _venue_full(product.symbol):
        # Delta refused an order here for its 100-order limit and no trade on the product has closed since (25 Nov):
        # skipped and recorded without sending; the desk stays on
        return await skip(f"{VENUE_FULL} on {product.symbol}", price=px)
    if cache.get("wallet_down"):                     # already failed this cycle: one venue error a cycle, not one a copy
        return await hold("could not read the wallet")
    w = cache.get("wallet")
    if w is None:                                    # read once a pass; each entry then takes its margin off it
        try:
            w = dict(await D.wallet())
        except DeltaError as exc:
            cache["wallet_down"] = True
            await _venue_error(db, st, f"wallet read failed ({exc})")
            return await hold("could not read the wallet")
        cache["wallet"] = w
    if w["available"] < plan["margin_usd"] * MARGIN_BUFFER:
        return await hold(f"not enough free balance (${w['available']:.2f} for ${plan['margin_usd']:.2f} of margin)")
    if door is not None and not door.go(base, plan):         # its marks go on the record; shadow: no order
        return "shadow"
    waits.pop(tid, None)
    w["available"] -= plan["margin_usd"]
    await _tc(db).insert_one({**base, "status": "entering", "plan": plan, "contracts": contracts})
    if door is not None:
        door.sent_at = _now()
    try:
        o = await D.market(product.id, contracts, _side(side), client_order_id=_cid(tid))
    except DeltaError as exc:
        if exc.ambiguous:
            # the order may have filled: it stays "entering", and the next cycles ask Delta for it by its client id
            await _set_trade(db, tid, reason=f"entry answer lost ({exc}); checking the account")
            await _venue_error(db, st, f"{pick.acct}: entry answer lost ({exc})")
            return f"error: entry answer lost ({exc})"
        if _cap_refusal(exc):
            # Delta's 100 open orders on the product (25 Nov): skipped and recorded, not a venue error; the desk stays on
            _FULL[_ak(product.symbol)] = _now()
            await _set_trade(db, tid, status="skipped", reason=f"{VENUE_FULL} on {product.symbol}", adoptable=False)
            logger.warning("[premium live %s] %s: %s on %s, skipped", _d().key, pick.acct, VENUE_FULL, product.symbol)
            return f"skipped: {VENUE_FULL}"
        await _set_trade(db, tid, status="error", reason=f"entry refused: {exc}", adoptable=False)
        await _venue_error(db, st, f"{pick.acct}: entry refused ({exc})")
        return f"error: entry refused ({exc})"
    if o["filled"] < 1:
        await _set_trade(db, tid, status="skipped", reason="the market order did not fill", entry_order=o)
        return "skipped: not filled"
    fill = float(o["avg_price"] or px)
    await _set_trade(db, tid, contracts=o["filled"], fill=fill, entry_fee=float(o.get("commission") or 0.0), entry_order=o,
                     opened_at=_now())
    try:
        await _place_legs(db, tid, product, side, int(o["filled"]), fill, stop, target)
    except DeltaError as exc:
        if _cap_refusal(exc):
            # Delta's 100 open orders on the product were full by the time its stop went in (25 Nov): out at once,
            # as ever (never unprotected), and the desk stays on
            t = await _tc(db).find_one({"_id": tid})
            done = await _close_own(db, st, t, product, f"closed at once: {VENUE_FULL} on {product.symbol}, no room "
                                                        "for its stop", {})
            _FULL[_ak(product.symbol)] = _now()
            logger.warning("[premium live %s] %s: %s, no room for its stop; closed at once", _d().key, pick.acct,
                           VENUE_FULL)
            return f"skipped: {VENUE_FULL}, no room for its stop; " + ("closed at once" if done else
                                                                      "the close is retried every cycle")
        # never left unprotected: out at once, and the desk stops until someone looks
        await _switch_off(db, st, f"{pick.acct} {pick.product}: its stop or target was refused ({exc}); the trade was closed")
        t = await _tc(db).find_one({"_id": tid})
        done = await _close_own(db, st, t, product, f"stop or target refused, closed at once: {exc}", {})
        return f"error: stop or target refused ({exc}); " + ("closed at once" if done else "the close is retried every cycle")
    await _set_trade(db, tid, status="open", unrealised_usd=-float(o.get("commission") or 0.0))
    st["errors_in_row"] = 0
    await _set_state(db, errors_in_row=0)
    return f"live entry: {o['filled']} {pick.product} at {fill}"


# -- the cycle -----------------------------------------------------------------------------------------

_LOCKS: dict[str, asyncio.Lock] = {k: asyncio.Lock() for k in DESKS}
# 30 Dec 2026: the fast lane's door (fast_door.py): signals the moment a minute ends, beside this 20 s copy. None until a
# desk's own `fast` setting is switched from off: then every pass is exactly what it was. A desk where the lane has
# traded keeps `fast_used` in its state, so its trades find their paper rows after a restart too.
_DOOR = None
LANE_ONLY = "the fast lane was first and its paper trade never came"


def _entries_blocked() -> bool:
    """True inside the manage-only pass Main Control runs while this module is OFF and a trade is still open."""
    try:
        from app.services import desk_switches
        return bool(desk_switches.entries_blocked())
    except Exception:  # noqa: BLE001 - never let the switch stop a pass that manages real trades
        return False


async def _cycle_one() -> dict:
    """One pass of the current desk."""
    db = _db()
    if db is None:
        return {"error": "the paper desk's database is not configured on this server"}
    async with _LOCKS[_d().key]:
        st = await _state(db)
        await _set_state(db, last_cycle_at=_now())
        _CONVERTED[_d().key] = 0                    # targets handed to this server this pass (25 Nov)
        out: dict = {"mode": st["mode"], "managed": [], "entered": []}
        # Main Control OFF with a trade still open somewhere: this pass only manages, like mode off (see MAIN CONTROL)
        blocked = _entries_blocked()
        if blocked:
            out["main_control"] = "off: managing open trades only"
        open_rows = [t async for t in _tc(db).find({"status": {"$in": list(OPEN_STATUSES)}})]
        if (st["mode"] == "off" or blocked) and not open_rows:
            return out
        if TG.on(_d().key):
            await TG.prepare(db, st, open_rows)             # 1 Jan 2027: its signals' coins join its products
        try:
            products = await _products(db, st, {t["product"] for t in open_rows})
        except DeltaError as exc:
            await _venue_error(db, st, f"product specs unavailable ({exc})")
            return {**out, "error": str(exc)}
        desk_age = await _desk_age(db)
        since, held = float(st.get("since") or _now()), [t["_id"] for t in open_rows]
        follow = _d().follow_all
        waits = _WAITING.setdefault(_d().key, {})
        want = held + [i for i in waits if i not in held]   # a waiting copy is read even once it closes on paper
        lane = None
        if _DOOR is not None or st.get("fast_used"):        # 30 Dec 2026: the fast lane may trade, or has traded, here
            from app.services import fast_door as lane
            want += [t["fast"]["alias"] for t in open_rows if (t.get("fast") or {}).get("alias")]
        paper = await _paper(db, since, want)
        h1_age, h1_ok = float("inf"), True                 # the Gold Desk's H1 positions: the second source
        if _h1_picks() or any(is_h1(i) for i in want):
            try:
                paper.update(await _paper_h1(since, want))
                h1_age = await _h1_age()
            except Exception as exc:  # noqa: BLE001 - its trades wait for the next good read, never closed for this
                h1_ok = False
                out["gold_desk"] = f"the Gold Desk's H1 positions could not be read ({str(exc)[:120]}): its trades wait"
                logger.warning("[premium live] the Gold Desk's H1 positions could not be read", exc_info=True)
        sf_age, sf_ok = float("inf"), True                 # the Gold Desk's Strategy Factory tab: the third source
        if _sf_picks() or any(is_sf(i) for i in want):
            try:
                paper.update(await _paper_sf(since, want))
                sf_age = await _sf_age()
            except Exception as exc:  # noqa: BLE001 - its trades wait for the next good read, never closed for this
                sf_ok = False
                out["factory"] = (f"the Gold Desk's Strategy Factory positions could not be read ({str(exc)[:120]}): "
                                  "its trades wait")
                logger.warning("[premium live] the Gold Desk's Strategy Factory positions could not be read", exc_info=True)

        tg_age, tg_ok = float("inf"), True                 # the Telegram channels' signals: the fourth source
        if TG.on(_d().key):
            try:
                paper.update(await TG.papers(db, st, products, since, held))
                tg_age = await TG.age(db)
            except Exception as exc:  # noqa: BLE001 - its trades wait for the next good read, never closed for this
                tg_ok = False
                out["telegram"] = f"the channels' signals could not be read ({str(exc)[:120]}): its trades wait"
                logger.warning("[premium live %s] the channels' signals could not be read", _d().key, exc_info=True)

        if lane is not None:                                # a row whose signal the lane took is that trade's paper row
            try:
                await lane.rows(db, paper)
            except Exception:  # noqa: BLE001 - nothing new this pass (it could be a second order); the open ones are managed
                blocked, sf_ok = True, False
                logger.warning("[premium live %s] the fast lane's trades could not be read", _d().key, exc_info=True)

        def unread(i: str) -> bool:                         # a source that could not be read this pass
            return (is_h1(i) and not h1_ok) or (is_sf(i) and not sf_ok) or (TG.is_tg(i) and not tg_ok)

        def age_of(i: str, src: str | None = None) -> float:
            if TG.is_tg(i):                                 # a silent reader opens nothing (src given) and closes nothing
                return tg_age if src else 0.0
            if is_h1(i) or src == GOLD_H1:
                return h1_age
            return sf_age if (is_sf(i) or src == GOLD_SF) else desk_age
        live_rows = [t for t in open_rows if t.get("mode") == "live"]
        positions: dict | None = None
        resting: dict | None = {}
        if st["mode"] == "live" or live_rows:
            try:
                positions = await D.positions()
            except DeltaError as exc:
                await _venue_error(db, st, f"positions unavailable ({exc})")
                positions = None
            else:
                await _venue_ok(db, st)                     # errors count only in a row
            if positions is not None and _now() - float(st.get("wallet_at") or 0) > 300:
                try:
                    await _set_state(db, wallet=await D.wallet(), wallet_at=_now())
                except DeltaError:
                    pass
            try:                                            # the resting legs of the trades that carry their own
                for sym in sorted({t["product"] for t in live_rows if _own(t)}):
                    resting[sym] = await D.open_orders(products[sym].id)
            except DeltaError as exc:
                await _venue_error(db, st, f"resting orders unavailable ({exc})")
                resting = None
        for t0 in open_rows:
            async with _plock(t0["product"]):           # 28 Nov: the watcher may have closed it since the pass read it
                t = await _tc(db).find_one({"_id": t0["_id"]})
                if t is None or t.get("status") not in OPEN_STATUSES:
                    continue
                if unread(t["_id"]) and t.get("status") == "open":
                    # unread, not gone: a stop resting on Delta stays there, and a stop or target this server watches
                    # (25 and 28 Nov) is still watched
                    if t.get("mode") == "live" and positions is not None and resting is not None and _own(t):
                        why = await _app_exit(t, products[t["product"]])
                        if why:
                            await _close_own(db, st, t, products[t["product"]], why, resting.get(t["product"], {}))
                            out["managed"].append(t["_id"])
                    continue
                age = age_of(t["_id"])
                if t.get("mode") == "live":
                    if positions is not None:
                        await _manage_live(db, st, t, paper.get(t["_id"]), positions, products, age, resting)
                else:
                    await _manage_shadow(db, t, paper.get(t["_id"]), age, products)
                out["managed"].append(t["_id"])
        if st["mode"] == "off" or blocked or (st["mode"] == "live" and positions is None):
            return out
        decided = {t["_id"] async for t in _tc(db).find({"_id": {"$in": list(paper)}}, {"_id": 1})}
        # 25 Dec 2026: and those a strategy since deleted from this desk had already decided
        decided |= await _deleted_decided(db, [i for i in paper if i not in decided])
        books: dict[str, bool] = {}
        lev: dict[str, bool] = {}
        busy: set = set()
        if st["mode"] == "live":
            try:
                positions = await D.positions()
            except DeltaError as exc:
                await _venue_error(db, st, f"positions unavailable ({exc})")
                return out
            books = await _check_books(db, st, products, positions)
            if st["mode"] != "live":                        # the books check switched the desk off
                return out
            lev = await _confirm_leverage(db, st, products)  # a product that joined after going live (22 Nov)
            if st["mode"] != "live":
                return out
            busy = await _legacy_products(db)
        day_pnl = await _day_pnl(db, st["mode"], positions)
        for tid in [i for i in waits if i in decided or (i not in paper and not unread(i))]:
            waits.pop(tid, None)                            # decided elsewhere, or gone from the paper desk
        cache: dict = {}                                    # this pass's quotes, shared by its entries
        for tid, p in sorted(paper.items(), key=lambda kv: kv[1].get("entry_t") or 0):
            if tid in decided:
                continue
            if float(p.get("entry_t") or 0) < float(st.get("since") or 0) and not (
                    follow and (p.get("open") or tid in waits)):
                continue                    # from before the switch-on: only a follow_all desk takes it, while open
            if st["mode"] not in ("shadow", "live"):
                break
            pk = _d().pick.get((p["acct"], p["mkt"]))
            if pk is None:                      # a trade from before a re-pick: managed above, never entered again
                continue
            if p.get("src") == TG.TELEGRAM:     # the signal's own coin, not the one its desk's lots are counted in
                pk = dataclass_replace(pk, product=p["product"])
            if st["mode"] == "live" and not books.get(pk.product, False):
                continue                        # the account does not match the trades yet: wait, undecided
            if st["mode"] == "live" and not lev.get(pk.product, False):
                if follow:                      # its leverage is not confirmed yet: wait, undecided (the page says why)
                    waits[tid] = {"why": f"{pk.product}'s leverage is not yet confirmed at {LEVERAGE}x", "at": _now()}
                continue
            if ONE_TRADE_A_SIGNAL and st["mode"] == "live":
                own = await _shared_owner(db, pk, tid)  # 5 Dec 2026: one real trade a signal across the books
                if own is not None:
                    if own[1] == "takes" and follow:
                        waits[tid] = {"why": f"{_book_name(own[0])} takes it (one real trade a signal across the books "
                                             "that list this strategy)", "at": _now()}
                    continue
                if await _deleted_decided(db, [tid], peers=True):   # 25 Dec 2026: another book traded it, and its
                    continue                                        # strategy was deleted there since
            async with _plock(pk.product):             # 28 Nov: its fill and stop go in without the watcher between
                if lane is not None and lane.took(tid, p):
                    continue                            # 30 Dec 2026: the fast lane took it while this pass ran
                res = await _enter(db, st, pk, p, products, busy, day_pnl, age_of(tid, p.get("src")), cache)
            if res.startswith("waiting:"):
                out["waiting"] = out.get("waiting", 0) + 1     # counted, not listed: the loop logs only real decisions
            else:
                out["entered"].append({"id": tid, "result": res})
        return out


_PRIORITY_SENT: tuple[list[str], float] | None = None


async def _publish_priority() -> None:
    """Name the books these desks copy to the paper desk (premium_meta 'live_priority', "ACCT|MARKET"). Its bitcoin pass
    runs them first, right after it reads new candles, so their trades reach these desks minutes sooner. Written after
    a restart, when the picks change and every PRIORITY_REFRESH_S; a failure is only logged (only speed depends on it)."""
    global _PRIORITY_SENT
    books = sorted({f"{p.acct}|{p.mkt}" for d in DESKS.values() for p in d.picks if p.src == PREMIUM})
    if _PRIORITY_SENT and _PRIORITY_SENT[0] == books and _now() - _PRIORITY_SENT[1] < PRIORITY_REFRESH_S:
        return
    db = _db()
    if db is None:
        return
    try:
        await db.premium_meta.update_one({"_id": "live_priority"}, {"$set": {"books": books, "at": _now(),
                                                                             "by": "premium_live"}}, upsert=True)
        _PRIORITY_SENT = (books, _now())
    except Exception:  # noqa: BLE001
        logger.warning("[premium live] could not name the priority books to the paper desk", exc_info=True)


async def cycle(desk: str | None = None) -> dict:
    """One pass of one desk (its report), or of every desk when none is named ({desk: report})."""
    if desk is not None:
        with _use(desk):
            return await _cycle_one()
    out = {}
    db = _db()
    if db is not None:
        # 10 Dec 2026: the strategies added from the Premium Strategies page join their desks' lists first, before
        # anything below counts a desk's picks (no desk's pass runs yet)
        try:
            await _load_added(db)
        except Exception:  # noqa: BLE001 - the desks run with the lists they have; the next pass reads them again
            logger.warning("[premium live] the page-added strategies could not be read", exc_info=True)
    if db is not None and not _LOTS_SYNCED["done"]:
        # 5 Dec 2026: once for each set of shared strategies, the highest lot size any of their desks holds
        try:
            await sync_shared_lots(db)
        except Exception:  # noqa: BLE001 - the desks run at the lots they hold; the next pass tries again
            logger.warning("[premium live] the shared lot sizes could not be synced", exc_info=True)
    # 8 Dec 2026: each Delta account's hybrid products, in its own lead desk's name (the original account's as before)
    hybrid = {a: sorted(p for p in APP_STOP_PRODUCTS if db is not None
                        and any(p in d.products for d in DESKS.values() if d.account == a)) for a in _accounts()}
    for acct, syms in hybrid.items():
        with _use(_lead(acct)):
            for sym in syms:
                # 28 Nov: a safety stop that filled is booked before any desk acts on the product (its position is gone)
                try:
                    await _safety(db, sym, maintain=False)
                except Exception:  # noqa: BLE001 - the desks still run; their books check sees any mismatch
                    logger.warning("[premium live] %s: the safety stop could not be checked", sym, exc_info=True)
    for key in DESKS:
        try:
            with _use(key):
                out[key] = await _cycle_one()
        except Exception as exc:  # noqa: BLE001 - one desk's failure must not stop the other
            logger.warning("[premium live %s] cycle failed", key, exc_info=True)
            out[key] = {"error": f"cycle failed: {exc}"}
    for acct, syms in hybrid.items():
        with _use(_lead(acct)):
            for sym in syms:
                # 28 Nov: the resting stops onto the trades nearest to being stopped, then the safety stop where they
                # now say
                try:
                    await _rotate(db, sym)
                    await _safety(db, sym)
                except Exception:  # noqa: BLE001 - the watcher still watches every stop; next cycle tries again
                    logger.warning("[premium live] %s: the rotation or the safety stop failed", sym, exc_info=True)
    await _publish_priority()
    return out


async def loop() -> None:
    """Every TICK_S seconds, around the clock, every desk in turn. Started by the premium routes' startup hook.

    Through Main Control's gate: ON runs the pass as always; OFF with a trade open runs it manage-only; OFF and flat
    skips it (an empty report). The gate fails open: a switch it cannot read counts as ON, and a gate that cannot even
    be loaded leaves the loop running ungated rather than leaving open trades unmanaged."""
    try:
        from app.services import desk_switches
        gate = desk_switches.gated
    except Exception:  # noqa: BLE001
        logger.exception("[premium live] Main Control unavailable: the desks run without its switch")
        gate = None
    await asyncio.sleep(60)
    while True:
        try:
            r = await (gate(MODULE, cycle) if gate is not None else cycle())
            for key, rep_ in r.items():
                if rep_.get("entered") or rep_.get("error"):
                    logger.info("[premium live %s] %s", key, rep_)
        except Exception:  # noqa: BLE001 - the loop must outlive any one bad cycle
            logger.warning("[premium live] cycle failed", exc_info=True)
        await asyncio.sleep(TICK_S)


# -- the owner's controls ------------------------------------------------------------------------------


def _pin_ok(pin: str | None) -> bool | None:
    """True / False, or None when no PIN is set on the server."""
    s = DR.secrets()
    want, salt = s.get("LIVE_ARM_PIN_SHA256"), s.get("LIVE_ARM_SALT", "")
    if not want:
        return None
    got = hashlib.sha256((salt + (pin or "")).encode()).hexdigest()
    return hmac.compare_digest(got, want)


async def _check_pin(db, st: dict, pin: str | None) -> str | None:
    """None if the PIN is right; otherwise why not (wrong PINs are counted and lock it for the hour). None at once when
    no PIN is required (REQUIRE_PIN off: the owner's choice on 15 Nov)."""
    if not REQUIRE_PIN:
        return None
    fails = [f for f in (st.get("pin_fails") or []) if _now() - float(f) < 3600]
    if len(fails) >= PIN_TRIES:
        return "too many wrong PINs: locked for an hour"
    ok = _pin_ok(pin)
    if ok is None:
        return "no PIN is set on the server (the deploy script sets it)"
    if not ok:
        await _set_state(db, pin_fails=fails + [_now()])
        return f"wrong PIN ({PIN_TRIES - len(fails) - 1} tries left this hour)"
    if fails:
        await _set_state(db, pin_fails=[])
    return None


async def _holders(db, sym: str) -> list[str]:
    """The desks' open live trades on one product, as the page names them ("NJ-47 short 1"); on the current desk's
    account (8 Dec 2026)."""
    out = []
    for d in _peers():
        async for t in getattr(db, d.trades_coll).find({"mode": "live", "status": {"$in": ["open", "closing"]},
                                                        "product": sym}, {"acct": 1, "side": 1, "contracts": 1}):
            out.append(f"{t.get('acct')} {'long' if int(t['side']) > 0 else 'short'} {int(t.get('contracts') or 0)}")
    return out


async def _mismatch_why(db, sym: str, have: int, need: int) -> str:
    """Why going live is refused on one product, and the order on Delta that makes the account match. 26 Nov 2026: the
    refusal said "close it on Delta first" whatever the numbers; the account held 14 hand-bought BTCUSD beside the
    desk's own short of 1, the owner closed the whole position, and the refusal stayed (account 0, trades -1)."""
    if need == 0:
        return f"{sym}: the account holds {have:+d} contracts and the desks' trades none: close those {abs(have)} on Delta"
    diff = need - have
    names = await _holders(db, sym)
    told = f" ({', '.join(names[:6])}{', ...' if len(names) > 6 else ''})" if names else ""
    fix = f"{'buy' if diff > 0 else 'sell'} {abs(diff)} {sym} on Delta"
    if have == 0:
        return f"{sym}: the account holds none, the desks' open trades {need:+d}{told}: {fix} to put them back"
    return (f"{sym}: the account holds {have:+d} contracts, the desks' open trades {need:+d}{told}: {fix} to make them match "
            f"(closing the whole position would close the trades' own contracts too)")


async def _set_mode_one(mode: str, pin: str | None = None, confirm: str | None = None) -> dict:
    db = _db()
    if db is None:
        return {"ok": False, "why": "the paper desk's database is not configured on this server"}
    if mode not in ("off", "shadow", "live"):
        return {"ok": False, "why": f"unknown mode {mode!r}"}
    st = await _state(db)
    if mode in ("off", "shadow"):
        fields = {"mode": mode, "switched_off": None}
        if mode == "shadow" and st.get("mode") != "shadow":
            fields["since"] = _now()
        await _set_state(db, **fields)
        return {"ok": True, "mode": mode}
    why = await _check_pin(db, st, pin)
    if why:
        return {"ok": False, "why": why}
    if (confirm or "").strip().upper() != CONFIRM:
        return {"ok": False, "why": f"type {CONFIRM} to confirm real orders"}
    if not _keys_ok():
        if _acc():
            return {"ok": False, "why": f"the API keys of {ACCOUNTS[_acc()]['title']} are not set on the server (its "
                                        f"key file, {ACCOUNTS[_acc()]['secrets']})"}
        return {"ok": False, "why": "Delta API keys are not set on the server (the deploy script sets them)"}
    note = None
    if _acc():                                      # 8 Dec 2026: a sub-account desk trades its own account or none
        why, note = await _sub_guard()
        if why:
            return {"ok": False, "why": why}
    if STAYS_ON:
        r = await _arm_stays_on(db, st)
        if note:
            r.setdefault("warnings", []).append(note)
        return r
    try:
        products = await _products(db, st)
        w = await D.wallet()
        positions = await D.positions()
        lev = {}
        for sym, p in products.items():
            read = await D.leverage(p.id)
            if not _is_lev(read):        # set only when needed (24 Nov: another book may hold this product's positions)
                got = await D.set_leverage(p.id, LEVERAGE)
                read = await D.leverage(p.id) or got
            if not _is_lev(read):
                return {"ok": False, "why": f"{sym}: leverage reads {read}x, not {LEVERAGE}x"}
            lev[sym] = LEVERAGE
    except DeltaError as exc:
        return {"ok": False, "why": f"Delta refused the check: {exc}"}
    want = await _expected_net(db)
    why = [await _mismatch_why(db, sym, int((positions.get(p.id) or {}).get("size") or 0), want.get(sym, 0))
           for sym, p in products.items() if int((positions.get(p.id) or {}).get("size") or 0) != want.get(sym, 0)]
    if why:
        return {"ok": False, "why": "the account's position does not match the desks' trades, so the desk stays off: "
                                    + "; ".join(why)}
    cached = st.get("products") or {}
    for sym in lev:
        cached.setdefault(sym, {})["leverage"] = lev[sym]
    await _set_state(db, mode="live", since=_now(), armed_at=_now(), errors_in_row=0, switched_off=None,
                     mismatch_checks=0, mismatch=None, products=cached, wallet=w, wallet_at=_now())
    return {"ok": True, "mode": "live", "wallet": w, "leverage": lev}


async def _sub_guard() -> tuple[str | None, str | None]:
    """Going live on a sub-account desk (8 Dec 2026): (why it is refused, None) when its key is not its own - the
    original account's key itself, or a key that reads the same Delta account (user id) as the original account's, so
    its trades would mix with the six desks' own on one netted position; else (None, a warning or None). A user id that
    Delta does not give is a warning only (STAYS_ON: the owner decides)."""
    a = _acc()
    mine, main = DR.secrets(ACCOUNTS[a]["secrets"]), DR.secrets()
    if mine.get("DELTA_API_KEY") and mine.get("DELTA_API_KEY") == main.get("DELTA_API_KEY"):
        return (f"the key file of {ACCOUNTS[a]['title']} holds the key of the account the other desks trade: put the "
                "sub-account's own key there"), None
    try:
        uid = await _client(a).user_ids()
        base = await _client("").user_ids()
    except DeltaError as exc:
        return None, f"which Delta account the key reads could not be checked ({exc}); switched on as you asked"
    if uid and base and set(uid) & set(base):
        return (f"the key in the key file of {ACCOUNTS[a]['title']} reads Delta account {', '.join(uid)}, the account "
                "the other desks trade: put the sub-account's own key there"), None
    if not uid:
        return None, "Delta named no account for the key; switched on as you asked"
    return None, None


async def _arm_stays_on(db, st: dict) -> dict:
    """Going live under STAYS_ON (the owner, 1 Dec 2026): never refused for the account's position or for a check
    Delta did not answer - those become warnings, returned and written to the page. Leverage is still set where Delta
    lets it be; a product not confirmed at LEVERAGE takes no new entry until the cycle confirms it (_confirm_leverage),
    so nothing is ever traded at the wrong leverage."""
    warn: list[str] = []
    products: dict = {}
    w = positions = None
    lev: dict = {}
    try:
        products = await _products(db, st)
        w = await D.wallet()
        positions = await D.positions()
        for sym, p in products.items():
            read = await D.leverage(p.id)
            if not _is_lev(read):        # set only when needed (24 Nov: another book may hold this product's positions)
                got = await D.set_leverage(p.id, LEVERAGE)
                read = await D.leverage(p.id) or got
            if _is_lev(read):
                lev[sym] = LEVERAGE
            else:
                warn.append(f"{sym}: leverage reads {read}x, not {LEVERAGE}x - its new entries wait until it is")
    except DeltaError as exc:
        warn.append(f"Delta did not answer the switch-on check ({exc}); the desk checks again every cycle")
    if positions is not None:
        want = await _expected_net(db)
        for sym, p in products.items():
            have = int((positions.get(p.id) or {}).get("size") or 0)
            if have != want.get(sym, 0):
                warn.append(await _mismatch_why(db, sym, have, want.get(sym, 0)))
    cached = st.get("products") or {}
    for sym in lev:
        cached.setdefault(sym, {})["leverage"] = lev[sym]
    fields = dict(mode="live", since=_now(), armed_at=_now(), errors_in_row=0, switched_off=None, mismatch_checks=0,
                  mismatch=None, products=cached)
    if w is not None:
        fields.update(wallet=w, wallet_at=_now())
    if warn:
        fields.update(last_error="switched on by the owner, who chose to trade anyway: " + "; ".join(warn),
                      last_error_at=_now())
        logger.warning("[premium live %s] switched on despite: %s", _d().key, "; ".join(warn))
    await _set_state(db, **fields)
    st.update(fields)
    return {"ok": True, "mode": "live", "wallet": w, "leverage": lev, "warnings": warn}


async def _flatten_one(pin: str | None = None) -> dict:
    """Close every open real position this desk holds, now, and switch it off."""
    db = _db()
    if db is None:
        return {"ok": False, "why": "the paper desk's database is not configured on this server"}
    st = await _state(db)
    why = await _check_pin(db, st, pin)
    if why:
        return {"ok": False, "why": why}
    await _set_state(db, mode="off", switched_off="flattened by the owner")
    n = 0
    async for t in _tc(db).find({"status": {"$in": ["open", "entering"]}}):
        await _set_trade(db, t["_id"], status="closing", close_reason="flattened by the owner")
        n += 1
    r = await _cycle_one()
    return {"ok": True, "closing": n, "cycle": r}


async def set_mode(mode: str, pin: str | None = None, confirm: str | None = None, desk: str = "gold") -> dict:
    """Switch one desk (the gold desk unless named). Going live needs the PIN and the words REAL MONEY."""
    if desk not in DESKS:
        return {"ok": False, "why": f"unknown desk {desk!r}"}
    with _use(desk):
        return await _set_mode_one(mode, pin, confirm)


async def flatten(pin: str | None = None, desk: str = "gold") -> dict:
    """Close every open real position one desk holds (the gold desk unless named), and switch it off."""
    if desk not in DESKS:
        return {"ok": False, "why": f"unknown desk {desk!r}"}
    with _use(desk):
        return await _flatten_one(pin)


# -- one trade closed now (2 Dec 2026) --------------------------------------------------------------------------------
# The owner's ask: close some open real trades of the bitcoin desk now, and only those - Flatten closes every trade of a
# desk and switches it off. The trade is marked closing and this desk's pass closes it the way a paper exit closes one
# (_close_own): its own stop and target on Delta cancelled first, then only its own contracts closed at the market (a
# leg that filled meanwhile counts), the close recorded. The desk's switch and every strategy's own switch and lots stay
# as they are; its paper trade is never copied again (one paper trade, one real trade). It sends a real order, so it
# needs the words REAL MONEY (and the PIN when the server requires one).
OWNER_CLOSE = "closed by the owner"


async def _close_trade_one(tid, confirm: str | None = None, pin: str | None = None) -> dict:
    db = _db()
    if db is None:
        return {"ok": False, "why": "the paper desk's database is not configured on this server"}
    if str(confirm or "").strip().upper() != CONFIRM:
        return {"ok": False, "why": f"closing a real trade sends a market order to Delta: it needs the words {CONFIRM}"}
    tid = str(tid or "").strip()
    if not tid:
        return {"ok": False, "why": "which trade? Its id is missing"}
    st = await _state(db)
    why = await _check_pin(db, st, pin)
    if why:
        return {"ok": False, "why": why}
    async with _LOCKS[_d().key]:                    # no pass of this desk between the read and the mark
        t = await _tc(db).find_one({"_id": tid})
        if t is None:
            return {"ok": False, "why": f"{tid!r} is not one of this desk's trades"}
        async with _plock(t["product"]):            # nor the watcher, which closes only a trade it re-reads open
            t = await _tc(db).find_one({"_id": tid}) or t
            name, status = f"{t.get('acct')} {t.get('product')}", t.get("status")
            if status == "closed":
                return {"ok": False, "why": f"{name} is already closed ({t.get('close_reason') or 'closed'})"}
            if status == "entering":
                return {"ok": False, "why": f"{name} is still being entered on Delta: try again in a few seconds"}
            if status not in ("open", "closing"):
                return {"ok": False, "why": f"{name} is not an open trade ({status})"}
            if t.get("mode") != "live":
                return {"ok": False, "why": f"{name} is a shadow trade: nothing is held on Delta for it"}
            if not _own(t):
                return {"ok": False, "why": f"{name} is a trade from before 15 Nov whose bracket covers the whole "
                                            "position: only Flatten closes it"}
            if status == "open":
                # 3 Dec 2026: Delta holds none of this side of the trades (closed there outside this app): its market
                # order would open a position instead of closing one, so none is sent - unless its own stop or target
                # filled (then the close below books that fill and sends nothing). The owner books it closed instead.
                try:
                    product = (await _products(db, st, {t["product"]}))[t["product"]]
                    have = _held_on(await D.positions(), product)
                except (DeltaError, KeyError) as exc:
                    return {"ok": False, "why": f"Delta did not answer the check of the account ({exc}): nothing was "
                                                "sent; try again"}
                want = (await _expected_net(db)).get(t["product"], 0)
                if _side_unheld(have, want, int(t["side"])):
                    legs = t.get("legs") or {}
                    filled = False
                    for k in ("stop", "target"):
                        if legs.get(f"{k}_id"):
                            kind, _o = await _leg(product, legs[f"{k}_id"], {})
                            filled = filled or kind == "filled"
                    if not filled:
                        return {"ok": False, "not_held": True, "account": have, "trades": want,
                                "why": f"Delta does not hold {name} any more: the account holds {have:+d} "
                                       f"{t.get('product')} and the desks' open trades come to {want:+d}, so it was closed "
                                       "on Delta outside this app. A market order now would open a new position instead "
                                       "of closing it, so none was sent. Book it closed here instead (no order is sent; "
                                       "its stop and target on Delta are cancelled)."}
            already = status == "closing"           # being closed already (its own reason kept): only tried again
            if not already:
                await _set_trade(db, tid, status="closing", close_reason=OWNER_CLOSE)
    logger.info("[premium live %s] %s: %s", _d().key, name, "closing, tried again on the owner's ask" if already
                else OWNER_CLOSE)
    try:
        cyc = await _cycle_one()
    except Exception as exc:  # noqa: BLE001 - it is marked closing: every pass of the loop closes it
        logger.warning("[premium live %s] the pass closing %s failed", _d().key, name, exc_info=True)
        cyc = {"error": f"the pass failed: {exc}"[:300]}
    t = await _tc(db).find_one({"_id": tid}) or {}
    done = t.get("status") == "closed"
    return {"ok": True, "id": tid, "acct": t.get("acct"), "product": t.get("product"), "status": t.get("status"),
            "closed": done, "already_closing": already, "exit_price": t.get("exit_price"), "pnl_usd": t.get("pnl_usd"),
            "close_reason": t.get("close_reason"),
            **({} if done else {"note": f"Delta did not confirm the close in this pass: it stays closing and every "
                                        f"pass (each {TICK_S} s) tries again"}),
            "cycle": cyc}


async def close_trade(tid, confirm: str | None = None, pin: str | None = None, desk: str = "gold") -> dict:
    """Close one open real trade of one desk (the gold desk unless named) now, at the market, after cancelling its own
    stop and target on Delta. Needs confirm=REAL MONEY (and the PIN when one is required). Nothing else changes."""
    if desk not in DESKS:
        return {"ok": False, "why": f"unknown desk {desk!r}"}
    with _use(desk):
        return await _close_trade_one(tid, confirm, pin)


# -- matching the account from the page (3 Dec 2026; see the module docstring) ------------------------------------------
def _refuse(why: str, **extra) -> dict:
    return {"ok": False, "why": why, **extra}


async def _legs_settled(product: Product, legs: dict) -> str | None:
    """A trade's own stop and target on Delta, read and then cancelled (they are not reduce-only: one left resting could
    open a position nobody holds). None when both are gone; else why not (a leg that filled means the account moved,
    and the desk's next pass books that close itself)."""
    for cancel in (False, True):                    # all read first, so a filled leg stops it before anything changes
        for k in ("stop", "target"):
            oid = legs.get(f"{k}_id")
            if not oid:
                continue
            kind, o = await (_cancel_leg(product, oid) if cancel else _leg(product, oid, {}))
            if kind == "filled":
                return (f"its {k} on Delta has filled ({o.get('filled')} at {o.get('avg_price')}): the desk books that "
                        "close itself at its next check, and the account has moved - look at the caution again")
            if kind == "unknown" or (cancel and kind != "cancelled"):
                return f"its {k} on Delta could not be {'cancelled' if cancel else 'read'}: try again in a minute"
    return None


async def _book_closed_one(tid, confirm: str | None = None, pin: str | None = None) -> dict:
    db = _db()
    if db is None:
        return _refuse("the paper desk's database is not configured on this server")
    if str(confirm or "").strip().upper() != CONFIRM:
        return _refuse(f"booking a real trade closed cancels its own stop and target on Delta: it needs the words {CONFIRM}")
    tid = str(tid or "").strip()
    if not tid:
        return _refuse("which trade? Its id is missing")
    st = await _state(db)
    why = await _check_pin(db, st, pin)
    if why:
        return _refuse(why)
    async with _LOCKS[_d().key]:                    # no pass of this desk between the checks and the booking
        t = await _tc(db).find_one({"_id": tid})
        if t is None:
            return _refuse(f"{tid!r} is not one of this desk's trades")
        sym = str(t.get("product") or "")
        async with _plock(sym):                     # nor any desk's pass, entry or the watcher on this product
            t = await _tc(db).find_one({"_id": tid}) or t
            name, status = f"{t.get('acct')} {sym}", t.get("status")
            if status == "closed":
                return _refuse(f"{name} is already closed ({t.get('close_reason') or 'closed'})")
            if status != "open":
                return _refuse(f"{name} is {status} on Delta right now: only an open trade is booked closed here; "
                               "try again in a minute")
            if t.get("mode") != "live":
                return _refuse(f"{name} is a shadow trade: nothing was ever held on Delta for it")
            if not _own(t):
                return _refuse(f"{name} is a trade from before 15 Nov whose bracket covers the whole position: only "
                               "Flatten closes it")
            busy = await _in_flight(db, sym)
            if busy:
                return _refuse(f"{busy}, so the account may not show it yet: nothing was booked; try again in a minute")
            try:
                product = (await _products(db, st, {sym}))[sym]
                have = _held_on(await D.positions(), product)
            except (DeltaError, KeyError) as exc:
                return _refuse(f"Delta did not answer the check of the account ({exc}): nothing was booked")
            want = (await _expected_net(db)).get(sym, 0)
            n, side = int(t.get("contracts") or 0), int(t["side"])
            if not _bookable(have, want, side, n):
                return _refuse(f"Delta still holds {name} as far as the account shows: it holds {have:+d} {sym} and the "
                               f"desks' open trades come to {want:+d}, so booking this {'long' if side > 0 else 'short'} "
                               f"of {n} closed here would leave {side * n:+d} on Delta that no trade manages. Close now "
                               "closes it on Delta as well.", held=True, account=have, trades=want)
            why = await _legs_settled(product, t.get("legs") or {})
            if why:
                return _refuse(f"{name}: {why}. Nothing was booked.")
            ex = await _outside_exit(db, t, product)
            await _record_close(db, t, ex, OUTSIDE_CLOSE, product)
            await _set_trade(db, tid, booked_here={"at": _now(), "account": have, "trades": want,
                                                   "order": ex.get("order")})
            _GAP_SEEN.pop(_ak(tid), None)
            _WATCH_ROWS["at"] = 0.0                 # the watcher reads the open trades again
            t = await _tc(db).find_one({"_id": tid}) or t
    _books_c()["at"] = 0.0                          # the page's caution reads the account again
    await _log_fix(db, {"kind": "booked", "desk": _d().key, "title": _d().title, "id": tid, "acct": t.get("acct"),
                        "mkt": t.get("mkt"), "product": sym, "side": side, "contracts": n, "fill": t.get("fill"),
                        "opened_at": t.get("opened_at"), "exit_price": t.get("exit_price"), "fees": t.get("fees"),
                        "pnl_usd": t.get("pnl_usd"), "basis": ex.get("basis"),
                        "order_id": (ex.get("order") or {}).get("id"), "account": have, "trades": want})
    logger.warning("[premium live %s] %s booked closed with no order (%s): exit %s from %s; account %+d, trades %+d",
                   _d().key, name, OUTSIDE_CLOSE, t.get("exit_price"), ex.get("basis"), have, want)
    return {"ok": True, "closed": True, "id": tid, "acct": t.get("acct"), "product": sym, "side": side, "contracts": n,
            "exit_price": t.get("exit_price"), "pnl_usd": t.get("pnl_usd"), "basis": ex.get("basis"),
            "close_reason": OUTSIDE_CLOSE, "account": have, "trades": want}


async def book_closed(tid, confirm: str | None = None, pin: str | None = None, desk: str = "gold") -> dict:
    """Book one open real trade of one desk closed with NO order, because Delta no longer holds it (closed there outside
    this app): its own stop and target on Delta cancelled first, its exit the outside order that closed it (else the
    market price then). Refused unless the account, read again, shows Delta does not hold it. Needs confirm=REAL MONEY
    (and the PIN when one is required). No switch changes."""
    if desk not in DESKS:
        return _refuse(f"unknown desk {desk!r}")
    with _use(desk):
        return await _book_closed_one(tid, confirm, pin)


async def book_all_closed(product, confirm: str | None = None, pin: str | None = None, desk: str | None = None) -> dict:
    """See _book_all_closed; `desk` names its Delta account (8 Dec 2026; the original account's desks when none is)."""
    if desk is not None:
        if desk not in DESKS:
            return _refuse(f"unknown desk {desk!r}")
        with _use(_lead(DESKS[desk].account)):
            return await _book_all_closed(product, confirm, pin)
    with _use(_lead("")):
        return await _book_all_closed(product, confirm, pin)


async def _book_all_closed(product, confirm: str | None = None, pin: str | None = None) -> dict:
    """Delta holds NOTHING on a product while trades here are open on it: every one of them, on every desk, was closed
    on Delta outside this app, so all are booked closed with no order - each one's own stop and target on Delta
    cancelled first, its exit the outside order that closed its side (else the market price then). Booking one at a time
    can stall when trades of both sides are open (one could pass the account's net); booking them all cannot. Refused
    unless the account holds nothing on the product while the trades' net is not zero, read again before each desk's
    turn; it stops at the first change. Needs confirm=REAL MONEY (and the PIN when one is required)."""
    db = _db()
    if db is None:
        return _refuse("the paper desk's database is not configured on this server")
    sym = str(product or "").strip().upper()
    if not any(sym in d.products for d in _peers()):
        return _refuse(f"{product!r} is not a product these desks trade")
    if str(confirm or "").strip().upper() != CONFIRM:
        return _refuse(f"booking real trades closed cancels their own stops and targets on Delta: it needs the words "
                       f"{CONFIRM}")
    with _use(_owner(sym)):
        st = await _state(db)
        why = await _check_pin(db, st, pin)
        if why:
            return _refuse(why)
        async with _plock(sym):
            busy = await _in_flight(db, sym)
            if busy:
                return _refuse(f"{busy}, so the account may not show it yet: nothing was booked; try again in a minute")
            try:
                prod = (await _products(db, st, {sym}))[sym]
                have = _held_on(await D.positions(), prod)
            except (DeltaError, KeyError) as exc:
                return _refuse(f"Delta did not answer the check of the account ({exc}): nothing was booked")
            want = (await _expected_net(db)).get(sym, 0)
            if have != 0 or want == 0:
                return _refuse(f"the account holds {have:+d} {sym} and the desks' open trades come to {want:+d}: booking "
                               "them all is only for a product Delta holds nothing of while the trades say otherwise; "
                               "book the trades one at a time", account=have, trades=want)
            first = min([_opened(t) for d in _peers() async for t in getattr(db, d.trades_coll).find(
                {"mode": "live", "product": sym, "status": "open"}, {"opened_at": 1, "created_at": 1})] or [_now()])
    net_side = _sgn(want)                            # the side whose contracts the outside order closed
    try:
        o = _outside_for(await _outside_orders(db, sym, first, fresh=True), net_side, first)
    except Exception:                                # noqa: BLE001 - the history is a help, never a blocker
        logger.warning("[premium live] %s: Delta's order history could not be read", sym, exc_info=True)
        o = None
    px_now = 0.0
    if o is None:                                    # no such order found: the market's mid, one price for them all
        try:
            q = await D.ticker(sym)
            px_now = (float(q["bid"]) + float(q["ask"])) / 2
        except DeltaError as exc:
            return _refuse(f"no order on Delta that closed them was found and no price could be read ({exc}): nothing "
                           "was booked")
    booked: list[dict] = []
    stopped: str | None = None
    for k in [d.key for d in _peers()]:             # 8 Dec 2026: the desks on this account
        if stopped:
            break
        with _use(k):
            async with _LOCKS[k]:                   # the order every pass takes them in: the desk, then the product
                async with _plock(sym):
                    rows = sorted([t async for t in _tc(db).find({"mode": "live", "product": sym, "status": "open"})],
                                  key=_opened)
                    if not rows:
                        continue
                    st = await _state(db)
                    try:
                        prod = (await _products(db, st, {sym}))[sym]
                        now_have = _held_on(await D.positions(), prod)
                    except (DeltaError, KeyError) as exc:
                        stopped = f"Delta did not answer the check of the account ({exc})"
                        break
                    if now_have != 0:
                        stopped = f"the account now holds {now_have:+d} {sym}"
                        break
                    for t in rows:
                        name = f"{t.get('acct')} {sym} ({_d().title})"
                        if not _own(t):
                            stopped = f"{name} is a trade from before 15 Nov: only Flatten closes it"
                            break
                        why = await _legs_settled(prod, t.get("legs") or {})
                        if why:
                            stopped = f"{name}: {why}"
                            break
                        ex = _batch_exit(o, px_now, t, prod, net_side)
                        await _record_close(db, t, ex, OUTSIDE_CLOSE, prod)
                        await _set_trade(db, t["_id"], booked_here={"at": _now(), "account": 0, "trades": want,
                                                                    "all": True, "order": ex.get("order")})
                        _GAP_SEEN.pop(_ak(t["_id"]), None)
                        t = await _tc(db).find_one({"_id": t["_id"]}) or t
                        b = {"kind": "booked", "desk": k, "title": _d().title, "id": t["_id"], "acct": t.get("acct"),
                             "mkt": t.get("mkt"), "product": sym, "side": int(t["side"]),
                             "contracts": int(t.get("contracts") or 0), "fill": t.get("fill"),
                             "opened_at": t.get("opened_at"), "exit_price": t.get("exit_price"), "fees": t.get("fees"),
                             "pnl_usd": t.get("pnl_usd"), "basis": ex.get("basis"),
                             "order_id": (ex.get("order") or {}).get("id"), "account": 0, "trades": want, "all": True}
                        booked.append(b)
                        await _log_fix(db, b)
                    _WATCH_ROWS["at"] = 0.0
    _books_c()["at"] = 0.0
    logger.warning("[premium live] %s: Delta held none; %d trades booked closed with no order%s", sym, len(booked),
                   f"; stopped: {stopped}" if stopped else "")
    return {"ok": bool(booked) or not stopped, "product": sym, "booked": booked, "n": len(booked),
            "pnl_usd": round(sum(float(b.get("pnl_usd") or 0) for b in booked), 4), "stopped": stopped,
            **({"why": f"stopped: {stopped}"} if stopped else {})}


async def close_unmanaged(product, size, confirm: str | None = None, pin: str | None = None,
                          desk: str | None = None) -> dict:
    """See _close_unmanaged; `desk` names its Delta account (8 Dec 2026; the original account's desks when none is)."""
    if desk is not None:
        if desk not in DESKS:
            return _refuse(f"unknown desk {desk!r}")
        with _use(_lead(DESKS[desk].account)):
            return await _close_unmanaged(product, size, confirm, pin)
    with _use(_lead("")):
        return await _close_unmanaged(product, size, confirm, pin)


async def _close_unmanaged(product, size, confirm: str | None = None, pin: str | None = None) -> dict:
    """Close on Delta `size` contracts of a product that no trade of these desks owns: ONE reduce-only market order (so
    it can only take the position toward flat, never open or flip one), never more than the account holds beyond every
    desk's open trades at that moment, read again first under the product's lock. No trade, switch or P&L here changes:
    those contracts were nobody's. Needs confirm=REAL MONEY (and the PIN when one is required)."""
    db = _db()
    if db is None:
        return _refuse("the paper desk's database is not configured on this server")
    sym = str(product or "").strip().upper()
    if not any(sym in d.products for d in _peers()):
        return _refuse(f"{product!r} is not a product these desks trade")
    try:
        n = int(size)
    except (TypeError, ValueError):
        return _refuse("how many contracts? A whole number is needed")
    if n < 1:
        return _refuse("how many contracts? At least 1")
    if str(confirm or "").strip().upper() != CONFIRM:
        return _refuse(f"closing contracts on Delta sends a real market order: it needs the words {CONFIRM}")
    with _use(_owner(sym)):
        st = await _state(db)
        why = await _check_pin(db, st, pin)
        if why:
            return _refuse(why)
        async with _plock(sym):                     # no desk's trade on the product changes between the check and the order
            busy = await _in_flight(db, sym)
            if busy:
                return _refuse(f"{busy}, so the account may not show it yet: nothing was sent; try again in a minute")
            try:
                prod = (await _products(db, st, {sym}))[sym]
                have = _held_on(await D.positions(), prod)
            except (DeltaError, KeyError) as exc:
                return _refuse(f"Delta did not answer the check of the account ({exc}): nothing was sent")
            want = (await _expected_net(db)).get(sym, 0)
            sp = _split(have, want)
            if not sp["unmanaged"]:
                return _refuse(f"Delta holds no {sym} beyond these desks' open trades now (the account {have:+d}, the "
                               f"trades {want:+d}): nothing was sent", account=have, trades=want, unmanaged=0)
            if n > sp["unmanaged"]:
                return _refuse(f"only {sp['unmanaged']} {sym} on Delta belong to no trade now (the account {have:+d}, the "
                               f"trades {want:+d}): nothing was sent; the page shows the new number",
                               account=have, trades=want, unmanaged=sp["unmanaged"])
            side = "sell" if have > 0 else "buy"
            cid = _cid(f"fix|{sym}|{_now():.6f}|{os.urandom(4).hex()}", "u")   # "p5...": this app's own from now on
            try:
                o = await D.market(prod.id, n, side, reduce_only=True, client_order_id=cid)
            except DeltaError as exc:
                o = None
                if exc.ambiguous:                   # the answer was lost: it may have gone through
                    try:
                        o = await D.order_by_client_id(cid)
                    except DeltaError:
                        o = None
                if not o or not o.get("filled"):
                    _books_c()["at"] = 0.0
                    await _log_fix(db, {"kind": "close_failed", "product": sym, "side": side, "size": n, "cid": cid,
                                        "error": str(exc)[:240], "account": have, "trades": want})
                    return _refuse(f"Delta {'did not answer' if exc.ambiguous else 'refused the order'} ({str(exc)[:200]}): "
                                   "look at the account on Delta before trying again")
    filled = int(o.get("filled") or 0)
    fix = {"kind": "closed_on_delta", "product": sym, "side": side, "size": n, "filled": filled,
           "avg_price": o.get("avg_price"), "fee": o.get("commission"), "order_id": o.get("id"), "cid": cid,
           "account": have, "trades": want}
    _books_c()["at"] = 0.0                          # the page's caution reads the account again
    await _log_fix(db, fix)
    logger.warning("[premium live] %s: %s %d on Delta, reduce-only, %d filled at %s (no trade owned them: account %+d, "
                   "trades %+d)", sym, side, n, filled, o.get("avg_price"), have, want)
    return {"ok": True, **fix, "account_after": have + (filled if side == "buy" else -filled)}


async def match_account(product, side, size, confirm: str | None = None, pin: str | None = None,
                        desk: str | None = None) -> dict:
    """See _match_account; `desk` names its Delta account (8 Dec 2026; the original account's desks when none is)."""
    if desk is not None:
        if desk not in DESKS:
            return _refuse(f"unknown desk {desk!r}")
        with _use(_lead(DESKS[desk].account)):
            return await _match_account(product, side, size, confirm, pin)
    with _use(_lead("")):
        return await _match_account(product, side, size, confirm, pin)


async def _match_account(product, side, size, confirm: str | None = None, pin: str | None = None) -> dict:
    """The owner, 4 Dec 2026: "trades in the application and delta exchange are not matching, fix this". ONE market
    order on Delta for the difference between every desk's open trades and the account on a product (_match_order), so
    the account then holds exactly what the trades hold - the fix the caution has named since 1 Dec. Reduce-only when it
    only takes the position toward flat; otherwise a plain market order, which opens or adds the contracts the trades
    hold and the account does not (XAUTUSD: -26 against -48, the trades' shorts hidden behind 22 contracts no trade owns:
    sell 22). Refused unless the difference, read again under the product's lock with no trade on it entering or
    closing, is exactly `side` and `size` as the page showed them. No trade, switch or P&L here changes. Needs
    confirm=REAL MONEY (and the PIN when one is required)."""
    db = _db()
    if db is None:
        return _refuse("the paper desk's database is not configured on this server")
    sym = str(product or "").strip().upper()
    if not any(sym in d.products for d in _peers()):
        return _refuse(f"{product!r} is not a product these desks trade")
    sd = str(side or "").strip().lower()
    if sd not in ("buy", "sell"):
        return _refuse("buy or sell? The side is missing")
    try:
        n = int(size)
    except (TypeError, ValueError):
        return _refuse("how many contracts? A whole number is needed")
    if n < 1:
        return _refuse("how many contracts? At least 1")
    if str(confirm or "").strip().upper() != CONFIRM:
        return _refuse(f"matching the account sends a real market order on Delta: it needs the words {CONFIRM}")
    with _use(_owner(sym)):
        st = await _state(db)
        why = await _check_pin(db, st, pin)
        if why:
            return _refuse(why)
        async with _plock(sym):                     # no desk's trade on the product changes between the check and the order
            busy = await _in_flight(db, sym)
            if busy:
                return _refuse(f"{busy}, so the account may not show it yet: nothing was sent; try again in a minute")
            try:
                prod = (await _products(db, st, {sym}))[sym]
                have = _held_on(await D.positions(), prod)
            except (DeltaError, KeyError) as exc:
                return _refuse(f"Delta did not answer the check of the account ({exc}): nothing was sent")
            want = (await _expected_net(db)).get(sym, 0)
            m = _match_order(have, want)
            if m is None:
                return _refuse(f"the account already matches the trades on {sym} (both {have:+d}): nothing was sent",
                               account=have, trades=want, match=None)
            if m["side"] != sd or m["size"] != n:
                return _refuse(f"the difference has changed: the account holds {have:+d} {sym} and the desks' open trades "
                               f"come to {want:+d}, so the order that matches them is now {m['side']} {m['size']}: nothing "
                               "was sent; the page shows the new one", account=have, trades=want, match=m)
            cid = _cid(f"match|{sym}|{_now():.6f}|{os.urandom(4).hex()}", "m")   # "p5...": this app's own order
            try:
                o = await D.market(prod.id, n, sd, reduce_only=m["reduce_only"], client_order_id=cid)
            except DeltaError as exc:
                o = None
                if exc.ambiguous:                   # the answer was lost: it may have gone through
                    try:
                        o = await D.order_by_client_id(cid)
                    except DeltaError:
                        o = None
                if not o or not o.get("filled"):
                    _books_c()["at"] = 0.0
                    await _log_fix(db, {"kind": "match_failed", "product": sym, "side": sd, "size": n, "cid": cid,
                                        "reduce_only": m["reduce_only"], "error": str(exc)[:240], "account": have,
                                        "trades": want})
                    return _refuse(f"Delta {'did not answer' if exc.ambiguous else 'refused the order'} ({str(exc)[:200]}): "
                                   "look at the account on Delta before trying again")
    filled = int(o.get("filled") or 0)
    fix = {"kind": "matched_on_delta", "product": sym, "side": sd, "size": n, "filled": filled,
           "avg_price": o.get("avg_price"), "fee": o.get("commission"), "order_id": o.get("id"), "cid": cid,
           "reduce_only": m["reduce_only"], "account": have, "trades": want}
    _books_c()["at"] = 0.0                          # the page's caution reads the account again
    await _log_fix(db, fix)
    logger.warning("[premium live] %s: matched the account to the trades: %s %d on Delta%s, %d filled at %s (account "
                   "%+d, trades %+d)", sym, sd, n, ", reduce-only" if m["reduce_only"] else "", filled,
                   o.get("avg_price"), have, want)
    return {"ok": True, **fix, "account_after": have + (filled if sd == "buy" else -filled)}


async def _set_risk_one(risk_usd, pin: str | None = None) -> dict:
    db = _db()
    if db is None:
        return {"ok": False, "why": "the paper desk's database is not configured on this server"}
    if isinstance(risk_usd, str) and risk_usd.strip().lower() in ("min", "1 contract", "one contract"):
        r = None                                            # one contract a trade, the smallest order
    else:
        try:
            r = round(float(risk_usd), 2)
        except (TypeError, ValueError):
            return {"ok": False, "why": "the size must be one contract (min) or a number of US dollars"}
        if not (math.isfinite(r) and RISK_MIN_USD <= r <= _d().risk_usd):
            return {"ok": False, "why": f"the risk a trade must be from ${RISK_MIN_USD:.0f} to ${_d().risk_usd:.0f}"}
    st = await _state(db)
    why = await _check_pin(db, st, pin)
    if why:
        return {"ok": False, "why": why}
    if r is None:
        await _set_state(db, sizing="min", risk_set_at=_now())
        return {"ok": True, "sizing": "min"}
    await _set_state(db, sizing="risk", risk_usd=r, risk_set_at=_now())
    return {"ok": True, "sizing": "risk", "risk_usd": r}


async def set_risk(risk_usd, pin: str | None = None, desk: str = "gold") -> dict:
    """A desk's trade size, picked by the owner on the page: "min" (one contract a trade, the smallest order) or the most
    one trade may lose at its stop, RISK_MIN_USD up to the desk's own risk. Needs the PIN; a trade already open keeps
    the size it was given."""
    if desk not in DESKS:
        return {"ok": False, "why": f"unknown desk {desk!r}"}
    with _use(desk):
        return await _set_risk_one(risk_usd, pin)


def _as_bool(v) -> bool | None:
    if isinstance(v, bool):
        return v
    if isinstance(v, str) and v.strip().lower() in ("on", "true", "1", "yes"):
        return True
    if isinstance(v, str) and v.strip().lower() in ("off", "false", "0", "no"):
        return False
    return None


async def _set_pick_one(key, contracts=None, on=None, pin: str | None = None, confirm: str | None = None,
                        lifts: tuple = ()) -> dict:
    """`lifts`: the other desks listing this strategy whose lot size this change raises (5 Dec 2026: the lot size is
    the strategy's on every desk that lists it) - their rise needs the words as this desk's own would."""
    db = _db()
    if db is None:
        return {"ok": False, "why": "the paper desk's database is not configured on this server"}
    p = next((x for x in _d().picks if _pkey(x) == str(key or "")), None)
    if p is None:
        return {"ok": False, "why": f"{key!r} is not one of this desk's strategies"}
    st = await _state(db)
    cur = _cfg(st, p)
    new = {"contracts": cur["contracts"], "on": cur["on"]}
    if contracts is not None:
        try:
            n = float(contracts)
        except (TypeError, ValueError):
            return {"ok": False, "why": "the lot size must be a whole number of contracts"}
        hi = _lots_max(p.product)
        if not (math.isfinite(n) and n == int(n) and 1 <= n <= hi):
            if p.src == TG.TELEGRAM:
                return {"ok": False, "why": f"the lots must be a whole number from 1 to {hi}"}
            return {"ok": False, "why": f"the lot size of a {p.product} strategy must be a whole number from 1 to {hi} "
                                        "contracts"}
        new["contracts"] = int(n)
    if on is not None:
        b = _as_bool(on)
        if b is None:
            return {"ok": False, "why": "on must be true or false"}
        new["on"] = b
    same = new == {"contracts": cur["contracts"], "on": cur["on"]}
    if same and not lifts:
        return {"ok": True, "key": _pkey(p), **new, "changed": False}
    raises = bool(lifts) or new["contracts"] > cur["contracts"] or (new["on"] and not cur["on"])
    if raises:                  # more real money at stake: the words, and the PIN when one is required, as going live
        if str(confirm or "").strip().upper() != CONFIRM:
            more = (f" (a strategy's lot size is the same on every desk that lists it, and this raises it on "
                    f"{', '.join(lifts)})") if lifts and new["contracts"] <= cur["contracts"] else ""
            return {"ok": False, "why": f"raising a strategy's size or switching it on needs the words {CONFIRM}{more}"}
        why = await _check_pin(db, st, pin)
        if why:
            return {"ok": False, "why": why}
    if same:                    # only another desk's lots rise (5 Dec 2026): nothing to write on this one
        return {"ok": True, "key": _pkey(p), **new, "changed": False}
    # lowering or switching off only takes risk away: never a PIN, as switching the desk off never needs one
    at = _now()
    entry = {"key": _pkey(p), "at": at, "from": {"contracts": cur["contracts"], "on": cur["on"]}, "to": dict(new)}
    log = [x for x in (st.get("pick_log") or []) if isinstance(x, dict)][-(PICK_LOG_N - 1):] + [entry]
    stored = {**new, "at": at}
    if p.src == TG.TELEGRAM:    # when the channel was last switched on: a signal posted before is never traded
        was = ((st.get("pick_cfg") or {}).get(_pkey(p)) or {}).get("on_at")
        stored["on_at"] = at if new["on"] and not cur["on"] else was
    await _set_state(db, **{f"pick_cfg.{_pkey(p)}": stored, "pick_log": log})
    logger.info("[premium live %s] %s: %s -> %s", _d().key, _pkey(p), entry["from"], entry["to"])
    return {"ok": True, "key": _pkey(p), **new, "changed": True}


# ── one lot size per strategy on every desk (5 Dec 2026) ─────────────────────────────────────────────────────────────
# The owner: "I want the same lot size for the strategies; even if the desks are separate, the lot should be the same:
# wherever I change the lot, it should change wherever the strategy is listed" - and "as of now, if a strategy at any
# desk holds the highest changed lot size, keep that in the remaining desks where that strategy is listed". So a
# strategy ("acct|mkt": the same account on the same market, so the same product) that two or more desks list has ONE
# lot size: set_pick writes it on all of them, and sync_shared_lots gives them all the highest any holds, once for
# each set of shared strategies (a new desk or pick makes a new set). Only the lot size: every desk keeps its own
# ON/OFF switch for the strategy (switching one off in one desk is how a signal trades in one desk only), and a trade
# already open keeps its size.
LOTS_SYNC_ID = "live_lots_shared"        # premium_meta: the shared lot sizes' last sync (its set of shared strategies)
_LOTS_SYNCED: dict = {"done": False}     # memory only: this process has synced, or found its set already synced


def _shared_lot_keys(acct: str = "") -> dict[str, list[str]]:
    """Every strategy ("acct|mkt") two or more desks on one Delta account list (the original account's unless named, 8
    Dec 2026), with those desks in DESKS order."""
    by: dict[str, list[str]] = {}
    for k, d in DESKS.items():
        if d.account != acct:
            continue
        for p in d.picks:
            ks = by.setdefault(_pkey(p), [])
            if k not in ks:
                ks.append(k)
    return {key: ks for key, ks in by.items() if len(ks) > 1}


async def _write_lot(db, p: Pick, n: int, via: str) -> dict | None:
    """The shared lot size written on the current desk: its own switch kept, the change in its own log (`via`: the desk
    it was set on, or "sync"). None when it already holds that size."""
    st = await _state(db)
    cur = _cfg(st, p)
    n = min(max(int(n), 1), _lots_max(p.product))
    if cur["contracts"] == n:
        return None
    at = _now()
    entry = {"key": _pkey(p), "at": at, "from": {"contracts": cur["contracts"], "on": cur["on"]},
             "to": {"contracts": n, "on": cur["on"]}, "via": via}
    log = [x for x in (st.get("pick_log") or []) if isinstance(x, dict)][-(PICK_LOG_N - 1):] + [entry]
    await _set_state(db, **{f"pick_cfg.{_pkey(p)}": {"contracts": n, "on": cur["on"], "at": at}, "pick_log": log})
    logger.info("[premium live %s] %s: %d -> %d lots (the strategy's lot size on every desk, via %s)", _d().key,
                _pkey(p), cur["contracts"], n, via)
    return {"from": cur["contracts"], "to": n}


async def sync_shared_lots(db) -> dict:
    """Every strategy two or more desks list takes the highest lot size any of them holds - once for each set of shared
    strategies (recorded in premium_meta LOTS_SYNC_ID), so a later change made on any desk, which set_pick writes on
    all of them, is never undone. Read and written in the desks' own states; never a switch, never an order.

    8 Dec 2026: a Delta account at a time - the original account's exactly as before (its record LOTS_SYNC_ID), each
    sub-account's with its own record, only when two or more of its desks list one strategy."""
    main = await _sync_shared_lots_of(db, "")
    more = [c for acct in _accounts() if acct for c in (await _sync_shared_lots_of(db, acct))["changed"]]
    _LOTS_SYNCED["done"] = True
    return {**main, "changed": main["changed"] + more}


async def _sync_shared_lots_of(db, acct: str) -> dict:
    shared = _shared_lot_keys(acct)
    if acct and not shared:
        return {"ok": True, "changed": [], "sig": None}
    sig = hashlib.sha1(json.dumps(sorted(shared.items())).encode()).hexdigest()[:16]
    mid = LOTS_SYNC_ID if not acct else f"{LOTS_SYNC_ID}|{acct}"
    meta = await db.premium_meta.find_one({"_id": mid}) or {}
    if meta.get("sig") == sig:
        return {"ok": True, "changed": [], "sig": sig}
    changed = []
    for key, ks in sorted(shared.items()):
        ak = tuple(key.split("|", 1))
        cur = {}
        for k in ks:
            with _use(k):
                cur[k] = _cfg(await _state(db), DESKS[k].pick[ak])["contracts"]
        hi = max(cur.values())
        for k in ks:
            if cur[k] < hi:
                with _use(k):
                    ch = await _write_lot(db, DESKS[k].pick[ak], hi, "sync")
                if ch:
                    changed.append({"key": key, "desk": k, **ch})
    await db.premium_meta.update_one({"_id": mid}, {"$set": {
        "sig": sig, "at": _now(), "shared": len(shared), "changed": changed[:500]}}, upsert=True)
    if changed:
        logger.info("[premium live] the shared lot sizes: %d changes over %d strategies listed by two or more desks",
                    len(changed), len(shared))
    return {"ok": True, "changed": changed, "sig": sig}


# ── one real trade a signal across the desks (5 Dec 2026, night) ─────────────────────────────────────────────────────
# The owner: a strategy listed in several books (lot size 7, say) opens ONE trade of 7 lots on a signal, not one in each
# book. So the paper trade goes to the first desk in DESKS order that is live with the strategy ON - the gold desk
# before the Premium Gold book and the gold Set 01, the bitcoin desk before the Premium 7 book - and every other desk
# listing it copies nothing of it (its page shows the signal "on another book", and the trade in its history). A desk
# that decided not to take it (the strategy OFF there, a skip) never blocks the next one. ONE_TRADE_A_SIGNAL (env
# PREMIUM_LIVE_ONE_TRADE_A_SIGNAL, default on) - off, every desk copies its own, as before.
BOOK_NAMES = {"gold": "the gold desk", "crypto": "the bitcoin desk", "premium_gold": "the Premium Gold book",
              "premium_btc": "the Premium 7 book", "premium_set01": "the bitcoin Set 01",
              "premium_gold_set01": "the gold Set 01", "premium_crypto_desk": "the Premium Crypto Desk",
              "premium_gold_desk": "the Premium Gold Desk", TG.CRYPTO: "the Telegram Crypto Desk",
              TG.GOLD: "the Telegram Gold Desk"}
_HELD = ("entering", "open", "closing", "closed")


def _book_name(k: str) -> str:
    return BOOK_NAMES.get(k) or (DESKS[k].title if k in DESKS else k)


async def _shared_owner(db, pk: Pick, tid: str) -> tuple[str, str] | None:
    """Who has this paper trade of a strategy other desks list too: (desk, "holds") - a live trade of it there, open or
    closed - or (desk, "takes") - an earlier desk, live, with the strategy ON and no decision on it yet; None: the
    current desk copies it."""
    me = _d().key
    key = (pk.acct, pk.mkt)
    others = [d.key for d in _peers() if d.key != me and key in d.pick]     # 8 Dec 2026: on this desk's account
    if not others:
        return None
    seen: dict[str, dict | None] = {}
    for k in others:
        rec = await getattr(db, DESKS[k].trades_coll).find_one({"_id": tid})
        seen[k] = rec
        if rec is not None and rec.get("mode") == "live" and rec.get("status") in _HELD:
            return k, "holds"
    for k in DESKS:
        if k == me:
            break
        if k not in others or seen.get(k) is not None:      # not listed there, or decided there (a skip): not its
            continue
        with _use(k):
            st = await _state(db)
        if st.get("mode") == "live" and _cfg(st, DESKS[k].pick[key])["on"]:
            return k, "takes"
    return None


async def _held_elsewhere(db, ids: list) -> dict:
    """{paper trade id: desk} for the ids another desk listing the same strategies holds a live trade of (the page)."""
    me = _d()
    keys = set(me.pick)
    out: dict = {}
    if not ids:
        return out
    for d in _peers():                              # 8 Dec 2026: the desks on this desk's account
        k = d.key
        if k == me.key or not (keys & set(d.pick)):
            continue
        async for r in getattr(db, d.trades_coll).find({"_id": {"$in": list(ids)}, "mode": "live",
                                                        "status": {"$in": list(_HELD)}}, {"_id": 1}):
            out.setdefault(r["_id"], k)
    return out


async def set_pick(key, contracts=None, on=None, pin: str | None = None, confirm: str | None = None,
                   desk: str = "gold") -> dict:
    """One strategy's own size and switch (23 Nov 2026), set from the page: `contracts` (1..LOTS_MAX of its product;
    used in the desk's contract sizing) and/or `on`. Raising the size or switching a strategy on needs confirm=REAL
    MONEY (and the PIN when one is required); lowering or switching off needs neither. A trade already open keeps its
    size and is managed to its close.

    5 Dec 2026: the lot size is the strategy's on every desk that lists it - set here, it is written on each of them
    too (`also`: those it changed), and a change that raises it on any of them needs the words as a raise here does.
    The switch stays this desk's own."""
    if desk not in DESKS:
        return {"ok": False, "why": f"unknown desk {desk!r}"}
    k = str(key or "")
    ak = tuple(k.split("|", 1))
    # 8 Dec 2026: the desks on this desk's Delta account (a sub-account desk's lots are its own)
    others = [d for d in DESKS if d != desk and ak in DESKS[d].pick and DESKS[d].account == DESKS[desk].account]
    db = _db()
    lifts: list[str] = []
    if contracts is not None and others and db is not None:
        try:
            n = float(contracts)
        except (TypeError, ValueError):
            n = float("nan")
        if math.isfinite(n):
            for d in others:
                with _use(d):
                    if n > _cfg(await _state(db), DESKS[d].pick[ak])["contracts"]:
                        lifts.append(DESKS[d].title)
    with _use(desk):
        r = await _set_pick_one(key, contracts, on, pin, confirm, tuple(lifts))
    if not r.get("ok") or contracts is None or not others or db is None:
        return r
    also = []
    for d in others:
        with _use(d):
            ch = await _write_lot(db, DESKS[d].pick[ak], r["contracts"], desk)
        if ch:
            also.append({"desk": d, "title": DESKS[d].title, **ch})
    return {**r, "also": also}


# ── strategies added from the Premium Strategies page (10 Dec 2026; see the module docstring) ────────────────────────
_PICK_FIELDS = tuple(f.name for f in dataclass_fields(Pick))
_ADDED_LOADED: dict = {"done": False}      # memory only: this process has read the desks' page-added strategies


def _page_key(key) -> tuple[str, str, str] | None:
    """A leaderboard row's key "acct|mkt" as (acct, mkt, its Delta product), or None when it cannot be one."""
    k = str(key or "").strip()
    acct, _, mkt = k.partition("|")
    if (not acct or not mkt or len(k) > PAGE_KEY_MAX or "." in k or k.startswith("$")
            or any(ord(c) < 32 for c in k) or mkt not in PAGE_PRODUCT):
        return None
    return acct, mkt, PAGE_PRODUCT[mkt]


def _page_pick(desk: str, x) -> Pick | None:
    """One stored page-added strategy as its Pick, or None when it is not one this desk can hold (left out, never
    fatal)."""
    if TG.on(desk):
        return TG.stored_pick(desk, x)
    if not isinstance(x, dict):
        return None
    try:
        p = Pick(**{f: x[f] for f in _PICK_FIELDS if f in x})
    except TypeError:
        return None
    pk = _page_key(f"{p.acct}|{p.mkt}")
    if (pk is None or pk[2] != p.product or p.product not in PAGE_DESKS.get(desk, ()) or not p.added_at
            or not (p.src == PREMIUM and not p.template or p.src in (GOLD_H1, GOLD_SF) and p.template
                    and p.product == "XAUTUSD")):
        return None
    return p


def _apply_added(desk: str, rows, deleted=None) -> bool:
    """The desk's list: its own picks (the code's) and then the page-added ones as stored, in the order added (one the
    list already holds is left out). True when the list changed. Memory only, no await: a pass sees it whole.
    `deleted` (25 Dec 2026): the keys deleted from this desk (its state's deleted_picks), left out of the code's picks;
    None keeps the ones last read. One added back since is a page-added one."""
    d = DESKS[desk]
    if deleted is not None:
        _DELETED[desk] = frozenset(x for x in deleted if isinstance(x, str)) if isinstance(deleted, list) else frozenset()
    dead = _DELETED.get(desk) or frozenset()
    own = tuple(p for p in d.picks if p.added_at is None and _pkey(p) not in dead)
    seen = {(p.acct, p.mkt) for p in own}
    added = []
    for x in (rows if isinstance(rows, list) else [])[:PAGE_ADDED_MAX]:
        p = _page_pick(desk, x)
        if p is None or (p.acct, p.mkt) in seen:
            continue
        seen.add((p.acct, p.mkt))
        added.append(p)
    picks = own + tuple(added)
    if picks == d.picks:
        return False
    DESKS[desk] = dataclass_replace(d, picks=picks)
    _PAPER_CACHE.pop(desk, None)
    logger.info("[premium live %s] %d strategies, %d of them added from the Premium Strategies page", desk, len(picks),
                len(added))
    return True


async def _load_added(db) -> None:
    """Every page desk's page-added strategies, read from its state: at the start of every pass, and on the first page
    read after a restart (before any pass)."""
    for k in list(DESKS):                       # every desk since 25 Dec 2026: any of them may have deleted strategies
        n = _DELETES.get(k, 0)
        st = await getattr(db, DESKS[k].state_coll).find_one({"_id": "state"}, {"added_picks": 1, "deleted_picks": 1}) or {}
        if _DELETES.get(k, 0) == n:             # else a delete finished while this was read: the list in memory is newer
            _apply_added(k, st.get("added_picks") if k in PAGE_DESKS or TG.on(k) else None, st.get("deleted_picks") or [])
    _ADDED_LOADED["done"] = True


async def _added_ready(db) -> None:
    """The page-added strategies are in the desks' lists (the first page read after a restart may come before a pass)."""
    if not _ADDED_LOADED["done"] and db is not None:
        try:
            await _load_added(db)
        except Exception:  # noqa: BLE001 - the page still reads; the next pass reads them again
            logger.warning("[premium live] the page-added strategies could not be read", exc_info=True)


def _iso_now() -> str:
    return datetime.fromtimestamp(_now(), IST).isoformat(timespec="seconds")


async def _record_now(db, acct: str, mkt: str) -> tuple[int, float, float, int]:
    """A paper book's record now, by the Premium method: its closed paper trades with qty > 0, in R (realised P&L over
    |entry - stop| x quantity): trades, net R, t of the net R a trade (sample sd), % won. (It gives TNU-02's, XS-04's and
    ARA-01's frozen records at their pick times exactly.)"""
    rs: list[float] = []
    async for t in db.premium_trades.find({"acct": acct, "mkt": mkt, "qty": {"$gt": 0}}, {"r_net": 1, "open": 1}):
        if t.get("open") or t.get("r_net") is None:
            continue
        r = _fnum(t.get("r_net"))
        if r is not None and math.isfinite(r):
            rs.append(r)
    return _record_of(rs)


def _record_of(rs: list[float]) -> tuple[int, float, float, int]:
    """Closed trades in R as a pick's record: trades, net R, t of the net R a trade (sample sd), % won."""
    n, s = len(rs), sum(rs)
    t_ = 0.0
    if n >= 2:
        sd = math.sqrt(sum((r - s / n) ** 2 for r in rs) / (n - 1))
        t_ = (s / n) / (sd / math.sqrt(n)) if sd > 0 else 0.0
    return n, round(s, 2), round(t_, 2), (round(100 * sum(1 for r in rs if r > 0) / n) if n else 0)


async def _sf_new(sid: str, mkt: str, at: str) -> Pick | None:
    """A strategy of the Gold Desk's Strategy Factory tab that no desk lists, as its pick at `at` (24 Dec 2026): what _sf
    gives the listed ones, its name the Factory catalogue's and its record its closed tab positions now, in R as _paper_rows
    reads them (its paper record did not pick it: its backtest note says only how the Factory graded it). None when there is no such strategy, or under another market than the tab's: a second key would be a second
    pick of the same strategy, and trade its signals twice. Raises when the Factory's store cannot be read."""
    from app.services.strategy_factory.catalog import FACTORY_BY_ID
    strat = FACTORY_BY_ID.get(sid)
    if strat is None or mkt != "XAUTUSD":
        return None
    rs: list[float] = []
    async for pos in _sf_coll().find({"desk": SF_DESK, "symbol": "XAUTUSD", "strategy_id": sid}, _SF_FIELDS):
        t = _sf_as_paper(pos, None)
        risk = abs(t["entry"] - t["stop"]) * t["qty"]
        r = float(pos.get("realized_pnl") or 0.0) / risk if risk else None
        if str(pos.get("status") or "").upper() == "CLOSED" and r is not None and math.isfinite(r):
            rs.append(r)
    return dataclass_replace(_sf(sid, strat.name, *_record_of(rs), at), backtest=_SF_GRADED, added_at=at)


def _page_name(name) -> str | None:
    """A name the page sent, cleaned: plain text, one line, at most PAGE_NAME_MAX characters (None when empty)."""
    s = " ".join(str(name or "").split())
    s = "".join(c for c in s if ord(c) >= 32)[:PAGE_NAME_MAX].strip()
    return s or None


async def add_pick(desk: str, key, contracts=None, pin: str | None = None, confirm: str | None = None,
                   name=None) -> dict:
    """Add a Premium paper book (the leaderboard row's "acct|mkt") to a desk from the Premium Strategies page (10 Dec
    2026; the module docstring says what it gets), or to a gold desk any strategy of the Gold Desk's Strategy Factory tab
    ("SF0023|XAUTUSD", 24 Dec 2026). Needs confirm=REAL MONEY (and the PIN when one is required): it
    trades real money from the desk's next pass. `contracts`: its lot size (1..LOTS_MAX of its product), else the one it
    has on another desk of the account, else one. `name`: the page's, used only when its paper account has none."""
    if TG.on(desk):                             # 1 Jan 2027: a Telegram channel, added from the Telegram Signals page
        return await TG.add(desk, key, contracts, pin, confirm, name)
    if desk not in PAGE_DESKS or desk not in DESKS:
        return {"ok": False, "why": "a strategy is added from the page only to the gold desk or the bitcoin desk (the "
                                    "Main Desk), the Premium Gold Desk or the Premium Crypto Desk"}
    db = _db()
    if db is None:
        return {"ok": False, "why": "the paper desk's database is not configured on this server"}
    pk = _page_key(key)
    if pk is None:
        return {"ok": False, "why": f"{str(key or '')[:PAGE_KEY_MAX]!r} is not a gold, bitcoin or ether paper book of "
                                    "the Premium Strategies page"}
    acct, mkt, product = pk
    k = f"{acct}|{mkt}"
    title, name_ = DESKS[desk].title, _book_name(desk)
    if product not in PAGE_DESKS[desk]:
        return {"ok": False, "why": f"{name_} trades {' and '.join(PAGE_DESKS[desk])}: a {mkt} book is not added to it"}
    want = None
    if contracts is not None and str(contracts).strip() != "":
        try:
            n = float(contracts)
        except (TypeError, ValueError):
            n = float("nan")
        hi = _lots_max(product)
        if not (math.isfinite(n) and n == int(n) and 1 <= n <= hi):
            return {"ok": False, "why": f"the lot size of a {product} strategy must be a whole number from 1 to {hi} "
                                        "contracts"}
        want = int(n)
    if str(confirm or "").strip().upper() != CONFIRM:
        return {"ok": False, "why": f"adding a strategy to a real-money desk needs the words {CONFIRM}"}
    await _added_ready(db)
    async with _LOCKS[desk]:                    # never inside the desk's pass: it sees its list whole
        with _use(desk):
            if (acct, mkt) in _d().pick:
                return {"ok": False, "already": True, "why": f"{k} is already on {name_}"}
            st = await _state(db)
            why = await _check_pin(db, st, pin)
            if why:
                return {"ok": False, "why": why}
            rows = [x for x in (st.get("added_picks") or []) if isinstance(x, dict)
                    and f"{x.get('acct')}|{x.get('mkt')}" != k]
            if len(rows) >= PAGE_ADDED_MAX:
                return {"ok": False, "why": f"{name_} already holds {PAGE_ADDED_MAX} strategies added from the page"}
            at = _iso_now()
            # its data where another desk has it - the code's pick first (a strategy's data the same in every set that
            # lists it; a Gold Desk H1 strategy only so) - else a Premium paper book's own, or a Factory strategy's
            src = next((p for d in DESKS.values() for p in d.picks if (p.acct, p.mkt) == (acct, mkt)
                        and p.added_at is None), None) or next(
                (p for d in DESKS.values() for p in d.picks if (p.acct, p.mkt) == (acct, mkt)), None)
            own_ = None                         # deleted from this desk and added back (25 Dec 2026): the code's own data
            if src is None and k in (_DELETED.get(desk) or ()):
                src = own_ = _CODE_PICKS.get((desk, acct, mkt))
            if src is not None and src.product != product:
                return {"ok": False, "why": f"{k} trades {src.product} on its other desks, which {name_} does not"}
            if src is not None:
                src_desk = DESKS[desk] if own_ is not None else next(d for d in DESKS.values() if src in d.picks)
                p = dataclass_replace(src, picked_at=src.picked_at or src_desk.picked_at, added_at=at)
            else:
                acc = await db.premium_accounts.find_one({"_id": acct}, {"name": 1})
                if acc is None:
                    try:
                        p = await _sf_new(acct, mkt, at)
                    except Exception:  # noqa: BLE001 - nothing is written yet: the owner is told, and can try again
                        logger.warning("[premium live %s] %s: the Strategy Factory tab could not be read", desk, k, exc_info=True)
                        return {"ok": False, "why": f"{k} was not added: the Gold Desk's Strategy Factory tab could not be "
                                                    "read just now. Try again in a minute"}
                    if p is None:
                        return {"ok": False, "why": f"no Premium paper account {acct!r} on this server"}
                else:
                    n_, s_, t_, w_ = await _record_now(db, acct, mkt)
                    p = Pick(acct, mkt, product, str(acc.get("name") or "").strip() or _page_name(name) or acct, n_, s_, t_,
                             w_, "never backtested here: its backtest, if it has one, is on the Premium Strategies page",
                             at, PREMIUM, None, at)
            # its lot size: the one it has on the account's other desks (one lot size a strategy), else one
            peers = [d for d in DESKS if d != desk and (acct, mkt) in DESKS[d].pick
                     and DESKS[d].account == DESKS[desk].account]
            shared = []
            for d in peers:
                with _use(d):
                    shared.append(_cfg(await _state(db), DESKS[d].pick[(acct, mkt)])["contracts"])
            n0 = min(max(max(shared) if shared else LOTS_DEFAULT, 1), _lots_max(product))
            cur = _cfg(st, p)
            entry = {"key": k, "at": _now(), "from": {"contracts": cur["contracts"], "on": False},
                     "to": {"contracts": n0, "on": True}, "via": "added from the Premium Strategies page"}
            log = [x for x in (st.get("pick_log") or []) if isinstance(x, dict)][-(PICK_LOG_N - 1):] + [entry]
            rows = rows + [asdict(p)]
            await _set_state(db, **{"added_picks": rows, f"pick_cfg.{k}": {"contracts": n0, "on": True, "at": _now()},
                                    "pick_log": log})
            _apply_added(desk, rows)
            logger.info("[premium live %s] %s added from the Premium Strategies page at %d lots (%s)", desk, k, n0,
                        "the strategy's lot size on the account's other desks" if shared else "the default")
        out = {"ok": True, "desk": desk, "title": title, "key": k, "contracts": n0, "on": True, "added_at": at,
               "pick": asdict(p), "lots_from": "shared" if shared else "default"}
    if want is not None and want != n0:                 # the size the page named: on every desk of the account listing it
        r = await set_pick(k, want, None, pin, confirm, desk=desk)
        out.update(contracts=r.get("contracts", n0) if r.get("ok") else n0, lots=r)
    return out


async def remove_pick(desk: str, key) -> dict:
    """Take a strategy the page added off a desk (10 Dec 2026): only one the page added (the code's own list stays), and
    only while no trade of it is open on that desk - switch it OFF in the desk's table and let the trade close first.
    It only takes risk away, so neither the words nor the PIN, as switching a strategy off."""
    if TG.on(desk):
        return await TG.remove(desk, key)
    if desk not in PAGE_DESKS or desk not in DESKS:
        return {"ok": False, "why": "a strategy is removed from the page only from the gold desk or the bitcoin desk "
                                    "(the Main Desk), the Premium Gold Desk or the Premium Crypto Desk"}
    db = _db()
    if db is None:
        return {"ok": False, "why": "the paper desk's database is not configured on this server"}
    pk = _page_key(key)
    if pk is None:
        return {"ok": False, "why": f"{str(key or '')[:PAGE_KEY_MAX]!r} is not a strategy of the page"}
    acct, mkt, _ = pk
    k = f"{acct}|{mkt}"
    title, name_ = DESKS[desk].title, _book_name(desk)
    await _added_ready(db)
    async with _LOCKS[desk]:
        with _use(desk):
            p = _d().pick.get((acct, mkt))
            if p is None:
                return {"ok": False, "why": f"{k} is not on {name_}"}
            if p.added_at is None:
                return {"ok": False, "why": f"{k} is one of {name_}'s own strategies, not one added from the page: "
                                            "switch it OFF in the desk's table instead"}
            held = await _tc(db).find_one({"acct": acct, "mkt": mkt, "status": {"$in": list(OPEN_STATUSES)}})
            if held is not None:
                return {"ok": False, "open": True, "why": f"{k} has a trade open on {name_}: switch it OFF in the "
                                                          "desk's table, and remove it once that trade has closed"}
            st = await _state(db)
            cur = _cfg(st, p)
            rows = [x for x in (st.get("added_picks") or []) if isinstance(x, dict)
                    and f"{x.get('acct')}|{x.get('mkt')}" != k]
            entry = {"key": k, "at": _now(), "from": {"contracts": cur["contracts"], "on": cur["on"]},
                     "to": {"contracts": cur["contracts"], "on": False}, "via": "removed from the Premium Strategies page"}
            log = [x for x in (st.get("pick_log") or []) if isinstance(x, dict)][-(PICK_LOG_N - 1):] + [entry]
            await _set_state(db, added_picks=rows, pick_log=log)
            _apply_added(desk, rows)
            waits = _WAITING.get(desk) or {}
            for tid in [i for i in waits if str(i).startswith(f"{k}|")]:
                waits.pop(tid, None)                    # its copies waiting to go in: gone with it
            logger.info("[premium live %s] %s removed (it was added from the Premium Strategies page)", desk, k)
    return {"ok": True, "desk": desk, "title": title, "key": k, "removed": True}


# ── a switched-off strategy deleted from a desk, with its data (25 Dec 2026) ─────────────────────────────────────────
# The owner: "provide a delete button for the turned off strategies; once I delete, all the data should be removed from
# this module". On any desk, only a strategy that is OFF there with no trade of it open there. Its real trades on that
# desk, its size and switch, its log lines, its note and its matched-by-hand lines leave the collections the module
# reads, so the desk's P&L, trades, win rate, curve and days no longer count them. Delta's own account is not touched:
# no order is sent, and its wallet keeps what those trades made or lost.
# What was taken out is first copied to DELETED_COLL, which no page lists. It is needed there for two things: a paper
# trade this account already copied is never copied a second time (a strategy added back, or one another desk of the
# account also lists: _deleted_decided), and the tracker still knows whose Delta's old fills are (delta_tracker).
# A strategy the code lists stays deleted over a restart: its key is kept in the desk's state (deleted_picks), and its
# stored switch stays OFF, so a server that could not read that list would still not trade it.
DELETED_COLL = "live_deleted_strategies"
DELETE_WORD = "DELETE"
DELETE_MAX = 500                            # strategies one request may delete
_DELETED: dict[str, frozenset] = {}         # desk -> the keys deleted there (its state's deleted_picks, read each pass)
_DELETING: set[str] = set()                 # the desks a delete is running on now
_DELETES: dict[str, int] = {}               # desk -> the deletes this process finished there (_load_added)
_CODE_PICKS: dict[tuple[str, str, str], Pick] = {(k, p.acct, p.mkt): p for k, d in DESKS.items() for p in d.picks}


async def _deleted_decided(db, ids: list, peers: bool = False) -> set:
    """Of these paper trades, those a strategy since deleted had already dealt with, never to be copied again: any
    decision of this desk or, with `peers`, a real trade of another desk on this Delta account (one real trade a signal;
    asked right before an entry, after the other desks' own records, so a delete running meanwhile is seen in one of the
    two). Nothing is read where nothing was deleted; before the deleted lists have been read (a restart whose first read
    failed) every desk is looked up."""
    me = _d().key
    desks = [d.key for d in _peers() if (d.key != me) == peers
             and (_DELETED.get(d.key) or d.key in _DELETING or not _ADDED_LOADED["done"])]
    coll = getattr(db, DELETED_COLL, None)
    if coll is None or not ids or not desks:
        return set()
    return {x["trade_id"] async for x in coll.find({"_id": {"$in": [f"{k}|trade|{i}" for k in desks for i in ids]}},
                                                   {"trade_id": 1, "mode": 1, "status": 1})
            if not peers or (x.get("mode") == "live" and x.get("status") in _HELD)}


async def _delete_now(db, desk: str, st: dict, picks: dict[str, Pick], trades: list) -> None:
    """delete_picks' own writes, in the desk's lock: `picks` ({key: Pick}) and `trades` (every record of theirs here).
    The copy first, then the data, the desk's list last: cut short anywhere, a strategy is still listed, still OFF, and
    a second delete finishes it."""
    at = _now()
    log = [x for x in (st.get("pick_log") or []) if isinstance(x, dict)]
    notes, fixes = {}, []
    notes_c, fixes_c = getattr(db, "live_strategy_notes", None), getattr(db, FIXES_COLL, None)
    if notes_c is not None:
        async for x in notes_c.find({"_id": {"$in": [f"{desk}|{k}" for k in picks]}}):
            notes[x["_id"]] = x
    if fixes_c is not None:
        async for x in fixes_c.find({"desk": desk, "acct": {"$in": sorted({p.acct for p in picks.values()})}}):
            if f"{x.get('acct')}|{x.get('mkt')}" in picks:
                fixes.append(x)
    docs = [{"_id": f"{desk}|trade|{t['_id']}", "kind": "trade", "desk": desk, "trade_id": t["_id"],
             "key": f"{t.get('acct')}|{t.get('mkt')}", "mode": t.get("mode"), "status": t.get("status"),
             "deleted_at": at, "doc": t} for t in trades]
    docs += [{"_id": f"{desk}|strategy|{k}|{at:.3f}", "kind": "strategy", "desk": desk, "key": k, "deleted_at": at,
              "pick": asdict(p), "cfg": (st.get("pick_cfg") or {}).get(k), "log": [x for x in log if x.get("key") == k],
              "note": notes.get(f"{desk}|{k}"),
              "fixes": [x for x in fixes if f"{x.get('acct')}|{x.get('mkt')}" == k]} for k, p in picks.items()]
    coll = getattr(db, DELETED_COLL)
    for i in range(0, len(docs), 500):
        part = docs[i:i + 500]
        await coll.delete_many({"_id": {"$in": [x["_id"] for x in part]}})          # left by a delete cut short
        await coll.insert_many(part)
    for i in range(0, len(trades), 500):
        await _tc(db).delete_many({"_id": {"$in": [t["_id"] for t in trades[i:i + 500]]}})
    if notes:
        await notes_c.delete_many({"_id": {"$in": sorted(notes)}})
    if fixes:
        await fixes_c.delete_many({"_id": {"$in": [x["_id"] for x in fixes]}})
    added = [x for x in (st.get("added_picks") or []) if isinstance(x, dict)
             and f"{x.get('acct')}|{x.get('mkt')}" not in picks]
    dead = sorted({x for x in (st.get("deleted_picks") or []) if isinstance(x, str)} | set(picks))
    await _set_state(db, added_picks=added, deleted_picks=dead, pick_log=[x for x in log if x.get("key") not in picks],
                     **{f"pick_cfg.{k}": {"contracts": LOTS_DEFAULT, "on": False, "at": at} for k in picks})
    _DELETES[desk] = _DELETES.get(desk, 0) + 1
    _apply_added(desk, added, dead)
    waits = _WAITING.get(desk) or {}
    for tid in [i for i in waits if any(str(i).startswith(f"{k}|") for k in picks)]:
        waits.pop(tid, None)
    _books_c()["at"] = 0.0                          # the page's list of matched trades is read again


async def delete_picks(desk: str, keys, confirm: str | None = None) -> dict:
    """Delete switched-off strategies ("acct|mkt") from a desk with all their data there (see above). Needs
    confirm=DELETE. Each key is deleted or refused by itself: `deleted` and `refused` ({key, why}). Sends no order."""
    if desk not in DESKS:
        return {"ok": False, "why": f"unknown desk {desk!r}"}
    if not isinstance(keys, list) or not keys or not all(isinstance(k, str) for k in keys):
        return {"ok": False, "why": "name the strategies to delete"}
    keys = list(dict.fromkeys(keys))
    if len(keys) > DELETE_MAX:
        return {"ok": False, "why": f"at most {DELETE_MAX} strategies are deleted at a time"}
    if str(confirm or "").strip().upper() != DELETE_WORD:
        return {"ok": False, "why": f"deleting a strategy and its data needs the word {DELETE_WORD}"}
    db = _db()
    if db is None:
        return {"ok": False, "why": "the paper desk's database is not configured on this server"}
    await _added_ready(db)
    name_ = _book_name(desk)
    async with _LOCKS[desk]:                    # never inside the desk's pass
        with _use(desk):
            st = await _state(db)
            by = {_pkey(p): p for p in _d().picks}
            rows: dict[str, list] = {k: [] for k in keys if k in by}
            async for t in _tc(db).find({"acct": {"$in": sorted({by[k].acct for k in rows})}}):
                k = f"{t.get('acct')}|{t.get('mkt')}"
                if k in rows:
                    rows[k].append(t)
            refused: dict[str, str] = {}
            for k in keys:
                if k not in by:
                    refused[k] = f"{k} is not on {name_}"
                elif _cfg(st, by[k])["on"]:
                    refused[k] = f"{k} is ON: switch it OFF first"
                elif any(t.get("status") in OPEN_STATUSES for t in rows[k]):
                    refused[k] = f"{k} still has a trade open on {name_}: delete it once that trade has closed"
            # a desk's last strategy on a product stays while a trade there still needs the desk to list it: one open on
            # this desk (watched only on the products it lists) or, on the first desk listing it, any open on the account
            # or the safety stop it keeps on Delta for all of them (_owner)
            going = {k for k in keys if k not in refused}
            for sym in sorted({by[k].product for k in going}):
                if any(p.product == sym and k not in going for k, p in by.items()):
                    continue
                first = _owner(sym) == desk
                held = first and bool(((st.get("safety") or {}).get(sym) or {}).get("id"))
                for d in (_peers() if first else [_d()]):
                    held = held or await getattr(db, d.trades_coll).find_one(
                        {"product": sym, "status": {"$in": list(OPEN_STATUSES)}}) is not None
                if held:                        # one that keeps the product listed is enough: the rest go
                    k = [k for k in keys if k in going and by[k].product == sym][-1]
                    going.discard(k)
                    refused[k] = (f"{k} is the last {sym} strategy of {name_}, which still looks after an open {sym} "
                                  "trade: delete it once that trade has closed")
            gone = [k for k in keys if k in going]
            n, net = 0, 0.0
            if gone:
                trades = [t for k in gone for t in rows[k]]
                _DELETING.add(desk)
                try:
                    await _delete_now(db, desk, st, {k: by[k] for k in gone}, trades)
                finally:
                    _DELETING.discard(desk)
                real = [t for t in trades if t.get("mode") == "live" and t.get("status") == "closed"]
                n, net = len(real), round(sum(float(t.get("pnl_usd") or 0.0) for t in real), 4)
                logger.info("[premium live %s] deleted with their data: %s (%d records, %d closed real trades, %+.4f USD)",
                            desk, ", ".join(gone), len(trades), n, net)
    out = {"ok": bool(gone), "desk": desk, "deleted": gone, "refused": [{"key": k, "why": w} for k, w in refused.items()],
           "trades": n, "net_usd": net}
    if not gone:
        out["why"] = "; ".join(list(refused.values())[:3])
    return out


async def page_picks() -> dict:
    """What the Premium Strategies page reads to add a strategy (10 Dec 2026): each page desk's title, account, switch,
    the products a page-added strategy may trade there, and each Premium book it lists ("acct|mkt": its lots, its switch,
    when the page added it). Read only."""
    db = _db()
    if db is None:
        return {"ok": False, "why": "the paper desk's database is not configured on this server", "desks": {}}
    await _added_ready(db)
    desks = {}
    for k, prods in PAGE_DESKS.items():
        if k not in DESKS:
            continue
        with _use(k):
            st = await _state(db)
            desks[k] = {"title": _d().title, "account": _d().account or "main", "mode": st.get("mode"),
                        "switched_off": st.get("switched_off"), "products": list(prods),
                        "picks": {_pkey(p): {**{x: c[x] for x in ("contracts", "on")}, "added_at": p.added_at,
                                             "src": p.src} for p in _d().picks for c in (_cfg(st, p),)}}
    return {"ok": True, "desks": desks, "markets": dict(PAGE_PRODUCT), "lots_max": dict(LOTS_MAX),
            "lots_default": LOTS_DEFAULT, "pin_required": REQUIRE_PIN, "confirm": CONFIRM}


# What only one strategy needs said, on every desk that lists it (or the desk named) and only while it does.
STRATEGY_NOTES: tuple[tuple[str | None, str, str, str], ...] = (
    (None, "PR-12", "XAUTUSD", "PR-12 (a Supertrend ladder) sets no stop on paper: its real trades get the protective stop, 3% "
                               "from the fill."),
    (None, "TH-04", "BTCUSD", "TH-04's paper stops have been 15-30% away: on Delta they are pulled in to 7%."),
    ("premium_btc", "PV-04", "BTCUSD", "PV-04's paper record at its pick was not kept: see its paper record now."),
)
_COIN = {"XAUTUSD": "gold", "BTCUSD": "bitcoin", "ETHUSD": "ether"}
_BACKTESTS = (("loses", "loses in its own backtest", "lose in their own backtests"),
              ("earns", "earns too little in its own to mean anything", "earn too little in their own to mean anything"),
              ("never", "was never backtested here", "were never backtested here"),
              ("pooled", "was tested only as part of a family", "were tested only as a family"),
              ("factory", "is graded only by the Strategy Factory's own backtest",
               "are graded only by the Strategy Factory's own backtest"))


def _joined(xs: list[str]) -> str:
    return xs[0] if len(xs) == 1 else f"{', '.join(xs[:-1])} and {xs[-1]}"


def _now_note() -> list[str]:
    """What is on the desk now, counted from its list (25 Dec 2026): how many strategies, on what, and what their backtests
    said; then the lines of STRATEGY_NOTES for those it lists."""
    picks = _d().picks
    if TG.on(_d().key):
        return TG.now_note(len(picks))
    if not picks:
        return ["No strategy is on this desk now. Add one from the Premium Strategies page."]
    n = len(picks)
    by = {c: sum(1 for p in picks if _COIN.get(p.product, p.product) == c)
          for c in dict.fromkeys(_COIN.get(p.product, p.product) for p in picks)}
    what = f"{next(iter(by))} " if len(by) == 1 else ""
    split = f" ({_joined([f'{k} on {c}' for c, k in by.items()])})" if len(by) > 1 else ""
    said = [f"{k} {one if k == 1 else many}" for word, one, many in _BACKTESTS
            if (k := sum(1 for p in picks if str(p.backtest).startswith(word)))]
    out = [f"On this desk now: {n} {what}strateg{'y' if n == 1 else 'ies'}{split}. No backtest proves any of them"
           + (f": {_joined(said)}." if said else ".")]
    have = {(p.acct, p.mkt) for p in picks}
    return out + [text for desk, acct, mkt, text in STRATEGY_NOTES if desk in (None, _d().key) and (acct, mkt) in have]


def _notes() -> list[str]:
    """The desk's notes as the page shows them: what it is, what is on it now, how it works, what was added."""
    fixed = list(_d().notes)
    return fixed[:1] + _now_note() + fixed[1:] + _added_note()


def _added_note() -> list[str]:
    """The desk's notes end with the strategies added from the page, when it has any (10 Dec 2026)."""
    added = [p for p in _d().picks if p.added_at]
    if not added or TG.on(_d().key):
        return []

    def when(p: Pick) -> str:
        try:
            return datetime.fromisoformat(str(p.added_at)).astimezone(IST).strftime("%d %b %H:%M IST")
        except ValueError:
            return str(p.added_at)
    names = ", ".join(f"{p.acct} ({when(p)})" for p in added)
    return [f"Added from the Premium Strategies page: {names}. Each trades real money here "
            "like the others, at its own lots and switch in the table; one added there can be removed there while it "
            "holds no open trade here."]


# -- the read model ------------------------------------------------------------------------------------


def _clean(t: dict) -> dict:
    t = dict(t)
    t["id"] = t.pop("_id")
    return t


# Results (21 Nov 2026): what a desk and each of its strategies did with real money, counted from EVERY trade row (the
# page's "recent" holds only the latest 150): trades, % won, profit factor, t, net P&L, return %, trading days and the
# average a trading day. Return % = net P&L / the most margin the strategy (or the desk) had in use at one time: the
# capital it actually tied up at 10x. (Summing each trade's return on its own margin would let one 4-contract win and
# many 1-contract losses disagree in sign with the net.) A trading day = an IST day on which one of its trades closed.
HELD = ("entering", "open", "closing")


def _margin(t: dict, prods: dict) -> float:
    """The margin a real trade holds: its contracts x contract value x fill / leverage, else what its plan said."""
    p = (prods or {}).get(t.get("product")) or {}
    try:
        cv, lev = float(p.get("contract_value") or 0), float(p.get("leverage") or LEVERAGE)
        n, fill = float(t.get("contracts") or 0), float(t.get("fill") or 0)
        if cv > 0 and lev > 0 and n > 0 and fill > 0:
            return n * cv * fill / lev
        return float((t.get("plan") or {}).get("margin_usd") or 0.0)
    except (TypeError, ValueError):
        return 0.0


def _peak_margin(trades: list, prods: dict, now: float) -> float:
    """The most margin these trades held at one time (an open trade holds it until now)."""
    ev = []
    for t in trades:
        m = _margin(t, prods)
        if m <= 0:
            continue
        o = float(t.get("opened_at") or t.get("created_at") or now)
        c = float(t.get("closed_at") or o) if t.get("status") == "closed" else now
        ev += [(o, 1, m), (max(c, o), 0, -m)]       # at the same second a close frees its margin before an open takes it
    cur = peak = 0.0
    for _, _, m in sorted(ev):
        cur += m
        peak = max(peak, cur)
    return peak


def _record(trades: list, prods: dict, now: float, by_day: bool = False) -> dict:
    """The real-money record of a set of live trades (one strategy's, or a whole desk's)."""
    closed = sorted((t for t in trades if t.get("status") == "closed"), key=lambda t: float(t.get("closed_at") or 0))
    held = [t for t in trades if t.get("status") in HELD]
    pnl = [float(t.get("pnl_usd") or 0.0) for t in closed]
    n, net = len(pnl), sum(pnl)
    wins = sum(1 for x in pnl if x > 0)
    won, lost = sum(x for x in pnl if x > 0), -sum(x for x in pnl if x < 0)
    t_stat = None
    if n >= 2:
        sd = math.sqrt(sum((x - net / n) ** 2 for x in pnl) / (n - 1))
        t_stat = round((net / n) / (sd / math.sqrt(n)), 2) if sd > 0 else None
    peak = _peak_margin(closed + held, prods, now)
    ret = 100.0 * net / peak if n and peak > 0 else None
    # 27 Nov 2026 (the owner's ask, the strategies tables): the capital put into every real trade so far, added up -
    # each trade's own margin at its fill, closed and open - and what it returned: the closed net P&L plus the open
    # trades' P&L now. The owner chose this sum over the peak margin above (which Return % keeps) and the position value.
    invested = sum(_margin(t, prods) for t in closed + held)
    open_usd = sum(float(t.get("unrealised_usd") or 0.0) for t in held)
    returns = net + open_usd
    days: dict[str, list] = {}
    for t, x in zip(closed, pnl):
        d = days.setdefault(t.get("day_closed") or _day(float(t.get("closed_at") or now)), [0, 0, 0.0])
        d[0] += 1
        d[1] += 1 if x > 0 else 0
        d[2] += x
    eq = top = dd = 0.0
    for x in pnl:
        eq += x
        top = max(top, eq)
        dd = min(dd, eq - top)
    holds = [float(t["closed_at"]) - float(t["opened_at"]) for t in closed if t.get("closed_at") and t.get("opened_at")]
    nd = len(days)
    out = {
        "trades": n, "wins": wins, "open": len(held), "win_pct": round(100.0 * wins / n, 1) if n else None,
        "net_usd": round(net, 4), "fees_usd": round(sum(float(t.get("fees") or 0.0) for t in closed), 4),
        "won_usd": round(won, 4), "lost_usd": round(lost, 4), "pf": round(won / lost, 2) if lost > 0 else None,
        "t": t_stat, "peak_margin_usd": round(peak, 4), "return_pct": None if ret is None else round(ret, 2),
        "days": nd, "avg_day_pct": round(ret / nd, 3) if ret is not None and nd else None,
        "avg_day_usd": round(net / nd, 4) if nd else None, "avg_trade_usd": round(net / n, 4) if n else None,
        "avg_trade_pct": round(ret / n, 3) if ret is not None else None,
        "best_usd": round(max(pnl), 4) if pnl else None, "worst_usd": round(min(pnl), 4) if pnl else None,
        "max_dd_usd": round(dd, 4), "avg_hold_s": round(sum(holds) / len(holds)) if holds else None,
        "open_usd": round(open_usd, 4),
        "invested_usd": round(invested, 4), "returns_usd": round(returns, 4),
        "invested_return_pct": round(100.0 * returns / invested, 2) if invested > 0 else None,
        "first_at": min((float(t.get("opened_at") or t.get("created_at") or now) for t in closed + held), default=None),
        "last_at": (float(closed[-1].get("closed_at") or 0) or None) if closed else None,
    }
    if by_day:
        out["by_day"] = [{"day": d, "trades": v[0], "wins": v[1], "pnl_usd": round(v[2], 4),
                          "return_pct": round(100.0 * v[2] / peak, 2) if peak > 0 else None}
                         for d, v in sorted(days.items())]
        out["green_days"] = sum(1 for v in days.values() if v[2] > 0)
    return out


def _results(rows: list, prods: dict, now: float) -> dict:
    """The desk's real-money record (with each IST day) and each strategy's, keyed "acct|mkt"."""
    live = [t for t in rows if t.get("mode") == "live" and t.get("status") in ("closed",) + HELD]
    per: dict[str, list] = {}
    for t in live:
        per.setdefault(f"{t.get('acct')}|{t.get('mkt')}", []).append(t)
    return {"desk": _record(live, prods, now, by_day=True), "per": {k: _record(v, prods, now) for k, v in per.items()}}


# The rank (23 Nov 2026; tiers and the research's other criteria 29 Nov 2026, the owner's "apply this ranking"): every
# strategy of a desk by TIER - Proven, Promising, Unproven, Likely losing - and within a tier by its EXPECTED net R a
# trade, best first. Read only: it changes nothing the desk does.
# The expected net R a trade is estimated from all the evidence a strategy has, and shrunk, because most of these records
# are short and many were picked for a lucky start:
# 1. a prior from its own backtest, discounted: RANK_BT_KEEP of its difference from its desk's average backtest (live
#    results run well below backtests), trusted by its number of trades (sd 1.3 / sqrt(n), scaled the same) plus
#    RANK_DRIFT_SD for the backtest-to-live drift; untested (or graded only by the Strategy Factory, whose replay reads
#    future bars), it starts at its desk's average backtest with RANK_UNTESTED_SD; the H1 templates, whose only test is
#    pooled, at 0 with RANK_POOLED_SD;
# 2. its whole paper record, each trade's net R (at most RANK_R_CLIP either way): trades after its pick count fully, those
#    before at RANK_PRE_W (that record is what got it picked); a record's own spread of R once it has RANK_SD_N trades;
# 3. how its real Delta copies did against their own paper twins (R real - R paper: fees, slippage, late copies), its
#    own pairs weighed against RANK_GAP_K of the desk's.
# Normal-normal: posterior mean = (prior / prior var + sum of R / spread^2) / (1 / prior var + n / spread^2).
# The tier: below zero, Likely losing. Otherwise the LUCK CHECK of its record since the pick (its paper trades since,
# each moved by its real-vs-paper gap; not the ones before, which are what got it picked): the Deflated Sharpe Ratio -
# the Probabilistic Sharpe Ratio against the t-stat that the luckiest of the desk's strategies would show with no edge
# at all (the expected maximum of that many normals), allowing for the record's skew and fat tails. Proven = 95% or
# more with RANK_PROVEN_N trades since the pick, Promising = 80% or more, else Unproven.
# Beside it, never in the order: warnings (its expected R with the paper costs paid twice; its record without its best
# trade; up in most of its IST weeks; its last trades against the ones before; an ON strategy whose daily results move
# with its own), its paper risk (max drawdown, worst losing run, worst trade) and dollars a day at today's size.
RANK_METHOD = ("Rank = tier first (Proven, Promising, Unproven, Likely losing), then the expected net R a trade (R = what "
               "a trade risks at its stop), best first. Expected R: each strategy's own backtest as the starting point, "
               "discounted (half of its difference from its desk's average backtest carries over; an untested one "
               "starts at that average), updated by its whole paper record (trades before it was picked count a "
               "quarter: a good record is what got it picked), then corrected by how its real Delta copies did against "
               "their paper twins. A short record stays near its starting point. Below zero = Likely losing. Above "
               "zero, the luck check: how likely its record since the pick is better than the best that luck alone "
               "gives among this desk's strategies (the Deflated Sharpe Ratio). Proven = 95% or more with 30 or more "
               "trades since the pick, Promising = 80% or more, Unproven = not shown yet.")
_BT_RE = re.compile(r"([+-]?\d+(?:\.\d+)?)R a trade over ([\d,]+)")


def _bt_edge(backtest: str) -> tuple[float, int] | None:
    """A pick's own backtest as (R a trade, trades) when it reports one ("loses: -0.06R a trade over 795 trades")."""
    if not str(backtest or "").startswith(("loses", "earns")):
        return None
    m = _BT_RE.search(backtest)
    return (float(m.group(1)), int(m.group(2).replace(",", ""))) if m else None


def _iso_ts(s) -> float | None:
    try:
        return datetime.fromisoformat(str(s)).timestamp()
    except (TypeError, ValueError):
        return None


def _sd(xs: list) -> float | None:
    n = len(xs)
    if n < 2:
        return None
    m = sum(xs) / n
    return math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1))


def _real_r(t: dict) -> float | None:
    """A closed real trade's net R: its P&L over what it risked at its stop when it went in."""
    try:
        risk = float((t.get("plan") or {}).get("risk_usd") or 0.0) or _trade_risk(t)
        r = float(t.get("pnl_usd") or 0.0) / risk if risk > 0 else None
    except (TypeError, ValueError):
        return None
    return r if r is not None and math.isfinite(r) else None


_N01 = NormalDist()
_EULER_GAMMA = 0.5772156649015329
TIER_ORDER = {"proven": 0, "promising": 1, "unproven": 2, "losing": 3}
IST_S = 19800                  # IST is UTC + 5:30: an IST day or week starts this many seconds earlier than UTC's


def _fnum(v) -> float | None:
    """A finite float, else None."""
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def _luck_bar(n: int) -> float:
    """The t-stat the luckiest of n strategies with no edge at all shows, on average: the expected maximum of n standard
    normals (Bailey and Lopez de Prado's approximation, as the Deflated Sharpe Ratio uses it); 0 for one strategy."""
    if n < 2:
        return 0.0
    return (1 - _EULER_GAMMA) * _N01.inv_cdf(1 - 1 / n) + _EULER_GAMMA * _N01.inv_cdf(1 - 1 / (n * math.e))


def _shape(xs: list) -> tuple[float, float]:
    """A record's skewness and kurtosis; a normal record's (0, 3) under 20 trades, where they mean little."""
    n = len(xs)
    if n < 20:
        return 0.0, 3.0
    m = sum(xs) / n
    v = sum((x - m) ** 2 for x in xs) / n
    if v <= 0:
        return 0.0, 3.0
    return sum((x - m) ** 3 for x in xs) / n / v ** 1.5, sum((x - m) ** 4 for x in xs) / n / v ** 2


def _luck(xs: list, s: float, bar: float) -> tuple[float | None, float | None]:
    """(the chance a record's edge is real after luck, its t-stat): the Probabilistic Sharpe Ratio against the luck bar,
    Phi((SR x sqrt(n - 1) - bar) / sqrt(1 - skew x SR + (kurtosis - 1) / 4 x SR^2)) with SR = its mean R a trade over the
    spread s - the Deflated Sharpe Ratio. (None, None) under 2 trades."""
    n = len(xs)
    if n < 2 or s <= 0:
        return None, None
    sr = sum(xs) / n / s
    g3, g4 = _shape(xs)
    adj = max(0.25, 1.0 - g3 * sr + (g4 - 1.0) / 4.0 * sr * sr)
    return _N01.cdf((sr * math.sqrt(n - 1) - bar) / math.sqrt(adj)), sr * math.sqrt(n)


def _need(edge: float, s: float, bar: float) -> int | None:
    """The trades since its pick that its expected edge needs to pass the luck check at RANK_PROVEN_P (the minimum track
    record length of a normal record), at least RANK_PROVEN_N; None when the edge is not above zero."""
    if edge <= 0 or s <= 0:
        return None
    sr = edge / s
    z = _N01.inv_cdf(RANK_PROVEN_P)
    return max(RANK_PROVEN_N, math.ceil(1 + ((z * math.sqrt(1 + sr * sr / 2) + bar) / sr) ** 2))


def _checks(mine: list, edge: float) -> dict:
    """A strategy's warnings and paper risk from its whole paper record (rs entries): each warning True or False, or
    None while the record is too short to judge it."""
    tr = sorted(mine, key=lambda x: x[0])
    xs = [x[1] for x in tr]
    n, tot = len(xs), sum(xs)
    out: dict = {"n": n}
    # one lucky trade: is its record still positive without its best trade?
    out["wo_best_r"] = round(tot - max(xs), 4) if n >= 2 else None
    out["best_trade"] = (tot > 0 and tot - max(xs) <= 0) if n >= 2 else None
    # steady: up in most of its IST weeks (Monday to Sunday) with a trade
    weeks: dict[int, float] = {}
    for x in tr:
        w = (int((x[0] + IST_S) // 86400) + 3) // 7
        weeks[w] = weeks.get(w, 0.0) + x[1]
    up = sum(1 for v in weeks.values() if v > 0)
    out.update(weeks=len(weeks), weeks_up=up)
    out["uneven"] = (tot > 0 and 2 * up < len(weeks)) if len(weeks) >= RANK_WEEKS_MIN else None
    # fading: its last RANK_RECENT_N trades (the last half under twice that) against the ones before
    if n >= RANK_FADE_MIN_N:
        k = min(RANK_RECENT_N, n // 2)
        rec, old = xs[-k:], xs[:-k]
        out.update(recent_n=k, recent_r=round(sum(rec) / k, 4), older_r=round(sum(old) / len(old), 4))
        out["fading"] = sum(old) > 0 and sum(rec) <= 0
    else:
        out["fading"] = None
    # costs: its expected R with the costs the paper desk recorded paid twice
    cs = [x[3] for x in tr if len(x) > 3 and x[3] is not None]
    if len(cs) >= RANK_COST_MIN_N:
        c = sum(cs) / len(cs)
        out.update(cost_r=round(c, 4), edge_2x_r=round(edge - c, 4))
        out["costs_2x"] = edge > 0 and edge - c <= 0
    else:
        out["costs_2x"] = None
    # its paper risk, in R
    cum = peak = dd = 0.0
    run = worst_run = 0
    for r in xs:
        cum += r
        peak = max(peak, cum)
        dd = max(dd, peak - cum)
        run = run + 1 if r < 0 else 0
        worst_run = max(worst_run, run)
    out.update(max_dd_r=round(dd, 4), worst_run=worst_run, worst_r=round(min(xs), 4) if xs else None)
    return out


def _overlap(picks: list, rs: dict, st: dict | None, now: float) -> dict[str, dict]:
    """Each strategy's closest ON strategy on the desk: the highest correlation of their daily net R over the last
    RANK_LIKE_DAYS IST days, both with trades on at least RANK_LIKE_MIN_DAYS of them. {} without numpy or a pair."""
    try:
        import numpy as np
    except Exception:  # noqa: BLE001 - an extra for the page
        return {}
    d1 = int((now + IST_S) // 86400)
    d0 = d1 - RANK_LIKE_DAYS + 1
    ps, m = [], []
    for p in picks:
        v = [0.0] * RANK_LIKE_DAYS
        for x in rs.get(_pkey(p), []):
            d = int((x[0] + IST_S) // 86400)
            if d0 <= d <= d1:
                v[d - d0] += max(-RANK_R_CLIP, min(RANK_R_CLIP, x[1]))
        if sum(1 for a in v if a) >= RANK_LIKE_MIN_DAYS:
            ps.append(p)
            m.append(v)
    if len(ps) < 2:
        return {}
    a = np.asarray(m, dtype=float)
    a -= a.mean(axis=1, keepdims=True)
    norm = np.sqrt((a * a).sum(axis=1))
    norm[norm == 0] = np.inf
    c = (a @ a.T) / np.outer(norm, norm)
    np.fill_diagonal(c, -np.inf)
    on = np.array([st is None or _cfg(st, p)["on"] for p in ps])
    c[:, ~on] = -np.inf
    out = {}
    for i, p in enumerate(ps):
        j = int(np.argmax(c[i]))
        if np.isfinite(c[i, j]):
            out[_pkey(p)] = {"key": _pkey(ps[j]), "acct": ps[j].acct, "mkt": ps[j].mkt, "corr": round(float(c[i, j]), 3)}
    return out


def _dollars(st: dict | None, p: Pick, mine: list) -> float | None:
    """What one of its trades risks at its stop in dollars at the desk's size today (its own lots, or the desk's dollar
    risk), sized as an entry would size it: the median over its last RANK_RISK_N paper trades. None without the
    product's contract value or a paper trade with an entry and a stop."""
    if st is None:
        return None
    cv = _fnum((((st.get("products") or {}).get(p.product)) or {}).get("contract_value"))
    if not cv or cv <= 0:
        return None
    sizing, lots = _sizing(st), _cfg(st, p)["contracts"]
    vals = []
    for x in sorted(mine, key=lambda x: x[0])[-RANK_RISK_N:]:
        entry, unit = (x[4], x[5]) if len(x) > 5 else (None, None)
        if not entry or not unit or entry <= 0 or unit <= 0:
            continue
        one = unit * cv
        n = min(lots if sizing == "min" else math.floor(_risk(st) / one), math.floor(MAX_NOTIONAL_USD / (entry * cv)))
        vals.append(one * max(n, 0))
    if not vals:
        return None
    vals.sort()
    return vals[len(vals) // 2]


def _per_day(mine: list, now: float) -> float | None:
    """Its paper trades a day: those closed in the last RANK_TPD_DAYS days (fewer when its record is shorter)."""
    if not mine:
        return None
    span = min(float(RANK_TPD_DAYS), max(1.0, (now - min(x[0] for x in mine)) / 86400))
    return sum(1 for x in mine if x[0] >= now - span * 86400) / span


def _rank(picks: list, rs: dict, rows: list, st: dict | None = None) -> dict:
    """Each pick's rank, keyed "acct|mkt": pos (1 = best), its tier, edge_r (expected net R a trade), p_pos, the luck
    check (p_luck, t_post, need_n), the parts, the warnings, its paper risk and dollars a day. rs entries: (exit time,
    net R, id[, cost R, entry, risk a unit]); st (the desk's state) gives each strategy's lots and switch and the
    products' sizes - without it every strategy counts as ON and the dollars are None."""
    def clip(x: float, c: float) -> float:
        return max(-c, min(c, x))
    tested = [e for e in (_bt_edge(p.backtest) for p in picks) if e]
    desk_mu = sum(e[0] for e in tested) / len(tested) if tested else -0.10
    own_sd: dict[str, float] = {}
    for p in picks:
        xs = [clip(x[1], RANK_R_CLIP) for x in rs.get(_pkey(p), [])]
        s = _sd(xs) if len(xs) >= RANK_SD_N else None
        if s:
            own_sd[_pkey(p)] = min(max(s, RANK_SD_MIN), RANK_SD_MAX)
    sds = sorted(own_sd.values())
    sd_desk = sds[len(sds) // 2] if sds else RANK_SD_DEFAULT
    paper_r = {x[2]: x[1] for v in rs.values() for x in v}
    gaps: dict[str, list] = {}
    for t in rows:
        if t.get("mode") != "live" or t.get("status") != "closed" or t.get("_id") not in paper_r:
            continue
        rr = _real_r(t)
        if rr is not None:
            gaps.setdefault(f"{t.get('acct')}|{t.get('mkt')}", []).append(clip(rr - paper_r[t["_id"]], RANK_GAP_CLIP))
    allg = [g for v in gaps.values() for g in v]
    g_desk = sum(allg) / len(allg) if allg else 0.0
    sg = (_sd(allg) if len(allg) >= 3 else None) or 0.5
    now, bar = _now(), _luck_bar(len(picks))
    like = _overlap(picks, rs, st, now)
    out: dict[str, dict] = {}
    for p in picks:
        k = _pkey(p)
        bt = _bt_edge(p.backtest)
        if bt:
            mu0 = desk_mu + RANK_BT_KEEP * (bt[0] - desk_mu)
            tau = math.sqrt((RANK_BT_KEEP * RANK_SD_DEFAULT) ** 2 / max(bt[1], 1) + RANK_DRIFT_SD ** 2)
            kind = "backtest"
        elif str(p.backtest).startswith("pooled only"):
            mu0, tau, kind = 0.0, RANK_POOLED_SD, "pooled"
        else:
            mu0, tau, kind = desk_mu, RANK_UNTESTED_SD, "untested"
        t_pick = _iso_ts(p.picked_at or _d().picked_at) or 0.0
        mine = rs.get(k, [])
        pre = [clip(x[1], RANK_R_CLIP) for x in mine if x[0] < t_pick]
        post = [clip(x[1], RANK_R_CLIP) for x in mine if x[0] >= t_pick]
        s = own_sd.get(k, sd_desk)
        prec = 1.0 / tau ** 2 + (RANK_PRE_W * len(pre) + len(post)) / s ** 2
        mean = (mu0 / tau ** 2 + (RANK_PRE_W * sum(pre) + sum(post)) / s ** 2) / prec
        g = gaps.get(k, [])
        gap = (sum(g) + RANK_GAP_K * g_desk) / (len(g) + RANK_GAP_K) if allg else 0.0
        var = 1.0 / prec + ((sg ** 2) / (len(g) + RANK_GAP_K) if allg else 0.0)
        edge, sd = mean + gap, math.sqrt(var)
        # the luck check: the record since the pick, each trade as a real copy would have done (its gap); its chance only
        # from RANK_PROVEN_N trades (a chance from a handful of trades is noise), its t-stat from 2
        p_luck, t_post = _luck([x + gap for x in post], s, bar)
        if len(post) < RANK_PROVEN_N:
            p_luck = None
        tier = ("losing" if edge < 0 else "proven" if p_luck is not None and p_luck >= RANK_PROVEN_P
                else "promising" if p_luck is not None and p_luck >= RANK_PROMISING_P else "unproven")
        chk = _checks(mine, edge)
        lk = like.get(k)
        flags = {f: chk.pop(f) for f in ("costs_2x", "best_trade", "uneven", "fading")}
        flags["overlap"] = None if lk is None else lk["corr"] >= RANK_LIKE_CORR
        risk = {f: chk.pop(f) for f in ("max_dd_r", "worst_run", "worst_r")}
        usd_risk, per_day = _dollars(st, p, mine), _per_day(mine, now)
        risk["max_dd_usd"] = None if usd_risk is None else round(risk["max_dd_r"] * usd_risk, 4)
        out[k] = {"edge_r": round(edge, 4), "sd_r": round(sd, 4),
                  "p_pos": round(0.5 * (1.0 + math.erf(edge / sd / math.sqrt(2.0))), 4) if sd > 0 else float(edge > 0),
                  "prior_r": round(mu0, 4), "prior_sd": round(tau, 4), "prior": kind, "bt_r": bt[0] if bt else None,
                  "pre_n": len(pre), "post_n": len(post), "post_r": round(sum(post) / len(post), 4) if post else None,
                  "paper_r": round(mean, 4), "gap_r": round(gap, 4), "gap_n": len(g),
                  "tier": tier, "p_luck": None if p_luck is None else round(p_luck, 4),
                  "t_post": None if t_post is None else round(t_post, 3), "luck_n": len(picks), "luck_bar": round(bar, 3),
                  "need_n": _need(edge, s, bar), "s_r": round(s, 3), "flags": flags, "checks": {**chk, "like": lk},
                  "risk": risk, "usd_risk": None if usd_risk is None else round(usd_risk, 4),
                  "per_day": None if per_day is None else round(per_day, 3),
                  "usd_day": None if usd_risk is None or per_day is None else round(edge * per_day * usd_risk, 4)}
    order = sorted(out, key=lambda k: (TIER_ORDER[out[k]["tier"]], -out[k]["edge_r"], -(out[k]["p_luck"] or 0.0),
                                       -out[k]["p_pos"], k))
    for n, k in enumerate(order, start=1):
        out[k].update(pos=n, of=len(order))
    return out


async def _rank_cached(view: dict, rows: list, st: dict) -> dict:
    """The desk's rank, worked out in a thread (the desks' loops share this event loop) and kept with the paper view it
    was worked out from (a new one is read at most every PAPER_TTL_S) until anything else it reads changes: the picks,
    the closed real trades, the lots and switches, the sizing, the products' sizes."""
    closed = [t for t in rows if t.get("mode") == "live" and t.get("status") == "closed"]
    sig = (tuple(_pkey(p) for p in _d().picks), len(closed),
           max((float(t.get("closed_at") or t.get("updated_at") or 0) for t in closed), default=0.0),
           json.dumps(st.get("pick_cfg") or {}, sort_keys=True, default=str), _sizing(st), _risk(st),
           json.dumps({k: (v or {}).get("contract_value") for k, v in (st.get("products") or {}).items()},
                      sort_keys=True, default=str))
    hit = view.get("rank_memo")
    if hit is not None and hit[0] == sig:
        return hit[1]
    out = await asyncio.to_thread(_rank, list(_d().picks), view.get("rs") or {}, rows, st)
    view["rank_memo"] = (sig, out)
    return out


# The page's lot conversions (24 Nov 2026): what one contract of each product is worth now, in dollars and rupees.
QUOTE_TTL_S = 60          # a product's price is asked of Delta at most once a minute for the page
QUOTE_WAIT_S = 2.0        # ... and the page never waits longer than this for it (the read goes on in the background)
MARK_FRESH_S = 600        # an open trade's mark (updated every pass) younger than this is the price
FX_TTL_S = 600
_QUOTES: dict[str, tuple[float, float]] = {}     # product -> (price, when)
_QUOTE_TASKS: dict[str, asyncio.Task] = {}
_FX: dict = {"rate": None, "asof": None, "at": 0.0}
_FX_TASK: list = [None]


async def _read_quote(sym: str) -> None:
    try:
        q = await D.ticker(sym)
        px = float(q.get("mark") or 0) or (float(q.get("bid") or 0) + float(q.get("ask") or 0)) / 2
        if px > 0:
            _QUOTES[sym] = (px, _now())
    except Exception:  # noqa: BLE001 - a read for the page only
        logger.debug("[premium live] %s: no quote for the page", sym, exc_info=True)


async def _prices(db, products: list[str]) -> dict:
    """Each product's latest price for the page's lot conversions: the freshest mark of any desk's open real trade on
    it (updated every pass), else one public ticker read at most every QUOTE_TTL_S, never waited on longer than
    QUOTE_WAIT_S. A product with neither is left out (the page then shows lots without their money). Never raises."""
    out: dict = {}
    for sym in products:
        best = None
        try:
            for d in DESKS.values():
                async for t in getattr(db, d.trades_coll).find({"product": sym, "status": {"$in": ["open", "closing"]},
                                                               "mark": {"$gt": 0}}, {"mark": 1, "updated_at": 1}):
                    at = float(t.get("updated_at") or 0)
                    if best is None or at > best[1]:
                        best = (float(t["mark"]), at)
        except Exception:  # noqa: BLE001
            best = None
        if best is None or _now() - best[1] > MARK_FRESH_S:
            hit = _QUOTES.get(sym)
            if hit is None or _now() - hit[1] > QUOTE_TTL_S:
                task = _QUOTE_TASKS.get(sym)
                if task is None or task.done():
                    task = _QUOTE_TASKS[sym] = asyncio.create_task(_read_quote(sym))
                try:
                    await asyncio.wait_for(asyncio.shield(task), QUOTE_WAIT_S)
                except Exception:  # noqa: BLE001 - slow or failed: the page goes on without it
                    pass
                hit = _QUOTES.get(sym) or hit
            if hit is not None and (best is None or hit[1] > best[1]):
                best = hit
        if best is not None:
            out[sym] = {"price": round(best[0], 6), "at": round(best[1], 3)}
    return out


async def _read_fx() -> None:
    try:
        from app.services import gold_desk
        rate, asof = await gold_desk.usd_inr()
        if rate:
            _FX.update(rate=float(rate), asof=asof, at=_now())
    except Exception:  # noqa: BLE001 - a read for the page only
        logger.debug("[premium live] USD/INR unavailable for the page", exc_info=True)


async def _usd_inr() -> dict | None:
    """USD/INR for the page's rupee figures: the Gold Desk's reader (Yahoo INR=X), refreshed every FX_TTL_S in the
    background and never waited on longer than QUOTE_WAIT_S; None until it has been read once. Never raises."""
    if not _FX["rate"] or _now() - float(_FX["at"] or 0) > FX_TTL_S:
        task = _FX_TASK[0]
        if task is None or task.done():
            task = _FX_TASK[0] = asyncio.create_task(_read_fx())
        try:
            await asyncio.wait_for(asyncio.shield(task), QUOTE_WAIT_S)
        except Exception:  # noqa: BLE001
            pass
    if not _FX["rate"]:
        return None
    return {"rate": round(float(_FX["rate"]), 4), "asof": _FX["asof"], "source": "Yahoo INR=X (the Gold Desk's reader)"}


def _strategy_level(rows: list, other: list, own_today: float, results: dict | None, books: list) -> dict:
    """6 Dec 2026 (the owner: "all set addition should happen at the strategy level - a strategy in several sets that made
    $1 adds $1 once when every set is added up"): a book's real-money figures over its strategies' real trades on EVERY
    book that lists them - its own real trades and the other books' real trades of its strategies (`other`, read by
    _history), the way each strategy's row counts them - for the book's own boxes and results on the page. Read only.
    The book's own today, totals, results and open list stay its own record: the account checks, Close now and the
    page's all-desks boxes read those, so each real trade counts once there. `open` here = the other books' open trades
    of its strategies, each naming its book (closed from that book); `results` = _results over both (the caller's)."""
    day = _day()
    other = [t for t in other if t.get("mode") == "live"]
    closed = ([t for t in rows if t.get("mode") == "live" and t.get("status") == "closed"]
              + [t for t in other if t.get("status") == "closed"])
    today = (own_today
             + sum(float(t.get("pnl_usd") or 0.0) for t in other if t.get("status") == "closed" and t.get("day_closed") == day)
             + sum(float(t.get("unrealised_usd") or 0.0) for t in other if t.get("status") in ("open", "closing")))
    held = sorted((t for t in other if t.get("status") in HELD), key=lambda t: -float(t.get("created_at") or 0))
    return {"today": round(today, 4),
            "totals": {"trades": len(closed), "wins": sum(1 for t in closed if (t.get("pnl_usd") or 0) > 0),
                       "pnl_usd": round(sum(float(t.get("pnl_usd") or 0) for t in closed), 4),
                       "fees_usd": round(sum(float(t.get("fees") or 0) for t in closed), 4)},
            "results": results, "open": [_clean(t) for t in held], "books": list(books)}


async def _status_one() -> dict:
    db = _db()
    if db is None:
        return {"configured_db": False}
    st = await _state(db)
    rows = [t async for t in _tc(db).find({})]
    rows.sort(key=lambda t: -(float(t.get("created_at") or 0)))
    try:
        hist = await _history(db)
    except Exception:                                  # an extra for the page: never let it break what it reads
        logger.exception("premium live %s: history not read", _d().key)
        hist = None
    # 6 Dec 2026 (the owner: a strategy's data the same in every set that lists it): its live counts and results
    # count its real trades on the other desks too; the desk's own totals, open list and rank stay its own
    other = list((hist or {}).get("_rows") or [])
    per: dict[str, dict] = {}
    for t in rows + other:
        if t.get("status") not in ("closed", "open", "closing", "entering"):
            continue
        x = per.setdefault(f"{t['mode']}|{t['acct']}|{t['mkt']}", {"trades": 0, "wins": 0, "pnl_usd": 0.0, "open": 0})
        if t["status"] == "closed":
            x["trades"] += 1
            x["wins"] += 1 if (t.get("pnl_usd") or 0) > 0 else 0
            x["pnl_usd"] = round(x["pnl_usd"] + float(t.get("pnl_usd") or 0.0), 4)
        else:
            x["open"] += 1
    view = await _paper_view(db, st)
    try:
        res = _results(rows, st.get("products") or {}, _now())
        allr = (_results(rows + other, {**((hist or {}).get("_prods") or {}), **(st.get("products") or {})}, _now())
                if other else res)             # with the other books' trades of its strategies (the strategy level)
        comb = allr["per"]
    except Exception:                                  # extras for the page: never let them break what it reads
        logger.exception("premium live %s: results not counted", _d().key)
        res, allr, comb = None, None, None
    rank = None
    if view is not None:
        try:
            rank = await _rank_cached(view, rows, st)
        except Exception:                              # an extra for the page: never let it break what it reads
            logger.exception("premium live %s: rank not computed", _d().key)
    empty = {"trades": 0, "wins": 0, "sum_r": 0.0, "open": [], "last_t": None}
    picks = []
    for p in _d().picks:
        picks.append({**asdict(p), "live": per.get(f"live|{p.acct}|{p.mkt}"), "shadow": per.get(f"shadow|{p.acct}|{p.mkt}"),
                      "paper": None if view is None else view["per"].get(f"{p.acct}|{p.mkt}", empty),
                      "results": None if comb is None else comb.get(f"{p.acct}|{p.mkt}"),
                      "cfg": {**_cfg(st, p), "max": _lots_max(p.product)},
                      "rank": None if rank is None else rank.get(_pkey(p)),
                      "history": None if hist is None else hist["per"].get(f"{p.acct}|{p.mkt}")})
    today = {m: await _day_pnl(db, m, None) for m in ("live", "shadow")}
    totals = {}
    for m in ("live", "shadow"):
        closed = [t for t in rows if t.get("mode") == m and t.get("status") == "closed"]
        totals[m] = {"trades": len(closed), "wins": sum(1 for t in closed if (t.get("pnl_usd") or 0) > 0),
                     "pnl_usd": round(sum(float(t.get("pnl_usd") or 0) for t in closed), 4),
                     "fees_usd": round(sum(float(t.get("fees") or 0) for t in closed), 4),
                     "skipped": sum(1 for t in rows if t.get("mode") == m and t.get("status") == "skipped"),
                     "errors": sum(1 for t in rows if t.get("mode") == m and t.get("status") == "error")}
    try:                                               # 6 Dec 2026: the book's figures at the strategy level (read only)
        level = _strategy_level(rows, other, today["live"], None if allr is None else allr["desk"],
                                (hist or {}).get("desks") or [])
    except Exception:                                  # an extra for the page: never let it break what it reads
        logger.exception("premium live %s: strategy-level figures not counted", _d().key)
        level = None
    return {
        **({"subaccount": await _sub_view()} if _acc() else {}),    # 8 Dec 2026: the sub-account's own boxes
        "configured_db": True, "keys": _keys_ok(), "pin_set": _pin_ok(None) is not None, "pin_required": REQUIRE_PIN,
        "mode": st.get("mode"), "since": st.get("since"), "armed_at": st.get("armed_at"),
        "switched_off": st.get("switched_off"), "last_error": st.get("last_error"), "last_error_at": st.get("last_error_at"),
        "errors_in_row": st.get("errors_in_row"), "last_cycle_at": st.get("last_cycle_at"), "wallet": st.get("wallet"),
        "wallet_at": st.get("wallet_at"), "products": st.get("products"),
        "limits": {"risk_usd": _risk(st), "risk_cap_usd": _d().risk_usd, "risk_min_usd": RISK_MIN_USD,
                   "risk_set_at": st.get("risk_set_at"), "sizing": _sizing(st), "daily_stop_usd": _d().daily_stop_usd,
                   "max_notional_usd": MAX_NOTIONAL_USD, "leverage": LEVERAGE, "max_lag_s": _d().max_lag_s,
                   "drift_frac": DRIFT_FRAC, "tick_s": TICK_S, "follow_all": _d().follow_all,
                   "daily_stop_on": not _d().follow_all, "contract_cap_on": not _d().follow_all,
                   "waiting": len(_WAITING.get(_d().key, {})),
                   "pick_cfg": True, "lots_default": LOTS_DEFAULT, "lots_max": dict(LOTS_MAX),
                   "close_trade": True,        # this server closes one trade on the owner's ask (2 Dec 2026)
                   "book_closed": True, "close_unmanaged": True,    # ... and matches the account from the page (3 Dec)
                   "match_account": True,      # ... with one order for the difference (4 Dec)
                   "delete_pick": True,        # ... and deletes a switched-off strategy with its data (25 Dec 2026)
                   "delete_hides": True},      # ... from the P&L & Activity Tracker and the notes too
        "pick_log": [x for x in (st.get("pick_log") or []) if isinstance(x, dict)][-30:], "rank_method": RANK_METHOD,
        "today": today, "totals": totals, "picked_at": _d().picked_at, "picks": picks,
        "results": None if res is None else res["desk"],
        # 6 Dec 2026 (the owner): its boxes and results over its strategies' real trades on every book that lists them
        "strategy_level": level,
        "desk": _d().key, "title": _d().title, "desk_products": _d().products,
        "open": [_clean(t) for t in rows if t.get("status") in ("entering", "open", "closing")],
        "recent": [_clean(t) for t in rows[:150]], "notes": _notes(),
        "signals": None if view is None else view["signals"],
        "paper_view": None if view is None else {k: view[k] for k in ("at", "paper_age_s", "gold_desk_age_s", "factory_age_s")
                                                          if k in view},
        # the page's lot conversions (24 Nov); a Telegram desk's only for what its lots are counted in and what it holds
        "quotes": await _prices(db, _d().products if not TG.on(_d().key) else sorted(
            {TG.SIZED_IN[_d().key]} | {t["product"] for t in rows if t.get("status") in HELD})),
        "usd_inr": await _usd_inr(),
        "protection": await _protection(db),
        "history": None if hist is None else {k: hist.get(k) for k in ("desk", "title", "desks", "results",
                                                                     "trades")},
        "books": await _books_safe(db),        # the account vs every desk's trades: the page's caution (1 Dec 2026)
        # 1 Jan 2027: a sub-account now has two desks, so its page needs every open trade on it to split Delta's figure
        **({"account_open": await _account_open(db)} if _acc() else {}),
        **({"telegram": await TG.view(db)} if TG.on(_d().key) else {}),
    }


async def _account_open(db) -> list[dict]:
    """Every open real trade of the desks on the current desk's Delta account, each naming its desk (the page only)."""
    out = []
    for d in _peers():
        async for t in getattr(db, d.trades_coll).find(
                {"mode": "live", "status": {"$in": ["open", "closing"]}},
                {"product": 1, "side": 1, "contracts": 1, "fill": 1, "unrealised_usd": 1, "entry_fee": 1, "mark": 1,
                 "status": 1, "mode": 1}):
            out.append({**_clean(t), "desk": d.key})
    return out


SUB_VIEW_TTL_S = 60.0           # a sub-account's own boxes (its user id and wallet) are read at most this often ...
_SUB_VIEW: dict[str, dict] = {}
_SUB_TASKS: dict[str, asyncio.Task] = {}


async def _read_sub(acct: str) -> None:
    c = _client(acct)
    try:
        # the user id's last four digits only: this read is served to the page, and the page needs no login
        got = {"uid": [f"…{u[-4:]}" for u in await c.user_ids()], "wallet": await c.wallet(), "positions": [
            {"symbol": v.get("symbol"), "size": v.get("size"), "entry": v.get("entry")}
            for v in (await c.positions()).values()], "error": None}
    except Exception as exc:  # noqa: BLE001 - a read for the page only
        got = {"error": str(exc)[:240]}
    _SUB_VIEW[acct] = {**(_SUB_VIEW.get(acct) or {}), **got, "at": _now()}


async def _sub_view() -> dict:
    """The current desk's sub-account for its page (8 Dec 2026, read only): its name, whether its keys are set (never
    the keys), and, read at most every SUB_VIEW_TTL_S in the background and never waited on longer than QUOTE_WAIT_S,
    the Delta account its key reads (user id), its wallet and what it holds. Never raises."""
    a = _acc()
    out = {"account": a, "title": ACCOUNTS[a]["title"], "keys": _keys_ok()}
    if not out["keys"]:
        return out
    try:
        hit = _SUB_VIEW.get(a)
        if hit is None or _now() - float(hit.get("at") or 0) > SUB_VIEW_TTL_S:
            task = _SUB_TASKS.get(a)
            if task is None or task.done():
                task = _SUB_TASKS[a] = asyncio.create_task(_read_sub(a))
            try:
                await asyncio.wait_for(asyncio.shield(task), QUOTE_WAIT_S)
            except Exception:  # noqa: BLE001 - slow or failed: the page goes on without it
                pass
        out.update({k: v for k, v in (_SUB_VIEW.get(a) or {}).items() if k in ("uid", "wallet", "positions", "error",
                                                                                "at")})
    except Exception:  # noqa: BLE001
        logger.exception("premium live %s: the sub-account view failed", _d().key)
    return out


HISTORY_TRADES_N = 400          # a second book's history list: its strategies' latest real trades on the other desk


async def _history(db) -> dict | None:
    """28 Nov 2026 (the owner's ask, the Premium 7 tab): a second book whose strategies already traded real money on
    another desk (Desk.history_from) shows their record there - each strategy's results, and their real trades there,
    closed and open, newest first. Read only, and apart from this book's own trades, results and P&L, which stay its
    own; nothing that trades (the account check, the entries) reads it.

    5 Dec 2026 (the owner: "the trade history will be shared on each desk if the strategy is part of that desk"): EVERY
    desk shows its strategies' real trades on every OTHER desk that lists them (and on its history_from desk), each row
    with its desk (`book`). `desk` names the one desk they came from, or "others" ("other books") when several did;
    `desks` lists them. None when no other desk lists any of its strategies and it names none."""
    me = _d()
    keys = {(p.acct, p.mkt) for p in me.picks}
    srcs = [d.key for d in _peers() if d.key != me.key and (d.key == me.history_from or keys & set(d.pick))]
    if not keys or not srcs:
        return None
    accts, mkts = sorted({a for a, _m in keys}), sorted({m for _a, m in keys})
    rows: list = []
    got: list[str] = []
    prods: dict = {}
    for k in srcs:
        part = [dict(t, book=k) async for t in getattr(db, DESKS[k].trades_coll).find(
            {"mode": "live", "acct": {"$in": accts}, "mkt": {"$in": mkts},
             "status": {"$in": ["closed", "open", "closing", "entering"]}})]
        part = [t for t in part if (t.get("acct"), t.get("mkt")) in keys]
        if part:
            got.append(k)
            rows += part
            with _use(k):
                for sym, spec in ((await _state(db)).get("products") or {}).items():
                    prods.setdefault(sym, spec)
    if not got and me.history_from not in srcs:
        return None
    one = got[0] if len(got) == 1 else (me.history_from if not got else None)
    res = _results(rows, prods, _now())
    rows.sort(key=lambda t: -float(t.get("created_at") or 0))
    return {"desk": one or "others", "title": DESKS[one].title if one else "other books", "desks": got,
            "per": res["per"], "results": res["desk"], "trades": [_clean(t) for t in rows[:HISTORY_TRADES_N]],
            "_rows": rows, "_prods": prods}         # 6 Dec 2026: for the status's per-strategy figures, never sent


async def _protection(db) -> dict | None:
    """How this desk's stops and targets are watched (28 Nov 2026), for the page: per hybrid product, the stops resting
    on Delta and the ones watched here (all desks on the product together), the safety stop, and the watcher."""
    try:
        prods = [p for p in _d().products if p in APP_STOP_PRODUCTS]
        if not prods:
            return None
        out = {"slots": STOP_SLOTS, "products": {}}
        for sym in prods:
            rows = await _hybrid_rows(db, sym, OPEN_STATUSES)
            resting = sum(1 for _k, t in rows if (t.get("legs") or {}).get("stop_id"))
            with _use(_owner(sym)):
                ost = await _state(db)
            q = _LIVEQ.get(sym) or {}
            out["products"][sym] = {
                "resting": resting, "watched": sum(1 for _k, t in rows if (t.get("legs") or {}).get("stop_app")
                                                   and not (t.get("legs") or {}).get("stop_id")),
                "safety": (ost.get("safety") or {}).get(sym) or None, "safety_fired": ost.get("safety_fired"),
                "quote_age_s": round(_now() - float(q["at"]), 1) if q.get("at") else None, "quote_src": q.get("src")}
        out["watcher"] = {"checked_s_ago": round(_now() - float(_WATCH["at"]), 1) if _WATCH["at"] else None,
                          "closed": _WATCH["closed"], "errors": _WATCH["errors"], "last_error": _WATCH["last_error"]}
        return out
    except Exception:  # noqa: BLE001 - an extra for the page: never let it break what it reads
        logger.exception("premium live %s: protection not read", _d().key)
        return None


async def status(desk: str = "gold") -> dict:
    """What a desk's page reads (the gold desk unless named)."""
    if desk not in DESKS:
        return {"error": f"unknown desk {desk!r}"}
    await _added_ready(_db())                   # 10 Dec 2026: a read before the first pass lists the page-added ones too
    with _use(desk):
        return await _status_one()


# Each strategy's real-money days (2 Dec 2026, the owner's ask: the Premium Strategies leaderboard's daily boxes, win and
# loss days and "View all details" on the Delta Exchange Live Trading module's strategies tables). READ ONLY: it reads the
# desk's trade rows and changes nothing. A day = the IST day a real trade CLOSED, as Results counts its trading days, so
# a strategy's days add up to its Net P&L and their number is its Trading days. With `key` ("acct|mkt"), also that
# strategy's every real trade (closed and held), newest first, for its details panel.
DAYS_FIELDS = ("acct", "mkt", "product", "side", "contracts", "fill", "exit_price", "mark", "status", "pnl_usd", "fees",
               "unrealised_usd", "close_reason", "opened_at", "closed_at", "created_at", "day_closed")


def _days_of(rows: list, now: float) -> dict[str, list]:
    """Closed real trades by strategy and IST close day: {"acct|mkt": [[day, trades, wins, net_usd], ...]}, oldest first."""
    per: dict[str, dict[str, list]] = {}
    for t in rows:
        if t.get("mode") != "live" or t.get("status") != "closed":
            continue
        x = float(t.get("pnl_usd") or 0.0)
        d = per.setdefault(f"{t.get('acct')}|{t.get('mkt')}", {}).setdefault(
            t.get("day_closed") or _day(float(t.get("closed_at") or now)), [0, 0, 0.0])
        d[0] += 1
        d[1] += 1 if x > 0 else 0
        d[2] += x
    return {k: [[d, v[0], v[1], round(v[2], 4)] for d, v in sorted(m.items())] for k, m in per.items()}


async def days(desk: str = "gold", key: str | None = None) -> dict:
    """Every strategy's real-money days on a desk, and with `key` that strategy's real trades (read only).

    5 Dec 2026 (the owner: a strategy's trade list is the same in every set that has it): with `key`, its real
    trades on EVERY desk that lists it (this one too), newest first, each naming its desk (`book`); `books` the desks
    they came from. 6 Dec 2026: each strategy's days count its closed real trades on every desk that lists it too."""
    if desk not in DESKS:
        return {"error": f"unknown desk {desk!r}"}
    with _use(desk):
        db = _db()
        if db is None:
            return {"configured_db": False}
        now = _now()
        proj = {f: 1 for f in DAYS_FIELDS} | {"mode": 1}
        rows = [t async for t in _tc(db).find({"mode": "live", "status": "closed"}, proj)]
        # 6 Dec 2026: a strategy's days count its closed real trades on every desk that lists it (the same boxes in every set)
        keys = set(_d().pick)
        if keys:
            accts, mkts = sorted({a for a, _m in keys}), sorted({m for _a, m in keys})
            for d in _peers():             # 8 Dec 2026: the desks on this desk's account
                k = d.key
                if k == desk or not (keys & set(d.pick)):
                    continue
                rows += [t async for t in getattr(db, d.trades_coll).find(
                    {"mode": "live", "status": "closed", "acct": {"$in": accts}, "mkt": {"$in": mkts}}, proj)
                    if (t.get("acct"), t.get("mkt")) in keys]
        out: dict = {"configured_db": True, "desk": desk, "at": now, "days": _days_of(rows, now)}
        if key:
            acct, _, mkt = str(key).partition("|")
            mine: list = []
            books: list[str] = []
            for d in _peers():                 # this desk and every other desk that lists the strategy (5 Dec), on
                k = d.key                      # this desk's account (8 Dec)
                if k != desk and (acct, mkt) not in d.pick:
                    continue
                part = [dict(t, book=k) async for t in getattr(db, d.trades_coll).find(
                    {"mode": "live", "status": {"$in": ["closed", *HELD]}, "acct": acct, "mkt": mkt}, proj)]
                if part:
                    books.append(k)
                    mine += part
            mine.sort(key=lambda t: -float(t.get("opened_at") or t.get("created_at") or 0))
            out["key"] = f"{acct}|{mkt}"
            out["trades"] = [_clean(t) for t in mine]
            out["books"] = books
        return out
