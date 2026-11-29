"""World Market Info (BTC) - strategy research cards (28 Nov 2026).

A card records a strategy as its source states it, rule by rule, each rule labelled:
  stated      - explicitly stated by the source (with the timestamp where it is said)
  inferred    - inferred from what the source says or shows (with the timestamp it is inferred from)
  proposed    - proposed by the researcher, never attributed to the creator (only in researcher variants, or to
                make a card testable; always marked by='researcher')
  unspecified - the source does not say; left empty rather than guessed
The creator's own reported results are kept as creator claims. A researcher variant is a separate card that names
its parent; a rule it changes is labelled proposed. Lifecycle: no card here has been evaluated - no experiment has
been run for any of them, so none can be 'evaluated' or a 'paper_candidate'. Live trading is outside this module."""

import kb_videos

R = {"status": "reviewed", "verified_at": "2026-11-28", "by": "researcher (World Market Info build)"}
SEG = {(v["video_id"], int(s["start_s"])): s for v in kb_videos.VIDEOS for s in v.get("segments") or []}
DELTA_COSTS = ("Delta India BTCUSD: taker 0.05% (maker 0.02%) of notional + 18% GST on each fill, 2 bp slippage a "
               "side, and funding at 00:00/08:00/16:00 UTC while a position is open; fees re-read from the instrument "
               "metadata at test time, never hard-coded")


def ts(s):
    p = [int(x) for x in s.split(":")]
    return p[0] * 60 + p[1] if len(p) == 2 else p[0] * 3600 + p[1] * 60 + p[2]


def _ref(vid, at):
    return {"source_id": f"yt.{vid}", "locator": at, "at_s": ts(at)}


def S(vid, at, value, note=None):          # stated by the source
    d = {"value": value, "label": "stated", "source_ref": _ref(vid, at)}
    if note:
        d["note"] = note
    return d


def I(vid, at, value, note):               # inferred from the source (the note says from what)
    return {"value": value, "label": "inferred", "source_ref": _ref(vid, at), "note": note}


def P(value, note, changed=False):         # proposed by the researcher
    d = {"value": value, "label": "proposed", "by": "researcher", "note": note}
    if changed:
        d["changed"] = True
    return d


def U(note=None):                          # unspecified
    d = {"label": "unspecified"}
    if note:
        d["note"] = note
    return d


def W(vid, at):                            # a verbatim quote: the stored, transcript-checked segment
    s = SEG[(vid, ts(at))]
    d = {"source_id": f"yt.{vid}", "locator": at, "at_s": ts(at), "text": s["text"]}
    if s.get("translation"):
        d["translation"] = s["translation"]
    if s.get("note"):
        d["note"] = s["note"]
    return d


RULES = ("regime_filter", "entry", "entry_timing", "order_type", "stop", "target", "exit", "sizing", "max_hold",
         "reentry", "no_trade", "costs")


def card(id, name, family, technique, instrument, venue, direction, timeframes, lifecycle, sources, testability,
         normalized, rules, indicators=(), wording=(), missing=(), ambiguities=(), creator_results=None, risks=(),
         chart_dependent=False, parent=None, delta_fit=None, lifecycle_note=None, tags=(), version=1):
    d = {"id": f"card.{id}", "asset": "BTC", "name": name, "family": family, "technique": f"tec.{technique}",
         "card_version": version, "instrument": instrument, "venue": venue, "direction": direction,
         "timeframes": list(timeframes), "lifecycle": lifecycle, "lifecycle_note": lifecycle_note,
         "sources": [{"source_id": s if s.startswith(("yt.", "src.")) else f"yt.{s}", "locator": "transcript"}
                     for s in sources],
         "testability": testability, "normalized": normalized, "indicators": list(indicators),
         "original_wording": list(wording), "missing": list(missing), "ambiguities": list(ambiguities),
         "creator_results": creator_results, "risks": list(risks), "chart_dependent": chart_dependent,
         "delta_fit": delta_fit, "validation": {"experiments": [], "status": "not evaluated"}, "tags": list(tags),
         "review": R}
    unknown = set(rules) - set(RULES)
    if unknown:
        raise ValueError(f"{id}: unknown rule keys {unknown}")
    for k in RULES:
        d[k] = rules.get(k, U())

    def said(k):
        r = d[k]
        return f"{r['value']} ({r['label']})" if r.get("value") else "unspecified"
    d["summary"] = f"Entry: {said('entry')}. Stop: {said('stop')}. Target: {said('target')}. Exit: {said('exit')}."
    if parent:
        d["is_variant"] = True
        d["parent"] = f"card.{parent}"
    return {k: v for k, v in d.items() if v is not None}


def result(vid, at, text):
    return {"label": "creator_claim", "text": text, "source_ref": _ref(vid, at),
            "note": "the creator's own reported result: not reproduced here"}


