// World Market Info: print one video's saved transcript from the Trading Video Lab, in ~40-second paragraphs with
// their start times (as zg_read.mjs of the gold study), with a compact mode for reading many videos.
//   node wm_read.mjs <id> [--brief N]     every paragraph, cut to N characters (default 260)
//   node wm_read.mjs <id> --rules [--max N]   only paragraphs that state rules (entry, stop, target, settings...)
//   node wm_read.mjs <id> --full [from] [to]  whole paragraphs
import { readFileSync, existsSync } from 'node:fs';
import { join } from 'node:path';

const APP = 'D:/INDIAN MARKET/youtube-video-explainer-reviewed';
const { evidenceFor } = await import('file:///' + APP + '/lib/evidence.mjs');
const argv = process.argv.slice(2);
const flag = k => argv.includes(k);
const num = (k, d) => { const i = argv.indexOf(k); return i >= 0 ? Number(argv[i + 1]) : d; };
const id = argv[0];
const e = await evidenceFor(id);
if (!e) { console.log('no evidence for', id); process.exit(1); }
const m = JSON.parse(readFileSync(join(e.folder, 'manifest.json'), 'utf8'));
const roman = join(e.folder, 'transcript.roman.txt');
const file = existsSync(roman) && m.transcript?.hindi_script ? roman : join(e.folder, 'transcript.txt');
const desc = existsSync(join(e.folder, 'description.txt')) ? readFileSync(join(e.folder, 'description.txt'), 'utf8') : '';
const spons = /(sponsor|affiliate|referral|use (my )?code|sign ?up (bonus|link)|discount|partner(ed)? with|paid promotion|\bad\b)/i;
console.log(`# ${m.title}\n${m.meta?.channel || ''} | ${m.meta?.upload_date || ''} | ${Math.round(m.duration / 60)} min | https://youtu.be/${id}`);
console.log(`transcript: ${m.transcript?.source} (${m.transcript?.clean_words} words)${file === roman ? ', read in Latin letters' : ''}`);
const chapters = (m.meta?.chapters || []).map(c => { const t = c.start_time ?? c.start ?? 0; return `${Math.floor(t / 60)}:${String(Math.floor(t % 60)).padStart(2, '0')} ${c.title}`; });
if (chapters.length) console.log('chapters: ' + chapters.join(' | '));
const d1 = desc.replace(/\s+/g, ' ').trim();
console.log('description: ' + d1.replace(/https?:\/\/\S+/g, '[link]').slice(0, 420));
const sp = desc.split(/\n/).filter(l => spons.test(l)).map(l => l.trim()).slice(0, 4);
if (sp.length) console.log('sponsor/affiliate lines: ' + sp.join(' || ').replace(/https?:\/\/\S+/g, '[link]').slice(0, 400));
console.log('---');
const lines = readFileSync(file, 'utf8').split(/\r?\n/).filter(Boolean);
const sec = s => { const [h, mm, ss] = s.split(':').map(Number); return h * 3600 + mm * 60 + ss; };
const from = flag('--full') ? Number(argv[argv.indexOf('--full') + 1] || 0) || 0 : 0;
const to = flag('--full') ? Number(argv[argv.indexOf('--full') + 2] || 1e9) || 1e9 : 1e9;
let cur = null;
const out = [];
for (const line of lines) {
  const mm = /^\[(\d\d:\d\d:\d\d)\]\s*(.*)$/.exec(line);
  if (!mm) continue;
  const t = sec(mm[1]);
  if (t < from || t > to) continue;
  if (!cur || t - cur.t >= 40) { if (cur) out.push(cur); cur = { t, label: mm[1].replace(/^00:/, ''), text: [] }; }
  cur.text.push(mm[2]);
}
if (cur) out.push(cur);
const RULE = /stop ?loss|stop is|my stop|stop (goes|at|below|above|under|over)|target|take profit|risk (to|reward)|reward|\d ?r\b|1:\d|entry|enter|i (buy|sell|go long|go short)|rule|condition|setting|period|length|time ?frame|\d+ ?(minute|min|hour|hr)\b|candle clos|close[sd]? (above|below|back)|break(s|out)? (above|below|of)|cross|moving average|\bema\b|\bsma\b|bollinger|rsi|vwap|atr|supertrend|macd|stochastic|session|open(ing)? range|previous day|win rate|profit factor|drawdown|backtest|funding|open interest|liquidat|leverage|margin|fee/i;
if (flag('--rules')) {
  const max = num('--max', 40);
  let n = 0, last = -1;
  out.forEach((p, i) => {
    const txt = p.text.join(' ');
    const hits = (txt.match(new RegExp(RULE.source, 'gi')) || []).length;
    if (hits < 2 || n >= max) return;
    if (last >= 0 && i > last + 1) console.log('...');
    console.log(`[${p.label}] ${txt.slice(0, num('--cut', 700))}`);
    n++; last = i;
  });
} else {
  const cut = flag('--full') ? 1e9 : num('--brief', 260);
  for (const p of out) console.log(`[${p.label}] ${p.text.join(' ').slice(0, cut)}`);
}
