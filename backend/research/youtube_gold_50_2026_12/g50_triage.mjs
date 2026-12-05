// Triage of saved transcripts for coding: per video, whether it states a stop and a target anywhere (word search over
// the whole transcript), with the first matches. A reading aid only: the decision is made by reading the rules.
//   node g50_triage.mjs id,id,...
import { readFileSync, existsSync } from 'node:fs';
import { join } from 'node:path';

const APP = 'D:/INDIAN MARKET/youtube-video-explainer-reviewed';
const { evidenceFor } = await import('file:///' + APP + '/lib/evidence.mjs');
const STOP = /stop ?loss|stop ?los|my stop|stop (goes|at|below|above|under|is)|esael|\bsl\b/i;
const TGT = /take ?profit|target|taaraget|risk (to )?reward|\b1 ?: ?[1-5](\.\d)?\b|\b[1-5] ?r\b|one to (one|two|three)|1 to [1-5]/i;
for (const id of (process.argv[2] || '').split(',').filter(Boolean)) {
  const e = await evidenceFor(id);
  if (!e || !existsSync(join(e.folder, 'manifest.json'))) { console.log(`${id}: not saved yet`); continue; }
  const m = JSON.parse(readFileSync(join(e.folder, 'manifest.json'), 'utf8'));
  const roman = join(e.folder, 'transcript.roman.txt');
  const f = existsSync(roman) && m.transcript?.hindi_script ? roman : join(e.folder, 'transcript.txt');
  const text = existsSync(f) ? readFileSync(f, 'utf8') : '';
  const lines = text.split(/\r?\n/).filter(Boolean);
  const hit = re => lines.filter(l => re.test(l)).slice(0, 3).map(l => l.slice(0, 150));
  const s = hit(STOP), t = hit(TGT);
  console.log(`\n${id} | ${String(m.title).slice(0, 80)} | ${m.transcript?.clean_words || 0}w | stop:${s.length ? 'Y' : 'n'} target:${t.length ? 'Y' : 'n'}`);
  for (const x of s.slice(0, 2)) console.log('   S ' + x);
  for (const x of t.slice(0, 2)) console.log('   T ' + x);
}
