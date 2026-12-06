// Replaces passages of a Whisper transcript in a video's evidence folder with a re-decode of the same audio (e.g. beam
// search where greedy decoding looped), and rewrites the Lab's transcript files the way sj_whisper.mjs does. Each
// passage: the offset (seconds) where the clip starts and the clip's .srt (times relative to the clip). Cues of the old
// transcript that start inside a re-decoded span are dropped; the manifest records what was spliced and how.
//   node sj_splice.mjs <video id> "<how it was decoded>" <offset_s>:<clip.srt> [<offset_s>:<clip.srt> ...]
import { existsSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';

const APP = 'D:/INDIAN MARKET/youtube-video-explainer-reviewed';
const lib = n => import('file:///' + APP + '/lib/' + n);
const { listEvidence } = await lib('evidence.mjs');
const { cleanCues, hasDevanagari, parseCaptions, romanize, transcriptText } = await lib('text.mjs');

const [id, how, ...parts] = process.argv.slice(2);
if (!id || !how || !parts.length) { console.log('usage: node sj_splice.mjs <id> "<how>" <offset_s>:<clip.srt> ...'); process.exit(2); }
const ev = (await listEvidence()).find(e => e.id === id);
if (!ev) throw new Error('no evidence folder for ' + id);
const folder = ev.folder;
const rawFile = existsSync(join(folder, 'transcript.whisper.json')) ? 'transcript.whisper.json' : 'transcript.json';
let raw = JSON.parse(readFileSync(join(folder, rawFile), 'utf8'));
const spans = [];
for (const p of parts) {
  const k = p.indexOf(':');
  const off = Number(p.slice(0, k)), file = p.slice(k + 1);
  const cues = parseCaptions(readFileSync(file, 'utf8')).map(c => ({ ...c, start: c.start + off, end: c.end + off }));
  const lo = off, hi = Math.max(off, ...cues.map(c => c.end));
  raw = raw.filter(c => c.start < lo || c.start >= hi).concat(cues);
  spans.push([lo, hi]);
}
raw.sort((a, b) => a.start - b.start);
const { cues, stats } = cleanCues(raw);
const dev = cues.some(c => hasDevanagari(c.text));
const w = (n, v) => writeFileSync(join(folder, n), typeof v === 'string' ? v : JSON.stringify(v, null, 2), 'utf8');
w('transcript.whisper.json', raw);
w('transcript.json', raw);
w('transcript.clean.json', cues);
w('transcript.txt', transcriptText(cues));
if (dev) w('transcript.roman.txt', transcriptText(cues.map(c => ({ ...c, text: romanize(c.text) }))));
const mf = JSON.parse(readFileSync(join(folder, 'manifest.json'), 'utf8'));
mf.transcript = { ...(mf.transcript || {}), raw_words: stats.rawWords, clean_words: stats.cleanWords, repeat_ratio: stats.ratio, hindi_script: dev };
const fmt = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`;
mf.warnings = mf.warnings || [];
mf.warnings.unshift(`Passages ${spans.map(([a, b]) => fmt(a) + '-' + fmt(b)).join(', ')} re-decoded (${how}) and spliced in by list J's sj_splice.mjs on ${new Date().toISOString()}.`);
w('manifest.json', mf);
console.log(`${id}: spliced ${spans.length} passage(s) ${spans.map(([a, b]) => fmt(a) + '-' + fmt(b)).join(', ')}; ${stats.cleanWords} words, ${cues.length} lines -> ${folder}`);
