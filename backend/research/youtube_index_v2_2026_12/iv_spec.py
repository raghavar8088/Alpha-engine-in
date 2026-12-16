"""Index option buying, Version 2 (1 Dec 2026), as data: the owner's 100-channel list for Indian index option buying
(NIFTY 50, Bank Nifty and Sensex; "list I"), every video read, every method found with its rules (E = stated in the
video, I = inferred from the speaker's words, A = our assumption so the rule can run), the quote and video time of each
stated rule, and what was not coded and why. iv_quotes.py checks every quote against the saved transcripts and finds
the caption where it starts; iv_export.py turns this file into the app's data. Quotes are the captions as saved
(auto-captions keep their mistakes; Hindi is in Latin letters, as the Trading Video Lab shows it). Untrusted source text.

A time is (video id, "HH:MM:SS"): about where the quoted words are spoken; the checker stamps the exact caption.
"""

from __future__ import annotations

BUILT = "2026-12-01"
PAPER_START = None          # set by the desk deploy (settings.YCI2_START_T); the export reads it from the desk settings


def R(kind, label, tag, text, quote="", times=()):
    return {"kind": kind, "label": label, "tag": tag, "text": text, "quote": quote, "times": list(times)}


VIDEOS: list = []           # (video id, channel key, what it gave)
STRATEGIES: list = []
NOT_CODED: list = []        # (id, name, channel, [videos], status: incomplete | duplicate | concept | blocked, reason, duplicate of)
SKIPPED: dict = {}          # channel key -> why no video of it was picked (titles screened only)

DDN, FYQ, SBH, MKV, ALG, RSN, LWM = "NzqslNnAGiw", "BHzVEWYMXwM", "lXgMLiG3TuI", "v5hoPMN2RP0", "wJ3LWyvnBwU", "Qs5f4qGGVt0", "LwcSxhBwhNs"

# ── the coded strategies on the recorded NIFTY option chain ─────────────────────────────────────────────────────────────
STRATEGIES += [
    {"id": "DDN-01", "channel": "Upsurge Club (DD Nifty)", "video": DDN, "cites": [FYQ], "status": "coded", "market": "NIFTY options",
     "name": "Four indicators on the option's own 5-minute chart: above the Supertrend (10, 3), RSI (14) over 70, above R1 and the upper Bollinger Band (20, 2); the Supertrend is the stop and the trail",
     "timeframes": ["5m"],
     "summary": "DD Nifty's base for every long option trade: the Supertrend gives the trend, RSI above 70 the momentum, the pivot R1 a resistance already broken and a close outside the upper Bollinger Band the 'super candle'. When all four agree the call is bought; the Supertrend is the first stop and trails the trade, and a close back under it ends the trade. He buys the call priced near 1% of NIFTY rather than the ATM one, and keeps the put side for his paid course, so only calls are coded.",
     "rules": [
         R("setup", "Trend", "E", "The Supertrend with its default settings 10 and 3 defines the trend: candles above it are an uptrend.", "the super trend indicator is added with the default settings of 10", [(DDN, "00:09:01")]),
         R("entry", "Momentum", "E", "He buys calls whenever RSI is above 70 (trading with the momentum, not against an 'overbought' reading).", "whenever the RSI is above 70", [(DDN, "00:11:52")]),
         R("entry", "Pivot", "E", "Every trade is taken above the pivot R1 (at least one resistance already broken).", "we take all of our trades above the level of R1", [(DDN, "00:14:53")]),
         R("entry", "Bollinger", "E", "The entry candle is a 'super candle' outside the default Bollinger Band; with all four conditions the entry condition is met.", "The enter condition is satisfied", [(DDN, "00:22:41")]),
         R("stop", "Stop", "E", "The initial stop loss is the Supertrend.", "Initial stop loss is also super trend", [(DDN, "00:24:05")]),
         R("exit", "Exit", "E", "When the Supertrend switches from green to red he exits; it also acts as the trailing stop.", "we're just going to exit the trade setup", [(DDN, "00:21:20")]),
         R("exit", "Trail", "E", "The Supertrend acts as a trailing stop loss.", "It will act as a trailing stop loss", [(DDN, "00:22:01")]),
         R("timeframe", "Timeframe", "E", "Shown on the 5-minute chart as an intraday setup (3 minutes works too).", "this is a totally an intraday trade setup", [(DDN, "00:24:48")]),
         R("strike", "Strike", "E", "He trades the option priced near 1% of the underlying (Rs 250 with NIFTY at 25,000), not the ATM.", "trading with a premium of 250", [(DDN, "00:32:39")]),
         R("strike", "Strike", "E", "The premium is 1% of the underlying.", "it's just a 1% of the underlying", [(DDN, "00:32:39")]),
         R("filter", "Puts", "I", "The put side is in his course, not in this video, so it is not coded.", "how to configure the strategy for the capturing the downside", [(DDN, "00:35:00")]),
         R("setup", "Contract", "A", "At 9:16 the current-expiry NIFTY call whose mid premium is nearest 1% of NIFTY's price; that contract is watched for the day."),
         R("setup", "Chart", "A", "The option's own 5-minute chart of recorded mid quotes (bid and ask), with the previous session's quotes for indicator history; R1 = the classic pivot of that contract's previous-session high, low and close."),
         R("entry", "Entry", "A", "A 5-minute close above the Supertrend (10, 3) line, above R1 and above the upper Bollinger Band (20, 2) with RSI (14) above 70 buys at the next recorded ask; candles from 9:20 to 15:00; at most three trades a day."),
         R("exit", "Exit", "A", "Out at the next recorded bid after a 5-minute close below the Supertrend line; a safety stop rests at half the entry premium; flat at 15:14 IST. Sized as if the risk were the distance to the Supertrend, never less than 10% of the premium."),
     ],
     "vague": [["super candle", [DDN, "00:15:00"], "described as a powerful candle, shown with the Bollinger Band", "a close above the upper band (20, 2)"]],
     "duplicateCheck": "close to QuantMan's QM-02 (ATM call, 3 minutes, Bollinger 15, CCI, the 9:16-9:30 high) and Upstox's UX-01 (index chart), but a different contract, timeframe and indicator set; the FYERS workshop (BHzVEWYMXwM) builds this same system on Bank Nifty and is listed as its second source, not a second account"},

    {"id": "SBH-01", "channel": "Siddharth Bhanushali", "video": SBH, "cites": [], "status": "coded", "market": "NIFTY options",
     "name": "22 SMA on the option's own chart: the second out-of-the-money call and put, a rising 22 SMA, ADX (8) back above 20, a red then a green candle held on the MA; buy above its high, stop below its low, 1:2",
     "timeframes": ["5m"],
     "summary": "Trades NIFTY's nearest weekly expiry on the option charts themselves (not the spot chart): both the second out-of-the-money call and put are kept on screen. A rising 22-period moving average gives the trend, ADX 8 crossing back above 20 its strength; a red candle then a green one that holds the moving average is bought above its high, with the stop below its low and a 1:2 (or 1:3) target. Re-entries are allowed, no pyramiding, three to five trades a day at most.",
     "rules": [
         R("market", "Market", "E", "The instrument is NIFTY (weekly expiry).", "niphtee ij gonaa bee d instrooment too tred", [(SBH, "00:01:32")]),
         R("strike", "Strike", "E", "Select the second out-of-the-money call and put.", "aapako sekand aaut oph d manee kol end put silekt karanaa hai", [(SBH, "00:02:54")]),
         R("strike", "Expiry", "E", "The nearest expiry.", "eksapaayaree veeee vil go vith niyar eksapaayaree", [(SBH, "00:03:37")]),
         R("timeframe", "Timeframe", "E", "5 minutes is recommended (2 or 3 also possible).", "jab opshans ham tred karate hain to 5 minat men rikamend karataa hoon", [(SBH, "00:04:18")]),
         R("setup", "Trend", "E", "A simple 22 moving average: a rising MA is needed to buy the call or the put.", "aapako kol yaa put baay karane ke lie ek raaijing mooving evarej chaahie", [(SBH, "00:07:22")]),
         R("setup", "Strength", "E", "ADX with length 8.", "edee ekas 8", [(SBH, "00:08:58")]),
         R("setup", "Strength", "E", "ADX must have been below 20 and then come above 20.", "kandeeshan yah hai ki e ek 20 ke neeche honaa chaahie end phir oopar aakar ke 20 ke oopar honaa chaahie", [(SBH, "00:09:39")]),
         R("entry", "Entry", "E", "Entry when price takes support on the 22 MA.", "hamen entree karanee hai jab praais saport le 22 mooving evarej pe", [(SBH, "00:11:04")]),
         R("entry", "Entry", "E", "A red candle, then a green candle supported on the 22 MA: buy above its high, stop below its low, target 1:2.", "baay abov d haaee stop los bilo d lo end 1:2", [(SBH, "00:11:46")]),
         R("setup", "Chart", "E", "The spot chart is not used: the option chain's second OTM contracts are charted.", "vo ham yooj hee naheen kar rahe", [(SBH, "00:12:28")]),
         R("management", "Re-entry", "E", "After a stop, a new setup with all conditions intact is a new trade.", "reeentree baraa sinpal hai agar aapakaa stop los ho jaataa hai", [(SBH, "00:27:07")]),
         R("management", "Pyramiding", "E", "No pyramiding for beginners.", "isamen ham piraamiding naheen", [(SBH, "00:27:07")]),
         R("risk", "Daily risk", "E", "Maximum loss a day 1-2% of the options portfolio (Rs 1,000-2,000 on Rs 1 lakh).", "poore din kaa jo maiksimam los hai vo 1000 se 2000 honaa", [(SBH, "00:27:49")]),
         R("risk", "Trades", "E", "Three to five trades a day at most.", "three treds too phaaiv tred", [(SBH, "00:29:53")]),
         R("setup", "Contracts", "A", "At 9:16 the call two strikes above the ATM strike and the put two strikes below it (NIFTY strikes are 50 apart); both are watched for the day."),
         R("setup", "Rising MA", "A", "Rising = the 22 SMA above its previous bar's value; strength = ADX (8) above 20 now and below 20 at some bar of the last hour."),
         R("entry", "Held", "A", "Held on the MA = the green candle's low within 1% of the 22 SMA (or below it) and its close above it; a buy stop 5 paise above its high, valid for the next candle only; candles from 9:20 to 15:00; at most three trades a day (his limit is three to five)."),
         R("exit", "Exit", "A", "Stop 5 paise below the green candle's low, target 2R (his 1:2; 1:3 is left out), flat at 15:14 IST; sized as if the risk were at least 10% of the premium."),
     ],
     "vague": [["takes support on the 22 MA", [SBH, "00:11:04"], "judged on the chart", "the candle's low within 1% of the MA and its close above it"]],
     "duplicateCheck": "no 22 SMA / ADX 8 option-chart strategy trades on the desk"},

    {"id": "MKV-01", "channel": "Malkansview (Vishal Malkan)", "video": MKV, "cites": [], "status": "coded", "market": "NIFTY options",
     "name": "RSI 60 alert candle on the option's own 15-minute chart: the candle on which RSI (14) breaks above 60; buy above it, stop below it, trail under each candle's low",
     "timeframes": ["15m"],
     "summary": "Vishal Malkan's 'expiry special level 1': the option's 15-minute chart with RSI below it. When RSI breaks above 60 the option is in a strong move; the first candle of that breakout is the alert candle - buy above it, stop below it, then stay candle by candle until a candle breaks the previous candle's low. A re-entry comes when RSI holds 60 again. Most moves come in the morning zone (9:15-11:30) and the closing zone (1:30-3:30).",
     "rules": [
         R("setup", "Chart", "E", "The option's own 15-minute chart with RSI below the price.", "oopar bhaav hai opshan kaa chaart neeche aaraesaaaee hai", [(MKV, "00:08:34")]),
         R("entry", "Alert candle", "E", "The first candle of the option when the breakout happens is the alert candle: entry above it, stop below it.", "usake oopar entree aur isake neeche stop los bas", [(MKV, "00:09:14")]),
         R("exit", "Trail", "E", "Stay candle by candle until a candle breaks the previous candle's low.", "jab tak vo pichhale vaale kaindal ke lo ko naheen torataa hai", [(MKV, "00:09:14")]),
         R("entry", "RSI 60", "E", "The breakout is RSI going above 60 (the NIFTY put chart example).", "put kaa chaart 60 ke oopar gayaa", [(MKV, "00:09:59")]),
         R("management", "Re-entry", "E", "When RSI takes support at 60 again he can re-enter.", "ree entree bhee kar sakataa hoon", [(MKV, "00:10:40")]),
         R("filter", "Zones", "E", "Most movement is in zone one (to 11:30) and zone three (1:30 to 3:30); zone two is lunch.", "11:30 se leke 1:30 baje tak", [(MKV, "00:06:25")]),
         R("setup", "Contracts", "A", "The current-expiry ATM call and ATM put at 9:16 (the video shows a call and an ATM-area put chart); both watched for the day."),
         R("entry", "Entry", "A", "A 15-minute candle whose RSI (14) closes above 60 after being at or below 60 is the alert candle; a buy stop 5 paise above its high for the next candle only; alert candles starting 9:15-11:30 or 13:30-15:00; at most three trades a day."),
         R("exit", "Exit", "A", "Stop 5 paise below the alert candle's low, raised after every closed 15-minute candle to 5 paise below that candle's low; no target; flat at 15:14 IST; sized as if the risk were at least 10% of the premium."),
     ],
     "vague": [],
     "duplicateCheck": "no RSI-60 alert-candle option strategy trades on the desk"},

    {"id": "ALG-01", "channel": "AlgoTest", "video": ALG, "cites": [], "status": "coded", "market": "NIFTY options",
     "name": "VWAP on the option charts: the ATM call and put fixed at 10:00; a 5-minute close above the premium's own VWAP buys, a close below exits; re-entries allowed",
     "timeframes": ["5m"],
     "summary": "AlgoTest's live build of 'VWAP on option charts': the same rule they had automated on a straddle chart, now on the call's and the put's own charts. A close above VWAP gives the buy signal, a close below the exit; trades start at 10:00 and repeat through the day. The strike is set once (the ATM strike at the time). It is a platform demonstration, so its settings are the presenter's choices; the Rs 500 overall target is a one-lot demo number and is left out.",
     "rules": [
         R("entry", "Rule", "E", "A close above VWAP gives the buy signal; a close below it, the exit (shown first on the straddle chart).", "agar stedal chaart meraa vaveb ke oopar kloj hotaa hai to us vakt par ham baay us taaim pe baay kaa signal aa jaaegaa", [(ALG, "00:02:14")]),
         R("setup", "Chart", "E", "This time the VWAP goes on the option's own chart (the call's, or the put's).", "ab kol ke chaart ke oopar ham vee vep lagaaenge", [(ALG, "00:02:57")]),
         R("strike", "Strike", "E", "The strike is set once: 24750 for the call and 24750 for the put (the ATM strike then).", "24750 to mainne kol kee straaik le lee aur 24750 hee mainne put kee straaik le lee", [(ALG, "00:09:53")]),
         R("filter", "Start", "E", "No trade before 10:00: the entry time is set to 10:00.", "to main isakaa taaim hee 10:00 baje kaa rakh doongaa", [(ALG, "00:18:27")]),
         R("management", "Re-entries", "E", "Several entries and exits in a day.", "aaj ke din malteepal taaim entree egjit entree egjit hue hain", [(ALG, "00:14:47")]),
         R("exit", "Target", "E", "An overall target of Rs 500 is set for the demo.", "ovaraol taaraget mainne 500 kaa rakhaa hai", [(ALG, "00:21:06")]),
         R("setup", "Contracts", "A", "The current-expiry ATM call and ATM put at 10:00 (NIFTY, strikes 50 apart); fixed for the day."),
         R("setup", "VWAP", "A", "The premium's VWAP from the day's recorded mid quotes and each minute's traded volume (from the recorded day volume)."),
         R("entry", "Entry", "A", "A 5-minute close above the VWAP after a close at or below it buys at the next recorded ask; candles from 10:00 to 15:00; no daily cap."),
         R("exit", "Exit", "A", "Out at the next recorded bid after a 5-minute close below the VWAP; a safety stop at half the entry premium; flat at 15:14 IST; the Rs 500 demo target is not used (it was for one lot). Sized as if the risk were the distance to the VWAP, never less than 10% of the premium."),
     ],
     "vague": [["the timeframe", [ALG, "00:36:47"], "the demo ran on a short timeframe and says any timeframe works", "5 minutes"]],
     "duplicateCheck": "AlgoTest's other VWAP video (DKrDlOcGUuk, the shortlist's AJ-02) used AlgoTest's own template and was blocked; no premium-VWAP book trades on the desk"},

    {"id": "RSN-01", "channel": "DeepakWadhwa.Official (Roshan)", "video": RSN, "cites": [], "status": "coded", "market": "NIFTY options",
     "name": "RSI (14) against its 20 EMA on NIFTY's 15-minute and 5-minute charts: both above, the signal candle's high broken buys a Rs 60-100 call on a 100-point strike (both below: a put); out when the 5-minute RSI crosses back",
     "timeframes": ["5m", "15m"],
     "summary": "Roshan, a full-time option buyer interviewed by Deepak Wadhwa, follows one indicator: RSI (14) with a 20-period average on it. When RSI is above its average on both the 15-minute and the 5-minute chart he buys a call (both below: a put) as the signal candle's high is broken; he keeps no fixed stop and exits when the 5-minute RSI falls back under its average, profit or loss. He buys only Rs 60-100 premiums on the 100-point strikes, takes 30% and leaves when the two timeframes disagree, and is done by 11:30.",
     "rules": [
         R("strike", "Premium", "E", "Call or put, he buys the premium between Rs 60 and Rs 100.", "main chaahe kol ho yaa put ho main 60 se 100 ke beech men jo bhee hotaa hai usako baay karataa hoon", [(RSN, "00:06:37")]),
         R("strike", "Strike", "E", "Only the 100-point strikes (24,000, 24,100), never the 50s.", "24,000 pe tred karenge. 24,50 pe naheen karenge", [(RSN, "00:07:18")]),
         R("timeframe", "Timeframes", "E", "He follows both the 5-minute and the 15-minute chart.", "main 5 minat 15 minat donon ko pholo karataa hoon", [(RSN, "00:09:25")]),
         R("setup", "RSI", "E", "RSI with a 20 EMA on it (in RSI's own settings).", "20 emae vo aaraesaaaee men aaraesaaaee ke seting men hee aataa hai", [(RSN, "00:09:25")]),
         R("setup", "RSI", "E", "RSI's standard setting of 14.", "aaraesaaaee kee jo staindard seting hai 14 kee vahee karate hain", [(RSN, "00:10:05")]),
         R("entry", "Calls", "E", "For a call, RSI must be above on the 15-minute and on the 5-minute chart.", "entree karane ke lie 15 minat men bhee aaraesaaaee oopar honaa chaahie aur 5 minat men bhee oopar honaa chaahie", [(RSN, "00:10:46")]),
         R("entry", "Puts", "E", "Bearish on both the 15-minute and the 5-minute: only then the put.", "tab jaakar ke ham log put ke daayarekshan men baithenge", [(RSN, "00:11:27")]),
         R("entry", "Trigger", "I", "He follows a candle and buys the option when its high is cut (the host's summary of his method).", "usakaa haaee katataa hai to aap opshan baay karate hain", [(RSN, "00:08:40")]),
         R("stop", "Stop", "E", "No fixed stop loss.", "esael main kuchh rakhataa naheen hoon", [(RSN, "00:11:27")]),
         R("exit", "Exit", "E", "When the 5-minute RSI falls below its EMA he exits, in profit or in loss.", "5 minat men jab aaraesaaaee emae ke neeche aa jaaegaa den ham main egjit kar jaaoongaa", [(RSN, "00:12:10")]),
         R("exit", "Take 30%", "E", "If the 15-minute is against and the 5-minute still with him, he takes 30% and leaves.", "main 30% leke nikal jaataa hoon", [(RSN, "00:24:11")]),
         R("filter", "Hours", "E", "All his trades are executed by 11:00-11:30.", "11:30 tak egjeekyoot ho jaanaa chaahie", [(RSN, "00:11:27")]),
         R("setup", "Chart", "A", "NIFTY's 5-minute and 15-minute candles built from the recorder's once-a-minute NIFTY prints, with six earlier sessions for RSI (14) and its 20 EMA; a candle counts once its last minute is recorded."),
         R("entry", "Entry", "A", "When a closed 5-minute candle makes both timeframes agree (5-minute RSI above its EMA and the latest closed 15-minute RSI above its EMA), the next candle trading above that candle's high buys at the next recorded ask (below its low: the put); decisions before 11:25."),
         R("strike", "Contract", "A", "The current-expiry contract on a 100-point strike whose ask is Rs 60-100, nearest Rs 80."),
         R("exit", "Exit", "A", "Out after a closed 5-minute candle with RSI back on the other side of its EMA; or once the 15-minute turns against the trade while the bid is 30% above the entry; or at 11:30; a safety stop at half the entry premium; sized as if 30% of the premium were at risk."),
     ],
     "vague": [["the signal candle", [RSN, "00:08:40"], "the candle whose high he buys is not named", "the 5-minute candle on which both timeframes first agree"]],
     "duplicateCheck": "no dual-timeframe RSI / RSI-average option book trades on the desk"},

    {"id": "LWM-01", "channel": "Learn With Mishan", "video": LWM, "cites": [], "status": "coded", "market": "NIFTY options",
     "name": "Magic pivot: daily Fibonacci pivots; a bullish engulfing at a support buys the ATM call, a bearish engulfing at a resistance the ATM put; stop at the candle's other end, target two levels away and at least 1:2",
     "timeframes": ["5m"],
     "summary": "Learn With Mishan's magic pivot: the pivot points (Fibonacci type) give the view. At the supports (S1 and below, or the pivot when price comes down to it) only calls are bought, at the resistances (R1 and above, or the pivot from below) only puts, each on an engulfing candle at the level: in on the candle's break, stop at its other end, target two levels away and never under 1:2. Shown on NIFTY and Bank Nifty; coded on NIFTY.",
     "rules": [
         R("setup", "Pivots", "E", "Fibonacci pivots for this video (Traditional is the other choice).", "is veediyo ke lie ham phinaa yooz karenge", [(LWM, "00:01:46")]),
         R("setup", "Levels", "E", "Levels R1 to R5 above the pivot and S1 to S5 below it.", "r1 r2 r3 r4 r5 tak aur aise hee hamaare paas s1 hai", [(LWM, "00:01:02")]),
         R("entry", "Supports", "E", "At the supports only calls: never look at puts there.", "sirph kol lenee hai aapako put kee taraph dekhanaa hee naheen hai", [(LWM, "00:03:51")]),
         R("entry", "Resistances", "E", "From R1 to R5 only sell (put) opportunities.", "r1 se leke r5 tak sirph sel kee aporchunitee dhoondhanee hai", [(LWM, "00:04:34")]),
         R("entry", "Pivot", "E", "At the pivot: coming from above it is support (buy), from below resistance (sell).", "jab maarket oopar se aa rahee hai to aap sirph saport kee aporchunitee dhoondhe", [(LWM, "00:05:15")]),
         R("entry", "Candle", "E", "The entry candle is an engulfing candle.", "is pe entree lene ke lie aap elphin kaindal kaa yooj kar sakate hain", [(LWM, "00:03:09")]),
         R("entry", "Engulfing", "E", "An engulfing is a small candle and then a big candle covering its body.", "ek chhotee kaindal phir usake baad ek bodee ko kavar karatee baree kaindal", [(LWM, "00:06:38")]),
         R("entry", "Break", "E", "For a bearish engulfing: entry at its low, stop at its high.", "usake lo pe entree haaee", [(LWM, "00:06:38")]),
         R("target", "Target", "E", "Target two levels away: from S2 to the pivot, from S1 to R1.", "agar aap s2 se le rahe hain to pivet tak s1 se le rahe hain to r1 tak", [(LWM, "00:03:09")]),
         R("target", "Target", "E", "Always at least 1:2.", "taaraget hameshaa 1:2 kaa hee kaich kariegaa isase kam naheen", [(LWM, "00:05:55")]),
         R("setup", "Levels", "A", "Daily Fibonacci pivots from the previous session's NIFTY high, low and close (the recorder's NIFTY prints): P, R1-R3 and S1-S3 at 0.382, 0.618 and 1.0 of the range (TradingView's Fibonacci type stops at the third level; R4/R5 and S4/S5 are the Traditional type's)."),
         R("entry", "Entry", "A", "NIFTY 5-minute candles (the timeframe is not stated); a bullish (bearish) engulfing whose two-candle range contains a support (resistance), or the pivot with price coming from above (below) three candles earlier; the next candle trading through the engulfing candle's high (low) buys the ATM call (put) at the next recorded ask; candles 9:20-14:30; at most three trades a day."),
         R("exit", "Exit", "A", "Stop at the engulfing candle's other end and target two levels away, or 2R when that is nearer, both on NIFTY's price; out at the next recorded bid; a safety stop at half the premium; flat at 15:14 IST; sized as if 25% of the premium were at risk."),
     ],
     "vague": [["the timeframe", [LWM, "00:05:55"], "the charts are shown without naming a timeframe ('morning scalps')", "5 minutes"],
               ["R5 / S5", [LWM, "00:01:02"], "the Fibonacci type he selects has only three levels a side on TradingView", "S3 to R3"]],
     "duplicateCheck": "no Fibonacci-pivot engulfing option book trades on the desk (the 11-channel NJ-02 trades pivots with a narrow CPR on stocks)"},
]

