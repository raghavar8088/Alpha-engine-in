# 20 strongest shares, paper account: the rules
Written on 27 Dec 2026, before the first purchase, on the owner's word ("YES, START THE 20 STRONGEST SHARES ON PAPER FROM 1 JANUARY"). The rules do not change while the account runs. Another rule would be another account.

## Start
- Paper money: Rs 10,00,000. No borrowed money, only buying, no real order is ever placed.
- First list: after the close of Thursday 31 December 2026. First purchases: Friday 1 January 2027. Nothing before that day is traded or filled in later.

## The list, made after the close of the last session of every month
1. **The 200 most traded companies of NSE**: highest average traded value of the last 126 sessions. The company must have traded in the normal series (EQ) on that day and have at least 253 sessions of its own prices. Funds (ETFs) are left out.
2. **Only rising shares**: the close is above the average of the share's last 200 closes.
3. **Strength** = close 21 sessions ago / close 189 sessions ago - 1. This is the gain of about 8 months. The last month is left out, because shares that jumped in the last month often fall back.
4. **The 20 strongest are on the list.** Same strength: the share with more traded value comes first. If fewer than 20 shares are rising, the empty places stay in cash.

## Buying and selling, on the first session after the list
- Price: NSE's official average price of that day.
- Every share on the list gets 1/20 of the account (about Rs 50,000 at the start).
- A share that is no longer on the list is sold completely. A share that stays is kept; only the difference to 1/20 is bought or sold, and only if it is Rs 2,000 or more. Whole shares only.
- Order of the day: complete sales, then part sales, then purchases (largest amount first; equal amounts in the order of the list), as far as the cash goes.
- A share with one single price on that day (locked at its limit) or with no trade: a purchase is dropped for the month; a complete sale waits for the next session with a real price.
- Costs: 0.25% of every purchase and every sale (taxes, charges and a slightly worse price), and Rs 16 for each company sold.
- No stop-loss, no target, no sale between two lists. This is how the rule was tested.

## Splits, bonus issues, rights issues, demergers, dividends
- They come from NSE's list of corporate actions of the same day.
- Split and bonus issue: the number of shares changes; a part of a share is paid out in cash.
- Rights issue and demerger: the value the holder receives is booked as cash on that day.
- Dividend: booked as cash on the ex-date, before tax.
- For the list, old prices are corrected for all of these except dividends. If a share opens more than 22% lower or 35% higher than its last close and NSE's list says nothing, it counts as such an action for the list and the page shows a warning. For a share the account holds, such a fall counts as a real loss.
- If NSE's list is wrong or has no ratio, a correction is written in by_hand.csv with date, source and reason, and the page shows it. Trades already booked are never changed.
- No price for more than 30 days: counted as sold at the last close, with costs.

## Comparison
- NIFTY 500 with dividends, Rs 10,00,000 from 31 December 2026, without costs. The dividends are estimated from the dividend yield NSE publishes every day.

## What to expect (test of this rule on 2014 to 2024, all NSE companies, costs taken off)
- +26.5% a year, NIFTY 500 with dividends +16.0% a year.
- 82 of 132 months ended with a profit. Average month +2.2%, best +22.5%, worst -22.8%.
- 3 of 11 years ended with a loss (-15.8%, -8.7%, -1.3%). Deepest fall -45.6%, from January 2018 to March 2020.
- After 12 months: 8 of 10 times between -8% and +97%, middle +21.5%. In 77% of the 12-month periods there was a profit, in 68% it was better than NIFTY 500.
- The real result will probably be lower than the test, because the rule was chosen after looking at old years.

## When it is judged
- Not after one month and not after three: that is luck, in either direction.
- First judgement after 12 months, on 31 December 2027: profit or loss after costs, and better or worse than NIFTY 500 with dividends.
- Sign that something is wrong: more than 23 points behind NIFTY 500 after 12 months, or a fall of more than 46% from the top. Both would be worse than anything in the 11 years tested.

## Addition of 27 December 2026, 14:35, before the start (no purchase had been made)
- Found while testing the program, not covered above: if a share the account holds opens more than 35% higher than its last close and NSE's list says nothing, it counts as shares put together (for example 10 old shares become 1 new one). The number of shares is reduced, no gain is booked, and the page shows a warning. Example: CCAVENUE on 19 October 2026, from Rs 13.83 to Rs 135.65.
- Nothing else was changed. The first version (md5 2a52fa83e633aabe3aaf7e6becb2f2af, 14:14) is kept as kept/RULES_first_seal_1414.md.
