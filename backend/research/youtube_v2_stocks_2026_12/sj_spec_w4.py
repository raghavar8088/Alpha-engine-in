"""List J block J4 (channels 76-100): every video picked, what came of it, and every method not coded (with its reason)."""

VIDEOS = [  # (video, channel key, role, outcome, note) - outcome: coded | not coded | no strategy | unreadable | no transcript
    # 76 Abhishek Kar
    ("iJeasnCl5bY", "abhishekkar", "pointer", "not coded", "J76-01 concept (a watchlist method, no trade plan)"),
    ("ViH9XBUVNo8", "abhishekkar", "extra", "coded", "J76-02"),
    ("Fa5rsS0qLm4", "abhishekkar", "extra", "not coded", "J76-03 duplicate of YT-01"),
    ("bcKZCLqHgdY", "abhishekkar", "extra", "not coded", "J76-04 concept; J76-05 incomplete"),
    # 77 Strategic Stocks
    ("JIursSIXsKg", "strategicstocks", "pointer", "not coded", "J77-01 incomplete (garbled target and pivot type)"),
    ("6s2M61NbO2Q", "strategicstocks", "extra", "coded", "J77-02"),
    ("ugk6T_9PCLc", "strategicstocks", "extra", "not coded", "J77-03 duplicate of NJ-01"),
    ("Ts28YPUYbPQ", "strategicstocks", "extra", "not coded", "J77-04 incomplete (captions too garbled to read the trade's direction; lead's review 6 Dec)"),
    # 78 Fun Techni
    ("N8Yg4WKl-kQ", "funtechni", "pointer", "not coded", "J78-01 incomplete (no stop, target or exit readable)"),
    ("aaO_6M3Wme8", "funtechni", "extra", "not coded", "J78-04 concept (Whisper transcript (large-v3-turbo), 7 Dec: a trending-stock EMA scanner with no trade plan)"),
    ("xZqMBPrdlbI", "funtechni", "extra", "coded", "J78-02"),
    ("aNMzA8H7ehA", "funtechni", "extra", "coded", "J78-03 (Whisper transcript (large-v3-turbo), 6 Dec: the gap scanner and the third 5-minute candle - the gap-fill side on a touch, the gap-direction side after a hold; from 1 PM booked at the morning's high / low; the second trade at 1:2)"),
    # 79 King Research
    ("ATyrCCyJOhw", "kingresearch", "pointer", "coded", "J79-03 (Whisper transcript, 6 Dec: large-v3-turbo, the stop passage re-decoded with beam search); J79-04 not coded (incomplete)"),
    ("VirmTIz7Vjc", "kingresearch", "extra", "coded", "J79-01"),
    ("RDhFoEY6AUI", "kingresearch", "extra", "not coded", "J79-02 incomplete (captions garbled)"),
    ("ZMt6WRRgS9Y", "kingresearch", "extra", "coded", "J79-05, J79-06 (Whisper transcript (large-v3-turbo), 6 Dec: the ULTA-PULTA 5%-day gap fade - target the 5% day's midpoint, or open to 15:15); J79-07 not coded (incomplete: its 1:2.5 is from a results sheet)"),
    # 80 Kannada Share Market (Share Market In Kannada)
    ("4EdMNULriAY", "kannadasharemarket", "pointer", "not coded", "J80-01 incomplete (Whisper transcript (large-v3-turbo), 6 Dec, Kannada: mostly loops; the pre-open NIFTY 50 selection and the market's direction can be read, the VWAP / MACD signal, the stop and the target cannot)"),
    ("wgXell9NkIM", "kannadasharemarket", "extra", "unreadable", "77-word English/Hindi auto-caption of Kannada speech"),
    ("jHvoMYDZaNI", "kannadasharemarket", "extra", "unreadable", "Hindi auto-caption of Kannada speech"),
    ("b6v9G_Lxe8w", "kannadasharemarket", "extra", "unreadable", "Hindi auto-caption of Kannada speech"),
    # 81 Trading India
    ("rQi4_MgQmKU", "tradingindia", "pointer", "not coded", "J81-01 blocked (delivery data; no trade plan)"),
    ("0lnqFj3dJVk", "tradingindia", "extra", "not coded", "J81-03 incomplete (Whisper transcript, 6 Dec, large-v3-turbo: 10-minute EMA 9 / 55 cross readable, the stop's place is not)"),
    ("iv3MNChPYvw", "tradingindia", "extra", "not coded", "J81-02 concept"),
    ("Verfdhf3phU", "tradingindia", "extra", "not coded", "J81-04 incomplete (Whisper transcript (large-v3-turbo), 7 Dec: the selection and the 15-minute close entry can be read; the stop is only pointed at on the chart and the target is left open)"),
    # 82 Intraday Screener: nothing relevant (see CHANNEL_NOTES)
    # 83 Equity2Commodity
    ("srBq9ig4ZWU", "equity2commodity", "pointer", "not coded", "J83-01 incomplete (paid levels platform; no stop or target)"),
    ("Rf3HVyLMp0c", "equity2commodity", "extra", "not coded", "J83-02 incomplete (captions garbled)"),
    ("hS_GbrVLZJ0", "equity2commodity", "extra", "not coded", "J83-03 concept"),
    ("oxDjo14hCec", "equity2commodity", "extra", "not coded", "J83-04 incomplete (discretionary entry)"),
    # 84 Prabhat Sir
    ("g1nvRSLjmSU", "prabhatsir", "pointer", "coded", "J84-01"),
    ("gYgaxPBOWtY", "prabhatsir", "extra", "not coded", "J84-02 duplicate of J84-01"),
    ("Vl-l775iFfk", "prabhatsir", "extra", "not coded", "J84-03 incomplete"),
    ("1ixZHFtaebk", "prabhatsir", "extra", "not coded", "J84-04 duplicate of SS-03"),
    # 85 Groww Telugu
    ("00LYL0ZBl7Q", "growwtelugu", "pointer", "not coded", "J85-02 incomplete (Whisper transcript (large-v3-turbo), 6 Dec, Telugu: mostly loops; the pre-market top losers, NIFTY's gap and the first 15-minute candle's lines can be read, the side, trigger, stop and target cannot)"),
    ("QxREGOR5StQ", "growwtelugu", "extra", "coded", "J85-01"),
    ("bHtumKTVYEo", "growwtelugu", "extra", "unreadable", "45-word English auto-caption of Telugu speech"),
    ("l1-_4dxHgPc", "growwtelugu", "extra", "unreadable", "65-word English auto-caption of Telugu speech"),
    # 86 Groww Malayalam
    ("8BSdZF11-EQ", "growwmalayalam", "pointer", "unreadable", "43-word English auto-caption of Malayalam speech; the Whisper transcript (213 words) is repeated garbled syllables, no readable rule; card with the header only; Whisper transcript (large-v3-turbo), 13 Dec"),
    ("48hLwCExVJM", "growwmalayalam", "extra", "coded", "J86-01"),
    ("wzDKaB7kt4E", "growwmalayalam", "extra", "unreadable", "35-word English auto-caption of Malayalam speech"),
    ("T3UNt5JnLmk", "growwmalayalam", "extra", "unreadable", "45-word English auto-caption of Malayalam speech"),
    # 87 Dhan Kannada
    ("x3ycTtX01r4", "dhankannada", "pointer", "not coded", "J87-01 duplicate of DH-02"),
    ("-v00FclwoZ0", "dhankannada", "extra", "coded", "J87-02"),
    ("g9qFrPtZbo8", "dhankannada", "extra", "coded", "J87-03"),
    ("vjkYxlNld3w", "dhankannada", "extra", "not coded", "J87-04 blocked (1-minute stock candles)"),
    # 88 Alice Blue Tamil (pointer cczyuBdMBeo covered by youtube_index_v2)
    ("n64Ycm5WdXs", "alicebluetamil", "extra", "not coded", "J88-01 incomplete (no target or exit)"),
    ("Vss9k7Toy2g", "alicebluetamil", "extra", "not coded", "J88-02 concept"),
    ("eOFexfe1Xa0", "alicebluetamil", "extra", "not coded", "J88-03 blocked (1-minute futures VWAP / 1-minute stock candles)"),
    # 89 Enrich Money Tamil
    ("PBaOts39-68", "enrichmoneytamil", "pointer", "unreadable", "Hindi auto-caption of Tamil speech"),
    ("BCIrfHvpKpQ", "enrichmoneytamil", "extra", "unreadable", "Hindi auto-caption of Tamil speech"),
    ("IW4dLk3KBkI", "enrichmoneytamil", "extra", "no strategy", "general intraday basics in English"),
    # 90 Sahi
    ("livC-A0EG84", "sahi", "pointer", "not coded", "J90-01 incomplete (historic POC / volume profile)"),
    ("pJi3mrX3nn8", "sahi", "extra", "coded", "J90-02"),
    ("uV7P7n4UwJA", "sahi", "extra", "not coded", "J90-03 duplicate of DH-04"),
    ("ZsIZCuyY2Sw", "sahi", "extra", "coded", "J90-04, J90-05; J90-06 not coded (incomplete)"),
    # 91 Prime Technical India
    ("WaNuqfR6eUg", "primetechnicalindia", "pointer", "not coded", "J91-01 duplicate of SS-03"),
    ("shZsv25_zzg", "primetechnicalindia", "extra", "not coded", "J91-02 concept (selection only; sector indices)"),
    ("i5WMy83cwlM", "primetechnicalindia", "extra", "not coded", "J91-03 duplicate of SS-01"),
    ("lJOtLwSSiFg", "primetechnicalindia", "extra", "not coded", "J91-04 incomplete (no exit; option premium charts)"),
    # 92 Chartink Intraday
    ("j_qfElLcsJY", "chartinkintraday", "pointer", "not coded", "J92-01 blocked (paid indicator, formula not disclosed)"),
    ("0rfjzS0WKik", "chartinkintraday", "extra", "not coded", "J92-02 incomplete"),
    # 93 Voice of Traders
    ("HPC3M0jYwX4", "voiceoftraders", "pointer", "not coded", "J93-01 blocked (needs the stock pool's breadth in the index pass)"),
    ("Gj_2hwwoAho", "voiceoftraders", "extra", "not coded", "J93-02 incomplete"),
    ("Z-2TwZV7CDM", "voiceoftraders", "extra", "coded", "J93-03"),
    ("Znti4ybd95s", "voiceoftraders", "extra", "not coded", "J93-04 incomplete (undisclosed spread formulas)"),
    # 94 Trade Brains
    ("kipn2qOFMNE", "tradebrains", "pointer", "no strategy", "beginner basics only"),
    # 95 Versatile Ashutosh
    ("Ql894aa5HoI", "versatileashutosh", "pointer", "not coded", "J95-03 incomplete (Whisper transcript (large-v3-turbo), 6 Dec: the 9:45 open = low buy / open = high sell with its daily-volatility test and target can be read; no stop is stated)"),
    ("5S8VAX44OX0", "versatileashutosh", "extra", "not coded", "J95-04 incomplete (Whisper transcript (large-v3-turbo), 6 Dec: an open = low stock rising above the VWAP, then a candle closing back below it by 10:15 - a sell; no stop, target or exit can be read)"),
    ("qVhS36n-GX4", "versatileashutosh", "extra", "not coded", "J95-01 incomplete (captions garbled)"),
    ("mhSVLraXHKE", "versatileashutosh", "extra", "not coded", "J95-02 incomplete (Whisper transcript (large-v3-turbo), 6 Dec: the full-gap test and the first 15-minute candle's breakout can be read; no stop, target or exit)"),
    # 96 Scientific Investor
    ("M8kRr-6Uvv8", "scientificinvestor", "pointer", "coded", "J96-01"),
    ("TFkFtKuJmWc", "scientificinvestor", "extra", "not coded", "J96-02 duplicate of J96-01"),
    ("quByzkmUyyE", "scientificinvestor", "extra", "not coded", "J96-03 duplicate of J96-01"),
    ("YNf5yRZ4e-4", "scientificinvestor", "extra", "coded", "J96-04"),
    # 97 Malkansview
    ("Towyg2kYA64", "malkansview", "pointer", "coded", "J97-04 (Whisper transcript)"),
    ("7pdT-uAZztM", "malkansview", "extra", "not coded", "J97-01 concept"),
    ("UN1DHXIZkcM", "malkansview", "extra", "not coded", "J97-02 incomplete"),
    ("X-BmZlmOueo", "malkansview", "extra", "not coded", "J97-03 concept"),
    # 98 Anant Ladha (pointer g0xJhdy4asQ covered by youtube_intraday4 and the Video Lab)
    ("YhN4O3YVNYE", "anantladha", "extra", "coded", "J98-01"),
    ("UITJmOJIYjc", "anantladha", "extra", "coded", "J98-02"),
    ("TC9gZ7MPUVg", "anantladha", "extra", "coded", "J98-03"),
    # 99 Share Market Marathi
    ("xyKP07Hapl0", "sharemarketmarathi", "pointer", "not coded", "J99-01 blocked (option open interest)"),
    # 100 Stock Market Telugu Tips
    ("ckYdsybF-xA", "stockmarkettelugu", "pointer", "unreadable", "17-word English auto-caption of Telugu speech; the Whisper transcript (large-v3-turbo), 7 Dec (Telugu, 199 words) is repetition loops throughout"),
    ("G-FiPZ1upas", "stockmarkettelugu", "extra", "not coded", "J100-01 concept (sector watchlist)"),
    ("l0NzUgD8xKY", "stockmarkettelugu", "extra", "coded", "J100-02"),
    ("rsijfa4olb4", "stockmarkettelugu", "extra", "coded", "J100-03, J100-04; J100-05 not coded (concept)"),
]