# ── complete methods for Bank Nifty and Sensex: their option quotes are not recorded yet (kept, not trading) ─────────────
TCI, JKB, GH1, GH2, CSP, QMN, TTK = "LxHqFGr8o1Y", "XEXadVFPK3k", "CtOhJaYQX0k", "4nvhASaF9Sk", "80kf-dqT5eo", "eyJqn56hA3w", "bGEljNa_CEA"
NOT_CODED += [
    ("TCI-01", "Trading Cafe India's strategy as AlgoTest automated it: on Bank Nifty's 5-minute spot chart the 10:40, 10:50 and 14:55 candles; a green (red) one with a body of at least 80% of its range, the next candle breaking its high (low) buys an ITM call (put); out below (above) the alert candle; exit 15:25",
     "Trading Cafe India / AlgoTest", [TCI], "blocked",
     "complete rules, but they trade Bank Nifty options and the app records only NIFTY's option chain so far; it starts when a Bank Nifty recorder is deployed", None),
    ("JKB-01", "Jaynesh Kasliwal's 3 PM breakout (Trading with Groww): Bank Nifty's 14:30-14:59 one-minute range; the first one-minute close outside it buys the in-the-money (ITM1) call or put; stop 40% of the entry premium; one trade a day",
     "Trading with Groww (Jaynesh Kasliwal)", [JKB], "blocked",
     "complete rules (the exit time is not stated: the session's end would be our assumption), but Bank Nifty options are not recorded yet", None),
    ("GHT-01", "Ghanshyam Tech's hammer: after a gap up and a fall of 100-150 points from the open that holds above yesterday's close, a hammer is bought above its high (half size below yesterday's close); profits booked as price breaks the low of the last one or two candles; the shooting star mirrors it",
     "Pushkar Raj Thakur (Ghanshyam Tech), reviewed by Trading With Sidhant", [GH1, GH2], "blocked",
     "Bank Nifty options are not recorded yet; the timeframe and the hammer's exact shape would be our assumptions", None),
    ("CSP-01", "CashParency's 10:10 candle (Zerodha Streak): Bank Nifty's 5-minute 10:10 candle; a cross below its low buys a put, a cross above its high exits; stop at most 40 points, target 200 points (puts only tested)",
     "CashParency TV", [CSP], "blocked", "complete rules, but Bank Nifty options are not recorded yet", None),
    ("QMN-01", "QuantMan's directional option buying on Bank Nifty (TradingView): a 5-minute close above the middle Bollinger Band (15, 2) and the Supertrend with RSI (14) above 70, a green candle and a close above the traditional R1; a 0.66-delta call with a 20% stop; out when the trend reverses",
     "QuantMan", [QMN], "blocked",
     "Bank Nifty options are not recorded yet; its put 'adjustment' after a losing call has no clear rule", None),
    ("TTK-01", "The Trader Kaushik's Sensex 5-minute Bollinger strategy: a candle out of the band (%B) on both the Sensex chart and the option's chart, traded for the reversal (above: buy the put, below: the call), 10:00-14:30, never on expiry day; Rs 40 premium stop, Rs 50 then Rs 100 targets",
     "The Trader Kaushik", [TTK], "blocked", "complete rules, but Sensex options (BSE) are not recorded yet", None),
]

