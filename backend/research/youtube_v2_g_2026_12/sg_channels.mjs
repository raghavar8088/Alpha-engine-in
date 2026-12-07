// Version 2, batch 2 (4 Dec 2026): the owner's 100-channel list for Indian STOCK intraday and stock selection ("list J",
// pasted 4 Dec 2026), in the owner's order (a research list, not a ranking; the owner suggests starting with 1-15).
// Each row: [key, name as listed, position J#, section, what the owner pointed at, video search words, channel id when an
// earlier study already resolved the channel ('' = found here by a YouTube channel search, checked by hand)].
//   node sj_channels.mjs resolve           -> registry/channels.json (known ids copied, the rest searched)
//   node sj_channels.mjs find [keys]       -> registry/find.json: a YouTube video search per row (the owner's pointer),
//                                            every result kept with its channel, so the pointed video can be picked
//   node sj_channels.mjs catalogue [keys]  -> the Trading Video Lab's channel files (every upload; kept unless --refresh)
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
const FIND = join(HERE, 'registry', 'find.json');

// J1 = 1-25 (start here), J2 = 26-50, J3 = 51-75, J4 = 76-100 (the owner's four blocks)
export const CHANNELS = [
  ['upsurgeclub', 'Upsurge Club', 1, 'J1', "Jyoti Budhia's stock intraday masterclass - stock selection and trade planning", 'Upsurge Club Jyoti Budhia intraday stock selection masterclass', 'UCQQojT_AmVWGb4Eg-QniuBA'],
  ['tradingwithgroww', 'Trading with Groww', 2, 'J1', 'Equity intraday strategy - rules, stock selection and a backtest discussion', 'Trading with Groww equity intraday strategy stock selection backtest', 'UC9o1F_8M5B1hZ00posMaY0g'],
  ['dhan', 'Dhan', 3, 'J1', 'Morning stock selection using VWAP and inside bars ("No Screener Needed!")', 'Dhan morning stock selection VWAP inside bar No Screener Needed', 'UCEzHCpvFWoF85UabbzKTkOQ'],
  ['traderfortomorrow', 'Trader For Tomorrow', 4, 'J1', 'Three intraday approaches using StockEdge - scans, entries, rules and trading costs', 'Trader For Tomorrow intraday StockEdge scans three approaches', ''],
  ['samco', 'Samco Securities', 5, 'J1', 'Build a Chartink scanner - identify bullish and bearish intraday stocks', 'Samco Chartink scanner intraday bullish bearish stocks', 'UC7fF2yVUbUIpPghpkbmfGPw'],
  ['tradingcafeindia', 'Trading Cafe India', 6, 'J1', 'Intraday stock-selection techniques', 'Trading Cafe India intraday stock selection', 'UCCW6WdKJfqFUfoio0Lr0iHw'],
  ['vbcapital', 'VB Capital', 7, 'J1', 'One-hour intraday setup - price, volume, RSI, Supertrend and risk rules', 'VB Capital one hour intraday setup RSI Supertrend volume', ''],
  ['lemonn', 'Lemonn', 8, 'J1', 'Five-candle cash-market breakout - a structured equity intraday lesson', 'Lemonn five candle breakout intraday cash', ''],
  ['aatradingblog', 'A&A Trading Blog', 9, 'J1', 'CPR and pivot-point intraday setup, including stock selection', 'A&A Trading Blog CPR pivot intraday strategy stock selection', 'UCqCuHlewag_cTtI5Q-YZMGw'],
  ['stockinvestmentacademy', 'Stock Investment Academy - Amar Bhatia', 10, 'J1', 'Selecting stocks during the live market', 'Stock Investment Academy Amar Bhatia select stocks live market intraday', ''],
  ['streak', 'Streak', 11, 'J1', 'Intraday strategies and scanners - rule-based examples and common pitfalls', 'Streak intraday strategy scanner', 'UC4O3-nepc3H7emiIoAmj-Zg'],
  ['definedge', 'Definedge', 12, 'J1', 'Relative-strength stock selection - finding stronger stocks for intraday', 'Definedge relative strength stock selection intraday', 'UCICfD1symX5FjUyaZkZEQKg'],
  ['madrastrader', 'The Madras Trader', 13, 'J1', 'Selecting stocks for intraday and swing trading', 'The Madras Trader stock selection intraday', 'UCqxH7wzv-sMrCnjP3lM3Nmw'],
  ['cprbykgs', 'Gomathi Shankar - CPR BY KGS', 14, 'J1', 'CPR-based intraday stock selection, in Tamil', 'CPR by KGS Gomathi Shankar stock selection CPR intraday', 'UCdqyRScesQZPq5bh6zEzaDg'],
  ['stockniti', 'Stock Niti', 15, 'J1', 'Channel: volume-based stock trading, intraday lessons and risk management', 'Stock Niti volume intraday trading', ''],
  ['vivekbajaj', 'Vivek Bajaj', 16, 'J1', 'Momentum-stock selection for intraday and swing', 'Vivek Bajaj momentum stock selection intraday', 'UCBnG19e3YPT3OTMY7uFfu7A'],
  ['face2face', 'Face2Face Podcast 1M / Elearnmarkets', 17, 'J1', 'Intraday discussion with Yashraj Rana', 'Face2Face Yashraj Rana intraday', 'UCMec1m9iUC3agiEK-nsndSg'],
  ['stockedge', 'StockEdge', 18, 'J1', 'Strategy filters and combination scans for stock selection', 'StockEdge combination scan intraday stock selection strategy', 'UCmkNoDHBfKzPnXWTNoYQc7A'],
  ['boomingbulls', 'Booming Bulls', 19, 'J1', 'Intraday stock selection and trading preparation', 'Booming Bulls intraday stock selection', 'UC2sIhf108S02F0Qlb2a88eQ'],
  ['siddharthbhanushali', 'Siddharth Bhanushali', 20, 'J1', 'Intraday introduction and stock-selection methods', 'Siddharth Bhanushali intraday stock selection', 'UCoi7mlbUebBpQmDtB3L557A'],
  ['nitinbhatia', 'Nitin Bhatia', 21, 'J1', 'Intraday trading process - watchlists, sector trends and market filters', 'Nitin Bhatia intraday stock selection watchlist sector', 'UCqvVj1LkOpA8tjb7RadTvOg'],
  ['tradingchanakya', 'Trading Chanakya', 22, 'J1', 'Trading a regular stock watchlist - ATR, opening-range setups and costs', 'Trading Chanakya intraday watchlist ATR opening range', 'UCUgUjyt6jcyxfM4FCmxZcgw'],
  ['pushkarrajthakur', 'Pushkar Raj Thakur', 23, 'J1', 'Finding momentum stocks for day trading', 'Pushkar Raj Thakur momentum stocks intraday', 'UCEAAzv2OBqxsSczKJ2QZyGQ'],
  ['neerajjoshi', 'Neeraj Joshi', 24, 'J1', 'Selecting stocks for intraday trading', 'Neeraj Joshi intraday stock selection', 'UCfYHvYyFICHwHVO9lHwmiig'],
  ['stockpro', 'Stock Pro', 25, 'J1', 'Filtering stocks for intraday ("Learn Smart Screening Techniques")', 'Stock Pro intraday stock screening techniques', 'UCQIRijkQ8zNDe_jR0RhZpVA'],
  ['stockburner', 'Stock Burner', 26, 'J2', 'Intraday stock-selection process', 'Stock Burner intraday stock selection', 'UCJrAfJ39rplnIFssSedUQOQ'],
  ['fyers', 'FYERS', 27, 'J2', 'Opening-range breakout automation ("Automate by FYERS")', 'FYERS opening range breakout automate', 'UCCOTK4jjJp97YUFfPzKAfbA'],
  ['upstox', 'Upstox', 28, 'J2', 'Breakout methods for intraday and swing trading', 'Upstox breakout intraday strategy', 'UCOBm5PAfMS7wy_WYPvGjSiQ'],
  ['angelone', 'Angel One', 29, 'J2', 'Opening-range breakout lesson - stocks and options', 'Angel One opening range breakout strategy', 'UCHzAyAwFbp2KVwvZ_fJuH0Q'],
  ['learnapp', 'Prateek Singh - LearnApp', 30, 'J2', 'Choosing indicators and timeframes for trading systems', 'Prateek Singh LearnApp indicators timeframe trading system', 'UC-tDQ1jXnJ27Ll85xNSn9sQ'],
  ['5paisa', '5paisa', 31, 'J2', 'Stock-selection masterclass with Ashwani Gujral', '5paisa Ashwani Gujral stock selection intraday', 'UCXcPmSjgThvZ5U69Z3B8tlQ'],
  ['kotaksecurities', 'Kotak Securities', 32, 'J2', 'Rules for selecting intraday stocks', 'Kotak Securities how to select stocks for intraday', ''],
  ['hdfcsec', 'HDFC securities', 33, 'J2', 'Intraday setup and trading from charts', 'HDFC securities intraday trading setup chart', 'UCPicfXzzaSQ0S97WDSbNPcA'],
  ['icicidirect', 'ICICI Direct', 34, 'J2', 'When to avoid intraday trading - market-condition filters', 'ICICI Direct when not to trade intraday', 'UCS60mGL4Gj-reXpogjGqt2w'],
  ['pivotcall', 'Pivot Call', 35, 'J2', 'Day-trading strategy lesson', 'Pivot Call day trading strategy stocks', 'UCoFSwfRGHru5K82atxgsLGA'],
  ['sunilminglani', 'Sunil Minglani', 36, 'J2', 'Intraday entry placement and timing', 'Sunil Minglani intraday entry', 'UCS8WLwuVszq1g2oeBzboUmQ'],
  ['kunalsaraogi', 'Kunal Saraogi', 37, 'J2', 'His intraday stock-selection process', 'Kunal Saraogi intraday stock selection', 'UCEk5D5RfUgAJd3VfCz3vWTw'],
  ['nkstocktalk', 'NK Stock Talk', 38, 'J2', 'Selecting intraday stocks in a bearish market', 'NK Stock Talk intraday stock selection bearish market', 'UCjqGrJ3ZqFeF83DYQMTtf-A'],
  ['sagarsinha', 'Sagar Sinha', 39, 'J2', 'Intraday support and resistance - entry and exit planning', 'Sagar Sinha intraday support resistance entry exit', ''],
  ['daytradertelugu2', 'DAY TRADER తెలుగు 2.0', 40, 'J2', 'Channel: Telugu stock-selection and trading lessons', 'DAY TRADER Telugu 2.0 stock selection', ''],
  ['tradingpanthulu', 'Trading Panthulu', 41, 'J2', 'Intraday stock selection, in Telugu', 'Trading Panthulu intraday stock selection', 'UCI9cqO-Jm1gEMFX6LzWDC8w'],
  ['tradeachievers', 'Trade Achievers', 42, 'J2', 'Choosing stocks for intraday, in Tamil (#voiceoftraders)', 'Trade Achievers intraday stock selection Tamil', 'UCzk4zJEoZMnjvpoN0HlKjHQ'],
  ['fortunetalks', 'Fortune Talks', 43, 'J2', 'Timeframe selection and multi-timeframe analysis', 'Fortune Talks multiple time frame analysis', 'UCJZ3K3VUw36fas_HPzTPHVQ'],
  ['chennaitradingacademy', 'Chennai Trading Academy', 44, 'J2', 'Entry, stop-loss and profit-booking concepts, in Tamil', 'Chennai Trading Academy entry stop loss target intraday', 'UCcgBNWuHaU4n2OtpppAdQZA'],
  ['thesimpletrade', 'The Simple Trade', 45, 'J2', 'Opening-range breakout, in Tamil ("Simple Intraday Trading Strategy")', 'The Simple Trade opening range breakout Tamil simple intraday trading strategy', 'UCYRB8kDbaW6a1Gufr_qwVTA'],
  ['smarttrader', 'SMART TRADER', 46, 'J2', 'Channel: NSE intraday material, including RSI and Supertrend', 'SMART TRADER intraday RSI supertrend NSE', ''],
  ['marketfeedmalayalam', 'marketfeed Malayalam', 47, 'J2', 'Equity open-high / open-low strategy', 'marketfeed malayalam open high open low strategy', 'UCI3xglPwpwFwtEuCdyv6SpA'],
  ['marketfeedtelugu', 'marketfeed Telugu', 48, 'J2', 'Morning equity screening and OHL filters', 'marketfeed telugu open high low stock selection', 'UCL6of0Gyetn190RepMVfX_A'],
  ['shariquesamsudheen', 'Sharique Samsudheen', 49, 'J2', 'Open-high / open-low intraday lesson, in Malayalam', 'Sharique Samsudheen open high open low intraday', 'UC9CKy1ai9qI8p6_Oh0Qa3Rg'],
  ['tamilstockmarket', 'Tamil Stock Market', 50, 'J2', 'Opening-range breakout strategy, in Tamil ("ORB Strategy in Tamil")', 'ORB strategy in Tamil opening range breakout', ''],
  ['tamilshare', 'Tamil Share', 51, 'J3', 'Intraday breakout lesson, in Tamil', 'Tamil Share intraday breakout', 'UCsv9uKTMVLSDlkZrdzqYWgQ'],
  ['growwtamil', 'Groww Tamil', 52, 'J3', 'Intraday trading masterclass - short selling, setups and execution ("Trading Tamil")', 'Groww Tamil intraday trading masterclass short selling', ''],
  ['zebu', 'Zebu', 53, 'J3', 'Pre-open analysis and opening-level preparation', 'Zebu pre open market analysis intraday', 'UCKbEVG1fH1TwkNDe6OM-zxg'],
  ['dhantamil', 'Dhan Tamil', 54, 'J3', 'CPR stock selection - examples include TCS, SBI and Titan', 'Dhan Tamil CPR stock selection', 'UCuF8XLks1Dp-dU9lRzMdloA'],
  ['growwkannada', 'Groww Kannada', 55, 'J3', 'Selecting intraday stocks, in Kannada ("Stock Market Kannada")', 'Groww Kannada intraday stock selection', 'UChmnNqIzmrkoSsFqkma83_w'],
  ['stockmarketvidyalay', 'Stock Market Vidyalay Odia', 56, 'J3', 'Bajaj Finance intraday example', 'Stock Market Vidyalay Odia Bajaj Finance intraday', 'UCRZVt0nE8f5TJQqdVKyGiww'],
  ['paisatobanega', 'PaisaToBanega', 57, 'J3', 'First-30-minute candle setup', 'PaisaToBanega 30 minute candle intraday strategy', 'UCJKkXaAp1ZvF9u9FtYdrx6w'],
  ['aliceblue', 'Alice Blue', 58, 'J3', 'Intraday strategy concepts - momentum, pivots, support and resistance', 'Alice Blue intraday strategy pivot momentum', 'UCrAM1_NV3j5_l8VoukiXv2g'],
  ['alicebluetelugu', 'Alice Blue Telugu', 59, 'J3', 'EMA-based intraday lesson', 'Alice Blue Telugu EMA intraday strategy', ''],
  ['breakoutmotilal', 'Breakout with Motilal Oswal', 60, 'J3', 'Intraday preparation and trade filters', 'Breakout with Motilal Oswal intraday', ''],
  ['motilaloswal', 'Motilal Oswal Financial Services', 61, 'J3', 'Selecting stocks for day trading', 'Motilal Oswal how to select stocks for intraday trading', 'UCk8EZaxKvAi1a5AEe4Hobmg'],
  ['iifl', 'IIFL Capital Services', 62, 'J3', 'Intraday stock-selection approaches ("IIFL Securities")', 'IIFL Securities intraday stock selection', ''],
  ['tradersgurukul', 'Traders Gurukul', 63, 'J3', 'Failed breakouts and trapped traders - applies to cash stocks', 'Traders Gurukul failed breakout trapped traders', ''],
  ['capitalzone', 'CapitalZone தமிழ்', 64, 'J3', "IT Jegan's intraday stock-selection lesson", 'CapitalZone IT Jegan intraday stock selection', 'UCke6ygIkcouKm7R3nLSyalA'],
  ['marketgurukul', 'MarketGurukul', 65, 'J3', 'Entry, stop-loss and take-profit concepts', 'MarketGurukul entry stop loss target', 'UC6ZkHcW5QQubZ-Q6XYINE3Q'],
  ['wealthinfo', 'Wealth Info', 66, 'J3', 'Stock selection and gap setups, in Kannada ("Share Market Kannada")', 'Wealth Info share market Kannada gap stock selection intraday', ''],
  ['stockmarkettelugutips', 'Stock Market Telugu Tips', 67, 'J3', 'Screening intraday stocks using Groww', 'Stock Market Telugu Tips intraday stock selection Groww screener', ''],
  ['tradingsecretsmalayalam', 'Trading Secrets', 68, 'J3', 'Preparing an intraday stock watchlist, in Malayalam', 'Trading Secrets Malayalam intraday stock watchlist', ''],
  ['mallustocktrader', 'Mallustocktrader', 69, 'J3', 'Live-market stock screening, gap and volume analysis ("Best Intraday Screener Malayalam")', 'Mallustocktrader best intraday screener Malayalam', ''],
  ['marathitrader', 'Marathi trader2.0', 70, 'J3', 'Intraday stock-selection process, in Marathi', 'Marathi trader 2.0 intraday stock selection', ''],
  ['dhanmarathi', 'Dhan Marathi', 71, 'J3', 'Stock selection using 9 / 20 EMA ("9+20 EMA Technique")', 'Dhan Marathi 9 20 EMA technique', ''],
  ['akshaydutta', 'The Akshay Dutta: Business Coach', 72, 'J3', 'Volume, volatility and gap filters, in Bengali ("Intraday Stock Selection Bangla")', 'Akshay Dutta intraday stock selection Bangla', ''],
  ['tradingbarta', 'Trading Barta', 73, 'J3', 'Intraday stock selection, in Bengali', 'Trading Barta intraday stock selection Bengali', ''],
  ['askdineshkumar', 'Ask Dinesh Kumar - CPR Trading', 74, 'J3', 'CPR and volatility-based stock screening (#stockselection)', 'Ask Dinesh Kumar CPR stock selection', ''],
  ['powerofstocksglobal', 'POWER OF STOCKS GLOBAL', 75, 'J3', 'Selecting stocks during the live market', 'Power of Stocks Global stock selection live market', ''],
  ['abhishekkar', 'Abhishek Kar', 76, 'J4', 'Beginner intraday setup and stock selection', 'Abhishek Kar intraday trading setup stock selection', ''],
  ['strategicstocks', 'Strategic Stocks', 77, 'J4', 'Backtesting an indicator-combination strategy', 'Strategic Stocks backtest indicator strategy', 'UCOr4whRlW4GlNu5q5y4ZX8A'],
  ['funtechni', 'Fun Techni By Adarsh', 78, 'J4', 'Camarilla intraday setup and Chartink scanner', 'Fun Techni Adarsh Camarilla intraday chartink', ''],
  ['kingresearch', 'King Research Academy', 79, 'J4', '9:25 AM stock-selection setup ("Strategy Breakdown")', 'King Research Academy 9:25 stock selection strategy', ''],
  ['kannadasharemarket', 'Kannada Share Market', 80, 'J4', 'Intraday learning and stock-filter resources', 'Kannada Share Market intraday stock selection', ''],
  ['tradingindia', 'Trading India', 81, 'J4', 'Momentum-stock selection for intraday', 'Trading India momentum stock selection intraday', ''],
  ['intradayscreener', 'IntradayScreener', 82, 'J4', 'Channel: stock-screening tools and platform tutorials', 'IntradayScreener intraday screener', ''],
  ['equity2commodity', 'Equity2Commodity', 83, 'J4', 'Opening-five-minute stock-selection method', 'Equity2Commodity first 5 minute stock selection', 'UCfJDLFYo0sSdBTGnrJGyCjw'],
  ['prabhatsir', 'Nifty Trading by Prabhat Sir G', 84, 'J4', 'Intraday stock selection and reversal entries ("Perfect Entry Setup")', 'Prabhat Sir intraday stock selection perfect entry setup', ''],
  ['growwtelugu', 'Groww Telugu', 85, 'J4', 'Liquidity, volatility and intraday stock filters', 'Groww Telugu intraday stock selection', ''],
  ['growwmalayalam', 'Groww Malayalam', 86, 'J4', 'Intraday stock-selection lesson ("Trading Malayalam")', 'Groww Malayalam intraday stock selection', ''],
  ['dhankannada', 'Dhan Kannada', 87, 'J4', 'Channel: Kannada intraday stock-selection and technical lessons', 'Dhan Kannada intraday stock selection', ''],
  ['alicebluetamil', 'Alice Blue Tamil', 88, 'J4', 'First-15-minute opening-range breakout ("ORB Strategy in Tamil")', 'Alice Blue Tamil ORB 15 minute strategy', ''],
  ['enrichmoneytamil', 'Enrich Money Tamil', 89, 'J4', 'Intraday Fibonacci retracement and extension', 'Enrich Money Tamil Fibonacci intraday', ''],
  ['sahi', 'SAHI', 90, 'J4', 'Session volume profile - stocks as well as indices', 'SAHI session volume profile intraday stocks', ''],
  ['primetechnicalindia', 'Prime Technical India', 91, 'J4', 'Low-volume intraday setup with Kushal Varshney', 'Kushal Varshney low volume intraday setup', ''],
  ['chartinkintraday', 'CHARTINK INTRADAY INDIA', 92, 'J4', 'Channel: scanner logic and strategy coding (an independent creator, not Chartink itself)', 'CHARTINK INTRADAY INDIA scanner', ''],
  ['voiceoftraders', 'Voice of Traders by Spider Software', 93, 'J4', 'Opening-session intraday strategy', 'Voice of Traders Spider Software opening intraday strategy', 'UCNCbfxHhb10iFSNRLLwPO9Q'],
  ['tradebrains', 'Trade Brains', 94, 'J4', 'Intraday stock-selection and risk basics', 'Trade Brains intraday stock selection', ''],
  ['versatileashutosh', 'Versatile Ashutosh', 95, 'J4', 'Open-high / open-low intraday method', 'Versatile Ashutosh open high low strategy', ''],
  ['scientificinvestor', 'Scientific Investor', 96, 'J4', 'Intraday strategy with a stock-selection scanner ("Intraday Stock Scanner")', 'Scientific Investor intraday stock scanner', ''],
  ['malkansview', 'Malkansview', 97, 'J4', 'Technical setups across intraday and swing trading', 'Malkansview intraday setup', 'UCKxWWqBQZYKTA01GkyQdMHA'],
  ['anantladha', 'Anant Ladha / Invest Aaj For Kal', 98, 'J4', '9:15 AM intraday strategy lesson', 'Invest Aaj For Kal 9:15 intraday strategy', ''],
  ['sharemarketmarathi', 'Share Market Marathi', 99, 'J4', 'Active-stock selection using price and open interest, with stock-options material', 'Share Market Marathi stock selection open interest', ''],
  ['stockmarkettelugu', 'Stock Market Telugu', 100, 'J4', 'Intraday stock selection and risk basics ("Stock Market Series Telugu")', 'Stock Market Telugu intraday stock selection', ''],
];