V = "r7gzyEnPTwg"
CARDS = [
    # 1-2 ------------------------------------------------------------------------------------------------------
    card("donchian-50-40-weekly", "Donchian 50-week breakout with a 40-week exit (stocks)", "trend following / breakout",
         "trend-following-channels", "US stocks (Russell 1000 constituents)", "not stated (US equities)", "long", ["1w"],
         "extracted", [V], "not on this module: the source trades US stocks; see the BTC researcher variant",
         {"bar": "1w", "universe": "Russell 1000 (survivorship handling unknown)",
          "filter": "index_close > sma(index_close, 100)", "long_entry": "close > highest(high, 50)[1]; buy next open",
          "exit": "close < lowest(low, 40)[1]; sell next open", "size": "5% of equity, at most 20 positions",
          "unresolved": ["ranking when more than 20 stocks qualify", "costs and slippage", "test period"]},
         {"regime_filter": S(V, "02:12", "trade only while the index is above its 100-week moving average"),
          "entry": S(V, "02:58", "a weekly close above the 50-week high"),
          "entry_timing": S(V, "02:58", "at the following Monday's open"),
          "order_type": I(V, "02:58", "market order at the open", "'at the open' implies a market order"),
          "stop": U("no protective stop besides the 40-week-low exit"),
          "target": I(V, "02:58", "none", "the only exit is the 40-week-low close"),
          "exit": S(V, "02:58", "a weekly close below the 40-week low"),
          "sizing": S(V, "02:58", "5% of the portfolio a position, at most 20 positions"),
          "no_trade": I(V, "02:12", "no new entries while the index is below its 100-week moving average",
                        "the regime filter read as a no-trade rule"),
          "costs": U("costs and slippage are not stated")},
         indicators=[{"name": "Donchian high", **S(V, "02:58", "50 weeks")},
                     {"name": "Donchian low", **S(V, "02:58", "40 weeks")},
                     {"name": "Simple moving average (index)", **S(V, "02:12", "100 weeks")}],
         wording=[W(V, "00:46"), W(V, "02:58"), W(V, "05:52")],
         missing=["the ranking rule when more stocks qualify than positions (cut off in the video)",
                  "the test period, costs and survivorship handling"],
         creator_results=result(V, "00:46", "about 600 trades: average profit over 62%, average loss under 12%, win "
                                            "rate just under 49%; considerable drawdowns at a monthly level"),
         risks=["long losing streaks between rare large winners", "survivorship bias if delisted stocks are missing"],
         tags=["donchian", "trend following", "stocks"]),
    card("donchian-50-40-btc-daily", "Donchian breakout on Delta BTCUSD, daily (researcher variant)",
         "trend following / breakout", "trend-following-channels", "BTCUSD perpetual", "Delta India", "long", ["1d"],
         "backtest_ready", [V, "src.delta-market-data-api"],
         "testable on Delta's own hourly bars aggregated to UTC days (liquid from 23 Mar 2024); not evaluated",
         {"bar": "1d (UTC)", "filter": "close > sma(close, 100)", "long_entry": "close > highest(high, 50)[1]; buy next open",
          "exit": "close < lowest(low, 40)[1]; sell next open", "size": "1x equity notional, one position",
          "costs": "Delta fees + GST + 2 bp slippage + funding", "unresolved": []},
         {"regime_filter": P("BTC's own close above its 100-day simple moving average",
                             "the source filters on an index's 100-week average; a single-instrument daily version",
                             changed=True),
          "entry": P("a daily close above the prior 50-day high",
                     "50 weeks in the source: Delta's liquid BTCUSD history (from Mar 2024) holds about 140 weekly bars, too "
                     "few for a 100-week filter plus a 50-week channel", changed=True),
          "entry_timing": P("the next UTC day's open", "the weekly 'following Monday open' mapped to daily bars",
                            changed=True),
          "order_type": P("market order (taker fee)", "as the source's open entry"),
          "stop": P("none besides the channel exit, as in the source", "kept from the parent"),
          "target": P("none", "kept from the parent"),
          "exit": P("a daily close below the prior 40-day low", "40 weeks in the source", changed=True),
          "sizing": P("one position at 1x equity notional (single instrument)",
                      "the source's 5%-of-portfolio rule assumes 20 stocks", changed=True),
          "max_hold": P("none", "trend following holds until the exit"),
          "reentry": P("allowed on the next entry signal", "not addressed by the source"),
          "no_trade": P("no new entries while the regime filter is off", "as the parent"),
          "costs": P(DELTA_COSTS, "the venue's current fee card and funding schedule")},
         wording=[W(V, "02:58")],
         ambiguities=["a 1x-notional long pays or receives funding every 8 hours: holding periods of weeks make "
                      "funding a material cost"],
         risks=["one market period only (2024-2026)", "few trades: a daily trend system gives a handful a year"],
         parent="donchian-50-40-weekly",
         delta_fit={"data": "available (BTCUSD 1h, liquid from 23 Mar 2024 -> daily)", "fees": "small relative to trend moves",
                    "funding": "material for multi-week holds"},
         tags=["donchian", "variant", "delta"]),
    # 3 ----------------------------------------------------------------------------------------------------------
    card("momentum-candle-breakout", "Momentum-candle breakout with a Chandelier exit (TradingLab)", "breakout",
         "range-breakout-confirmation", "any market (charts shown; not BTC-specific)", "not stated", "both",
         ["unspecified"], "needs_clarification", ["ZudTPpJCbbA"],
         "testable once 'several touches', 'most of the body' and the timeframe have numbers",
         {"bar": "<unspecified>", "level": "support/resistance with >= <n> touches", "long_entry":
          "close > level and (close - max(open, level)) / (close - open) >= <body fraction>, or 3 closes > level",
          "stop": "just below the level", "target_1": "1.5R for half", "trail": "Chandelier Exit (ATR x 2)",
          "unresolved": ["touch count", "body fraction", "timeframe", "ATR length"]},
         {"entry": S("ZudTPpJCbbA", "03:27", "count a breakout only when most of the candle's body closes beyond a level "
                                             "with several touches, or three candles in a row close beyond it"),
          "regime_filter": S("ZudTPpJCbbA", "02:06", "levels with several touches (the more the better)"),
          "entry_timing": S("ZudTPpJCbbA", "04:48", "at the close of the momentum candle"),
          "order_type": I("ZudTPpJCbbA", "04:48", "market order at the candle close", "'enter at the close'"),
          "stop": S("ZudTPpJCbbA", "04:48", "just below the broken level (above it for a short)"),
          "target": S("ZudTPpJCbbA", "06:00", "take half the position at 1.5R"),
          "exit": S("ZudTPpJCbbA", "06:00", "move the stop to the first target; exit the rest when the Chandelier Exit "
                                            "(ATR x 2) changes colour"),
          "costs": U("not stated")},
         indicators=[{"name": "Chandelier Exit",
                      **S("ZudTPpJCbbA", "06:00", "ATR multiplier 2 (ATR length not given)")}],
         wording=[W("ZudTPpJCbbA", "03:41"), W("ZudTPpJCbbA", "05:04"), W("ZudTPpJCbbA", "06:30")],
         missing=["the timeframe", "how much of the body is 'the majority'", "the Chandelier ATR length",
                  "how levels are drawn (by eye on the chart)"],
         chart_dependent=True, tags=["breakout", "false breakout", "chandelier"]),
    # 4-5 ----------------------------------------------------------------------------------------------------------
    card("bb30-rsi13-reversion", "Bollinger (30, 2) + RSI (13) reversion (TradingLab)", "mean reversion",
         "band-mean-reversion", "any market (not BTC-specific)", "not stated", "both", ["unspecified"],
         "needs_clarification", ["pCmJ8wsAS_w"], "testable once a stop and a timeframe are chosen (researcher variant)",
         {"bar": "<unspecified>", "long_entry": "close < bb_lower(30, 2) and rsi(13) < 25",
          "short_entry": "close > bb_upper(30, 2) and rsi(13) > 75", "target": "bb_middle(30)", "stop": "<unspecified>",
          "unresolved": ["stop", "timeframe", "entry at touch or close"]},
         {"entry": S("pCmJ8wsAS_w", "03:30", "long only below the lower band with RSI under 25; short only above the upper "
                                             "band with RSI over 75"),
          "entry_timing": U("whether at the touch or at the close is not said"),
          "stop": U("no stop-loss rule"),
          "target": I("pCmJ8wsAS_w", "02:45", "the middle band (the average)", "described as price returning to the mean"),
          "exit": I("pCmJ8wsAS_w", "02:45", "at the middle band", "the target is the only exit described"),
          "no_trade": U("the source says the strategy fails when the market moves sideways, without defining it"),
          "costs": U("not stated")},
         indicators=[{"name": "Bollinger Bands", **S("pCmJ8wsAS_w", "01:02", "length 30, 2 standard deviations")},
                     {"name": "RSI", **S("pCmJ8wsAS_w", "01:02", "length 13; 25/75 used for entries")}],
         wording=[W("pCmJ8wsAS_w", "02:49"), W("pCmJ8wsAS_w", "03:30"), W("pCmJ8wsAS_w", "04:17")],
         missing=["a stop-loss", "the timeframe", "an objective definition of 'sideways'"],
         ambiguities=["the usual expectation is that reversion fails in strong trends, not in sideways markets (see "
                      "clm.bb-rsi-sideways)"],
         tags=["bollinger", "rsi", "mean reversion"]),
    card("keltner-rsi-reversion", "Keltner + RSI reversion, 0.4% stop, 3.5R target (Quant Trading Strategy)",
         "mean reversion", "band-mean-reversion", "BTC (177 trades; venue not spoken)", "not stated", "both",
         ["unspecified"], "needs_clarification", ["nFv97OxfM1A"],
         "not testable as published: the indicator settings, timeframe and data venue are on screen only",
         {"long_entry": "low <= keltner_lower(<len>, <mult>) and rsi(<len>) < <low>", "stop": "0.4%", "target": "3.5R",
          "risk": "2% of equity", "unresolved": ["Keltner length/multiplier", "RSI length/thresholds", "timeframe"]},
         {"entry": S("nFv97OxfM1A", "00:45", "price touches a Keltner band while RSI is in an extreme zone: fade back "
                                             "toward the mean"),
          "stop": S("nFv97OxfM1A", "00:45", "0.4% from entry"),
          "target": S("nFv97OxfM1A", "00:45", "3.5R"),
          "exit": I("nFv97OxfM1A", "00:45", "at the stop or the target", "no other exit is described"),
          "sizing": S("nFv97OxfM1A", "00:45", "2% of equity at risk a trade"),
          "costs": U("not spoken")},
         indicators=[{"name": "Keltner Channel", **U("length and multiplier not spoken")},
                     {"name": "RSI", **U("length and thresholds not spoken")}],
         wording=[W("nFv97OxfM1A", "00:47")],
         missing=["Keltner and RSI settings", "the timeframe", "the data venue", "the results (shown in a table that "
                  "was not inspected)"],
         creator_results=result("nFv97OxfM1A", "00:47", "177 bitcoin trades (the results table is visual only and was "
                                                        "not inspected)"),
         delta_fit={"fees": "a 0.4% stop against a 0.118% taker round trip: fees are about 30% of the risk on every trade"},
         chart_dependent=True, tags=["keltner", "rsi", "mean reversion"]),
    # 6 ----------------------------------------------------------------------------------------------------------
    card("supertrend-sar-delta", "Supertrend stop-and-reverse on Delta BTC (Saketh Ramakrishna)", "trend following",
         "trend-following-channels", "BTCUSD (Delta India data, per the creator)", "Delta India (the creator's data)",
         "both", ["4h", "30m"], "needs_clarification", ["JJ4xlhsj2b4"],
         "testable on Delta bars once the Supertrend period and multiplier are taken from the creator's linked code",
         {"bar": "4h | 30m", "signal": "supertrend(<period>, <mult>) flips", "position": "always in: long on green, short on red",
          "unresolved": ["Supertrend period and multiplier"]},
         {"entry": S("JJ4xlhsj2b4", "02:14", "long at the close of the candle where Supertrend turns green; reverse to "
                                             "short where it turns red"),
          "entry_timing": S("JJ4xlhsj2b4", "02:24", "when the signal candle closes"),
          "stop": I("JJ4xlhsj2b4", "02:14", "none besides the reversal", "stop-and-reverse: the opposite flip closes"),
          "target": I("JJ4xlhsj2b4", "02:14", "none", "always in the market"),
          "exit": S("JJ4xlhsj2b4", "02:14", "the opposite signal reverses the position"),
          "costs": U("P&L in points: no fees, funding or slippage")},
         indicators=[{"name": "Supertrend", **U("period and multiplier are in the linked code, not spoken")}],
         wording=[W("JJ4xlhsj2b4", "02:24"), W("JJ4xlhsj2b4", "10:59"), W("JJ4xlhsj2b4", "13:22")],
         missing=["Supertrend settings", "fees, funding and slippage"],
         creator_results=result("JJ4xlhsj2b4", "13:22", "about +5,000 points on 4-hour bars; about -16,000 points over "
                                                        "469 trades on 30-minute bars; before fees"),
         delta_fit={"data": "available (the same venue)", "fees": "469 round trips at taker rates add about 55% of one "
                                                                  "notional in fees"},
         tags=["supertrend", "stop and reverse", "delta"]),
    # 7-8 ----------------------------------------------------------------------------------------------------------
    card("atr-expansion-1h", "ATR-expansion candle on BTC 1h (Trading Uncovered)", "volatility breakout",
         "volatility-expansion", "BTC (venue not named)", "not stated", "both", ["1h"], "research_ready",
         ["r-0gpBTHAKo"], "rules complete except sizing and costs; see the Delta researcher variant",
         {"bar": "1h", "signal": "high - low >= 1.5 * atr(14)", "long_entry": "signal and close > open; buy at close",
          "short_entry": "signal and close < open; sell at close", "stop": "1 * atr(14)", "target": "2 * atr(14)",
          "unresolved": ["position size", "costs"]},
         {"entry": S("r-0gpBTHAKo", "01:26", "a candle whose range is at least 1.5 x ATR(14): buy if it is green, sell if "
                                             "it is red", note="direction from 02:10"),
          "entry_timing": S("r-0gpBTHAKo", "02:10", "at the trigger candle's close"),
          "order_type": I("r-0gpBTHAKo", "02:10", "market order at the close", "'buy at the close'"),
          "stop": S("r-0gpBTHAKo", "02:50", "1 x ATR from entry"),
          "target": S("r-0gpBTHAKo", "02:50", "2 x ATR from entry"),
          "exit": I("r-0gpBTHAKo", "02:50", "at the stop or the target", "no other exit is described"),
          "sizing": U("only the $10,000 starting account is given"),
          "costs": U("fees, funding and slippage are not stated")},
         indicators=[{"name": "ATR", **S("r-0gpBTHAKo", "01:26", "length 14; trigger 1.5 x ATR")}],
         wording=[W("r-0gpBTHAKo", "03:41"), W("r-0gpBTHAKo", "05:02")],
         missing=["position size", "fees, funding and slippage", "the data venue"],
         creator_results=result("r-0gpBTHAKo", "05:02", "1 Jan - 1 Sep 2026: $10,000 to $10,292, win rate 37%, max "
                                                        "drawdown 119 (units as spoken)"),
         tags=["atr", "volatility", "breakout"]),
    card("atr-expansion-1h-delta", "ATR-expansion candle on Delta BTCUSD 1h with fixed risk (researcher variant)",
         "volatility breakout", "volatility-expansion", "BTCUSD perpetual", "Delta India", "both", ["1h"],
         "backtest_ready", ["r-0gpBTHAKo", "src.delta-market-data-api"],
         "testable on Delta's hourly bars (liquid from 23 Mar 2024) with costs; not evaluated",
         {"bar": "1h (UTC)", "signal": "high - low >= 1.5 * atr(14)", "entry": "next bar open in the candle's direction",
          "stop": "1 * atr(14)", "target": "2 * atr(14)", "size": "contracts = floor(0.01 * equity / (stop_usd * 0.001))",
          "costs": "Delta fees + GST + 2 bp slippage + funding", "unresolved": []},
         {"entry": S("r-0gpBTHAKo", "01:26", "a candle whose range is at least 1.5 x ATR(14): buy if green, sell if red"),
          "entry_timing": P("the next hourly bar's open", "a replay cannot trade at the close it measures; the source's "
                                                         "'at the close' is filled at the next open", changed=True),
          "order_type": P("market order (taker fee)", "as the source"),
          "stop": S("r-0gpBTHAKo", "02:50", "1 x ATR from entry"),
          "target": S("r-0gpBTHAKo", "02:50", "2 x ATR from entry"),
          "exit": P("at the stop or the target; stops on the mark price", "the trigger price is the venue's choice",
                    changed=True),
          "sizing": P("1% of equity at risk: whole contracts of 0.001 BTC", "the source gives only the account size",
                      changed=True),
          "max_hold": P("none", "not addressed"), "reentry": P("one position at a time", "not addressed"),
          "costs": P(DELTA_COSTS, "the venue's current fee card")},
         indicators=[{"name": "ATR", **S("r-0gpBTHAKo", "01:26", "length 14; trigger 1.5 x ATR")}],
         wording=[W("r-0gpBTHAKo", "05:02")],
         risks=["about 400 trades in eight months: costs decide the result (clm.atr-expansion-fee-gap)"],
         parent="atr-expansion-1h", delta_fit={"data": "available", "fees": "decisive at this trade count"},
         tags=["atr", "variant", "delta"]),
    # 9 ----------------------------------------------------------------------------------------------------------
    card("bb-rsi-adx-mtf", "Bollinger reversion with 4h RSI and ADX filters (Quant Tactics, tested on NEAR)",
         "mean reversion", "band-mean-reversion", "NEAR perpetual futures (the creator's test), not BTC", "not stated",
         "both", ["1h", "4h"], "needs_clarification", ["c9-SIpy3dEw"],
         "not testable as published: the optimised band and ATR settings are on screen only",
         {"bar": "1h with 4h filters", "filter_long": "rsi_4h > 55 and adx_1h > 20 and adx_4h > 25",
          "filter_short": "rsi_4h < 45 and adx filters", "long_entry": "close_1h < bb_lower(<len>, <dev>); enter next bar",
          "stop": "signal_low - 4.5 * atr(<len>)", "exit": "close > bb_upper", "unresolved": ["band settings", "ATR length"]},
         {"regime_filter": S("c9-SIpy3dEw", "02:05", "longs only if the 4-hour RSI is above 55, shorts only below 45; ADX "
                                                     "above 20 on 1 hour and above 25 on 4 hours", note="ADX at 03:26"),
          "entry": S("c9-SIpy3dEw", "03:26", "long on a 1-hour close below the lower Bollinger band",
                     note="the short side mirrors it by inference"),
          "entry_timing": S("c9-SIpy3dEw", "03:26", "on the candle after the signal close"),
          "stop": S("c9-SIpy3dEw", "04:06", "the signal candle's low minus 4.5 x ATR"),
          "target": I("c9-SIpy3dEw", "04:06", "none besides the band exit", "only the band exit is described"),
          "exit": S("c9-SIpy3dEw", "04:06", "on a close above the upper band"),
          "costs": U("not stated")},
         indicators=[{"name": "RSI (4h)", **S("c9-SIpy3dEw", "02:05", "55 / 45")},
                     {"name": "ADX", **S("c9-SIpy3dEw", "03:26", "20 (1h), 25 (4h)")},
                     {"name": "Bollinger Bands", **U("optimised settings on screen only")},
                     {"name": "ATR", **S("c9-SIpy3dEw", "04:06", "stop multiplier 4.5")}],
         wording=[W("c9-SIpy3dEw", "02:57"), W("c9-SIpy3dEw", "05:27"), W("c9-SIpy3dEw", "06:15")],
         missing=["band and ATR settings", "fees", "a BTC test"],
         creator_results=result("c9-SIpy3dEw", "06:15", "an optimised 1-hour backtest on NEAR perpetuals over the past year "
                                                        "with 4 months held out ('179% profit' in the title)"),
         risks=["parameters optimised on another coin"], chart_dependent=True, tags=["bollinger", "adx", "rsi"]),
    # 10-11 --------------------------------------------------------------------------------------------------------
    card("golden-hours-orb", "First 15-minute range of the 1:30 PM IST session (Neeraj Joshi, Hindi)",
         "session breakout", "session-opening-range", "crypto (BTC charts)", "not stated", "both", ["15m", "5m"],
         "needs_clarification", ["t_y7c4xsBlM"],
         "testable once the stop buffer, both-sides rule and daylight-saving anchor are fixed (see the variant)",
         {"session": "13:30 IST (winter)", "range": "first 15-minute candle high/low", "bar": "5m",
          "long_entry": "close > range_high", "short_entry": "close < range_low", "stop": "beyond the opposite side + <buffer>",
          "target": "2R (sometimes 3R)", "unresolved": ["stop buffer", "both sides breaking", "summer-time anchor"]},
         {"regime_filter": S("t_y7c4xsBlM", "07:07", "trade in the golden hours (IST): 1:45-2:45 PM, 6:45-7:45 PM, and from "
                                                     "8:45 PM", note="winter times"),
          "no_trade": S("t_y7c4xsBlM", "05:36", "skip the first 15 minutes after a session opens"),
          "entry": S("t_y7c4xsBlM", "15:06", "on 5-minute bars, buy a close above the first 15-minute candle's high (of the "
                                             "1:30 PM IST session), short a close below its low", note="range at 14:24"),
          "entry_timing": S("t_y7c4xsBlM", "15:06", "at the close of the 5-minute candle beyond the range"),
          "stop": S("t_y7c4xsBlM", "15:51", "just beyond the other side of the range"),
          "target": S("t_y7c4xsBlM", "15:51", "1:2 (sometimes 1:3)"),
          "exit": I("t_y7c4xsBlM", "15:51", "at the stop or the target", "no other exit is described"),
          "costs": U("not stated")},
         wording=[W("t_y7c4xsBlM", "05:36"), W("t_y7c4xsBlM", "15:26"), W("t_y7c4xsBlM", "15:56"), W("t_y7c4xsBlM", "07:13")],
         missing=["the IST times are winter times: London and New York daylight saving shift them by an hour",
                  "'just beyond' is not quantified", "no rule for both sides breaking", "the 'backtest' covers about "
                                                                                       "12 days"],
         tags=["orb", "sessions", "hindi"]),
    card("golden-hours-orb-london", "London-open 15-minute range on Delta BTCUSD (researcher variant)",
         "session breakout", "session-opening-range", "BTCUSD perpetual", "Delta India", "both", ["15m", "5m"],
         "backtest_ready", ["t_y7c4xsBlM", "src.delta-market-data-api"],
         "testable on Delta 1-minute bars; this module keeps 30 days of them, about 30 sessions - too few for a "
         "conclusion; not evaluated",
         {"session": "08:00 Europe/London (08:00 UTC in winter, 07:00 UTC in summer)", "range": "first 15 minutes",
          "bar": "5m from 1m", "entry": "first 5m close beyond the range; next 1m open", "stop": "opposite side +/- 0.5 USD",
          "target": "2R", "flat_by": "16:00 UTC", "size": "1% risk", "unresolved": []},
         {"regime_filter": P("trade only the London-open range; one session a day", "the source lists three windows; one "
                                                                                   "pinned session keeps the test simple",
                             changed=True),
          "entry": P("the first 15 minutes from 08:00 Europe/London; a 5-minute close beyond the range",
                     "the source's 1:30 PM IST is the London open in winter; anchoring to London keeps it right in "
                     "summer", changed=True),
          "entry_timing": P("the next 1-minute bar's open after the 5-minute close", "replays fill after the close",
                            changed=True),
          "order_type": P("market order (taker fee)", "a close-confirmed entry"),
          "stop": P("one tick (0.5 USD) beyond the opposite side of the range", "the source's 'just beyond'",
                    changed=True),
          "target": S("t_y7c4xsBlM", "15:51", "1:2"),
          "exit": P("at the stop, the target or 16:00 UTC, whichever comes first",
                    "flat before the 16:00 UTC funding snapshot", changed=True),
          "sizing": P("1% of equity at risk, whole contracts", "not addressed by the source", changed=True),
          "max_hold": P("until 16:00 UTC", "see exit"),
          "reentry": P("first break only; no trade if both sides break before an entry", "not addressed", changed=True),
          "no_trade": P("skip the session if the range is wider than 1.5% of price", "a researcher's guard against "
                                                                                    "event days", changed=True),
          "costs": P(DELTA_COSTS, "the venue's current fee card")},
         wording=[W("t_y7c4xsBlM", "15:26")],
         risks=["the pre-registered session test of this project found ORB edges below costs after 2021 "
                "(clm.orb-crypto-disputed)"],
         parent="golden-hours-orb",
         delta_fit={"data": "partial (1m rolling 30 days)", "fees": "a 0.118% round trip against a short-range target",
                    "funding": "avoided by the 16:00 UTC exit"},
         tags=["orb", "london open", "variant", "delta"]),
    # 12 ---------------------------------------------------------------------------------------------------------
    card("champion-value-area-engulfing", "Value-area break + low-effort engulfing (Trading With Sidhant's replication)",
         "levels / confluence", "vwap-and-profile-levels", "BTC (the creator's replication)", "not stated", "both",
         ["15m"], "needs_clarification", ["alB20VpBk_A"],
         "partly testable: a true session volume profile needs intrabar volume by price, which this module does not store",
         {"bar": "15m", "levels": "session value area (Asia 05:30-14:30 IST, London 13:30-22:30 IST)",
          "trigger": "after the value area breaks: engulfing candle with volume < sma(volume, 20)",
          "entry": "close", "stop": "candle low/high", "target": "2R", "unresolved": ["value-area %", "engulfing size",
                                                                                     "'trending'"]},
         {"regime_filter": S("alB20VpBk_A", "06:11", "trade only in trending markets, not flat ones"),
          "entry": S("alB20VpBk_A", "11:48", "after the session value area breaks, a 'low-effort' engulfing candle (volume "
                                             "below its 20-period average)", note="sessions at 07:32"),
          "entry_timing": S("alB20VpBk_A", "13:27", "at the candle's close"),
          "stop": S("alB20VpBk_A", "13:27", "at the candle's low (long) / high (short)"),
          "target": S("alB20VpBk_A", "13:27", "2R"),
          "exit": I("alB20VpBk_A", "13:27", "at the stop or the target", "no other exit is described"),
          "costs": U("fees are included in the creator's net result, rate not stated")},
         indicators=[{"name": "Volume moving average", **S("alB20VpBk_A", "11:48", "20 periods")},
                     {"name": "Session volume profile (value area)", **U("the value-area percentage is not stated")}],
         wording=[W("alB20VpBk_A", "00:16"), W("alB20VpBk_A", "13:27")],
         missing=["the engulfing size threshold ('a difference of 6' on NASDAQ, translated by the creator to about $20 on "
                  "BTC)", "the full 142-trade table (behind a paid club)", "a definition of 'trending'"],
         creator_results=result("alB20VpBk_A", "00:16", "a three-year BTC replication: 142 trades, net loss after fees"),
         chart_dependent=True, tags=["volume profile", "engulfing", "hindi"]),
    # 13 ---------------------------------------------------------------------------------------------------------
    card("cash-and-carry-dated", "Cash and carry with dated futures (Deribit)", "carry / relative value", "cash-and-carry",
         "BTC spot + a BTC dated future", "Deribit", "both", ["until expiry"], "extracted", ["Udi8iWZAVg0"],
         "not testable on the configured venue: Delta India listed no live dated futures on 28 Nov 2026, and Deribit data "
         "is not collected",
         {"legs": "long spot, short dated future (same amount)", "open": "premium high", "close": "premium converged or "
          "zero before expiry", "roll": "to the next expiry when its premium is attractive",
          "unresolved": ["minimum premium", "costs"]},
         {"entry": S("Udi8iWZAVg0", "00:48", "buy spot BTC and short the same amount of a dated future trading at a premium"),
          "entry_timing": S("Udi8iWZAVg0", "02:15", "when the futures premium is high (the chart's peaks)"),
          "stop": U("no loss stop: the risk sits in the short leg's margin"),
          "target": I("Udi8iWZAVg0", "03:47", "the premium, which tends to zero at expiry", "the convergence explanation"),
          "exit": S("Udi8iWZAVg0", "03:47", "close when the spot-futures difference has fallen; close early if the "
                                            "premium reaches zero well before expiry", note="early close at 09:26"),
          "sizing": S("Udi8iWZAVg0", "07:58", "do not use the maximum leverage on the short leg; keep its liquidation "
                                              "price far away (about 50% above)"),
          "max_hold": I("Udi8iWZAVg0", "03:47", "until expiry at most", "the future expires"),
          "reentry": S("Udi8iWZAVg0", "10:49", "roll the short to the next contract when its premium is attractive"),
          "no_trade": I("Udi8iWZAVg0", "02:15", "no trade when the future does not trade at a premium",
                        "the entry needs a premium"),
          "costs": U("exchange fees and funding of the collateral are not costed")},
         wording=[W("Udi8iWZAVg0", "00:48"), W("Udi8iWZAVg0", "01:29"), W("Udi8iWZAVg0", "09:33"), W("Udi8iWZAVg0", "07:58")],
         missing=["a minimum premium (only 'a nice premium')", "fees and collateral costs"],
         risks=["the premium can turn negative in fast crashes before expiry", "venue and margin risk on the short leg"],
         delta_fit={"availability": "no dated futures on Delta India (28 Nov 2026); BTC_INR spot is INR-quoted while "
                                    "the perpetual settles in USD"},
         tags=["basis", "carry", "deribit"]),
    # 14-15 --------------------------------------------------------------------------------------------------------
    card("funding-crowding-filter", "Funding and open interest as a crowding warning (Trade Pro, Krown, TradingView)",
         "positioning filter", "funding-crowding-filter", "BTC perpetuals", "not stated (several venues shown)", "both",
         ["1h", "1d"], "needs_clarification", ["GiYEAfJd24E", "P3rDSh187TE", "Ks4G77CJMlE"],
         "testable on Delta's funding and open-interest history once 'very high' and 'stacked' have numbers (see the "
         "variant)",
         {"flag_hot": "funding > <very high> and oi rising", "action": "<expect a pullback / reduce size>",
          "flag_low": "uptrend and funding < 0 -> added confidence for longs", "unresolved": ["thresholds", "action"]},
         {"regime_filter": S("GiYEAfJd24E", "09:51", "treat very high positive funding as overly bullish sentiment: expect a "
                                                     "pullback or shake-out"),
          "entry": S("GiYEAfJd24E", "05:42", "in an uptrend, treat negative funding as a sign of a nearby low (added "
                                             "confidence for a long setup)"),
          "no_trade": S("P3rDSh187TE", "28:15", "check funding and open interest before sizing: hot funding plus stacked "
                                                "open interest is a warning, not a timing signal"),
          "sizing": S("P3rDSh187TE", "26:13", "leverage of 3x or less"),
          "costs": U("not addressed")},
         wording=[W("GiYEAfJd24E", "05:44"), W("P3rDSh187TE", "29:07"), W("Ks4G77CJMlE", "07:01")],
         missing=["thresholds for 'very high' funding and 'stacked' open interest", "what to do when flagged, beyond "
                  "'expect a pullback'"],
         ambiguities=["the examples were picked on past charts (hindsight, clm.negative-funding-marked-lows)"],
         tags=["funding", "open interest", "filter"]),
    card("funding-crowding-filter-delta", "Funding-crowding flag on Delta BTCUSD: an event study (researcher variant)",
         "positioning filter", "funding-crowding-filter", "BTCUSD perpetual", "Delta India", "both", ["1h"],
         "backtest_ready", ["GiYEAfJd24E", "src.delta-market-data-api"],
         "testable on Delta's FUNDING: and OI: hourly history (with price from 23 Mar 2024) as an event study; not evaluated",
         {"flag": "funding > pct95(funding, trailing 90d) and oi / oi[7d] - 1 > 0",
          "measure": "forward 24h and 72h returns, max adverse move, and realised volatility, flagged vs unflagged hours",
          "control": "the same hours' unconditional distribution", "unresolved": []},
         {"regime_filter": P("flagged while Delta's funding is above its trailing 90-day 95th percentile and open "
                             "interest is higher than 7 days earlier", "the source's 'very high' and 'stacked' given "
                                                                       "numbers", changed=True),
          "entry": P("none: the study measures what follows flagged hours, it does not trade them",
                     "the source frames it as a warning, not a signal", changed=True),
          "exit": P("the flag ends when funding returns below its trailing 90-day median", "the researcher's choice",
                    changed=True),
          "sizing": P("if used as a filter on a base strategy: halve its size while flagged", "the warning made operational",
                      changed=True),
          "costs": P("not applicable to the event study; a filter inherits the base strategy's costs", "see the base card")},
         wording=[W("P3rDSh187TE", "29:07")],
         risks=["one regime period (2024-2026); funding regimes differ by venue"], parent="funding-crowding-filter",
         delta_fit={"data": "available (FUNDING:BTCUSD and OI:BTCUSD hourly)"}, tags=["funding", "event study", "variant"]),
    # 16-17 --------------------------------------------------------------------------------------------------------
    card("calendar-spread-range", "Options calendar spread for a range (Delta Exchange, Hindi)", "options / volatility",
         "options-range-selling", "BTC options", "Delta India", "both", ["expiry cycle"], "extracted", ["WD_1jKtU5VU"],
         "not testable here: no options data is collected",
         {"structure": "sell near expiry, buy far expiry (same strike)", "when": "range expected (support/resistance)",
          "take_profit": "40-60% of the expected profit a day or two before expiry",
          "unresolved": ["strike choice", "range-break rule"]},
         {"regime_filter": S("WD_1jKtU5VU", "01:09", "choose the range from support and resistance before deploying"),
          "entry": S("WD_1jKtU5VU", "01:52", "sell the near expiry and buy the far expiry (a calendar spread) when the "
                                             "market is expected to stay in a range"),
          "target": S("WD_1jKtU5VU", "04:39", "book profit if 40-60% of the expected profit appears a day or two before expiry"),
          "stop": U("no rule for a break of the range"),
          "costs": U("not stated")},
         wording=[W("WD_1jKtU5VU", "02:02"), W("WD_1jKtU5VU", "04:42")],
         missing=["what to do when the range breaks", "strike selection (partly by eye on the chart)"],
         chart_dependent=True, tags=["options", "calendar spread", "delta", "hindi"]),
    card("straddle-stoplimit-hedge", "Short straddle with stop-limit hedges (Pushkar Raj Thakur, Hindi)",
         "options / volatility", "options-range-selling", "BTC options", "not stated (a crypto options venue)", "both",
         ["near expiry"], "extracted", ["OnsOQ5MtuSo"], "not testable here: no options data is collected",
         {"structure": "sell ATM straddle (near expiry)", "hedge": "stop-limit buys of far OTM options",
          "size": "about 1 lot per Rs 1 lakh (unclear)", "unresolved": ["exit", "adjustments", "hedge strikes"]},
         {"entry": S("OnsOQ5MtuSo", "16:42", "sell an at-the-money straddle on a near BTC expiry"),
          "stop": S("OnsOQ5MtuSo", "17:22", "place stop-limit BUY orders on far out-of-the-money options so the hedge "
                                            "triggers only on a big move"),
          "sizing": I("OnsOQ5MtuSo", "04:54", "about 1 lot per Rs 1 lakh", "his example of 300 USD per 10,000 INR is "
                                                                          "unclear"),
          "exit": U("no exit or adjustment rule is written out"),
          "costs": U("not stated")},
         wording=[W("OnsOQ5MtuSo", "09:46"), W("OnsOQ5MtuSo", "17:22"), W("OnsOQ5MtuSo", "06:19")],
         missing=["exit and adjustment rules", "hedge strike distances"],
         creator_results=result("OnsOQ5MtuSo", "06:19", "expects about 2% a month (an expectation, not a measured result)"),
         risks=["a stop-limit can trigger without filling in a gap, leaving the short straddle unhedged "
                "(clm.stop-limit-protection-gap)"],
         chart_dependent=True, tags=["options", "straddle", "hindi"]),
    # 18-19 --------------------------------------------------------------------------------------------------------
    card("stock-orb-inplay", "Opening-range breakout on in-play stocks (TheOneLanceB)", "session breakout",
         "session-opening-range", "US stocks with fresh catalysts", "not stated (US equities)", "both", ["intraday"],
         "needs_clarification", ["QmPUp9ISuDw"],
         "not on this module (stocks); the crypto adaptation needs a session anchor",
         {"range": "high/low of about the first 30 minutes", "entry": "break with momentum confirmation",
          "filter": "in-play names only", "unresolved": ["confirmation rule", "stop", "target"]},
         {"regime_filter": S("QmPUp9ISuDw", "02:09", "only in-play names with fresh news or catalysts"),
          "entry": S("QmPUp9ISuDw", "00:46", "the break of the range (the high and low, wicks included, of roughly the "
                                             "first 30 minutes) once price confirms momentum through it"),
          "stop": U("not stated"), "target": U("not stated"), "costs": U("not stated")},
         wording=[W("QmPUp9ISuDw", "01:04"), W("QmPUp9ISuDw", "02:09"), W("QmPUp9ISuDw", "08:44")],
         missing=["the confirmation rule", "stops and targets"],
         creator_results=result("QmPUp9ISuDw", "00:05", "over a hundred million dollars in trading profits over 15 years "
                                                        "(unverified)"),
         tags=["orb", "stocks"]),
    card("event-wait-rule", "Wait 15-30 minutes after FOMC/CPI/PPI (Gift of Trading)", "event filter",
         "macro-event-handling", "any market", "not stated", "both", ["intraday"], "research_ready", ["4EoGjX5FrNg"],
         "testable as an event study on Delta bars around the curated FOMC and CPI times",
         {"blackout": "release time to +15..30 min", "after": "the strategy's usual setup", "measure": "BTC moves and "
          "reversals on Delta in the first 30 minutes vs after", "unresolved": ["the setup itself"]},
         {"no_trade": S("4EoGjX5FrNg", "04:11", "do not enter at the FOMC, CPI or PPI release; wait 15-30 minutes after it"),
          "entry_timing": S("4EoGjX5FrNg", "06:13", "only after the wait; a big first move may fully reverse"),
          "entry": U("'the usual setup' is not defined"),
          "costs": U("not addressed")},
         wording=[W("4EoGjX5FrNg", "04:14"), W("4EoGjX5FrNg", "05:41"), W("4EoGjX5FrNg", "03:29")],
         missing=["the setup taken after the wait", "stops and targets", "a BTC-specific test"],
         tags=["fomc", "cpi", "event risk"]),
    # 20 ---------------------------------------------------------------------------------------------------------
    card("averaging-scalp-grid", "Trend long with averaging down and a short grid (Pushkar Raj Thakur, Hindi)",
         "grid / averaging", "position-sizing", "BTCUSDT and BTCUSDC (Binance)", "Binance", "both", ["4h", "intraday"],
         "rejected", ["LH_0SxIoz8Y"],
         "rejected before testing: the structure has no stop, and averaging down makes the loss unbounded",
         {"long": "4h trend signal -> long, target +10%, add every -0.5% to about -2.5%",
          "short_grid": "short every +1% with 1% targets", "stop": "none", "unresolved": ["stop", "failure handling"]},
         {"entry": S("LH_0SxIoz8Y", "04:56", "on a 4-hour trend-indicator long signal, go long BTCUSDT with a 10% target"),
          "target": S("LH_0SxIoz8Y", "04:56", "10%"),
          "sizing": S("LH_0SxIoz8Y", "10:28", "add to the long every 0.5% down, up to about 2.5% (averaging)"),
          "reentry": S("LH_0SxIoz8Y", "07:01", "short BTCUSDC in small steps every 1% up, each with a 1% target"),
          "stop": U("no stop-loss for the whole structure"),
          "costs": U("fees of the many small trades are not counted")},
         wording=[W("LH_0SxIoz8Y", "09:47"), W("LH_0SxIoz8Y", "10:28")],
         missing=["a stop for the structure", "what happens when the 4-hour trend fails"],
         risks=["averaging down without a stop: a trend failure compounds the loss", "Binance pairs, not Delta",
                "the claim that scalping 'will make money' is a promise, not evidence (clm.profit-claims-not-evidence)"],
         lifecycle_note="rejected for risk design, not after a test: an unbounded-loss structure fails this module's "
                        "risk standard (a defined loss per position) before any data is needed",
         tags=["grid", "averaging down", "rejected", "hindi"]),
]