NOT_CODED = {  # sid: (status, reason, duplicate_of or None) - every method of a card that has no account
    "J76-01": ("concept", "a watchlist-building method: no entry, stop, target or exit for the stocks it selects", None),
    "J76-03": ("duplicate", "the 5 EMA alert-candle method already on the desk; this video states no stop", "YT-01"),
    "J76-04": ("concept", "how to read the VWAP and a trend filter: no entry trigger, stop or target", None),
    "J76-05": ("incomplete", "a hint only: no stop, no target or exit; the downtrend and the gap size are not defined", None),
    "J77-01": ("incomplete", "the target or exit cannot be read in the captions; the pivot type and the limit's level are garbled", None),
    "J77-03": ("duplicate", "Neeraj Joshi's 9:20 VWAP + EMA 7 first-candle breakout, already on the desk", "NJ-01"),
    "J77-04": ("incomplete", "the auto-captions are too garbled to read the trade's direction with confidence: the fragments at 02:02 "
               "('on a gap down only buy, on a gap [up] only [sell]') and 03:07-03:25 (the range high below yesterday's close, the "
               "range low above it for the short) suggest a fade of the gap, while the first reading coded continuation; the "
               "essence is never guessed (code kept in sj_w4.INACTIVE)", None),
    "J78-01": ("incomplete", "no stop, target or exit can be read (the video builds a scanner; its 5-minute condition is garbled)", None),
    "J78-04": ("concept", "a Chartink scanner for trending stocks (two 5-minute EMAs, 15 / 30 or 20 / 50, that never touch over the "
               "last 75 candles, no close under the slower one, price and volume filters; run after the close) with no trade "
               "plan: 'the breakout or the pullback to the moving average' (04:14) has no entry trigger, stop or target, and "
               "he says he is not telling you to trade it that way (04:36)", None),
    "J79-02": ("incomplete", "captions badly garbled: the stop placement, the entry deadline and the exit cannot be read", None),
    "J80-01": ("incomplete", "the Whisper transcript (large-v3-turbo, 6 Dec, Kannada; 496 words) is mostly repetition loops: the pre-open "
               "selection (NIFTY 50 stocks' change from yesterday's close, the top gainer) and 'trade in the market's direction' "
               "can be read; the VWAP / MACD signal, which candle holds the stop (and on which side) and any target or exit "
               "cannot", None),
    "J79-04": ("incomplete", "the 9:20 setup (a revision of his earlier video; the family of J79-01): NIFTY's first candle green, a stock "
               "whose first 5-minute candle moves about 1%, buy above its high, target 2-3%; the stop is only pointed at on "
               "screen ('follow this particular stop loss', 09:36)", None),
    "J79-07": ("incomplete", "the 2.5R exit is read off his November 2019 results sheet (26:14), not stated as a rule; the method "
               "itself is coded as J79-05 / J79-06 (the lead's decision, 6 Dec; code kept in sj_w4.INACTIVE)", None),
    "J81-01": ("blocked", "needs delivery quantities (not in the desk's data); no entry, direction, stop or target", None),
    "J81-02": ("concept", "a volatility watchlist only: no entry, stop or exit", None),
    "J81-03": ("incomplete", "the large-v3-turbo transcript (6 Dec) reads the 10-minute EMA 9 / 55 crossover, the higher-high entry, a "
               "minimum target of 7-8 rupees on a 1,330 stock and the stop raised above the entry, but never says where the stop "
               "goes: only 'where a touch sends the market on down' and 'below this' pointed at on the chart (16-26 rupees in "
               "the example); the big-candle filter is not quantified", None),
    "J81-04": ("incomplete", "the Whisper transcript (large-v3-turbo, 7 Dec; 4274 words) reads the selection (NIFTY 50 gainers / losers "
               "under Rs 500 whose traded quantity is the month's highest, checked after 7 PM) and the entry (after the first 15 "
               "minutes, a 15-minute close beyond the first 15-minute candle's high / low in the list's direction, entered 25-50 "
               "paise beyond); the stop is only pointed at on the chart ('SL right below this', 26:08; 'stop loss here at 32', "
               "29:19) and the target is left to the trader (1-1.5%; his own candle-based target has garbled numbers)", None),
    "J83-01": ("incomplete", "the entry levels come from a separate paid platform; no stop or target", None),
    "J83-02": ("incomplete", "captions badly garbled: the entry trigger, stop and target cannot be read", None),
    "J83-03": ("concept", "a trend idea: no defined entry, stop or target", None),
    "J83-04": ("incomplete", "a discretionary entry (candlesticks or patterns); the first-candle break is one example, not a rule", None),
    "J84-02": ("duplicate", "the same doji-break method of the same channel (only a first-candle filter and a 2R target differ)", "J84-01"),
    "J84-03": ("incomplete", "no defined entry trigger, stop or target", None),
    "J84-04": ("duplicate", "Kushal Varshney's lowest-volume opposite candle; adds a NIFTY first-candle side filter, no target", "SS-03"),
    "J85-02": ("incomplete", "the Whisper transcript (large-v3-turbo, 6 Dec, Telugu; 562 words) is mostly repetition loops: the "
               "pre-market top losers (10:04), NIFTY's gap against its previous close (10:34) and the first 15-minute candle's "
               "high and low lines (13:10) can be read through garbled words; which list is bought or sold on which NIFTY "
               "gap (11:04 is garbled), the trigger, the stop and the target cannot", None),
    "J87-01": ("duplicate", "Dhan's 9:20 top movers with the VWAP, an inside bar and an engulfing break (Kannada version)", "DH-02"),
    "J87-04": ("blocked", "needs 1-minute stock candles (the desk's stock rows are 5-minute); no fixed target either", None),
    "J88-01": ("incomplete", "no target or exit rule ('let the market decide'); the entry is given in several variants", None),
    "J88-02": ("concept", "risk management and indicator talk: no entry, stop or exit for a setup", None),
    "J88-03": ("blocked", "needs the VWAP on 1-minute index futures (index minutes carry no volume) or 1-minute stock candles", None),
    "J90-01": ("incomplete", "which historic POCs count is not stated; session volume profiles are not in the desk's data", None),
    "J90-03": ("duplicate", "Dhan's first-30-minutes range with a break, a pullback and a confirmation", "DH-04"),
    "J90-06": ("incomplete", "the VWAP retest and the confirmation candle are shown on charts only; the EMA's role is not stated", None),
    "J91-01": ("duplicate", "Kushal Varshney's lowest-volume opposite candle", "SS-03"),
    "J91-02": ("concept", "stock selection only (no entry, stop or exit); it also needs sector indices", None),
    "J91-03": ("duplicate", "Kushal Varshney's Bollinger Band + Heikin Ashi alert candle (daily)", "SS-01"),
    "J91-04": ("incomplete", "no target or exit rule; it runs on option premium charts", None),
    "J92-01": ("blocked", "a paid indicator whose formula is not disclosed", None),
    "J92-02": ("incomplete", "the level formula is garbled and not disclosed; no target", None),
    "J93-01": ("blocked", "complete and checked, but an index book that reads the stock pool's 09:20 breadth: the desk's index "
               "pass reads only NIFTY and Bank Nifty and gives its books no pool context, so it would never trade (its code is "
               "kept in sj_w4.INACTIVE)", None),
    "J93-02": ("incomplete", "no stop; the Spider scan formula is not disclosed; the correction and its entry are not defined", None),
    "J93-04": ("incomplete", "the spread formulas that set the target and the stop are Spider's own and not disclosed", None),
    "J95-01": ("incomplete", "captions badly garbled: the scan, the entry trigger and the stop cannot be read", None),
    "J95-02": ("incomplete", "the Whisper transcript (large-v3-turbo, 6 Dec; 1225 words) reads the full gap (an open above the previous "
               "day's high or below its low, 08:46; partial gaps not traded, 04:10) and the entry (the first 15-minute candle's "
               "breakout: up buys, down sells, 06:14 / 07:44 / 09:25); no stop, target or exit is stated in it (04:22-04:52, "
               "after the 15-minute candle, is a repetition loop; the replaced small-model run had read 'the low is the stop "
               "for a buy, the high for a sell' at 04:35); not a duplicate of the desk's NJ-18 (a 0.3% gap, a different test)", None),
    "J95-03": ("incomplete", "the Whisper transcript (large-v3-turbo, 6 Dec; 1405 words) reads the method: at 9:45 open = low buys and "
               "open = high sells (00:37-00:54), not entered when the move from the open has already passed the stock's daily "
               "volatility on NSE's quote page (04:29), the target the rest of that move, kept small (09:14-09:44); no stop-loss "
               "is stated anywhere, and the stock list (NSE's live market page or his screener) is not named; not a duplicate "
               "(J46-03, J47-01 and J04-15 test open = high / low at 09:25-09:30 without the volatility test)", None),
    "J95-04": ("incomplete", "the Whisper transcript (large-v3-turbo, 6 Dec; 1245 words) reads the setup: an open = low stock (01:42) "
               "that rises above the VWAP between 9:15 and 10:15 and then has 1-2 candles opening above the VWAP and closing "
               "below it within the hour (03:05), a sell inferred from 'its possibility of falling hard increases' (06:00); no "
               "stop, target or exit can be read (loops at 04:35-05:35, 07:32, 08:55, 09:40)", None),
    "J96-02": ("duplicate", "the same hourly-candle VWAP method of the same channel", "J96-01"),
    "J96-03": ("duplicate", "the same hourly-candle VWAP method of the same channel", "J96-01"),
    "J97-01": ("concept", "principles only: the support / resistance tool, the entry, the stop and the exit are not given", None),
    "J97-02": ("incomplete", "no stop, no target or exit; the entry moment and the gap size are not defined", None),
    "J97-03": ("concept", "a stock-selection approach with examples: no stop, no exit, no defined entry trigger", None),
    "J99-01": ("blocked", "needs option open interest; no defined entry, stop or target either", None),
    "J100-01": ("concept", "a sector-based watchlist with no trade plan (and sector data the desk lacks)", None),
    "J100-05": ("concept", "eight one-example setups without settings or a definition of the signal", None),
}

