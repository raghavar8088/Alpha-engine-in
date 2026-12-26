"use client";

// BTC Top Grades -> Backtest results (26 Dec 2026): what the ten accounts made before their paper trading, at normal size and at 10x: the two years
// they were picked on by month, their last month by day, and 2017-2024, which the search had not seen. Data: ./btgBacktest.ts (generated).
import { useState, type ReactNode } from "react";
import GlassPanel from "../../components/GlassPanel";
import { ScrollBox } from "../../components/TopScrollbar";
import { day, inr, MONTHS, rupees, tone } from "../premium-strategies/format";
import {
  BTG_10X, BTG_1X, BTG_DAYS, BTG_DAY_10X, BTG_DAY_1X, BTG_DAY_BTC, BTG_FIRST, BTG_MONTHS, BTG_MONTH_10X, BTG_MONTH_1X, BTG_MONTH_BTC, BTG_OLD_10X, BTG_OLD_1X,
  BTG_OLD_BTC, BTG_OLD_GONE,
} from "./btgBacktest";

const LAKH10 = 1_000_000;
const TEN = Array.from({ length: 10 }, (_, i) => i);
const mean = (xs: number[]) => xs.reduce((a, x) => a + x, 0) / xs.length;
/** "+1,084%", "−8.6%": signed, with thousands separators. */
const pc = (x: number, d = 1) => {
  const r = Number(x.toFixed(d));                 // the sign of what is shown: never "−0.0%"
  return `${r > 0 ? "+" : r < 0 ? "−" : ""}${Math.abs(r).toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d })}%`;
};
const long = (iso: string) => `${day(iso)} ${iso.slice(0, 4)}`;

function Pct({ x, d = 1, all, children }: { x: number; d?: number; all?: boolean; children?: ReactNode }) {
  return <td className={`${tone(x)}${all ? " btg-all" : ""}`} data-sort={x}>{pc(x, d)}{children}</td>;
}
const Heads = ({ first }: { first: string }) => <><th scope="col">{first}</th>{TEN.map((i) => <th key={i} scope="col">{`#${i + 1}`}</th>)}</>;

/** The two years the accounts were picked on, one row an account. */
function Accounts({ ten }: { ten: boolean }) {
  return (
    <GlassPanel title={`The ten accounts ${ten ? "at 10x" : "at normal size"} · last 2 years`} note="25 Dec 2024 – 24 Dec 2026 · BTCUSD on Delta · ₹10,00,000 each, after costs">
      <ScrollBox className="ps-scroll">
        <table className="ps-table">
          <thead>
            {ten ? (
              <tr><th>Account</th><th>Average month</th><th title="Every trade sized from ₹10 lakh, profits taken out">₹10 lakh became</th><th>Worst fall</th><th>Trades</th><th>Won</th>
                <th title="On average">In a trade</th><th title="How far bitcoin was from the price at which the exchange closes everything">Closest to a forced close</th></tr>
            ) : (
              <tr><th>Account</th><th>₹10 lakh became</th><th>Average month</th><th>Worst fall</th><th>Trades</th><th>Won</th><th title="On average">In a trade</th><th>Last 6 months</th><th>Last month</th></tr>
            )}
          </thead>
          <tbody>
            {ten ? (BTG_10X as [number, number, number, number, number, number, number, string][]).map(([avg, flat, fall, n, won, hold, near, at], i) => (
              <tr key={i}>
                <td className="ps-name" data-sort={i}>{`#${i + 1} at 10x`}</td>
                <Pct x={avg} d={0} />
                <td className="ps-strong" data-sort={flat}>{`₹${flat.toFixed(1)} crore`}</td>
                <Pct x={-fall} />
                <td>{n}</td>
                <td>{`${won.toFixed(0)}%`}</td>
                <td data-sort={hold}>{`${hold.toFixed(1)} days`}</td>
                <td data-sort={near}>{`${near}% away, ${long(at)}`}</td>
              </tr>
            )) : BTG_1X.map(([total, avg, fall, n, won, hold, half, last], i) => (
              <tr key={i}>
                <td className="ps-name" data-sort={i}>{`#${i + 1}`}</td>
                <td className="ps-strong" data-sort={total}>{`₹${((1 + total / 100) / 10).toFixed(1)} crore (${pc(total, 0)})`}</td>
                <Pct x={avg} />
                <Pct x={-fall} />
                <td>{n}</td>
                <td>{`${won.toFixed(0)}%`}</td>
                <td data-sort={hold}>{`${hold.toFixed(1)} days`}</td>
                <Pct x={half} d={0} />
                <Pct x={last} />
              </tr>
            ))}
          </tbody>
        </table>
      </ScrollBox>
      <p className="ps-foot">
        {ten ? "Profits taken out: every trade is sized from ₹10 lakh. With results put back in, two years at 10x give sums no market could take. A fall of 60% means that ₹10 lakh had shrunk to ₹4 lakh before it recovered."
          : "Results are put back in: the last trades of these accounts would be worth hundreds of crores, far more than this market could take at these prices."}
      </p>
    </GlassPanel>
  );
}

