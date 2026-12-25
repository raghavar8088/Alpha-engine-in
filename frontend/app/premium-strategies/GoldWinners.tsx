"use client";

// Gold Winners (25 Dec 2026, the owner, on three tables of the gold futures study: "create sub tab mention it as the Gold Winners, add these
// strategies for the paper trading"): the versions that won every backtest trade of the last six months, three months or month, ten each. Their
// 30 accounts at 10x show on the live board above this (goldWinnersIds.ts); here are the three tables, each beside the same window on Delta's
// own prices. None is proven. Data: ./goldWinnersData.ts. Paper only: nothing here can place an order.
import GlassPanel from "../../components/GlassPanel";
import { GF_NAME } from "./goldFuturesData";
import { GF10_START } from "./goldFuturesStart";
import { GOLD_WINNERS_SHARED, GOLD_WINNER_IDS } from "./goldWinnersIds";
import { GW_ONE, GW_SIX, GW_THREE, type GwCell, type GwRow } from "./goldWinnersData";
import { istTime } from "./format";

const tone = (x: number) => (x === 0 ? "" : x > 0 ? "up" : "dn");
/** "+1,881%", "−4%" */
const pc = (x: number) => `${x > 0 ? "+" : x < 0 ? "−" : ""}${Math.abs(x).toLocaleString("en-US")}%`;
const ALL = [...GW_SIX, ...GW_THREE, ...GW_ONE];
const share = (rows: GwRow[]) => Math.round((100 * rows.reduce((n, r) => n + r[6], 0)) / rows.reduce((n, r) => n + r[7], 0));
const LOST = ALL.filter((r) => r[8] === null || r[8] < 0).length;
const EMPTY = ALL.filter((r) => r[8] === null).length;
const STILL = ALL.filter((r) => r[5][1] > 0 && r[5][0] === r[5][1]).length;
const PAID = ALL.filter((r) => r[5][3] > 0).length;

/** One window of a strategy: trades won of trades closed and what the account made at 10x, bold when every trade won. */
function Win({ c }: { c: GwCell }) {
  const [won, closed, open, ret] = c;
  if (!closed && !open) return <td data-sort={0} className="gw-dim">no trades</td>;
  const text = closed ? `${won} of ${closed}${open ? " + 1 open" : ""}` : "1 open";
  const all = closed > 0 && won === closed;
  return <td data-sort={ret} className={tone(ret)}>{all ? <b>{text}</b> : text}{` (${pc(ret)})`}</td>;
}

