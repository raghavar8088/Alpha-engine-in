"use client";

// The NIFTY option strategies from YouTube videos (24 Dec 2026, the owner, on the first table of their backtest: "we need to add these
// strategies also for the paper trading in the Premium Strategies module"; 25 Dec, on three more: 33 more rules, and accounts that trade ten
// lots). Their paper accounts (source nifty_videos, premium-paper-service/nifty_videos.py and nifty_videos_more.py) show on the live board above
// this; here are their rules and their backtest, one lot and ten. Data: ./niftyVideosData.ts. Paper only: nothing here can place an order.
import GlassPanel from "../../components/GlassPanel";
import { istTime, rupees } from "./format";
import { NV10_LIST, NV_LIST, type Nv10Row, type NvRow } from "./niftyVideosData";
import { NV_START } from "./niftyVideosStart";

const tone = (x: number) => (Math.round(x) === 0 ? "" : x > 0 ? "up" : "dn");
const money = (x: number) => (Math.round(x) === 0 ? "₹0" : `${x > 0 ? "+" : "−"}${rupees(Math.abs(x))}`);
const KIND = ["Buys", "Sells, with a stop", "Sells, no stop", "Sells, hedged"];
const START_IST = istTime(Date.parse(NV_START) / 1000);
const TEN_MONEY = 2_000_000;                                                                   // an account that trades ten lots
const LOST = NV_LIST.filter((r) => r.two < 0).length;
const ONE = NV_LIST.filter((r) => r.lots.includes(1)).length;
const TEN_ONLY = NV_LIST.filter((r) => !r.lots.includes(1)).map((r) => r.id);
/** "+31.6%" of an account that trades ten lots */
const share = (x: number) => { const p = (100 * x) / TEN_MONEY; return `${p >= 0.05 ? "+" : p <= -0.05 ? "−" : ""}${Math.abs(p).toFixed(1)}%`; };

function Row({ r, n }: { r: NvRow; n: number }) {
  return (
    <tr>
      <td>{n}</td>
      <th scope="row" className="l">
        {r.id}
        <a className="nv-sub" href={`https://www.youtube.com/watch?v=${r.video}`} target="_blank" rel="noreferrer">{r.by}</a>
      </th>
      <td className="l">{KIND[r.sells]}<span className="nv-sub">{r.lots.length === 2 ? "1 lot and 10 lots" : r.lots[0] === 1 ? "1 lot" : "10 lots only"}</span></td>
      <td className={tone(r.half)} data-sort={r.half}><b>{money(r.half)}</b><span className="nv-sub">{`${r.won} of ${r.days} days won`}</span></td>
      <td className={tone(r.month)} data-sort={r.month}><b>{money(r.month)}</b></td>
      <td className={tone(r.two)} data-sort={r.two}><b>{money(r.two)}</b></td>
      <td className="dn" data-sort={-r.fall}>{money(-r.fall)}</td>
      <td className={tone(r.real)} data-sort={r.real}><b>{money(r.real)}</b><span className="nv-sub">{`${r.realWon} of ${r.realDays} days won`}</span></td>
      <td className="l nv-rule">{r.rule}</td>
    </tr>
  );
}

/** One account that trades ten lots: percentages of its Rs 20 lakh, the rupees under them. */
function TenRow({ r, n }: { r: Nv10Row; n: number }) {
  const cell = (x: number, cls = tone(x)) => <td className={cls} data-sort={x}><b>{share(x)}</b><span className="nv-sub">{money(x)}</span></td>;
  return (
    <tr>
      <td>{n}</td>
      <th scope="row" className="l">{r.id}</th>
      {cell(r.month)}
      {cell(-r.monthFall, r.monthFall ? "dn" : "")}
      <td data-sort={r.of ? r.won / r.of : -1}>{r.of ? `${r.won} of ${r.of}${r.unit ? ` ${r.unit}` : ""}` : "no trades"}</td>
      {cell(r.half)}
      {cell(r.two)}
      {cell(-r.fall, "dn")}
    </tr>
  );
}

