// A first look at a saved transcript, to decide whether a video states a complete method: the title and size, then the
// N paragraphs (about 40 seconds each) densest in rule words - entry, stop, target, timeframe, indicator settings, clock
// times, points and ratios - in video order, each cut to `width` characters. Nothing is judged here; the reading is by hand.
//   node sj_scan.mjs <video id> [n=14] [width=520]
//   node sj_scan.mjs <video id> --grep "<regex>" [width]     paragraphs matching a pattern instead
import { readFileSync, existsSync } from 'node:fs';
import { join } from 'node:path';

const APP = 'D:/INDIAN MARKET/youtube-video-explainer-reviewed';
const { evidenceFor } = await import('file:///' + APP + '/lib/evidence.mjs');
const argv = process.argv.slice(2);
const gi = argv.indexOf('--grep');
const pat = gi >= 0 ? new RegExp(argv[gi + 1], 'i') : null;
const pos = argv.filter((a, i) => !a.startsWith('--') && !(gi >= 0 && i === gi + 1));
const [id, nArg, wArg] = pos;
const n = Number(pat ? 999 : (nArg || 14));
const width = Number((pat ? nArg : wArg) || 520);
const e = await evidenceFor(id);
if (!e) { console.log('no evidence for', id); process.exit(1); }
const m = JSON.parse(readFileSync(join(e.folder, 'manifest.json'), 'utf8'));
const roman = join(e.folder, 'transcript.roman.txt');
const file = existsSync(roman) && m.transcript?.hindi_script ? roman : join(e.folder, 'transcript.txt');
console.log(`# ${m.title} | ${m.meta?.channel || ''} | ${m.meta?.upload_date || ''} | ${Math.round(m.duration / 60)} min | ${m.transcript?.source} ${m.transcript?.clean_words}w${file === roman ? ' (Latin letters)' : ''}`);
const chapters = (m.meta?.chapters || []).map(c => { const t = c.start_time ?? c.start ?? 0; return `${Math.floor(t / 60)}:${String(Math.floor(t % 60)).padStart(2, '0')} ${c.title}`; });
if (chapters.length) console.log('chapters: ' + chapters.join(' | ').slice(0, 900));
const lines = readFileSync(file, 'utf8').split(/\r?\n/).filter(Boolean);
const paras = [];
let cur = null;
const sec = s => { const [h, mm, ss] = s.split(':').map(Number); return h * 3600 + mm * 60 + ss; };
for (const line of lines) {
  const mm = /^\[(\d\d:\d\d:\d\d)\]\s*(.*)$/.exec(line);
  if (!mm) continue;
  const t = sec(mm[1]);
  if (!cur || t - cur.t >= 40) { if (cur) paras.push(cur); cur = { t, label: mm[1].replace(/^00:/, ''), text: [] }; }
  cur.text.push(mm[2]);
}
if (cur) paras.push(cur);
// English, plus the romanized Hindi of auto-captions (stop los, taaraget, entree, egjit, kendal, mooving evarej, baje ...)
const RULE = /stop ?loss|stop ?los\b|\bsl\b|stoploss|target|taaraget|taragait|risk (to|reward)|rivaard|reward|1 ?(:|is to|by) ?\d|entry|entree|enter|exit|egjit|rule|niyam|condition|kandeeshan|setting|seting|period|peeriyad|length|time ?frame|taaim phrem|\d+ ?(minute|min|mins|minat|hour)\b|candle|kendal|kaindal|close (above|below)|closes|klos|break(s|out)?|brek|crosses|kros|crossover|moving average|mooving evarej|\bema\b|eemee|\bsma\b|vwap|veedablyooepee|rsi|aaresaaee|macd|emaeseedee|adx|supertrend|super ?trend|sooparatrend|bollinger|bolinjar|atr|pivot|peevat|cpr|open interest|\boi\b|9[:.]\d\d|10[:.]\d\d|\d+ ?baje|\d+ points?|\d+ ?poinT|\d+ ?%|premium|preemiyam|strike|straaik|atm|itm|otm|call|put|\bce\b|\bpe\b|kol|trail|treling|lot|quantity|expiry|eksapaayaree|eksapaayree|gap ?(up|down)|gaip|volume|volyoom|top gainer|top loser|gainers?|losers?|open ?(=|equal|is)? ?(high|low)|opan|previous day|pichhle din|yesterday|52 ?week|relative strength|sector|sektar|screener|scanner|chartink|scan|stock selection|stok|watch ?list|nr7|inside (bar|candle)|first (5|15|30) ?min|pahal[ae]e? (5|15|30)|9[:.]?(15|20|25|30)|camarilla|fibonacci|risk|1 ?percent|%/gi;
const scored = paras.map((p, i) => ({ i, p, s: (p.text.join(' ').match(RULE) || []).length }));
const pick = pat ? scored.filter(x => pat.test(x.p.text.join(' '))) : scored.slice().sort((a, b) => b.s - a.s).slice(0, n).sort((a, b) => a.i - b.i);
for (const x of pick) console.log(`[${x.p.label}] ${x.p.text.join(' ').slice(0, width)}`);
console.log(`(${pick.length} of ${paras.length} paragraphs)`);
