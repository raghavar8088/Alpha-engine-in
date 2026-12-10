// Gold scalping list: print a video's details (title, channel, upload date, length, chapters, description start)
// without downloading anything, to match a list row to its video. Also lists a channel's uploads.
//   node gsc_meta.mjs <videoId> [<videoId> ...]
//   node gsc_meta.mjs --channel <channel url or @handle> [filter words]
//   node gsc_meta.mjs --search "<words>" [n]          (prints channel, channel url, id, title)
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';

const run0 = promisify(execFile);
const APP = 'D:/INDIAN MARKET/youtube-video-explainer-reviewed';
const { tool, toolPath } = await import('file:///' + APP + '/lib/tools.mjs');
const ytdlp = (args) => run0(tool('yt-dlp'), args, { env: { ...process.env, PATH: toolPath() }, maxBuffer: 1 << 28, timeout: 300_000 });
const a = process.argv.slice(2);
const mmss = s => `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, '0')}`;

if (a[0] === '--search') {
  const { stdout } = await ytdlp(['--ignore-config', '--no-warnings', '--flat-playlist', '-J', `ytsearch${a[2] || 20}:${a[1]}`]);
  for (const e of JSON.parse(stdout).entries || [])
    console.log(`${String(e.channel || e.uploader).padEnd(28)} ${String(e.channel_url || '').padEnd(58)} ${e.id} ${Math.round((e.duration || 0) / 60)}m ${e.title}`);
} else if (a[0] === '--channel') {
  let url = a[1].startsWith('http') ? a[1] : `https://www.youtube.com/${a[1]}`;
  if (!/\/(videos|streams|shorts)$/.test(url)) url += '/videos';
  const words = a.slice(2).map(w => w.toLowerCase());
  const { stdout } = await ytdlp(['--ignore-config', '--no-warnings', '--flat-playlist', '-J', url]);
  const j = JSON.parse(stdout);
  console.log(`${j.channel || j.uploader} (${(j.entries || []).length} uploads)`);
  for (const e of j.entries || []) {
    const t = String(e.title || '');
    if (words.length && !words.some(w => t.toLowerCase().includes(w))) continue;
    console.log(`   ${e.id}  ${String(Math.round((e.duration || 0) / 60)).padStart(3)}m  ${t}`);
  }
} else {
  for (const id of a) {
    try {
      const { stdout } = await ytdlp(['--ignore-config', '--no-warnings', '--skip-download', '-J', `https://www.youtube.com/watch?v=${id}`]);
      const j = JSON.parse(stdout);
      console.log(`\n=== ${id} | ${j.channel} | ${j.upload_date} | ${mmss(j.duration || 0)} | ${j.title}`);
      if (j.chapters?.length) console.log('   chapters: ' + j.chapters.map(c => `${mmss(c.start_time)} ${c.title}`).join(' | '));
      console.log('   ' + String(j.description || '').replace(/\s+/g, ' ').slice(0, 700));
    } catch (e) { console.log(`\n=== ${id}: FAILED ${String(e.message).slice(0, 160)}`); }
  }
}
