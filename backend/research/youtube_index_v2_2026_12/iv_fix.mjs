// Fixes to the channel search (1 Dec 2026), recorded in registry/channels.json with how each was decided:
// - a wrong pick replaced by a candidate of the search or by the channel's own @handle;
// - a channel the search did not find, tried by @handle (the first handle that answers wins);
// - a show that lives on another channel's uploads (FALLBACK) points at that channel.
//   node iv_fix.mjs
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { readFileSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const run0 = promisify(execFile);
const APP = 'D:/INDIAN MARKET/youtube-video-explainer-reviewed';
const { tool, toolPath } = await import('file:///' + APP + '/lib/tools.mjs');
const HERE = dirname(fileURLToPath(import.meta.url));
const OUT = join(HERE, 'registry', 'channels.json');
const SL = join(HERE, '..', 'youtube_shortlist_2026_11', 'registry', 'channels.json');
const reg = JSON.parse(readFileSync(OUT, 'utf8'));
const sl = JSON.parse(readFileSync(SL, 'utf8'));

const PICK = {   // key: [channel id among the candidates, why]
};
const DIRECT = {   // key: [channel id, title, why] decided by hand after a handle answered with the wrong channel
  tradingtamilazar: ['UCvlMVlkI2UuhPi4ljyo5Cbw', 'Trading Tamil', "the channel search for 'Trading Tamil Azar' (three wordings) returns only this "
    + "channel (1,900 followers); @TradingTamil was another channel (4 followers); not confirmed to be Azar's"],
  tradingwithangelone: ['UCHzAyAwFbp2KVwvZ_fJuH0Q', 'Angel One', "no separate channel: the search and the handles found only Angel One's own channel "
    + "(@AngelOneTrading was an unrelated 16-follower channel); its 'Trading with Angel One' videos are read from there"],
};
const HANDLES = {   // key: handles to try, in order (retried even when the search picked something: the pick was wrong)
  tradingdirection: ['TradingDirection', 'tradingdirection', 'TradingDirectionOfficial', 'tradingdirectionofficial'],
  face2face: ['Face2FacePodcast', 'face2facepodcast', 'Face2FacePodcastOfficial', 'face2face_podcast'],
  optiontradingonly: ['OptionTradingOnly', 'optiontradingonly', 'OptionTradingOnly1', 'optiontradingonlyofficial'],
  tamilstock: ['TamilStock', 'tamilstock', 'TamilStockOfficial', 'tamilstockmarket'],
};
const RETRY = new Set(['tamilstock']);   // the search's pick was another channel
const FALLBACK = {   // key: [earlier registry key, why] when no handle answers
  face2face: ['elearnmarkets', "Face2Face is Elearnmarkets' interview show (its own channel was not found)"],
  tradingwithangelone: ['angelone', "no separate channel answered: the 'Trading with Angel One' series is on Angel One's channel"],
};

for (const [k, [id, title, why]] of Object.entries(DIRECT)) {
  Object.assign(reg[k], { pick: id, pick_title: title, pick_followers: null, fixed: why, unsure: k === 'tradingtamilazar' ? 'not confirmed' : undefined });
  console.log(k, '->', title, '(by hand)');
}
const ytdlp = (args, timeout = 120_000) =>
  run0(tool('yt-dlp'), args, { env: { ...process.env, PATH: toolPath() }, maxBuffer: 1 << 26, timeout });

for (const [k, [id, why]] of Object.entries(PICK)) {
  const r = reg[k];
  const c = (r.candidates || []).find(x => x.id === id);
  Object.assign(r, { pick: id, pick_title: c?.title || r.pick_title, pick_followers: c?.followers ?? null, fixed: why });
  console.log(k, '->', r.pick_title);
}
for (const [k, hs] of Object.entries(HANDLES)) {
  const r = reg[k];
  if (r.pick && !RETRY.has(k)) continue;
  const before = r.pick;
  let found = false;
  for (const h of hs) {
    try {
      const { stdout } = await ytdlp(['--ignore-config', '--no-warnings', '--flat-playlist', '-J', '--playlist-end', '1',
        `https://www.youtube.com/@${h}/videos`]);
      const j = JSON.parse(stdout);
      const id = j.channel_id || (String(j.id || '').startsWith('UC') ? j.id : null);
      if (id) {
        Object.assign(r, { pick: id, pick_title: j.channel || j.uploader || j.title, pick_followers: j.channel_follower_count ?? null,
          fixed: before ? `found by handle @${h} (the search had picked ${r.pick_title || before})` : `found by handle @${h} (the channel search returned no channel)` });
        console.log(k, '->', r.pick_title, '@' + h, r.pick_followers);
        found = true;
        break;
      }
    } catch (e) {
      console.log(k, '@' + h, 'no:', String(e.message).split('\n').find(l => /ERROR/.test(l))?.slice(0, 100) || 'failed');
    }
  }
  if (!found && FALLBACK[k]) {
    const [sk, why] = FALLBACK[k];
    Object.assign(r, { pick: sl[sk].pick, pick_title: sl[sk].pick_title, pick_followers: sl[sk].pick_followers ?? null, fixed: why });
    console.log(k, '->', r.pick_title, '(fallback)');
  } else if (!found && !r.pick) {
    r.fixed = 'not found by search or by handle (' + hs.map(h => '@' + h).join(', ') + ')';
    console.log(k, 'NOT FOUND');
  } else if (!found && RETRY.has(k)) {
    r.unsure = 'the search pick may be another channel; no handle answered';
    console.log(k, 'kept the search pick (unsure)');
  }
}
writeFileSync(OUT, JSON.stringify(reg, null, 1));