# ── read, no account: rules incomplete, a strategy already read or on the desk, no testable rule, or data the desk lacks ─
NOT_CODED += [
    ("POS-1", "Power of Stocks' option-buying course, episode 1", "Power of Stocks (Subasish Pani)", ["xrNm-kcez-c"], "concept",
     "the course's introduction: psychology, money management and why option buying is hard; the setup is promised for later episodes", None),
    ("POS-10", "Power of Stocks' option-buying course, episode 10 (live trading)", "Power of Stocks (Subasish Pani)", ["Qofnwi8BpWk"], "incomplete",
     "a live session of price-action entries (two candles of one colour, an opposite candle, its break; 1-minute until about 9:30 then 5-minute; Rs 10 premium stops, 1:2) judged candle by candle on screen", None),
    ("DHN-1", "Dhan's 1-hour option-buying masterclass: hourly MACD and 10/30/100 moving averages for direction, a 5-minute trigger above the signal candle, slightly out-of-the-money options, 10:00-14:30", "Dhan", ["HAUSZx-hYdY"], "blocked",
     "it trades the options of Nifty 100 stocks; the app records no stock option quotes", None),
    ("DHN-2", "Dhan's multi-timeframe option-buying setup (the owner's pointer)", "Dhan", ["J63EL3Xb02g"], "duplicate",
     "read on 12 Nov by the YouTube intraday study (record OB-03, an index proxy, not on the desk)", "OB-03"),
    ("SIM-1", "The Simple Trade (DD Nifty's channel)", "The Simple Trade", [], "concept",
     "its uploads are option selling and indicator explainers in Tamil; DD Nifty's buying system is read from Upsurge's interview (DDN-01)", "DDN-01"),
    ("PVC-1", "Pivot Call's 'favourite option buying set-up' (the owner's pointer) and its reversal setup", "Pivot Call (Vikram Prabhu)", ["FGucDF7lI7g", "rQA7W0t53-w"], "duplicate",
     "read by the channel shortlist (PC-05, PC-06): judged by eye, no stop or target sizes; kept inactive there", "PC-05"),
    ("PVC-2", "Pivot Call: 'Option buyers - this simple strategy can make you money'", "Pivot Call (Vikram Prabhu)", ["aY8HysR3YiA"], "incomplete",
     "the saved auto-captions are a Hindi transcription of English speech and cannot be read word for word; the visible rule (the first candle's low revisited, a pin bar, stop below the first candle) has no sizes", None),
    ("BJJ-1", "Bharat Jhunjhunwala's 200 EMA strategy for option buyers: the 200 EMA sets calls or puts, wait for the pullback, enter on the break of its trendline / base / double-top neckline, ATM or slightly ITM, 1:2 then trail on the 10-20 EMA", "Bharat Jhunjhunwala", ["w8zSzTqFzdM"], "incomplete",
     "the entry is a trendline, base or double top drawn by eye (as in his timing video, read by the shortlist as BJ-04)", None),
    ("TCI-2", "Trading Cafe India: 'Super Strategy Reveal' (100 lots live)", "Trading Cafe India", ["OT67Y6yUl8c"], "incomplete",
     "a live one-minute pattern trade with targets set on the chart; no stated rule", None),
    ("STB-1", "Stock Burner: live options scalping with the 9-20 EMA", "Stock Burner", ["utpVjURS8Mo"], "incomplete",
     "live commentary; he says the 9 EMA scalping rules will come in another video", None),
    ("SAM-1", "Samco: index options buying strategy for retail traders (15-minute and 5-minute Supertrend, MACD, the option in its top 10% move)", "Samco Securities", ["AnIDGb5PgAw"], "incomplete",
     "the 'extreme move' trigger and the exits are not defined", None),
    ("TDR-1", "Trading Direction: the 9:20 AM option-buying setup (Anil Hanegave)", "Trading Direction", ["SAvakD1MRhw"], "incomplete",
     "shown on stocks (M&M, Jio Financial) with weekly and daily CPR and candle strength judged by eye; no index rule with sizes", None),
    ("AOL-1", "Art of Option Learning: the LDCHL Bank Nifty strategy (yesterday's low, close, high levels)", "Art of Option Learning (Ghanshyam)", ["qrsZS1emKZ0"], "incomplete",
     "level reactions read on the chart; no stated entry trigger, stop or target sizes", None),
    ("AOL-2", "Art of Option Learning: the Bank Nifty opening strategy part 2 (the 9:20 candle and the round-figure filter)", "Art of Option Learning (Ghanshyam)", ["iRmtJRVik3o"], "duplicate",
     "a filter on Ghanshyam's 9:20 strategy, which trades on the desk as Tradetron's build TE-01", "TE-01"),
    ("TCH-1", "Trading Chanakya: call or put buying with ADX / DMS (DI lines and ADX above its 7-period average; out when ADX falls under it)", "Trading Chanakya", ["MDHA5UxqBss"], "incomplete",
     "the timeframe is not stated and the example holds for two or three days; no stop", None),
    ("MKD-1", "Mukta Dhamankar: NIFTY option buying with Trending OI and EMA 10 / 30 on the 5-minute option chart, a 1-minute 3% box swing breakout", "Mukta Dhamankar", ["F6xYQ5zaCB8"], "blocked",
     "it reads Definedge's proprietary Trending OI line, which the video does not define", None),
    ("PAY-1", "Money Talks With Payal: three Bank Nifty weekly algos (9:35, 10:00, 11:00 starts; the option at or above Rs 120 / 100 bought on a 14-20% rise; 22-27% stops, trailed)", "Money Talks With Payal", ["fExkeHboO9U"], "blocked",
     "built for Bank Nifty's weekly options, which NSE discontinued in November 2024; its premium thresholds were set for weekly contracts and do not carry over to the monthly ones (no EMA-crossover video was found on the channel)", None),
    ("VTK-1", "Vijay Thakkar's 33 EMA option-buying discussion with Sankalp Chaturvedi", "Vijay Thakkar", ["i6h9Swn2X2Y"], "duplicate",
     "read by the 20-channel study and on the desk as VT-01", "VT-01"),
    ("SKC-1", "Sankalp Chaturvedi's channel", "Sankalp Chaturvedi", [], "duplicate", "only short end-of-day streams; his 33 EMA method trades as VT-01", "VT-01"),
    ("F2F-1", "Face2Face with Asit Baran Pati, an options buyer", "Elearnmarkets (Face2Face)", ["3kbNyrlDNC0"], "concept",
     "his journey and psychology; the saved captions cover about a quarter of the 109 minutes and state no rule", None),
    ("W2L-1", "WAY2LAABH: the best intraday price-action move in Nifty and Bank Nifty", "WAY2LAABH", ["mcC5rqhKib0"], "concept", "the day's levels and market commentary", None),
    ("VKA-1", "Vikas Agrawal: strike selection with delta, theta, gamma and vega", "Vikas Agrawal", ["wCo1uBBukbE"], "concept", "a Greeks lesson (in-the-money options for buyers); no entry rule", None),
    ("ADB-1", "A Digital Blogger: a profitable options buyer (Mossin, Big Bull Ep-88)", "A Digital Blogger", ["OkI92sihHiU"], "incomplete",
     "a daily Supertrend (10, 1) sets the side and half the size is traded in the morning, half held to 3 PM, but no entry trigger or stop is stated", None),
    ("VOT-1", "Voice of Traders: options buying set-up (RSI above 60, the first 15-minute candle broken, Supertrend trail, 1:2)", "Voice of Traders by Spider Software", ["8h_I7mDBebo"], "blocked",
     "it trades stock options picked from eight Nifty heavyweights; the app records no stock option quotes", None),
    ("INH-1", "Intraday Hunter: the previous day chart strategy", "Intraday Hunter", ["ywHZfvKsy5Q"], "incomplete", "support and resistance from the previous day judged on the chart", None),
    ("TTS-1", "Trading Techstreet: live intraday option scalping (6 May)", "Trading Techstreet", ["BrRa2-wE1PM"], "incomplete",
     "the session teaches a 'big bar' breakout on crypto (a range of small candles under 3%, a big candle through it) on a broker app, without stop or target sizes", None),
    ("VPF-1", "VP Financials: option trading strategy", "V.P Financials", ["mdSY7qnY4Mw"], "incomplete", "the auto-captions are garbled (subscribe prompts) and cannot be read", None),
    ("LWM-2", "Learn With Mishan: Nifty Options Masterclass #3 (first touch and cross-and-retest of levels, 10-point stop, 25-point target)", "Learn With Mishan", ["UTIQMV8dpVo"], "incomplete",
     "the levels are drawn by eye; the magic pivot video (LWM-01) is the channel's complete method", None),
    ("CAV-1", "CA Abhay Varn: entry, exit, target and stop-loss masterclass", "CA Abhay Varn", ["hLo84kjy-HU"], "concept", "generic support / resistance entries and exits", None),
    ("TWT-1", "Trading With Tarun: the 5 EMA option-buying scalping setup (Power of Stocks' content)", "Trading With Tarun", ["tyVK-pLnGrM"], "duplicate",
     "Power of Stocks' 5 EMA alert candle, read by the YouTube top-20 study (YT-01, on the desk)", "YT-01"),
    ("OTO-1", "Option Trading Only: price-action option-buying course, demo class", "Option Trading Only", ["onVh9dQ9YGU"], "concept", "price-action foundations", None),
    ("APT-1", "Apna Trader: Bank Nifty momentum option-buying algo (start 9:30, a 10% premium rise buys, 8% stop trailed point for point, one momentum re-entry, out at 15:10)", "Apna Trader", ["UqhGgsFI4s0"], "blocked",
     "built on Bank Nifty's weekly options (January 2024), discontinued by NSE in November 2024; its premium-based rules were set for weekly contracts", None),
    ("NKS-1", "NK Stock Talk: expiry-day option buying for low-capital traders", "NK Stock Talk", ["KTIxOe8qxUY"], "incomplete", "the auto-captions are too garbled to read the rules", None),
    ("TME-1", "TradeMaster Edutech: price action in option trading", "TradeMaster Edutech", ["OcQQWRV7pyw"], "incomplete", "support / resistance zones and retests judged by eye", None),
    ("OPB-1", "Optionables: option-buying rules under Rs 50,000 and how to avoid theta decay", "Optionables", ["0eEhp4WO66U"], "concept", "strike choice (deep in the money) and theta; no entry rule", None),
    ("THG-1", "Theta Gainers: NIFTY option buying and selling setups", "Theta Gainers", ["cpGQRKPOnXo", "ELmqM-mGKlo"], "duplicate",
     "read by the 11-channel study as principles and option selling", None),
    ("TOS-1", "The Option School: one setup for all markets and when to adjust", "The Option School", ["psP0c66cuAE"], "incomplete",
     "a 1-3-2 call ratio spread (sold options) with adjustments decided case by case", None),
    ("STP-1", "Stock Pro (Dr. Seema Jain): option buying vs selling", "Stock Pro", ["D0QoSVul-oY"], "concept", "buying vs selling; the example writes options", None),
    ("FTT-1", "Fortune Talks: the strike-selection method for option buying (the stages of delta)", "Fortune Talks", ["QqmXATKq-pA"], "concept", "strike selection only", None),
    ("MLK-1", "Malkansview: option buying vs selling (Options Simplified Ep 4)", "Malkansview", ["lgyI-GOWZUE"], "concept", "foundations; the channel's method is MKV-01", None),
    ("NBT-1", "Nitin Bhatia: is option buying profitable? (option-chain indicator)", "Nitin Bhatia", ["dYUH9VQuZSI"], "incomplete", "the video has no captions (a Whisper transcript needs the owner's OK)", None),
    ("NJS-1", "Neeraj Joshi: entry, stop-loss and target masterclass", "Neeraj Joshi", ["pG_kH1TbT6w"], "concept", "where to put entries and stops on share charts (a 50 MA example)", None),
    ("QMN-2", "QuantMan's option basket strategies (the owner's pointer)", "QuantMan", ["j744ULxpZu0", "66KNwZ_EzOo"], "duplicate", "on the desk as QM-01 and QM-02 (channel shortlist)", "QM-01"),
    ("TTR-1", "Tradetron: the Ghanshyam 9:20 option-buying strategy, backtested and 'optimised'", "Tradetron", ["dDx_iPrhLVs", "G9BmdjqIu-8"], "duplicate",
     "the strategy trades as TE-01; the video's variants change the creator's rules by backtest", "TE-01"),
    ("TTR-2", "Tradetron: Power of Stocks' 5 EMA Bank Nifty strategy, backtested and 'improved' (inverted, new targets)", "Tradetron", ["Opjh_7lojvc"], "duplicate",
     "the 5 EMA alert candle trades as YT-01; the inverted variant is not the creator's rule", "YT-01"),
    ("ALG-2", "AlgoTest: big target, small stop with VWAP (the other VWAP video)", "AlgoTest", ["DKrDlOcGUuk"], "duplicate", "read by the shortlist as AJ-02 (AlgoTest's own template, blocked)", "AJ-02"),
    ("STM-1", "StockMock: the premium-based 'Wait & Trade' rules (the owner's pointer)", "StockMock", ["Tc5LtZI-UHg"], "duplicate",
     "read by the list-G Version 2 study (another session, not on the desk yet); Saketh Ramakrishna's Rs 50 wait-and-trade tested on Stockmock trades as RK-01", "RK-01"),
    ("CSP-2", "CashParency: Bank Nifty CE-PE strategy on Streak (2022)", "CashParency TV", ["8y5oByEb3ik"], "incomplete", "the auto-captions are garbled", None),
    ("KKH-1", "CA Keval Khimsariya: best option-buying strategy on Quantman", "CA Keval Khimsariya", ["CjNfVlmLbh4"], "incomplete",
     "its saved captions are a wrong-language transcript (479 words); not readable", None),
    ("QSP-1", "Quantsapp: Nifty 1-hour range breakout for option buying", "Quantsapp", ["kJmx5KcXGh0"], "blocked", "its trend filter reads futures open-interest history, which the desk does not have", None),
    ("QSP-2", "Quantsapp: Nifty and Bank Nifty option buying with a hedge", "Quantsapp", ["GCAM2v39qqE"], "concept", "delta hedging with sold options", None),
    ("NTR-1", "NiftyTrader: option chain demo", "Nifty Trader", ["WoZlvkzbxto"], "concept", "a tool demonstration", None),
    ("FYR-1", "FYERS: option-buying strategies set up in Quantman (workshop)", "FYERS Platforms", [FYQ], "duplicate",
     "builds DD Nifty's four-indicator system on Bank Nifty (3 minutes, Supertrend multiplier 2, a 1% premium): DDN-01's second source", "DDN-01"),
    ("ANG-1", "Angel One: momentum-based option buying (2024): compare the call and the put near Rs 100 and buy the one breaking out", "Angel One", ["FrS5SvgxDg8"], "incomplete", "the breakout level and the exits are judged on the chart", None),
    ("ANG-2", "Angel One: momentum option-buying setup (2025): a momentum candle on the option's 1-minute chart above VWAP, a 5-point stop, quick exit", "Angel One", ["LtCBAgiAllI"], "incomplete", "the momentum candle is judged by eye and no target is given", None),
    ("ANG-3", "Angel One: the CVDT reversal option-buying setup", "Angel One", ["ALkq386ALz8"], "incomplete", "a beaten-down strike, drying volume and a trap judged on the chart; no stop or target sizes", None),
    ("SBL-1", "Be Sensibull: option buying vs selling (ROI, profit and risk)", "Be Sensibull", ["mer8pJkwKhE"], "concept", "foundations", None),
    ("ZVR-1", "Zerodha Varsity: put buy and put sell", "Zerodha Varsity", ["48VEFNn2gbo"], "concept", "foundations", None),
    ("RRN-1", "CA Rachana Phadke Ranade: how to analyse an option chain", "CA Rachana Phadke Ranade", ["kzwvWcoT1jI"], "concept", "foundations", None),
    ("ITM-1", "In The Money by Zerodha: opening-range breakout with NIFTY options (the owner's pointer)", "In The Money by Zerodha", ["erjnU13EYjk"], "duplicate", "on the desk as IM-02 (channel shortlist, real NIFTY premiums)", "IM-02"),
    ("AAT-1", "A&A Trading Blog: the 9:30 AM NIFTY option-buying strategy (the owner's pointer)", "A&A Trading Blog", ["uvut8SRcFGY"], "duplicate", "on the desk as AA-01 (channel shortlist, real NIFTY premiums)", "AA-01"),
    ("DEF-1", "Definedge: momentum option buying with the Turtle breakout (the owner's pointer)", "Definedge", ["VjYiGyK6BEA"], "duplicate", "read by the shortlist as DF-05: breadth and relative strength judged by eye, stock options", "DF-05"),
    ("BBL-1", "Booming Bulls: Nifty option buying and money management (the owner's pointer)", "Booming Bulls (Anish Singh Thakur)", ["lmuTmzFA9q0"], "duplicate", "read by the Booming Bulls study as a money-management concept", None),
]

