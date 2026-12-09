// YouTube 100 (gold), 6 Dec 2026: the second gold collection - 100 more strategies (40 scalping, 30 intraday, 10 price
// action, 10 breakout and momentum, 10 SMC/ICT: the YouTube 50 brief's mix, doubled). New searches, worded differently
// from the YouTube 50 study's, so they reach videos it never saw. Each query is a yt-dlp YouTube search (titles and
// channels only, no video is opened); results are kept when they are uploads of 4-60 minutes that no study has picked
// or read (registry/covered.json). Output: catalogue/search_<cat>-w1.json (every hit with the queries that found it).
//   node g100_search.mjs <cat|all> [n=40]
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { readFileSync, writeFileSync, existsSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const run0 = promisify(execFile);
const APP = 'D:/INDIAN MARKET/youtube-video-explainer-reviewed';
const { tool, toolPath } = await import('file:///' + APP + '/lib/tools.mjs');
const HERE = dirname(fileURLToPath(import.meta.url));
const CAT = process.argv[2] || 'all';
const N = Number(process.argv[3] || 40);

export const QUERIES = {
  'scalping': [
    'XAUUSD scalping strategy 2025',
    'gold scalping strategy 2026',
    'XAUUSD 1 min scalping strategy no indicator',
    'gold 1 minute strategy EMA 200 RSI',
    'XAUUSD m1 strategy entry rules',
    'XAUUSD 5 min scalping EMA 9 21',
    'gold 5 minute strategy RSI 50',
    'XAUUSD 2 minute strategy',
    'gold scalping 3 EMA crossover rules',
    'XAUUSD scalping bollinger RSI reversal',
    'XAUUSD scalping stochastic EMA 50',
    'gold scalping MACD histogram',
    'XAUUSD scalping VWAP bands',
    'gold scalping ATR stop loss rules',
    'gold scalping strategy london open 5 minute',
    'XAUUSD new york session scalping 1 minute',
    'gold scalping strategy asian session',
    'XAUUSD scalping trend pullback 5 minute',
    'gold scalping breakout 1 minute',
    'XAUUSD scalping engulfing candle EMA',
    'XAUUSD scalping pin bar 5 minute',
    'gold scalping order block fvg 1 minute rules',
    'XAUUSD scalping liquidity grab 1 minute',
    'gold scalping strategy hindi XAUUSD 1 minute',
    'XAUUSD scalping hindi EMA',
    'gold scalping strategy backtest 1 year',
    'XAUUSD scalping strategy tested 50 trades',
    'gold scalping strategy win rate 70',
    'XAUUSD scalping ichimoku 5 minute',
    'gold scalping hull moving average',
    'XAUUSD scalping RSI divergence 5 minute',
    'gold scalping strategy heikin ashi EMA',
    'XAUUSD scalping pivot points',
    'gold scalping strategy fibonacci 1 minute',
    'XAUUSD scalping strategy 10 pips',
    'XAUUSD scalping SuperTrend EMA',
    'gold scalping strategy williams alligator',
    'XAUUSD scalping momentum 5 minute ADX',
    'gold m1 m5 scalping system',
    'XAUUSD scalping strategy for small account rules',
  ],
  'intraday': [
    'XAUUSD 15 minute EMA crossover strategy',
    'gold 15 minute RSI strategy',
    'XAUUSD 1 hour EMA 20 50 strategy',
    'gold 1h pullback strategy rules',
    'XAUUSD 30 minute bollinger strategy',
    'gold 15 minute MACD strategy',
    'XAUUSD 15m supertrend strategy',
    'gold intraday strategy ATR stop',
    'XAUUSD day trading strategy london session 15 minute',
    'gold new york session strategy 15 minute',
    'XAUUSD trend continuation strategy 15 minute',
    'gold intraday reversal strategy RSI bollinger',
    'XAUUSD intraday strategy VWAP',
    'gold intraday ichimoku cloud strategy',
    'XAUUSD 1 hour strategy stochastic',
    'gold parabolic SAR strategy 15 minute',
    'XAUUSD 15 minute heikin ashi strategy',
    'gold intraday pivot point strategy',
    'XAUUSD fibonacci retracement strategy 15 minute',
    'gold trading strategy 2025 rules',
    'XAUUSD day trading strategy 2026',
    'gold intraday strategy hindi 15 minute',
    'XAUUSD strategy backtest 5 years',
    'gold strategy tradingview strategy tester results',
    'XAUUSD strategy profit factor',
    'gold 1 hour breakout pullback strategy',
    'XAUUSD donchian keltner squeeze strategy',
    'gold intraday mean reversion VWAP',
    'XAUUSD 15 minute trading system',
    'gold day trading rules entry stop target',
    'XAUUSD 4h trend 1h entry strategy',
    'XAUUSD daily open strategy',
  ],
  'price_action': [
    'XAUUSD price action strategy 15 minute',
    'gold price action scalping strategy',
    'XAUUSD support resistance flip strategy',
    'gold supply demand zone entry rules',
    'XAUUSD trendline strategy 15 minute',
    'XAUUSD inside bar breakout gold',
    'gold engulfing candle strategy 1 hour',
    'XAUUSD pin bar strategy support',
    'gold double bottom strategy 15 minute',
    'XAUUSD head and shoulders strategy',
    'gold flag pattern strategy',
    'XAUUSD round number strategy',
    'gold candle closing strategy',
    'XAUUSD morning star evening star strategy',
    'gold triangle pattern breakout',
  ],
  'breakout': [
    'XAUUSD london open breakout strategy rules',
    'gold opening range breakout strategy 5 minute',
    'XAUUSD new york open range strategy',
    'gold asian range breakout london',
    'XAUUSD 15 minute range breakout',
    'gold breakout retest strategy rules',
    'XAUUSD momentum breakout strategy',
    'gold bollinger squeeze breakout',
    'XAUUSD previous day high breakout',
    'gold first candle strategy',
    'XAUUSD hourly candle breakout',
    'gold daily range breakout strategy',
    'XAUUSD donchian breakout strategy',
    'gold volatility expansion strategy',
    'XAUUSD inside day breakout',
  ],
  'smc': [
    'XAUUSD SMC scalping strategy rules',
    'gold ICT silver bullet 1 minute',
    'XAUUSD order block entry rules',
    'gold fair value gap entry 5 minute',
    'XAUUSD liquidity sweep entry model',
    'gold CRT candle range theory',
    'XAUUSD ICT unicorn model',
    'gold breaker block entry',
    'XAUUSD ICT OTE strategy',
    'gold market structure shift entry',
    'XAUUSD inducement strategy',
    'gold SMC strategy hindi',
    'XAUUSD ICT london killzone',
    'gold ICT new york killzone',
    'XAUUSD SMC strategy backtest',
  ],
};

// Wave 2 (6 Dec 2026 night): more queries for the categories still short of places after wave 1 (intraday, price
// action, scalping), worded apart from wave 1's. node g100_search.mjs <cat|all> [n] --wave 2 -> search_<cat>-w2.json
export const QUERIES_W2 = {
  intraday: [
    'gold 1 hour trading strategy rules entry stop loss', 'XAUUSD 30 minute strategy backtest', 'gold 15 minute strategy win rate tested',
    'XAUUSD intraday strategy hindi 15 minute', 'gold day trading strategy EMA RSI 1 hour', 'XAUUSD stochastic strategy 15 minute',
    'gold ichimoku strategy 1 hour', 'XAUUSD parabolic SAR strategy', 'gold keltner channel strategy', 'XAUUSD ADX strategy intraday',
    'gold heikin ashi 15 minute strategy', 'XAUUSD 1H trend following strategy rules', 'gold intraday strategy tested 100 times',
    'XAUUSD CCI strategy', 'gold williams percent range strategy',
  ],
  price_action: [
    'gold price action strategy engulfing candle rules', 'XAUUSD pin bar strategy', 'gold support resistance flip strategy rules',
    'XAUUSD double top double bottom strategy', 'gold trendline break retest strategy', 'XAUUSD candlestick pattern strategy 15 minute',
    'gold price action scalping no indicator', 'XAUUSD previous day high low strategy price action', 'gold head and shoulders strategy intraday',
    'XAUUSD rejection candle strategy', 'gold naked chart trading strategy', 'XAUUSD round number strategy',
    'gold morning star evening star strategy', 'XAUUSD 3 candle pattern strategy', 'gold price action hindi strategy',
  ],
  scalping: [
    'gold 1 minute scalping strategy tested', 'XAUUSD 5 minute scalping EMA RSI', 'gold scalping strategy hindi 5 minute',
    'XAUUSD M1 scalping rules stop loss', 'gold scalping bollinger RSI 5 minute', 'XAUUSD scalping strategy 100 trades backtest',
    'gold MACD scalping strategy', 'XAUUSD stochastic scalping 1 minute', 'gold VWAP scalping strategy', 'XAUUSD supertrend scalping',
  ],
};
// Wave 3 (7 Dec 2026): intraday only - the 15-minute to 1-hour methods were the scarcest after waves 1-2.
export const QUERIES_W3 = {
  intraday: [
    'gold 15 minute trading strategy entry stop loss target', 'XAUUSD H1 strategy rules backtest', 'gold 30 minute chart strategy',
    'XAUUSD London session strategy 15 minute', 'gold New York session strategy 15 minute', 'XAUUSD 15m EMA crossover strategy',
    'gold 1 hour RSI strategy rules', 'XAUUSD 15 minute breakout strategy', 'gold 1 hour supply and demand strategy',
    'XAUUSD 15 minute order block strategy', 'gold MACD strategy 1 hour', 'XAUUSD bollinger bands strategy 1 hour',
    'gold day trading strategy that works 15m', 'XAUUSD H1 H4 day trading strategy entry 1 hour', 'gold intraday trading strategy 1 hour hindi',
  ],
};
const WAVE = process.argv.includes('--wave') ? process.argv[process.argv.indexOf('--wave') + 1] : '1';
const QSET = WAVE === '1' ? QUERIES : WAVE === '3' ? QUERIES_W3 : QUERIES_W2;

const ytdlp = (args) => run0(tool('yt-dlp'), args, { env: { ...process.env, PATH: toolPath() }, maxBuffer: 1 << 27, timeout: 180_000 });
const covered = JSON.parse(readFileSync(join(HERE, 'registry', 'covered.json'), 'utf8')).videos;

for (const cat of (CAT === 'all' ? Object.keys(QSET) : [CAT])) {
  const out = join(HERE, 'catalogue', `search_${cat}-w${WAVE}.json`);
  if (existsSync(out) && !process.argv.includes('--fresh')) { console.log(`${cat}: already searched (${out})`); continue; }
  const hits = {};
  let i = 0, total = 0;
  for (const q of QSET[cat]) {
    i++;
    try {
      const { stdout } = await ytdlp(['--ignore-config', '--no-warnings', '--flat-playlist', '-J', `ytsearch${N}:${q}`]);
      const j = JSON.parse(stdout);
      let kept = 0;
      total += (j.entries || []).length;
      for (const e of j.entries || []) {
        const id = e.id, dur = e.duration || 0;
        if (!/^[\w-]{11}$/.test(id || '') || covered[id] || dur < 240 || dur > 3600 || e.live_status === 'is_live' || e.live_status === 'was_live') continue;
        const h = hits[id] || (hits[id] = { id, title: e.title || '', channel: e.channel || e.uploader || '', channelId: e.channel_id || '',
          minutes: Math.round(dur / 60), views: e.view_count ?? null, queries: [] });
        h.queries.push(q);
        kept++;
      }
      console.log(`${cat} ${String(i).padStart(2)} ${q}: ${(j.entries || []).length} results, ${kept} new`);
    } catch (err) {
      console.log(`${cat} ${String(i).padStart(2)} ${q}: FAILED ${String(err.message).slice(0, 120)}`);
    }
    await new Promise(r => setTimeout(r, 2500));
  }
  const list = Object.values(hits).sort((a, b) => b.queries.length - a.queries.length || (b.views || 0) - (a.views || 0));
  writeFileSync(out, JSON.stringify({ built: new Date().toISOString(), category: cat, queries: QSET[cat], n: N, results: total, hits: list }, null, 1));
  console.log(`${cat}: ${total} results, ${list.length} distinct new videos from ${new Set(list.map(h => h.channel)).size} channels`);
}