const ytdlp = (args, timeout = 300_000) =>
  run0(tool('yt-dlp'), args, { env: { ...process.env, PATH: toolPath() }, maxBuffer: 1 << 28, timeout });
const norm = s => String(s || '').toLowerCase().normalize('NFKD').replace(/[^a-z0-9\u0900-\u0dff]+/g, ' ').trim();
const STOP = ['the', 'by', 'with', 'trading', 'and', 'of', 'a', 'tv', 'official', 'channel', 'markets', 'live', 'by'];
const toks = s => new Set(norm(s).split(' ').filter(t => t.length > 1 && !STOP.includes(t)));
function score(name, title) {
  const want = toks(name.split(' - ')[0].split(' / ')[0]);
  const got = toks(title);
  if (!want.size || !got.size) return 0;
  let hit = 0;
  for (const t of want) if (got.has(t) || [...got].some(g => g.startsWith(t) || t.startsWith(g))) hit++;
  return hit / want.size;
}
const sleep = ms => new Promise(r => setTimeout(r, ms));
const load = (f, d = {}) => (existsSync(f) ? JSON.parse(readFileSync(f, 'utf8')) : d);
const save = (f, x) => { mkdirSync(dirname(f), { recursive: true }); writeFileSync(f, JSON.stringify(x, null, 1)); };