# ── channels with no video picked (titles screened; the reason) ─────────────────────────────────────────────────────────
SKIPPED.update({
    "definedge": "the owner's pointer (Turtle breakout option buying) was read by the channel shortlist as DF-05",
    "aatradingblog": "the owner's pointer (the 9:30 AM NIFTY buying setup) trades on the desk as AA-01",
    "inthemoney": "the owner's pointer (ORB with NIFTY options) trades on the desk as IM-02",
    "boomingbulls": "the owner's pointer (NIFTY option buying and money management) was read by the Booming Bulls study: a money-management concept",
    "vijaythakkar": "the owner's pointer (the 33 EMA discussion) trades on the desk as VT-01",
    "sankalpchaturvedi": "32 uploads, mostly short end-of-day streams; his 33 EMA method trades as VT-01",
    "thetagainers": "its NIFTY buying videos were read by the 11-channel study (principles and option selling)",
    "chennaitradingacademy": "the titles are market news and short concept clips in Tamil; no option-buying method title",
    "daytradertelugu": "option basics and option-chain lessons in Telugu; no method title",
    "iamsrimantha": "Kannada market analysis and option selling; no option-buying method title",
    "niftytamiltrader": "6-hour live trading streams; no method video",
    "marketsecrets": "the channel search found only 'The Market Secrets', a Brazilian channel; no Indian MarketSecrets channel was found",
    "sensibullhindi": "15 uploads, all daily NIFTY outlooks",
})


# ══ second reading pass (1 Dec 2026, 23:20-23:55 IST): the 35 picked videos no record had cited - the regional-language
#    set (native-script auto-captions read as they are) and six Hindi / English ones ═════════════════════════════════════

AMT = "QNXpjov4uGk"

STRATEGIES += [
    {"id": "AMT-01", "channel": "Algo Trading Marathi", "video": AMT, "cites": [], "status": "coded", "market": "NIFTY options",
     "name": "10% momentum algo: NIFTY's first in-the-money call and put noted at the open; a premium 10% above its opening price buys that option, a 10% stop trailed point for point, out by 15:15",
     "timeframes": ["1m"],
     "summary": "A no-indicator NIFTY option-buying algo shown in Marathi: when the market opens the algo notes the premium of the first in-the-money call (NIFTY at 26,000: the 25,950 call) and put; whichever premium then rises 10% (Rs 100 to Rs 110) is bought, with a 10% stop that is trailed one point for every point the premium rises; both sides may trigger the same day; everything is closed by 15:15. His one-year test (48% winners, Rs 21,000 to Rs 64,000) is his claim, not checked.",
     "rules": [
         R("market", "Index", "E", "An option-buying strategy on NIFTY.", "opshan baaing ch stretajee osalee niphtee madhye aapan karatoyan", [(AMT, "00:01:52")]),
         R("exit", "Close", "E", "An intraday strategy: the exit is at 15:15 at the latest.", "teen 15 chee ekjhit aahe mekjhimam intraade ch stretajee", [(AMT, "00:01:58")]),
         R("strike", "Strike", "E", "The first in-the-money strike: NIFTY opening at 26,000 makes the 25,950 call the in-the-money one.", "26 haj laa theek aahe kolachaa in d manee van aahe", [(AMT, "00:03:14")]),
         R("setup", "Opening price", "E", "When the market opens the algo notes that option's premium.", "jevhaa maarket opan hoeel tevhaa algo", [(AMT, "00:03:24")]),
         R("entry", "10% momentum", "E", "It is bought only when the strike's premium shows a 10% move.", "10%chaa momentam aalaa tarach to baay honaar", [(AMT, "00:03:04")]),
         R("entry", "Example", "E", "A Rs 100 premium becoming Rs 110 buys it.", "100 chee kinmat 110 hoeel tevhaa to baay honaar", [(AMT, "00:03:52")]),
         R("stop", "Stop", "E", "Once bought, a 10% stop is placed.", "tyaalaa stopalos laaganaar 10%chaa", [(AMT, "00:04:06")]),
         R("stop", "Trail", "E", "The stop trails: as the premium rises one point, the stop rises one point.", "esel trel kar maarket varatee jaaeel ek poeet t tumase ek pot", [(AMT, "00:04:18")]),
         R("entry", "Both sides", "E", "The put side works the same way; if both premiums rise 10%, both can be bought.", "donhee opshan tumache baay hooo shakataat", [(AMT, "00:05:05")]),
         R("size", "Size", "E", "He trades one lot.", "mee simpal ek lotane tred karatoy", [(AMT, "00:02:10")]),
         R("strike", "Contract", "A", "At 9:16 IST, NIFTY's ATM strike from the recorder's NIFTY print; the call one strike (50 points) below it and the put one strike above, current weekly expiry."),
         R("setup", "Opening price", "A", "The opening premium = the mid of the contract's first recorded minute of the day."),
         R("entry", "Entry", "A", "A buy-stop at 110% of the opening premium, resting until 15:00; it fills at the recorded ask once the premium reaches it (at or above the trigger). One entry per side per day."),
         R("exit", "Exit", "A", "Stop 10% of the trigger below it, raised after every recorded minute to the day's highest premium minus that same 10%; sold at the recorded bid; flat at 15:14 IST (the desk's NIFTY option close, a minute before his 15:15). Sized at 1% of equity at risk with the 10% stop, whole lots of 65, not his one lot."),
     ],
     "vague": [["the premium noted at the open", [AMT, "00:03:24"], "which price at the open (first trade, first minute's close) is not said", "the mid of the contract's first recorded minute"],
               ["ek poeet t tumase ek pot", [AMT, "00:04:18"], "the trail is described in points, without saying whether it follows the last price or the high", "the highest recorded mid since the open, minute by minute"]],
     "duplicateCheck": "Apna Trader's Bank Nifty momentum algo (APT-1: a 10% rise buys, an 8% trailed stop) is the same idea on Bank Nifty and is blocked for data; no premium-momentum book trades on the Premium paper desk"},
]

