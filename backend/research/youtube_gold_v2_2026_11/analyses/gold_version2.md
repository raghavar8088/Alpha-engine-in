# Gold Version 2 (2026-11-29)

100 channels listed (98 found on YouTube), 65 videos picked from 32 channels, 64 read from their captions. 18 strategies coded (version v1, Rs 10 lakh each on Delta XAUTUSD from 2026-12-01T04:00:00Z), 37 methods not coded (8 incomplete, 9 repeats, 17 concepts, 3 need data the desk lacks). None was backtested.

Batch 2 (2026-12-02): 53 YouTube searches (1009 results); 69 videos picked, 69 read; 25 strategies coded (Rs 10 lakh each from 2026-12-03T17:00:00Z), 45 not coded (16 incomplete, 10 repeats, 8 concepts, 11 ambiguous or needing data the desk lacks).

## TNU-01 15-minute breakout of a clean level, a retest candle with a wick, a stop order at its break
Trading Nut (Daniel Holmes) - https://youtu.be/-S3Tlg_F-Oo (My 15-Minute Range Strategy for Gold (No Indicators))

A funded gold trader's breakout playbook: a level with clean traffic to its left, a 15-minute candle closing through it, then the next candle retests and leaves a wick; a stop order at the break of the candle sends him in, the stop sits beyond that wick, 80% comes off at 80% of the way to 1R with the stop to break-even.

- [E] Level: The level must have clean traffic to its immediate left on the 15-minute chart (one-coloured candles, no congestion). "there must be just a one colored candle" (-S3Tlg_F-Oo 02:17)
- [E] Level: Step one is to ensure there is clean traffic to the left. "step number one is to ensure there's clean traffic to the left" (-S3Tlg_F-Oo 02:37)
- [E] Breakout: The trigger is simply a 15-minute candle breaking (closing) through the level. "It's literally just a breakout, so a 15-minute candle breaking below that level" (-S3Tlg_F-Oo 02:44)
- [E] Retest: The next candle must retest the level. "I want to see our next candle kind of retest that range" (-S3Tlg_F-Oo 02:59)
- [E] Entry: A stop order at the break of the previous candle sends him in. "I've got a sell stop sitting at the break of the previous candle low" (-S3Tlg_F-Oo 03:04)
- [E] Stop: The stop goes back in the range, beyond the current candle's wick. "my stop loss is back up in the range above current candle wick" (-S3Tlg_F-Oo 03:18)
- [E] Target: Take profit at 1:1. "Take profits at a 1:1 risk to reward" (-S3Tlg_F-Oo 03:21)
- [E] Partial: At 80% of the way to the target he cuts 80% of the position and moves the stop to break-even. "Once price gets to 80% of the way, which would be about there, I'm cutting 80% of the position" (-S3Tlg_F-Oo 03:27)
- [E] Timeframe: He reads the 15-minute to 4-hour charts and never goes below 15 minutes. "I don't go any lower than the 15-minute time frame" (-S3Tlg_F-Oo 02:17)
- [A] Level: The level is the last confirmed 15-minute swing high or low (2 bars each side); none of the 12 bars before it came within 0.25 ATR(14) of it (clean traffic); it has not been closed through since.
- [A] Retest: Retest: the candle after the breakout trades back at least halfway from the breakout close to the level, closes on the breakout side and leaves a wick toward the level.
- [A] Entry: A stop order one tick beyond the retest candle's far end (his 'previous candle' read as the retest candle once it has closed), valid for the next candle only; one try per level; at most two trades a day, entries 02:00-15:00 New York.
- [A] Exit: The whole position exits at 0.8R (the engine books whole positions or halves, so his 80% at 80% of the way is booked as all of it and the 20% runner is left out); stop one tick beyond the retest candle's wick; flat at 16:55 New York.

Code check: look-ahead ok, fills ok; 52 signals, 30 simulated fills on research data.

## TNU-02 15-minute range: the breakout close or the liquidity-grab rejection, into the next liquidity
Trading Nut (Joe Trades) - https://youtu.be/VrtUPe4lWD8 (My 15-Minute Range Strategy for Gold & Nasdaq (No Retests))

A recent support and resistance give the range. A close outside it is traded as a breakout; a candle that pushes beyond an edge, takes the liquidity and closes back inside is traded the other way. Stops sit just beyond the range, targets at the next liquidity point (a two-candle high or low).

- [E] Range: His range is a recent level of support and resistance. "I'm looking for my range which is a recent level of support and resistance in the market" (VrtUPe4lWD8 03:04)
- [E] Breakout: A close above the range buys; a close below sells. "I either wait for a closure to the upside and then I'll take buys, a closure to the downside and then I'll take sells" (VrtUPe4lWD8 03:32)
- [E] Rejection: A candle that pushes beyond the range, takes the liquidity and closes back inside the other way is an entry against the push. "It pushed above the range, took liquidity, closed bearish, rejecting the level" (VrtUPe4lWD8 04:15)
- [E] Stop: The stop sits just beyond the range. "can have my stop loss just a little bit above the range" (VrtUPe4lWD8 06:20)
- [E] Target: He trades into the next liquidity. "All I would look to do is trade into the next liquidity to the downside" (VrtUPe4lWD8 04:35)
- [E] Liquidity: A liquidity high is a bullish then a bearish candle (their high); a liquidity low a bearish then a bullish candle (their low). "It's a bullish and bearish candle to form a liquidity high or a bearish and bullish candle to form a liquidity low" (VrtUPe4lWD8 07:18)
- [E] Market: He trades this intraday on gold and the Nasdaq. "that's what works on gold and NASDAQ" (VrtUPe4lWD8 04:09)
- [A] Range: The range is the highest high and lowest low of the 16 completed 15-minute bars before the signal bar (4 hours); each edge reached (within 0.2 ATR(14)) by at least two bars; at most 4 ATR tall.
- [A] Stop: Breakout: the stop 10% of the range's height beyond the far edge. Rejection: one tick beyond the sweeping candle's extreme.
- [A] Target: The nearest liquidity point (his two-candle definition, last four days) at least 1R beyond the entry; 2R when there is none. Entries 02:00-15:00 New York, at most two a day, flat at 16:55 New York.

Code check: look-ahead ok, fills ok; 210 signals, 118 simulated fills on research data.

## VAS-01 Daily key level, a 30-minute range on it, the break and a limit on its retest, target the closest 4-hour structure
VasilyTrader - https://youtu.be/dCRSkQpbENU (The Only GOLD Trading Strategy You Need to Turn 10$ to 1,800$ Daily)

His one gold method, taught in four videos: mark daily swing levels, wait for price to test one, then look for a horizontal range on the hourly or 30-minute chart. The break of the range in the level's direction is the signal; the entry is a limit on the retest of the broken edge, the stop beyond the range and the target the closest 4-hour structure, only when that pays more than it risks.

- [E] Key levels: Key levels come from daily swing highs and lows. "we will only look for the key levels that are based on swing hoist and swing leaves" (dCRSkQpbENU 01:36)
- [E] Range: Once a key level is tested, the reaction is read on the hourly and 30-minute charts. "we will apply the hourly and 30 minutes time frames" (dCRSkQpbENU 05:50)
- [E] Direction: From a key daily support he waits for a bullish break of the range's resistance (mirror at a key resistance). "if you are cheating from Key daily support you are looking for a bullish breakout of the resistance of the range" (dCRSkQpbENU 20:58)
- [E] Entry: The entry is the retest of the broken edge of the range. "if the price breaks the resistance of the range our entry will be the retest all of a broken resistance of the range" (dCRSkQpbENU 13:52)
- [E] Stop: The stop goes strictly beyond the far side of the range. "our sieve stop loss will always strictly below the leaves of the range" (dCRSkQpbENU 14:38)
- [E] Target: The target is the closest strong 4-hour structure. "by the closest strong structure we will mean the closest four" (dCRSkQpbENU 15:12)
- [E] Reward: No trade when the projected reward is smaller than the risk. "if the projected wrist reward is negative below one do not take the tree" (dCRSkQpbENU 20:13)
- [E] Reward: The reward-to-risk must be at least 1.2. "you should treat with the reward T-Rex ratio being at least 1.2" (tXlPsZ7vHp0 06:27)
- [E] Risk: Risk 1% of the account per trade. "I want you to risk one percent of your cheating account per treat" (dCRSkQpbENU 18:42)
- [A] Key levels: Key levels: daily swing highs and lows (2 days each side), usable once the confirming day has closed; trend lines are not coded.
- [A] Range: The range: the 6 completed 30-minute bars before the break, at most 1.5 ATR(14) tall, with a key level within 0.15% of it. A key level below the range's middle is support (longs only), above it resistance (shorts only).
- [A] Entry: The break: the first 30-minute close beyond the edge; a limit at that edge for the next 4 bars (2 hours); one trade a day, entries 02:00-14:00 New York.
- [A] Exit: Stop one tick beyond the far edge; target the nearest confirmed 4-hour swing (2 bars each side) beyond the entry, taken only at 1.2R or more; flat at 16:55 New York.

Code check: look-ahead ok, fills ok; 2 signals, 2 simulated fills on research data.

## VAS-02 1-hour break of structure in a bullish trend, stop below the last higher low, 1R (long only)
VasilyTrader - https://youtu.be/Uvq5nhuzX9o (BEST Trend Following Strategies for GOLD. XAUUSD DAY TRADING in 2024 (Get MAXIMUM Pips))

The 'classic break of structure': in a bullish trend a close above the current higher high buys, with the stop under the last higher low. He scored each setup on whether price moved 1R, so 1R is the target. He showed it for gold's bull run only and warns it works in strong bullish markets.

- [E] Timeframe: He tested it on gold's 4-hour and 1-hour charts. "I back tested gold on a 4H hour and 1hour time frames" (Uvq5nhuzX9o 00:19)
- [E] Entry: A long is opened after a candle closes above the previous higher high. "a long position is opened after the candle closes above the previous higher high" (Uvq5nhuzX9o 03:05)
- [E] Stop: The stop goes at the last higher low (the caption says 'above'; for a long it can only be below). "stop loss will lie above the level of the last higher low" (Uvq5nhuzX9o 03:12)
- [I] Target: A setup counted as a win once price moved by the entry-to-stop distance: a 1R target. "the setup will be profitable if the price goes up at least by the distance from the entry to stop loss" (Uvq5nhuzX9o 03:17)
- [E] Market: It works only in strong bullish markets. "they work perfectly only in times of a strong bullish market" (Uvq5nhuzX9o 03:43)
- [A] Trend: A bullish trend: the last two confirmed 1-hour swings (2 bars each side) make a higher high and a higher low. Long only, as taught.
- [A] Entry: Buy at the next open after the first 1-hour close above the last swing high; one trade a day, entries 02:00-15:00 New York.
- [A] Exit: Stop one tick under the last swing low (no trade if it is more than 4 ATR(14) away); target 1R; flat at 16:55 New York.

Code check: look-ahead ok, fills ok; 20 signals, 17 simulated fills on research data.

## VAS-03 4-hour liquidity grab confirmed by a change of character, a limit on the pullback (swing)
VasilyTrader - https://youtu.be/I4LgBfeyt3w (How I Trade Liquidity Grab on Gold XAUUSD)

A sweep below a key demand level that recovers is only a possible grab until a bullish change of character (a 4-hour close above the minor resistance) confirms it; then buy the pullback with a limit, stop below the grab's low, target the closest supply. Mirror for a buy-side grab at a key resistance.

- [E] Confirmation: The confirmation is a bullish change of character. "A very reliable confirmation that I use is a bullish change of character" (I4LgBfeyt3w 01:47)
- [E] Confirmation: The change of character is a 4-hour candle closing above the minor resistance. "we just need a bullish breakout and the 4hour candle close above that minor resistance" (I4LgBfeyt3w 03:07)
- [E] Entry: Then buy the pullback with a buy limit order. "we will simply buy the market after a pullback with a buy limit order" (I4LgBfeyt3w 03:25)
- [E] Stop and target: Stop below the liquidity grab's low; target the closest strong supply zone. "your take profit should be based on the closest strong supply zone and safe stop loss should be below the low of a liquidity grab" (I4LgBfeyt3w 02:01)
- [E] Short side: For a buy-side grab: stop above its high, target the closest strong demand zone. "Set your stop loss above the high of a liquidity grab and your take profit will be the closest strong demand zone" (I4LgBfeyt3w 04:50)
- [A] Grab: The key level is the last confirmed 4-hour swing low (2 bars each side); a 4-hour bar trades below it and a close back above it comes within 2 bars.
- [A] Entry: The minor resistance is the highest high of the 3 bars before the sweep; a 4-hour close above it within 6 bars confirms; a buy limit at it for 6 bars (one day). No trade if price makes a new low first.
- [A] Exit: Stop one tick under the sweep's lowest low; target the nearest confirmed 4-hour swing high beyond the entry, at least 1R away; positions may run overnight (his 4-hour chart).

Code check: look-ahead ok, fills ok; 2 signals, 1 simulated fills on research data.

## TWP-01 1-minute ORB: the 9:30 5-minute candle's range, a displaced break on the EMA 100 side, an engulfing entry
Trade with Pat - https://youtu.be/yM-qSKJEylI (The Only 1 Minute ORB Scalping Strategy That I TRUST)

The first 5-minute candle at 9:30 New York gives the day's range. On the 1-minute chart he waits for a close out of it on the side of the EMA 100 that travels about 70% of the range (displacement); the move leaves a demand candle and a fair value gap; on the pullback into them an engulfing candle is the entry, the stop below the demand.

- [E] Trend: The EMA 100 filters the side. "I simply set this at length 100" (yM-qSKJEylI 01:00)
- [E] Trend: Buy ORBs only above it, sell ORBs only below it. "I'm only looking for buy orbs when the price is above that level, and sell orbs when the price is below that level" (yM-qSKJEylI 01:09)
- [E] Range: The first 5-minute candle after 9:30 New York gives the range's high and low. "I'm looking at the first 5-minute candle. I'm marking out the high and the low of that candle as soon as it's closed" (yM-qSKJEylI 02:16)
- [E] Breakout: On the 1-minute chart, a break and close out of the range with displacement. "I'm waiting for price to break out the bottom or out the top of this level right here and close, creating displacement" (yM-qSKJEylI 02:25)
- [E] Displacement: The move should reach about 70% of the range. "I'm generally looking for that move to come out about 70% of the range" (yM-qSKJEylI 02:33)
- [E] Levels: A demand level is one red candle followed by four green candles; the move may also leave a fair value gap. "To get a level of demand, you need one red candle, and then you need 1 2 3 4 green candles in a row" (yM-qSKJEylI 03:56)
- [E] Entry: At the level a bullish engulfing pattern is the entry, on that candle's close. "I will enter on that candle close" (yM-qSKJEylI 05:30)
- [E] Stop: The stop goes below the demand or below the ORB. "my stop loss either below the demand or below the orb right here" (yM-qSKJEylI 07:03)
- [I] Target: He picks the target at a level of consolidation by eye; his example gave 2.32R. "This would give me a 2.32 risk reward" (yM-qSKJEylI 07:23)
- [A] Range: The range is the high and low of the 1-minute rows from 9:30 to 9:34 New York; the EMA 100 is on 1-minute closes.
- [A] Breakout: The break is the first 1-minute close beyond the range on the EMA 100 side; it counts once price travels 70% of the range beyond it before a close back through the other side.
- [A] Entry: The zone is the last opposite candle before the break, widened to the move's fair value gaps; the first engulfing candle whose bar (or the one before) touched the zone, closing on the EMA side, is bought at the next open; a close through the zone ends the day.
- [A] Exit: Stop one tick beyond the zone; target 2R; one trade a day, entries until 11:30 New York; flat at 16:55.

Code check: look-ahead ok, fills ok; 33 signals, 33 simulated fills on research data.

## TNK-01 4-hour trend-line breakout, a tight stop, the stop trailed along the 20 SMA (no target)
TraderNick - https://youtu.be/_iEbZYnaobI (How to Trade Gold: XAU/USD Strategy to Ride HUGE Trends 📈💰)

His aggressive gold breakout: a candle closes outside a significant trend line, he buys on the very next bar with a tight stop under the structure and sets no take-profit; the stop trails along the 20-period simple moving average so the winner can run.