async function resolve() {
  const out = load(OUT);
  for (const [key, name, pos, section, pointer, query, known] of CHANNELS) {
    const base = { key, name, pos, section, pointer, query };
    if (known) { out[key] = { ...(out[key] || {}), ...base, pick: known, earlier: 'resolved by an earlier study', sure: true }; continue; }
    if (out[key]?.pick && out[key]?.checked) { Object.assign(out[key], base); continue; }
    const url = 'https://www.youtube.com/results?search_query=' + encodeURIComponent(name.split(' - ')[0].split(' / ')[0]) + '&sp=EgIQAg%253D%253D';
    try {
      const { stdout } = await ytdlp(['--ignore-config', '--no-warnings', '--flat-playlist', '-J', '--playlist-end', '6', url], 120_000);
      const j = JSON.parse(stdout);
      const candidates = (j.entries || []).filter(e => /^UC[\w-]{22}$/.test(e.id || '')).map(e => ({
        id: e.id, title: e.title || e.channel, followers: e.channel_follower_count ?? null,
        about: String(e.description || '').slice(0, 140).replace(/\s+/g, ' '), score: +score(name, e.title || e.channel).toFixed(2),
      }));
      const good = candidates.filter(c => c.score >= 0.5);
      const pick = (good.length ? good : candidates).slice().sort((a, b) => b.score - a.score || (b.followers || 0) - (a.followers || 0))[0] || null;
      out[key] = { ...base, earlier: '', candidates, pick: pick?.id || null, pick_title: pick?.title || null,
        pick_followers: pick?.followers ?? null, pick_score: pick?.score ?? null, sure: !!(pick && pick.score >= 0.75) };
    } catch (e) {
      out[key] = { ...base, earlier: '', error: String(e.message).slice(0, 200) };
    }
    save(OUT, out);
    process.stdout.write(`${pos} ${key}: ${out[key].pick_title || out[key].error} (${out[key].pick_followers ?? '-'}, score ${out[key].pick_score ?? '-'})${out[key].sure ? '' : '  <-- CHECK'}\n`);
    await sleep(1500);
  }
  save(OUT, out);
}