NOT_CODED += [
    ("TPL-1", "Traders Paradise: option scalping on 15-minute levels (levels marked on 15 minutes, entries on 1 minute, target the next level)", "Traders Paradise Live", ["BxaxP9q67bI"], "incomplete",
     "the support and resistance levels are marked by eye; the stop is 5-10 NIFTY points with no rule for the entry candle", None),
    ("VOT-2", "Voice of Traders: a long call butterfly on the monthly expiry, plus open-interest and PCR reading in Spider software", "Voice of Traders by Spider Software", ["6oRHzaYwsVI"], "concept",
     "a monthly spread with no exit rule, not intraday option buying", None),
    ("DDN-2", "DD Nifty's 1-hour masterclass on Dhan Tamil: the same four conditions (Supertrend 10,3, RSI above 70, above R1, outside the upper Bollinger band), the Supertrend as the trailing stop on a candle close, the Rs 250 (~1% of NIFTY) premium, flat by 15:28", "Dhan Tamil (DD Nifty)", ["Fo1lk7t2G7w"], "duplicate",
     "the same system as DDN-01 (it confirms DDN-01's close-below-Supertrend exit)", "DDN-01"),
    ("MDT-1", "The Madras Trader: one live NIFTY trade (three rejections, a trendline break)", "The Madras Trader", ["RY4C9vhRvJI"], "concept", "one discretionary trade", None),
    ("TTA-1", "Trading Tamil: NIFTY scalping on 1-hour zones, a 5-minute trendline and a spinning top, 15-20 points", "Trading Tamil - Azar", ["ltpoMxAY88s"], "incomplete",
     "the zones and the trendline are drawn by eye and no stop is given", None),
    ("SLT-1", "SRILAKSHMI Trading Academy: one SENSEX 83,000 call trade (75 points) and trading emotions", "SRILAKSHMI Trading Academy", ["AutcoBKLmY4"], "concept", "one trade and psychology", None),
    ("SMV-1", "Stock Market Vidyalay: Bank Nifty triple-candlestick patterns (three white soldiers / three black crows) on 15 minutes", "Stock Market Vidyalay Odia", ["cVQ_LvEYEZI"], "incomplete",
     "Odia speech with Hindi auto-captions, mostly garbled: no stop or exit can be read (and Bank Nifty)", None),
    ("MTJ-1", "MTJ: the opening range (the first 15 minutes up to an hour), narrow and wide ranges, breakouts and failed-breakout traps", "MTJ", ["lZxWDU1IjAY"], "incomplete",
     "the range's length is chosen by eye and no stop or target is given", None),
    ("ZEB-1", "Zebu: wait until 9:30, then a candle closing above the 20 EMA with price above the pivot and above VWAP buys a call (below all three: a put); targets by the pivot levels; out by 9:45 (else trade at 13:30 or 14:30)", "Zebu", ["b_mEcAjFTtg"], "incomplete",
     "no stop loss, no chart timeframe and no strike are given", None),
    ("TMS-1", "TamilStock: 'Sniper theory' - the ATM premium's previous close, the next square number above it as the entry (64) and the next as the target (81)", "TamilStock", ["MAtM4xqLzS4"], "incomplete",
     "no stop; the 'sniper point' average and the four divisions are members' content, not explained", None),
    ("TGS-1", "Telugu Trader Shyam: the first 15-minute candle's range broken after 9:30, a ~50-point stop and 1:2", "Telugu Trader Shyam", ["yO2Ca7O5lVc"], "incomplete",
     "Telugu speech with Hindi auto-captions, garbled: the entry and exit details cannot be read (the opening-range family trades on the desk as IM-02)", None),
    ("KBT-1", "LearnTradingWith KB: a 'smart data' line and an EMA crossover on a 10-minute option chart, targets 10-15 points", "LearnTradingWith KB", ["4uKjtSMyGEU"], "incomplete",
     "garbled captions: the data tool and the EMA lengths cannot be read", None),
    ("DHT-1", "Dhan Tamil: SENSEX 3-minute pivot strategy - reversals at R2/R3 (puts) and S2/S3 (calls) when a consolidation breaks, stop beyond the last rejection, trendline breakouts at the R levels", "Dhan Tamil", ["FnkiYvqP7Go"], "blocked",
     "SENSEX options are not recorded (and the consolidations and trendlines are judged by eye)", None),
    ("ITT-1", "Inside Trader Telugu: Bank Nifty weekly review - gap up buys, gap down sells, the Fibonacci 50% zone, 1-minute entries at levels posted on Telegram", "Inside Trader Telugu", ["CMbfM6_Drag"], "concept",
     "the levels come from his Telegram channel", None),
    ("MFM-1", "marketfeed malayalam: the 5 EMA strategy (a candle not touching the 5 EMA; puts on 5 minutes, calls on 15 minutes, 1:3)", "marketfeed malayalam", ["LsYC5Mv7L0I"], "duplicate",
     "Power of Stocks' 5 EMA alert candle, on the desk as YT-01 (the top-20 study)", "YT-01"),
    ("MFT-1", "marketfeed telugu: can option buying make money? (time decay, SEBI's 90% losers)", "marketfeed telugu", ["-cQr0n2frFw"], "concept", "option-buying education", None),
    ("MMI-1", "MAHA MARKET INSIGHT: a three-screen set-up (index, the strike with VWAP from futures, the option chain), 9:20-9:35 observe, 9:35-10:50 decide", "MAHA MARKET INSIGHT TAMIL", ["m8XOReXMLrI"], "concept",
     "the stop, target and breakout level are left to the viewer", None),
    ("MMI-2", "MAHA MARKET INSIGHT: option-buying basics (ATM or one strike OTM, a volume breakout closing on 15 minutes, strict stops)", "MAHA MARKET INSIGHT TAMIL", ["cXLwt6rI058"], "concept", "basics", None),
    ("OPP-1", "Option Premium: a call butterfly around the budget day, held for two days", "Option Premium", ["KUPlZAYSBWw"], "concept", "a spread, not intraday option buying", None),
    ("OTT-1", "OPTION TRICKY TRADE: how option buyers win (time decay, OTM vs ITM, one-sided markets)", "OPTION TRICKY TRADE", ["JiRCzqyy6Iw"], "concept", "option-buying education", None),
    ("UPT-1", "Upsurge - Tamil: his own TradingView scalping indicator; Bank Nifty ATM put example, take 10-12%", "Upsurge - Tamil", ["CqtUmfWumiE"], "incomplete",
     "the indicator's rules are not shown (a link to it)", None),
    ("OPS-1", "Options Scalping (OI Pulse): 'Open = High' on Bank Nifty premiums - open equal to high on futures and several call strikes (puts: open = low), premium not down 50% and OI not up 50%, entry on momentum (a swing high broken with volume, RSI above 60), target the strike's open-high", "Options Scalping", ["b2yQB4jAhZU"], "blocked",
     "Bank Nifty (its weekly options were discontinued and its chain is not recorded); the swing high and 'significant volume' are judged by eye", None),
    ("ZBT-1", "Zebu Telugu: how to pick the right strike (ATM, ITM, OTM, strike steps)", "Zebu Telugu", ["nBnToK5eHgA"], "concept", "strike-selection basics", None),
    ("ZBT-2", "Zebu Telugu: advance-decline, the day's range from India VIX (VIX / 15.87 = % of NIFTY) and CPR, with Zebu's own indicator", "Zebu Telugu", ["e5g8wlFKa4w"], "incomplete",
     "no entry or stop rule; the indicator is not shown", None),
    ("WTK-1", "Wavetraderkannada: one live NIFTY trade on a level breakdown, a 24-25 point target", "Wavetraderkannada", ["SPyE7CKOAN0"], "concept", "one discretionary trade", None),
    ("BOB-1", "Bull Of Bengal: on a narrow-CPR day, a green trigger candle's breakout and a close above its high buys (bearish mirror), stop at its low, first target the next pivot level", "Bull Of Bengal", ["gHkdcSDmX9I"], "incomplete",
     "how narrow a 'narrow CPR' must be is judged by eye, and part 1 (not in the list) holds the base rules", None),
    ("SNM-1", "Study Nifty Malayalam: a weekly hedge - buy the ATM put, a one-step ITM put and NIFTY futures the day after expiry; exit at +5%, cut at -10%", "Study Nifty Malayalam", ["e7G3p7BQbPo"], "blocked",
     "needs NIFTY futures prices (not recorded with the chain); positional, not intraday buying", None),
    ("SHQ-1", "Sharique Samsudheen interviews Shijumon Antony: an option buyer's journey", "Sharique Samsudheen", ["0z6TyUASJqw"], "concept", "an interview: discretionary direction calls, no stated rules", None),
]

READ_NOTES = {
    "VMK4uP_9ZX8": "not readable: English auto-captions of Tamil speech (fragments: a course offer, support turned resistance)",
    "Wh3WdyhYL6A": "not readable: English auto-captions of Kannada speech (fragments: a bullish engulfing on expiry day)",
    "CzeK0HENbDk": "not readable: English auto-captions of Tamil speech, garbled (a demand-zone live session)",
    "wrsM2a54uCI": "not readable: English auto-captions of Tamil speech (fragments: supply and demand on 5/15/30 minutes)",
    "0JaFtrp3nQw": "not readable: Hindi auto-captions of Gujarati speech, garbled (fragments: levels, ATM strikes)",
}


# ══ batch 2 (2 Dec 2026, the owner's ask "search YouTube more, pull more strategy videos"): 32 searches for NIFTY option
#    buying (iv_search.mjs, registry/search_S5.json: 821 videos, 148 already read by an earlier study), 63 picked
#    (catalogue/picks_S5.tsv), read from their captions; eight complete methods coded on NIFTY's own chart ═══════════════

TDH, PHN, PRB, ATN, MKR, ABX, HMA, STS = ("jppmjKx9GOc", "vgb-ygb6isM", "sGLJUZaHdCg", "9BshTch15QE", "Vn1flQ9rAss",
                                          "MEO2rZQkczM", "SbO3Dc6ckhw", "_IiquET-V5o")
ATM_A = "The current expiry's ATM call (put for a short signal) at the decision minute, bought at the next recorded ask and sold at the bid; sized at 1% of equity as if the option risked half the index points to the stop (never under 10% of the premium); flat by 15:14 IST."

