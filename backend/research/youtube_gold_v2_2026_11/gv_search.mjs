// Gold Version 2, batch 2 (2 Dec 2026): YouTube searches for gold intraday strategies (the owner: "search in the
// youtube, do more search, get more strategies"). Each query is a yt-dlp YouTube search (titles and channels only, no
// video is opened); results are kept when they are uploads of 4-60 minutes that no study has picked or read
// (registry/covered.json). Output: catalogue/search_b2.json (every hit with the queries that found it).
//   node gv_search.mjs [n=30]
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { readFileSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const run0 = promisify(execFile);
const APP = 'D:/INDIAN MARKET/youtube-video-explainer-reviewed';
const { tool, toolPath } = await import('file:///' + APP + '/lib/tools.mjs');
const HERE = dirname(fileURLToPath(import.meta.url));
const N = Number(process.argv[2] || 30);
const WAVE = Number(process.argv[3] || 1);      // wave 2: the second list of queries, written to search_b2w2.json

export const QUERIES = [
  'XAUUSD scalping strategy rules', 'gold scalping strategy 1 minute', 'gold scalping strategy 5 minute chart',
  'gold day trading strategy entry stop loss take profit', 'XAUUSD London session breakout strategy',
  'XAUUSD New York session strategy', 'gold opening range breakout strategy', 'XAUUSD Asian range breakout strategy',
  'gold trading strategy backtested rules', 'XAUUSD EMA crossover strategy', 'gold RSI strategy XAUUSD',
  'XAUUSD bollinger bands strategy', 'gold supertrend strategy', 'XAUUSD VWAP strategy', 'gold fair value gap strategy',
  'XAUUSD break and retest strategy', 'gold mean reversion intraday strategy', 'XAUUSD 15 minute strategy',
  'gold trading strategy hindi', 'XAUUSD price action strategy simple rules', 'gold MACD strategy',
  'XAUUSD pivot point strategy', 'gold heikin ashi strategy', 'XAUUSD order block strategy',
  'gold intraday trading strategy delta exchange', 'XAUUSD trend following strategy intraday',
  'gold inside bar strategy', 'XAUUSD engulfing candle strategy',
];
export const QUERIES2 = [
  'XAUUSD 3 EMA scalping strategy', 'gold stochastic strategy', 'XAUUSD ATR stop loss strategy', 'gold ichimoku strategy',
  'XAUUSD donchian channel breakout', 'gold keltner channel strategy', 'XAUUSD parabolic SAR strategy', 'gold CCI strategy',
  'XAUUSD ADX strategy', 'gold williams percent range strategy', 'XAUUSD double top double bottom strategy',
  'gold first candle strategy', 'XAUUSD 9 EMA 21 EMA scalping', 'gold 200 EMA strategy', 'XAUUSD support resistance breakout rules',
  'gold liquidity sweep strategy rules', 'XAUUSD monday gap strategy', 'gold fibonacci retracement strategy',
  'gold trading strategy telugu', 'gold trading strategy tamil', 'XAUUSD tradingview strategy backtest',
  'gold range trading strategy', 'XAUUSD momentum strategy intraday', 'gold hammer candle strategy', 'XAUUSD SMC strategy simple',
];

const ytdlp = (args) => run0(tool('yt-dlp'), args, { env: { ...process.env, PATH: toolPath() }, maxBuffer: 1 << 27, timeout: 180_000 });
const covered = JSON.parse(readFileSync(join(HERE, 'registry', 'covered.json'), 'utf8')).videos;
const hits = {};
let i = 0;
const QS = WAVE === 2 ? QUERIES2 : QUERIES;
for (const q of QS) {
  i++;
  try {
    const { stdout } = await ytdlp(['--ignore-config', '--no-warnings', '--flat-playlist', '-J', `ytsearch${N}:${q}`]);
    const j = JSON.parse(stdout);
    let kept = 0;
    for (const e of j.entries || []) {
      const id = e.id, dur = e.duration || 0;
      if (!/^[\w-]{11}$/.test(id || '') || covered[id] || dur < 240 || dur > 3600 || e.live_status === 'is_live' || e.live_status === 'was_live') continue;
      const h = hits[id] || (hits[id] = { id, title: e.title || '', channel: e.channel || e.uploader || '', channelId: e.channel_id || '',
        minutes: Math.round(dur / 60), views: e.view_count ?? null, queries: [] });
      h.queries.push(q);
      kept++;
    }
    console.log(`${String(i).padStart(2)} ${q}: ${(j.entries || []).length} results, ${kept} new`);
  } catch (err) {
    console.log(`${String(i).padStart(2)} ${q}: FAILED ${String(err.message).slice(0, 120)}`);
  }
  await new Promise(r => setTimeout(r, 2500));
}
const list = Object.values(hits).sort((a, b) => b.queries.length - a.queries.length || (b.views || 0) - (a.views || 0));
writeFileSync(join(HERE, 'catalogue', WAVE === 2 ? 'search_b2w2.json' : 'search_b2.json'), JSON.stringify({ built: new Date().toISOString(), queries: QS, n: N, hits: list }, null, 1));
console.log(`${list.length} distinct new videos from ${new Set(list.map(h => h.channel)).size} channels`);
