"use client";

// Twelve NIFTY option strategies from YouTube videos (24 Dec 2026, the owner, on their backtest table: "we need to add these strategies
// also for the paper trading in the Premium Strategies module"). Their paper accounts (source nifty_videos,
// premium-paper-service/nifty_videos.py) show on the live board above this; here are their rules and their backtest. Data:
// ./niftyVideosData.ts. Paper only: nothing here can place an order.
import GlassPanel from "../../components/GlassPanel";
import { istTime, rupees } from "./format";
import { NV_LIST, type NvRow } from "./niftyVideosData";
import { NV_START } from "./niftyVideosStart";

const tone = (x: number) => (Math.round(x) === 0 ? "" : x > 0 ? "up" : "dn");
const money = (x: number) => (Math.round(x) === 0 ? "₹0" : `${x > 0 ? "+" : "−"}${rupees(Math.abs(x))}`);
const KIND = ["Buys", "Sells, with a stop", "Sells, no stop", "Sells, hedged"];
const START_IST = istTime(Date.parse(NV_START) / 1000);

function Row({ r, n }: { r: NvRow; n: number }) {
  return (
    <tr>
      <td>{n}</td>
      <th scope="row" className="l">
        {r.id}
        <a className="nv-sub" href={`https://www.youtube.com/watch?v=${r.video}`} target="_blank" rel="noreferrer">{r.by}</a>
      </th>
      <td className="l">{KIND[r.sells]}</td>
      <td className={tone(r.half)} data-sort={r.half}><b>{money(r.half)}</b><span className="nv-sub">{`${r.won} of ${r.days} days won`}</span></td>
      <td className={tone(r.month)} data-sort={r.month}><b>{money(r.month)}</b></td>
      <td className={tone(r.two)} data-sort={r.two}><b>{money(r.two)}</b></td>
      <td className="dn" data-sort={-r.fall}>{money(-r.fall)}</td>
      <td className={tone(r.real)} data-sort={r.real}><b>{money(r.real)}</b><span className="nv-sub">{`${r.realWon} of ${r.realDays} days won`}</span></td>
      <td className="l nv-rule">{r.rule}</td>
    </tr>
  );
}

export default function NiftyVideos() {
  return (
    <div className="nv">
      <GlassPanel title="12 NIFTY option videos · backtest" note="NIFTY weekly options · one lot (65) · paper">
        <p className="nv-intro">
          {`Each one trades one lot of NIFTY options as its YouTube video teaches it, with nothing tuned. It buys at the ask and sells at the bid the app records every minute. Paper trading starts ${START_IST} IST with ₹10,00,000 in each account. NV-196-1, NV-196-2 and NV-196-3 enter on the first day after an expiry, so their first trade comes on 30 December.`}
        </p>
        <ul className="nv-notes">
          <li>Not proven. These are the best 12 of 75 strategies over the same six months this table shows, so expect less. Over the two years NV-237-1, NV-034-1 and NV-196-3 lost money.</li>
          <li>NV-196-1 and NV-196-2 sell a call and a put without a stop and hold them for days. Their worst week cost ₹53,345 and ₹47,365 on one lot.</li>
          <li>In the two years some exits had no quoted price and were estimated: 67 of 97 for NV-196-3, 41 of 103 for NV-196-2 and 18 of 103 for NV-196-1.</li>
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
      <style jsx global>{`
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
