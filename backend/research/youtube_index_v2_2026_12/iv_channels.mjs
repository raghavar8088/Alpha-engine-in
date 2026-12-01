// Index option buying, Version 2 (1 Dec 2026): the owner's 100-channel list for Indian index option buying - NIFTY 50,
// Bank Nifty and Sensex ("list I", pasted 29 Nov 2026), in the owner's order (a research list, not a ranking).
// Each row: [key, name as listed, search query, position I#, section, what the owner pointed at, earlier].
// `earlier` names where the channel was already resolved: 'sl:<key>' = the channel-shortlist registry (lists A-F),
// 'g:<key>' = the list-G Version 2 registry (backend/research/youtube_v2_2026_11, another session's), '' = found here
// with a YouTube channel search (top five candidates scored on the name, the best one picked; checked by hand in
// iv_fix.mjs). Nothing in the earlier studies' files is changed.
//   node iv_channels.mjs resolve          -> registry/channels.json
//   node iv_channels.mjs catalogue [keys] -> the Trading Video Lab's channel files (every upload; an existing file is kept
//                                            unless --refresh)
//   node iv_channels.mjs titles [key] [--all] -> each channel's index-option titles, marked when an earlier study covered them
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
const G = join(HERE, '..', 'youtube_v2_2026_11', 'registry', 'channels_v2.json');

