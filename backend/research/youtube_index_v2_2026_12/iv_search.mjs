// Index option buying, Version 2 - batch 2 (2 Dec 2026, the owner's ask: "search YouTube more, pull more strategy
// videos"): YouTube video search for NIFTY option-buying strategies beyond the 100-channel list. Runs each query through
// yt-dlp on YouTube's results page (videos only, flat: no per-video fetch), merges the hits, marks what earlier studies
// already read (registry/covered.json + this study's picks) and writes registry/search_S5.json.
//   node iv_search.mjs [maxPerQuery=40]
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { readFileSync, writeFileSync, existsSync, readdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const run0 = promisify(execFile);
const APP = 'D:/INDIAN MARKET/youtube-video-explainer-reviewed';
const { tool, toolPath } = await import('file:///' + APP + '/lib/tools.mjs');
const HERE = dirname(fileURLToPath(import.meta.url));
const OUT = join(HERE, 'registry', 'search_S5.json');
const N = Number(process.argv[2] || 40);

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

const ytdlp = (args, timeout) => run0(tool('yt-dlp'), args, { timeout, windowsHide: true, maxBuffer: 64 * 1024 * 1024, env: { ...process.env, PATH: toolPath() } });

function covered() {
  const c = new Set(Object.keys(JSON.parse(readFileSync(join(HERE, 'registry', 'covered.json'), 'utf8')).videos || {}));
  for (const f of readdirSync(join(HERE, 'catalogue')).filter(f => /^picks_S\d\.tsv$/.test(f))) {
    for (const line of readFileSync(join(HERE, 'catalogue', f), 'utf8').split(/\r?\n/).slice(1)) {
      const v = line.split('\t')[0];
      if (/^[\w-]{11}$/.test(v)) c.add(v);
    }
  }
  return c;
}

const seen = covered();
const out = existsSync(OUT) ? JSON.parse(readFileSync(OUT, 'utf8')) : { built: '', videos: {} };
for (const q of QUERIES) {
  const url = 'https://www.youtube.com/results?search_query=' + encodeURIComponent(q) + '&sp=EgIQAQ%253D%253D';
  try {
    const { stdout } = await ytdlp(['--ignore-config', '--no-warnings', '--flat-playlist', '-J', '--playlist-end', String(N), url], 180_000);
    const j = JSON.parse(stdout);
    let n = 0;
    for (const e of j.entries || []) {
      if (!/^[\w-]{11}$/.test(e.id || '')) continue;
      const r = out.videos[e.id] || { id: e.id, title: e.title || '', channel: e.channel || e.uploader || '', channel_id: e.channel_id || '',
        duration: e.duration ?? null, views: e.view_count ?? null, queries: [], covered: seen.has(e.id) };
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
const all = Object.values(out.videos);
process.stdout.write(`${all.length} videos, ${all.filter(v => v.covered).length} already read by an earlier study\n`);
