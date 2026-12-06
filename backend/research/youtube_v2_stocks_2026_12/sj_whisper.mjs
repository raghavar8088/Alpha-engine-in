// Transcribes caption-less list-J videos on this PC with whisper.cpp, one video at a time, into the Trading Video
// Lab's own evidence format (transcript.json / .clean.json / .txt / .roman.txt and the manifest's transcript block),
// so sj_read, sj_scan and sj_quotes read them like any other evidence folder.
//
// Why not the Lab's own Whisper run: with its carried text context the small model sometimes repeats one sentence for
// the whole video (VmuDdwpIPvI, aP6Mqm4EZqk, 5p5aUED_k6I on 5 Dec 2026). This runs the same model and threads with
// --max-context 0 (no text carried from one window to the next), the usual cure for those loops. The Lab's code is
// not changed. Audio only, never the video (the owner allowed audio transcription for videos without captions).
//
//   node sj_whisper.mjs id[:lang][,id[:lang]...] [--threads 8] [--slots 1]
//        lang: hi, ta, te, kn, ml, mr, gu, bn, en; none = auto-detect
//
// A video whose newest evidence folder already holds its audio (an earlier run that timed out or looped) reuses it;
// otherwise the Lab downloads the audio into a new folder (its own Whisper step skipped). Before each video the queue
// waits until fewer than --slots whisper-cli runs are going (default 1: one at a time). Four runs of 8 threads at once
// (32 threads on this PC's 16) made every one of them time out on 5 Dec; two queues of --threads 4 --slots 2 keep the
// total at 8. Speed on 5 Dec, small model, max-context 0, beam 5: about 1-2x the audio's length per video at 8 threads.
import { execFileSync } from 'node:child_process';
import { existsSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';

const APP = 'D:/INDIAN MARKET/youtube-video-explainer-reviewed';
const lib = n => import('file:///' + APP + '/lib/' + n);
const { extractEvidence, listEvidence } = await lib('evidence.mjs');
const { cleanCues, hasDevanagari, parseCaptions, romanize, transcriptText } = await lib('text.mjs');
const { run } = await lib('yt.mjs');
const { tool } = await lib('tools.mjs');

// --model turbo (default since 6 Dec): whisper.cpp's large-v3-turbo, q5_0 (ggml-large-v3-turbo-q5_0.bin, 547 MB, from
// huggingface.co/ggerganov/whisper.cpp): on the passages where the small model looped (Hindi), it gave clean sentences at
// about the same speed (its decoder has 4 layers). --model small keeps the old model.
const argv = process.argv.slice(2);
const opt = (k, d) => { const i = argv.indexOf(k); return i >= 0 ? argv[i + 1] : d; };
const MODELS = { turbo: ['C:\\Tools\\whisper\\ggml-large-v3-turbo-q5_0.bin', 'large-v3-turbo q5_0'], small: ['C:\\Tools\\whisper\\ggml-small.bin', 'small'] };
const [MODEL, MODEL_NAME] = MODELS[opt('--model', 'turbo')] || MODELS.turbo;
const THREADS = String(Math.max(1, Math.min(16, Number(opt('--threads', '8')) || 8)));
const SLOTS = Math.max(1, Number(opt('--slots', '1')) || 1);
const SOURCE = `Whisper transcription on this PC (${MODEL_NAME}, greedy, max-context 0)`;
const sleep = ms => new Promise(r => setTimeout(r, ms));

function whisperRuns() {
  try {
    const out = execFileSync('tasklist', ['/FI', 'IMAGENAME eq whisper-cli.exe', '/NH'], { encoding: 'utf8', windowsHide: true });
    return (out.match(/whisper-cli\.exe/gi) || []).length;
  } catch { return 0; }
}

async function audioFolder(id, lang) {
  const all = (await listEvidence()).filter(e => e.id === id);
  // listEvidence keeps only the newest folder per id; that is the one the readers see, so it must hold the audio
  const newest = all[0];
  if (newest && existsSync(newest.folder)) {
    const a = readdirSync(newest.folder).find(n => /^audio\.(m4a|webm|opus|mp3)$/.test(n));
    if (a && existsSync(join(newest.folder, 'manifest.json'))) return { folder: newest.folder, audio: join(newest.folder, a) };
  }
  // the Lab downloads the audio and writes the manifest; its own Whisper step is skipped (model path unset for it)
  const keep = process.env.WHISPER_MODEL;
  process.env.WHISPER_MODEL = join(APP, 'no-such-model-sj-whisper.bin');
  let r;
  try {
    r = await extractEvidence({ source: id, audio: true, fresh: true, lang, onProgress: () => {} });
  } finally {
    if (keep === undefined) delete process.env.WHISPER_MODEL; else process.env.WHISPER_MODEL = keep;
  }
  const a = readdirSync(r.folder).find(n => /^audio\.(m4a|webm|opus|mp3)$/.test(n));
  if (!a) throw new Error('audio download failed: ' + (r.manifest.warnings || []).join('; ').slice(0, 300));
  return { folder: r.folder, audio: join(r.folder, a) };
}

async function one(id, lang) {
  const t0 = Date.now();
  const { folder, audio } = await audioFolder(id, lang);
  while (whisperRuns() >= SLOTS) await sleep(20_000 + Math.floor(Math.random() * 10_000));
  const wav = join(folder, 'audio16k.wav');
  await run('ffmpeg', ['-nostdin', '-y', '-i', audio, '-vn', '-ar', '16000', '-ac', '1', '-c:a', 'pcm_s16le', wav], 900_000);
  // greedy, no temperature fallback: on 6 Dec a 3-minute Hindi clip took 377 s with beam 5 + fallback, 278 s greedy +
  // fallback (and the retries turned it to mixed-language garbage), 77 s greedy without fallback (text close to beam 5's)
  await run(tool('whisper-cli'), ['-m', MODEL, '-f', wav, '-l', lang || 'auto', '-t', THREADS, '-mc', '0', '-bs', '1', '-bo', '1',
    '-nf', '-osrt', '-of', join(folder, 'speech')], 3 * 3_600_000);
  rmSync(wav, { force: true });
  const raw = parseCaptions(readFileSync(join(folder, 'speech.srt'), 'utf8'));
  const { cues, stats } = cleanCues(raw);
  const dev = cues.some(c => hasDevanagari(c.text));
  const w = (n, v) => writeFileSync(join(folder, n), typeof v === 'string' ? v : JSON.stringify(v, null, 2), 'utf8');
  w('transcript.whisper.json', raw);
  w('transcript.json', raw);
  w('transcript.clean.json', cues);
  w('transcript.txt', transcriptText(cues));
  if (dev) w('transcript.roman.txt', transcriptText(cues.map(c => ({ ...c, text: romanize(c.text) }))));
  const mf = JSON.parse(readFileSync(join(folder, 'manifest.json'), 'utf8'));
  mf.transcript = {
    ...(mf.transcript || {}), source: SOURCE, raw_words: stats.rawWords, clean_words: stats.cleanWords,
    repeat_ratio: stats.ratio, rolling: stats.rolling, hindi_script: dev, whisper: true,
  };
  mf.duration = Math.max(mf.duration || 0, ...cues.map(c => c.end), 0);
  mf.warnings = (mf.warnings || []).filter(x => !/^Whisper transcription failed|^Speech transcript unavailable/.test(x));
  mf.warnings.unshift(`Transcribed by list J's sj_whisper.mjs (whisper.cpp ${MODEL_NAME}, ${lang || 'auto'} language, greedy, no fallback, max-context 0) on ${new Date().toISOString()}.`);
  w('manifest.json', mf);
  const texts = cues.map(c => c.text.trim().toLowerCase());
  const uniq = new Set(texts).size / Math.max(1, texts.length);
  const top = Object.values(texts.reduce((a, t) => ((a[t] = (a[t] || 0) + 1), a), {})).sort((a, b) => b - a)[0] || 0;
  return { folder, words: stats.cleanWords, cues: cues.length, uniq, top, secs: Math.round((Date.now() - t0) / 1000) };
}

const list = (argv[0] && !argv[0].startsWith('--') ? argv[0] : '').split(',').filter(Boolean).map(x => x.split(':'));
if (!list.length) { console.log('usage: node sj_whisper.mjs id[:lang][,id[:lang]...] [--threads 8] [--slots 1]'); process.exit(2); }
for (const [id, lang = ''] of list) {
  try {
    const r = await one(id, lang);
    const loop = r.uniq < 0.6 || r.top > 8 ? '  <-- LOOPED? check before reading' : '';
    console.log(`${id} ${lang || 'auto'}: ${r.words} words, ${r.cues} lines, ${Math.round(100 * r.uniq)}% distinct, most repeated ${r.top}x (${r.secs} s) ${r.folder}${loop}`);
  } catch (e) {
    console.log(`${id} ${lang || 'auto'}: FAILED ${String(e.message).slice(0, 300)}`);
  }
}
