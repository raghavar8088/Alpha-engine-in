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