export default function NiftyVideos() {
  return (
    <div className="nv">
      <GlassPanel title={`${NV_LIST.length} NIFTY option videos · backtest with one lot`} note="NIFTY weekly options · one lot (65) · paper">
        <p className="nv-intro">
          {`Each one trades NIFTY options as its YouTube video teaches it, with nothing tuned. It buys at the ask and sells at the bid the app records every minute. ${ONE} of them have an account that trades one lot (₹10,00,000), and ${NV10_LIST.length} have one that trades ten lots (₹20,00,000, its name ends in -10X). Paper trading starts ${START_IST} IST. NV-196-1, NV-196-2, NV-196-3 and NV-001-1 enter on the first day after an expiry, so their first trade comes on 30 December.`}
        </p>
        <ul className="nv-notes">
          <li>{`Not proven. They were picked because these months went well, so expect less. Over the two years ${LOST} of the ${NV_LIST.length} lost money with one lot.`}</li>
          <li>NV-196-1 and NV-196-2 sell a call and a put without a stop and hold them for days. Their worst week cost ₹53,345 and ₹47,365 on one lot.</li>
          <li>In the two years some exits had no quoted price and were estimated: 67 of 97 for NV-196-3, 41 of 103 for NV-196-2 and 18 of 103 for NV-196-1.</li>
          <li>NV-173-1 only roughly follows its backtest: that used each option&apos;s full one-minute candles, and the app records one price a minute. On our quotes 32 of its 51 trades were the same.</li>
          <li>NV-237-1 and NV-293-1 are close to DKN-01 and DDN-01, which already trade on this page.</li>
          <li>On the board above every leg is a trade of its own: a sold call and put count as 2, with their hedge as 4.</li>
          <li>Paper only: these accounts place no real orders.</li>
        </ul>
        <div className="nv-scroll">
          <table className="nv-tbl">
            <thead>
              <tr>
                <th scope="col">Rank</th>
                <th scope="col" className="l">Strategy</th>
                <th scope="col" className="l">Buys or sells</th>
                <th scope="col">Backtest 6 months, 18 Jun – 17 Dec 2026</th>
                <th scope="col">Backtest last month, 18 Nov – 17 Dec</th>
                <th scope="col">Backtest 2 years, 23 Dec 2024 – 17 Dec 2026</th>
                <th scope="col">Worst fall in the 2 years</th>
                <th scope="col">Our recorded quotes, 5 Oct – 23 Dec</th>
                <th scope="col" className="l">Rules</th>
              </tr>
            </thead>
            <tbody>{NV_LIST.map((r, i) => <Row key={r.id} r={r} n={i + 1} />)}</tbody>
          </table>
        </div>
        <p className="nv-cap">Ranked by the six months. One lot of 65, after Angel One&apos;s charges. The backtest uses real one-minute NIFTY option prices and an estimated bid/ask gap; our recorded quotes are the real bid and ask. A trade counts on the day it closed.</p>
      </GlassPanel>
      <GlassPanel title={`${NV10_LIST.length} accounts with ten lots · backtest`} note="ten lots (650) an order · ₹20,00,000 each · nothing reinvested">
        <ul className="nv-notes">
          <li>{`A good month says little about the next one. In this study a month's 20 best strategies made money in the following month only half of the time (216 of 432). Over the two years ${NV10_LIST.filter((r) => r.two < 0).length} of these ${NV10_LIST.length} lost money.`}</li>
          <li>The broker&apos;s ₹20 an order is the same for one lot and for ten, so a small loss with one lot can be a small gain with ten.</li>
          <li>A sold call and put of ten lots each may need more margin at a broker than the ₹20,00,000 of the account. The paper account does not check it.</li>
          <li>{`${TEN_ONLY.slice(0, -1).join(", ")} and ${TEN_ONLY[TEN_ONLY.length - 1]} have no one-lot account.`}</li>
        </ul>
        <div className="nv-scroll">
          <table className="nv-tbl nv-ten">
            <thead>
              <tr>
                <th scope="col">Rank</th>
                <th scope="col" className="l">Account</th>
                <th scope="col">Last month, 18 Nov – 17 Dec 2026</th>
                <th scope="col">Worst fall in that month</th>
                <th scope="col">Trades won in that month</th>
                <th scope="col">6 months, 18 Jun – 17 Dec 2026</th>
                <th scope="col">2 years, 23 Dec 2024 – 17 Dec 2026</th>
                <th scope="col">Worst fall in the 2 years</th>
              </tr>
            </thead>
            <tbody>{NV10_LIST.map((r, i) => <TenRow key={r.id} r={r} n={i + 1} />)}</tbody>
          </table>
        </div>
        <p className="nv-cap">Ranked by the last month. Percentages of ₹20,00,000, after Angel One&apos;s charges and an estimated bid/ask gap. The worst falls count open trades too. Their rules are in the table above.</p>
      </GlassPanel>
      <style jsx global>{`
        .nv { display: grid; gap: 14px; grid-template-columns: minmax(0, 1fr); }
        .nv-tbl.nv-ten { min-width: 860px; }
        .nv-intro { font-size: 13px; line-height: 1.6; color: var(--text-muted); margin: 0 0 8px; }
        .nv-notes { margin: 0 0 12px; padding: 0; list-style-position: inside; font-size: 12px; line-height: 1.55; color: var(--text-muted); }
        .nv-scroll { overflow-x: auto; }
        .nv-tbl { width: 100%; min-width: 1120px; border-collapse: collapse; font-size: 12px; font-variant-numeric: tabular-nums; margin: 4px 0 10px; }
        .nv-tbl th, .nv-tbl td { text-align: right; padding: 5px 6px; border-bottom: 1px solid var(--panel-border); white-space: nowrap; vertical-align: top; }
        .nv-tbl .l { text-align: left; }
        .nv-tbl td.nv-rule { white-space: normal; min-width: 320px; line-height: 1.45; }
        .nv-tbl thead th { font-size: 11px; color: var(--text-muted); font-weight: 700; vertical-align: bottom; white-space: normal; max-width: 120px; }
        .nv-tbl tbody th { font-weight: 600; }
        .nv-tbl .nv-sub { display: block; font-size: 10.5px; font-weight: 400; color: var(--text-muted); }
        .nv-tbl a.nv-sub { text-decoration: underline; }
        .nv-tbl td.up { color: var(--gain); }
        .nv-tbl td.dn { color: var(--loss); }
        .nv-cap { font-size: 11.5px; line-height: 1.5; color: var(--text-muted); margin: 0; }
        @media (max-width: 640px) {
          .nv .panel-head { flex-wrap: wrap; row-gap: 2px; }
          .nv .panel-note { white-space: normal; }
        }
      `}</style>
    </div>
  );
}