async function find() {
  // A YouTube search with the pointer's words: every result with its channel, duration and views (no media).
  const reg = load(OUT);
  const out = load(FIND);
  const only = process.argv[3] && !process.argv[3].startsWith('--') ? new Set(process.argv[3].split(',')) : null;
  // list G: the rows come from this package's registry (no pointer videos: the channel's name + "strategy" is searched)
  for (const r of Object.values(reg).sort((a, b) => a.pos - b.pos)) {
    const { key, pos, pointer } = r;
    const query = `${r.query || r.name} intraday strategy`;
    if (only && !only.has(key)) continue;
    if (out[key]?.results?.length && !process.argv.includes('--refresh')) continue;
    try {
      const { stdout } = await ytdlp(['--ignore-config', '--no-warnings', '--flat-playlist', '-J', 'ytsearch25:' + query], 150_000);
      const j = JSON.parse(stdout);
      const results = (j.entries || []).map(e => ({ id: e.id, title: e.title, channel: e.channel || e.uploader, channel_id: e.channel_id,
        minutes: Math.round((e.duration || 0) / 60), views: e.view_count ?? null }));
      const mine = reg[key]?.pick ? results.filter(r => r.channel_id === reg[key].pick) : [];
      out[key] = { key, pos, pointer, query, results, own: mine.map(r => r.id) };
      process.stdout.write(`${pos} ${key}: ${results.length} results, ${mine.length} from the channel\n`);
    } catch (e) {
      out[key] = { key, pos, pointer, query, error: String(e.message).slice(0, 200), results: [] };
      process.stdout.write(`${pos} ${key}: FAILED ${String(e.message).slice(0, 120)}\n`);
    }
    save(FIND, out);
    await sleep(2500);
  }
}

