// World Market Info (BTC), YouTube discovery (28 Nov 2026). Runs YouTube searches through the Trading Video Lab's
// yt-dlp (flat listings: id, title, channel, length, views; no media, no captions), plus the brief's seed videos and
// Delta India's channel listing, and writes catalogue/candidates.json. Nothing is analysed here: a candidate is only
// a title until its transcript is read.
//   node wm_discover.mjs            (search + seeds)
//   node wm_discover.mjs --report   (print the catalogue)
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { readFileSync, writeFileSync, existsSync, mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const run = promisify(execFile);
const APP = 'D:/INDIAN MARKET/youtube-video-explainer-reviewed';
const { tool } = await import('file:///' + APP + '/lib/tools.mjs');
const HERE = dirname(fileURLToPath(import.meta.url));
const OUT = join(HERE, 'catalogue', 'candidates.json');
mkdirSync(join(HERE, 'catalogue'), { recursive: true });
const sleep = ms => new Promise(r => setTimeout(r, ms));

export const QUERIES = [
  ['funding_oi', 'bitcoin funding rate open interest explained'],
  ['perps', 'perpetual futures funding rate how it works bitcoin'],
  ['orderflow', 'bitcoin order flow trading bookmap heatmap'],
  ['onchain', 'bitcoin on-chain analysis realized price MVRV'],
  ['halving', 'bitcoin halving explained supply schedule'],
  ['backtest', 'bitcoin trading strategy backtest results'],
  ['breakout', 'bitcoin breakout trading strategy rules'],
  ['liquidation', 'bitcoin liquidation cascade explained leverage'],
  ['delta_india', 'delta exchange india bitcoin futures tutorial'],
  ['delta_options_hi', 'delta exchange bitcoin options strategy hindi'],
  ['options_iv', 'bitcoin options implied volatility explained deribit'],
  ['basis', 'bitcoin basis trade cash and carry futures'],
  ['vwap', 'bitcoin VWAP trading strategy'],
  ['structure', 'bitcoin market structure spot vs futures explained'],
  ['weekend', 'bitcoin weekend trading volatility session'],
  ['etf', 'bitcoin ETF flows explained institutional'],
  ['macro', 'bitcoin FOMC CPI macro impact price'],
  ['hindi_trading', 'bitcoin trading strategy hindi price action'],
  ['fundamentals', 'how bitcoin works UTXO mining explained'],
  ['mean_reversion', 'bitcoin mean reversion trading strategy'],
];
const SEEDS = ['GgDLdZPAX8I', '-ZwpExnh6oM'];                       // the brief's discovery seeds (Glassnode, Bookmap)
const DELTA_CHANNEL = 'https://www.youtube.com/channel/UCaw-1cUd74wvEatvZna0TzQ/videos';

async function flat(target, n) {
  const yt = tool('yt-dlp');
  const args = ['--flat-playlist', '--dump-single-json', '--no-warnings', '--playlist-end', String(n), target];
  const { stdout } = await run(yt, args, { maxBuffer: 64 * 1024 * 1024, timeout: 120000 });
  const j = JSON.parse(stdout);
  return (j.entries || [j]).filter(e => e && e.id);
}

function row(e, via, query) {
  return { id: e.id, title: e.title || null, channel: e.channel || e.uploader || null, channel_id: e.channel_id || null,
           duration_s: e.duration ?? null, views: e.view_count ?? null, live: e.live_status || null,
           url: `https://www.youtube.com/watch?v=${e.id}`, via, query, found_at: new Date().toISOString() };
}

if (process.argv.includes('--report')) {
  const c = JSON.parse(readFileSync(OUT, 'utf8'));
  const by = {};
  for (const r of c.candidates) (by[r.channel] ||= []).push(r);
  console.log(`${c.candidates.length} candidates, ${Object.keys(by).length} channels`);
  for (const [ch, rs] of Object.entries(by).sort((a, b) => b[1].length - a[1].length))
    console.log(`${String(rs.length).padStart(3)}  ${ch}: ${rs.slice(0, 3).map(r => r.title).join(' | ').slice(0, 150)}`);
  process.exit(0);
}

const seen = new Map(existsSync(OUT) ? JSON.parse(readFileSync(OUT, 'utf8')).candidates.map(r => [r.id, r]) : []);
const log = [];
for (const [key, q] of QUERIES) {
  try {
    const es = await flat(`ytsearch10:${q}`, 10);
    let n = 0;
    for (const e of es) if (!seen.has(e.id)) { seen.set(e.id, row(e, 'search', key)); n++; }
    log.push(`${key}: ${es.length} results, ${n} new`);
  } catch (err) {
    log.push(`${key}: FAILED ${String(err.message).slice(0, 160)}`);
    if (/429|Too Many Requests/i.test(String(err.message))) break;
  }
  await sleep(2500);
}
for (const id of SEEDS) {
  try {
    const es = await flat(`https://www.youtube.com/watch?v=${id}`, 1);
    for (const e of es) seen.set(e.id, { ...row(e, 'seed', 'brief seed'), ...(seen.get(e.id) || {}), via: 'seed' });
    log.push(`seed ${id}: ok`);
  } catch (err) { log.push(`seed ${id}: FAILED ${String(err.message).slice(0, 160)}`); }
  await sleep(2000);
}
try {
  const es = await flat(DELTA_CHANNEL, 40);
  let n = 0;
  for (const e of es) if (!seen.has(e.id)) { seen.set(e.id, { ...row(e, 'channel', 'Delta India channel listing'),
    channel: e.channel || 'Delta Exchange India', channel_id: 'UCaw-1cUd74wvEatvZna0TzQ' }); n++; }
  log.push(`Delta India channel: ${es.length} listed, ${n} new`);
} catch (err) { log.push(`Delta India channel: FAILED ${String(err.message).slice(0, 160)}`); }
const candidates = [...seen.values()];
writeFileSync(OUT, JSON.stringify({ built_at: new Date().toISOString(), queries: QUERIES, seeds: SEEDS, log, candidates }, null, 1));
console.log(log.join('\n'));
console.log(`${candidates.length} candidates in ${OUT}`);
