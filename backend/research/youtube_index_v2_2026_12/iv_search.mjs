// Index option buying, Version 2 - batch 2 (2 Dec 2026, the owner's ask: "search YouTube more, pull more strategy
// videos"): YouTube video search for NIFTY option-buying strategies beyond the 100-channel list. Runs each query through
// yt-dlp on YouTube's results page (videos only, flat: no per-video fetch), merges the hits, marks what earlier studies
// already read (registry/covered.json + this study's picks) and writes registry/search_S5.json.
//   node iv_search.mjs [maxPerQuery=40]
// Batch 3 (4 Dec 2026, the owner's ask: "do more research, get 50 more strategies"): a second, wider set of searches
// (times of day, more indicators, price action, the option's own chart, open interest, expiry day, backtested and
// algo methods, regional languages), three at a time, into registry/search_S6.json.
//   node iv_search.mjs 40 --set S6
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { readFileSync, writeFileSync, existsSync, readdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const run0 = promisify(execFile);
const APP = 'D:/INDIAN MARKET/youtube-video-explainer-reviewed';
const { tool, toolPath } = await import('file:///' + APP + '/lib/tools.mjs');
const HERE = dirname(fileURLToPath(import.meta.url));
const SET = process.argv.includes('--set') ? process.argv[process.argv.indexOf('--set') + 1] : 'S5';
const OUT = join(HERE, 'registry', `search_${SET}.json`);
const N = Number(/^\d+$/.test(process.argv[2] || '') ? process.argv[2] : 40);

export const QUERIES = [
  'nifty option buying strategy stop loss target', 'nifty options intraday strategy rules', 'nifty 5 minute option buying strategy',
  'nifty option scalping strategy', 'nifty expiry day option buying strategy', 'nifty ema crossover option buying strategy',
  'nifty supertrend option buying strategy', 'nifty vwap option buying strategy', 'nifty rsi option buying strategy',
  'nifty opening range breakout options strategy', 'nifty first candle strategy options', 'nifty 9:20 candle option buying',
  'nifty 15 minute candle breakout option buying', 'nifty pivot point option buying strategy', 'nifty cpr option buying strategy',
  'nifty option buying strategy backtest results', 'nifty option buying algo strategy', 'option chart strategy nifty premium',
  'nifty option buying setup hindi', 'nifty intraday option buying strategy hindi', 'price action option buying nifty strategy',
  'nifty heikin ashi option buying strategy', 'nifty bollinger band option buying strategy', 'nifty macd option buying strategy',
  'nifty gap up gap down option buying strategy', 'nifty inside bar option buying strategy', 'nifty 3 candle option buying strategy',
  'best option buying strategy nifty 2025', 'nifty option buying strategy 2026', 'nifty options buying system with exact entry exit',
  'nifty option buying strategy tradingview indicator settings', 'nifty option buying 1 minute strategy',
];

export const QUERIES_S6 = [
  // times of day
  'nifty 9:15 candle strategy option buying', 'first 15 minute candle high low breakout nifty option', 'nifty 10 am strategy option buying',
  'nifty 9:30 strategy option buying rules', 'nifty afternoon breakout option buying strategy', 'nifty 2 pm strategy option buying',
  'nifty last hour option buying strategy', 'nifty previous day high low option buying strategy', 'nifty morning scalping strategy options',
  'nifty first 5 minute candle strategy option',
  // indicators the first set did not ask for
  'nifty stochastic option buying strategy', 'nifty adx option buying strategy', 'nifty parabolic sar option buying strategy',
  'nifty ichimoku option buying strategy', 'nifty alligator indicator option buying strategy', 'nifty 20 ema option buying strategy',
  'nifty 9 15 ema strategy option buying', 'nifty 200 ema option buying intraday', 'nifty rsi divergence option buying strategy',
  'nifty camarilla pivot option buying strategy', 'nifty fibonacci retracement option buying strategy', 'nifty stochastic rsi scalping strategy',
  'nifty renko option buying strategy', 'nifty double supertrend strategy option buying', 'nifty ema rsi strategy option buying',
  'nifty macd rsi strategy option buying', 'nifty triple ema strategy intraday option', 'nifty moving average crossover 5 minute option buying',
  'nifty cci indicator option buying strategy', 'nifty donchian channel breakout option buying', 'nifty atr trailing stop option buying strategy',
  // price action
  'nifty trendline breakout option buying strategy', 'nifty support resistance option buying strategy rules', 'nifty engulfing candle option buying strategy',
  'nifty breakout retest option buying strategy', 'nifty range breakout option buying strategy', 'nifty hammer candle option buying strategy',
  'nifty marubozu candle strategy option buying', 'nifty pullback strategy option buying', 'nifty double top double bottom intraday option buying',
  // the option's own chart, open interest
  'option premium chart strategy call put chart', 'call put chart ema crossover strategy', 'option premium breakout strategy nifty',
  'ce pe chart strategy option buying', 'nifty option chain open interest option buying strategy', 'nifty pcr intraday option buying strategy',
  'straddle chart option buying strategy nifty', 'option buying strategy premium price action',
  // expiry day
  'nifty expiry day hero zero strategy rules', 'zero to hero strategy nifty expiry entry exit', 'expiry day option buying strategy 1:30 pm',
  'nifty gamma blast strategy expiry', 'nifty expiry 2 pm strategy option buying',
  // backtested and algo methods
  'nifty option buying backtested strategy', 'algo trading nifty option buying strategy rules', 'tradetron option buying strategy nifty',
  'algotest option buying strategy', 'stockmock option buying strategy backtest', 'python backtest nifty option buying strategy',
  'nifty intraday strategy backtest 5 years', 'quantman option buying strategy', 'nifty option buying strategy win rate backtest',
  'mechanical trading system nifty options', 'rule based option buying strategy nifty',
  // Hindi and regional languages
  'निफ्टी ऑप्शन बाइंग स्ट्रेटेजी', 'ऑप्शन बाइंग स्ट्रेटेजी स्टॉप लॉस टारगेट', 'option buying setup hindi 5 minute chart rules',
  'nifty option buying strategy tamil', 'nifty option buying strategy telugu', 'nifty option buying strategy kannada',
  'nifty option buying strategy malayalam', 'nifty option buying strategy marathi', 'nifty option buying strategy gujarati',
  'nifty option buying strategy bengali', 'intraday option buying strategy tamil rules', 'option buying strategy telugu stop loss target',
  // channels whose videos stated complete rules
  'TradeHull backtest strategy nifty', 'Dhan option buying strategy nifty', 'AlgoTest backtest option buying intraday',
  'Trading Edge PhonePe option strategy', 'option buying strategy simple rules beginners nifty', 'nifty scalping strategy 3 minute chart',
  'nifty option buying strategy 15 minute chart', 'nifty option buying trailing stop loss strategy', 'nifty option buying one trade a day strategy',
];
const SETS = { S5: QUERIES, S6: QUERIES_S6 };

const ytdlp = (args, timeout) => run0(tool('yt-dlp'), args, { timeout, windowsHide: true, maxBuffer: 64 * 1024 * 1024, env: { ...process.env, PATH: toolPath() } });

function covered() {
  const c = new Set(Object.keys(JSON.parse(readFileSync(join(HERE, 'registry', 'covered.json'), 'utf8')).videos || {}));
  for (const f of readdirSync(join(HERE, 'catalogue')).filter(f => /^picks_S\d+\.tsv$/.test(f))) {
    for (const line of readFileSync(join(HERE, 'catalogue', f), 'utf8').split(/\r?\n/).slice(1)) {
      const v = line.split('\t')[0];
      if (/^[\w-]{11}$/.test(v)) c.add(v);
    }
  }
  return c;
}

const seen = covered();
// videos an earlier search set already found (marked, never dropped: a set lists everything its searches returned)
const earlier = new Set();
for (const f of readdirSync(join(HERE, 'registry')).filter(f => /^search_S\d+\.json$/.test(f) && f !== `search_${SET}.json`)) {
  for (const id of Object.keys(JSON.parse(readFileSync(join(HERE, 'registry', f), 'utf8')).videos || {})) earlier.add(id);
}
const out = existsSync(OUT) ? JSON.parse(readFileSync(OUT, 'utf8')) : { built: '', videos: {} };
const todo = (SETS[SET] || []).slice();
if (!todo.length) { process.stdout.write(`no query set ${SET}\n`); process.exit(1); }
const done = new Set(Object.values(out.videos).flatMap(v => v.queries));
async function one(q) {
  const url = 'https://www.youtube.com/results?search_query=' + encodeURIComponent(q) + '&sp=EgIQAQ%253D%253D';
  try {
    const { stdout } = await ytdlp(['--ignore-config', '--no-warnings', '--flat-playlist', '-J', '--playlist-end', String(N), url], 180_000);
    const j = JSON.parse(stdout);
    let n = 0;
    for (const e of j.entries || []) {
      if (!/^[\w-]{11}$/.test(e.id || '')) continue;
      const r = out.videos[e.id] || { id: e.id, title: e.title || '', channel: e.channel || e.uploader || '', channel_id: e.channel_id || '',
        duration: e.duration ?? null, views: e.view_count ?? null, queries: [], covered: seen.has(e.id), earlier: earlier.has(e.id) };
      if (!r.queries.includes(q)) r.queries.push(q);
      out.videos[e.id] = r;
      n += 1;
    }
    process.stdout.write(`${q}: ${n}\n`);
  } catch (e) {
    process.stdout.write(`${q}: ERROR ${String(e.message).slice(0, 160)}\n`);
  }
  out.built = new Date().toISOString();
  writeFileSync(OUT, JSON.stringify(out, null, 1));
}
// three searches at a time (a query a finished run already holds is skipped, so a stopped run resumes)
const queue = todo.filter(q => !done.has(q));
await Promise.all(Array.from({ length: SET === 'S5' ? 1 : 3 }, async () => { while (queue.length) await one(queue.shift()); }));
const all = Object.values(out.videos);
process.stdout.write(`${all.length} videos, ${all.filter(v => v.covered).length} already read by an earlier study, ${all.filter(v => v.earlier).length} found by an earlier search set\n`);