// S1 = 1-30 strategy lessons, setups and detailed interviews (first); S2 = 31-50 trade walkthroughs, live sessions and
// options education; S3 = 51-80 regional-language channels; S4 = 81-100 automation, backtesting and foundations
export const CHANNELS = [
  ['powerofstocks', 'Power of Stocks - Subasish Pani', '', 1, 'S1', 'Channel: option-buying course', 'sl:powerofstocks'],
  ['dhan', 'Dhan', '', 2, 'S1', 'Video: multi-timeframe option-buying setup', 'sl:dhan'],
  ['upsurgeclub', 'Upsurge Club', '', 3, 'S1', "Video: DD Nifty's indicator-based approach", 'sl:upsurgeclub'],
  ['definedge', 'Definedge', '', 4, 'S1', 'Video: momentum buying with Turtle Breakout', 'sl:definedge'],
  ['thesimpletrade', 'The Simple Trade - DD Nifty', 'The Simple Trade DD Nifty', 5, 'S1', 'Channel: option buying and automation', ''],
  ['pivotcall', 'Pivot Call - Vikram Prabhu', '', 6, 'S1', 'Video: option-buying setup', 'sl:pivotcall'],
  ['bharatjhunjhunwala', 'Bharat Jhunjhunwala', '', 7, 'S1', 'Video: option-buying entry timing', 'sl:bharatjhunjhunwala'],
  ['tradingcafeindia', 'Trading Cafe India', '', 8, 'S1', 'Channel: NIFTY, Bank Nifty and Sensex trading', 'sl:tradingcafeindia'],
  ['stockburner', 'Stock Burner', 'Stock Burner', 9, 'S1', 'Channel: index intraday trading', ''],
  ['tradingwithsidhant', 'Trading With Sidhant', '', 10, 'S1', 'Video: option-buying setup review', 'sl:tradingwithsidhant'],
  ['aatradingblog', 'A&A Trading Blog', '', 11, 'S1', 'Channel: NIFTY buying setups and trade examples', 'sl:aatradingblog'],
  ['samco', 'Samco Securities', '', 12, 'S1', 'Video: index option-buying strategies', 'sl:samco'],
  ['tradingwithgroww', 'Trading with Groww', '', 13, 'S1', 'Video: breakout buying with Jaynesh Kasliwal', 'sl:tradingwithgroww'],
  ['inthemoney', 'In The Money by Zerodha', '', 14, 'S1', 'Video: opening-range breakout using NIFTY options', 'sl:inthemoney'],
  ['tradingdirection', 'Trading Direction', 'Trading Direction', 15, 'S1', 'Video: 9:20 setup, entry and risk rules', ''],
  ['pushkarrajthakur', 'Pushkar Raj Thakur', '', 16, 'S1', 'Video: Bank Nifty buying with Ghanshyam', 'sl:pushkarrajthakur'],
  ['boomingbulls', 'Booming Bulls - Anish Singh Thakur', '', 17, 'S1', 'Video: NIFTY option buying and money management', 'sl:boomingbulls'],
  ['artofoptionlearning', 'Art of Option Learning - Ghanshyam', '', 18, 'S1', 'Channel: index trading and price action', 'sl:artofoptionlearning'],
  ['siddharthbhanushali', 'Siddharth Bhanushali', '', 19, 'S1', 'Video: options trading strategy', 'sl:siddharthbhanushali'],
  ['tradingchanakya', 'Trading Chanakya', '', 20, 'S1', 'Video: ADX/DMS option-buying approach', 'sl:tradingchanakya'],
  ['muktadhamankar', 'Mukta Dhamankar', 'Mukta Dhamankar', 21, 'S1', 'Video: NIFTY buying with OI and moving averages', ''],
  ['moneytalkspayal', 'Money Talks With Payal', '', 22, 'S1', 'Video: EMA crossover option-buying setup', 'sl:moneytalkspayal'],
  ['vijaythakkar', 'Vijay Thakkar', '', 23, 'S1', 'Video: 33 EMA option-buying discussion', 'sl:vijaythakkar'],
  ['sankalpchaturvedi', 'Sankalp Chaturvedi', 'Sankalp Chaturvedi', 24, 'S1', 'Video: multi-timeframe options analysis', ''],
  ['face2face', 'Face2Face Podcast', 'Face2Face Podcast', 25, 'S1', 'Video: option-buying discussion with Asit Baran', ''],
  ['deepakwadhwa', 'DeepakWadhwa.Official', 'Deepak Wadhwa', 26, 'S1', 'Video: NIFTY option-buying discussion', ''],
  ['way2laabh', 'WAY2LAABH', 'WAY2LAABH', 27, 'S1', 'Video: structured trading framework', ''],
  ['vikasagrawal', 'Vikas Agrawal - Trader & Investor', 'Vikas Agrawal Trader Investor', 28, 'S1', 'Video: strike selection using option Greeks', ''],
  ['adigitalblogger', 'A Digital Blogger', '', 29, 'S1', 'Video: options-buying trader interview', 'g:adigitalblogger'],
  ['voiceoftraders', 'Voice of Traders by Spider Software', 'Voice of Traders Spider Software', 30, 'S1', 'Video: indicator setup and trading discussion', ''],
  ['tradersparadise', 'Traders Paradise Live', 'Traders Paradise Live', 31, 'S2', 'Video: option-buying lesson', ''],
  ['intradayhunter', 'Intraday Hunter', '', 32, 'S2', 'Channel: NIFTY and Bank Nifty trade walkthroughs', 'g:intradayhunter'],
  ['tradingtechstreet', 'Trading Techstreet', 'Trading Techstreet', 33, 'S2', 'Video: live option-buying/scalping session', ''],
  ['vpfinancials', 'V.P Financials', 'VP Financials', 34, 'S2', 'Channel: index options and chart reading', ''],
  ['learnwithmishan', 'Learn With Mishan', '', 35, 'S2', 'Channel: NIFTY scalping and option-buying sessions', 'g:learnwithmishan'],
  ['thetraderkaushik', 'The Trader Kaushik', 'The Trader Kaushik', 36, 'S2', 'Channel: index trading and Sensex examples', ''],
  ['caabhayvarn', 'CA Abhay Varn', 'CA Abhay Varn', 37, 'S2', 'Video: live index-options session', ''],
  ['tradingwithtarun', 'Trading With Tarun', 'Trading With Tarun', 38, 'S2', 'Video: 5 EMA option-buying setup', ''],
  ['optiontradingonly', 'Option Trading Only', 'Option Trading Only', 39, 'S2', 'Video: options trading foundations', ''],
  ['apnatrader', 'Apna Trader', '', 40, 'S2', 'Video: Bank Nifty option-buying demonstration', 'g:apnatrader'],
  ['nkstocktalk', 'NK Stock Talk', '', 41, 'S2', 'Video: expiry-day option buying', 'sl:nkstocktalk'],
  ['trademasteredutech', 'TradeMaster Edutech', 'TradeMaster Edutech', 42, 'S2', 'Video: price action in options trading', ''],
  ['optionables', 'Optionables', '', 43, 'S2', 'Video: buying rules and theta decay', 'g:optionables'],
  ['thetagainers', 'Theta Gainers', '', 44, 'S2', 'Video: NIFTY buying and selling setup', 'sl:thetagainers'],
  ['theoptionschool', 'The Option School', 'The Option School', 45, 'S2', 'Video: option buying and position adjustments', ''],
  ['stockpro', 'Stock Pro - Dr. Seema Jain', '', 46, 'S2', 'Video: option buying versus selling', 'sl:stockpro'],
  ['fortunetalks', 'Fortune Talks', 'Fortune Talks', 47, 'S2', 'Video: strike selection for option buying', ''],
  ['malkansview', 'Malkansview', '', 48, 'S2', 'Video: buying, selling and option risk', 'sl:malkansview'],
  ['nitinbhatia', 'Nitin Bhatia', '', 49, 'S2', 'Video: option buying and option-chain analysis', 'sl:nitinbhatia'],
  ['neerajjoshi', 'Neeraj Joshi', '', 50, 'S2', 'Video: option-buying and selling foundations', 'sl:neerajjoshi'],
  ['madrastrader', 'The Madras Trader', '', 51, 'S3', 'Channel: trade breakdowns, including NIFTY options', 'sl:madrastrader'],
  ['tradeachievers', 'Trade Achievers', '', 52, 'S3', 'Video: introduction to option buying', 'sl:tradeachievers'],
  ['chennaitradingacademy', 'Chennai Trading Academy', 'Chennai Trading Academy', 53, 'S3', 'Channel: Tamil index-options education', ''],
  ['daytradertelugu', 'Day Trader Telugu', '', 54, 'S3', 'Channel: Telugu options lessons', 'sl:daytradertelugu'],
  ['telugutradershyam', 'Telugu Trader Shyam', 'Telugu Trader Shyam', 55, 'S3', 'Video: NIFTY/Bank Nifty buying setup', ''],
  ['insidetradertelugu', 'Inside Trader Telugu', 'Inside Trader Telugu', 56, 'S3', 'Video: Bank Nifty traps and entry analysis', ''],
  ['marketfeedmalayalam', 'marketfeed malayalam', 'marketfeed malayalam', 57, 'S3', 'Video: option-buying strategy', ''],
  ['marketfeedtelugu', 'marketfeed telugu', '', 58, 'S3', 'Video: option-buying risks and trading requirements', 'sl:marketfeedtelugu'],
  ['mtj', 'MTJ', 'MTJ malayalam trading', 59, 'S3', 'Video: NIFTY option-buying session in Malayalam', ''],
  ['growwkannada', 'Groww Kannada', 'Groww Kannada', 60, 'S3', 'Video: NIFTY expiry option-buying strategy', ''],
  ['dhantamil', 'Dhan Tamil', '', 61, 'S3', 'Video: Sensex three-minute pivot setup', 'sl:dhantamil'],
  ['mahamarketinsight', 'MAHA MARKET INSIGHT TAMIL', 'MAHA MARKET INSIGHT TAMIL', 62, 'S3', 'Video: option-buying class and entry/exit framework', ''],
  ['arunishoptionbuyer', 'Arunish Intraday Option Buyer', '', 63, 'S3', 'Video: demand zones and entry-point analysis', 'sl:arunishoptionbuyer'],
  ['shariquesamsudheen', 'Sharique Samsudheen', '', 64, 'S3', 'Video: NIFTY/Bank Nifty buyer interview', 'sl:shariquesamsudheen'],
  ['zebutelugu', 'Zebu Telugu', '', 65, 'S3', 'Video: strike selection for index options', 'sl:zebutelugu'],
  ['iamsrimantha', 'IamSrimantha', 'IamSrimantha', 66, 'S3', 'Channel: Kannada market and trading education', ''],
  ['upsurgetamil', 'Upsurge - Tamil', 'Upsurge Tamil', 67, 'S3', 'Video: option-scalping indicator framework', ''],
  ['optionpremium', 'Option Premium', 'Option Premium tamil', 68, 'S3', 'Channel: Tamil index-options content', ''],
  ['optiontrickytrade', 'OPTION TRICKY TRADE', 'OPTION TRICKY TRADE', 69, 'S3', 'Channel: Tamil option-chain and premium analysis', ''],
  ['tamilstock', 'TamilStock', 'TamilStock', 70, 'S3', 'Channel: NIFTY, Bank Nifty and Sensex analysis', ''],
  ['tradingtamilazar', 'Trading Tamil - Azar', 'Trading Tamil Azar', 71, 'S3', 'Channel: NIFTY/Sensex live options sessions', ''],
  ['niftytamiltrader', 'Nifty Tamil Trader', 'Nifty Tamil Trader', 72, 'S3', 'Channel: index price action and buying setups', ''],
  ['optionsscalping', 'Options Scalping', '', 73, 'S3', 'Channel: index-option scalping and OI analysis', 'sl:optionsscalpingsiva'],
  ['stockmarketvidyalay', 'Stock Market Vidyalay Odia', 'Stock Market Vidyalay Odia', 74, 'S3', 'Video: Bank Nifty option-buying strategy', ''],
  ['algotradingmarathi', 'Algo Trading Marathi', 'Algo Trading Marathi', 75, 'S3', 'Video: systematic NIFTY option-buying strategy', ''],
  ['bullofbengal', 'Bull Of Bengal', 'Bull Of Bengal', 76, 'S3', 'Video: intraday option buying in Bengali', ''],
  ['paisatobanega', 'PaisaToBanega Gujarati', 'PaisaToBanega Gujarati', 77, 'S3', 'Video: option-buying strategy', ''],
  ['vipulbhojani', 'Vipul Bhojani', 'Vipul Bhojani', 78, 'S3', 'Video: Gujarati CE/PE trading walkthrough', ''],
  ['wavetraderkannada', 'Wavetraderkannada', 'Wavetraderkannada', 79, 'S3', 'Channel: Kannada index-options education', ''],
  ['studyniftymalayalam', 'Study Nifty Malayalam', 'Study Nifty Malayalam', 80, 'S3', 'Video: NIFTY options and hedging discussion', ''],
  ['marketsecrets', 'MarketSecrets', 'MarketSecrets', 81, 'S4', 'Channel: strategies, option analytics and automation', ''],
  ['quantman', 'QuantMan', '', 82, 'S4', 'Video: intraday option-buying basket strategy', 'sl:quantman'],
  ['tradetron', 'Tradetron', '', 83, 'S4', 'Video: implementing a 9:20 buying strategy', 'sl:tradetron'],
  ['algotest', 'AlgoTest', '', 84, 'S4', 'Video: automating VWAP-based option buying', 'sl:algotest'],
  ['stockmock', 'StockMock', '', 85, 'S4', 'Video: premium-based "Wait & Trade" rules', 'sl:stockmock'],
  ['cashparency', 'CashParency TV', '', 86, 'S4', 'Video: Bank Nifty buying strategy using Streak', 'sl:cashparency'],
  ['kevalkhimsariya', 'CA Keval Khimsariya', '', 87, 'S4', 'Channel: buying strategies and backtesting', 'sl:kevalkhimsariya'],
  ['quantsapp', 'Quantsapp', '', 88, 'S4', 'Video: NIFTY/Bank Nifty buying versus selling', 'sl:quantsapp'],
  ['niftytrader', 'Nifty Trader', 'NiftyTrader', 89, 'S4', 'Channel: option-chain tools and options education', ''],
  ['fyers', 'FYERS Platforms', '', 90, 'S4', 'Video: building buying strategies with Quantman', 'sl:fyers'],
  ['upstox', 'Upstox', '', 91, 'S4', 'Video: multi-indicator NIFTY option-buying strategy', 'sl:upstox'],
  ['angelone', 'Angel One', '', 92, 'S4', 'Video: momentum option-buying setup', 'sl:angelone'],
  ['tradingwithangelone', 'Trading with Angel One', 'Trading with Angel One', 93, 'S4', 'Video: price-action buying setup and trade example', ''],
  ['sensibull', 'Be Sensibull', '', 94, 'S4', 'Channel: options, Greeks and index analysis', 'sl:sensibull'],
  ['sensibullhindi', 'Sensibull Hindi', 'Sensibull Hindi', 95, 'S4', 'Channel: Hindi options education', ''],
  ['zerodhavarsity', 'Zerodha Varsity', '', 96, 'S4', 'Video: understanding put buying', 'sl:zerodhavarsity'],
  ['rachanaranade', 'CA Rachana Phadke Ranade', 'CA Rachana Phadke Ranade', 97, 'S4', 'Video: option-chain analysis and foundations', ''],
  ['zebu', 'Zebu', 'Zebu share and wealth', 98, 'S4', 'Video: option-buying framework and risk discussion', ''],
  ['learntradingwithkb', 'LearnTradingWith KB', 'LearnTradingWith KB', 99, 'S4', 'Video: option chain, PCR, Greeks and buying', ''],
  ['srilakshmitrading', 'SRILAKSHMI Trading Academy', 'SRILAKSHMI Trading Academy', 100, 'S4', 'Video: Sensex option-buying example in Kannada', ''],
];