STRATEGIES += [
    {"id": "TDH-01", "batch": "search", "channel": "TradeHull", "video": TDH, "cites": [], "status": "coded", "market": "NIFTY options",
     "name": "30-minute opening range with a 40% buffer: a candle closing beyond the range plus 40% of its width enters, stop at the range's other end, out at 15:15",
     "timeframes": ["30m"],
     "summary": "TradeHull backtested the opening-range breakout on five years of NIFTY (Dhan API) and kept the 30-minute range, with a buffer of 40% of the range's width added above its high and below its low to skip false breakouts: a candle closing above the buffered high buys, below the buffered low sells; the stop is the range's other end and the trade is closed at 15:15. His result (51.6% winners, profit factor 1.24) is his claim, and the 30 minutes and 40% were chosen by that same backtest.",
     "rules": [
         R("entry", "Long", "E", "A candle closing above the range high is a buy.", "jab hamaaree kaindal renj haaee ke oopar kloj hotee hai, tab ham baay tred karate hain", [(TDH, "00:00:43")]),
         R("entry", "Short", "E", "A candle closing below the range low is a sell.", "maarket renj lo ke neeche kaindal kloj hotee hai to ham sel tred karate hain", [(TDH, "00:00:48")]),
         R("stop", "Stop", "E", "The stop is the range's other end (the range low for a buy).", "hamaaraa jo stop los rahegaa vo rahegaa hamaaree renj kaa renj lo", [(TDH, "00:01:02")]),
         R("setup", "Range and buffer", "E", "The 30-minute range plus a buffer of 40% of it.", "hamaaraa 30 minat taaim phrem plas 40% kaa baphar", [(TDH, "00:03:27")]),
         R("exit", "Close", "E", "The exit is at 15:15.", "egjit hamaaraa 3:15 pe rahegaa", [(TDH, "00:04:21")]),
         R("setup", "Chart", "A", "NIFTY's 30-minute candles from 09:15 built from the recorder's NIFTY prints; the first candle (09:15-09:44) is the range; buffered levels = high + 40% of (high - low) and low - 40%."),
         R("entry", "Entry", "A", "The first later 30-minute candle that closes beyond a buffered level, decided once its last minute is recorded; one breakout a day; none from 15:00."),
         R("strike", "Contract", "A", ATM_A + " The video trades NIFTY itself; buying the ATM option on its signal is our assumption."),
     ],
     "vague": [["the candle that closes", [TDH, "00:00:43"], "the closing candle's timeframe is not said (the range is the 30-minute one)", "a 30-minute candle close"]],
     "duplicateCheck": "In The Money's ORB (IM-02, on the desk) takes the 15-minute range on the option premium; this one is the 30-minute range on NIFTY with a 40% buffer"},

    {"id": "PHN-01", "batch": "search", "channel": "Trading Edge by PhonePe Invest", "video": PHN, "cites": [], "status": "coded", "market": "NIFTY options",
     "name": "9:30 make-or-break: a 5-minute close 5 points beyond the 9:15-9:30 range, a retest of the broken level, entry 15 points beyond it, stop 5 points inside, 1:2, two attempts a day",
     "timeframes": ["5m"],
     "summary": "Trading Edge by PhonePe waits out the first 15 minutes: the high and low of the 9:15, 9:20 and 9:25 five-minute candles make the range. After 9:30 a candle must close beyond it (wicks don't count) by a 5-10 point buffer; price must come back to the broken level and fail there; the trade then enters about 15 points beyond the level, with the invalidation 5 points back inside and a 1:2 target on that 20-point risk. Back inside the range after the retest voids it; at most two attempts a day. He calls these proposed testing rules, not proven values.",
     "rules": [
         R("timeframe", "Chart", "E", "NIFTY 50 on the 5-minute chart.", "taaim phrem selekt karanaa hai 5 minat kaa", [(PHN, "00:02:51")]),
         R("setup", "Range", "E", "Watch the three candles 9:15-9:20, 9:20-9:25 and 9:25-9:30; their highest high and lowest low.", "teen kaindals objarv karanee hai", [(PHN, "00:02:55")]),
         R("entry", "Close, not wick", "E", "A wick is not enough: the whole candle must close.", "hamen pooree kaindal klojing chaahie", [(PHN, "00:07:26")]),
         R("entry", "Condition 1", "E", "After 9:30 a 5-minute candle closes beyond the range (below the low for a put).", "kandeeshan nanbar van 9:30 ke baad 5 minat kaindal renj lo ke neeche kloj karanaa chaahie", [(PHN, "00:11:28")]),
         R("entry", "Condition 2", "E", "By a 5 or 10 point buffer.", "kaindal 5 point yaa 10 point baphar ke neeche kloj karen", [(PHN, "00:11:36")]),
         R("entry", "Condition 3", "E", "Price comes back around the broken level and shows resistance (a failed retest).", "praais brekadaaun leval ke aasapaas vaapas aae aur rejistens sho karen", [(PHN, "00:11:43")]),
         R("entry", "Entry level", "E", "Breakout level 26,100: the entry confirms around 26,115.", "maan lo brekaaaut leval 26100 hai. entree kanpharmeshan milegee 26115 ke aasapaas", [(PHN, "00:10:36")]),
         R("stop", "Invalidation", "E", "The underlying invalidation at 26,095.", "andaralaaing inavailideshan milegee 26095", [(PHN, "00:10:42")]),
         R("target", "Risk and 1:2", "E", "A 20-point NIFTY risk; with 1:2 the target is 26,155.", "risk distens aapako rakhanaa hai 20 niphtee points kaa", [(PHN, "00:10:46")]),
         R("filter", "Void", "E", "Back inside the range after the retest voids the setup.", "agar praais reetest ke baad vaapas renj men entar karataa hai to berish setaap inavailid ho jaaegaa", [(PHN, "00:12:12")]),
         R("filter", "Two attempts", "E", "At most two trade attempts a day.", "ek din men maiksimam do tred atempt hee karanaa", [(PHN, "00:15:52")]),
         R("setup", "Levels", "A", "Breakout = a closed 5-minute candle 5 points beyond the range (his smaller buffer); retest = a NIFTY print back within 5 points of the level; entry when a print reaches 15 points beyond it; stop 5 points inside; target 40 points past the entry (1:2 on 20); a print 5 points inside before the entry voids it. Entries until 15:00."),
         R("filter", "Filters left out", "A", "His VWAP, range-width and previous-day filters have no thresholds (and the index has no volume for a VWAP), so none is applied."),
         R("strike", "Contract", "A", ATM_A),
     ],
     "vague": [["around the broken level", [PHN, "00:11:43"], "how close the retest must come is not given", "within 5 points of the level"]],
     "duplicateCheck": "no retest-of-the-opening-range book trades on the desk (IM-02 enters on the breakout itself)"},

    {"id": "PRB-01", "batch": "search", "channel": "Nifty Trading by Prabhat Sir", "video": PRB, "cites": [], "status": "coded", "market": "NIFTY options",
     "name": "3-minute opening scalp: the smaller body of the first two 3-minute candles, a candle breaking it buys the call or put, stop on a body closed beyond the other side, out by 9:30, once a day",
     "timeframes": ["3m"],
     "summary": "Prabhat Sir scalps the opening volatility on the 3-minute chart: wait for the first two candles (to 9:21), take the one with the smaller body (open to close, not high to low) and mark its body's top and bottom. A green candle breaking above the top buys a call, a red one breaking below the bottom a put; the stop is a candle whose whole body closes beyond the other line; the position is cut by 9:30, and the setup is used once a day.",
     "rules": [
         R("timeframe", "Chart", "E", "The 3-minute chart (NIFTY or Sensex).", "3 minat kaa taaim chaart hamako yahaan pe lagaanaa hai", [(PRB, "00:03:06")]),
         R("setup", "Wait", "E", "Nothing until 9:21 (the first two 3-minute candles).", "9:21 tak hamen kuchh naheen karanaa", [(PRB, "00:03:43")]),
         R("setup", "Body", "E", "The smaller candle is judged by its body (open and close), not its high and low.", "ham isako haaee lo ke besis pe kaam naheen karenge. ham isako bodee saaij pe kaam karenge", [(PRB, "00:05:40")]),
         R("entry", "Calls", "E", "A green candle breaking the top line: the up side.", "agar green kaindal se brekaaaut kiyaa to ham apasaaid ke lie maarket ko chek aaut karenge", [(PRB, "00:09:27")]),
         R("entry", "Puts", "E", "A red candle breaking the bottom line within its 3 minutes: the down side.", "ek red kaindal ke saath men aise 3 minat men brekau kiyaa to ham daaun saaid ke lie maarket ko dekhenge", [(PRB, "00:09:39")]),
         R("stop", "Stop", "E", "The stop only when a whole body closes beyond the other line.", "jab pooraa tarah se bodee yahaan pe aise karake kloj hogaa tab jaakar ke ham apanaa esael denge", [(PRB, "00:10:36")]),
         R("filter", "Once a day", "E", "Used once a day.", "is stretajee ko ham din bhar men ek baar", [(PRB, "00:11:32")]),
         R("exit", "9:30", "E", "Positions cut by 9:30.", "9:30 tak apanaa pojeeshan ko kaat denaa hai", [(PRB, "00:18:29")]),
         R("entry", "Entry", "A", "A closed 3-minute candle of that colour closing beyond the line (the 9:21 or 9:24 candle; a later close leaves no time before 9:30); a tie in body size takes the later candle."),
         R("strike", "Contract", "A", ATM_A + " Out at the 9:30 snapshot."),
     ],
     "vague": [["breaking with a green candle", [PRB, "00:09:27"], "whether the break counts intrabar or on the close is not said", "the 3-minute close"]],
     "duplicateCheck": "no first-candles body-breakout book trades on the desk"},

    {"id": "ATN-01", "batch": "search", "channel": "AlgoTRONN", "video": ATN, "cites": [], "status": "coded", "market": "NIFTY options",
     "name": "Supertrend crossover candle on 5 minutes: its high broken buys the ATM call (low: the put), a 20-point premium stop, out on a close back across, one entry a day",
     "timeframes": ["5m"],
     "summary": "AlgoTRONN builds a Tradetron strategy on NIFTY 50's 5-minute chart: the ATM strike from the spot rounded to 50; when the close crosses the Supertrend, the crossover candle is marked and the trade enters only when the price breaks that candle's high (a call; the low for a put). The option is closed 20 points below its entry price, or when the close crosses back to the other side of the Supertrend; one entry a day. The Supertrend's numbers are on screen only.",
     "rules": [
         R("strike", "Strike", "E", "NIFTY spot rounded to the nearest 50: the ATM strike.", "niftee spot kaa vailyoo milegaa usako ham log nerest 50 malteepal men raaund oph karenge", [(ATN, "00:03:47")]),
         R("timeframe", "Chart", "E", "A 5-minute time frame on NIFTY 50.", "5 minat kaa taaim phrem chaahie", [(ATN, "00:18:20")]),
         R("entry", "Entry", "E", "Once the price goes above the crossover candle's high, the entry is taken.", "kros aur kaindal ke haaee ke oopar chalaa gayaa turant tab ham log yahaan par entree karenge", [(ATN, "00:19:23")]),
         R("stop", "Stop", "E", "Out when the option is 20 points below its entry.", "ham log 20 points neeche khare hain to ham log egjit karenge", [(ATN, "00:22:29")]),
         R("filter", "One entry", "E", "Only one entry.", "hamako sirph ek hee entree lenaa hai", [(ATN, "00:24:40")]),
         R("setup", "Supertrend", "A", "Supertrend (10, 3) on NIFTY's 5-minute candles from the recorder's prints with three earlier sessions of history (his settings are on screen only); a closed candle on which the direction flips is the crossover candle."),
         R("exit", "Exit", "A", "Out after a closed 5-minute candle with the Supertrend flipped back; a crossover candle not broken before that is dropped; the 20-point stop is placed from the actual fill. " + ATM_A),
     ],
     "vague": [["the Supertrend settings", [ATN, "00:18:20"], "shown on screen, not spoken", "(10, 3)"]],
     "duplicateCheck": "DDN-01 uses the Supertrend on the option's own chart with three other indicators; no NIFTY-chart Supertrend-crossover book trades on the desk"},

    {"id": "MKR-01", "batch": "search", "channel": "MarketubeRR", "video": MKR, "cites": [], "status": "coded", "market": "NIFTY options",
     "name": "Previous two days' highs and lows: a 5-minute candle closing across one, its high (low) broken by 5 points enters, stop at its other end, 50 points then the rest at cost",
     "timeframes": ["5m"],
     "summary": "MarketubeRR marks only four levels each evening: the previous day's and the day before's highs and lows. On NIFTY's 5-minute chart a candle that closes across one of them is traded on the break of its low (short) or high (long) with a 5-point buffer, the stop just beyond its other end; take at least 40-50 points, then move the stop to cost so the trade cannot lose. More than one trade a day can come.",
     "rules": [
         R("timeframe", "Chart", "E", "NIFTY's 5-minute chart.", "5 minat kaa chaart rahegaa niftee kaa chaart", [(MKR, "00:01:42")]),
         R("setup", "Levels", "E", "The previous two days' data (their highs and lows).", "aapako pichhale do din kaa daataa chaahie", [(MKR, "00:02:30")]),
         R("entry", "Entry", "E", "Whenever a 5-minute candle forms across these levels, trade below its low (above its high).", "jab bhee is levals ke oopar neeche hamen 5 minat ke kaindal hotee dikhegee", [(MKR, "00:03:35")]),
         R("entry", "Buffer", "E", "5 points beyond the candle.", "isee kaindal se 5 point", [(MKR, "00:04:32")]),
         R("target", "Target", "E", "Take 50 points at least.", "50 point minimam lene", [(MKR, "00:04:44")]),
         R("management", "Cost", "E", "After that the stop to cost: no loss after that.", "usake baad aap los naheen doge", [(MKR, "00:04:44")]),
         R("setup", "Cross", "A", "A closed 5-minute candle that opens on one side of a level and closes on the other; the break must come within the next candle; stop 4 points beyond the candle's other end (his 17,614 -> 17,618 example); one position at a time; entries until 15:00."),
         R("exit", "Exit", "A", "Half is booked once NIFTY is 50 points the trade's way; the rest's stop then sits at the entry and it runs to the session's end. " + ATM_A),
     ],
     "vague": [["50 point minimum, then cost", [MKR, "00:04:44"], "whether all or part is booked at 50 is not said", "half at 50 points, the rest at cost"]],
     "duplicateCheck": "no previous-days high/low book trades on the desk"},

    {"id": "ABX-01", "batch": "search", "channel": "AbhishekXTrades", "video": ABX, "cites": [], "status": "coded", "market": "NIFTY options",
     "name": "Supertrend side, RSI crossing 50 and ADX above 20 on 5 minutes: the trigger candle's high broken buys, stop below it, 1:2, break-even at 1:1",
     "timeframes": ["5m"],
     "summary": "AbhishekXTrades reads three doors on NIFTY's own 5-minute chart, never the option's: the Supertrend gives the side, RSI crossing its 50 line the momentum, ADX above 20 the strength. When all three agree the candle is the trigger: its high broken buys a call (its low a put), the stop is the trigger candle's other end, the target 1:2, and at 1:1 the stop moves to break-even.",
     "rules": [
         R("timeframe", "Chart", "E", "The 5-minute time frame.", "vo hotaa hai 5 minat kaa taaim phrem", [(ABX, "00:02:14")]),
         R("setup", "Index chart", "E", "All the analysis and indicators on NIFTY's chart, not the option's.", "aapako niphtee ke chaart par ye enaalisis aur yah indiketars lagaane hain", [(ABX, "00:03:25")]),
         R("setup", "Trend", "E", "Supertrend up: the first condition for a buy.", "socho supar trend oopar kee taraph hai. yah pahalee kandeeshan hai ki ham baay karenge", [(ABX, "00:06:17")]),
         R("entry", "Momentum and strength", "E", "RSI crosses above 50 and ADX is above 20: the trigger candle.", "50 ke oopar aaraesaaaee kros kar gayaa aur edeeeks 20 ke oopar hai", [(ABX, "00:10:33")]),
         R("target", "Target", "E", "The target is 1:2.", "taaraget aapakaa ho jaaegaa 1:2", [(ABX, "00:11:19")]),
         R("management", "Break-even", "E", "Once the trade reaches 1:1, the stop moves to break-even.", "jabhee bhee tred 1:1 jaae, to aapako brek ivan pe apanaa risk shipht kar denaa hai", [(ABX, "00:11:19")]),
         R("setup", "Indicators", "A", "Supertrend (10, 3), RSI 14 and ADX 14 on NIFTY's 5-minute candles with three earlier sessions of history; RSI crossing 50 on the trigger candle's close."),
         R("entry", "Entry", "A", "The trigger candle's high (low) broken by a NIFTY print within the next candle; stop at its other end; one position at a time; entries until 15:00. " + ATM_A),
     ],
     "vague": [["the Supertrend settings", [ABX, "00:06:17"], "not spoken", "(10, 3)"]],
     "duplicateCheck": "no Supertrend + RSI 50 + ADX book trades on the desk"},

    {"id": "HMA-01", "batch": "search", "channel": "Himanshu Arora", "video": HMA, "cites": [], "status": "coded", "market": "NIFTY options",
     "name": "Bollinger (50, 2) touch with RSI above 60 (below 40), MACD and widening bands on 5 minutes, 9:20-13:00; first profit at 30-40 points, all out at 70-80, else on the 5/15 EMA cross",
     "timeframes": ["5m"],
     "summary": "Himanshu Arora's NIFTY scalping momentum: on the 5-minute chart, price going above the upper Bollinger band (50, 2 - a touch is enough, no close needed), RSI 14 above 60, MACD confirming and the bands opening up; the trade is taken on that candle's close (puts: the lower band, RSI below 40). Trades from 9:20, no new ones after 13:00; the first profit is booked at 30-40 points and the rest trailed, everything out at 70-80 points, or earlier when the 5 EMA falls under the 15 EMA.",
     "rules": [
         R("timeframe", "Chart", "E", "NIFTY's 5-minute chart.", "niphtee kaa 5 minats chaart opan kar leejie", [(HMA, "00:02:38")]),
         R("filter", "From 9:20", "E", "Trading starts after 9:20.", "ham 9:20 ke baad se hee treding karanaa staart kar denge", [(HMA, "00:02:57")]),
         R("filter", "Until 13:00", "E", "No new trade after 13:00.", "1:00 baje ke baad koee bhee nayaa tred inishiet naheen karenge", [(HMA, "00:02:57")]),
         R("setup", "Bollinger", "E", "The Bollinger band at 50, 2.", "isako 50 2 kar doongaa", [(HMA, "00:04:35")]),
         R("entry", "RSI", "E", "RSI above its 60 line (below 40 for puts).", "60 kee jo apar laain hai usase oopar jaaenge", [(HMA, "00:05:44")]),
         R("entry", "Touch", "E", "Price only has to go above the band, not close above it.", "mainne yah naheen bolaa ki kloj honge. sirph jaaenge yah bhee kaaphee hai", [(HMA, "00:06:02")]),
         R("entry", "Entry", "E", "The trade on that candle's close.", "us kaindal ke kloj ke oopar tred lenaa hai", [(HMA, "00:12:30")]),
         R("target", "First profit", "E", "First profit at about 30-40 points.", "30 35 40 points pe pahalaa prophit buk karanaa hai", [(HMA, "00:12:36")]),
         R("target", "All out", "E", "At 70-80 points the whole profit is booked.", "70-80 points aaenge to pooraa prophit buk kar lenaa hai", [(HMA, "00:12:39")]),
         R("exit", "EMA exit", "E", "Otherwise out when the 5 EMA goes below the 15.", "5 eeem men 15 ke neeche jaaegee to vahaan par aapane egjit kar denaa hai", [(HMA, "00:12:39")]),
         R("setup", "Conditions", "A", "MACD (12, 26, 9) line above zero for calls, below for puts; bands widening = the band's width larger than on the previous candle; a setup counts on the first candle all conditions agree; one position at a time."),
         R("exit", "Exit", "A", "Half at +35 points (his first booking), the rest at +75 points; the stop then at the entry (his trail); both out after a closed 5-minute candle with the 5 EMA crossed through the 15 EMA. " + ATM_A),
     ],
     "vague": [["MACD in bullish territory", [HMA, "00:06:02"], "the MACD settings and condition are not exact", "MACD (12, 26, 9) above zero"]],
     "duplicateCheck": "the 11-channel and 20-channel studies hold Bollinger and RSI strategies on other markets; no Bollinger-50 momentum book trades on NIFTY options"},

    {"id": "STS-01", "batch": "search", "channel": "Strategic Stocks", "video": STS, "cites": [], "status": "coded", "market": "NIFTY options",
     "name": "Supertrend on 3 minutes, calls only: a close above it buys the ATM call, out when it turns red",
     "timeframes": ["3m"],
     "summary": "A low-capital call-buying system Strategic Stocks backtests on the NIFTY futures chart: on 3-minute candles, when the close is above the Supertrend a call is bought, and the trade is closed when the Supertrend turns red. Calls only; the Supertrend's numbers are on screen only.",
     "rules": [
         R("market", "Chart", "E", "The NIFTY futures chart.", "niphtee phyoochar kaa chaart ham selekt kar lete hain", [(STS, "00:02:17")]),
         R("timeframe", "Timeframe", "E", "The 3-minute time frame.", "3 minats ke taaim phrem men", [(STS, "00:03:36")]),
         R("exit", "Exit", "E", "Out when the Supertrend turns red.", "supar trend jab red hotaa hai tab ham egjit kar jaaenge", [(STS, "00:03:36")]),
         R("setup", "Supertrend", "A", "Supertrend (10, 3) on NIFTY's 3-minute candles from the recorder's index prints (no futures prices are recorded; the index stands in for the future) with two earlier sessions of history."),
         R("entry", "Entry", "A", "A closed 3-minute candle on which the Supertrend turns green (the close goes above it) buys; out after the first closed candle with it red; entries until 15:00. " + ATM_A),
     ],
     "vague": [["the Supertrend settings", [STS, "00:02:17"], "shown on screen only", "(10, 3)"]],
     "duplicateCheck": "ATN-01 waits for the crossover candle's high to break on 5 minutes; this one buys the flip itself on 3 minutes, calls only"},
]


