// Gold scalping list, set 8 on (13 Dec 2026): the owner's "I want more gold scalping strategies, search in the youtube,
// get videos, analyse videos, extract". YouTube searches worded apart from the YouTube 50 / 100 studies' (g50_search,
// g100_search), plus newest-first searches (ytsearchdate) that reach uploads those studies could not have seen. Each
// query is a yt-dlp YouTube search (titles and channels only, no video is opened). A hit is kept when it is an upload
// of 4-60 minutes (no live stream) that no study has picked or read (registry/covered.json, rebuilt by gsc_covered.py
// first) and that is not already a row of catalogue/list.tsv. Output: catalogue/search_w<wave>.json (every kept hit,
// with the queries that found it).
//   node gsc_search.mjs [--wave 1] [--n 40] [--fresh]
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { readFileSync, writeFileSync, existsSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const run0 = promisify(execFile);
const APP = 'D:/INDIAN MARKET/youtube-video-explainer-reviewed';
const { tool, toolPath } = await import('file:///' + APP + '/lib/tools.mjs');
const HERE = dirname(fileURLToPath(import.meta.url));
const args = process.argv.slice(2);
const opt = (k, d) => { const i = args.indexOf(k); return i >= 0 ? args[i + 1] : d; };
const WAVE = opt('--wave', '1');
const N = Number(opt('--n', '40'));

// [search kind, words]: 'r' = YouTube's relevance order, 'd' = newest first
export const QUERIES = {
  '1': [
    ['r', 'gold scalping strategy simple rules'],
    ['r', 'XAUUSD scalping strategy for beginners step by step'],
    ['r', 'best gold scalping strategy 1 minute chart'],
    ['r', 'gold scalping strategy 5 minute timeframe entry exit'],
    ['r', 'XAUUSD scalping strategy high win rate tested'],
    ['r', 'gold scalping strategy EMA 50 200 pullback'],
    ['r', 'XAUUSD scalping EMA 8 21 crossover'],
    ['r', 'gold scalping RSI 14 overbought oversold 1 minute'],
    ['r', 'XAUUSD scalping MACD crossover 5 minute'],
    ['r', 'gold scalping stochastic RSI strategy'],
    ['r', 'XAUUSD scalping bollinger bands 1 minute'],
    ['r', 'gold scalping VWAP EMA strategy'],
    ['r', 'XAUUSD scalping supertrend 1 minute'],
    ['r', 'gold scalping parabolic SAR EMA'],
    ['r', 'XAUUSD scalping ADX strategy'],
    ['r', 'gold scalping keltner channel'],
    ['r', 'XAUUSD scalping donchian channel'],
    ['r', 'gold scalping heikin ashi 1 minute'],
    ['r', 'gold scalping CCI strategy'],
    ['r', 'XAUUSD scalping williams percent range'],
    ['r', 'XAUUSD scalping ATR trailing stop'],
    ['r', 'gold scalping strategy 1:2 risk reward rules'],
    ['r', 'XAUUSD scalping London session 1 minute strategy'],
    ['r', 'gold scalping New York open 5 minute strategy'],
    ['r', 'XAUUSD opening range breakout 1 minute'],
    ['r', 'gold scalping previous candle high low breakout'],
    ['r', 'XAUUSD scalping first 15 minute candle'],
    ['r', 'gold scalping round number strategy'],
    ['r', 'XAUUSD scalping pivot point bounce'],
    ['r', 'gold scalping support resistance 1 minute rules'],
    ['r', 'XAUUSD scalping engulfing candle 1 minute'],
    ['r', 'gold scalping inside bar 5 minute'],
    ['r', 'gold scalping fair value gap 1 minute rules'],
    ['r', 'XAUUSD scalping break of structure entry 1 minute'],
    ['r', 'gold scalping liquidity sweep 5 minute rules'],
    ['r', 'gold scalping trend line break 1 minute'],
    ['r', 'XAUUSD scalping 15 minute strategy'],
    ['r', 'gold scalping strategy hindi rules'],
    ['r', 'gold scalping strategy backtested 100 trades'],
    ['r', 'XAUUSD scalping strategy tradingview backtest'],
    ['r', 'gold scalping strategy prop firm'],
    ['r', 'gold scalping 2 EMA strategy'],
    ['r', 'XAUUSD scalping volume strategy'],
    ['r', 'gold scalping momentum candle strategy'],
    ['r', 'XAUUSD 3 minute scalping strategy'],
    ['d', 'gold scalping strategy'],
    ['d', 'XAUUSD scalping strategy'],
    ['d', 'gold 1 minute scalping strategy'],
    ['d', 'XAUUSD 5 minute strategy'],
    ['d', 'gold scalping indicator strategy'],
  ],
  // wave 2: wave 1's five newest-first searches again, through YouTube's results page sorted by upload date (this
  // yt-dlp has no 'ytsearchdate' scheme, so wave 1's five failed)
  '2': [
    ['d', 'gold scalping strategy'],
    ['d', 'XAUUSD scalping strategy'],
    ['d', 'gold 1 minute scalping strategy'],
    ['d', 'XAUUSD 5 minute strategy'],
    ['d', 'gold scalping indicator strategy'],
  ],
};

const ytdlp = (a) => run0(tool('yt-dlp'), a, { env: { ...process.env, PATH: toolPath() }, maxBuffer: 1 << 27, timeout: 180_000 });
const covered = JSON.parse(readFileSync(join(HERE, 'registry', 'covered.json'), 'utf8')).videos;
const listed = new Set(readFileSync(join(HERE, 'catalogue', 'list.tsv'), 'utf8').split(/\r?\n/).slice(1).map(l => l.split('\t')[1]).filter(Boolean));
const out = join(HERE, 'catalogue', `search_w${WAVE}.json`);
if (existsSync(out) && !args.includes('--fresh')) { console.log(`wave ${WAVE}: already searched (${out})`); process.exit(0); }

const hits = {};
let i = 0, total = 0;
for (const [kind, q] of QUERIES[WAVE]) {
  i++;
  try {
    const target = kind === 'd'
      ? `https://www.youtube.com/results?search_query=${encodeURIComponent(q)}&sp=CAI%253D`   // sorted by upload date
      : `ytsearch${N}:${q}`;
    const { stdout } = await ytdlp(['--ignore-config', '--no-warnings', '--flat-playlist', '--playlist-end', String(N), '-J', target]);
    const j = JSON.parse(stdout);
    let kept = 0;
    total += (j.entries || []).length;
    for (const e of j.entries || []) {
      const id = e.id, dur = e.duration || 0;
      if (!/^[\w-]{11}$/.test(id || '') || covered[id] || listed.has(id) || dur < 240 || dur > 3600
        || e.live_status === 'is_live' || e.live_status === 'was_live') continue;
      const h = hits[id] || (hits[id] = { id, title: e.title || '', channel: e.channel || e.uploader || '', channelId: e.channel_id || '',
        minutes: Math.round(dur / 60), views: e.view_count ?? null, queries: [] });
      h.queries.push(`${kind}:${q}`);
      kept++;
    }
    console.log(`${String(i).padStart(2)} ${kind} ${q}: ${(j.entries || []).length} results, ${kept} new`);
  } catch (err) {
    console.log(`${String(i).padStart(2)} ${kind} ${q}: FAILED ${String(err.message).slice(0, 120)}`);
  }
  await new Promise(r => setTimeout(r, 2500));
}
const list = Object.values(hits).sort((a, b) => b.queries.length - a.queries.length || (b.views || 0) - (a.views || 0));
writeFileSync(out, JSON.stringify({ built: new Date().toISOString(), wave: WAVE, queries: QUERIES[WAVE], n: N, results: total, hits: list }, null, 1));
console.log(`wave ${WAVE}: ${total} results, ${list.length} distinct new videos from ${new Set(list.map(h => h.channel)).size} channels`);
