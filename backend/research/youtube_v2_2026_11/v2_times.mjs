// Checks every quote on the Version 2 cards (cards/<video id>.txt, R lines tagged E or I) against the video's saved
// transcript in the Trading Video Lab, and stamps each rule with the caption time where its quote STARTS.
//   node v2_times.mjs [ids...] [--write]     without --write: report only (quote found / not found, old -> new time)
//
// Matching: the transcript the card quotes (transcript.roman.txt for Hindi captions, else transcript.txt) is joined into
// one word stream with each word's caption time; the quote's words are searched in it (lower case, letters and digits
// only). A rule's first listed time is the search anchor: matches from 20 s before it to 120 s after it win over any
// other match (an intro teaser can repeat a sentence); with no anchor, the first match counts. A quote that is not in
// the transcript word for word is reported and its rule keeps its times: fix the quote before export.
import { readFileSync, writeFileSync, existsSync, readdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));
const APP = 'D:/INDIAN MARKET/youtube-video-explainer-reviewed';
const { evidenceFor } = await import('file:///' + APP + '/lib/evidence.mjs');
const args = process.argv.slice(2);
const write = args.includes('--write');
let ids = args.filter(a => !a.startsWith('--'));
if (!ids.length) ids = readdirSync(join(HERE, 'cards')).filter(f => f.endsWith('.txt')).map(f => f.slice(0, -4));

const norm = s => s.toLowerCase().normalize('NFKD').replace(/[\u0300-\u036f]/g, '').replace(/[^\p{L}\p{N}]+/gu, ' ').trim();
const sec = s => { const p = s.split(':').map(Number); return p.length === 3 ? p[0] * 3600 + p[1] * 60 + p[2] : p[0] * 60 + p[1]; };
const fmt = t => t >= 3600 ? `${Math.floor(t / 3600)}:${String(Math.floor(t / 60) % 60).padStart(2, '0')}:${String(t % 60).padStart(2, '0')}`
  : `${String(Math.floor(t / 60)).padStart(2, '0')}:${String(t % 60).padStart(2, '0')}`;

async function stream(id) {
  const e = await evidenceFor(id);
  if (!e) return null;
  const m = JSON.parse(readFileSync(join(e.folder, 'manifest.json'), 'utf8'));
  const roman = join(e.folder, 'transcript.roman.txt');
  const file = existsSync(roman) && m.transcript?.hindi_script ? roman : join(e.folder, 'transcript.txt');
  const words = [];
  for (const line of readFileSync(file, 'utf8').split(/\r?\n/)) {
    const mm = /^\[(\d\d:\d\d:\d\d)\]\s*(.*)$/.exec(line);
    if (!mm) continue;
    const t = sec(mm[1]);
    for (const w of norm(mm[2]).split(' ').filter(Boolean)) words.push({ w, t });
  }
  return words;
}

function find(words, quote, anchor) {
  const q = norm(quote).split(' ').filter(Boolean);
  if (!q.length) return null;
  const hits = [];
  for (let i = 0; i + q.length <= words.length; i++) {
    let ok = true;
    for (let k = 0; k < q.length; k++) if (words[i + k].w !== q[k]) { ok = false; break; }
    if (ok) hits.push(words[i].t);
  }
  if (!hits.length) return null;
  if (anchor == null) return hits[0];
  const near = hits.filter(t => t >= anchor - 20 && t <= anchor + 120);
  return near.length ? near[0] : hits.reduce((a, b) => Math.abs(b - anchor) < Math.abs(a - anchor) ? b : a);
}

let bad = 0, moved = 0, okn = 0;
for (const id of ids) {
  const file = join(HERE, 'cards', id + '.txt');
  if (!existsSync(file)) { console.log(id, 'no card'); continue; }
  const words = await stream(id);
  if (!words) { console.log(id, 'no evidence'); bad++; continue; }
  const lines = readFileSync(file, 'utf8').split(/\r?\n/);
  const out = lines.map(line => {
    const m = /^R\s+(\w+)\s+([EI])\s+(\S+)\s*\|\s*(.*?)\s*\|\s*"(.*)"\s*$/.exec(line);
    if (!m) return line;
    const [, kind, tag, times, text, quote] = m;
    const old = times === '-' ? [] : times.split(',');
    const anchor = old.length ? sec(old[0]) : null;
    const t = find(words, quote, anchor);
    if (t == null) { bad++; console.log(`${id} NOT FOUND [${kind} ${times}] "${quote.slice(0, 90)}"`); return line; }
    okn++;
    const now = fmt(t);
    if (!old.length || old[0] !== now) { moved++; if (!write) console.log(`${id} ${kind} ${times} -> ${now}`); }
    const rest = old.slice(1).filter(x => x !== now);
    return `R ${kind} ${tag} ${[now, ...rest].join(',')} | ${text} | "${quote}"`;
  });
  if (write) writeFileSync(file, out.join('\n'), 'utf8');
}
console.log(`quotes found ${okn}, not found ${bad}, re-timed ${moved}${write ? ' (written)' : ' (dry run)'}`);
