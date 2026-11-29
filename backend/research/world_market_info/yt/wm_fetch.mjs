// World Market Info (BTC): saves each picked video's evidence (details, description, captions; NO media) in the
// Trading Video Lab's evidence folder, one video at a time with a pause, through the Lab's own extractEvidence.
// Videos whose evidence is already saved are kept. A video without captions is reported, never transcribed here.
//   node wm_fetch.mjs [--only id,id]        node wm_fetch.mjs --status
import { readFileSync, existsSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));
const APP = 'D:/INDIAN MARKET/youtube-video-explainer-reviewed';
const { extractEvidence, evidenceFor } = await import('file:///' + APP + '/lib/evidence.mjs');
const args = process.argv.slice(2);
const opt = k => { const i = args.indexOf(k); return i >= 0 ? args[i + 1] : ''; };
const only = new Set(opt('--only').split(',').filter(Boolean));
const rows = readFileSync(join(HERE, 'catalogue', 'picks.tsv'), 'utf8').split(/\r?\n/).slice(1).filter(Boolean).map(l => l.split('\t'));
const sleep = ms => new Promise(r => setTimeout(r, ms));

async function manifestOf(id) {
  const e = await evidenceFor(id);
  if (!e || !existsSync(join(e.folder, 'manifest.json'))) return null;
  return { folder: e.folder, m: JSON.parse(readFileSync(join(e.folder, 'manifest.json'), 'utf8')) };
}

if (args.includes('--status')) {
  const out = [];
  for (const [id, key, , lang] of rows) {
    const x = await manifestOf(id);
    const t = x?.m?.transcript || {};
    out.push({ id, key, lang, source: t.source || null, words: t.clean_words || 0, minutes: Math.round((x?.m?.duration || 0) / 60),
               title: x?.m?.title || null, channel: x?.m?.meta?.channel || null, upload_date: x?.m?.meta?.upload_date || null });
    console.log(`${id.padEnd(12)} ${key.padEnd(30)} ${String(t.source || '-').padEnd(30)} ${String(t.clean_words || 0).padStart(6)}w ${String(Math.round((x?.m?.duration || 0) / 60)).padStart(3)}m`);
  }
  writeFileSync(join(HERE, 'catalogue', 'status.json'), JSON.stringify(out, null, 1));
  process.exit(0);
}

let n = 0;
for (const [id, key, , lang] of rows) {
  if (only.size && !only.has(id)) continue;
  const have = await manifestOf(id);
  if ((have?.m?.transcript?.clean_words || 0) > 0) { console.log(`${id} ${key}: kept (${have.m.transcript.clean_words} words)`); continue; }
  if (n++) await sleep(5000);
  const t0 = Date.now();
  try {
    const r = await extractEvidence({ source: id, lang: lang === 'hi' ? 'hi' : '', onProgress: () => {} });
    const t = r.manifest.transcript || {};
    console.log(`${id} ${key}: ${t.source || 'NO CAPTIONS'} ${t.clean_words || 0} words, ${Math.round((r.manifest.duration || 0) / 60)} min (${((Date.now() - t0) / 1000).toFixed(0)} s)`);
  } catch (e) {
    console.log(`${id} ${key}: FAILED ${String(e.message).slice(0, 200)}`);
    if (/429|Too Many Requests/i.test(String(e.message))) { console.log('rate limited: stopping'); break; }
  }
}