VJI, DK1, DK2 = "ejQiprVeitI", "bRC_IPcuhwI", "9NNyiNIPoVc"

STRATEGIES += [
    {"id": "VJI-01", "batch": "search", "channel": "VJINVESTMENT", "video": VJI, "cites": [], "status": "coded", "market": "NIFTY options",
     "name": "5 and 20 EMA cross on 3 minutes: the cross with a candle closing beyond the 20 EMA enters, stop at that candle's low (high), target 1:1, the first 5 minutes skipped",
     "timeframes": ["3m"],
     "summary": "VJINVESTMENT's 3-minute NIFTY scalp: two EMAs, 5 and 20; price above the 20 EMA means the trend is up and only buys are taken. When the 5 crosses the 20 and a candle closes above the 20 EMA the trade enters, with the stop at that candle's low and a 1:1 target (1:2 when the move is fast). The first 5-minute candle of the day is noise and is skipped.",
     "rules": [
         R("setup", "Two EMAs", "E", "Two EMAs: one 20, one 5.", "ek hai 20 vaalaa aur ek hai phaaiv", [(VJI, "00:04:29")]),
         R("filter", "Trend", "E", "Price above the 20 EMA: the trend is up (buys only).", "20 mooving eeemae ke oopar oopar praais hai isakaa matalab hai ki trend jo hai vo pojitiv hai", [(VJI, "00:05:01")]),
         R("entry", "Entry", "E", "The averages cross and a candle closes above the 20 EMA: the entry.", "ek kaindal jo hai vo 20 mooving evarej ke oopar kloj bhee ho rahee hai", [(VJI, "00:06:24")]),
         R("stop", "Stop", "E", "The stop at this candle's low.", "is kaindal ke lo pe aapakaa banegaa es", [(VJI, "00:06:35")]),
         R("target", "Target", "E", "Target 1:1, or 1:2 when the move is fast.", "taaraget rahegaa 1:1 kaa yaa agar moovament phaast hai to 1:2 kaa", [(VJI, "00:06:51")]),
         R("filter", "Skip the open", "E", "The first 5-minute candle is avoided.", "ek 5 minat kaa kaindal aapako jo hai vo avoid karanaa hai", [(VJI, "00:10:26")]),
         R("setup", "Chart", "A", "NIFTY's 3-minute candles from the recorder's prints with two earlier sessions of EMA history; the cross and the close on the same candle; the 9:15 and 9:18 candles skipped; one position at a time; entries until 15:00."),
         R("exit", "Exit", "A", "Stop at the candle's low (high for puts), target 1:1 (his 'fast move' 1:2 is a judgement and is left out). " + ATM_A),
     ],
     "vague": [["if the move is fast", [VJI, "00:06:51"], "when 1:2 applies is not defined", "1:1 always"]],
     "duplicateCheck": "no 5/20 EMA crossover book trades NIFTY options on the desk"},

    {"id": "DKN-01", "batch": "search", "channel": "Dhan Kannada", "video": DK1, "cites": [], "status": "coded", "market": "NIFTY options",
     "name": "10 AM candle: the 10:00-10:15 candle's high or low broken buys the ATM call or put, stop beyond its other side, 1:1; a stopped first trade reverses at 1:1.5; two stops end the day",
     "timeframes": ["15m"],
     "summary": "Dhan Kannada's one-trade-a-day setup: let the first hour's four 15-minute candles form and mark the 10:00 candle's high and low. Price simply breaking below the low buys the ATM put (above the high: the call); the stop sits just beyond the candle's other side; take 1:1, no greed. If that first trade is stopped, the opposite side is taken at once with a 1:1.5 target; two stops and the day is done. Setups that come late are avoided, and a trade still open after an hour or two is closed whatever it shows.",
     "rules": [
         R("setup", "Wait", "E", "Wait the first 45 minutes (the fourth 15-minute candle).", "ಫಸ್ಟ್ 45 ಮಿನಿಟ್ಸ್ ವೇಟ್ ಮಾಡಬೇಕು", [(DK1, "00:07:19")]),
         R("entry", "Break", "E", "Just a price break of the level is enough (no candle pattern needed).", "ಜಸ್ಟ್ ಪ್ರೈಸ್ ಬ್ರೇಕ್ಡೌನ್ ಇಲ್ಲಿ ಆದ್ರೆ ಸಾಕು", [(DK1, "00:05:57")]),
         R("strike", "Strike", "E", "The at-the-money put (call).", "ಅಟ್ ದ ಮನಿ ಪುಟ್ ಆಪ್ಷನ್", [(DK1, "00:06:10")]),
         R("stop", "Stop", "E", "The stop a little beyond the candle's other end, with a buffer.", "ಸ್ವಲ್ಪ ಬಫರ್ ಕೊಟ್ಟು ನಿಮ್ಮ ಸ್ಟಾಪ್ ಲಾಸ್ ಇಡಬೇಕು", [(DK1, "00:06:29")]),
         R("target", "Target", "E", "A minimum risk to reward of 1:1.", "ಮಿನಿಮಮ್ ರಿಸ್ಕ್ ಟು ರಿವಾರ್ಡ್ ಏನು ನಾನು ಹೇಳೋದು ಮಿನಿಮಮ್ 1:1", [(DK1, "00:06:46")]),
         R("management", "Reverse", "E", "After a stopped trade, the reverse trade's target is 1:1.5 instead of 1:1.", "ಟಾರ್ಗೆಟ್ 1:1 ಬದಲು ಇವಾಗ 1:1.5 ಇಡಿ", [(DK1, "00:09:43")]),
         R("filter", "Two stops", "E", "Two stopped trades: done for the day.", "ಎರಡು ಟ್ರೇಡ್ ಸ್ಟಾಪ್ ಲಾಸ್ ಇಟ್ಟ ಇದ್ರೆ ಡನ್ ಫಾರ್ ದ ಡೇ", [(DK1, "00:12:20")]),
         R("exit", "Time", "E", "Neither target nor stop after an hour or two: close the trade.", "ಟ್ರೇಡ್ ನ ಕ್ಲೋಸ್ ಮಾಡಿ", [(DK1, "00:13:19")]),
         R("setup", "Levels", "A", "NIFTY's 15-minute candles from the recorder's prints; the 10:00-10:14 candle's high and low, known once it closes; the first print beyond either enters (by 11:15 - his 'a setup that comes late is avoided'); stop 5 points beyond the other side; out two hours after the entry at the latest; the reverse enters at the stop minute."),
         R("strike", "Contract", "A", ATM_A),
     ],
     "vague": [["a little buffer", [DK1, "00:06:29"], "the buffer's size is not given", "5 NIFTY points"],
               ["after an hour or one and a half, two hours", [DK1, "00:13:19"], "the time exit is given as a range", "two hours"]],
     "duplicateCheck": "no 10 AM candle book trades on the desk (the opening-range books use the 9:15 candles)"},

    {"id": "DKN-02", "batch": "search", "channel": "Dhan Kannada", "video": DK2, "cites": [], "status": "coded", "market": "NIFTY options",
     "name": "9 / 20 EMA on 2 minutes: after a cross, price back into the gap between the averages buys the slightly in-the-money option, ADX 25-50, stop 15 points, target 15",
     "timeframes": ["2m"],
     "summary": "Dhan Kannada's beginner scalp on NIFTY's 2-minute chart with the 9 and 20 EMAs: entering on the cross itself is risky, so after the 9 crosses above the 20 he waits for price to come back into the gap between the two averages (the cross still standing) and buys a slightly in-the-money call (a put after a cross down). The stop is 10-15 points (he uses 15), the target at least 15. ADX filters the market: below 25 is sideways (no trade), 25-50 trending, above 50 a strong trend where repeated trades are avoided.",
     "rules": [
         R("timeframe", "Chart", "E", "The chart on 2 minutes.", "ಚಾರ್ಟ್ ನ್ನ ಟು ಮಿನಿಟ್ಸ್ ಮಾಡ್ಕೋಬೇಕು", [(DK2, "00:04:03")]),
         R("strike", "Strike", "E", "Take in the money (premium decays slower).", "ಇನ್ ದ ಮನಿ ತಗೊಳ್ಳಿ", [(DK2, "00:05:50")]),
         R("entry", "Not the cross", "E", "Taking the trade on the cross itself is a little risky.", "ಕ್ರಾಸ್ ಆದಕೂಡೇ ಟ್ರೇಡ್ ತಗೊಳೋದು ಸ್ವಲ್ಪ ರಿಸ್ಕಿ ಅಟೆಂಪ್ಟ್", [(DK2, "00:09:16")]),
         R("entry", "The gap", "E", "Enter when price comes into the gap between the 9 EMA and the 20 EMA.", "9ಎಂಎ ಮತ್ತೆ 20ಎಂಎ ಗ್ಯಾಪಿನಲ್ಲಿ", [(DK2, "00:09:34")]),
         R("stop", "Stop", "E", "A 10-15 point stop.", "ಸ್ಟಾಪ್ ಲಾಸ್ 10ರಿಂದ 15 ಪಾಯಿಂಟ್", [(DK2, "00:09:53")]),
         R("target", "Target", "E", "At least 15 points.", "ಅಟ್ಲೀಸ್ಟ್ 15 ಪಾಯಿಂಟ್ಸ್ ಇರಬೇಕು", [(DK2, "00:10:23")]),
         R("filter", "ADX below 25", "E", "ADX 0-25: no trend, no trade.", "0 ಟು 25 ಇದ್ರೆ ಟ್ರೆಂಡ್ ಇಲ್ಲ", [(DK2, "00:17:16")]),
         R("filter", "ADX 25-50", "E", "ADX 25-50: trending, trade.", "25 ಟು 50 ಇದ್ರೆ ಏನು", [(DK2, "00:17:41")]),
         R("setup", "Indicators", "A", "EMA 9 and 20 and ADX 14 on NIFTY's 2-minute candles from the recorder's prints with two earlier sessions of history; a cross inside the session arms the side; the first later closed candle reaching back to the 9 EMA (the cross still standing, ADX 25-50) enters; one entry per cross; entries until 15:00."),
         R("exit", "Exit", "A", "Stop 15 NIFTY points, target 15 points (his minimum). The current expiry's call one strike (50 points) in the money (the put one strike above), bought at the next recorded ask, sold at the bid; sized at 1% of equity as if the option risked half the stop; flat by 15:14 IST."),
     ],
     "vague": [["the gap between the averages", [DK2, "00:09:34"], "how deep into the gap is not said", "a candle reaching the 9 EMA"]],
     "duplicateCheck": "no 9/20 EMA pullback book trades NIFTY options on the desk (VJI-01 enters the 5/20 cross itself on 3 minutes)"},
]

