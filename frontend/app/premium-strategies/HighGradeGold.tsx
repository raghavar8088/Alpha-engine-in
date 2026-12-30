"use client";

// High Grade Gold Strategies (26 Dec 2026, the owner's ask; places 11 to 20 on 29 Dec, the twenties of the rounds 2,405, 2,550 and 3,450 on 30 Dec, that of 3,550 on 31 Dec): the tables the accounts were picked from, one a round. Their paper trading shows on the live board
// above this. Data: ./highGradeGoldData.ts. Paper only: nothing here can place an order.
import GlassPanel from "../../components/GlassPanel";
import { istTime } from "./format";
import { HGG_GOLD, HGG_ROUNDS, hggStart, type HggRow } from "./highGradeGoldData";

const tone = (x: number) => (x === 0 ? "" : x > 0 ? "up" : "dn");
const pc = (x: number) => `${x > 0 ? "+" : x < 0 ? "−" : ""}${Math.abs(x).toLocaleString("en-US", { minimumFractionDigits: 1, maximumFractionDigits: 1 })}%`;
/** What Rs 10,00,000 became, less the Rs 10,00,000. */
const rs = (x: number) => `${x < 0 ? "−" : "+"}₹${Math.round(Math.abs(x) * 10_000).toLocaleString("en-IN")}`;
const lost = (rows: HggRow[]) => rows.filter((r) => r[4] < 0).length;
const mean = (rows: HggRow[]) => rows.reduce((n, r) => n + r[4], 0) / rows.length;
const COUNT = HGG_ROUNDS.reduce((n, r) => n + r.rows.length, 0);
const listed = (x: string[]) => (x.length < 2 ? x.join("") : `${x.slice(0, -1).join(", ")} and ${x[x.length - 1]}`);
/** "HGG-01 to HGG-10 from 28 Dec, 04:30 IST" for every start among these accounts. */
const starts = (rows: HggRow[]) => listed([...new Set(rows.map((r) => hggStart(r[0])))].map((s) => {
  const ids = rows.filter((r) => hggStart(r[0]) === s).map((r) => r[0]);
  return `${ids[0]} to ${ids[ids.length - 1]} from ${istTime(Date.parse(s) / 1000)} IST`;
}));

/** One round's accounts and, below them, what holding gold made. */
function Table({ rows }: { rows: HggRow[] }) {
  return (
    <div className="hgg-scroll">
      <table className="hgg-tbl">
        <thead>
          <tr>
            <th scope="col">#</th>
            <th scope="col" className="l">Strategy</th>
            <th scope="col">Two years it was picked on<span className="hgg-sub">26 Dec 2024 – 24 Dec 2026</span></th>
            <th scope="col">2024, not seen before</th>
            <th scope="col">Worst fall in 2024</th>
            <th scope="col">Trades won in 2024</th>
            <th scope="col" className="l">Inside the account</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(([id, lead, inside, two, y24, fall, won, n], i) => (
            <tr key={id}>
              <td>{i + 1}</td>
              <th scope="row" className="l">{lead}<span className="hgg-sub">{id}</span></th>
              <td className={tone(two)} data-sort={two}><b>{pc(two)}</b><span className="hgg-sub">{rs(two)}</span></td>
              <td className={tone(y24)} data-sort={y24}><b>{pc(y24)}</b><span className="hgg-sub">{rs(y24)}</span></td>
              <td className="dn" data-sort={fall}>{pc(fall)}</td>
              <td data-sort={won / n}>{`${won} of ${n} (${Math.round((100 * won) / n)}%)`}</td>
              <td className="l w">{inside}</td>
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr>
            <td />
            <th scope="row" className="l">Holding gold</th>
            <td className="up">{pc(HGG_GOLD[0])}<span className="hgg-sub">{rs(HGG_GOLD[0])}</span></td>
            <td className="up">{pc(HGG_GOLD[1])}<span className="hgg-sub">{rs(HGG_GOLD[1])}</span></td>
            <td className="dn">{pc(-8.1)}</td>
            <td />
            <td />
          </tr>
        </tfoot>
      </table>
    </div>
  );
}

export default function HighGradeGold() {
  return (
    <div className="hgg" id="high-grade-gold-table">
      <GlassPanel title={`Backtest of the ${COUNT} strategies`} note="No leverage">
        <p className="hgg-p">
          Each strategy is one account of ₹10,00,000 that 10 to 17 versions of gold rules share. It holds one trade at a time, puts all its money in, and reinvests what it makes.
        </p>
        <ul className="hgg-notes">
          <li><b>Not proven.</b> {`The search tried about ${listed(HGG_ROUNDS.map((r) => `${r.crore} crore versions up to round ${r.round}`))}, all on the same two years, so those returns are fitted to the past. On 2024, which it had not seen, ${listed(HGG_ROUNDS.map((r) => `${lost(r.rows)} of the ${r.rows.length} of round ${r.round} lost money (${pc(mean(r.rows))} on average)`))}, while gold itself made ${pc(HGG_GOLD[1])}.`}</li>
          <li>The backtest uses spot gold prices. The paper accounts trade gold on Delta Exchange (XAUTUSD) and also pay or receive its funding.</li>
          <li>The later rounds are changed versions of the earlier ones, so the accounts often win and lose together. HGG-41, HGG-42 and HGG-55 are the very same accounts as HGG-21, HGG-22 and HGG-35; HGG-82, HGG-91 and HGG-97 are the very same as HGG-62, HGG-71 and HGG-77.</li>
          <li>Paper only: these accounts place no real orders.</li>
        </ul>
        {HGG_ROUNDS.map(({ round, rows }) => (
          <section key={round}>
            <h4 className="hgg-h">{`Round ${round}: ${rows[0][0]} to ${rows[rows.length - 1][0]}`}</h4>
            <p className="hgg-p">{`On paper: ${starts(rows)}.`}</p>
            <Table rows={rows} />
          </section>
        ))}
      </GlassPanel>
      <style jsx global>{`
        .hgg-p { font-size: 13px; line-height: 1.6; color: var(--text-muted); margin: 0; padding: 12px 20px 8px; }
        .hgg-notes { margin: 0; padding: 0 20px 6px 36px; font-size: 12px; line-height: 1.55; color: var(--text-muted); }
        .hgg-notes b { color: var(--text); }
        .hgg-h { margin: 0; padding: 14px 20px 0; font-size: 13px; font-weight: 700; color: var(--text); }
        .hgg-h + .hgg-p { padding-top: 2px; }
        .hgg-scroll { overflow-x: auto; }
        .hgg-tbl { width: 100%; border-collapse: collapse; font-size: 12px; font-variant-numeric: tabular-nums; }
        .hgg-tbl th, .hgg-tbl td { text-align: right; padding: 5px 8px; border-bottom: 1px solid var(--panel-border); white-space: nowrap; font-weight: 400; }
        .hgg-tbl th:first-child, .hgg-tbl td:first-child { padding-left: 20px; }
        .hgg-tbl tbody th, .hgg-tbl tfoot th { font-weight: 700; }
        .hgg-tbl .l { text-align: left; }
        .hgg-tbl td.w { white-space: normal; min-width: 300px; color: var(--text-muted); font-size: 11.5px; }
        .hgg-tbl thead th { font-size: 11px; color: var(--text-muted); font-weight: 700; vertical-align: bottom; }
        .hgg-tbl .hgg-sub { display: block; font-size: 10.5px; font-weight: 400; color: var(--text-muted); }
        .hgg-tbl td.up { color: var(--gain); }
        .hgg-tbl td.dn { color: var(--loss); }
      `}</style>
    </div>
  );
}