const ytdlp = (args, timeout = 300_000) =>
  run0(tool('yt-dlp'), args, { env: { ...process.env, PATH: toolPath() }, maxBuffer: 1 << 28, timeout });
const norm = s => String(s || '').toLowerCase().normalize('NFKD').replace(/[^a-z0-9]+/g, ' ').trim();
const STOP = ['the', 'by', 'with', 'trading', 'and', 'of', 'a', 'tv', 'official', 'channel', 'markets', 'live'];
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
  const g = existsSync(G) ? JSON.parse(readFileSync(G, 'utf8')) : {};
  for (const [key, name, query, pos, section, focus, earlier] of CHANNELS) {
    if (out[key]?.pick) { Object.assign(out[key], { name, pos, section, focus }); continue; }
    if (earlier) {
      const [src, k] = earlier.split(':');
      const r = src === 'g' ? g[k] : sl[k];
      out[key] = { key, name, pos, section, focus, earlier: src === 'g' ? 'list G #' + (r?.pos ?? '?') : 'shortlist ' + (r?.lists || ''),
        pick: r?.pick || null, pick_title: r?.pick_title || null, pick_followers: r?.pick_followers ?? null };
      continue;
    }
    const url = 'https://www.youtube.com/results?search_query=' + encodeURIComponent(query || name) + '&sp=EgIQAg%253D%253D';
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
    process.stdout.write(`${String(r.pos).padStart(3)} ${r.key.padEnd(22)} ${r.pick} ${r.pick_title} (${r.pick_followers ?? '-'})${r.earlier ? ' [' + r.earlier + ']' : ''}\n`);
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

const INDEX = /nifty|sensex|bank ?nifty|finnifty|\bindex\b|option|\bce\b|\bpe\b|call|put|premium|expiry|strike|ऑप्शन|निफ्टी/i;
const STRAT = /strateg|setup|system|entry|entries|scalp|intraday|breakout|reversal|pattern|rules?\b|how (i|to) trade|method|technique|indicator|vwap|ema|sma|moving average|rsi|macd|adx|supertrend|bollinger|fibonacci|support|resistance|candle|back ?test|orb\b|opening range|9[:.]?20|buying|price action|trend|pivot|cpr|open interest|\boi\b|demand|supply|gap|algo/i;
function titles() {
  const reg = JSON.parse(readFileSync(OUT, 'utf8'));
  const covered = existsSync(join(HERE, 'registry', 'covered.json')) ? JSON.parse(readFileSync(join(HERE, 'registry', 'covered.json'), 'utf8')).videos : {};
  const only = process.argv[3] && !process.argv[3].startsWith('--') ? process.argv[3] : '';
  const all = process.argv.includes('--all');
  for (const r of Object.values(reg).sort((a, b) => a.pos - b.pos)) {
    if (only && !only.split(',').includes(r.key)) continue;
    const f = r.pick && join(APP, 'data', 'channels', r.pick + '.json');
    if (!f || !existsSync(f)) { process.stdout.write(`\n## ${r.pos} ${r.key}: no catalogue\n`); continue; }
    const c = JSON.parse(readFileSync(f, 'utf8'));
    const idx = c.entries.filter(e => INDEX.test(e.title || ''));
    const hits = idx.filter(e => all || STRAT.test(e.title || '')).sort((a, b) => (b.views || 0) - (a.views || 0));
    const cov = hits.filter(e => covered[e.id]).length;
    process.stdout.write(`\n## ${r.pos} ${r.key} (${c.channel?.title}) [${r.focus}]: ${c.entries.length} uploads, ${idx.length} index/option titles, ${hits.length} strategy-like, ${cov} covered\n`);
    for (const e of hits.slice(0, only ? 150 : 25)) {
      const mark = covered[e.id] ? ' [covered: ' + covered[e.id].studies.join(',') + ']' : '';
      process.stdout.write(`  ${e.id} ${String(e.published || '').slice(0, 10).padEnd(10)} ${String(Math.round((e.duration || 0) / 60)).padStart(3)}m ${String(e.views ?? '').padStart(8)} ${e.kind || ''} ${String(e.title).slice(0, 105)}${mark}\n`);
    }
  }
}

const cmd = process.argv[2];
if (cmd === 'resolve') await resolve();
else if (cmd === 'catalogue') await catalogue();
else if (cmd === 'titles') titles();
else console.log('usage: node iv_channels.mjs resolve | catalogue [keys] [--refresh] | titles [key] [--all]');
