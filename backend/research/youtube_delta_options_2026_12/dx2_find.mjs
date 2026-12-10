// Delta options, list 2 (the owner's 50 more channels, 10 Dec 2026): find each channel's strategy videos on YouTube.
// The list names channels (six rows name a video), so each row is searched by its channel and option-strategy words
// (yt-dlp YouTube search, titles and channels only, no video opened). Hits from the row's channel (any of its names)
// are kept for a person to pick from; picks go to catalogue/picks2.tsv by hand. Output: catalogue/find2.json.
//   node dx2_find.mjs [n=12] [rows=1-50]
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { writeFileSync, mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const run0 = promisify(execFile);
const APP = 'D:/INDIAN MARKET/youtube-video-explainer-reviewed';
const { tool, toolPath } = await import('file:///' + APP + '/lib/tools.mjs');
const HERE = dirname(fileURLToPath(import.meta.url));
const N = Number(process.argv[2] || 12);
const [R0, R1] = (process.argv[3] || '1-50').split('-').map(Number);

// row -> [[channel names], queries...]   (row numbers are the owner's list's)
export const ROWS = {
  1: [['P R Sundar', 'PR Sundar'], 'P R Sundar bitcoin options', 'PR Sundar crypto option selling delta exchange', 'P R Sundar BTC options strategy adjustment'],
  2: [['Crypto Options Academy'], 'Smart Adjustments for Breakouts crypto options', 'Crypto Options Academy BTC option selling', 'Crypto Options Academy expiry day strategy'],
  3: [['CoinSwitch'], 'CoinSwitch crypto options strategy CPR', 'CoinSwitch options trading pivot points bitcoin', 'CoinSwitch bitcoin option selling strategy'],
  4: [['Ganesh Sharma'], 'Ganesh Sharma bitcoin covered call', 'Ganesh Sharma crypto options greeks', 'Ganesh Sharma delta exchange options strategy'],
  5: [['HavenArk Academy', 'HavenArk'], 'HavenArk Academy weekly BTC option selling', 'HavenArk bitcoin options strategy'],
  6: [['MoneyZG'], 'MoneyZG crypto options', 'MoneyZG bitcoin options strategy'],
  7: [['Coincall Academy', 'Coincall'], 'Coincall options strategy', 'Coincall academy volatility strategy bitcoin'],
  8: [['CoinGreeks', 'Crypto with RK Gupta', 'RK Gupta'], 'Crypto Options Strategy Builder', 'Crypto with RK Gupta options strategy', 'CoinGreeks BTC options strategy'],
  9: [['Bybit'], 'Bybit options trading strategy', 'Bybit learn options strategy bitcoin'],
  10: [['Binance'], 'Binance options covered call BTC', 'Binance options trading strategy'],
  11: [['Paradigm'], 'Paradigm crypto options strategy', 'Paradigm BTC options flow volatility'],
  12: [['Amberdata', 'AD Derivatives'], 'Amberdata options strategy bitcoin', 'AD Derivatives bitcoin options volatility'],
  13: [['The Options Insider', 'Options Insider'], 'Options Insider crypto rundown bitcoin options', 'The Crypto Rundown options insider'],
  14: [['Volametric'], 'Volametric bitcoin iron condor', 'Volametric BTC options calendar'],
  15: [['Option Prophets', 'Options Prophets'], 'Option Prophets bitcoin strangle', 'Option Prophets real options trading BTC ETH'],
  16: [['MCX', 'MCX India', 'Multi Commodity Exchange'], 'MCX gold options contract', 'MCX India gold options strategy'],
  17: [['Learning With Ravinder'], 'Learning With Ravinder MCX gold option chain Part 1', 'Learning With Ravinder gold option strategy'],
  18: [['Vandana Bharti', 'Commodity Insights'], 'Vandana Bharti gold options', 'Commodity insights Vandana Bharti bullion options'],
  19: [['OptionStrat'], "OptionStrat The Setup Everyone's Missing", 'OptionStrat GLD ratio spread', 'OptionStrat gold options'],
  20: [['NavigationTrading', 'Navigation Trading'], 'NavigationTrading GLD calendar spread', 'NavigationTrading calendar spread strategy'],
  21: [['Option Alpha'], 'Option Alpha GLD iron condor', 'Option Alpha iron condor rules', 'Option Alpha gold options'],
  22: [['OptionsPlay'], 'OptionsPlay GLD put credit spread', 'OptionsPlay gold options strategy'],
  23: [['Schwab Network'], 'Schwab Network GLD options trade', 'Schwab network gold options strategy'],
  24: [['Fidelity Investments', 'Fidelity'], 'Fidelity GLD call spread options', 'Fidelity options trade management roll call to spread'],
  25: [['TheoTrade'], 'TheoTrade gold options', 'TheoTrade GLD options trade'],
  26: [['SpotGamma'], 'SpotGamma gold calls GLD', 'SpotGamma gold options'],
  27: [['Market Chameleon', 'MarketChameleon'], 'Market Chameleon GLD options', 'Market Chameleon options strategy'],
  28: [['Option Omega'], 'Option Omega GLD', 'Option Omega backtest strategy'],
  29: [['Saxo', 'Saxo Bank', 'Saxo Markets'], 'Saxo gold options', 'Saxo options strategy gold'],
  30: [['Prosper Trading Academy', 'Prosper Trading'], 'Prosper Trading Academy GLD debit spread', 'Prosper Trading Academy gold options'],
  31: [['projectfinance', 'projectoption', 'Chris Butler'], 'projectfinance iron condor strategy', 'projectoption short strangle study', 'projectfinance options strategy backtest'],
  32: [['Sky View Trading', 'SkyView Trading'], 'Sky View Trading iron condor strategy rules', 'Sky View Trading options strategy'],
  33: [['Options With Davis', 'Options with Davis'], 'Options With Davis mechanical strategy', 'Options with Davis iron condor'],
  34: [['Outlier Trading', 'esInvests', 'Outlier'], 'Outlier Trading options strategy', 'esInvests options strategy'],
  35: [['InTheMoney', 'In The Money'], 'InTheMoney iron condor', 'InTheMoney options strategy'],
  36: [['Options Industry Council', 'OptionsEducation', 'OIC'], 'Options Industry Council strategy', 'Options Industry Council iron condor'],
  37: [['Cboe', 'CBOE'], 'Cboe options strategy', 'Cboe options institute strategy'],
  38: [['Quantsapp'], 'Quantsapp option strategy', 'Quantsapp option selling strategy'],
  39: [['Definedge'], 'Definedge The Systematic Approach credit spread', 'Definedge systematic option selling'],
  40: [['Elearnmarkets', 'elearnmarkets'], 'Elearnmarkets option selling strategy', 'elearnmarkets options trading strategy'],
  41: [['Sensibull', 'Be Sensibull'], 'Sensibull strategy', 'Sensibull option selling strategy'],
  42: [['Zerodha Varsity', 'Zerodha'], 'A Simple Options Framework Zerodha Varsity', 'Zerodha Varsity straddle strategy'],
  43: [['Option Pit'], 'Option Pit trade setup', 'Option Pit options strategy'],
  44: [['Sheridan', 'Sheridan Options Mentoring', 'Sheridan Risk Management'], 'Sheridan options mentoring calendar', 'Dan Sheridan calendar spread'],
  45: [['Aeromir'], 'Aeromir broken wing butterfly', 'Aeromir 0DTE'],
  46: [['Options Trading IQ'], 'Options Trading IQ hedging strategy', 'Options Trading IQ iron condor'],
  47: [['Tradersfly', 'Sasha', 'Sasha Evdakov'], 'Tradersfly option selling strategy', 'Sasha Evdakov options strategy'],
  48: [['Barchart'], 'Barchart options strategy', 'Barchart options trading strategy'],
  49: [['SJ Options'], 'SJ Options broken wing butterfly', 'SJ Options calendar'],
  50: [['Karl Domm', 'Real P&L Trading', 'REAL P&L Trading'], 'Karl Domm hedged premium selling', 'Karl Domm options strategy'],
};

const ytdlp = (args) => run0(tool('yt-dlp'), args, { env: { ...process.env, PATH: toolPath() }, maxBuffer: 1 << 27, timeout: 180_000 });
const norm = s => String(s || '').toLowerCase().replace(/[^a-z0-9]/g, '');
const mineOf = (names, c) => names.some(n => norm(c) && (norm(c).includes(norm(n)) || norm(n).includes(norm(c))));

async function search(q) {
  const { stdout } = await ytdlp(['--ignore-config', '--no-warnings', '--flat-playlist', '-J', `ytsearch${N}:${q}`]);
  return JSON.parse(stdout).entries || [];
}

const out = {};
const rows = Object.entries(ROWS).filter(([r]) => +r >= R0 && +r <= R1);
let next = 0;
async function worker() {
  while (next < rows.length) {
    const [row, [names, ...qs]] = rows[next++];
    const hits = {};
    for (const q of qs) {
      try {
        for (const e of await search(q)) {
          const c = e.channel || e.uploader || '';
          const h = hits[e.id] || (hits[e.id] = { id: e.id, title: e.title, channel: c, channel_id: e.channel_id,
            min: Math.round((e.duration || 0) / 60), views: e.view_count || 0, queries: [] });
          h.queries.push(q);
        }
      } catch (err) { console.log(`row ${row} "${q}": FAILED ${String(err.message).slice(0, 120)}`); }
    }
    const all = Object.values(hits);
    out[row] = { channel: names[0], mine: all.filter(h => mineOf(names, h.channel)), others: all.length };
  }
}
await Promise.all([worker(), worker(), worker(), worker()]);
for (const row of Object.keys(out).sort((a, b) => a - b)) {
  const o = out[row];
  console.log(`\n#${row} ${o.channel}: ${o.mine.length} from the channel (${o.others} hits)`);
  for (const h of o.mine) console.log(`   ${h.id}  ${String(h.min).padStart(3)}m ${String(h.views).padStart(8)}v  ${h.channel.slice(0, 22).padEnd(22)} ${h.title}`);
}
mkdirSync(join(HERE, 'catalogue'), { recursive: true });
writeFileSync(join(HERE, 'catalogue', `find2_${R0}-${R1}.json`), JSON.stringify(out, null, 1));