READ_NOTES = {  # video: why it could not be read
    "aaO_6M3Wme8": "auto-captions almost entirely garbled (repeated filler words); read on 7 Dec from a Whisper (large-v3-turbo, "
                   "3523 words) transcript, readable apart from loops at 00:00 and 16:06: a scanner with no trade plan (J78-04 "
                   "concept)",
    "4EdMNULriAY": "the only caption track is a Hindi auto-caption of Kannada speech; read on 6 Dec from a Whisper (large-v3-turbo, "
                   "Kannada, 496 words) transcript that is mostly repetition loops (nearly all of 00:03-01:03, 01:46-05:48 and "
                   "06:49-10:49): only the pre-open selection and the market-direction rule can be read (J80-01 incomplete)",
    "wgXell9NkIM": "the only caption track is a 77-word English/Hindi auto-caption of Kannada speech",
    "jHvoMYDZaNI": "the only caption track is a Hindi auto-caption of Kannada speech",
    "b6v9G_Lxe8w": "the only caption track is a Hindi auto-caption of Kannada speech",
    "00LYL0ZBl7Q": "the only caption track is a 72-word English auto-caption of Telugu speech; read on 6 Dec from a Whisper "
                   "(large-v3-turbo, Telugu, 562 words) transcript that is mostly repetition loops: only the pre-market top "
                   "losers, NIFTY's gap and the first 15-minute candle's lines can be read (J85-02 incomplete)",
    "bHtumKTVYEo": "the only caption track is a 45-word English auto-caption of Telugu speech",
    "l1-_4dxHgPc": "the only caption track is a 65-word English auto-caption of Telugu speech",
    "8BSdZF11-EQ": "the only caption track is a 43-word English auto-caption of Malayalam speech, and the Whisper transcript (large-v3-turbo, 13 Dec, 213 words) is repeated garbled syllables (only word-like fragments such as 'long term', 'intraday trading' and 'sell', 02:00-07:00): no rule can be read",
    "wzDKaB7kt4E": "the only caption track is a 35-word English auto-caption of Malayalam speech",
    "T3UNt5JnLmk": "the only caption track is a 45-word English auto-caption of Malayalam speech",
    "PBaOts39-68": "the only caption track is a Hindi auto-caption of Tamil speech",
    "BCIrfHvpKpQ": "the only caption track is a Hindi auto-caption of Tamil speech",
    "ckYdsybF-xA": "the only caption track is a 17-word English auto-caption of Telugu speech; the Whisper transcript of 7 Dec "
                   "(large-v3-turbo, Telugu, 199 words) is repetition loops from start to end: only the word 'stock' can be read",
    "Ql894aa5HoI": "no captions; read on 6 Dec from a Whisper (large-v3-turbo, 1405 words) transcript that replaced the looping "
                   "small-model one in the same folder: readable apart from some garbled prices and the closing loop; the method "
                   "states no stop (J95-03 incomplete)",
    "5S8VAX44OX0": "no captions; read on 6 Dec from a Whisper (large-v3-turbo, 1245 words) transcript that replaced the 335-word "
                   "small-model loop: the setup is readable, with loops at 04:35-05:35, 07:32, 08:55 and 09:40; no stop, target "
                   "or exit can be read (J95-04 incomplete)",
    "aNMzA8H7ehA": "no captions; read on 6 Dec from a Whisper (large-v3-turbo, 5614 words) transcript, readable apart from loops at "
                   "00:30, 19:50, 27:50 and 41:03 and windows cut at about 200 characters (the gap-up number, 12:28): J78-03 "
                   "coded, its after-1 PM level read as the morning's high / low (the independent review, 6 Dec)",
    "Verfdhf3phU": "no captions; read on 7 Dec from a Whisper (large-v3-turbo, 4274 words) transcript, readable apart from loops at "
                   "08:57, 13:58, 21:06 and 26:38; the stop and his own target are pointed at on the chart (J81-04 incomplete)",
}