- [E] Breakout: A bar closing outside the trend line is the first criterion. "we see a bar close outside of the trendline that's going to be our first criteria for a potential entry" (_iEbZYnaobI 04:44)
- [E] Entry: He enters on the very next bar. "we want to get in on the very next bar" (_iEbZYnaobI 04:55)
- [E] Stop: The stop stays relatively tight. "we kind of want to keep our to a stoploss relatively tight here" (_iEbZYnaobI 05:48)
- [E] Exit: No take-profit: the stop gets him out. "we're not gonna set at a profit in fact we're going to use our stop loss as a way to get out" (_iEbZYnaobI 06:25)
- [E] Trail: The trail uses a 20-period simple moving average of the closes. "this is a 20 period simple moving average across the clothes" (_iEbZYnaobI 07:02)
- [E] Trail: Each bar the stop moves along that moving average. "we're actually going to kind of trail our stop here along this moving average" (_iEbZYnaobI 08:24)
- [E] Timeframe: His example was on the 4-hour chart. "looking on the four-hour timeframe we had a really nice winner there" (_iEbZYnaobI 10:05)
- [A] Trend line: The line runs through the last two confirmed 4-hour swing highs (2 bars each side), the second lower (a falling resistance); mirror: two rising swing lows for a short. One trade per line.
- [A] Entry: The first 4-hour close beyond the line; buy at the next open.
- [A] Exit: Stop one tick beyond the breakout bar's far end; no target: after each completed 4-hour bar the stop moves to that bar's SMA 20 when it is better; positions may run overnight.

Code check: look-ahead ok, fills ok; 68 signals, 60 simulated fills on research data.

## DOY-01 Supply and demand with three confirmations: a break of structure, the 200 EMA beyond the zone, rejections that do not close inside
Doyle Exchange - https://youtu.be/pf60U5MaVNI (The Top 3 Confirmations To Enter A Trade | Supply and Demand (FOREX))

Trade supply and demand only with the trend: a high is broken, the demand is drawn where that bullish run started, the 200 EMA must sit below it, and price must wick into the zone without closing inside. He buys the break of the rejection candle, stop below the zone, first target above the run's highs.

