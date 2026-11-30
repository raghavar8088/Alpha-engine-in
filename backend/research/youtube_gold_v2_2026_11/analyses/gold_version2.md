# Gold Version 2 (2026-11-29)

100 channels listed (98 found on YouTube), 65 videos picked from 32 channels, 64 read from their captions. 18 strategies coded (version v1, Rs 10 lakh each on Delta XAUTUSD from 2026-11-30T22:00:00Z), 37 methods not coded (8 incomplete, 9 repeats, 17 concepts, 3 need data the desk lacks). None was backtested.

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