CHANNEL_NOTES = {  # channel key: what happened (pointer covered by study X / channel identity / nothing relevant ...)
    "abhishekkar": "pointer read (concept); three extras: one coded (J76-02), one duplicate of YT-01, one concept / incomplete",
    "strategicstocks": "pointer incomplete (garbled); extras _IiquET-V5o and VEXeIa0bJnY already covered (youtube_index_v2, "
                       "youtube_shortlist); one coded (J77-02), one incomplete (J77-04: garbled direction), one duplicate of NJ-01",
    "funtechni": "pointer incomplete (garbled scanner video); one coded (J78-02); the extra aNMzA8H7ehA (no captions) "
                 "transcribed on 6 Dec with large-v3-turbo: the gap scanner with the third 5-minute candle's break and a 1:2 "
                 "second trade, coded (J78-03); the extra aaO_6M3Wme8 (garbled captions) transcribed on 7 Dec: a trending-stock "
                 "EMA scanner with no trade plan (J78-04 concept); two coded (J78-02, J78-03)",
    "kingresearch": "pointer ATyrCCyJOhw has no captions: after two failed or looping Whisper runs it was re-transcribed on 6 Dec "
                    "with large-v3-turbo (5617 words; the stop passage re-decoded with beam search): the 9:25 setup coded "
                    "(J79-03), the 9:20 setup incomplete (J79-04: its stop is only on screen); QkRmburt_kg already covered "
                    "(youtube_index_v2); the extra ZMt6WRRgS9Y (no captions) transcribed on 6 Dec with large-v3-turbo: the "
                    "ULTA-PULTA 5%-day gap fade, coded with its two stated exits (J79-05 midpoint, J79-06 open to 15:15; "
                    "J79-07, 1:2.5 from his results sheet, incomplete); four coded (J79-01, J79-03, J79-05, J79-06)",
    "kannadasharemarket": "no channel of that exact name; taken as 'Share Market In Kannada' (UCB-tdHamLaiFFhBAgwkFI3w); every "
                          "caption track is a Hindi / English auto-caption of Kannada speech: nothing readable; the pointer "
                          "4EdMNULriAY, re-transcribed on 6 Dec with Whisper large-v3-turbo (Kannada), is mostly loops: its pre-open "
                          "NIFTY 50 selection and market-direction rule can be read, the signal, stop and target cannot (J80-01 "
                          "incomplete); the three extras stay unreadable",
    "tradingindia": "pointer blocked (delivery data); the EMA 9 / 55 video (no captions) re-transcribed on 6 Dec with Whisper "
                    "large-v3-turbo: entry and timeframe readable, the stop's place is not (J81-03 incomplete); the stock "
                    "selection + strategy video (no captions) transcribed on 7 Dec with large-v3-turbo: selection and entry "
                    "readable, the stop only pointed at on the chart (J81-04 incomplete); one concept",
    "intradayscreener": "nothing relevant: the channel has one upload (a broker-connection tutorial, D5A-nfjZ6aA); no pick",
    "equity2commodity": "pointer srBq9ig4ZWU found by a search of the owner's description (the channel id had no catalogue "
                        "match at first); r9rpXQSo-0E, tkF3HhDCJUg, 2WBqxz_AVAY, m_VULGtgca4 already covered "
                        "(youtube_index_v2, youtube_shortlist); every method incomplete or a concept",
    "prabhatsir": "taken as 'Nifty Trading by Prabhat Sir G' (UCcoVKo4n8Bb7MfEI7XLhM1Q): the registry's channel "
                  "(UCA71H00KgPQzwFIK5ps4zuw) posts only NIFTY predictions and gap BTST calls; one coded (J84-01)",
    "growwtelugu": "every caption track but one is an English auto-caption of Telugu speech (unreadable); one coded (J85-01); "
                   "the pointer 00LYL0ZBl7Q, re-transcribed on 6 Dec with Whisper large-v3-turbo (Telugu), is mostly loops: "
                   "J85-02 incomplete (the pre-market top losers, NIFTY's gap and the first 15-minute lines readable; the "
                   "side, trigger, stop and target not)",
    "growwmalayalam": "every caption track but one is an English auto-caption of Malayalam speech (unreadable); one coded (J86-01); the pointer 8BSdZF11-EQ's Whisper transcript (13 Dec) is repeated garbled syllables: still unreadable",
    "dhankannada": "pointer is the Kannada version of DH-02 (duplicate); bRC_IPcuhwI and 9NNyiNIPoVc already covered "
                   "(youtube_index_v2, Video Lab); two coded (J87-02, J87-03), one blocked",
    "alicebluetamil": "pointer cczyuBdMBeo already covered (youtube_index_v2); three extras read: incomplete, concept, blocked",
    "enrichmoneytamil": "Tamil webinars carry only Hindi auto-captions (unreadable); the English talk has no strategy",
    "sahi": "Hwq7wsAHjZo, A_NhFYH79Rs, jrwFRJsvTNI, ef63ihSDyeo, vfsP1kuxoX8 already covered (youtube_index_v2); pointer "
            "incomplete (volume profile); three coded (J90-02, J90-04, J90-05)",
    "primetechnicalindia": "two duplicates of Kushal Varshney's methods (SS-03, SS-01), one concept, one incomplete",
    "chartinkintraday": "pointer blocked (paid indicator); the other read incomplete; only two relevant uploads",
    "voiceoftraders": "Spider Software's channel; one coded (J93-03); J93-01 complete but blocked on the desk (it reads the "
                      "stock pool's breadth, which the index pass does not have); two incomplete (undisclosed Spider formulas)",
    "tradebrains": "pointer is beginner basics (no strategy); the channel's other uploads are investing, not intraday",
    "versatileashutosh": "three of the four picks have no captions: the pointer, read on 6 Dec from a Whisper large-v3-turbo "
                         "transcript, gives the 9:45 open = low buy / open = high sell with a daily-volatility test and target but "
                         "no stop (J95-03 incomplete; not a duplicate of the desk's or list J's open = high / low methods); the "
                         "open = low + VWAP video (large-v3-turbo, 6 Dec) gives its sell setup but no stop, target or exit (J95-04 "
                         "incomplete); the gap video (large-v3-turbo, 6 Dec) gives the full-gap test and the first 15-minute "
                         "candle's breakout but no stop, target or exit (J95-02 incomplete); the fourth has garbled captions (J95-01 "
                         "incomplete)",
    "scientificinvestor": "taken as UC3fCwNGl9x6Y42tUYvO_-WQ: the registry's pick (UCb6TDFFLa8sxkQHNpa227GQ) is an XRP / crypto "
                          "channel; two coded (J96-01, J96-04), two duplicates of J96-01",
    "malkansview": "kVIvcn7T44o, LJkYLhAputg, _ELz9v7gsTo, 4uEldVfgudg, v5hoPMN2RP0 already covered (youtube_shortlist, "
                   "youtube_index_v2, Video Lab); the pointer has no captions (Whisper) and is coded (J97-04)",
    "anantladha": "pointer g0xJhdy4asQ already covered (youtube_intraday4, Video Lab); three extras coded (J98-01, J98-02, J98-03)",
    "sharemarketmarathi": "taken as 'Share Market Marathi' (UCRPoTZFI1W7SXRN_qzhv5vQ: OI + price action, as the owner's "
                          "description); the Bharti channel (UChvmhjqojqEM9AuawMWWgVg) rejected; no catalogue, only the pointer "
                          "known; blocked (option OI)",
    "stockmarkettelugu": "taken as UCBCWqMSFoEZH66obszZwYFQ; the pointer is an unreadable Telugu auto-caption (its Whisper "
                         "large-v3-turbo transcript of 7 Dec is repetition loops throughout); three extras read, "
                         "two methods coded from one of them (J100-03, J100-04) and one from another (J100-02)",
}