- [E] Structure: Supply and demand is a trend strategy, traded when structure breaks. "supply and demand is a trend trading strategy it should be traded when there is breaking structure" (pf60U5MaVNI 03:10)
- [E] Zone: The demand zone is drawn where the bullish run that broke structure started. "this is where I would draw my demand Zone because this was the first bullish run" (pf60U5MaVNI 04:16)
- [E] EMA: For a demand setup the 200 EMA must be below the zone. "if I'm taking a demand setup I want my 200 inmate to be at the bottom" (pf60U5MaVNI 05:06)
- [E] Rejection: The zones that hold best are wicked into without a close inside. "when I see stuff like this where they're holding on the demand Zone and not closing in the demand Zone I like that" (pf60U5MaVNI 06:40)
- [E] Entry: He buys once price breaks above the rejection candle. "once it break above this candle, I will be getting in for a buy" (WWfJtlrOy4I 05:54)
- [E] Target: The first take-profit sits above the highs. "First take profit would be above these highs actually" (WWfJtlrOy4I 06:23)
- [E] Timeframe: The gold example used a 5-minute demand zone (inside a 1-hour one). "It tapped the 5m minute demand zone. It tapped the 1 hour demand zone" (WWfJtlrOy4I 07:58)
- [A] Zone: 5-minute bars. A break of structure is the first close beyond the last confirmed swing (2 bars each side) of the same day; the zone is the last opposite candle within 3 bars of the run's start (the lowest low between the swing and the break), from its low to its body top (mirror for supply); the 5-minute 200 EMA must be below the zone's low (above the supply's high).
- [A] Entry: For 4 hours after the break, the first bar that wicks into the zone and closes outside it is the rejection candle; a close inside or through the zone ends the setup; a stop order one tick beyond that candle for 2 bars.
- [A] Exit: Stop one tick beyond the zone; target one tick beyond the extreme made since the break (at least 1R, else 2R); at most two trades a day, 02:00-15:00 New York; flat at 16:55. The 1-hour zone and the liquidity confluence are not coded.

Code check: look-ahead ok, fills ok; 307 signals, 154 simulated fills on research data.

## TNU-03 Liquidity grab of 15-minute highs (lows), a 5-minute range break and its retest, out on a close back
Trading Nut (Aaron Luc) - https://youtu.be/lGgW-Wk3Vkc (Day Trade Gold like a Pro with this "Liquidity Grab Strategy" - $150k Funded Trader Reveals All)

A funded futures trader's gold method: first some previous highs or lows must be grabbed; then he waits for price to break out of the range below (above) and come back to respect the broken level. The stop goes above the previous 15-minute highs, but a close back through the level is his real stop; the first target is the next liquidity, where he takes off about 80%.

- [E] Grab: Before a short (long) some highs (lows) must be grabbed. "If I want to get involved in some shorts on gold, I have to see some highs or lows grabbed" (lGgW-Wk3Vkc 02:21)
- [E] Timeframe: The setup is read on the 15-minute and the 5-minute charts. "This was simply based off the 15. And if I just go down to the 5m minute" (lGgW-Wk3Vkc 02:14)
- [E] Break: After the grab he waits for price to break out of the range. "I have to see price break out of a range" (lGgW-Wk3Vkc 03:10)
- [E] Retest: The entry comes when price breaks the support, comes back up and respects it. "as soon as we broke below that support and came back up and respected it" (lGgW-Wk3Vkc 03:56)
- [E] Stop: The stop goes above the previous 15-minute highs. "Stop loss just goes above previous 15-minute highs" (lGgW-Wk3Vkc 04:07)
- [E] Target: The first target is the next level, 40 ticks in his example. "first target is at this level, 40 ticks" (lGgW-Wk3Vkc 04:07)
- [E] Exit: A close back above the level is his real stop: he cuts at once. "the second that price closes back above this level, that's my real stop loss" (lGgW-Wk3Vkc 04:29)
- [E] Partial: He takes off about 80% at the first target. "here I I I take off about 80%" (lGgW-Wk3Vkc 04:54)
- [A] Grab: Liquidity is the last confirmed 15-minute swing high (low), 2 bars each side; the grab is a 15-minute bar trading beyond it (02:00-14:00 New York).
- [A] Entry: On 5-minute bars from the grab, the local support (resistance) is the lowest low (highest high) since the grab began, after 4 bars; the break is a 5-minute close beyond it; within 12 bars a bar reaching back to it that closes on the break side is sold at the next open; a close back through the level first cancels.
- [A] Exit: Stop one tick beyond the grab's extreme; exit at the next open after a 5-minute close back beyond the broken level; target the nearest 15-minute swing low (high) at least 1R away (last four days), else 2R, the whole position (the engine books halves at most); at most two trades a day; flat at 16:55.

Code check: look-ahead ok, fills ok; 243 signals, 176 simulated fills on research data.

## TNU-04 London bias, the New York accumulation breakout at 7:30 and a limit back at its edge; 30-pip stop, half at 30 pips
Trading Nut (Manuel) - https://youtu.be/rV4fo417LKk (He Makes $000's Every Day with this XAUUSD Trading Strategy - 5 Year Veteran Shows How)

A New York session trader: the London session's direction gives the bias, price accumulates into the New York open, and from 7:30 he trades the distribution - a 1-minute break out of the small accumulation and a pullback back into it. His stop is usually 30 pips and his first target 30 pips; then the second position goes to break-even for a bigger run.

- [E] Session: He trades the New York session. "predominantly trade the New York session" (rV4fo417LKk 02:06)
- [E] Bias: A bullish London session means New York will likely be bullish. "I know that the London session is bullish which means that there is a high degree that price will likely be bullish in the New York session" (rV4fo417LKk 07:09)
- [E] Session: He comes in at exactly 7:30 New York. "I am coming in at exactly 7:30" (rV4fo417LKk 08:45)
- [E] Breakout: The trigger is the break out of the small accumulation on the 1-minute chart. "price has broken out of the the small accumulation on the one minute" (rV4fo417LKk 11:33)
- [E] Stop: His stop is usually 30 pips. "since my stop loss is usually 30 peps" (rV4fo417LKk 11:33)
- [E] Target: The first take-profit is 30 pips. "I want 30 peps to be my first takeprofit" (rV4fo417LKk 12:59)
- [E] Runner: After taking some off he moves the second position to break-even. "moving my second position to break even" (rV4fo417LKk 14:31)
- [A] Bias: Bias: the London session (02:00-07:30 New York) closes above its open (bullish) or below it (bearish).
- [A] Entry: The accumulation is the 1-minute high and low from 07:00 to 07:30 New York; the first 1-minute close beyond it in the bias direction from 07:30 places a limit back at its edge, valid until 11:00 New York; one trade a day.
- [A] Exit: Stop 30 pips ($3.00; a gold pip is $0.10) from the entry level; half at 30 pips with the stop to break-even; the rest at 75 pips (his example's result); flat at 16:55.

Code check: look-ahead ok, fills ok; 101 signals, 93 simulated fills on research data.

## FST-01 5-minute EMA 8/13/21 pullback scalp with the 1-hour anchor chart
ForexSignals TV - https://youtu.be/zhEukjCzXwM (SIMPLE and PROFITABLE Forex Scalping Strategy!)

A trend-following scalp: the 1-hour EMA 8 and 21 decide buys or sells; on the 5-minute chart the EMAs 8, 13 and 21 fan out, a pullback touches the 8 EMA (the trigger bar, void if it closes beyond the 21); a stop order 3 pips beyond the last five candles enters, the stop 3 pips beyond the trigger bar, half off at 1R with the rest at break-even and 2R. Taught on forex; run on Delta gold.

- [E] Anchor: The 1-hour chart is the anchor that decides buying or selling. "the anchor chart here on this 5-minute strategy is going to be the h1 chart" (zhEukjCzXwM 02:36)
- [E] EMAs: The anchor uses the 8 and 21 exponential moving averages. "I look at the eight exponential moving average and the twenty one exponential moving average" (zhEukjCzXwM 02:52)
- [E] EMAs: The 5-minute chart uses the 8, 13 and 21 moving averages. "we've got the 8 the 13 and the 21 moving average" (zhEukjCzXwM 03:44)
- [E] Trigger: A pullback touching the 8 moving average is the trigger bar. "pull back and touch the 8 moving average this is now our trigger bar" (zhEukjCzXwM 04:19)
- [E] Trigger: The trigger stays valid unless price closes beyond the 21 moving average. "this is a still a valid trigger bar as long as price does not close above the 21 moving average" (zhEukjCzXwM 04:30)
- [E] Entry: Enter 3 pips beyond the extreme of the five candles before the trigger bar. "we're going to enter our short trade at 3 pips lower than the lowest of the five previous candles" (zhEukjCzXwM 05:21)
- [E] Stop: The stop is 3 pips beyond the trigger bar. "I'll stop it's going to be three pips above the trigger bar the high of the trigger bar" (zhEukjCzXwM 05:38)
- [E] Target 1: The first target is 1 times the risk. "our first take profit target it's going to be 1 times risk" (zhEukjCzXwM 05:55)
- [E] Break-even: Half exits there and the rest moves to break-even. "we move the balance of the 50% to break-even" (zhEukjCzXwM 06:08)
- [E] Target 2: The second target is 2 times the risk. "TP 2 which will be 2 times risk" (zhEukjCzXwM 06:12)
- [A] Market: Taught on forex; run on Delta gold, where a pip is $0.10; the 1-hour side comes from the last completed 1-hour bar (EMA 8 beyond EMA 21 and its close beyond both).
- [A] Entry: Fanned out: EMA 8 > 13 > 21 for buys (mirror for sells); a trigger bar's low (high) reaches the EMA 8 and it closes beyond the EMA 21; the stop order waits 3 bars; up to three trades a day, 02:00-15:00 New York; flat at 16:55. His other exit (trailing the second half behind the last 3 candles) is not coded.

Code check: look-ahead ok, fills ok; 4231 signals, 330 simulated fills on research data.

## PAV-01 Number one volume profile rule: buy the bottom edge of a high volume node in a bullish structure
Price Action Volume Trader - https://youtu.be/_zDLYdZ9-8g (#1 Volume Profile Long and Short Trading Rule)

In an uptrend, long the bottom edge of the high volume node price pulls back into, with a tight stop just beyond the low volume area beneath it; the first target is the node's point of control, the second its top edge. The mirror short sells the top edge in a downtrend.

- [E] Rule: In a bullish structure, buy the bottom edges of high volume nodes when price pulls back into them. "bullish Trend or an uptrend you want to be longing the bottoms of the high volume notes when price pulls back into them" (_zDLYdZ9-8g 07:39)
- [E] Timeframe: It works on any timeframe, including intraday charts. "this can even be on an intraday chart like a low time frame chart for day trading" (_zDLYdZ9-8g 08:02)
- [E] Stop: A tight stop just beyond the low volume node. "our entry with a tight stop just beyond the low volume node protection" (_zDLYdZ9-8g 10:23)
- [E] Targets: First target the point of control, then the node's top edge. "first Target is always going to be back into the point of control the area with the most traded volumes and then will be the top edge of the node" (_zDLYdZ9-8g 10:33)
- [A] Node: The node is the previous gold day's value area (70% of its volume, from Delta's traded volume, 50-cent bins): bottom edge = value area low, the point of control, top edge = value area high.
- [A] Entry: Bullish structure = the last two confirmed 1-hour swings make a higher high and a higher low; the day opened above the node; once a 15-minute bar trades back into it (02:00-15:00 New York), a limit at its bottom edge until 15:00. Mirror at the top edge in a bearish structure.
- [A] Exit: Stop a quarter of the node's height beyond the edge; half at the point of control with the stop to the entry, the rest at the far edge; one trade a day; flat at 16:55.

Code check: look-ahead ok, fills ok; 20 signals, 8 simulated fills on research data.

## SBT-01 New York open on gold: three pushes to the high (low) of the day, a break in structure, 50 pips
Stacey Burke Trading - https://youtu.be/YZwNwCvKzO0 (50 Pips A Day GOLD New York Session (REPEATABLE Best Day Trading Setups))

His repeatable New York trade: in the first hour price works back up into the high of the day in three pushes, makes a lower high and a lower low on the inside, and around the 9:30 open he sells the 'pump and dump' for 50 pips with a stop of no more than 20. No trailing stops: out at the target or when the timing window ends. The same process applies on the upside.

- [E] Pushes: Price works back up into the high of the day in three pushes. "work back up into the high of the day in one push to push and the third push" (YZwNwCvKzO0 03:31)
- [E] Timing: The New York open is the key time to enter. "what is the next most important time frame that I will be looking at for entering this trade of course the New York open" (YZwNwCvKzO0 04:47)
- [E] Break: A lower high and a lower low on the inside is the formula for the pump and dump. "Lower High lower low on the inside is the formula for a pump and dump" (YZwNwCvKzO0 05:15)
- [E] Stop: His maximum stop is 20 pips. "my Max stop is going to be no where more than 20 Pips" (YZwNwCvKzO0 10:25)
- [E] Target: The trade is about 50 pips. "the exact same trade as a previous day for an easy 50 plus Pips" (YZwNwCvKzO0 11:49)
- [E] Exit: No trailing stops: out at the profit target or when the timing window expires. "i do not use trailing stops i'm all into my profit target or the timing window expires" (6gXZ4xSq_kk 11:21)
- [E] Windows: The timing windows are Asia 8-11 pm, London 2-5 am and New York 8-11 am (New York time). "asia 8 to 11 pm london 2 to 5 a.m new york 8 to 11 a.m" (b93KDgynGuU 05:56)
- [E] Mirror: The same process applies on the upside. "same process applies on the upside" (YZwNwCvKzO0 12:18)
- [A] Pushes: 5-minute bars from 08:00 to 11:00 New York. A push is a bar (or run of bars) making a new high of the day after a pause; after three pushes, a 5-minute close below the low of the bar of the second-to-last push between 09:15 and 10:30 New York is the break in structure; sell at the next open. Mirror: pushes to new lows, buy.
- [A] Exit: Stop one tick beyond the day's extreme, at most 20 pips ($2.00) from the entry close; target 50 pips ($5.00); out at 11:00 New York if neither is hit; one trade a day. His news timing, 100-pip box and quarter levels are not coded.

Code check: look-ahead ok, fills ok; 14 signals, 14 simulated fills on research data.

## ARA-01 4-hour premium / discount bias, a 15-minute sweep and break with an imbalance, a limit at the 71% retracement
Ara Kerbabian - https://youtu.be/E8Wg6tFPYjo (The 4H & 15M Fibonacci Trading Strategy - Step by Step)

A four-item checklist: the 4-hour range sets the side (premium: sell, discount: buy), a 15-minute liquidity sweep of a major high or low, a break of structure that leaves an imbalance, and a limit at the 71% retracement of that leg, with the stop at its high and the target at its low (about 2.45R).

- [E] Timeframes: Two timeframes: the 15-minute for entries and the 4-hour for the bias. "This strategy consists of two time frames, the 15-minute and the 4 hour" (E8Wg6tFPYjo 00:17)
- [E] Checklist: The checklist: higher-timeframe alignment, a liquidity sweep, a break of structure plus an imbalance, and a 71% retracement. "We have higher time frame alignment, liquidity sweep, break of structure plus imbalance, and a 71% retracement" (E8Wg6tFPYjo 01:09)
- [E] Bias: Above 50% of the trading range is premium: sells only (below: buys only). "anything above 50% of the trading range is considered premium and we should only be looking for selling opportunities" (E8Wg6tFPYjo 02:01)
- [E] Sweep: A large wick pierces a previous major high, purging its liquidity. "this large wick right here pierced above that previous high, purging all of that liquidity" (E8Wg6tFPYjo 03:23)
- [E] Retracement: After the break of structure he waits for a retracement. "when a break of structure occurs, we need to patiently wait for a retracement" (E8Wg6tFPYjo 05:29)
- [E] Entry: The entry is at the 71% retracement. "I place my entry at the 71% right here" (E8Wg6tFPYjo 07:42)
- [E] Stop and target: The stop goes at the high of the Fibonacci range and the target at its low. "stop-loss to the high of the Fibonacci range right here. And then I drag the takerit to the low of the Fibonacci range right here" (E8Wg6tFPYjo 07:54)
- [E] Reward: That frames about 2.45R. "If I target the 71% from my entry, I get a risk-to-reward ratio of 2.45" (E8Wg6tFPYjo 07:28)
- [A] Bias: The 4-hour range is the highest high and lowest low of the last 30 completed 4-hour bars (5 days); above its middle only sells, below only buys.
- [A] Leg: On 15 minutes, the break of structure is the first close beyond the last confirmed swing (2 bars each side); the leg's extreme (the highest high of the 24 bars to the break) must have swept the swing confirmed before it; the leg must leave a fair value gap.
- [A] Entry: The leg ends when its low (high) after the break is followed by two bars that do not exceed it; a limit at 71% of the leg for 16 bars (4 hours), unless price already passed it; at most two trades a day, entries 02:00-15:00 New York; flat at 16:55.

Code check: look-ahead ok, fills ok; 150 signals, 36 simulated fills on research data.

## TTC-01 Five-wick test: the fifth wick through the highest body since the swing high, a one-ATR stop
The Trading Channel - https://youtu.be/J1JmNaqLzNM (This STRATEGY Is Like A Trading GOLD MINE (Caution - other Traders will be Jealous))

In a downtrend, draw a line at the highest candle body since the swing high; each wick that pokes above it without the body closing above is a test, and the fifth test is the short entry, with the stop one ATR above the wicks. Mirror in an uptrend.

- [E] Rule: An area tested by five candlestick wicks; the fifth wick is the entry. "we're looking for an area that's been tested by five candlestick wicks on the fifth wick is an entry" (J1JmNaqLzNM 03:02)
- [E] Trend: Shorts in a downtrend that is breaking to new lows. "we have to mark it in a downtrend we're breaking in the new lows" (J1JmNaqLzNM 03:43)
- [E] Line: The line goes on the highest body since the swing high. "we're gonna put a horizontal line on the highest body since the swing high" (J1JmNaqLzNM 05:21)
- [E] Line: The tests must stay under the initial swing high. "we're still under our initial swing high" (J1JmNaqLzNM 08:02)
- [E] Stop: The stop is one ATR above the wicks. "I might have a one ATR stop above the wicks of these candles" (J1JmNaqLzNM 00:31)
- [I] Target: His live trade used about 1:1 (a 146-pip target, a 137-pip stop). "we're gonna have a one hundred and forty six pip target and a stop loss of one hundred and thirty seven" (J1JmNaqLzNM 00:55)
- [A] Trend: 1-hour bars (the video does not name the timeframe). A downtrend: the last confirmed 1-hour swing low below the one before (mirror: an uptrend for buys); the line is the highest body top since the last confirmed swing high (within 48 bars), below that swing high; a test is a bar whose high exceeds the line.
- [A] Exit: The bar giving the fifth test, its body under the line, is sold at the next open; stop one ATR(14) above the highest wick since the swing high; target 1R; at most two a day, 02:00-15:00 New York; flat at 16:55.

Code check: look-ahead ok, fills ok; 9 signals, 9 simulated fills on research data.

## AKS-01 Cypher pattern on gold (4 hours): a limit at the 0.786 of X-C, targets the 0.382 and 0.618 of C-D
Akil Stokes - https://youtu.be/OpVKiDkU628 (Trading The Cypher Pattern on Gold)

A Fibonacci pattern for consolidating markets: an X-A impulse, a B retracement to about half of it (a bat or a cypher), a C leg breaking past A (a cypher), then a limit at the 0.786 retracement of X-C in the completion zone that runs to X; out at the 0.382 and 0.618 retracements of the C-D leg.

- [E] Timeframe: A potential cypher on gold's 4-hour chart. "We're going to go down to the 4hour chart and what you're going to see is a potential cipher pattern" (OpVKiDkU628 00:45)
- [E] B leg: The B leg reaches the 50% retracement of X-A: a bat or a cypher. "this B leg hits the 50% retracement, which means I would be on alert for either a BAT pattern or a cipher pattern" (OpVKiDkU628 01:44)
- [E] C leg: C breaks past A, which rules out the bat and makes a cypher. "it goes straight down and breaks past it and that's going to eliminate the bat. However, it is going to give me a valid C leg for a cipher pattern" (OpVKiDkU628 02:05)
- [E] Zone: The completion area runs from the 0.786 retracement of X-C to X. "a completion area starting at the 786 Fibonacci retracement and ending all the way at the high of X" (OpVKiDkU628 02:30)
- [E] Entry: A limit order at the 0.786. "I personally enter on a limit order right at the 786" (OpVKiDkU628 02:49)
- [E] Targets: He targets the 0.382 and / or the 0.618 retracement. "I'm looking for a retracement back to my 382 and or my 618 Fibonacci retracement level" (OpVKiDkU628 03:27)
- [A] Pattern: From the 4-hour zigzag of confirmed swings (2 bars each side, a run of same-side swings kept as its extreme): B retraces 38.2-61.8% of X-A; C goes beyond A by 13-41.4% of X-A (the standard cypher); D is the 0.786 retracement of X-C.
- [A] Exit: The limit at D waits 30 bars (five days) unless price reached D before the pattern was known; stop one tick beyond X (his zone ends at X); half at the 0.382 retracement of C-D with the stop to the entry, the rest at the 0.618; positions may run overnight.

Code check: look-ahead ok, fills ok; 4 signals, 2 simulated fills on research data.

## UKS-01 5-minute scalp: the 200 EMA side and a Stochastic (14, 3, 3) turning out of oversold (overbought)
UKspreadbetting - https://youtu.be/Fcry1iP0oX8 (5 Minute Scalping System using 200 Moving Average and Stochastics ⛏️)

Above the 200-period EMA only longs: wait for the Stochastic to go oversold and go long as it turns up; a tight stop of about 10-15 pips (relative to the day's ATR), a target of two to three times the risk, or close when the Stochastic goes overbought. Mirror below the EMA. Taught on forex; run on Delta gold.

- [E] Indicators: A 200-period EMA and a Stochastic on standard settings 14, 3, 3. "up here a 200 period exponential moving average I also have a stochastic on a reason we standard settings of 1433" (Fcry1iP0oX8 00:44)
- [E] Trend: Above the EMA longs only, below it shorts only. "when the price is above it we want to be looking for Long's only when it's below it we want to be looking for shorts only" (Fcry1iP0oX8 01:01)
- [E] Entry: Price up, Stochastic oversold: go long as it starts to turn up. "prices up stochastics go oversold as soon as they start turning up we go long" (Fcry1iP0oX8 01:24)
- [E] Stop: A tight stop of 10-15 pips, relative to the day's ATR. "we go long with a 10 pips not 15 pips top something reasonably tight relative to the ATR of the day" (Fcry1iP0oX8 01:24)
- [E] Target: A target of two to three times the risk. "then we've got a target of two times the risk three times a risk" (Fcry1iP0oX8 01:35)
- [E] Exit: Or close as soon as the Stochastic goes overbought. "goes overbought and sarcastic close it out" (Fcry1iP0oX8 02:29)
- [A] Market: Taught on 5-minute forex charts; run on Delta gold. Oversold = %K (14, 3) under 20, the turn = %K rising from under 20 (mirror over 80); buy at the next open; up to three trades a day, 02:00-15:00 New York.
- [A] Exit: Stop 12.5% of the 14-day ATR (his 10-15 pips on a ~100-pip forex day); target 2R; out at the next open after %K closes above 80 (below 20 for shorts); flat at 16:55.

Code check: look-ahead ok, fills ok; 1233 signals, 301 simulated fills on research data.

## FXS-01 Breakout of a range touched three times, the retest entry, stop at the range's middle, the range's height as target
Forex Salary - https://youtu.be/IMMvXUJUTxk (GOLD TRADING BREAKOUT STRATEGY II XAU/USD TRADING II HOW TO TRADE GOLD #xauusd)

A range needs at least three touches. When a solid candle (no big wick) closes outside it, his main entry is the retest of the range with a stop in its middle; the first target equals the range's size (about 1:2). He takes a small part at the breakout close as well. Any timeframe; his example ran on the 4-hour gold chart. Hindi captions, quoted in Latin letters.

- [E] Range: A range needs at least three touches. "usake lie hamen etaleest three tach chaahie hote hain" (IMMvXUJUTxk 02:31)
- [E] Timeframe: Any timeframe works: 1 hour, 30 minutes. "koee bhee taaim phrem aap le sakate hain 1 aavar 30 minat" (IMMvXUJUTxk 04:22)
- [E] Breakout: The breakout candle must be solid and closed. "solid kaindal banee hai kloj ho chukee hai" (IMMvXUJUTxk 05:56)
- [E] Retest: His main entry comes when the market retests the range again. "agar mujhe maarket dobaaraa se ritej kee aporchunitee detee hai renj ke saath" (IMMvXUJUTxk 06:45)
- [E] Stop: The stop goes at the range's middle. "phir ham yahaan par stop los lagaaenge mid" (IMMvXUJUTxk 06:45)
- [E] Target: The target equals the range's size. "jitanaa aapakee renj saaij hai agar aap yahaan par dekh rahe hain utanaa hee aap taaraget" (IMMvXUJUTxk 06:55)
- [A] Range: 1-hour bars; the range is the 12 completed bars before the breakout, 0.5-3 ATR(14) tall, its edges touched at least three times in all (a touch within 0.15 ATR, both edges at least once); a solid candle has a body of at least 60% of its range and is the first close beyond the edge.
- [A] Entry and exit: His main (75%) entry: a limit back at the broken edge for 6 bars; stop at the range's middle; target the range's height beyond the edge (2R); one trade a day, 02:00-15:00 New York; flat at 16:55. The 25% entry at the breakout close is not coded.

Code check: look-ahead ok, fills ok; 22 signals, 14 simulated fills on research data.

## TSH-01 London open scalp: the Asian session's last half sets the side, a pre-London pullback, a 30- and 15-minute candle closing together, a stop order at its far end
Tradesharpe - https://youtu.be/ci24AdpcRaA (I Use This Entry Strategy Almost Every London Session! (Live Trade)) - batch 2 (YouTube search)

Gold at the London open as a scalp: the last half of the Asian session shows the direction, the hour before London pulls back against it, then a 30-minute candle and the 15-minute candle inside it close together in that direction. A sell stop goes at that candle's low (a buy stop at its high), the stop beyond its other end, and the first target is at least 1:1. He holds 15 to 30 minutes.

- [E] Bias: The last half of the Asian session sets the side: bearish there means looking to continue bearish in London. "So if we're looking at Asian session moving bearish during the last half of Asian, that means we're getting bearish price action from Asian" (ci24AdpcRaA 02:51)
- [E] Pullback: The hour before the London open gives the pullback against that side. "An hour before London open, right? This here this dark black space here, this is where we can get the pullback" (ci24AdpcRaA 04:33)
- [E] Signal: A 30-minute and a 15-minute candle close together in the trade's direction. "I am looking for a bearish candle close on the 15 and 30 minute together" (ci24AdpcRaA 07:10)
- [E] Entry: The entry is the break of that candle's low (high), the stop beyond its high (low). "I'm going to enter with breaking the low with my stop loss above the high" (ci24AdpcRaA 07:26)
- [E] Target: The first target is at least 1:1. "I can target to begin with at least a one to one" (ci24AdpcRaA 08:42)
- [E] Timeframe: The entry is on the 15-minute chart. "I'm talking about a 15-minute time frame. That is where my entry is going to be" (ci24AdpcRaA 02:19)
- [A] Sessions: New York times: the Asian session's last half is 22:00-02:00 and the pre-London hour 02:00-03:00; the side is the sign of the last half's move (close minus open); the pullback is a pre-London hour that moved the other way.
- [A] Entry: Between 02:30 and 04:00 New York, the first 30-minute candle that closes in the trade's colour together with its last 15-minute candle; a stop order one tick beyond its low (high), valid through the next 30-minute candle; the stop one tick beyond its other end.
- [A] Exit: Target 1R (his 'at least one to one'); one trade a day; flat at 16:55 New York.

Code check: look-ahead ok, fills ok; 41 signals, 28 simulated fills on research data.

## UMR-01 London only: the Asian high (low) swept before London opens, a 5-minute break of structure the other way in London's first hour; stop past the last swing, 1:2
Umar Punjabi - https://youtu.be/q5SYM2zIw-k (Learn My Best Gold Trading Strategy in 8 Minutes (Perfect for Beginners)) - batch 2 (YouTube search)

No sweep, no setup (Hindi): in the two hours between the Asian close and the London open, the Asian session's high or low must be swept. In London's first hour a 5-minute break of structure in the other direction is the entry; the stop goes below the previous swing low (above the high) and the target is a simple 1:2. No entry after London's first hour.

- [E] Window: Entries only in the first hour of the London session. "isamen ham sirph aur sirph landan seshan ke pahale 1 ghante men entree lenge" (q5SYM2zIw-k 01:12)
- [E] Pre-London: Pre-London is the two-hour gap between the Asian close and the London open. "so landan opan aur eshiyaa kloj men 2 ghante kaa gaip hotaa hai jise ham kahate hain pree landan" (q5SYM2zIw-k 01:03)
- [E] Sweep: The Asian session's high or low must be swept there. "eshiyaa seshan kaa jo haaee yaa lo hai usakaa likviditee sveep honaa bahut jyaadaa jarooree hai" (q5SYM2zIw-k 01:29)
- [E] Sweep: No sweep, no setup. "no sveep no setaap" (q5SYM2zIw-k 03:55)
- [E] Entry: The entry is a break of structure on the 5-minute chart. "us brek oph strakchar ke besis pe aap 5 minat ke taaim phrem pe entree le sakate ho" (q5SYM2zIw-k 02:50)
- [E] Stop: The stop goes below the previous swing low. "stop los sinpal stop los rahegaa pichhale sving lo ke neeche" (q5SYM2zIw-k 03:18)
- [E] Target: The target is a simple 1:2. "so stop los hamaaraa yah rahegaa end hamaaraa taaraget rahegaa sinpal 1:2" (q5SYM2zIw-k 02:10)
- [A] Sessions: New York times: Asia 19:00-01:00, pre-London 01:00-03:00, London's first hour 03:00-04:00; exactly one side swept (both or neither: no trade); a swept low buys, a swept high sells.
- [A] Entry: Break of structure: a 5-minute close through the last confirmed swing high (low), 2 bars each side; stop one tick past the last confirmed swing on the other side; one trade a day; flat at 16:55 New York.

Code check: look-ahead ok, fills ok; 40 signals, 40 simulated fills on research data.

## SPK-01 1-minute box scalp: each 5-minute block's high and low, the first 1-minute close outside it, stop past the breaking candle, 1.5R
Soheil PKO - https://youtu.be/GEYCVmH5AbQ (EASY Scalping Strategy with NO Indicator! ONLY Price Action! [Nobody Knows This NEW Strategy]) - batch 2 (YouTube search)

No indicators: on the 1-minute chart the five candles of each 5-minute block (counted from multiples of five) make a box from their highest high to their lowest low. If one of the next five candles breaks the box he enters at the next open, the stop past the breaking candle and the target at 1.5R; while a position is open no new box is counted.

- [E] Timeframe: The 1-minute chart. "this trading strategy is run on 1 minute time frame" (GEYCVmH5AbQ 00:19)
- [E] Box: The box spans the five candles' highest high and lowest low. "based on these five candles we draw a box from the highest high of these candles to the lowest low of these five candles" (GEYCVmH5AbQ 01:15)
- [E] Entry: A break of the box within the next five candles is the entry. "but before reaching to five If the previous box is broken we enter a trade" (GEYCVmH5AbQ 01:33)
- [E] Stop: The stop goes below the breaking candle's low. "the stop loss is placed below the low of the breaking candle" (GEYCVmH5AbQ 01:50)
- [E] Target: The target is 1.5 times the risk. "and the profit at 1.5 risk to reward ratio" (GEYCVmH5AbQ 02:01)
- [E] One at a time: No counting while a position is open. "while the position is open we don't count until the position is closed" (GEYCVmH5AbQ 02:04)
- [A] Entry: The box is the 5-minute bar (the same five 1-minute candles); 'broken' is a 1-minute close beyond it; entry at the next open; the stop one tick past the breaking candle; entries 02:00-15:00 New York with no daily cap (the desk holds one position at a time); flat at 16:55.

Code check: look-ahead ok, fills ok; 12723 signals, 7291 simulated fills on research data.

## DTR-01 15-minute Bollinger squeeze: a flat middle line and narrow bands, then widening bands, the money flow index past 50 and a close outside the band; out on a close back through the middle line
Data Trader - https://youtu.be/APSkB4hP73M (BEST Bollinger Bands Breakout Strategy For Daytrading Forex (Bollinger Bands Tutorial)) - batch 2 (YouTube search)

Bollinger Bands (20, 2) for breakouts, not reversals: the market must be ranging (a flat middle line, bands close together); then the bands start to widen, the money flow index crosses its 50 line and a big candle closes outside the band - the entry in its direction. The trade runs until a candle breaks back through the middle line. The video gives no stop.

- [E] Bands: A 20-period SMA with bands two standard deviations away. "a 20 period simple moving average in the middle and two standard deviation lines above and below it" (APSkB4hP73M 01:11)
- [E] Range: The middle line must be relatively flat. "the line needs to be relatively flat like this however it doesn't have to be perfectly flat" (APSkB4hP73M 03:51)
- [E] Squeeze: The bands must be close to each other. "next the two bands must be close to each other" (APSkB4hP73M 03:51)
- [E] Expansion: The bands start to widen. "you can see that the bands are starting to expand and the bbw is rising" (APSkB4hP73M 07:11)
- [E] MFI: The money flow index with a single 50 line. "first you need to change the indicator value to both 50" (APSkB4hP73M 06:31)
- [E] Breakout: The MFI crosses its middle line and a big candle closes beyond the band. "the mfi crosses above the middle line which means that it's a bullish signal plus a big green candle broke out of the upper standard deviation line" (APSkB4hP73M 07:17)
- [E] Exit: Close the trade when price breaks back through the middle line. "you want to close your trade once the price broke below the middle sma line" (APSkB4hP73M 08:55)
- [A] Squeeze: 15-minute bars (no timeframe stated); flat: the middle line moved less than 0.5 ATR(14) over 10 bars; narrow: the band width two bars earlier in the lowest quarter of the prior 50 bars; widening for two bars; MFI(14) beyond 50; a close beyond the band.
- [A] Stop: No stop in the video: a far guard stop 2% from the entry; out at the next open after a close back through the middle line; up to two trades a day, 02:00-15:00 New York; flat at 16:55.

Code check: look-ahead ok, fills ok; 107 signals, 68 simulated fills on research data.

## TLB-01 1-minute scalp: 20 / 50 / 100 moving averages stacked, a pullback under the 20 and a Williams fractal arrow; stop under the 50 (or the 100), 1.5R
TradingLab - https://youtu.be/bKPs2aOsvsk (EASY Scalping Strategy For Day Trading (High Win Rate Strategy)) - batch 2 (YouTube search)

Moving averages 20, 50 and 100 stacked in order (not crossing). Price pulls back under the 20; the Williams fractal's arrow in the trend's direction is the entry, with the stop under the 50 and a 1.5 reward-to-risk target. If the pullback crossed the 50 the stop goes under the 100; if price closed beyond the 100 the next arrow is ignored.

- [E] Timeframe: The 1-minute chart. "a simple scalping strategy that works perfect for the 1 minute time frame" (bKPs2aOsvsk 00:00)
- [E] Averages: Lengths 20, 50 and 100. "Change length 1 to 20, Length 2 to 50, and length 3 to 100" (bKPs2aOsvsk 01:04)
- [E] Stack: No trade while the averages cross each other. "If they are crossing each other like this, then you should not enter the trade" (bKPs2aOsvsk 01:30)
- [E] Pullback: Price crosses under the 20. "Then we wait for price to cross under the 20 day moving average" (bKPs2aOsvsk 02:11)
- [E] Entry: The Williams fractal's arrow is the entry. "We keep waiting till the Williams fractals indicator gives us the green arrow" (bKPs2aOsvsk 02:14)
- [E] Stop and target: The stop below the 50, the target 1.5 times the risk. "put the stop loss right below the 50 day, and the have a 1.5 profit ratio" (bKPs2aOsvsk 02:21)
- [E] Deep pullback: If the pullback crossed the 50: the stop below the 100, still 1.5. "you are going to add a stop loss right below the 100 day and still set a 1.5 ratio" (bKPs2aOsvsk 02:39)
- [E] 100 line: A close below the 100 cancels the next arrow. "So if the price ever closes below the 100 just disregard the next green arrow" (bKPs2aOsvsk 03:10)
- [A] Entry: Simple moving averages; the fractal is the 2-bars-each-side pivot, known two bars after it; the pullback within the last 10 bars; entry at the next open after the close that confirms the arrow; the stop one tick beyond the average; up to three trades a day, 02:00-15:00 New York; flat at 16:55. Mirror for shorts.

Code check: look-ahead ok, fills ok; 6698 signals, 355 simulated fills on research data.

## TMA-01 1-minute Fibonacci scalp: a break of structure, a limit at the 0.618 retracement, stop at the 1.0, target the previous swing
The Moving Average - https://youtu.be/AlsXNhTm4AA (The 1-Minute Fibonacci Scalping Strategy (That Actually Works)) - batch 2 (YouTube search)

In a 1-minute micro trend (lower highs for shorts) wait for a break of structure, draw the Fibonacci from the last lower high to the end of the break, and sell at the 0.618 'gold zone' (a limit order is fine). The stop is the 1.0 level, the target the previous swing low (the 0). Trades last minutes.

- [E] Zone: The 0.5-0.618 retracement, the 'gold zone'. "in this strategy we focus on the 0.5 to 618 retracement range also called the gold zone" (AlsXNhTm4AA 01:27)
- [E] Trend: A short-term trend: lower highs in a downtrend. "first identify a short-term trend in a downtrend you're looking for lower highs forming" (AlsXNhTm4AA 01:47)
- [E] Fibonacci: Draw from the last lower high past the break to the start of the retracement. "take your Fibonacci tool and draw from the last lower high in a downtrend past the break to the start of the retracement" (AlsXNhTm4AA 02:04)
- [E] Rules: The 1-minute chart, with the micro trend, after a break of structure. "only trade on the one minute chart trade with the current micro trend wait for a break of structure" (AlsXNhTm4AA 02:29)
- [E] Stop and target: The stop at the 1 level, the target at the previous swing low. "your stop loss is at the one level and your take-profit is at the previous swing low" (AlsXNhTm4AA 03:29)
- [E] Entry: Ideally the entry is at the 0.618. "ideally you want to enter in on the 618 because it's going to give you the best risk-to-reward ratio" (AlsXNhTm4AA 03:41)
- [E] Limit: A limit order at the 0.618. "I really like entering on the 618 even with a limit order" (AlsXNhTm4AA 04:21)
- [A] Entry: Micro trend: the last two confirmed 1-minute swing highs falling (lows rising), 2 bars each side; the break: a close through the last swing low (high); the leg ends at its extreme once two candles fail to pass it; a limit at its 0.618, valid 15 candles; the stop one tick beyond the 1.0; the target the leg's end; up to three trades a day, 02:00-15:00 New York; flat at 16:55.

Code check: look-ahead ok, fills ok; 3207 signals, 357 simulated fills on research data.

## FXP-01 London and New York ORB: the first 15-minute candle of each session, stop orders both ways (one cancels the other), stop on the far side, 1:2
FX Playbook - https://youtu.be/mB41oa2y0-k (I Tried The "London & New York ORB" Strategy For A Week... And It Shocked Me) - batch 2 (YouTube search)

A plain opening range breakout run for a week: at the London and at the New York open mark the first 15-minute candle's high and low and place a buy stop above and a sell stop below; when one fills, the other is deleted. The stop is the opposite side of the range and the target 1:2. At most one trade per session.

- [E] Sessions: Two trades at most a day: one in London, one in New York. "Every day, we'll take two trades max. One during the London session and one during the New York session" (mB41oa2y0-k 00:17)
- [E] Range: The first 15-minute candle's high and low. "On the M15 chart, I'll mark the high and low of the very first 15minute candle of the session" (mB41oa2y0-k 00:20)
- [E] Orders: Two pending orders. "I place two pending orders, a buy stop at the high and a sell stop at the low" (mB41oa2y0-k 03:57)
- [E] One cancels the other: When one fills, the other is deleted. "the sell stop was the one that triggered. I immediately deleted the buy stop" (mB41oa2y0-k 03:06)
- [E] Stop and target: The stop on the range's other side, the target 1:2. "Stop loss goes on the opposite side of the range. target is a clean 1:2 riskto-reward" (mB41oa2y0-k 00:45)
- [A] Sessions: London opens 03:00 and New York 08:00 New York time (first candles 03:00-03:15 and 08:00-08:15); orders one tick beyond the range, valid for two hours; the stop one tick beyond the far side; flat at 16:55.

Code check: look-ahead ok, fills ok; 238 signals, 226 simulated fills on research data.

## DHN-01 Gold mean reversion (1 hour): VWAP anchored at a major swing, beyond the 2nd deviation band a close back across the Kaufman adaptive average; stop on it and trailed, out at the VWAP
Commodities by Dhan - https://youtu.be/9Mq77h4vtQs (Gold Mean Reversion Strategy Using Anchored VWAP | Entry, Stop Loss and Exit) - batch 2 (YouTube search)

Mean reversion on gold with an anchored VWAP (Hindi): anchor the VWAP at a major high in a falling market, with bands 1, 2 and 3 standard deviations away. Buy between the -2 and -3 bands when price turns up across the Kaufman adaptive moving average; that average is the stop and the trailing stop; exit at the VWAP or on a break of the average, whichever comes first. Shorts mirror it from a major low, sold at the +2 band or beyond. Any timeframe works; he finds 1 hour best.

- [E] Anchor: Start from a major high or low. "hamen ek mejar haaee yaa mejar lo ke saath staart karanaa hotaa hai" (9Mq77h4vtQs 02:40)
- [E] Bands: Bands at 1, 2 and 3 standard deviations either side. "aur plas maainas van, too aur three staindard devieshan ho gae" (9Mq77h4vtQs 04:08)
- [E] Zone: Buy between the -2 and -3 bands. "hamen tab baay karanaa hai jab ye -2 aur -3 ke beech men ho" (9Mq77h4vtQs 04:31)
- [E] Trigger: Long when price turns up from there and crosses the red line (the KAMA). "jaise hee ye vaapas oopar kee taraph jaaegaa aur red laain ko kros karegaa. yahaan par hamen long le lenaa hai" (9Mq77h4vtQs 06:22)
- [E] Stop: The stop is the KAMA, and the trailing stop too. "imeedietalee hamaaraa jo stop los hogaa vo yahee mooving evarej ban jaaegaa aur hamaaraa treling stop los bhee yahee rahegaa" (9Mq77h4vtQs 06:28)
- [E] Exit: Exit at the VWAP or on a break below the red line. "yaa to yah bilkul veevap ke paas men pahunch jaae yaa phir yah red laain ke neeche brek kar jaae" (9Mq77h4vtQs 06:47)
- [E] Shorts: Shorts when price touches the +2 band or is above it. "hamen tab short karanaa hai jab ye olamost too staindard devieshan ke ko tach kar rahaa ho yaa usake oopar ho" (9Mq77h4vtQs 09:29)
- [E] Timeframe: The 1-hour chart is the most effective for him. "lekin treding ke lie mere lie sabase jyaadaa iphektiv jo mainne phaaind kiyaa hai vo hai van ovar kaa taaim phrem" (9Mq77h4vtQs 01:37)
- [A] Anchor: A major swing: a 1-hour pivot with 10 candles on each side, at most 240 candles old; the VWAP and its deviation from that candle's first minute (Delta volume); KAMA (10, 2, 30); the signal: a 1-hour close across the KAMA with price between the -2 and -3 bands (shorts: at +2 or beyond) in the last four candles; one trade per anchor.
- [A] Exit: The stop one tick beyond the KAMA or the signal candle's extreme, whichever is further, then moved to the KAMA after each candle; the target the VWAP at the signal; held overnight (swing); up to two trades a day.

Code check: look-ahead ok, fills ok; 33 signals, 31 simulated fills on research data.

## SCF-01 9:30 candle: a 1-minute close beyond the first 5-minute candle's high (low), a retest candle that trades back to it and closes away in the trade's colour; stop past the breaking candle, 2R
Scarface Trades - https://youtu.be/jq-fpkPv3-A (My Simple "9:30AM Candle" Scalping Strategy (Backtested 1000 Times)) - batch 2 (YouTube search)

The first 5-minute candle at 9:30 New York gives a box. A 1-minute close above (below) it sets the direction; price must come back and retest that edge, and a candle there that shows the buyers (sellers) winning is the entry. The stop is the far end of the candle that broke the edge, the target at least 2R. He trades only the first 90 minutes.

- [E] Box: Wait for the first 5-minute candle at 9:30 Eastern. "we wait for the market to open at 9:30 a.m. Eastern, and we wait for the first 5minute candle to develop" (jq-fpkPv3-A 06:42)
- [E] Box: Mark its high and low. "We want to mark out the high and the low of the first fiveminute candle" (jq-fpkPv3-A 06:52)
- [E] Break: On 1 minute a candle must close beyond the box. "on the one minute, we simply need the candle to close below or above the five-minute high" (jq-fpkPv3-A 07:17)
- [E] Retest: Price comes back to retest that edge. "To focus on the retest, all we're looking for is the stock to now come back into the 5-minute low" (jq-fpkPv3-A 07:36)
- [E] Retest candle: At the retest he needs a big candle of the trade's colour or a hammer-type candle (his 5-minute version). "I need a big red candle for this retest or I need a hammerstick candle" (FEmD-hK1-yU 06:56)
- [E] Stop: The stop goes past the candle that broke the edge, as in every example. "I would put my stop loss below the candle that broke above the 5-minute high. Once again, like every example we've done" (jq-fpkPv3-A 15:11)
- [E] Target: The target is at least 2R ('2-hour multiple' in the captions). "our profit target simply needs to be at least a 2-hour multiple" (jq-fpkPv3-A 10:36)
- [E] Window: Only the first 90 minutes. "we only want to trade the first 90 minutes of the market open" (jq-fpkPv3-A 11:14)
- [A] Entry: The retest candle: a 1-minute candle that trades back to the edge and closes beyond it in the trade's colour; a close beyond the other edge first switches the side; entry at the next open; the stop one tick past the breaking candle; target 2R; one trade a day, 9:35-11:00 New York; flat at 16:55.

Code check: look-ahead ok, fills ok; 105 signals, 104 simulated fills on research data.

## JGM-01 1-minute Heikin Ashi scalp, 10:00-12:00 New York: EMA 100 side, two flat-sided candles against it, a big doji; in at its close, stop past its wick, 1:1
Jooviers Gems - https://youtu.be/_q-VI9hGNTE (The Heikin Ashi Scalping Strategy (Stupid Simple And Proven)) - batch 2 (YouTube search)

A six-step checklist on Heikin Ashi candles: trade 10:00-12:00 New York only, with the EMA 100 as the trend line (above it, buys only). Wait for a clean pullback - at least two flat-sided Heikin Ashi candles against the trend - then a 'high-volume' doji, one bigger than one of the two candles before it. Enter when it closes, the stop past its wick, take 1:1.

- [E] EMA: One indicator: the EMA set to 100. "By default, you'll be on the 9 EMA, but you'll go into settings and switch that to 100" (_q-VI9hGNTE 05:19)
- [E] Window: He trades 10:00 a.m. to 12:00 p.m. "the time window I like to trade it from is from 10:00 a.m. up until 12:00 p.m." (_q-VI9hGNTE 06:12)
- [E] Trend: Below the EMA, sells only (above, buys only). "we're below the EMA, so we would only be looking for sells" (_q-VI9hGNTE 07:27)
- [E] Pullback: A clean pullback: at least two flat-sided Heikin Ashi candles of one colour against the trend. "it looks like at least two of the same color flat side Heikin-Ashi candlesticks against the trend" (_q-VI9hGNTE 07:41)
- [E] Doji: A doji: a small body with long wicks on both sides. "a doji is simply a candlestick that has a small body with long wicks on the top and the bottom" (_q-VI9hGNTE 08:40)
- [E] High volume: High volume: the doji is bigger than the candle before it or the one before that. "what signifies it as high volume is when that doji candlestick is bigger than the candlestick before it or the one before that one" (_q-VI9hGNTE 08:47)
- [E] Entry: Enter on the 1-minute chart as soon as the doji closes. "we're entering on the 1-minute time frame as soon as that doji candlestick, the high volume doji candlestick, closes" (_q-VI9hGNTE 09:47)
- [E] Stop: The stop goes past the doji's wick. "the stop loss is going to go below the dojis that we actually entered on, the lowest wick of the doji" (_q-VI9hGNTE 10:04)
- [E] Target: At least 1:1. "for our take profit, which is step six, we're going for at least a 1:1 risk-to-reward ratio" (_q-VI9hGNTE 10:26)
- [A] Candles: The EMA 100 of the Heikin Ashi close (TradingView computes it on the chart's candles); a doji: body at most 30% of its range, each wick at least 20%; a flat side: a wick of at most one tick; the two flat candles end within the three candles before the doji.
- [A] Exit: Entry at the next open; the stop one tick past the Heikin Ashi doji's wick; target 1R; up to three trades a day; flat at 16:55.

Code check: look-ahead ok, fills ok; 429 signals, 290 simulated fills on research data.

## TST-01 London breakout: the four hours before London's open make the range, the first 30-minute close outside it; stop 2 range-widths away, target 3
Trading Strategy Testing - https://youtu.be/UXN50MOGDmA (I Tested London Breakout Trading Strategy x100 Times with FREE INDICATOR - London Breakout Strategy😱) - batch 2 (YouTube search)

A subscriber's London breakout, tested 100 times: the range is the last four hours before the London open, wicks included. From the open, the first 30-minute candle that closes above the range buys (below it sells) at once. With L the range's width, the stop is 2L from the entry and the target 3L.

- [E] Range: Only the last four hours before the London open. "will only take into consideration the last four hours before the opening of the london session" (UXN50MOGDmA 02:05)
- [E] London: London opens at 8 GMT. "at 8 am gmt according to this strategy" (UXN50MOGDmA 02:02)
- [E] Signal: A 30-minute candle closing beyond the range. "we should immediately go down to the 30 minutes time frame and wait for any candle that closes either above or below our price range" (UXN50MOGDmA 03:43)
- [E] Entry: In at once. "if a candle closes above the price range we immediately go long" (UXN50MOGDmA 03:51)
- [E] Target: The target 3L from the entry. "initially we'll have the first take profit at 3l distance from our entry point" (UXN50MOGDmA 05:30)
- [E] Stop: The stop 2L from the entry. "regarding the stop loss we'll just place it at a 2l distance from our entry" (UXN50MOGDmA 05:40)
- [A] Entry: The range is 23:00-03:00 New York (London's 08:00 = 03:00 New York); the first 30-minute close beyond it between 03:00 and 11:00 New York, entry at the next open; the stop 2 widths and the target 3 widths from the fill (1.5R); one trade a day; flat at 16:55.

Code check: look-ahead ok, fills ok; 109 signals, 109 simulated fills on research data.

## RBF-01 New York gold: the 06:00-10:00 candle's high (low) taken after 10:00, the sweep leg's last 1-minute fair value gap closed through (inverse FVG); stop past the sweep, 1:3, break-even at 1:1.5
RBI Forex - https://youtu.be/HLLWXjZ_iAc (XAUUSD New York Session Strategy | Gold Trading Setup & Entry Rules) - batch 2 (YouTube search)

A mechanical New York model for gold: mark the 4-hour candle from 06:00 to 10:00 New York. After 10:00 wait for price to take its high or low; on 1 minute take the last fair value gap inside the leg that made the sweep. When the market breaks through that gap with strong delivery (an inverse FVG), enter; the stop goes past the sweep's swing, the target is a fixed 1:3, and at 1:1.5 the stop moves to break-even. A tap that is rejected first is not taken.

- [E] Candle: Mark the 06:00-10:00 New York 4-hour candle's high and low. "you will mark the 4-hour candles highs and lows between 6:00 to 10:00 a.m. New York time" (HLLWXjZ_iAc 07:09)
- [E] Sweep: From 10:00, wait for the market to take its high or low. "you will wait for the 10:00 a.m. session to start and you will wait for market to either manipulate the high or the low of the 4-hour candle that we have marked" (HLLWXjZ_iAc 07:30)
- [E] Signal: An inverse fair value gap (or a market structure shift). "you will look for an inverse fair value gap or a market structure shift" (HLLWXjZ_iAc 07:49)
- [E] Gap: Always the last fair value gap inside the last 1-minute swing that made the sweep. "we will always consider the last fair value gap inside the last 1-minute swing, which has manipulated either the low or the high" (HLLWXjZ_iAc 10:27)
- [E] Break: The market must break the gap with strong delivery. "market needs to break this fair value gap with strong delivery" (HLLWXjZ_iAc 10:56)
- [E] Rejection: A tap, a rejection and then a break is not a high-probability entry. "market will tap here, market will give you a rejection, and then market will break it" (HLLWXjZ_iAc 11:07)
- [E] Stop and target: The stop below the last swing low, a mechanical 1:3. "Stop loss will go below the last swing low, and our target according to the strategy is going to be a mechanical 1:3" (HLLWXjZ_iAc 12:47)
- [E] Break-even: At 50% of the way (1:1.5) the stop goes to break-even. "once the market has gone 50% towards our target, what you can do is you can move your stop loss to break even" (HLLWXjZ_iAc 08:12)
- [A] Entry: Entries 10:00-14:00 New York (the 10:00 four-hour candle); the leg runs from the last confirmed 1-minute pivot (2 bars each side) before the sweep's extreme; the entry: the first candle back into the gap closes through its far side (a candle that touches it without closing through spoils the leg); the stop one tick past the extreme; one trade a day; flat at 16:55.
- [A] Not coded: His market-structure-shift alternative needs a displacement judged by eye and is not coded.

Code check: look-ahead ok, fills ok; 49 signals, 42 simulated fills on research data.

## DTR-02 Supertrend (10, 3) and the 200 EMA agreeing (15 minutes); out when the Supertrend turns
Data Trader - https://youtu.be/peCdKOcD8iM (BEST Supertrend Strategy for Daytrading Forex (Supertrend Tutorial)) - batch 2 (YouTube search)

The Supertrend for the short-term trend and the 200 EMA for the long-term one: take the Supertrend's buys only above the 200 EMA (sells only below); the entry comes when both agree, whichever happens second. The trade closes when the Supertrend turns.

- [E] Supertrend: The Supertrend at its default settings. "the default settings of the super trend indicator" (peCdKOcD8iM 04:57)
- [E] Trend: Buys only above the 200 EMA. "you only take buy signals from the super trend when the price is above the 200 ema line" (peCdKOcD8iM 05:05)
- [E] Entry: Price crossing above the EMA while the Supertrend is green is the buy. "once the price crosses above the 200 ema line while the super trend is still colored green that is the time where you want to take a buy position" (peCdKOcD8iM 05:31)
- [E] Exit: Close the trade when the Supertrend turns. "you close your trade here when the super trend turns red" (peCdKOcD8iM 05:45)
- [A] Exit: 15-minute bars (no timeframe given); Supertrend (10, 3), TradingView's default; entry at the next open after the close where both first agree; no stop besides the flip: a far guard stop 2% away; out at the next open after the Supertrend turns; up to three trades a day, 02:00-15:00 New York; flat at 16:55.

Code check: look-ahead ok, fills ok; 214 signals, 110 simulated fills on research data.

## BBM-01 VWAP break and retest (5 minutes): a strong candle through the session VWAP, a rejection back at it, a close beyond the rejection candle; stop under the retest, 1:2
Bullish Bull Master - https://youtu.be/taKfPCTvIuA (VWAP Trading Strategy 🔥 | XAUUSD Gold Scalping Strategy | VWAP Break & Retest) - batch 2 (YouTube search)

Gold scalping around the VWAP (Hindi): above the VWAP the bias is bullish, but he never buys for that alone. He waits for a strong candle to close through the VWAP, a retest of the VWAP with a bullish rejection and a confirming close, then enters; the stop goes under the retest's swing low and the target is at least 1:2. Price weaving sideways through the VWAP is avoided.

- [E] Bias: Price above the VWAP: a bullish base. "jab praais vee veb ke oopar tred kar rahaa hai to hamaaraa bes bulish rahegaa" (taKfPCTvIuA 01:21)
- [E] Sequence: Wait for the break's close, the retest, the confirmation, then the entry. "ham vet karenge brek kaa kloj kaa reeitest, kanpharmeshan aur entree" (taKfPCTvIuA 01:34)
- [E] Break: A strong candle must close above the VWAP. "straang kaindal vee veb ke abav kloj honee chaahie" (taKfPCTvIuA 03:37)
- [E] Retest: A rejection at the retest: bullish confirmation. "yaad ritest par rijekshan bulish kanpharmeshan" (taKfPCTvIuA 04:00)
- [E] Stop: The stop below the retest's swing low. "esael ritest sving lo ke neeche" (taKfPCTvIuA 04:11)
- [E] Target: At least 1:2 (the next resistance if further). "nekst rejistens minimam van 2 kaa taaraget honaa chaahie" (taKfPCTvIuA 04:21)
- [E] Target: A 10-point stop wants a 20-point target. "esael agar meraa 10 point kaa hai to teepee mujhe 20 point kaa honaa chaahie" (taKfPCTvIuA 04:37)
- [E] Sideways: Price weaving around the VWAP (sideways) is avoided. "isako ham avoid karate hain" (taKfPCTvIuA 02:57)
- [A] Entry: 5-minute bars and the session VWAP from the gold day's start (17:00 New York); strong: a body of at least 0.5 ATR(14) and 60% of the candle, opening on the other side of the VWAP; the retest within 12 candles: a candle touching the VWAP and closing in the trade's colour beyond it; the entry: a close beyond that candle's high (low) within 3 candles; the stop one tick under the low from the rejection candle to the entry.
- [A] Sideways: Sideways: more than four VWAP crossings in the last 12 candles; a close back through the VWAP before the retest voids the break; target 2R; up to two trades a day, 03:00-15:00 New York; flat at 16:55.

Code check: look-ahead ok, fills ok; 38 signals, 38 simulated fills on research data.

## HWP-01 4-hour candle range: a sweep of the previous 4-hour candle's low (high) closing back inside, a 15-minute break of the high made before the low; stop past the low, 60% at the previous candle's high, the rest at the 4-hour swing
HOLD with Priyank - https://youtu.be/aydJQQuyB-w (Candle Range Strategy! एक ही Strategy से Crypto, Gold और Forex Trade करें? Priyank Sharma) - batch 2 (YouTube search)

Candle range (Hindi): when a 4-hour candle wicks below the previous 4-hour candle's low and closes back above it, there is a good chance of a move up to that candle's high. On 15 minutes, enter as soon as the high made just before the lowest low breaks (at once if it already broke); the stop goes below that low. 60% comes off at the previous 4-hour candle's high with the stop moved to the entry; the rest runs to the previous swing high. The first target must be at least 1:1.

- [E] Candle range: The 4-hour candle goes below the previous one, fakes out and closes back above. "neeche gaee, phek aaut karaa aur oopar kloj ho gaee" (aydJQQuyB-w 04:36)
- [E] 4 hours: The 4-hour chart. "main 4 ghante kaa chaart jo hai is par lagaa rahaa hoon" (aydJQQuyB-w 05:25)
- [E] Entry chart: He takes the entry on 15 minutes. "jaise mujhe 15 minat pasand hai, main hameshaa bolataa hoon to main 15 minat pe karataa hoon" (aydJQQuyB-w 08:41)
- [E] Level: The high made just before the lowest low. "jo hamaaraa loest lo hai, isase theek pahale banaa huaa haaee" (aydJQQuyB-w 09:34)
- [E] Entry: As soon as that high breaks, enter. "jaise hee vah haaee brek ho turant aap tred men entree kar lenaa" (aydJQQuyB-w 09:52)
- [E] Already broken: If it already broke, enter straight away. "agar kar chukee hai to yahaan pe seedhaa entree kar lo" (aydJQQuyB-w 10:14)
- [E] Stop: The stop is that low. "stop los yah vaalaa lo rahegaa" (aydJQQuyB-w 10:37)
- [E] Reward: At least 1:1 to the first target. "risk too rivord hai vo minimam 1:1 to ho" (aydJQQuyB-w 11:27)
- [E] Target 1: The first target: the previous 4-hour candle's high. "taaraget pahale 4 ghante kaa haaee kahaan par hai" (aydJQQuyB-w 11:20)
- [E] Partial: 60% booked at the first target. "pahale taaraget par ham log 60% pojeeshan buk kar lenge" (aydJQQuyB-w 11:48)
- [E] Break-even: Then the stop goes to the entry. "apanaa stop los entree par kar lenge" (aydJQQuyB-w 11:58)
- [E] Target 2: The rest can run to the previous swing high. "ho sakataa hai ki vo pichhale haaee tak bhee chalaa jaae jo pichhalaa sving haaee ho" (aydJQQuyB-w 07:21)
- [A] Entry: The sweeping and the previous 4-hour candle in the same gold day; the 15-minute level: the last 15-minute pivot high (2 bars each side) before the lowest low, confirmed by the 4-hour close; a 15-minute close beyond it up to the next 4-hour candle's close (before the 4-hour close: in at that close); entries 02:00-15:00 New York; the stop one tick past the low.
- [A] Exit: Half (the desk's partial) instead of 60% at the first target, the stop then to the entry; the rest at the nearest confirmed 4-hour pivot beyond the first target (all at the first target when there is none); up to two trades a day; flat at 16:55.

Code check: look-ahead ok, fills ok; 25 signals, 23 simulated fills on research data.

## TDN-01 EMA 10 / 30 with Heikin Ashi (1 hour, 4-hour trend): after a pullback to an EMA the first Heikin Ashi candle of the trend's colour at a higher low; stop under the swing, out on the first opposite candle
Trader DNA - https://youtu.be/p7ZYrxZo_38 (🔴 EMA-Heiken Ashi | This is The Trading Strategy The Top 5% Use (and it makes trading way too EASY!)) - batch 2 (YouTube search)

Heikin Ashi candles to time entries and exits: the higher timeframe (4 hours for a 1-hour chart) must make higher highs and higher lows with the EMA 10 above the EMA 30, and the trading chart too. When price bounces off either EMA and the first bullish Heikin Ashi candle forms at a higher low, buy at its close; the stop goes under the current swing low; the trade ends at the close of the first opposite-colour candle.

- [E] Trend: The higher timeframe makes higher highs and higher lows. "the higher time frame must be in an uptrend what this means is that the high time frame has to be making higher highs and higher lows" (p7ZYrxZo_38 07:55)
- [E] Timeframes: For a 1-hour chart the higher timeframe is 4 hours. "if you're trading the one hour chart then the higher time frame would be the four-hour chart" (p7ZYrxZo_38 08:01)
- [E] Timeframe: Nothing below the 1-hour chart. "i don't like to trade any time frame lower than the one hour chart" (p7ZYrxZo_38 08:09)
- [E] EMAs: EMA 10 and 30 for the trend's momentum. "i use the 10 email and 30 ema to determine the momentum of the trend" (p7ZYrxZo_38 08:41)
- [E] Both charts: The trading chart must meet both criteria too. "the time frame you're trading on must have both criteria one and two as well" (p7ZYrxZo_38 08:50)
- [E] Entry: A bounce off either EMA and the first bullish Heikin Ashi candle at a higher low. "i will look to go long when the price bounces off either of the exponential moving averages and the first bullish high kanasi is formed at a higher low" (p7ZYrxZo_38 08:50)
- [E] Stop: The stop below the current swing low. "then place stop loss below the low of the current swing low" (p7ZYrxZo_38 09:05)
- [E] Exit: Out at the close of the first opposite Heikin Ashi candle. "a bullish hikanasi bar was formed and that means to get out of the trade at the close of the bar" (p7ZYrxZo_38 11:42)
- [A] Trend: Higher highs and lows: the last two confirmed pivots (2 bars each side) rising on both charts; the pullback: up to 8 Heikin Ashi candles of the other colour before the signal, one of them touching the 10 or 30 EMA; the higher low: above the last confirmed swing low before the pullback.
- [A] Exit: Entry at the next open; the stop one tick under the pullback's low; out at the next open after the first opposite candle; up to two trades a day, 02:00-15:00 New York; flat at 16:55 (the desk's intraday exit).

Code check: look-ahead ok, fills ok; 20 signals, 20 simulated fills on research data.

## TSM-01 MACD money map: daily MACD side, a 4-hour cross beyond 0.5 at least two candles old, a 1-hour histogram flip; swing stop, half at 2R and break-even, the rest out on the opposite cross (swing)
The Secret Mindset - https://youtu.be/S2HaCa0b-bY (My Boring MACD Trading Strategy Just Hit 71% Win Rate This Month) - batch 2 (YouTube search)

The MACD as three systems in one routine: the daily MACD's side of zero is the day's bias; a 4-hour crossover far from zero (beyond 0.5) is the setup, entered only two or three candles after it; a 1-hour histogram flip is the trigger, entered at the candle's close. The stop goes at the recent swing; at 2R half comes off and the stop goes to break-even; the rest trails until the opposite MACD cross. A system for moves that run for days.

- [E] Zero line: Above zero buys only, below zero sells only. "ONLY look for buys. Below zero equals I ONLY look for sells" (S2HaCa0b-bY 02:09)
- [E] Distance: Only crossovers far from zero: beyond 0.5. "Only take crossovers that happen far from the zero line. Above 0.5 or below minus 0.5 on most charts" (S2HaCa0b-bY 03:58)
- [E] Wait: Wait 2 or 3 candles after the crossover. "wait 2 or 3 candles after the crossover before entering" (S2HaCa0b-bY 05:02)
- [E] Daily: The daily chart's MACD side is the trend. "Daily tells me the trend—which side of zero is MACD on?" (S2HaCa0b-bY 09:44)
- [E] Trigger: The 1-hour histogram flip is the entry. "1-hour gives me the entry—is the histogram confirming with a flip?" (S2HaCa0b-bY 09:59)
- [E] Entry, stop, target: Entry at the candle close; stop at the recent swing; target 2R. "Entry happens at candle close, never mid-candle. Stop goes at the recent swing high or low. Target is always 2 times my risk" (S2HaCa0b-bY 13:17)
- [E] Half and trail: Half off at the target, the stop to break-even, the rest trailed to the opposite MACD cross. "When price hits my target, I take half off. Move my stop to breakeven on the rest. Trail the remaining position with the opposite MACD cross" (S2HaCa0b-bY 13:30)
- [E] Holding: The trend system catches moves that run for days or weeks. "This catches the big moves that run for days or weeks" (S2HaCa0b-bY 01:34)
- [A] Settings: MACD (12, 26, 9), the default; the distance read in dollars on gold; the 4-hour cross two to six 4-hour candles old and still standing; the stop one tick beyond the last confirmed 1-hour swing (2 bars each side), else the last 10 candles' extreme; the opposite cross on the 1-hour chart; held overnight (swing); one trade a day.
- [A] Not coded: His 'price at a key level' check is drawn by eye and is not coded.

Code check: look-ahead ok, fills ok; 4 signals, 4 simulated fills on research data.

## TST-02 Daily pivots with RSI 80 / 20 (15 minutes): a stop order at the next candle's low (high), stop at the nearest pivot beyond (the next one when very close), 1.2R
Trading Strategy Testing - https://youtu.be/WvClVAQQaBA (Pivot Point Trading Strategy + RSI Easy Forex Scalping Strategy TESTED 100 TIMES - UNEXPECTED) - batch 2 (YouTube search)

Pivot points (traditional, daily) with the RSI at 80 / 20, tested 100 times on 15 minutes: when the RSI reaches 80, sell at the bottom of the next candle; at 20, buy at its top. The stop is the closest pivot level beyond the entry - the following one when price is very close to it - and the target 1.2 times the risk.

- [E] Pivots: Traditional pivots on the daily timeframe. "we will use the traditional type in the daily time frame" (WvClVAQQaBA 01:39)
- [E] RSI: The RSI's 80 and 20 levels. "we will use the 80 and 20 levels of the rsi" (WvClVAQQaBA 02:15)
- [E] Timeframe: The 15-minute chart. "we will use the 15 minutes time frame today" (WvClVAQQaBA 02:22)
- [E] Short: RSI at 80: sell at the bottom of the next candle. "when the price gets to 80 rsi we will consider going short as the market is overbought we will enter the market at the bottom of the next candlestick" (WvClVAQQaBA 03:09)
- [E] Stop and target: The stop at the closest support or resistance level, the target 1.2 times the risk. "the stop loss will be set at the closest supporter resistance level and the take profit is 1.2 time the risk involved" (WvClVAQQaBA 03:14)
- [E] Long: RSI at 20: buy at the top of the following candle. "our entry will be at the top of the following candle" (WvClVAQQaBA 03:24)
- [E] Close level: When price is very close to a level, the next one is the stop. "if the price is very close to a certain pivot point key level we will consider the following one as our stop loss level" (WvClVAQQaBA 03:35)
- [A] Entry: RSI(14); pivots P, R1-R4 and S1-S4 (TradingView's traditional formulas) from the previous gold day; the signal: RSI crossing to 80 or above (20 or below); a stop order one tick beyond the next candle's low (high), valid for two candles; 'very close': within half an ATR(14); the stop one tick beyond the level; up to two trades a day, 02:00-15:00 New York; flat at 16:55.

Code check: look-ahead ok, fills ok; 21 signals, 14 simulated fills on research data.

## TGG-01 20 EMA scalp (5 minutes): a green candle up through the EMA, a red one after it that holds, a stop order at its high; out on a close under the EMA, 1:3 of the distance to the EMA
Tanisha Garg - https://youtu.be/KjPH6Fv1T6M (The Best 5-Minute Scalping Strategy (Simple & Profitable)) - batch 2 (YouTube search)

One indicator, the 20 EMA (Hindi, shown on Indian stocks): a green candle closes up through the EMA; within the next two candles a red one forms that does not close back below it; any candle that breaks that red candle's high is the entry, at once. Her stop is a candle closing below the EMA (if it comes before the entry, no trade); the target is 1:3 of the entry's distance to the EMA. Mirror for sells.

- [E] EMA: The 20 EMA. "hamen yooज़ karanaa hai 20 eeemae" (KjPH6Fv1T6M 05:50)
- [E] Timeframe: A 5-minute scalping strategy. "dis ij a phaaiv minat skailping stretajee" (KjPH6Fv1T6M 05:56)
- [E] Steps: Step one a green candle; step two one of the next two candles red; step three the red candle's high breaks: entry. "step van, hamen ek green kaindal chaahie. step too, usakee agalee do kaindal men se koee bhee ek red bananee chaahie. step three, us red kaa jab bhee haaee tootaa, entree" (KjPH6Fv1T6M 12:26)
- [E] Green candle: The green candle closes from below up above the EMA. "chaahie jo neeche se oopar kee taraph eeemae ke oopar kloj ho" (KjPH6Fv1T6M 12:09)
- [E] Red candle: The red candle must not close below (that is the stop). "bat vo neeche kloj naheen karanee chaahie kyonki vahee to hamaaraa esael hai" (KjPH6Fv1T6M 13:36)
- [E] Entry: Not on a close: the moment the high breaks, enter. "ham klojing pe naheen haaee tootaa imeedietalee yoo need too entar" (KjPH6Fv1T6M 08:33)
- [E] Stop: A candle closing below the EMA is the stop. "is mooving evarej ke neeche agar koee bhee kaindal kloj ho jaatee to vo hamaaraa esael hotaa" (KjPH6Fv1T6M 15:07)
- [E] Stop first: If the stop comes before the entry, no entry. "yaanee entree ke pahale hee esael aa gayaa, to yahaan pe hamen entree naheen karanee hai" (KjPH6Fv1T6M 18:45)
- [E] Risk: The EMA's level at the time is the stop for the 1:3. "jahaan hamaaraa mooving evarej is taaim chal rahaa hai vo hamaaraa esael ho jaataa hai" (KjPH6Fv1T6M 17:26)
- [E] Target: The target is 1:3. "yahaan pe 1:11 hai hamen chaahie 1:3" (KjPH6Fv1T6M 17:38)
- [A] Entry: The green candle opens below the EMA or follows a close below it; the stop order one tick beyond the red candle, valid 6 candles and cancelled at a close back through the EMA; the target three times the trigger's distance to the EMA at the red candle.
- [A] Stop: A hard stop one tick under the setup's two candles and the EMA (her stop is a close, which the desk applies as an exit at the next open after a 5-minute close through the EMA); up to three trades a day, 02:00-15:00 New York; flat at 16:55.

Code check: look-ahead ok, fills ok; 1133 signals, 348 simulated fills on research data.

## FSE-01 1-minute Parabolic SAR with Williams %R (140): %R leaves the -95 (-5) zone, the SAR flips, a candle of the trade's colour; stop at the SAR, 1:1.5
Forex Strategy Explorer - https://youtu.be/--2sQGm_zK0 (Easy 1-Minute Forex Scalping Strategy | Sniper Entry Strategy Using Parabolic SAR) - batch 2 (YouTube search)

A 1-minute 'sniper entry': Williams %R (140) with levels -5 and -95, and the Parabolic SAR at its defaults. For a buy, %R is below -95 and then moves out upward; wait for the SAR to flip below the candles and for that candle to be bullish, and buy after it closes. The stop is the SAR dot, the target 1:1.5.

- [E] Timeframe: The 1-minute chart. "set the time frame to 1 minute" (--2sQGm_zK0 00:41)
- [E] SAR: The Parabolic SAR at its default settings. "leave the settings at default in the input tab" (--2sQGm_zK0 01:01)
- [E] %R: Williams %R with a length of 140. "change the length of the indicator to 140" (--2sQGm_zK0 02:04)
- [E] Levels: Levels -5 and -95. "change the upper band number to minus5 and the lower band number to - 95" (--2sQGm_zK0 02:16)
- [E] Exit from the zone: Wait for %R to move up out of -95. "wait for the percenter line to move out of the minus 95 level upwards" (--2sQGm_zK0 03:06)
- [E] SAR flip: Then the SAR shifts below the candles. "wait for the parabolic S point to shift and be below the price Candlestick" (--2sQGm_zK0 03:14)
- [E] Candle: That candle must be bullish. "ensure that the formed Candlestick is bullish" (--2sQGm_zK0 03:24)
- [E] Entry: Buy after the bullish candle closes. "place a buy order after the bullish Candlestick is" (--2sQGm_zK0 03:32)
- [E] Stop: The stop at the SAR point. "place a stop loss at the parabolic ASR point" (--2sQGm_zK0 03:39)
- [E] Target: A target at 1 to 1.5. "use a Target take profit with a risk and reward ratio of 1 to" (--2sQGm_zK0 03:43)
- [A] Entry: SAR (0.02, 0.02, 0.2), TradingView's default; %R must stay out of the zone until the entry; the SAR's flip within 30 candles of %R's exit and after it; the first candle of the trade's colour within 3 candles of the flip; entry at the next open; the stop one tick beyond the SAR dot; target 1.5R; up to three trades a day, 02:00-15:00 New York; flat at 16:55.

Code check: look-ahead ok, fills ok; 1757 signals, 357 simulated fills on research data.

## TIQ-01 Supertrend with CCI (5 minutes): a pullback that takes the CCI beyond -100 (+100) and back, a candle past the last opposite candle's body; stop beyond the Supertrend, 1.5R
TradeIQ - https://youtu.be/p6H_pgga0rE (Supertrend + CCI: The Only Trading Strategy That 100% Works) - batch 2 (YouTube search)

The Supertrend for the trend, the CCI to confirm the pullback: with price above the Supertrend, a pullback must take the CCI into oversold and back above -100; then a bullish candle that closes above the body of the most recent bearish candle is the entry. The stop goes slightly below the Supertrend line, the target 1.5 times the risk.

- [E] Timeframe: It works on the 5-minute chart. "It works crazy well in a 5minute time frame" (p6H_pgga0rE 00:07)
- [E] Trend and pullback: Price above the Supertrend, then a pullback. "First, the price action must be moving above the super trend. Second, the market needs to make a pullback" (p6H_pgga0rE 03:29)
- [E] CCI: The CCI must get oversold. "Third, the CCI indicator must get oversold" (p6H_pgga0rE 03:42)
- [E] CCI back: Then the CCI line breaks back above the level. "Fourth, the CCI blue line must break above the 100 level" (p6H_pgga0rE 03:45)
- [E] Entry: A bullish candle closing above the body of the most recent bearish candle. "we're going to enter a long trade as soon as we have a bullish candlestick that closes above the body of the most recent bearish candlestick" (p6H_pgga0rE 03:55)
- [E] Stop: The stop slightly below the Supertrend line. "Our stop loss will be set slightly below the super trend line" (p6H_pgga0rE 04:04)
- [E] Target: 1.5 times the risk. "And for this strategy, we're going to be targeting one and a half times the risk" (p6H_pgga0rE 04:04)
- [A] Settings: Supertrend (10, 3) (his script's settings are not read out); CCI (20), TradingView's default; oversold: below -100 (the captions' '100 level' read as -100 for buys); the CCI's return within the 5 candles before the entry, the Supertrend not flipped since; one entry per CCI return.
- [A] Exit: Entry at the next open; the stop 0.1 ATR(14) beyond the line; target 1.5R; up to three trades a day, 02:00-15:00 New York; flat at 16:55.

Code check: look-ahead ok, fills ok; 308 signals, 230 simulated fills on research data.

## TDN-02 MADX Cobra (1 hour): beyond the SMA 200 high / low zone a close out of the EMA 10 zone with ADX (5) over 40; stop and exit on the EMA 10 zone's far side
Trader DNA - https://youtu.be/XCVgwFgjx3s (🔴The Only MA & ADX Indicator Trading Strategy You Will Ever Need (FULL TUTORIAL) - MADX Cobra System) - batch 2 (YouTube search)

Two moving-average zones and the ADX: SMA 200 lines of the highs and lows (the black zone) and EMA 10 lines of the highs and lows (the blue zone), with a 5-period ADX. Above the black zone only longs; a candle that breaks out of the blue zone and closes above its outer edge, with the ADX above 40, is the entry. The stop sits just outside the blue zone's far side; the trade exits when price closes on the other side of the blue zone. Inside either zone: no trade.

- [E] Black zone: SMA 200 of the highs and of the lows. "200 period sma calculated off the high of each candle 200 period sma calculated off the low of each candle" (XCVgwFgjx3s 01:44)
- [E] Blue zone and ADX: EMA 10 of the highs and of the lows; a 5-period ADX. "ten period ema calculated off the high of each candle ten period ema calculated off the low of each candle third five period adx" (XCVgwFgjx3s 02:02)
- [E] No-trade zone: Inside either zone: no trade. "if the price is ever inside the buffer zone of either moving average it's classed as a no trade zone" (XCVgwFgjx3s 06:56)
- [E] Side: Above the black zone, longs only. "the price has moved above the black zone which means we are now only going to take long trades" (XCVgwFgjx3s 07:28)
- [E] Entry: A candle breaks out of the blue zone and closes above its outer edge. "we then get a candle which breaks out of the blue buffer zone and closes above the outside edge of the blue zone" (XCVgwFgjx3s 07:36)
- [E] ADX: Only with the ADX above 40. "we only consider entering a trade if the adx line is above the 40" (XCVgwFgjx3s 08:38)
- [E] Stop: The stop just outside the blue zone's far side. "i draw a straight line back to the blue zone and place my stop at the outside the blue zone" (XCVgwFgjx3s 09:29)
- [E] Exit: Out on a close on the other side of the blue zone. "the exit is simply signaled when the price crosses and closes on the other side of the blue zone" (XCVgwFgjx3s 09:29)
- [A] Timeframe: 1-hour bars (no timeframe stated; his other video trades nothing under 1 hour); the signal: the first close beyond the blue zone's outer edge with the close beyond the black zone; the stop one tick beyond the blue zone's far edge at the signal; out at the next open after a close beyond that edge; up to two trades a day, 02:00-15:00 New York; flat at 16:55.

Code check: look-ahead ok, fills ok; 37 signals, 31 simulated fills on research data.

## TPR-01 Ichimoku: a close beyond the cloud, the cloud ahead of that colour, conversion over base and the lagging span beyond the cloud; stop past the cloud, 2R
Trade Pro - https://youtu.be/KE_SAzserLE (Complete Ichimoku Cloud Trading Strategy - Simply Explained) - batch 2 (YouTube search)

A complete Ichimoku rule set: for a long, price closes above the cloud, the cloud 26 periods ahead is green, the conversion line is above the baseline and the lagging span is above the cloud. The candle close at which the last of these comes true is the entry; the stop goes just below the cloud and the target is twice the risk. Mirror for shorts.

- [E] Close: For a long, price must close above the cloud. "for a long trade price must close above the cloud" (KE_SAzserLE 01:44)
- [E] Cloud ahead: The cloud 26 periods ahead must have the trade's colour. "the cloud must be read 26 periods in front of the current candle" (KE_SAzserLE 01:53)
- [E] Lines: The conversion line crossed the baseline the trade's way. "the conversion line has crossed below the baseline" (KE_SAzserLE 02:22)
- [E] Lagging span: The lagging span beyond the cloud too. "all the criteria is met except for the lagging span is not below the cloud" (KE_SAzserLE 03:09)
- [E] Stop and target: The stop just beyond the cloud, the target twice the risk. "what you can do is set your stop loss just above the cloud and target two times your risk" (KE_SAzserLE 03:52)
- [E] Entry: The close at which all criteria are met is the entry. "so this was the candle closed that did it so this would be our entry for a long position" (KE_SAzserLE 05:36)
- [A] Timeframe: 15-minute bars (no timeframe given); Ichimoku (9, 26, 52, 26); the lagging span compared with the cloud plotted 26 candles back; entry at the next open; the stop one tick beyond the cloud's far edge at the signal; up to two trades a day, 02:00-15:00 New York; flat at 16:55.

Code check: look-ahead ok, fills ok; 238 signals, 149 simulated fills on research data.

## TED-01 EMA 8 / 9 crossing the 21 / 22 (15 minutes) with RSI beyond 60 (40) on the 200 EMA's side; stop at the Bollinger (21, 1) band, 1:6, out early on the 8 / 21 cross back
Trading Edge (PhonePe) - https://youtu.be/EZ-r2zJnAqQ (The Only Moving Average Pullback Strategy You’ll Ever Need! (9 EMA + 21 EMA)) - batch 2 (YouTube search)

A moving-average pullback system in Hindi, tested on NIFTY's 15-minute chart: when the EMAs 8 and 9 both align above the 21 and 22 it is a buy signal - with the RSI above 60 and price above the 200 EMA. The hard stop is the lower band of a Bollinger (21, 1); the target is 1:6; if the 8 EMA crosses back below the 21 first, the trade is closed. Mirror for sells (RSI below 40).

- [E] EMAs: Blue EMAs 8 and 9, orange 21 and 22. "bloo kalar ke jo evarej hai vo et aur naain hai. orenj kalar ke jo evarej aapako dikh rahe hain vo 21 aur 22 hai" (EZ-r2zJnAqQ 02:41)
- [E] Bollinger: Bollinger length 21. "mainne setings men jaakar isakee lenth ko 21 kar dee hai" (EZ-r2zJnAqQ 03:40)
- [E] Bollinger: Multiplier 1. "mainne isakaa malteeplikeshan van kar diyaa hai" (EZ-r2zJnAqQ 03:46)
- [E] RSI: RSI levels moved to 60 and 40. "mainne unako chenj karake besikalee 60 aur 40 kar diyaa hai" (EZ-r2zJnAqQ 04:27)
- [E] Signal: EMAs 8 and 9 both align above 21 and 22: the buy signal. "et aur naain jo hai vo donon alaain ho jaate hain 21 aur 22 eeemae ke oopar men. to hamaare lie besikalee baay signal hogaa" (EZ-r2zJnAqQ 04:45)
- [E] RSI: The RSI above 60 at the signal. "hamaaree aaraesaaaee bhee jo hai vo 60 ke oopar honee chaahie" (EZ-r2zJnAqQ 04:50)
- [E] Trend: Price above the 200 EMA at the signal. "hamaaraa jo praais hai vo 200 eksaponenshiyal mooving evarej ke oopar honaa chaahie" (EZ-r2zJnAqQ 05:02)
- [E] Stop: The lower 1-standard-deviation band is the hard stop. "neeche van staindard devieshan hai naa vo meraa haard stop los ho jaaegaa" (EZ-r2zJnAqQ 06:53)
- [E] Target: The target is 1:6. "aur taaraget jo hai vo main rakhoongaa 1:6" (EZ-r2zJnAqQ 07:19)
- [E] Trailing exit: If the 8 EMA crosses below the 21, exit. "meraa et kaa jo eeemae hai, vo agar mere 21 ke neeche kros kar jaaegaa, to main vahaan pe egjit kar doongaa" (EZ-r2zJnAqQ 08:07)
- [E] Timeframe: Tested on the 15-minute chart. "main isako spesiphikalee 15 minats ke chaart men test karane vaalaa hoon" (EZ-r2zJnAqQ 02:02)
- [A] Entry: RSI(14); the signal: the first close where both fast EMAs are above both slow ones (below for sells); entry at the next open; the stop one tick beyond the band at the signal; out at the next open after the 8 / 21 cross back; up to two trades a day, 02:00-15:00 New York; flat at 16:55.

Code check: look-ahead ok, fills ok; 35 signals, 35 simulated fills on research data.

## SKM-01 Double Bollinger breakout (1 minute): in the two hours after the Asian, European or US open a close beyond both Bollinger (20, 2) and (4, 4 on the open); stop at the candle's end, 1:2, break-even at 1:1
Straight Kim - https://youtu.be/BqnCy9krk2k (The 1 Minute Scalping Strategy That Made Me $660,000 (Step by Step)) - batch 2 (YouTube search)

Two Bollinger Bands on 1 minute - (20, 2) on the close and (4, 4) on the open, the 'double B'. Only in the first two hours after the Asian, European or US session opens: when a candle closes beyond both upper (lower) bands at once, enter on the next candle; the stop is the breakout candle's low (high), the target 1:2, and at 1:1 the stop goes to break-even. After a stop-out, a new breakout either way is taken again.

- [E] Bands: Two Bollinger Bands are enough. "Two Bollinger Bands are enough" (BqnCy9krk2k 01:39)
- [E] Second band: The second band: length 4, deviation 4, on the open. "Length four, standard deviation four, source open, color red" (BqnCy9krk2k 02:06)
- [E] Window: Only the first two hours after a session opens. "I only trade within the first two hours after Asian, European, or US session opens" (BqnCy9krk2k 04:56)
- [E] Entry: A candle closing beyond both bands at once: enter on the next candle. "When a candle appears both the upper or both the lower double BB bands at once and close outside the band, you enter right on the next candle" (BqnCy9krk2k 05:52)
- [E] Re-entry: After a stop-out, the next breakout is taken again. "The second case is the catching it at the moment price re-breaks out after case one stopped you out" (BqnCy9krk2k 06:00)
- [E] Stop and target: The stop at the breakout candle's low ('row'), the target 1:2. "The stop loss is the row of the breakout candle, and the target is 1:2" (BqnCy9krk2k 08:00)
- [E] Break-even: At 1:1 the stop goes to break-even. "The moment it reaches 1:1, we move the stop up the break even" (BqnCy9krk2k 08:23)
- [A] Settings: The first band (20, 2) on the close (its settings are cut off in the captions); session opens: Asia 19:00, Europe 03:00 and US 09:30 New York, two hours each; 'at once': the previous candle had not closed beyond both; entry at the next open; the stop one tick beyond; re-entries by the same rule with no daily cap; flat at 16:55.

Code check: look-ahead ok, fills ok; 1144 signals, 962 simulated fills on research data.

## Not coded

- VAS-04 SMA 9 crossing above an EMA 30 with a close above both, stop at the nearest support (VasilyTrader): duplicate - the same creator's moving-average cross on gold is already on the desk as VS-02 (SMA 9 over EMA 20, 4 hours); only the lengths and the stop differ
- VAS-05 Bullish price-action patterns (flag, double bottom, cup and handle, falling wedge) bought on the neckline break (VasilyTrader): concept - the patterns are recognised by eye; the video defines none of them as a rule
- VAS-06 Consolidation: trade from the range's edges on an hourly signal, or its breakout after high-impact news (VasilyTrader): duplicate - the breakout leg is VAS-01's range break and retest; the in-range leg waits for an unspecified 'bullish signal'
- TDL-01 Volume-cluster trend setup: a limit at the heavy-volume cluster a trend move started from, on the pullback (Trader Dale): incomplete - the entry is clear but no stop or target is given (he says he will not teach the stop and target in this video)
- TDL-02 Daily ABCD pattern (C above 50% of AB, D = C minus AB) combined with a volume cluster (Trader Dale): incomplete - no stop or target is given; a long-term daily swing method
- TWP-02 Support zone tapped, a 5-minute trend-line break, entry on the retest or an engulfing candle, half at the 0.5 extension (Trade with Pat): duplicate - his support-zone and trend-line-break gold strategy is already on the desk as TP-02
- TWP-03 9:30 New York 15-minute ORB, a 5-minute close for the day's side, a discretionary pullback entry (Trade with Pat): duplicate - his New York 15-minute ORB is already on the desk as TP-04 / TP-05
- TWP-04 M&M range: the 5-minute macro range plus the 9:30 micro-range break, target the macro range's far edge (Trade with Pat): duplicate - the micro range is TP-04's ORB; the macro range is drawn by eye
- TWP-05 DXY negative correlation (correlation coefficient near -1) as a filter for gold entries (Trade with Pat): blocked - needs US dollar index minutes, which the desk does not record
- TNK-02 How to trade gold like a pro (TraderNick): concept - general advice; no entry or exit rule is stated
- TNK-03 How to trade XAU/USD: best gold trading strategy (TraderNick): blocked - the video has no captions; reading it needs an audio transcription, which needs the owner's OK
- TOR-01 Trend-line break with three or more touches, held until the new trend line breaks (Tori Trades): incomplete - no timeframe is given (her example runs for weeks) and the exit line is drawn by eye as the move develops
- TOR-02 Top-down trend-line drawing from the monthly chart to the 15-minute chart (Tori Trades): concept - a way to draw lines; no entry, stop or exit rule
- DOY-02 4-hour zones with 15-minute / 5-minute structure breaks, targeting the next zone (Doyle Exchange): concept - the zones are drawn by eye; the structure-break entry is DOY-01's
- TNU-05 30-pip zones from areas of big 4-hour moves, layered entries, stop 20 pips beyond, target the next zone (Trading Nut (Umar Punjabi)): incomplete - the zone is chosen by eye ('areas where there's been big moves') and the direction at a zone is not given
- TNU-06 Malaysian SnR: enter on a trend line that matches the bias (Trading Nut): concept - no rule says which trend line, where the stop goes or where to exit
- SBT-02 ACB daily signal: a market closing in breakout, then 'pump, coil and dump' at the session windows (Stacey Burke Trading): concept - a framework for picking markets and days; no entry, stop or target rule
- ARA-02 Full SMC model: a 4-hour point of interest, a liquidity purge, a break with an imbalance, entry at the order block (Ara Kerbabian): duplicate - an older version of the same model; the newer 71% version is coded
- SFX-01 BC30: a 30-minute close out of a consolidation, in on the next candle (Simply Forex (guest Jordan)): incomplete - no stop or target is given in the interview
- WAQ-01 Market-structure phases: decisional and extreme supply, inducement, liquidity runs (Waqar Asim): concept - a reading framework; entries, stops and targets are discretionary
- BIK-01 Gold short from buyers trapped near VWAP, confirmed by absorption (BikoTrading): blocked - needs order-flow absorption, which the desk does not record; the VWAP plan repeats BO-01
- PFT-01 80/20 levels on the Nasdaq combined with structure setups (10-minute chart) (PropFirmTrader (guest)): incomplete - the structure setups are not given and the levels belong to the Nasdaq's price ladder
- TTR-01 ICT Silver Bullet: the 9:00 hour's range, a raid between 10:00 and 11:00 New York, the gap entry (TTrades): duplicate - the Silver Bullet already trades on the desk (CP-28 on gold, YT-04)
- ICT-01 OTE pattern drill on gold in the New York session (The Inner Circle Trader): concept - a chart drill; no rule is stated
- SMR-01 A higher-timeframe sweep, break and order block, then a lower-timeframe inverse fair value gap entry (Smart Risk): duplicate - the same sweep, break and retracement model as ARA-01
- PHO-01 Liquidity concepts: strong highs and lows, inducement (Photon Trading): concept - a framework; no complete entry and exit rule
- PHO-02 Institutional supply and demand zones refined to pivots, a fixed 3R target (Photon Trading): concept - the zones are chosen and refined by eye
- KOR-01 Value-area setups that target the other side of value (Korbs (Aaron Korbs)): duplicate - the value-area edge entry and far-side target are PAV-01's
- CRO-01 Supply and demand zones with a trend-line break and a stop above the structure high (Carmine Rosato): concept - the zones and lines are drawn by eye; no target rule
- VAN-01 Price action on gold with pivot-point target zones (Vantage Markets): concept - a webinar; no complete rule
- PEP-01 How to day trade commodities (Pepperstone): concept - a general webinar; no rule
- EIG-01 Gold's 5%, 10% and 38% patterns (Eightcap Global): concept - market commentary; no entry rule
- SIS-01 Range calculation: the previous day's range projected from the open in 25% steps; first target the open (The Sisodiya Trades): incomplete - the levels are mechanical, but which level is traded and in which direction comes from his 'pending movement' and stop-hunting reading, not a rule
- RAJ-01 Gold entries on candle breaks with session context (Hindi); impulse entries (Raja Banks): concept - entries and stops are chosen on the chart; no target rule
- FXS-02 15-minute supply and demand entries on gold (Forex Salary): concept - the zones are drawn by eye
- VIN-01 A close outside the Bollinger Bands, faded (Verified Investing): incomplete - the stop and target come from 'previous data' per asset; the examples are daily stock charts
- MEN-01 The 3-box smart-money strategy (mentfx): concept - a framework; no complete rule
- CSP-01 1-minute FVG through the 9:30 five-minute candle, a retest into the gap and an engulfing candle, 3R (Casper Trading (Jesse Rogers)): duplicate - the same rules already trade on gold as JR-05 (9:30-9:35 range, 1-minute FVG pullback and engulfing, 3R)
- CSP-02 5-minute FVG through the 9:30-9:45 candle, a limit at the gap, stop under its first candle, 2R (Casper Trading (Jesse Rogers)): duplicate - the same rules already trade on gold as JR-01 (the First Candle Rule)
- TMA-02 The 15-minute opening range and its fix (The Moving Average): duplicate - the New York 15-minute opening range trades on gold as TP-04
- RGH-01 The opening range breakout and how to fix it (Raghee Horner): incomplete - no stop is given
- TLB-02 A Heikin Ashi strategy (TradingLab): incomplete - no stop or target is given
- MST-01 London and New York session strategy (MS Trading): duplicate - the Asian-range sweep at the London open trades on gold as PT-03
- JDB-01 A 1-minute opening scalp (Jdub Trades): duplicate - the New York opening-range scalp trades on gold as TP-04
- TDN-03 Three EMA strategies (Trader DNA): concept - an overview of EMA uses with no complete rule set
- TPM-01 Four MACD strategies (Trade Prime): incomplete - no target is given
- SDT-01 Gautam Jha's gold strategy, backtested (Trading With Sidhant): duplicate - the same gold method trades on the desk as BO-02
- KRF-01 The easiest scalping strategy (Kristina Forex): concept - a general approach with no fixed stop or target
- KTT-01 Gold RSI + MACD + EMA (Katie Tutorials): incomplete - no stop or target is given
- RSP-01 Gold 5-minute scalp: EMA 50 side, RSI (8) back across 50, a MACD (8, 17, 5) cross, a swing stop (RSI Pro): blocked - ambiguous target: the next resistance area or a fixed 1:1.5 or 1:2, with no default in the examples
- LKS-01 The 5-rule SMC strategy (Lewis Kelly): duplicate - the Asian-high sweep, the 1-minute shift and the 5-minute FVG / order-block entry are MH-03's model on gold; his entry zone is picked among an order block, an FVG or an inverse FVG
- TWV-01 A SuperTrend strategy (Trading With Vivek): incomplete - no stop or target is given
- ILS-01 Trading with the Asian session range (Iliya Sivkov): concept - a framework: the entries come from areas of value (supply and demand, trend lines) drawn by eye
- NJT-01 Double-confirmation EMA strategy (Hindi) (Neeraj Joshi Talks): incomplete - no target is given
- DHN-02 Dual Supertrend alignment scalping (Hindi) (Dhan): blocked - its exits are 10% of an Indian index option's premium, with no rule for the underlying
- MSC-01 EMA 9 / 21 + VWAP on gold, 1 vs 5 minutes (Modern Scalping): incomplete - 'our predefined risk and target' is never given
- TWF-01 Fibonacci + session strategy for XAUUSD (Hindi) (Trading World Fx): blocked - the Fibonacci levels are shown only on screen and no stop is given
- HPT-01 EMA 8 / 20 / 50 'structure flow' on gold (The High Probability Trading): blocked - ambiguous: the confirmation can be any of four candle patterns, three exit styles are offered and no timeframe is given
- BGH-01 The market-shift entry model (Brad Goh (The Trading Geek)): concept - the 15-minute zones are drawn by eye and setups are graded A+ / B / C by judgement
- SKM-02 Two Bollinger Bands for reversals and breakouts (Straight Kim): concept - whether a band touch is a reversal or a breakout is read from support and resistance zones by eye
- VBV-01 The inside bar strategy (Vibhor Varshney): incomplete - the entry is given (a close beyond the mother candle in its colour) but no stop or target
- DTR-03 Stochastic pullback with the 200 EMA, a swing stop, 2R (Data Trader): duplicate - the same 200 EMA side and Stochastic turn out of oversold with a 2R target as UKS-01 (batch 1); only the stop differs
- TFM-01 9 and 50 EMA scalping (Hindi) (The Trading Femme): blocked - the target is the next demand or supply zone, drawn by eye
- DHN-03 Gold intraday momentum with Ichimoku and CCI (Hindi) (Commodities by Dhan): incomplete - no stop is given; profits are booked in parts at discretion
- DTR-05 ATR breakout timing (Data Trader): concept - the low-ATR level is read by eye and the entry is left to another indicator
- TSM-02 ADX / DMI with OBV (The Secret Mindset): incomplete - no stop is given
- HTT-01 The 9 EMA intraday strategy (HowToTrade): blocked - ambiguous exits: a fixed 1:1 or 1:3, or a close back across the EMA, with no default
- HTT-02 The 9-20 EMA crossover (HowToTrade): blocked - 'the exit rules are up to the trader'
- ETT-01 Keltner Channel reversal (Hindi / Urdu) (Easy Trading Tips): incomplete - no stop is given (the target is 1:2, or 1:1.5)
- SCF-02 5-minute first candle scalping (Scarface Trades): duplicate - the same 9:30 box, 1-minute close and retest as SCF-01; its retest candle patterns are used there
- FST-02 The Stochastic strategy (ForexSignals TV): incomplete - several uses of the Stochastic; no stop or target
- AOK-01 Keltner Channels + RSI reversal (Hindi) (Angel One): incomplete - no target, and the stop is not placed
- TNT-01 Keltner + Stochastic combination (TonnyTrades): incomplete - no stop or target
- MSC-02 1-minute EMA 9 / 21 with two CCIs (Modern Scalping): incomplete - no stop or target
- BMF-01 Gold 1-hour 200 EMA and retest entry (Hindi) (Bullish Master FX): blocked - the sideways range and the target (the next resistance) are read by eye
- TTG-01 The 5 EMA strategy, modified (Hindi) (The Trading Guy): incomplete - the stop is not given and two targets are offered (the far Bollinger band or 1:2)
- RBK-01 Donchian Channel scalping robot (René Balke - Fx Bot Trading): blocked - an expert advisor whose take-profit, stop and trailing values are optimisation inputs in points on another pair
- JFX-01 Backtesting gold with an SMC day-trading strategy (JeaFx): concept - trade-by-trade commentary; zones, targets and stops are chosen by judgement
- AFM-01 Three scalping strategies (an EMA 25 / 50 / 100 trend zone, structure zones, a trend-line trap) (Asia Forex Mentor): duplicate - the first (an EMA stack pullback, stop under the 50, 1.5R) is TLB-01's rules with 25 / 50 / 100 EMAs and two stop choices; the other two draw their zones by eye
- EXT-01 CCI + EMA 20 / 50 (exTRADING): blocked - ambiguous: two stops (a few pips past the entry candle, or the previous swing) and two targets (at least 2R, or the previous swing)
- JIK-01 1-hour Chikou span breakout with a 5-minute entry (Japanese Ichimoku Trader Kei): concept - the 5-minute entry is read from candle patterns by judgement; no fixed stop or target
- QTC-01 Dual CCI (110 / 5) with an ATR stop (Quant Tactics): blocked - the ATR stop's period and multiplier are optimised values shown only on screen (tested on a crypto pair)

## Channels without a picked video

- 7 Axia Futures: the remaining gold uploads are footprint and order-flow trades (AF-03 and AF-04 were coded in the 21-40 study)
- 10 The Moving Average: its gold strategies were coded in the 21-40 study (MA-02, MA-03, MA-04); no new gold method title
- 11 Trading Orbit: its gold strategy was coded in the 21-40 study (TO-01); the rest are platform guides
- 16 HANNAH FOREX: her gold model was coded in the 21-40 study (HF-01); no new gold title
- 21 ForexAnalytix: daily commentary and week previews; no strategy video
- 24 Delta Exchange: platform tutorials (its gold upload is a gold-token options guide); 50 of its videos were covered earlier
- 25 Sahasra - A Trading Community: Telugu options content; its Delta gold tutorial was read in the gold channels 21-40 study
- 27 Karen Foo: no gold method title
- 28 Fractal Flow: no gold title; general courses
- 31 Rayner Teo: no gold title; general courses (5 videos covered earlier)
- 33 Wysetrade: no gold title; chart-pattern courses
- 34 Urban Forex: no gold title; general courses
- 36 Jason Graystone: process and mindset videos; no strategy title
- 37 Adam Khoo: its gold upload is a market analysis
- 38 No Nonsense Forex: a daily forex indicator system (swing); covered earlier
- 42 Tradeciety: no uncovered gold method (10 videos covered earlier)
- 44 Trading Rush: no uncovered gold method (RU-10 was coded in the 21-40 study)
- 45 Trade Pro: gold uploads are market analyses (TQ-05 was coded in the 21-40 study)
- 46 Bookmap: order-book heatmap tools: data the desk does not record
- 47 ATAS English: footprint tools: data the desk does not record
- 48 Jigsaw Trading: depth-of-market tools: data the desk does not record
- 49 Orderflows: footprint and delta tools: data the desk does not record
- 50 Optimus Futures: platform and order-flow education
- 51 NinjaTrader: platform education
- 52 Quantower: platform tools (DOM, TPO)
- 55 FuturesTrader71: 2,478 of its 2,539 uploads are live streams; no strategy video
- 56 FXStreet: the broker and exchange channels (FXStreet, CME Group, IG, CMC Markets, OANDA, FOREX.com Middle East, Saxo, Swissquote, Dukascopy TV, Admirals, XM, FXTM, HFM, Exness, FP Markets, IC Markets, Tickmill, TradeStation, AMP Futures, StoneX, FXCM): their gold uploads are market commentary, explainers and platform guides
- 57 CME Group: the broker and exchange channels (FXStreet, CME Group, IG, CMC Markets, OANDA, FOREX.com Middle East, Saxo, Swissquote, Dukascopy TV, Admirals, XM, FXTM, HFM, Exness, FP Markets, IC Markets, Tickmill, TradeStation, AMP Futures, StoneX, FXCM): their gold uploads are market commentary, explainers and platform guides
- 58 IG: the broker and exchange channels (FXStreet, CME Group, IG, CMC Markets, OANDA, FOREX.com Middle East, Saxo, Swissquote, Dukascopy TV, Admirals, XM, FXTM, HFM, Exness, FP Markets, IC Markets, Tickmill, TradeStation, AMP Futures, StoneX, FXCM): their gold uploads are market commentary, explainers and platform guides
- 59 CMC Markets: the broker and exchange channels (FXStreet, CME Group, IG, CMC Markets, OANDA, FOREX.com Middle East, Saxo, Swissquote, Dukascopy TV, Admirals, XM, FXTM, HFM, Exness, FP Markets, IC Markets, Tickmill, TradeStation, AMP Futures, StoneX, FXCM): their gold uploads are market commentary, explainers and platform guides
- 60 OANDA: the broker and exchange channels (FXStreet, CME Group, IG, CMC Markets, OANDA, FOREX.com Middle East, Saxo, Swissquote, Dukascopy TV, Admirals, XM, FXTM, HFM, Exness, FP Markets, IC Markets, Tickmill, TradeStation, AMP Futures, StoneX, FXCM): their gold uploads are market commentary, explainers and platform guides
- 61 FOREX.com Middle East: the broker and exchange channels (FXStreet, CME Group, IG, CMC Markets, OANDA, FOREX.com Middle East, Saxo, Swissquote, Dukascopy TV, Admirals, XM, FXTM, HFM, Exness, FP Markets, IC Markets, Tickmill, TradeStation, AMP Futures, StoneX, FXCM): their gold uploads are market commentary, explainers and platform guides
- 62 Saxo: the broker and exchange channels (FXStreet, CME Group, IG, CMC Markets, OANDA, FOREX.com Middle East, Saxo, Swissquote, Dukascopy TV, Admirals, XM, FXTM, HFM, Exness, FP Markets, IC Markets, Tickmill, TradeStation, AMP Futures, StoneX, FXCM): their gold uploads are market commentary, explainers and platform guides
- 63 Swissquote: the broker and exchange channels (FXStreet, CME Group, IG, CMC Markets, OANDA, FOREX.com Middle East, Saxo, Swissquote, Dukascopy TV, Admirals, XM, FXTM, HFM, Exness, FP Markets, IC Markets, Tickmill, TradeStation, AMP Futures, StoneX, FXCM): their gold uploads are market commentary, explainers and platform guides
- 64 Dukascopy TV: the broker and exchange channels (FXStreet, CME Group, IG, CMC Markets, OANDA, FOREX.com Middle East, Saxo, Swissquote, Dukascopy TV, Admirals, XM, FXTM, HFM, Exness, FP Markets, IC Markets, Tickmill, TradeStation, AMP Futures, StoneX, FXCM): their gold uploads are market commentary, explainers and platform guides
- 65 Admirals: the broker and exchange channels (FXStreet, CME Group, IG, CMC Markets, OANDA, FOREX.com Middle East, Saxo, Swissquote, Dukascopy TV, Admirals, XM, FXTM, HFM, Exness, FP Markets, IC Markets, Tickmill, TradeStation, AMP Futures, StoneX, FXCM): their gold uploads are market commentary, explainers and platform guides
- 66 XM: the broker and exchange channels (FXStreet, CME Group, IG, CMC Markets, OANDA, FOREX.com Middle East, Saxo, Swissquote, Dukascopy TV, Admirals, XM, FXTM, HFM, Exness, FP Markets, IC Markets, Tickmill, TradeStation, AMP Futures, StoneX, FXCM): their gold uploads are market commentary, explainers and platform guides
- 67 FXTM: the broker and exchange channels (FXStreet, CME Group, IG, CMC Markets, OANDA, FOREX.com Middle East, Saxo, Swissquote, Dukascopy TV, Admirals, XM, FXTM, HFM, Exness, FP Markets, IC Markets, Tickmill, TradeStation, AMP Futures, StoneX, FXCM): their gold uploads are market commentary, explainers and platform guides
- 68 HFM: the broker and exchange channels (FXStreet, CME Group, IG, CMC Markets, OANDA, FOREX.com Middle East, Saxo, Swissquote, Dukascopy TV, Admirals, XM, FXTM, HFM, Exness, FP Markets, IC Markets, Tickmill, TradeStation, AMP Futures, StoneX, FXCM): their gold uploads are market commentary, explainers and platform guides
- 69 Exness: the broker and exchange channels (FXStreet, CME Group, IG, CMC Markets, OANDA, FOREX.com Middle East, Saxo, Swissquote, Dukascopy TV, Admirals, XM, FXTM, HFM, Exness, FP Markets, IC Markets, Tickmill, TradeStation, AMP Futures, StoneX, FXCM): their gold uploads are market commentary, explainers and platform guides
- 71 FP Markets: the broker and exchange channels (FXStreet, CME Group, IG, CMC Markets, OANDA, FOREX.com Middle East, Saxo, Swissquote, Dukascopy TV, Admirals, XM, FXTM, HFM, Exness, FP Markets, IC Markets, Tickmill, TradeStation, AMP Futures, StoneX, FXCM): their gold uploads are market commentary, explainers and platform guides
- 72 IC Markets: the broker and exchange channels (FXStreet, CME Group, IG, CMC Markets, OANDA, FOREX.com Middle East, Saxo, Swissquote, Dukascopy TV, Admirals, XM, FXTM, HFM, Exness, FP Markets, IC Markets, Tickmill, TradeStation, AMP Futures, StoneX, FXCM): their gold uploads are market commentary, explainers and platform guides
- 74 Axi: Axi and The Gold Advisor: no channel could be identified by search or handle
- 75 Tickmill: the broker and exchange channels (FXStreet, CME Group, IG, CMC Markets, OANDA, FOREX.com Middle East, Saxo, Swissquote, Dukascopy TV, Admirals, XM, FXTM, HFM, Exness, FP Markets, IC Markets, Tickmill, TradeStation, AMP Futures, StoneX, FXCM): their gold uploads are market commentary, explainers and platform guides
- 77 TradeStation: the broker and exchange channels (FXStreet, CME Group, IG, CMC Markets, OANDA, FOREX.com Middle East, Saxo, Swissquote, Dukascopy TV, Admirals, XM, FXTM, HFM, Exness, FP Markets, IC Markets, Tickmill, TradeStation, AMP Futures, StoneX, FXCM): their gold uploads are market commentary, explainers and platform guides
- 78 AMP Futures: the broker and exchange channels (FXStreet, CME Group, IG, CMC Markets, OANDA, FOREX.com Middle East, Saxo, Swissquote, Dukascopy TV, Admirals, XM, FXTM, HFM, Exness, FP Markets, IC Markets, Tickmill, TradeStation, AMP Futures, StoneX, FXCM): their gold uploads are market commentary, explainers and platform guides
- 79 StoneX: the broker and exchange channels (FXStreet, CME Group, IG, CMC Markets, OANDA, FOREX.com Middle East, Saxo, Swissquote, Dukascopy TV, Admirals, XM, FXTM, HFM, Exness, FP Markets, IC Markets, Tickmill, TradeStation, AMP Futures, StoneX, FXCM): their gold uploads are market commentary, explainers and platform guides
- 80 FXCM: the broker and exchange channels (FXStreet, CME Group, IG, CMC Markets, OANDA, FOREX.com Middle East, Saxo, Swissquote, Dukascopy TV, Admirals, XM, FXTM, HFM, Exness, FP Markets, IC Markets, Tickmill, TradeStation, AMP Futures, StoneX, FXCM): their gold uploads are market commentary, explainers and platform guides
- 81 Kitco NEWS: the gold-market context channels (81-100): interviews, outlooks and bullion news - the list itself says not to turn them into entry signals
- 82 World Gold Council: the gold-market context channels (81-100): interviews, outlooks and bullion news - the list itself says not to turn them into entry signals
- 83 GoldSilver: the gold-market context channels (81-100): interviews, outlooks and bullion news - the list itself says not to turn them into entry signals
- 84 BullionVault: the gold-market context channels (81-100): interviews, outlooks and bullion news - the list itself says not to turn them into entry signals
- 85 BullionStar: the gold-market context channels (81-100): interviews, outlooks and bullion news - the list itself says not to turn them into entry signals
- 86 GoldCore TV: the gold-market context channels (81-100): interviews, outlooks and bullion news - the list itself says not to turn them into entry signals
- 87 SchiffGold: the gold-market context channels (81-100): interviews, outlooks and bullion news - the list itself says not to turn them into entry signals
- 88 ITM Trading: the gold-market context channels (81-100): interviews, outlooks and bullion news - the list itself says not to turn them into entry signals
- 89 The Gold Advisor: Axi and The Gold Advisor: no channel could be identified by search or handle
- 90 Mining Stock Education: the gold-market context channels (81-100): interviews, outlooks and bullion news - the list itself says not to turn them into entry signals
- 91 Palisades Gold Radio: the gold-market context channels (81-100): interviews, outlooks and bullion news - the list itself says not to turn them into entry signals
- 92 David Lin: the gold-market context channels (81-100): interviews, outlooks and bullion news - the list itself says not to turn them into entry signals
- 93 Investing News Network: the gold-market context channels (81-100): interviews, outlooks and bullion news - the list itself says not to turn them into entry signals
- 94 CPM Group: the gold-market context channels (81-100): interviews, outlooks and bullion news - the list itself says not to turn them into entry signals
- 95 Kinesis Money: the gold-market context channels (81-100): interviews, outlooks and bullion news - the list itself says not to turn them into entry signals
- 96 SD Bullion: the gold-market context channels (81-100): interviews, outlooks and bullion news - the list itself says not to turn them into entry signals
- 97 Money Metals: the gold-market context channels (81-100): interviews, outlooks and bullion news - the list itself says not to turn them into entry signals
- 98 Arcadia Economics: the gold-market context channels (81-100): interviews, outlooks and bullion news - the list itself says not to turn them into entry signals
- 99 Soar Financially: the gold-market context channels (81-100): interviews, outlooks and bullion news - the list itself says not to turn them into entry signals
- 100 Wall Street Silver: the gold-market context channels (81-100): interviews, outlooks and bullion news - the list itself says not to turn them into entry signals
