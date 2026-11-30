// Gold Version 2 (29 Nov 2026): the owner's 100-channel gold research list ("list H"), in the owner's order (a research
// order, not a ranking). Each row: [key, name as listed, search query, position H#, section, what to look for, earlier].
// `earlier` names where the channel was already resolved: 'zg:<key>' = the gold channels 21-40 study's catalogue,
// 'sl:<key>' = the channel-shortlist registry; '' = found here with a YouTube channel search (top five candidates
// scored on the name, the best one picked). Nothing in the earlier studies' files is changed.
//   node gv_channels.mjs resolve          -> registry/channels.json
//   node gv_channels.mjs catalogue [keys] -> the Trading Video Lab's channel files (every upload; an existing file is kept
//                                            unless --refresh)
//   node gv_channels.mjs titles [key]     -> each channel's strategy-like gold titles, minus videos already covered
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { readFileSync, writeFileSync, existsSync, mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const run0 = promisify(execFile);
const APP = 'D:/INDIAN MARKET/youtube-video-explainer-reviewed';
const { tool, toolPath } = await import('file:///' + APP + '/lib/tools.mjs');
const HERE = dirname(fileURLToPath(import.meta.url));
const OUT = join(HERE, 'registry', 'channels.json');
const SL = join(HERE, '..', 'youtube_shortlist_2026_11', 'registry', 'channels.json');
const ZG = join(HERE, '..', 'youtube_gold_2026_11', 'catalogue', 'channels.json');

// S1 = 1-30 gold setups, chart analysis and trade walkthroughs (first); S2 = 31-55 broader strategy and execution;
// S3 = 56-80 broker, exchange and market-analysis channels; S4 = 81-100 gold-market context (not entry-signal sources)
export const CHANNELS = [
  ['staceyburke', 'Stacey Burke Trading', 'Stacey Burke Trading', 1, 'S1', 'Gold session patterns, reversals, expansion setups', ''],
  ['traderdale', 'Trader Dale', '', 2, 'S1', 'Volume profile, VWAP, order-flow entries', 'sl:traderdale'],
  ['vasilytrader', 'VasilyTrader', '', 3, 'S1', 'XAUUSD price action and multiple-timeframe analysis', 'sl:vasilytrader'],
  ['tradewithpat', 'Trade with Pat', '', 4, 'S1', 'Gold supply-and-demand and liquidity setups', 'sl:tradewithpat'],
  ['arakerbabian', 'Ara Kerbabian', 'Ara Kerbabian', 5, 'S1', 'Gold trade breakdowns and execution decisions', ''],
  ['pavtrader', 'Price Action Volume Trader', '', 6, 'S1', 'Gold futures, volume profile, absorption', 'sl:pavtrader'],
  ['axiafutures', 'Axia Futures', '', 7, 'S1', 'Gold breakouts, market profile, price ladder', 'zg:axiafutures'],
  ['bikotrading', 'BikoTrading', '', 8, 'S1', 'Gold futures, anchored VWAP, order flow', 'zg:bikotrading'],
  ['propfirmtrader', 'PropFirmTrader', '', 9, 'S1', 'Guest strategies and risk-management explanations', 'zg:propfirmtrader'],
  ['themovingaverage', 'The Moving Average', '', 10, 'S1', 'Gold trend-following and Heikin-Ashi examples', 'zg:themovingaverage'],
  ['tradingorbit', 'Trading Orbit', '', 11, 'S1', 'Gold strategies and Delta-related demonstrations', 'zg:tradingorbit'],
  ['simplyforex', 'Simply Forex', 'Simply Forex', 12, 'S1', 'Gold analysis, live commentary, trade planning', ''],
  ['tradernick', 'TraderNick', '', 13, 'S1', 'Gold technical analysis and macro filters', 'sl:tradernick'],
  ['rajabanks', 'Raja Banks', 'Raja Banks', 14, 'S1', 'Session trading and candle-based execution', ''],
  ['toritrades', 'Tori Trades', '', 15, 'S1', 'Trendlines and discretionary trade management', 'sl:toritrades'],
  ['hannahforex', 'HANNAH FOREX', '', 16, 'S1', 'Trade reviews, gold examples, journaling', 'zg:hannahforex'],
  ['doyleexchange', 'Doyle Exchange', '', 17, 'S1', 'Supply-and-demand and intraday execution', 'sl:doyleexchange'],
  ['waqarasim', 'Waqar Asim', 'Waqar Asim', 18, 'S1', 'Market structure and liquidity-based analysis', ''],
  ['tradingnut', 'Trading Nut', '', 19, 'S1', 'Interviews and demonstrations by gold traders', 'sl:tradingnut'],
  ['forexsignalstv', 'ForexSignals TV', '', 20, 'S1', 'Technical setups and risk management', 'sl:forexsignalstv'],
  ['forexanalytix', 'ForexAnalytix', 'ForexAnalytix', 21, 'S1', 'Gold levels, intermarket analysis, market bias', ''],
  ['sisodiyatrades', 'The Sisodiya Trades', 'The Sisodiya Trades', 22, 'S1', 'XAUUSD structure, liquidity, scalping', ''],
  ['forexsalary', 'Forex Salary', 'Forex Salary', 23, 'S1', 'Gold analysis and Hindi commentary', ''],
  ['deltaexchange', 'Delta Exchange', '', 24, 'S1', 'Gold product education and platform execution', 'sl:deltaexchange'],
  ['sahasra', 'Sahasra - A Trading Community', '', 25, 'S1', 'Delta gold explanations and instrument basics', 'zg:sahasra'],
  ['ukspreadbetting', 'UKspreadbetting', '', 26, 'S1', 'Gold trading approaches and risk education', 'zg:ukspreadbetting'],
  ['karenfoo', 'Karen Foo', '', 27, 'S1', 'Gold fundamentals and technical foundations', 'zg:karenfoo'],
  ['fractalflow', 'Fractal Flow', '', 28, 'S1', 'Price-action reasoning and gold examples', 'zg:fractalflow'],
  ['ttrades', 'TTrades', '', 29, 'S1', 'Liquidity, market structure, futures examples', 'zg:ttrades'],
  ['verifiedinvesting', 'Verified Investing', 'Verified Investing', 30, 'S1', 'Gold chart analysis, levels, scenario planning', ''],
  ['raynerteo', 'Rayner Teo', '', 31, 'S2', 'Trend-following, breakouts, position sizing', 'sl:raynerteo'],
  ['thetradingchannel', 'The Trading Channel', '', 32, 'S2', 'Price action, support/resistance, trading rules', 'sl:thetradingchannel'],
  ['wysetrade', 'Wysetrade', '', 33, 'S2', 'Market structure and chart-pattern frameworks', 'sl:wysetrade'],
  ['urbanforex', 'Urban Forex', '', 34, 'S2', 'Price action and market context', 'sl:urbanforex'],
  ['akilstokes', 'Akil Stokes', '', 35, 'S2', 'Rule-based trading and testing processes', 'sl:akilstokes'],
  ['jasongraystone', 'Jason Graystone', 'Jason Graystone', 36, 'S2', 'Systematic rules and risk management', ''],
  ['adamkhoo', 'Adam Khoo', '', 37, 'S2', 'Trend analysis and trade planning', 'sl:adamkhoo'],
  ['nononsenseforex', 'No Nonsense Forex', '', 38, 'S2', 'Indicator systems and testing discipline', 'sl:nononsenseforex'],
  ['mentfx', 'MentFX', 'MentFX', 39, 'S2', 'Structure, supply/demand, execution models', ''],
  ['ict', 'The Inner Circle Trader', '', 40, 'S2', 'Liquidity, session timing, fair-value-gap concepts', 'sl:ict'],
  ['smartrisk', 'SMARTRISK', '', 41, 'S2', 'Liquidity and smart-money-concept tutorials', 'sl:smartrisk'],
  ['tradeciety', 'Tradeciety', '', 42, 'S2', 'Price action, trend context, trade reviews', 'sl:tradeciety'],
  ['photontrading', 'Photon Trading', 'Photon Trading', 43, 'S2', 'Market structure and entry refinement', ''],
  ['tradingrush', 'Trading Rush', '', 44, 'S2', 'Indicator experiments and backtest hypotheses', 'zg:tradingrush'],
  ['tradepro', 'Trade Pro', '', 45, 'S2', 'Indicator combinations and mechanical setups', 'zg:tradepro'],
  ['bookmap', 'Bookmap', '', 46, 'S2', 'Liquidity heatmaps and order-book behaviour', 'sl:bookmap'],
  ['atas', 'ATAS English', '', 47, 'S2', 'Footprints, volume analysis, auction theory', 'zg:atas'],
  ['jigsawtrading', 'Jigsaw Trading', '', 48, 'S2', 'Depth of market and order-flow execution', 'zg:jigsawtrading'],
  ['orderflows', 'Orderflows', '', 49, 'S2', 'Footprint imbalances and absorption', 'zg:orderflows'],
  ['optimusfutures', 'Optimus Futures', '', 50, 'S2', 'Futures execution and platform education', 'zg:optimusfutures'],
  ['ninjatrader', 'NinjaTrader', '', 51, 'S2', 'Futures demonstrations and strategy implementation', 'zg:ninjatrader'],
  ['quantower', 'Quantower', 'Quantower', 52, 'S2', 'Volume tools, footprints, execution workflows', ''],
  ['aaronkorbs', 'Aaron Korbs', '', 53, 'S2', 'Volume-profile methodology; often index futures', 'sl:aaronkorbs'],
  ['carminerosato', 'Carmine Rosato', '', 54, 'S2', 'Order flow and supply/demand; often index futures', 'sl:carminerosato'],
  ['futurestrader71', 'FuturesTrader71', '', 55, 'S2', 'Auction context, preparation, risk management', 'sl:futurestrader71'],
  ['fxstreet', 'FXStreet', 'FXStreet', 56, 'S3', 'Gold technical analysis and economic releases', ''],
  ['cmegroup', 'CME Group', '', 57, 'S3', 'Gold futures mechanics and market education', 'sl:cmegroup'],
  ['ig', 'IG', 'IG trading platform', 58, 'S3', 'Gold chart analysis and trading education', ''],
  ['cmcmarkets', 'CMC Markets', 'CMC Markets', 59, 'S3', 'Technical outlooks and trading scenarios', ''],
  ['oanda', 'OANDA', 'OANDA', 60, 'S3', 'Gold drivers and market analysis', ''],
  ['forexcomme', 'FOREX.com Middle East', 'FOREX.com Middle East', 61, 'S3', 'Gold and commodities analysis', ''],
  ['saxo', 'Saxo', 'Saxo Bank', 62, 'S3', 'Commodity outlooks and macro conditions', ''],
  ['swissquote', 'Swissquote', 'Swissquote', 63, 'S3', 'Gold, currencies, rates, daily market commentary', ''],
  ['dukascopytv', 'Dukascopy TV', 'Dukascopy TV', 64, 'S3', 'Gold interviews and market outlooks', ''],
  ['admirals', 'Admirals', 'Admirals trading', 65, 'S3', 'Trading education and technical-analysis webinars', ''],
  ['xm', 'XM', 'XM forex broker', 66, 'S3', 'Gold volatility and live education', ''],
  ['fxtm', 'FXTM', 'FXTM', 67, 'S3', 'Gold outlooks and macro drivers', ''],
  ['hfm', 'HFM', 'HFM HF Markets', 68, 'S3', 'Gold analysis and beginner webinars', ''],
  ['exness', 'Exness', 'Exness', 69, 'S3', 'Trading education and market discussions', ''],
  ['vantage', 'Vantage', 'Vantage Markets', 70, 'S3', 'Gold analysis and trading webinars', ''],
  ['fpmarkets', 'FP Markets', 'FP Markets', 71, 'S3', 'Gold structure, technical targets, macro drivers', ''],
  ['icmarkets', 'IC Markets', 'IC Markets', 72, 'S3', 'Gold webinars and live technical analysis', ''],
  ['eightcap', 'Eightcap Global', 'Eightcap', 73, 'S3', 'Gold outlooks and market education', ''],
  ['axi', 'Axi', 'Axi trading', 74, 'S3', 'Gold trading foundations', ''],
  ['tickmill', 'Tickmill', 'Tickmill', 75, 'S3', 'Commodity education and technical analysis', ''],
  ['pepperstone', 'Pepperstone', '', 76, 'S3', 'Gold, dollar, yields, event-risk analysis', 'zg:pepperstone'],
  ['tradestation', 'TradeStation', 'TradeStation', 77, 'S3', 'Futures tools and strategy testing', ''],
  ['ampfutures', 'AMP Futures', 'AMP Futures', 78, 'S3', 'Futures platforms and execution education', ''],
  ['stonex', 'StoneX', 'StoneX', 79, 'S3', 'Precious metals and macroeconomic analysis', ''],
  ['fxcm', 'FXCM', 'FXCM', 80, 'S3', 'Market analysis and trading education', ''],
  ['kitconews', 'Kitco NEWS', 'Kitco NEWS', 81, 'S4', 'Gold-market interviews and expert outlooks', ''],
  ['worldgoldcouncil', 'World Gold Council', 'World Gold Council', 82, 'S4', 'Gold demand, ETFs, central banks, market research', ''],
  ['goldsilver', 'GoldSilver', 'GoldSilver', 83, 'S4', 'Monetary cycles and precious-metals commentary', ''],
  ['bullionvault', 'BullionVault', 'BullionVault', 84, 'S4', 'Physical gold, market structure, investment context', ''],
  ['bullionstar', 'BullionStar', 'BullionStar', 85, 'S4', 'Bullion markets and physical demand', ''],
  ['goldcoretv', 'GoldCore TV', 'GoldCore TV', 86, 'S4', 'Gold interviews and macroeconomic themes', ''],
  ['schiffgold', 'SchiffGold', 'SchiffGold', 87, 'S4', 'Monetary policy and precious-metals commentary', ''],
  ['itmtrading', 'ITM Trading', 'ITM Trading', 88, 'S4', 'Gold, monetary conditions, economic interviews', ''],
  ['thegoldadvisor', 'The Gold Advisor', 'The Gold Advisor', 89, 'S4', 'Gold cycles and mining-sector research', ''],
  ['miningstockeducation', 'Mining Stock Education', 'Mining Stock Education', 90, 'S4', 'Mining economics and gold-sector interviews', ''],
  ['palisadesgold', 'Palisades Gold Radio', 'Palisades Gold Radio', 91, 'S4', 'Precious metals, macroeconomics, market cycles', ''],
  ['davidlin', 'David Lin', 'David Lin', 92, 'S4', 'Gold interviews and contrasting market views', ''],
  ['investingnews', 'Investing News Network', 'Investing News Network', 93, 'S4', 'Gold-sector news and analyst interviews', ''],
  ['cpmgroup', 'CPM Group', 'CPM Group', 94, 'S4', 'Precious-metals research and market drivers', ''],
  ['kinesismoney', 'Kinesis Money', 'Kinesis Money', 95, 'S4', 'Gold-market discussions and monetary themes', ''],
  ['sdbullion', 'SD Bullion', 'SD Bullion', 96, 'S4', 'Physical demand and precious-metals updates', ''],
  ['moneymetals', 'Money Metals', 'Money Metals Exchange', 97, 'S4', 'Bullion markets and economic commentary', ''],
  ['arcadiaeconomics', 'Arcadia Economics', 'Arcadia Economics', 98, 'S4', 'Precious-metals interviews; substantial silver coverage', ''],
  ['soarfinancially', 'Soar Financially', 'Soar Financially', 99, 'S4', 'Gold, mining, macroeconomic interviews', ''],
  ['wallstreetsilver', 'Wall Street Silver', 'Wall Street Silver', 100, 'S4', 'Precious-metals sentiment and interviews', ''],
];

const ytdlp = (args, timeout = 300_000) =>
  run0(tool('yt-dlp'), args, { env: { ...process.env, PATH: toolPath() }, maxBuffer: 1 << 28, timeout });
const norm = s => String(s || '').toLowerCase().normalize('NFKD').replace(/[^a-z0-9]+/g, ' ').trim();
const STOP = ['the', 'by', 'with', 'trading', 'and', 'of', 'a', 'tv', 'official', 'channel', 'markets', 'global', 'english'];
const toks = s => new Set(norm(s).split(' ').filter(t => t.length > 1 && !STOP.includes(t)));
function score(name, title) {
  const want = toks(name);
  const got = toks(title);
  if (!want.size || !got.size) return 0;
  let hit = 0;
  for (const t of want) if (got.has(t) || [...got].some(g => g.startsWith(t) || t.startsWith(g))) hit++;
  return hit / want.size;
}

async function resolve() {
  mkdirSync(dirname(OUT), { recursive: true });
  const out = existsSync(OUT) ? JSON.parse(readFileSync(OUT, 'utf8')) : {};
  const sl = JSON.parse(readFileSync(SL, 'utf8'));
  const zg = JSON.parse(readFileSync(ZG, 'utf8'));
  for (const [key, name, query, pos, section, focus, earlier] of CHANNELS) {
    if (out[key]?.pick) { Object.assign(out[key], { name, pos, section, focus }); continue; }
    if (earlier) {
      const [src, k] = earlier.split(':');
      const r = src === 'zg' ? zg[k] : sl[k];
      out[key] = { key, name, pos, section, focus, earlier: src === 'zg' ? 'gold channels 21-40 (#' + (r?.pos ?? '?') + ')' : 'shortlist ' + (r?.lists || ''),
        pick: r?.pick || null, pick_title: r?.pick_title || null, pick_followers: r?.pick_followers ?? null };
      continue;
    }
    const url = 'https://www.youtube.com/results?search_query=' + encodeURIComponent(query) + '&sp=EgIQAg%253D%253D';
    try {
      const { stdout } = await ytdlp(['--ignore-config', '--no-warnings', '--flat-playlist', '-J', '--playlist-end', '5', url], 120_000);
      const j = JSON.parse(stdout);
      const candidates = (j.entries || []).filter(e => /^UC[\w-]{22}$/.test(e.id || '')).map(e => ({
        id: e.id, title: e.title || e.channel, followers: e.channel_follower_count ?? null,
        about: String(e.description || '').slice(0, 140).replace(/\s+/g, ' '), score: +score(name, e.title || e.channel).toFixed(2),
      }));
      const good = candidates.filter(c => c.score >= 0.5);
      const pick = (good.length ? good : candidates).slice().sort((a, b) => b.score - a.score || (b.followers || 0) - (a.followers || 0))[0] || null;
      out[key] = { key, name, query, pos, section, focus, earlier: '', candidates, pick: pick?.id || null, pick_title: pick?.title || null,
        pick_followers: pick?.followers ?? null, pick_score: pick?.score ?? null };
    } catch (e) {
      out[key] = { key, name, query, pos, section, focus, earlier: '', error: String(e.message).slice(0, 200) };
    }
    writeFileSync(OUT, JSON.stringify(out, null, 1));
    process.stdout.write(`${key}: ${out[key].pick_title || out[key].error} (${out[key].pick_followers ?? '-'}, score ${out[key].pick_score ?? '-'})\n`);
  }
  writeFileSync(OUT, JSON.stringify(out, null, 1));
  for (const r of Object.values(out).sort((a, b) => a.pos - b.pos)) {
    process.stdout.write(`${String(r.pos).padStart(3)} ${r.key.padEnd(21)} ${r.pick} ${r.pick_title} (${r.pick_followers ?? '-'})${r.earlier ? ' [' + r.earlier + ']' : ''}\n`);
  }
}

async function catalogue() {
  const { catalogueChannel } = await import('file:///' + APP + '/lib/channels.mjs');
  const reg = JSON.parse(readFileSync(OUT, 'utf8'));
  const only = process.argv[3] && !process.argv[3].startsWith('--') ? new Set(process.argv[3].split(',')) : null;
  const refresh = process.argv.includes('--refresh');
  const todo = Object.values(reg).filter(r => r.pick && (!only || only.has(r.key))).sort((a, b) => a.pos - b.pos);
  const have = id => existsSync(join(APP, 'data', 'channels', id + '.json'));
  let i = 0;
  const worker = async () => {
    while (i < todo.length) {
      const r = todo[i++];
      if (have(r.pick) && !refresh) { process.stdout.write(`${r.key}: catalogue kept\n`); continue; }
      const t0 = Date.now();
      try {
        const s = await catalogueChannel('https://www.youtube.com/channel/' + r.pick, { tabs: ['videos', 'streams'], limit: 3000 });
        process.stdout.write(`${r.key}: ${s.total} uploads, P1 ${s.p1}, P2 ${s.p2} (${((Date.now() - t0) / 1000).toFixed(0)} s)\n`);
      } catch (e) {
        process.stdout.write(`${r.key}: FAILED ${String(e.message).slice(0, 160)}\n`);
      }
    }
  };
  await Promise.all([worker(), worker(), worker()]);
}

const GOLD = /\bgold\b|xau|xaut|paxg|\bgc\b|\bmgc\b|metals?\b|bullion|सोना|गोल्ड/i;
const STRAT = /strateg|setup|system|entry|entries|scalp|day ?trad|intraday|breakout|reversal|pattern|rules?\b|how (i|to) trade|model|method|technique|indicator|vwap|profile|order ?flow|session|london|new york|asian|liquidity|sweep|supply|demand|fair value|fvg|order block|price action|trend|ema|moving average|rsi|macd|bollinger|fibonacci|support|resistance|candle|back ?test/i;
function titles() {
  const reg = JSON.parse(readFileSync(OUT, 'utf8'));
  const covered = existsSync(join(HERE, 'registry', 'covered.json')) ? JSON.parse(readFileSync(join(HERE, 'registry', 'covered.json'), 'utf8')).videos : {};
  const only = process.argv[3] || '';
  const all = process.argv.includes('--all');
  for (const r of Object.values(reg).sort((a, b) => a.pos - b.pos)) {
    if (only && !only.split(',').includes(r.key)) continue;
    const f = r.pick && join(APP, 'data', 'channels', r.pick + '.json');
    if (!f || !existsSync(f)) { process.stdout.write(`\n## ${r.pos} ${r.key}: no catalogue\n`); continue; }
    const c = JSON.parse(readFileSync(f, 'utf8'));
    const gold = c.entries.filter(e => GOLD.test(e.title || ''));
    const hits = gold.filter(e => all || STRAT.test(e.title || '')).sort((a, b) => (b.views || 0) - (a.views || 0));
    const cov = hits.filter(e => covered[e.id]).length;
    process.stdout.write(`\n## ${r.pos} ${r.key} (${c.channel?.title}): ${c.entries.length} uploads, ${gold.length} gold titles, ${hits.length} strategy-like, ${cov} covered\n`);
    for (const e of hits.slice(0, only ? 120 : 30)) {
      const mark = covered[e.id] ? ' [covered: ' + covered[e.id].studies.join(',') + ']' : '';
      process.stdout.write(`  ${e.id} ${String(e.published || '').slice(0, 10).padEnd(10)} ${String(Math.round((e.duration || 0) / 60)).padStart(3)}m ${String(e.views ?? '').padStart(8)} ${e.kind || ''} ${String(e.title).slice(0, 105)}${mark}\n`);
    }
  }
}

const cmd = process.argv[2];
if (cmd === 'resolve') await resolve();
else if (cmd === 'catalogue') await catalogue();
else if (cmd === 'titles') titles();
else console.log('usage: node gv_channels.mjs resolve | catalogue [keys] [--refresh] | titles [key] [--all]');