function Table({ rows, delta }: { rows: GwRow[]; delta: string }) {
  return (
    <div className="gw-scroll">
      <table className="gw-tbl">
        <thead>
          <tr>
            <th scope="col">#</th>
            <th scope="col" className="l">Strategy</th>
            <th scope="col">Last month</th>
            <th scope="col">Last 3 months</th>
            <th scope="col">Last 6 months</th>
            <th scope="col" title="The deepest fall from a peak in the six months at 10x, open trades included">Worst fall, 6 months</th>
            <th scope="col" title="The same window on Delta Exchange's own gold prices (XAUTUSD) with its fees and funding, starting flat, as the paper account trades">{delta}</th>
            <th scope="col">Trades won, 2021 to June 2026</th>
            <th scope="col">10x over those years</th>
            <th scope="col" className="l">What changes</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(([id, one, three, six, fall, own, won, n, years, words], i) => (
            <tr key={id}>
              <td>{i + 1}</td>
              <td className="l" title={`Paper account ${id}-10X`}>{GF_NAME[id.slice(0, 4)]} <b>{id.slice(5)}</b>{GOLD_WINNERS_SHARED.has(`${id}-10X`) ? " *" : ""}</td>
              <Win c={one} />
              <Win c={three} />
              <Win c={six} />
              <td className="dn" data-sort={fall}>{pc(fall)}</td>
              <Win c={own} />
              <td data-sort={won / n}>{`${Math.round((100 * won) / n)}% of ${n}`}</td>
              <td className={years === null ? "dn" : tone(years)} data-sort={years ?? -100}>{years === null ? "wiped out" : pc(years)}</td>
              <td className="l w">{words}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function GoldWinners() {
  return (
    <div className="gw" id="gold-winners-tables">
      <GlassPanel title="Won every trade in the last 6 months" note="24 Jun – 23 Dec 2026">
        <p className="gw-p">
          {`These are versions of the YouTube gold futures strategies that won every trade in the backtest of the last six months, three months or month: ten each, ${GOLD_WINNER_IDS.size} in all. Each one has a paper account at 10x (Rs 10 lakh). ${GOLD_WINNER_IDS.size - GOLD_WINNERS_SHARED.size} are new; the ${GOLD_WINNERS_SHARED.size} marked * already had one and also stay in the Gold futures strategies tab. Gold's market is shut for Christmas, so the first session is ${istTime(Date.parse(GF10_START) / 1000)} IST.`}
        </p>
        <ul className="gw-notes">
          <li><b>Not proven.</b> {`Out of 5,010 versions tested, some win four to seven trades in a row by luck. From 2021 to June 2026 these ${ALL.length} won ${share(ALL)}% of their trades. At 10x, ${LOST} of them lost money over those years, and ${EMPTY} of those lost everything.`}</li>
          <li><b>10x can empty an account.</b> If gold moves about 9.5% against an open trade, all its money is gone and it stops trading. Three have no stop: 120-day trend V138, Dip and breakout V337 and Gold/silver ratio V212.</li>
          <li><b>On Delta.</b> {`The tables use spot gold prices with gold futures' costs. The paper accounts trade gold on Delta Exchange, where ${STILL} of the ${ALL.length} still won every trade of their window and ${PAID === ALL.length ? "all" : PAID} made money.`}</li>
          <li>Many of them take the same trades, so they win and lose together.</li>
          <li>In the rules, 0.75x means 0.75 times gold&apos;s average day range of the last 14 days. Clock times are New York&apos;s: 18:00 there is 04:30 IST in winter and 03:30 IST in summer.</li>
        </ul>
        <Table rows={GW_SIX} delta="6 months on Delta" />
      </GlassPanel>
      <GlassPanel title="Won every trade in the last 3 months" note="24 Sep – 23 Dec 2026">
        <Table rows={GW_THREE} delta="3 months on Delta" />
      </GlassPanel>
      <GlassPanel title="Won every trade in the last month" note="24 Nov – 23 Dec 2026">
        <Table rows={GW_ONE} delta="Month on Delta" />
      </GlassPanel>
      <style jsx global>{`
        .gw { display: grid; gap: 14px; grid-template-columns: minmax(0, 1fr); }
        .gw-p { font-size: 13px; line-height: 1.6; color: var(--text-muted); margin: 0 0 8px; }
        .gw-notes { margin: 0 0 12px; padding: 0 0 0 16px; font-size: 12px; line-height: 1.55; color: var(--text-muted); }
        .gw-notes b { color: var(--text); }
        .gw-scroll { overflow-x: auto; }
        .gw-tbl { width: 100%; border-collapse: collapse; font-size: 12px; font-variant-numeric: tabular-nums; margin: 4px 0 10px; }
        .gw-tbl th, .gw-tbl td { text-align: right; padding: 4px 7px; border-bottom: 1px solid var(--panel-border); white-space: nowrap; }
        .gw-tbl .l { text-align: left; }
        .gw-tbl td.w { white-space: normal; min-width: 340px; color: var(--text-muted); font-size: 11.5px; }
        .gw-tbl thead th { font-size: 11px; color: var(--text-muted); font-weight: 700; vertical-align: bottom; }
        .gw-tbl td.up { color: var(--gain); }
        .gw-tbl td.dn { color: var(--loss); }
        .gw-tbl td.gw-dim { color: var(--text-muted); }
      `}</style>
    </div>
  );
}
