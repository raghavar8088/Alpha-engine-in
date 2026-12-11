// Gold scalping list (the owner's 100-video list of 10 Dec 2026): find each listed video on YouTube. The list came
// without its links, so each row is searched by its channel and setup words (yt-dlp YouTube search, titles and
// channels only, no video opened). Hits from the listed channel are printed for a person to pick the row's video;
// the picks go to catalogue/list.tsv by hand. Output: catalogue/find_set<N>.json (every hit per row).
//   node gsc_find.mjs <set> [n=15]
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { writeFileSync, mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const run0 = promisify(execFile);
const APP = 'D:/INDIAN MARKET/youtube-video-explainer-reviewed';
const { tool, toolPath } = await import('file:///' + APP + '/lib/tools.mjs');
const HERE = dirname(fileURLToPath(import.meta.url));
const SET = process.argv[2] || '1';
const N = Number(process.argv[3] || 15);

// row -> [channel, queries...]  (row numbers are the owner's list's)
export const ROWS = {
  1: {
    1: ['The Forex Guide', 'The Forex Guide volume spread analysis gold scalping buy', 'The Forex Guide gold 1 minute scalping volume'],
    2: ['The Forex Guide', 'The Forex Guide volume spread analysis gold scalping sell', 'The Forex Guide XAUUSD scalping sell setup'],
    3: ['Pipshere', 'Pipshere gold scalping 9 SMA volume', 'Pipshere XAUUSD scalping strategy'],
    4: ['AM Trading Tips', 'AM Trading Tips gold scalping 50 MA', 'AM Trading Tips XAUUSD 5 minute strategy'],
    5: ['RSI Pro', 'RSI Pro gold scalping EMA 50 RSI 8 MACD', 'RSI Pro XAUUSD scalping strategy'],
    6: ['CoinSwitch', 'CoinSwitch gold scalping 10 EMA stochastic RSI', 'CoinSwitch scalping strategy EMA stochastic RSI'],
    7: ['CoinSwitch', 'CoinSwitch liquidity sweep scalping strategy', 'CoinSwitch gold scalping liquidity'],
    8: ['JSXPRO ID', 'JSXPRO gold scalping triple EMA ATR', 'JSXPRO ID scalping XAUUSD'],
    9: ['BikoTrading', 'BikoTrading gold scalping absorption', 'BikoTrading order flow gold scalping'],
    10: ['Smart Risk', 'Smart Risk gold scalping 3 SMC setups', 'Smart Risk XAUUSD scalping smc'],
    11: ['The Moving Average', 'The Moving Average XAUUSD scalping', 'The Moving Average gold scalping 5 minute'],
    12: ['RSI Pro', 'RSI Pro gold scalping rules RSI bollinger bands', 'RSI Pro RSI bollinger bands gold'],
    13: ['RSI Pro', 'RSI Pro liquidity sweep RSI divergence gold', 'RSI Pro RSI divergence scalping'],
    14: ['RSI Pro', 'RSI Pro fibonacci RSI gold scalping', 'RSI Pro fibonacci RSI pullback'],
    15: ['Bullish Bull Master', 'Bullish Bull Master VWAP gold strategy', 'Bullish Bull Master VWAP break retest'],
    46: ['RSI Pro', 'RSI Pro QQE MOD EMA 50 gold', 'RSI Pro QQE mod scalping'],
    47: ['RSI Pro', 'RSI Pro RSI 8 settings gold scalping', 'RSI Pro best RSI settings scalping'],
    48: ['RSI Pro', 'RSI Pro RSI EMA 50 gold scalping', 'RSI Pro RSI EMA 50 strategy'],
    58: ['The Moving Average', 'The Moving Average RSI divergence gold', 'The Moving Average RSI divergence XAUUSD'],
  },
  2: {
    16: ['GeekOnDaily', 'GeekOnDaily gold scalping 8 14 EMA parabolic SAR', 'GeekOnDaily 1 minute scalping EMA parabolic SAR'],
    17: ['ForexMindsHub', 'ForexMindsHub 8 21 50 EMA DMI scalping', 'ForexMindsHub 1 minute scalping EMA DMI'],
    18: ['TradeGenius', 'TradeGenius donchian channel CCI scalping', 'TradeGenius gold scalping donchian CCI'],
    19: ['PRODEL', 'PRODEL gold scalping market structure', 'PRODEL 1 minute scalping strategy'],
    20: ['Fernanda Quirama', 'Fernanda Quirama scalping oro liquidez', 'Fernanda Quirama gold scalping'],
    21: ['Modern Scalping', 'Modern Scalping 9 21 34 EMA MACD', 'Modern Scalping 1 minute scalping EMA MACD'],
    22: ['Modern Scalping', 'Modern Scalping 9 21 EMA RSI scalping', 'Modern Scalping EMA RSI trend range'],
    23: ['Modern Scalping', 'Modern Scalping 34 EMA ZLEMA ATR', 'Modern Scalping ZLEMA scalping'],
    24: ['Modern Scalping', 'Modern Scalping 9 21 200 EMA slope', 'Modern Scalping 200 EMA scalping tested'],
    25: ['Modern Scalping', 'Modern Scalping VWAP fibonacci EMA 1 minute 5 minute', 'Modern Scalping VWAP fibonacci scalping'],
    26: ['Modern Scalping', 'Modern Scalping 20 200 EMA structure', 'Modern Scalping 20 EMA 200 EMA scalping'],
    27: ['Modern Scalping', 'Modern Scalping 21 EMA supertrend heikin ashi', 'Modern Scalping supertrend heikin ashi'],
    28: ['King Trade Room', 'King Trade Room 20 50 EMA gold strategy', 'King Trade Room gold 5 minute EMA'],
    29: ['Easy Trading Tips', 'Easy Trading Tips gold scalping EMA supertrend', 'Easy Trading Tips supertrend EMA hindi'],
    30: ['Forex Strategies Resources', 'Forex Strategies Resources supertrend moving average scalping', 'Forex Strategies Resources gold scalping system'],
    31: ['Forex Strategies Resources', 'Forex Strategies Resources ichimoku scalping range bars', 'Forex Strategies Resources range bars gold'],
    32: ['Forex Strategy Explorer', 'Forex Strategy Explorer smoothed heikin ashi ADX', 'Forex Strategy Explorer heikin ashi ADX gold'],
    33: ['Forex Strategy Explorer', 'Forex Strategy Explorer hull suite stochastic', 'Forex Strategy Explorer hull suite gold'],
    34: ['Forex Strategy Explorer', 'Forex Strategy Explorer MA ribbon RSI swing fractals', 'Forex Strategy Explorer RSI swing indicator'],
    35: ['Forex Strategy Explorer', 'Forex Strategy Explorer williams %R follow line', 'Forex Strategy Explorer follow line indicator gold'],
    49: ['Easy Trading Tips', 'Easy Trading Tips stochastic RSI gold scalping', 'Easy Trading Tips gold scalping stochastic hindi'],
    50: ['Easy Trading Tips', 'Easy Trading Tips 5 minute RSI gold', 'Easy Trading Tips RSI gold strategy hindi'],
    51: ['ForexMindsHub', 'ForexMindsHub heikin ashi EMA 50 RSI 14', 'ForexMindsHub 2 minute scalping heikin ashi'],
    52: ['ForexMindsHub', 'ForexMindsHub 21 50 EMA pullback RSI', 'ForexMindsHub EMA pullback RSI 14'],
    69: ['PRODEL', 'PRODEL market structure support resistance gold', 'PRODEL 5 minute structure 1 minute entry'],
  },
  3: {
    36: ['scalping day trading fx', 'scalping day trading fx supertrend zone twin range filter', 'scalping day trading fx twin range filter break retest'],
    37: ['scalping day trading fx', 'scalping day trading fx RSI top bottoms parabolic SAR gold', 'scalping day trading fx RSI tops bottoms SAR 5 minute'],
    38: ['scalping day trading fx', 'scalping day trading fx CCI histogram intraday buy sell', 'scalping day trading fx CCI histogram gold 5 minute'],
    39: ['scalping day trading fx', 'scalping day trading fx RSI MFI xtreme trend', 'scalping day trading fx xtreme trend gold'],
    40: ['scalping day trading fx', 'scalping day trading fx UT bot alerts trend alert', 'scalping day trading fx UT bot 1 minute gold'],
    41: ['scalping day trading fx', 'scalping day trading fx high low OTT UT bot', 'scalping day trading fx OTT UT bot retest'],
    42: ['scalping day trading fx', 'scalping day trading fx BTMM TDI vumanchu swing', 'scalping day trading fx TDI vumanchu reversal'],
    43: ['scalping day trading fx', 'scalping day trading fx SSL QQE RMI squeeze momentum', 'scalping day trading fx squeeze momentum RMI'],
    44: ['trader misterius', 'trader misterius CCI divergence kernel regression', 'trader misterius kernel regression scalping'],
    45: ['trader misterius', 'trader misterius sniper stochastic halftrend', 'trader misterius halftrend scalping'],
    53: ['Street Scalper', 'Street Scalper CCI ATR gold scalping', 'Street Scalper 1 minute gold scalping'],
    54: ['Win The Trade', 'Win The Trade EMA 9 VWAP ATR trailing stop pine script', 'Win The Trade scalping strategy VWAP EMA'],
    55: ['Forex Worker', 'Forex Worker money flow index gold scalping', 'Forex Worker MFI scalping'],
    56: ['Kursus Forex', 'Kursus Forex RSI 7 robot scalping', 'Kursus Forex RSI 7 1 menit gold'],
    57: ['Data Trader', 'Data Trader 3 step 5 minute scalping', 'Data Trader five minute scalping checklist'],
    59: ['Hector', 'Hector fibonacci market structure gold 1 minute', 'Hector gold scalping fibonacci'],
    60: ['The High Probability Trading', 'The High Probability Trading bollinger squeeze EMA 200 RSI', 'The High Probability Trading bollinger squeeze gold'],
    61: ['The High Probability Trading', 'The High Probability Trading New York liquidity trap', 'The High Probability Trading liquidity trap structure shift gold'],
    62: ['Samuel Tochi', 'Samuel Tochi New York scalping gold price action', 'Samuel Tochi gold scalping strategy'],
    63: ['Samuel Tochi', 'Samuel Tochi gold price action 3 minutes', 'Samuel Tochi gold trading guide'],
  },
  4: {
    64: ['Aaron Trades', 'Aaron Trades gold higher timeframe bias 5 minute', 'Aaron Trades gold trading strategy'],
    65: ['ThisIsDaryl', 'ThisIsDaryl two M30 candles M5 entry', 'ThisIsDaryl gold strategy M30 M5'],
    66: ['Mathias Putra Master Trader', 'Mathias Putra break of structure supply demand gold 1 minute', 'Mathias Putra gold scalping'],
    67: ['Sourabh Sambrekar', 'Sourabh Sambrekar order block gold scalping', 'Sourabh Sambrekar gold 1 minute order block'],
    68: ['Take Profit Carlos', 'Take Profit Carlos liquidity sweep inverted fair value gap', 'Take Profit Carlos gold scalping IFVG'],
    70: ['Mulham Trading', 'Mulham Trading one wick gold strategy', 'Mulham Trading 4 step gold setup'],
    71: ['Stephvibes', 'Stephvibes ICT SMC gold scalping', 'Stephvibes gold scalping 1 minute'],
    72: ['hoaifx_trader_crt', 'hoaifx CRT model 1 gold', 'hoaifx CRT gold 15 minute 1 minute'],
    73: ['The day Trading Channel', 'The day Trading Channel silver bullet ATR', 'ICT silver bullet strategy revealed ATR'],
    74: ['XAUUSD Global', 'XAUUSD Global asian range breakout fakeout', 'XAUUSD Global asian session gold breakout'],
  },
  5: {
    75: ['QuantCrawler', 'QuantCrawler asia opening range breakout MGC', 'QuantCrawler gold futures opening range'],
    76: ['Arelis Rodriguez', 'Arelis Rodriguez London session candle strategy gold', 'Arelis Rodriguez gold strategy'],
    77: ['FX Gold', 'FX Gold supply demand zones gold', 'FX Gold drawing supply and demand gold'],
    78: ['Raja Banks', 'Raja Banks gold strategy', 'Raja Banks gold trading strategy XAUUSD'],
    79: ['mentfx', 'mentfx lower timeframe gold trend', 'mentfx gold trend system part 1'],
    80: ['Trader Abdullah Masood', 'Abdullah Masood London session gold ICT SMC', 'Trader Abdullah Masood gold strategy'],
    81: ['Trade with Pat', 'Trade with Pat gold scalping strategy', 'Trade with Pat XAUUSD scalping guide'],
    82: ['A.C.T. Forex', 'A.C.T. Forex five minute trend gold', 'ACT Forex gold 5 minute trend following'],
    83: ['Devansh Rai', 'Devansh Rai 1 minute gold scalping', 'Devansh Rai gold scalping hindi'],
    84: ['Telugu Trader Shyam', 'Telugu Trader Shyam gold futures scalping', 'Telugu Trader Shyam gold price action'],
  },
  6: {
    85: ['Mana Telugu Trader', 'Mana Telugu Trader 9 15 EMA gold', 'Mana Telugu Trader gold EMA strategy'],
    86: ['HOLD with Priyank Live', 'HOLD with Priyank bollinger W M pattern', 'Priyank bollinger bands W M structure break gold'],
    87: ['Avictrade', 'Avictrade liquidity bias POI gold 1 minute', 'Avictrade gold scalping part 1 hindi'],
    88: ['Avictrade', 'Avictrade tradingview gold scalping indicator', 'Avictrade gold indicator 5 minute'],
    89: ['Andre Rizky Investasi', 'Andre Rizky scalping XAUUSD 1 menit', 'Andre Rizky Investasi gold scalping'],
    90: ['SOC GOLD', 'SOC GOLD 1 minute gold entry exit', 'SOC GOLD scalping XAUUSD'],
    91: ['EzTrades', 'EzTrades swing failure pattern EzAlgo', 'EzTrades SFP scalping gold'],
    92: ['Anthonys Trading Channel', 'Anthonys Trading Channel VWAP volume profile fade', 'Anthonys Trading Channel 1 minute scalping VWAP'],
    93: ['Alexander Schmeichel', 'Alexander Schmeichel fixed range volume profile scalping', 'Alexander Schmeichel volume profile 5 minute'],
    94: ['AlgoTrade Pro', 'AlgoTrade Pro gold system full results', 'AlgoTrade Pro gold trend volume filter'],
    95: ['Unfiltered Finance With Sahil', 'Sahil Sawhney backtest EMA 21 low volume breakout', 'Unfiltered Finance With Sahil forex guide backtest'],
  },
  7: {
    96: ['Candle Pe Command', 'Candle Pe Command MCX gold scalping', 'Candle Pe Command quick intraday moves'],
    97: ['Riley Coleman', 'Riley Coleman 1 minute strategy gold', 'Riley Coleman one minute scalping strategy'],
    98: ['Don Vo', 'Don Vo gold price action trading session', 'Don Vo gold live trading'],
    99: ['Renko Trader', 'Renko Trader gold renko', 'Renko Trader account challenge gold'],
    100: ['Trading HeadQuarters', 'Trading HeadQuarters gold BTC scalping real time trades', 'Trading HeadQuarters scalping live analysis'],
  },
};

const ytdlp = (args) => run0(tool('yt-dlp'), args, { env: { ...process.env, PATH: toolPath() }, maxBuffer: 1 << 27, timeout: 180_000 });
const norm = s => String(s || '').toLowerCase().replace(/[^a-z0-9]/g, '');
const out = {};
for (const [row, [chan, ...qs]] of Object.entries(ROWS[SET])) {
  const hits = {};
  for (const q of qs) {
    try {
      const { stdout } = await ytdlp(['--ignore-config', '--no-warnings', '--flat-playlist', '-J', `ytsearch${N}:${q}`]);
      for (const e of JSON.parse(stdout).entries || []) {
        const c = e.channel || e.uploader || '';
        const h = hits[e.id] || (hits[e.id] = { id: e.id, title: e.title, channel: c, channel_id: e.channel_id,
          min: Math.round((e.duration || 0) / 60), views: e.view_count || 0, queries: [] });
        h.queries.push(q);
      }
    } catch (err) { console.log(`row ${row} "${q}": FAILED ${String(err.message).slice(0, 120)}`); }
  }
  const all = Object.values(hits);
  const mine = all.filter(h => norm(h.channel).includes(norm(chan)) || norm(chan).includes(norm(h.channel)) && norm(h.channel));
  out[row] = { channel: chan, mine, others: all.length - mine.length };
  console.log(`\n#${row} ${chan}: ${mine.length} from the channel (${all.length} hits)`);
  for (const h of mine) console.log(`   ${h.id}  ${String(h.min).padStart(3)}m ${String(h.views).padStart(8)}v  ${h.title}`);
}
mkdirSync(join(HERE, 'catalogue'), { recursive: true });
writeFileSync(join(HERE, 'catalogue', `find_set${SET}.json`), JSON.stringify(out, null, 1));
