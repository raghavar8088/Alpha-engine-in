// Version 2 strategy collection (29 Nov 2026): the owner's 100-channel research pool ("list G"), in the owner's order
// (a screening order, not a ranking). Each row: [key, name as listed, search query, position G#, section, focus].
// A key that already exists in the channel-shortlist registry (backend/research/youtube_shortlist_2026_11/registry/
// channels.json) reuses that channel's resolved id and catalogue; a new key is resolved here (YouTube channel search,
// top five candidates, a pick) into registry/channels_v2.json.
//   node v2_channels.mjs resolve      -> registry/channels_v2.json (existing keys copied, new keys searched)
//   node v2_channels.mjs catalogue    -> the Trading Video Lab's catalogue of every picked channel (videos + streams)
//   node v2_channels.mjs count
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { readFileSync, writeFileSync, existsSync, statSync, mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const run0 = promisify(execFile);
const APP = 'D:/INDIAN MARKET/youtube-video-explainer-reviewed';
const { tool, toolPath } = await import('file:///' + APP + '/lib/tools.mjs');
const HERE = dirname(fileURLToPath(import.meta.url));
const REG = join(HERE, '..', 'youtube_shortlist_2026_11', 'registry', 'channels.json');
const OUT = join(HERE, 'registry', 'channels_v2.json');

// sections: S1 = 1-25 strategy extraction first, S2 = 26-50 trader / technical candidates, S3 = 51-75 specialist and
// regional-language candidates, S4 = 76-100 platform, broker and supporting education sources
export const CHANNELS = [
  ['elearnmarkets', 'Elearnmarkets by StockEdge', 'Elearnmarkets', 1, 'S1', 'Detailed trader interviews; complete intraday systems'],
  ['definedge', 'Definedge', 'Definedge', 2, 'S1', 'Rule-based technical systems, breadth, options'],
  ['powerofstocks', 'POWER OF STOCKS - Subasish Pani', 'Power of Stocks Subasish Pani', 3, 'S1', 'Index price action, entries and trade management'],
  ['tradingcafeindia', 'Trading Cafe India', 'Trading Cafe India', 4, 'S1', 'Intraday setups and systematic trading'],
  ['tradewithtrend', 'Trade With Trend - Raunak A', 'Trade With Trend Raunak', 5, 'S1', 'Stock selection, trend and momentum'],
  ['pivotcall', 'Pivot Call', 'Pivot Call Vikram Prabhu', 6, 'S1', 'CPR, pivots and intraday structure'],
  ['vivekbajaj', 'Vivek Bajaj', 'Vivek Bajaj', 7, 'S1', 'Trading process, screening and market context'],
  ['bharatjhunjhunwala', 'Bharat Jhunjhunwala', 'Bharat Jhunjhunwala', 8, 'S1', 'RSI, momentum and technical setups'],
  ['tradeachievers', 'Trade Achievers', 'Trade Achievers', 9, 'S1', 'Tamil intraday lessons and risk management'],
  ['intradayhunter', 'Intraday Hunter', 'Intraday Hunter', 10, 'S1', 'Index-options trade explanations'],
  ['vpfinancials', 'VP Financials', 'VP Financials', 11, 'S1', 'Archived intraday execution examples'],
  ['thetraderoom', 'The Trade Room', 'The Trade Room Mayank Raj', 12, 'S1', 'Index trading and trade-management reviews'],
  ['ghanshyamtech', 'Ghanshyam Tech', 'Ghanshyam Tech', 13, 'S1', 'Index price-action examples'],
  ['boomingbulls', 'Booming Bulls', 'Booming Bulls', 14, 'S1', 'Price-action setups and trading discipline'],
  ['nitinbhatia', 'Nitin Bhatia', 'Nitin Bhatia', 15, 'S1', 'Market data, positioning and trading filters'],
  ['tradingchanakya', 'Trading Chanakya', 'Trading Chanakya', 16, 'S1', 'Indicator and chart-based strategy candidates'],
  ['tradeforsure', 'Trade For Sure - Rahul Singh', 'Trade For Sure Rahul Singh', 17, 'S1', 'Opening structure, options and execution'],
  ['finallynitin', 'finallynitin', 'finallynitin', 18, 'S1', 'CPR entries, exits and volume-profile context'],
  ['nitinmurarka', 'Nitin Murarka', 'Nitin Murarka', 19, 'S1', 'Index derivatives data and options setups'],
  ['optionables', 'Optionables', 'Optionables', 20, 'S1', 'Options structures and risk management'],
  ['sensibull', 'Be Sensibull', 'Sensibull', 21, 'S1', 'Options mechanics, strategies and scenarios'],
  ['algotest', 'AlgoTest', 'AlgoTest', 22, 'S1', 'Explicit strategy settings and backtesting'],
  ['stockmock', 'Stockmock', 'Stockmock', 23, 'S1', 'Time-based options systems and simulation'],
  ['quantinsti', 'QuantInsti', 'QuantInsti', 24, 'S1', 'Quantitative research and validation methods'],
  ['marketcalls', 'Marketcalls - Rajandran', 'Marketcalls Rajandran', 25, 'S1', 'Systematic trading, market profile and automation'],
  ['tradingwithvivek', 'Trading With Vivek', 'Trading With Vivek', 26, 'S2', 'Technical setups and stock selection'],
  ['siddharthbhanushali', 'Siddharth Bhanushali', 'Siddharth Bhanushali', 27, 'S2', 'Moving averages and risk frameworks; separate swing content'],
  ['sunilminglani', 'Sunil Minglani', 'Sunil Minglani', 28, 'S2', 'Market behaviour and discretionary setups'],
  ['marketgurukul', 'MarketGurukul', 'Market Gurukul', 29, 'S2', 'Technical-analysis foundations'],
  ['neerajjoshi', 'Neeraj Joshi', 'Neeraj Joshi trading', 30, 'S2', 'Price action and indicator lessons'],
  ['pushkarrajthakur', 'Pushkar Raj Thakur', 'Pushkar Raj Thakur', 31, 'S2', 'Trading lessons and guest strategy explanations'],
  ['tradewithpurab', 'Trade with Purab', 'Trade with Purab', 32, 'S2', 'Candlesticks, price action and risk'],
  ['learningmarketsmanish', 'Learning Markets With Manish', 'Learning Markets With Manish', 33, 'S2', 'Technical education and trading examples'],
  ['stockburner', 'Stock Burner', 'Stock Burner', 34, 'S2', 'Index-options setups'],
  ['gautamjha', 'Gautam Jha', 'Gautam Jha trading', 35, 'S2', 'Trading systems and options lessons'],
  ['harshbhagat', 'Harsh Bhagat', 'Harsh Bhagat trading', 36, 'S2', 'Trade setups and execution reviews'],
  ['apnatrader', 'Apna Trader', 'Apna Trader', 37, 'S2', 'Intraday and options education'],
  ['pricelessonhindi', 'Price Lesson Hindi', 'Price Lesson Hindi', 38, 'S2', 'Price-action frameworks'],
  ['pkrtrading', 'PKR Trading', 'PKR Trading', 39, 'S2', 'Index trading examples'],
  ['ayushthakur', 'Ayush Thakur', 'Ayush Thakur trading', 40, 'S2', 'Technical setups and trade reviews'],
  ['iitiantrader', 'IITian Trader - Saurabh Maurya', 'IITian Trader Saurabh Maurya', 41, 'S2', 'Intraday/options strategy lessons'],
  ['prssundar', 'PRS Sundar', 'PR Sundar', 42, 'S2', 'Screen for explicit intraday rules'],
  ['trendtraderkaran', 'Trend Trader Karan', 'Trend Trader Karan', 43, 'S2', 'Trend setups; exclude crypto-only videos'],
  ['vijaythakkar', 'Vijay Thakkar', 'Vijay Thakkar', 44, 'S2', 'Stock selection; separate positional systems'],
  ['kunalsaraogi', 'Kunal Saraogi', 'Kunal Saraogi', 45, 'S2', 'Technical structure and momentum'],
  ['nooreshmerani', 'Nooresh Merani - Analyse India', 'Nooresh Merani Analyse India', 46, 'S2', 'Breadth, relative strength and screening'],
  ['ashishkyal', 'Ashish Kyal - Waves Strategy Advisors', 'Ashish Kyal Waves Strategy', 47, 'S2', 'Wave-based and technical trading'],
  ['abhijitpaul', 'Abhijit Paul', 'Abhijit Paul trading', 48, 'S2', 'Technical systems and stock selection'],
  ['malkansview', 'Vishal Malkan - Malkansview', 'Malkansview Vishal Malkan', 49, 'S2', 'RSI and technical-analysis setups'],
  ['vishalmehta', 'Vishal B. Mehta', 'Vishal B Mehta', 50, 'S2', 'Systematic trading and backtesting'],
  ['itjegan', 'IT Jegan - Capitalzone', 'IT Jegan Capitalzone', 51, 'S3', 'Systematic options selling'],
  ['algobaba', 'AlgoBaba', 'AlgoBaba', 52, 'S3', 'Rules-based options systems'],
  ['thetagainers', 'Theta Gainers', 'Theta Gainers', 53, 'S3', 'Options-selling frameworks'],
  ['theoptionschool', 'The Option School', 'The Option School', 54, 'S3', 'Hedged options and adjustments'],
  ['optionsoracle', 'Options Oracle', 'Options Oracle', 55, 'S3', 'Options structures and risk'],
  ['quantsapp', 'Option Alpha - Shubham Agarwal / Quantsapp', 'Quantsapp', 56, 'S3', 'Locate official Quantsapp material; options analytics'],
  ['sensibullkannada', 'Sensibull Kannada', 'Sensibull Kannada', 57, 'S3', 'Kannada options education; check for a distinct official channel'],
  ['squareoff', 'SquareOff', 'SquareOff trading', 58, 'S3', 'Systematic intraday research'],
  ['tradewithpython', 'AlgoTrading with Python - TradeWithPython', 'TradeWithPython', 59, 'S3', 'Coding and execution research'],
  ['unofficed', 'Unofficed', 'Unofficed', 60, 'S3', 'Strategy research and automation'],
  ['learnapp', 'LearnApp', 'LearnApp', 61, 'S3', 'Expert lessons and trading frameworks'],
  ['upsurgeclub', 'Upsurge.club', 'Upsurge Club', 62, 'S3', 'Structured trading education'],
  ['tradingqna', 'Trading QnA', 'Trading QnA', 63, 'S3', 'Trading education; verify channel identity'],
  ['adigitalblogger', 'A Digital Blogger', 'A Digital Blogger', 64, 'S3', 'Trader interviews and strategy discovery'],
  ['joshtalksstockmarket', 'Josh Talks Stock Market', 'Josh Talks Stock Market', 65, 'S3', 'Guest discovery; distinguish stories from rules'],
  ['daytradertelugu', 'DAY TRADER Telugu', 'Day Trader Telugu', 66, 'S3', 'Telugu trading education'],
  ['sahasra', 'Sahasra - A Trading Community', 'Sahasra A Trading Community', 67, 'S3', 'Telugu Indian-market lessons'],
  ['tradingsecretstelugu', 'Trading Secrets - Telugu', 'Trading Secrets Telugu', 68, 'S3', 'Regional strategy discovery; verify identity'],
  ['moneypurse', 'Money Purse', 'Money Purse', 69, 'S3', 'Telugu market education and guest lessons'],
  ['shariquesamsudheen', 'Sharique Samsudheen', 'Sharique Samsudheen', 70, 'S3', 'Malayalam trading process and market context'],
  ['marketfeed', 'marketfeed', 'marketfeed', 71, 'S3', 'Trading education and systematic approaches'],
  ['arunishoptionbuyer', 'Arunish - Nifty Intraday Option Buyer', 'Arunish Nifty Intraday Option Buyer', 72, 'S3', 'Malayalam options-buying lessons'],
  ['tamilshare', 'Tamil Share', 'Tamil Share', 73, 'S3', 'Tamil technical-analysis education'],
  ['tradingpanthulu', 'Trading Panthulu', 'Trading Panthulu', 74, 'S3', 'Telugu technical setups'],
  ['learnwithmishan', 'Learn With Mishan', 'Learn With Mishan', 75, 'S3', 'Nifty scalping, pullbacks and RSI setups'],
  ['dhan', 'Dhan', 'Dhan', 76, 'S4', 'Strategy webinars and execution'],
  ['fyers', 'FYERS', 'FYERS', 77, 'S4', 'Charting, API and trading education'],
  ['zerodhavarsity', 'Zerodha Varsity', 'Zerodha Varsity', 78, 'S4', 'Market mechanics and derivatives foundations'],
  ['marketsbyzerodha', 'Markets by Zerodha', 'Markets by Zerodha', 79, 'S4', 'Market context and educational interviews'],
  ['upstox', 'Upstox', 'Upstox', 80, 'S4', 'Trading education and order mechanics'],
  ['angelone', 'Angel One', 'Angel One', 81, 'S4', 'Technical and derivatives webinars'],
  ['icicidirect', 'ICICI Direct', 'ICICI Direct', 82, 'S4', 'Derivatives and trading workshops'],
  ['kotakstockshaala', 'Kotak Securities', 'Kotak Securities', 83, 'S4', 'Options and technical education'],
  ['hdfcsec', 'HDFC Securities', 'HDFC Securities', 84, 'S4', 'Trading and derivatives webinars'],
  ['sharekhan', 'Sharekhan', 'Sharekhan', 85, 'S4', 'Technical-analysis workshops'],
  ['motilaloswal', 'Motilal Oswal', 'Motilal Oswal', 86, 'S4', 'Derivatives and market analysis'],
  ['5paisa', '5paisa', '5paisa', 87, 'S4', 'Trading basics and options lessons'],
  ['aliceblue', 'Alice Blue', 'Alice Blue', 88, 'S4', 'Technical setups and platform education'],
  ['tradesmart', 'TradeSmart', 'TradeSmart', 89, 'S4', 'Trading webinars and execution'],
  ['samco', 'Samco Securities', 'Samco Securities', 90, 'S4', 'Trading analytics and risk'],
  ['stoxbox', 'StoxBox', 'StoxBox', 91, 'S4', 'Technical education and market structure'],
  ['tradingcampus', 'Trading Campus', 'Trading Campus', 92, 'S4', 'Trading systems and technical lessons'],
  ['nseindia', 'NSE India', 'NSE India', 93, 'S4', 'Contract mechanics and market education'],
  ['nseacademy', 'NSE Academy', 'NSE Academy', 94, 'S4', 'Quantitative and derivatives education'],
  ['bseindia', 'BSE India', 'BSE India', 95, 'S4', 'Exchange products and mechanics'],
  ['tradetron', 'Tradetron', 'Tradetron', 96, 'S4', 'Strategy conditions and automation'],
  ['quantiply', 'Quantiply', 'Quantiply', 97, 'S4', 'Options-system settings and execution'],
  ['algobulls', 'AlgoBulls', 'AlgoBulls', 98, 'S4', 'Algorithmic strategy implementation'],
  ['streak', 'Streak', 'Streak', 99, 'S4', 'Indicator conditions and backtesting'],
  ['tradetiger', 'Tradetiger - Sharekhan tutorials', 'Sharekhan Tradetiger', 100, 'S4', 'Execution and screening tutorials; may overlap Sharekhan'],
];

function ytdlp(args, timeout = 240_000) {
  return run0(tool('yt-dlp'), args, { env: { ...process.env, PATH: toolPath() }, maxBuffer: 1 << 28, timeout });
}

function norm(s) {
  return String(s || '').toLowerCase().normalize('NFKD').replace(/[^a-z0-9 ]+/g, ' ').replace(/\s+/g, ' ').trim();
}

function score(name, query, title) {
  // share of the listed name's words found in the candidate's title (plus a bonus for an exact match)
  const t = ' ' + norm(title) + ' ';
  const words = norm(name).split(' ').filter(w => w.length > 1 && !['the', 'by', 'and', 'with', 'a'].includes(w));
  const hit = words.filter(w => t.includes(' ' + w + ' ') || t.includes(w)).length / Math.max(1, words.length);
  return hit + (norm(title) === norm(name) || norm(title) === norm(query) ? 0.5 : 0);
}

async function resolve() {
  const reg = JSON.parse(readFileSync(REG, 'utf8'));
  const out = existsSync(OUT) ? JSON.parse(readFileSync(OUT, 'utf8')) : {};
  for (const [key, name, query, pos, section, focus] of CHANNELS) {
    const base = { key, name, query, pos, section, focus };
    if (reg[key]?.pick) {
      out[key] = { ...base, existing: true, pick: reg[key].pick, pick_title: reg[key].pick_title, lists: reg[key].lists,
                   group: reg[key].group, earlier: reg[key].earlier || '', sure: !!reg[key].sure };
      process.stdout.write(`${pos} ${key}: existing (${reg[key].pick_title})\n`);
      continue;
    }
    if (out[key]?.pick && out[key].checked) { process.stdout.write(`${pos} ${key}: kept (${out[key].pick_title})\n`); continue; }
    try {
      const url = 'https://www.youtube.com/results?search_query=' + encodeURIComponent(query) + '&sp=EgIQAg%253D%253D';
      const { stdout } = await ytdlp(['--ignore-config', '--flat-playlist', '--dump-single-json', '--playlist-end', '5', url]);
      const data = JSON.parse(stdout);
      const candidates = (data.entries || []).filter(e => e.id && /^UC/.test(e.id || e.channel_id || '')).map(e => ({
        id: e.channel_id || e.id, title: e.title || e.channel, followers: e.channel_follower_count ?? null,
        about: String(e.description || '').slice(0, 140).replace(/\s+/g, ' '), score: +score(name, query, e.title || e.channel).toFixed(2),
      }));
      const good = candidates.filter(c => c.score >= 0.5);
      const pick = (good.length ? good : candidates).slice().sort((a, b) => (b.score >= 0.5) - (a.score >= 0.5) || (b.followers || 0) - (a.followers || 0))[0] || null;
      out[key] = { ...base, existing: false, candidates, pick: pick?.id || null, pick_title: pick?.title || null,
                   pick_followers: pick?.followers ?? null, sure: !!(pick && pick.score >= 0.75) };
    } catch (e) {
      out[key] = { ...base, existing: false, error: String(e.message).slice(0, 200) };
    }
    mkdirSync(dirname(OUT), { recursive: true });
    writeFileSync(OUT, JSON.stringify(out, null, 1));
    process.stdout.write(`${pos} ${key}: ${out[key].pick_title || out[key].error} (${out[key].pick_followers ?? '-'}) ${out[key].sure ? '' : '  <-- CHECK'}\n`);
  }
  writeFileSync(OUT, JSON.stringify(out, null, 1));
}

async function catalogue() {
  const { catalogueChannel } = await import('file:///' + APP + '/lib/channels.mjs');
  const reg = JSON.parse(readFileSync(OUT, 'utf8'));
  const only = (process.argv.find(a => a.startsWith('--only=')) || '').slice(7).split(',').filter(Boolean);
  const todo = Object.values(reg).filter(r => r.pick && !r.skip && (!only.length || only.includes(r.key)));
  const fresh = id => { const f = join(APP, 'data', 'channels', id + '.json'); return existsSync(f) && Date.now() - statSync(f).mtimeMs < 14 * 86400e3; };
  let i = 0;
  const worker = async () => {
    while (i < todo.length) {
      const r = todo[i++];
      if (fresh(r.pick)) { process.stdout.write(`${r.pos} ${r.key}: catalogue fresh, kept\n`); continue; }
      const t0 = Date.now();
      try {
        const s = await catalogueChannel('https://www.youtube.com/channel/' + r.pick, { tabs: ['videos', 'streams'], limit: 2500 });
        process.stdout.write(`${r.pos} ${r.key}: ${s.total} uploads, P1 ${s.p1}, P2 ${s.p2} (${((Date.now() - t0) / 1000).toFixed(0)} s)\n`);
      } catch (e) {
        process.stdout.write(`${r.pos} ${r.key}: FAILED ${String(e.message).slice(0, 160)}\n`);
      }
    }
  };
  await Promise.all([worker(), worker(), worker()]);
}

const cmd = process.argv[2];
if (cmd === 'resolve') await resolve();
else if (cmd === 'catalogue') await catalogue();
else if (cmd === 'count') console.log(CHANNELS.length, 'channels;', new Set(CHANNELS.map(c => c[0])).size, 'unique keys');
