// Reading order aid: how rule-dense is each saved, unread transcript? Counts lines naming an indicator with a setting,
// a stop, a target / risk-reward, an entry trigger and a session or time - per 1,000 words - so the transcripts most
// likely to state complete, codeable rules are read first. It decides only the ORDER of reading, never a verdict.
//   node g100_density.mjs [n=60]   -> catalogue/density.json and the top n
import { readFileSync, writeFileSync, existsSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));
const APP = 'D:/INDIAN MARKET/youtube-video-explainer-reviewed';
const { evidenceFor } = await import('file:///' + APP + '/lib/evidence.mjs');
const n = Number(process.argv[2] || 60);
const P = {
  ind: /\b(ema|sma|moving average|rsi|macd|vwap|bollinger|super ?trend|stochastic|atr|fibonacci|fib|adx|ichimoku|parabolic|sar|volume)\b/i,
  num: /\b(\d{1,3})\b.*\b(ema|sma|period|length|rsi|candle|minute|pips?|points?|dollars?)\b|\b(ema|sma|rsi|period|length)\s*\d{1,3}\b/i,
  stop: /stop ?loss|stop ?los|my stop|stop (goes|at|below|above|under|is)|\bsl\b/i,
  tgt: /take ?profit|target|risk (to )?reward|\b1 ?: ?[1-5](\.\d)?\b|\b[1-5] ?r\b|one to (one|two|three)|1 to [1-5]|\btp\b/i,
  entry: /\b(enter|entry|buy|sell|long|short)\b.*\b(when|once|after|if|above|below|close|closes|break|breaks|cross|crosses)\b/i,
  time: /\b(london|new york|asian|session|open|am|pm|o'?clock|ist|est|utc)\b/i,
};
const scr = JSON.parse(readFileSync(join(HERE, 'catalogue', 'screen.json'), 'utf8'));
const out = {};
for (const [id, e] of Object.entries(scr)) {
  if (e.read || e.words < 300) continue;
  const ev = await evidenceFor(id);
  if (!ev) continue;
  const roman = join(ev.folder, 'transcript.roman.txt');
  const f = existsSync(roman) ? roman : join(ev.folder, 'transcript.txt');
  if (!existsSync(f)) continue;
  const lines = readFileSync(f, 'utf8').split(/\r?\n/).filter(Boolean);
  const c = Object.fromEntries(Object.entries(P).map(([k, re]) => [k, lines.filter((l) => re.test(l)).length]));
  const k = 1000 / Math.max(e.words, 1);
  // all of stop, target and entry are needed; indicator settings and times make a rule codeable
  const score = (Math.min(c.stop, 12) + Math.min(c.tgt, 12)) * k * (c.stop && c.tgt ? 1 : 0.2)
    + Math.min(c.entry, 15) * k * 0.6 + Math.min(c.num, 15) * k * 0.8 + Math.min(c.ind, 20) * k * 0.3 + Math.min(c.time, 15) * k * 0.2;
  out[id] = { ...c, words: e.words, cat: e.cat, channel: e.channel, title: e.title, minutes: e.minutes, score: Math.round(score * 10) / 10 };
}
writeFileSync(join(HERE, 'catalogue', 'density.json'), JSON.stringify(out, null, 1));
const top = Object.entries(out).sort((a, b) => b[1].score - a[1].score);
console.log(`${top.length} unread transcripts scored; top ${n}:`);
for (const [id, x] of top.slice(0, n)) {
  console.log(`${String(x.score).padStart(5)} ${id} ${x.cat.padEnd(12)} ${String(x.words).padStart(5)}w ind${x.ind} num${x.num} st${x.stop} tg${x.tgt} | ${x.channel.slice(0, 18).padEnd(18)} | ${x.title.slice(0, 70)}`);
}
