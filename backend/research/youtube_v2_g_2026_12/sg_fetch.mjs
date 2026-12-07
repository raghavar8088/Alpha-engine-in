// Saves each picked video's evidence (details, description, captions; no media) in the Trading Video Lab's evidence
// folder, one video at a time with a pause between, through the Lab's own extractEvidence. A video whose evidence is
// already saved with words is skipped. Picks come from catalogue/picks_G*.tsv (video, channel key, role, why).
//   node sj_fetch.mjs [--file picks_J1.tsv] [--only id,id] [--lang en] [--fresh]
//   node sj_fetch.mjs --whisper id[,id]   audio only, transcribed on this PC with whisper.cpp (the owner allowed audio
//                                          transcription for videos without captions, 4 Dec 2026); never the video
//   node sj_fetch.mjs --status [--file picks_J1.tsv]
import { readFileSync, existsSync, readdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));
const APP = 'D:/INDIAN MARKET/youtube-video-explainer-reviewed';
const { extractEvidence, evidenceFor } = await import('file:///' + APP + '/lib/evidence.mjs');
const args = process.argv.slice(2);
const opt = k => { const i = args.indexOf(k); return i >= 0 ? args[i + 1] : ''; };
const only = new Set(opt('--only').split(',').filter(Boolean));
const lang = opt('--lang');
const fresh = args.includes('--fresh');
const file = opt('--file');
const files = file ? [file] : readdirSync(join(HERE, 'catalogue')).filter(n => /^picks_G.*[.]tsv$/.test(n)).sort();
const rows = files.flatMap(n => readFileSync(join(HERE, 'catalogue', n), 'utf8').split(/\r?\n/).slice(1).filter(Boolean)
  .map(l => l.split('\t')));
const sleep = ms => new Promise(r => setTimeout(r, ms));

async function words(id) {
  const e = await evidenceFor(id);
  if (!e || !existsSync(join(e.folder, 'manifest.json'))) return null;
  return JSON.parse(readFileSync(join(e.folder, 'manifest.json'), 'utf8'));
}

if (args.includes('--status')) {
  for (const [id, key] of rows) {
    const m = await words(id);
    if (!m) { console.log(`${id.padEnd(12)} ${String(key).padEnd(24)} -- none`); continue; }
    console.log(`${id.padEnd(12)} ${String(key).padEnd(24)} ${String(m.transcript?.source || '-').padEnd(36)} ${String(m.transcript?.clean_words || 0).padStart(6)}w ${String(Math.round((m.duration || 0) / 60)).padStart(3)}m | ${String(m.title).slice(0, 70)}`);
  }
  process.exit(0);
}

const wl = opt('--whisper');
if (wl) {
  for (const id of wl.split(',').filter(Boolean)) {
    const t0 = Date.now();
    try {
      const r = await extractEvidence({ source: id, audio: true, fresh: true, lang, onProgress: () => {} });
      const t = r.manifest.transcript || {};
      console.log(`${id}: ${t.source || 'NO TRANSCRIPT'} ${t.clean_words || 0} words (${((Date.now() - t0) / 1000).toFixed(0)} s)`);
    } catch (e) {
      console.log(`${id}: WHISPER FAILED ${String(e.message).slice(0, 200)}`);
    }
  }
  process.exit(0);
}

let n = 0;
for (const [id, key] of rows) {
  if (only.size && !only.has(id)) continue;
  if (!fresh) {
    const m = await words(id);
    if ((m?.transcript?.clean_words || 0) > 0) { console.log(`${id} ${key}: kept (${m.transcript.clean_words} words)`); continue; }
  }
  if (n++) await sleep(4000);
  const t0 = Date.now();
  try {
    const r = await extractEvidence({ source: id, lang, fresh, onProgress: () => {} });
    const t = r.manifest.transcript || {};
    const warn = (r.manifest.warnings || []).filter(w => !/untrusted/.test(w)).join('; ');
    console.log(`${id} ${key}: ${t.source || 'NO CAPTIONS'} ${t.clean_words || 0} words, ${Math.round((r.manifest.duration || 0) / 60)} min (${((Date.now() - t0) / 1000).toFixed(0)} s)${warn ? ' | ' + warn.slice(0, 160) : ''}`);
  } catch (e) {
    console.log(`${id} ${key}: FAILED ${String(e.message).slice(0, 200)}`);
    if (/429|Too Many Requests/i.test(String(e.message))) { console.log('rate limited: stopping'); break; }
  }
}