function Months({ ten }: { ten: boolean }) {
  const rows = ten ? BTG_MONTH_10X : BTG_MONTH_1X, d = ten ? 0 : 1;
  const avg = TEN.map((i) => mean(rows.map((r) => r[i])));
  return (
    <GlassPanel title={`Month by month ${ten ? "at 10x" : "at normal size"}`} note="25 Dec 2024 – 24 Dec 2026 · each month as a % of the money it began with">
      <ScrollBox className="ps-scroll">
        <table className="ps-table">
          <thead><tr><Heads first="Month from" /><th scope="col">All ten</th><th scope="col">Bitcoin</th></tr></thead>
          <tbody>
            {rows.map((r, j) => (
              <tr key={BTG_MONTHS[j]}>
                <td data-sort={BTG_MONTHS[j]}>{long(BTG_MONTHS[j])}</td>
                {r.map((x, i) => <Pct key={i} x={x} d={d} />)}
                <Pct x={mean(r)} d={d} all />
                <Pct x={BTG_MONTH_BTC[j]} />
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr><td>Average per month</td>{avg.map((x, i) => <Pct key={i} x={x} d={d} />)}<Pct x={mean(avg)} d={d} /><Pct x={mean(BTG_MONTH_BTC)} /></tr>
            <tr><td>Months in profit</td>{TEN.map((i) => <td key={i}>{`${rows.filter((r) => r[i] > 0).length} of 24`}</td>)}<td>{`${rows.filter((r) => mean(r) > 0).length} of 24`}</td><td>{`${BTG_MONTH_BTC.filter((x) => x > 0).length} of 24`}</td></tr>
          </tfoot>
        </table>
      </ScrollBox>
    </GlassPanel>
  );
}

/** The last month by day: ten accounts that begin it with Rs 10 lakh each; the money is theirs together. */
function Days({ ten }: { ten: boolean }) {
  const rows = ten ? BTG_DAY_10X : BTG_DAY_1X, d = ten ? 0 : 1;
  const money = TEN.map(() => LAKH10);
  const lines = rows.map((r, j) => {
    const before = money.reduce((a, x) => a + x, 0);
    r.forEach((x, i) => { money[i] *= 1 + x / 100; });
    const after = money.reduce((a, x) => a + x, 0);
    return { date: BTG_DAYS[j], r, all: (100 * (after - before)) / before, rs: after - before, btc: BTG_DAY_BTC[j] };
  });
  const end = money.map((x) => (100 * (x - LAKH10)) / LAKH10), sum = money.reduce((a, x) => a + x, 0);
  const btc = 100 * (BTG_DAY_BTC.reduce((a, x) => a * (1 + x / 100), 1) - 1);
  return (
    <GlassPanel title={`Day by day ${ten ? "at 10x" : "at normal size"} · 25 Nov – 24 Dec 2026`} note="India time · every account starts the month with ₹10,00,000">
      <ScrollBox className="ps-scroll">
        <table className="ps-table btg-wide">
          <thead><tr><Heads first="Day" /><th scope="col">Total</th><th scope="col">Total money</th><th scope="col">Bitcoin</th></tr></thead>
          <tbody>
            {lines.map((l) => (
              <tr key={l.date}>
                <td data-sort={l.date}>{day(l.date)}</td>
                {l.r.map((x, i) => <Pct key={i} x={x} d={d} />)}
                <Pct x={l.all} d={d} all />
                <td className={`${tone(l.rs)} btg-all`} data-sort={l.rs}>{inr(l.rs)}</td>
                <Pct x={l.btc} />
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr><td>Whole month</td>{end.map((x, i) => <Pct key={i} x={x} d={d} />)}<Pct x={(100 * (sum - 10 * LAKH10)) / (10 * LAKH10)} d={d} /><td className={tone(sum - 10 * LAKH10)}>{inr(sum - 10 * LAKH10)}</td><Pct x={btc} /></tr>
            <tr><td>Average per day</td>{TEN.map((i) => <Pct key={i} x={mean(rows.map((r) => r[i]))} d={d} />)}<Pct x={mean(lines.map((l) => l.all))} d={d} /><td className={tone(sum - 10 * LAKH10)}>{inr((sum - 10 * LAKH10) / rows.length)}</td><Pct x={mean(BTG_DAY_BTC)} /></tr>
          </tfoot>
        </table>
      </ScrollBox>
      <p className="ps-foot">{`Total: the ten accounts together. Their ₹1,00,00,000 became ${rupees(sum)}. Bitcoin fell from 3 to 5 December: most of the month was made then.`}</p>
    </GlassPanel>
  );
}

/** 2017-2024: each calendar month on its own, begun with Rs 10 lakh. */
function Unseen({ ten }: { ten: boolean }) {
  const rows = ten ? BTG_OLD_10X : BTG_OLD_1X, d = ten ? 0 : 1;
  const gone = (from: number, to: number) => BTG_OLD_GONE.filter(([m]) => m >= from && m < to).length;
  const years = Array.from({ length: 8 }, (_, y) => {
    const part = rows.slice(12 * y, 12 * y + 12);
    return { y: 2017 + y, avg: TEN.map((i) => mean(part.map((r) => r[i]))), up: part.filter((r) => mean(r) > 0).length, gone: gone(12 * y, 12 * y + 12),
      btc: mean(BTG_OLD_BTC.slice(12 * y, 12 * y + 12)) };
  });
  const all = TEN.map((i) => mean(rows.map((r) => r[i])));
  return (
    <GlassPanel title={`2017 – 2024 ${ten ? "at 10x" : "at normal size"}: years the search had not seen`} note="each month on its own, started with ₹10,00,000 · after costs">
      <p className="btg-p">
        <b>{"Here the ten do much worse. "}</b>
        {`The search only saw 25 December 2024 to 24 December 2026. The table gives the average month of each earlier year; "Months up" counts the months in which the ten together made money.`}
        {ten ? ` At 10x, ${BTG_OLD_GONE.length} of the 960 account months ended with everything lost.` : ""}
      </p>
      <ScrollBox className="ps-scroll">
        <table className="ps-table">
          <thead><tr><Heads first="Average month" /><th scope="col">All ten</th><th scope="col" title="Months in which the ten accounts together made money">Months up</th>{ten && <th scope="col" title="Accounts the exchange closed because their money was gone">Closed</th>}<th scope="col">Bitcoin</th></tr></thead>
          <tbody>
            {years.map((v) => (
              <tr key={v.y}>
                <td data-sort={v.y}>{v.y}</td>
                {v.avg.map((x, i) => <Pct key={i} x={x} d={d} />)}
                <Pct x={mean(v.avg)} d={d} all />
                <td data-sort={v.up}>{`${v.up} of 12`}</td>
                {ten && <td>{v.gone}</td>}
                <Pct x={v.btc} />
              </tr>
            ))}
          </tbody>
          <tfoot><tr><td>All 96 months</td>{all.map((x, i) => <Pct key={i} x={x} d={d} />)}<Pct x={mean(all)} d={d} /><td>{`${rows.filter((r) => mean(r) > 0).length} of 96`}</td>{ten && <td>{BTG_OLD_GONE.length}</td>}<Pct x={mean(BTG_OLD_BTC)} /></tr></tfoot>
        </table>
      </ScrollBox>
      <details className="btg-more">
        <summary>Show all 96 months</summary>
        <div className="btg-tall">
          <table className="ps-table">
            <thead><tr><Heads first="Month" /><th scope="col">All ten</th><th scope="col">Bitcoin</th></tr></thead>
            <tbody>
              {rows.map((r, j) => (
                <tr key={j}>
                  <td data-sort={j}>{`${MONTHS[j % 12]} ${2017 + Math.floor(j / 12)}`}</td>
                  {r.map((x, i) => <Pct key={i} x={x} d={d} />)}
                  <Pct x={mean(r)} d={d} all />
                  <Pct x={BTG_OLD_BTC[j]} />
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
      {!ten && (<>
        <p className="btg-p btg-more"><b>The first account without a break</b>, results put back in:</p>
        <ScrollBox className="ps-scroll">
          <table className="ps-table">
            <thead><tr><th scope="col">Years</th>{BTG_FIRST.map(([y]) => <th key={y} scope="col">{y}</th>)}</tr></thead>
            <tbody>
              <tr><td>Account #1</td>{BTG_FIRST.map(([y, x]) => <Pct key={y} x={x} d={0} />)}</tr>
              <tr><td>Bitcoin</td>{BTG_FIRST.map(([y, , x]) => <Pct key={y} x={x} d={0} />)}</tr>
            </tbody>
          </table>
        </ScrollBox>
      </>)}
      <p className="ps-foot">Prices: Delta from February 2024; before that Coinbase (to 2019) and Binance, with Delta&apos;s costs.</p>
    </GlassPanel>
  );
}

export default function Backtest() {
  const [ten, setTen] = useState(false);
  return (
    <>
      <div className="ps-chips" role="tablist" aria-label="Size">
        {[false, true].map((x) => (
          <button key={String(x)} type="button" role="tab" aria-selected={ten === x} className={`ps-chip${ten === x ? " on" : ""}`} onClick={() => setTen(x)}>{x ? "10x leverage" : "Normal, no leverage"}</button>
        ))}
      </div>
      <Accounts ten={ten} />
      <Unseen ten={ten} />
      <Months ten={ten} />
      <Days ten={ten} />
    </>
  );
}
