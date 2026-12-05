// YouTube 50 (gold), 4 Dec 2026: YouTube searches for gold scalping, intraday, price-action, breakout/momentum and
// SMC/ICT strategies, by category (the owner's brief: 20 / 15 / 5 / 5 / 5). Each query is a yt-dlp YouTube search
// (titles and channels only, no video is opened); results are kept when they are uploads of 4-60 minutes that no
// study has picked or read (registry/covered.json). Output: catalogue/search_<cat>.json (every hit with the queries
// that found it).
//   node g50_search.mjs <cat|all> [n=30]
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
const N = Number(process.argv[3] || 30);

export const QUERIES = {
  scalping: [
    'XAUUSD 1 minute scalping strategy rules', 'gold 1 minute scalping strategy EMA', 'XAUUSD m1 scalping strategy stop loss take profit',
    'XAUUSD 5 minute scalping strategy rules', 'gold m5 scalping strategy step by step', 'gold 3 minute scalping strategy',
    'XAUUSD scalping strategy RSI', 'XAUUSD scalping strategy stochastic', 'XAUUSD scalping bollinger bands',
    'gold scalping VWAP strategy', 'XAUUSD scalping MACD strategy', 'gold scalping supertrend 5 minute',
    'XAUUSD scalping strategy backtested 100 trades', 'gold scalping strategy prop firm rules', 'XAUUSD scalping strategy london session',
    'XAUUSD scalping strategy new york session', 'gold scalping heikin ashi strategy', 'XAUUSD scalping price action 1 minute',
    'XAUUSD scalping strategy hindi', 'XAUUSD scalping EMA 9 20 50', 'XAUUSD scalping strategy 3 EMA', 'gold scalping order block 1 minute',
    'XAUUSD quick scalping strategy 20 pips', 'XAUUSD scalping strategy ADX', 'gold scalping strategy for beginners simple',
    'XAUUSD scalping moving average crossover', 'gold scalping strategy 15 minute trend 1 minute entry', 'XAUUSD scalping parabolic sar',
    'XAUUSD scalping strategy high win rate tested', 'gold scalping strategy tradingview indicator settings',
  ],
  intraday: [
    'XAUUSD intraday strategy 15 minute rules', 'gold day trading strategy 15 minute chart', 'XAUUSD 30 minute strategy',
    'XAUUSD 1 hour strategy gold rules', 'gold day trading strategy for beginners step by step', 'XAUUSD day trading strategy backtest results',
    'XAUUSD one trade a day strategy', 'gold trading strategy one trade per day', 'XAUUSD daily bias strategy',
    'XAUUSD previous day high low strategy', 'gold EMA 50 200 strategy intraday', 'XAUUSD RSI divergence strategy',
    'XAUUSD multi timeframe strategy', 'gold strategy 4 hour trend 15 minute entry', 'XAUUSD trend following moving average strategy',
    'gold mean reversion strategy bollinger RSI', 'gold trading strategy python backtest', 'XAUUSD expert advisor strategy rules explained',
    'gold trading bot strategy explained rules', 'pine script gold strategy XAUUSD', 'XAUUSD MACD RSI strategy',
    'XAUUSD supertrend strategy rules', 'gold VWAP intraday strategy rules', 'XAUUSD stochastic RSI strategy', 'XAUUSD strategy simple 3 rules',
    'gold intraday strategy hindi XAUUSD', 'XAUUSD strategy tested 1 year', 'gold reversal strategy intraday',
  ],
  price_action: [
    'XAUUSD pin bar strategy', 'gold candlestick pattern strategy rules', 'XAUUSD engulfing strategy rules',
    'XAUUSD support and resistance strategy rules', 'gold supply and demand strategy rules', 'XAUUSD trendline break strategy',
    'XAUUSD inside bar strategy', 'XAUUSD 3 candle strategy', 'gold naked chart price action strategy',
    'XAUUSD double top double bottom strategy rules', 'gold rejection candle strategy', 'XAUUSD market structure strategy simple',
  ],
  breakout: [
    'XAUUSD breakout strategy rules', 'gold london breakout strategy rules', 'XAUUSD new york open breakout strategy',
    'gold asian session range breakout strategy', 'XAUUSD opening range breakout 15 minute', 'gold momentum strategy XAUUSD',
    'XAUUSD volatility breakout strategy ATR', 'gold box breakout strategy', 'XAUUSD consolidation breakout strategy',
    'gold momentum candle strategy', 'XAUUSD first hour breakout strategy', 'XAUUSD range breakout retest strategy',
  ],
  smc: [
    'XAUUSD ICT strategy rules', 'gold SMC strategy step by step', 'XAUUSD liquidity sweep strategy', 'XAUUSD order block strategy rules',
    'gold fair value gap strategy rules', 'XAUUSD silver bullet strategy', 'gold ICT killzone strategy', 'XAUUSD candle range theory CRT strategy',
    'XAUUSD judas swing strategy', 'XAUUSD power of 3 strategy', 'gold inverse fair value gap strategy', 'XAUUSD breaker block strategy',
    'ICT 2022 model gold XAUUSD', 'XAUUSD turtle soup strategy', 'gold change of character entry model', 'XAUUSD stop hunt strategy',
  ],
  // 5 Dec 2026, third round: the first two rounds left scalping and intraday short of complete, codeable rules, so these
  // ask for tested / exact-rule videos and indicator families the first rounds did not name. The export folds a
  // "<cat>-w3" search into its category.
  'scalping-w3': [
    'gold scalping strategy backtest results win rate', 'XAUUSD 5 minute strategy backtested', 'XAUUSD 1 minute strategy tested 100 times',
    'gold scalping strategy exact entry stop loss take profit', 'XAUUSD scalping EMA RSI strategy rules explained',
    'gold 5 minute EMA crossover strategy', 'XAUUSD scalping strategy tradingview backtest', 'gold scalping strategy that actually works tested',
    'XAUUSD m5 strategy ema 200', 'gold scalping keltner channel strategy', 'XAUUSD scalping donchian channel strategy',
    'gold scalping CCI strategy', 'XAUUSD scalping williams %R strategy', 'XAUUSD 3 minute chart strategy', 'gold scalping momentum candle 1 minute',
  ],
  'intraday-w3': [
    'XAUUSD 15 minute strategy backtested 100 trades', 'gold 1 hour strategy backtest win rate', 'XAUUSD intraday strategy exact rules stop loss target',
    'gold trading strategy tested 100 times', 'XAUUSD 30 minute EMA strategy', 'gold keltner channel strategy', 'XAUUSD donchian channel strategy',
    'XAUUSD ichimoku strategy 1 hour', 'gold CCI strategy', 'XAUUSD williams %R strategy', 'gold 15 minute breakout pullback strategy rules',
    'XAUUSD trading strategy python results',
  ],
};

const ytdlp = (args) => run0(tool('yt-dlp'), args, { env: { ...process.env, PATH: toolPath() }, maxBuffer: 1 << 27, timeout: 180_000 });
const covered = JSON.parse(readFileSync(join(HERE, 'registry', 'covered.json'), 'utf8')).videos;

for (const cat of (CAT === 'all' ? Object.keys(QUERIES) : [CAT])) {
  const out = join(HERE, 'catalogue', `search_${cat}.json`);
  if (existsSync(out) && !process.argv.includes('--fresh')) { console.log(`${cat}: already searched (${out})`); continue; }
  const hits = {};
  let i = 0, total = 0;
  for (const q of QUERIES[cat]) {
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
  writeFileSync(out, JSON.stringify({ built: new Date().toISOString(), category: cat, queries: QUERIES[cat], n: N, results: total, hits: list }, null, 1));
  console.log(`${cat}: ${total} results, ${list.length} distinct new videos from ${new Set(list.map(h => h.channel)).size} channels`);
}
