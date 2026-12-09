// Screens every pick whose captions are saved: does the transcript mention a stop and a target anywhere (word search)?
// A reading aid only - it decides which transcripts are read in full first; a transcript with neither word is listed
// as "screened out" (no stop or no target ever mentioned), never as a strategy.
//   node g100_screen.mjs            -> catalogue/screen.json and a summary
import { readFileSync, writeFileSync, existsSync, readdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));
const APP = 'D:/INDIAN MARKET/youtube-video-explainer-reviewed';
const { evidenceFor } = await import('file:///' + APP + '/lib/evidence.mjs');
const STOP = /stop ?loss|stop ?los|my stop|stop (goes|at|below|above|under|is)|esael|\bsl\b/i;
const TGT = /take ?profit|target|taaraget|risk (to )?reward|\b1 ?: ?[1-5](\.\d)?\b|\b[1-5] ?r\b|one to (one|two|three)|1 to [1-5]|\btp\b/i;
const files = readdirSync(join(HERE, 'catalogue')).filter(n => /^picks.*[.]tsv$/.test(n)).sort();
const rows = files.flatMap(n => readFileSync(join(HERE, 'catalogue', n), 'utf8').split(/\r?\n/).slice(1).filter(Boolean).map(l => l.split('\t')));
const out = {};
let saved = 0, both = 0;
for (const [id, cat, channel, minutes, title] of rows) {
  const e = await evidenceFor(id);
  if (!e || !existsSync(join(e.folder, 'manifest.json'))) continue;
  const m = JSON.parse(readFileSync(join(e.folder, 'manifest.json'), 'utf8'));
  const words = m.transcript?.clean_words || 0;
  const roman = join(e.folder, 'transcript.roman.txt');
  const f = existsSync(roman) && m.transcript?.hindi_script ? roman : join(e.folder, 'transcript.txt');
  const text = existsSync(f) ? readFileSync(f, 'utf8') : '';
  const lines = text.split(/\r?\n/).filter(Boolean);
  const s = lines.filter(l => STOP.test(l)).length, t = lines.filter(l => TGT.test(l)).length;
  saved++;
  if (s && t) both++;
  out[id] = { cat, channel, title, minutes: Math.round((m.duration || 0) / 60), words, stop: s, target: t,
    lang: m.transcript?.hindi_script ? 'hi' : (m.transcript?.language || m.transcript?.source || ''), upload: m.meta?.upload_date || '',
    read: existsSync(join(HERE, 'read', id + '.json')) };
}
writeFileSync(join(HERE, 'catalogue', 'screen.json'), JSON.stringify(out, null, 1));
console.log(`${rows.length} picks, ${saved} saved, ${both} mention a stop and a target, ${Object.values(out).filter(x => x.read).length} read`);
