"use client";

// High Grade Gold Strategies (26 Dec 2026, the owner's ask; places 11 to 20 on 29 Dec): the table the twenty accounts were picked from. Their paper trading shows on the live board
// above this. Data: ./highGradeGoldData.ts. Paper only: nothing here can place an order.
import GlassPanel from "../../components/GlassPanel";
import { istTime } from "./format";
import { HGG_GOLD, HGG_MORE_START, HGG_ROWS, HGG_START } from "./highGradeGoldData";

const tone = (x: number) => (x === 0 ? "" : x > 0 ? "up" : "dn");
const pc = (x: number) => `${x > 0 ? "+" : x < 0 ? "−" : ""}${Math.abs(x).toLocaleString("en-US", { minimumFractionDigits: 1, maximumFractionDigits: 1 })}%`;
/** What Rs 10,00,000 became, less the Rs 10,00,000. */
const rs = (x: number) => `${x < 0 ? "−" : "+"}₹${Math.round(Math.abs(x) * 10_000).toLocaleString("en-IN")}`;
const LOST = HGG_ROWS.filter((r) => r[4] < 0).length;
const MEAN = HGG_ROWS.reduce((n, r) => n + r[4], 0) / HGG_ROWS.length;

export default function HighGradeGold() {
  return (
    <div className="hgg" id="high-grade-gold-table">
      <GlassPanel title="Backtest of the twenty strategies" note="No leverage">
        <p className="hgg-p">
          {`Each strategy is one account of ₹10,00,000 that 10 to 16 versions of gold rules share. It holds one trade at a time, puts all its money in, and reinvests what it makes. HGG-01 to HGG-10 trade on paper since ${istTime(Date.parse(HGG_START) / 1000)} IST, HGG-11 to HGG-20 from ${istTime(Date.parse(HGG_MORE_START) / 1000)} IST.`}
        </p>
        <ul className="hgg-notes">
          <li><b>Not proven.</b> {`The search tried about 1.5 crore versions on the same two years, so those returns are fitted to the past. On 2024, which it had not seen, ${LOST} of the ${HGG_ROWS.length} lost money. The average was ${pc(MEAN)}, while gold itself made ${pc(HGG_GOLD[1])}.`}</li>
          <li>The backtest uses spot gold prices. The paper accounts trade gold on Delta Exchange (XAUTUSD) and also pay or receive its funding.</li>
          <li>The twenty share many kinds of rules, so they often win and lose together.</li>
          <li>Paper only: these accounts place no real orders.</li>
        </ul>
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
              {HGG_ROWS.map(([id, lead, inside, two, y24, fall, won, n], i) => (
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
      </GlassPanel>
      <style jsx global>{`
        .hgg-p { font-size: 13px; line-height: 1.6; color: var(--text-muted); margin: 0 0 8px; }
        .hgg-notes { margin: 0 0 12px; padding: 0 0 0 16px; font-size: 12px; line-height: 1.55; color: var(--text-muted); }
        .hgg-notes b { color: var(--text); }
        .hgg-scroll { overflow-x: auto; }
        .hgg-tbl { width: 100%; border-collapse: collapse; font-size: 12px; font-variant-numeric: tabular-nums; }
        .hgg-tbl th, .hgg-tbl td { text-align: right; padding: 5px 8px; border-bottom: 1px solid var(--panel-border); white-space: nowrap; font-weight: 400; }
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