NOT_CODED += [
    ("KML-1", "Kamlainstitute: 9 EMA scalping on 5 minutes - a candle crossing the 9 EMA, a second breaking it, stop at the first's low", "Kamlainstitute", ["fJ_PTOfj2vY"], "incomplete",
     "the target is only '1:2 or 1:3' and the 15-minute trend and the sideways filter are judged by eye", None),
    ("DEV-1", "Dr Devendra: 1-minute option-buying scalps at a 5-minute structure's 50% level", "Trade With Dr Devendra", ["sQ39_9fZLD8"], "incomplete",
     "the structure and its levels are drawn by hand", None),
    ("PHN-2", "Trading Edge by PhonePe: a 'Structure Adaptive Trend' indicator and the Supertrend, pullback entries", "Trading Edge by PhonePe Invest", ["BjfEAxRWz0w"], "incomplete",
     "the indicator is a TradingView script not explained, and the target is left to the trader ('15-20 or 50 points')", None),
    ("DHV-1", "Dhruv is Trading: liquidity points, a market-structure shift and a 50% zone on 15 minutes", "Dhruv is Trading", ["b6b6MXpU2eo"], "incomplete",
     "liquidity, swings and the structure shift are judged on the chart", None),
    ("P2D-1", "Profit2day: the 9:15-10:15 candle against yesterday's close (gap fill before 14:00)", "Profit2day", ["Tb8bZbsPgfI"], "incomplete",
     "no stop, and the level the market should reach is not defined", None),
    ("VGD-1", "vinay gaddad: ORB 9:15-9:30 with VWAP and volume above its 20-bar average on one 5-minute close, 20-30% premium target or 14:45", "vinay gaddad", ["r_Te-gevqQs"], "blocked",
     "NIFTY's index has no volume and its VWAP needs futures volume, which the app does not record", None),
    ("OMJ-1", "Options Money Jain: the 14:55 candle's high or low broken by the 15:00 candle, out by 15:25", "Options Money Jain", ["iUGa13m-yXw"], "incomplete",
     "the stop is stated as both 'no more than 10 points' and 'at least 10 points', and the trade runs past the desk's 15:14 close", None),
    ("OP2-1", "Options 2.0: two Supertrends agreeing on Bank Nifty's 15-minute chart, 300-point targets", "Options 2.0", ["wg55bLjOco4"], "blocked",
     "Bank Nifty options are not recorded; the Supertrend settings are on screen only", None),
    ("TSW-1", "Trader Swami: 1-minute 'sniper' scalping", "Trader Swami", ["6R7SG54FhT8"], "concept", "entries on candle closes judged live", None),
    ("DEV-2", "Dr Devendra: the 9:45 15-minute setup", "Trade With Dr Devendra", ["0pWbe-Z-5Lg"], "incomplete", "formations and breakouts judged by eye", None),
    ("ECU-1", "Ecom Udaan: the 9:15-9:30 range broken by a 5-minute candle above VWAP, 9:30-11:00 only", "Ecom Udaan", ["RmkQUmRuwwQ"], "blocked",
     "it needs VWAP (index volume is not recorded)", None),
    ("E2C-1", "Equity2Commodity: the 9:15-9:20 strategy with open-interest build-up", "Equity2Commodity", ["r9rpXQSo-0E"], "incomplete", "the OI build-up and 'power transfer' are judged", None),
    ("PRJ-1", "Prajwaltrades01: VWAP trades at hand-drawn levels", "Prajwaltrades01", ["AmXKcxrVhFU"], "incomplete", "the levels are drawn by hand", None),
    ("KSG-1", "Kumar Singh: the first candle's open and close lines, the second candle's side gives the view", "Kumar Singh", ["NxhzUWzXGKE"], "incomplete", "no stop or target sizes", None),
    ("MMR-1", "Market Maharathi: daily trend with a 15-minute Stochastic (7, 3, 2) at support and resistance", "Market Maharathi - ( By Sujeet Singh )", ["RNJ9obMJ4WE"], "incomplete",
     "the trend and the support and resistance are judged on the chart", None),
    ("TCH-2", "Trading Chanakya: pivots and Supertrend for selling ATM options", "Trading Chanakya", ["BMK76zyBNfc"], "concept", "option selling, not buying", None),
    ("UPS-1", "Upsurge Club with Priyank Sharma: 1-minute scalping, stop hunts and the 3-drive pattern", "Upsurge Club", ["ygk0xsV8pSc"], "incomplete", "the patterns are judged on the chart", None),
    ("LMN-1", "Lemonn: 1-minute 10/20 or 20/50 EMA by India VIX, crossover then pullback", "Lemonn", ["2AVwrXEAr8I"], "incomplete", "the pullback entry is where the market 'pauses', judged live", None),
    ("TCI-3", "Trading Cafe India: 1-minute range breakouts for option buying", "TRADING CAFE INDIA", ["wqBdp6fwwGY"], "incomplete", "the ranges are drawn live", None),
    ("CSP-3", "CashParency: AlgoTest ORB on the ATM option's 9:15-9:20 high, 25-point target, trailing 5 per 10", "CashParency Tv", ["-1LMileWPF0"], "incomplete",
     "the stop ('the first candle plus 20 points') and the Rs 1,000 daily loss on two lots (under 7 points) contradict each other", None),
    ("KRA-1", "King Research Academy: time-based call buying tuned by an AI search (9:45 in, 15:00 out, 30% stop, 80% target, 14% wait-and-trade)", "King Research Academy", ["cB55KRJ6-zg"], "incomplete",
     "three parameter sets are offered ('pick the one you like'), the strike is unclear, and every number was tuned on the same backtest", None),
    ("CSP-4", "CashParency: a modified option-buying algo with brokerage", "CashParency Tv", ["0Fc3xbeYNjk"], "incomplete", "its settings are not readable from the captions", None),
    ("TNC-1", "Techno Charts: the option's 9:17-9:35 range breakout in AlgoTest, 25-point stop and trail", "Techno Charts", ["cxYZF69n280"], "incomplete",
     "the premium picked at 9:17 is heard as Rs 1, Rs 10 and Rs 50", None),
    ("ALG-3", "AlgoTest: 9:18 short call and put at Rs 70 with re-entry on stop", "AlgoTest", ["ixaEPjs9eAA"], "concept", "option selling", None),
    ("TRI-1", "Trader Insights: Supertrend + pivot R1 tested on stocks (swing)", "Trader Insights", ["tOP5TjGFhoA"], "concept", "stocks, positional", None),
    ("FTS-1", "Fearless Trader Shivam: levels, breakouts and retests for NIFTY, Bank Nifty and Sensex", "Fearless Trader Shivam", ["p-6BDQWo5tY"], "incomplete", "levels and retests judged on the chart", None),
    ("DHN-3", "Dhan: price above the 10 MA above the 20 MA above a DEMA, pullback entries", "Dhan", ["9PZ80V3L59I"], "incomplete",
     "the pullback entry is 'a W, an engulfing, a morning star - anything like that', and no target is given", None),
    ("OP2-2", "Options 2.0: MACD and Supertrend signals within a few candles of each other", "Options 2.0", ["okGzwXAUZ7c"], "incomplete", "'within 4-5 candles' and the exits are not exact", None),
    ("JBD-1", "Jyoti Budhia: RSI and a MACD crossover with the 21 EMA", "Jyoti Budhia", ["BbajVr2Mms4"], "incomplete", "no stop or target sizes", None),
    ("TWJ-1", "Trade With Jitesh: Camarilla H3/L3 reversals and H4/L4 breakouts with the weekly CPR, hourly", "Trade With Jitesh", ["-J0jxkNZkBs"], "incomplete", "the entries are judged at the levels", None),
    ("CSP-5", "CashParency: the Rs 180 (ITM) NIFTY option momentum algo in AlgoTest", "CashParency Tv", ["qpP5vEY_1yY"], "incomplete", "the entry time, stop and target are on screen, not spoken", None),
    ("SIN-1", "Strategy in minutes: the '9:20 time machine' candles", "Strategy in minutes", ["MUBJ4vSgR_M"], "incomplete", "the candle times come from their own indicator and are not given", None),
    ("KML-2", "Kamlainstitute: 20 EMA and pivots on 5 minutes, retest and a strong candle", "Kamlainstitute", ["X6AuARByQZo"], "incomplete", "the retest and the 'strong candle' are judged", None),
    ("OFU-1", "Options for U: Bollinger and RSI 65 on the futures chart, ITM call bought and ITM put sold (Quantman)", "Options for U", ["l9hQ7J5U6cc"], "concept", "a buy-sell hedge on monthly options", None),
    ("MGK-1", "MANGARAJKAR: a Quantman NIFTY option-buying algo", "MANGARAJKAR", ["xqSG7BoeYtU"], "incomplete", "the settings are on screen only (563 words of captions)", None),
    ("LMN-2", "Lemonn: Hull MA 200 on hourly Heikin Ashi, futures stop-and-reverse, options as credit spreads", "Lemonn and Rathod Darshan", ["z2Lydo9p7N4"], "concept", "positional, sold spreads", None),
    ("GRW-1", "Trading with Groww: backtests of a short straddle, a strangle and an iron condor", "Trading with Groww", ["KMY6Lia03Lk"], "concept", "option selling", None),
    ("FNT-1", "Fin Tricks: the 9:15 morning momentum", "Fin Tricks", ["Av74JhFObSQ"], "incomplete", "the entries and exits are judged", None),
    ("P2D-2", "Profit2day: the first 30-minute candle's break", "Profit2day", ["YTpOS3uzMh0"], "incomplete", "no stop or target sizes", None),
    ("TST-1", "The smart trader: an EMA crossover on the option's premium chart, high-break entry", "The smart trader", ["egX-tKFLTOE"], "incomplete",
     "the EMA lengths are not spoken and two different stops are offered", None),
    ("IBB-1", "IBBM Academy: RSI 52/32 for monthly option spreads", "IBBM Academy", ["mA1xCQxsDaY"], "concept", "monthly sold spreads", None),
    ("MYT-1", "Market Yaatra: the first 15-minute candle's break, target twice its size", "Market Yaatra", ["PreUHNtMAPs"], "incomplete",
     "the entry is 'on the break, or wait for a close or a retest', and the 20/50-day averages' role is unclear (the opening-range family trades on the desk as IM-02)", None),
    ("E2C-2", "Equity2Commodity: the expiry-day '70% rule' inside yesterday's high and low", "Equity2Commodity", ["AvL9EJe0RtY"], "concept", "an expiry-day selling discussion", None),
    ("ASK-1", "Ashish Kyal: three-candle rules with time", "Ashish Kyal, CMT, Author", ["jmrnTkjGYy8"], "incomplete", "the candle rules are read live", None),
    ("ISM-1", "Indian Institute of Stock Market: a monthly NIFTY option strategy", "Indian Institute of Stock Market", ["GtnDIxniDkc"], "concept", "positional premium collection", None),
    ("AMP-1", "Algo marketplace: a backtested NIFTY option-buying strategy on Tradetron", "Algo marketplace", ["FA-49vZghsw"], "concept", "only its results are shown; the rules are given on request", None),
    ("VVS-1", "Vibhor Varshney: Bank Nifty option buying at levels and sellers' stop zones", "Vibhor Varshney", ["rlaE1SruPZw"], "incomplete", "the levels are judged, and it is Bank Nifty", None),
    ("TSC-1", "Telugu Stock Channel: the first 5-minute candle smaller than the first two (under 25 points) as the opening range", "Telugu Stock Channel", ["NCtuhOhyYc8"], "incomplete",
     "three entry methods are offered and no stop or target size was given", None),
    ("OPT-1", "OPTION PREMIUM TRADING: the first 5-minute premium candle and levels from the open", "OPTION PREMIUM TRADING", ["jipuENyoLgQ"], "incomplete", "the entry, stop and target are not stated as rules", None),
    ("OTA-1", "OPTION TAMIL TRADER: premium 'magic levels' calculated from the open", "OPTION TAMIL TRADER", ["GqRgJ3VMi70"], "incomplete", "the levels are arithmetic on the open; the trade rules are not stated", None),
]

READ_NOTES.update({
    "oUOmpjBNOx8": "not readable: English auto-captions of Tamil speech (fragments: the previous day's high and low, the first 15-minute candle, a 3-minute break)",
    "Ow3YkBfuanA": "not readable: 12 words of English auto-captions",
})


# ══ batch 3 (4-6 Dec 2026, the owner's ask "do more research, get 50 more strategies"): a second, wider YouTube search
#    (iv_search.mjs, registry/search_S6.json), 420 videos picked (catalogue/picks_S6.tsv), 400 screened from their
#    captions, 88 read in full by one reader and checked against the captions by a second; 47 complete methods coded
#    (iv_b3.py). The records are data in iv_spec_b3.json, in the same shape as the ones above; iv_quotes.py checks their
#    quotes too. SCREENED: what each video screened from its captions only (not read in full) was found to be. ═══════════

SCREENED: dict = {}


def _load_b3(name: str = "iv_spec_b3.json") -> None:
    import json
    from pathlib import Path
    f = Path(__file__).resolve().parent / name
    if not f.exists():
        return
    d = json.loads(f.read_text(encoding="utf-8"))
    for s in d["strategies"]:
        s["rules"] = [R(r["kind"], r["label"], r["tag"], r["text"], r.get("quote", ""), [tuple(t) for t in r.get("times", [])])
                      for r in s["rules"]]
        s["vague"] = [[v[0], tuple(v[1]), v[2], v[3]] for v in s.get("vague", [])]
        STRATEGIES.append(s)
    rows = [tuple(x) for x in d["not_coded"]]
    at = {n[0]: k for k, n in enumerate(NOT_CODED)}
    for x in rows:                           # a later set re-reading an earlier not-coded method: its verdict replaces
        if x[0] in at:                       # that record in place (same id, the new reason); new ids are added
            NOT_CODED[at[x[0]]] = x
        else:
            NOT_CODED.append(x)
    READ_NOTES.update(d.get("read_notes") or {})
    SCREENED.update(d.get("screened") or {})
    KNOWLEDGE_ONLY.update(d.get("knowledge_only") or {})
    sup = d.get("supersedes") or {}          # a set's book completing an earlier not-coded method: {old id: new sid}
    if sup:
        NOT_CODED[:] = [n for n in NOT_CODED if n[0] not in sup]
        SUPERSEDED.update(sup)
    m = __import__("re").fullmatch(r"iv_spec_s(\d\d)\.json", name)
    if m:                                    # what each set file holds, for the page's per-set tables
        SET_ROWS["set" + m.group(1)] = {"coded": [s["id"] for s in d["strategies"]], "not_coded": [x[0] for x in rows],
                                        "relisted": [x[0] for x in rows if x[0] in at], "supersedes": dict(sup)}


# ══ the 20-set plan (13 Dec 2026, the owner's ask "100 more"): set 01 Neeraj Joshi's playlists, sets 02-04 the read
#    methods left incomplete (completed by us), sets 05-20 the searched videos no study had read. Each set's records are
#    data in iv_spec_sNN.json, the same shape as batch 3's plus each strategy's "origin" (creator / completed / moved);
#    KNOWLEDGE_ONLY: videos read for the option-buying knowledge base only (no tradable method), what each one is. ═══════

KNOWLEDGE_ONLY: dict = {}
SUPERSEDED: dict = {}        # earlier not-coded method id -> the set's strategy that completes it (that row then leaves NOT_CODED)
SET_ROWS: dict = {}          # "setNN" -> the ids its file codes, lists as not coded (re-listed: an earlier id re-read) and supersedes
_load_b3()
for _f in sorted(__import__("pathlib").Path(__file__).resolve().parent.glob("iv_spec_s[0-9][0-9].json")):
    _load_b3(_f.name)
