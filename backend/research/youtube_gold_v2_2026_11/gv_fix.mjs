// Fixes to the channel search (29 Nov 2026), recorded in registry/channels.json with how each was decided:
// - a regional or wrong pick replaced by the main English channel among the search's own candidates;
// - a channel the search did not find, tried by @handle (the first handle that answers wins).
//   node gv_fix.mjs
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
const reg = JSON.parse(readFileSync(OUT, 'utf8'));

const PICK = {   // key: [channel id among the candidates, why]
  cmcmarkets: ['UC_Q-HdXuWScFretXS7GfEjw', 'CMC Markets plc (the search picked CMC Markets Polska)'],
  swissquote: ['UCAfldZCYr3Sfm_cDaZJm_EQ', 'Swissquote (in English) (the search picked the Spanish channel)'],
  admirals: ['UCeuxY0a4E7OL05_bNrblyOA', 'Admirals (the search picked Admirals France)'],
  schiffgold: ['UC1VriYfbJSm2XT0fDW6-Zdw', 'SchiffGold (the search picked Peter Schiff)'],
  miningstockeducation: ['UC9Xnap-g3EZuddiUeauMlNQ', 'MiningStockEducation.com (the search picked an unrelated channel)'],
};
const HANDLES = {
  rajabanks: ['RajaBanks', 'RajaBanksFX', 'rajabankstrading'],
  sisodiyatrades: ['TheSisodiyaTrades', 'sisodiyatrades', 'thesisodiyatrades'],
  forexsalary: ['ForexSalary', 'forexsalary', 'ForexSalaryHindi'],
  verifiedinvesting: ['VerifiedInvesting', 'verifiedinvesting'],
  mentfx: ['mentfx', 'MentFX', 'mentfxtrading'],
  fxstreet: ['FXStreetNews', 'FXStreet', 'fxstreetvideo'],
  saxo: ['SaxoBank', 'Saxo', 'saxomarketcall', 'SaxoGroup'],
  fxtm: ['FXTM', 'FXTMGlobal', 'ForexTime'],
  axi: ['Axi', 'AxiTrader', 'AxiGlobal', 'axi_global'],
  tickmill: ['Tickmill', 'TickmillGlobal', 'tickmillofficial'],
  ampfutures: ['AMPFutures', 'ampfutures', 'AMPGlobalClearing', 'AMPFuturesBroker'],
  worldgoldcouncil: ['WorldGoldCouncil', 'worldgoldcouncil', 'GoldCouncil'],
  thegoldadvisor: ['TheGoldAdvisor', 'thegoldadvisor', 'TheGoldAdvisorChannel'],
  wallstreetsilver: ['WallStreetSilver', 'wallstreetsilver', 'WallStreetSilverOfficial'],
};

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
  if (r.pick && !r.retry) continue;
  for (const h of hs) {
    try {
      const { stdout } = await ytdlp(['--ignore-config', '--no-warnings', '--flat-playlist', '-J', '--playlist-end', '1',
        `https://www.youtube.com/@${h}/videos`]);
      const j = JSON.parse(stdout);
      const id = j.channel_id || (String(j.id || '').startsWith('UC') ? j.id : null);
      if (id) {
        Object.assign(r, { pick: id, pick_title: j.channel || j.uploader || j.title, pick_followers: j.channel_follower_count ?? null,
          fixed: `found by handle @${h} (the channel search returned no channel)` });
        console.log(k, '->', r.pick_title, '@' + h, r.pick_followers);
        break;
      }
    } catch (e) {
      console.log(k, '@' + h, 'no:', String(e.message).split('\n').find(l => /ERROR/.test(l))?.slice(0, 100) || 'failed');
    }
  }
  if (!r.pick) { r.fixed = 'not found by search or by handle (' + hs.map(h => '@' + h).join(', ') + ')'; console.log(k, 'NOT FOUND'); }
}
writeFileSync(OUT, JSON.stringify(reg, null, 1));