async function catalogue() {
  const { catalogueChannel } = await import('file:///' + APP + '/lib/channels.mjs');
  const reg = load(OUT);
  const only = process.argv[3] && !process.argv[3].startsWith('--') ? new Set(process.argv[3].split(',')) : null;
  const refresh = process.argv.includes('--refresh');
  const todo = Object.values(reg).filter(r => r.pick && (!only || only.has(r.key))).sort((a, b) => a.pos - b.pos);
  const have = id => existsSync(join(APP, 'data', 'channels', id + '.json'));
  let i = 0;
  const worker = async () => {
    while (i < todo.length) {
      const r = todo[i++];
      if (have(r.pick) && !refresh) { process.stdout.write(`${r.pos} ${r.key}: catalogue kept\n`); continue; }
      const t0 = Date.now();
      try {
        const s = await catalogueChannel('https://www.youtube.com/channel/' + r.pick, { tabs: ['videos', 'streams'], limit: 3000 });
        process.stdout.write(`${r.pos} ${r.key}: ${s.total} uploads (${((Date.now() - t0) / 1000).toFixed(0)} s)\n`);
      } catch (e) {
        process.stdout.write(`${r.pos} ${r.key}: FAILED ${String(e.message).slice(0, 160)}\n`);
      }
    }
  };
  await Promise.all([worker(), worker(), worker()]);
}

const cmd = process.argv[2];
if (cmd === 'resolve') await resolve();
else if (cmd === 'find') await find();
else if (cmd === 'catalogue') await catalogue();
else console.log('usage: node sj_channels.mjs resolve | find [keys] [--refresh] | catalogue [keys] [--refresh]');
