"use client";

// The six Bitcoin option-buying versions (24 Dec 2026, the owner, on their backtest table: "add these strategies to the paper trading in the
// Premium Strategies module"). Their paper accounts (source btc_option_versions, premium-paper-service/btc_opt_versions.py) show on the
// live board above this; here are the same trades worked out for Rs 50,000 at 10x (./btcOpt10x.ts), their rules and their backtest
// (./btcOptBest6Data.ts). Since 25 Dec each has a second account of that size (ids ending in -10X), and the two years month by month, as
// the owner sent them, close the panel (./btcOptBest6Months.ts). Paper only: nothing here can place an order.
import { useEffect, useMemo, useRef, useState } from "react";
import GlassPanel from "../../components/GlassPanel";
import { tenX, type BovTrade, type TenX } from "./btcOpt10x";
import { BOV_LIST, BOV_TRIED, type BovRow, type Period } from "./btcOptBest6Data";
import { BOV_END, BOV_IDS, BOV_MONTHS } from "./btcOptBest6Months";
import { BOV10_START, BOV_START } from "./btcOptBest6Start";
import { loadTrades } from "./dailyStrip";
import { istTime, rupees } from "./format";
import type { Account, Summary } from "./PaperDesk";

const tone = (x: number) => (Math.round(x) === 0 ? "" : x > 0 ? "up" : "dn");
const money = (x: number) => (Math.round(x) === 0 ? "₹0" : `${x > 0 ? "+" : "−"}${rupees(Math.abs(x))}`);
const pc = (x: number, d = 1) => `${x > 0 ? "+" : x < 0 ? "−" : ""}${Math.abs(x).toFixed(d)}%`;
const START_IST = istTime(Date.parse(BOV_START) / 1000);
const START10_IST = istTime(Date.parse(BOV10_START) / 1000);

/** Profit, then its % of the account and the trades behind it. */
function Test({ p }: { p: Period }) {
  return (
    <td className={tone(p.pnl)} data-sort={p.pnl}>
      <b>{money(p.pnl)}</b>
      <span className="bo-sub">{p.n ? `${pc(p.pnl / 500, 0)} · ${p.won} of ${p.n} won` : "no trade"}</span>
    </td>
  );
}

function Live({ a, x }: { a: Account | undefined; x: TenX | undefined }) {
  const pnl = a ? a.equity - a.capital : 0;
  return (
    <>
      <td className={tone(pnl)} data-sort={pnl}>
        <b>{a ? money(pnl) : "—"}</b>
        <span className="bo-sub">{a ? `${a.closed} closed${a.open ? `, ${a.open} open` : ""}` : "not started"}</span>
      </td>
      <td className={x ? tone(x.pnl) : ""} data-sort={x?.pnl ?? 0}>
        <b>{x ? money(x.pnl) : "—"}</b>
        <span className="bo-sub">{x ? `now ${rupees(x.balance)}${x.missed ? ` · ${x.missed} not affordable` : ""}` : " "}</span>
      </td>
    </>
  );
}

function Row({ r, n, a, x }: { r: BovRow; n: number; a: Account | undefined; x: TenX | undefined }) {
  // one header row: the site's table sorter reads the first one only
  return (
    <tr>
      <td>{n}</td>
      <th scope="row" className="l">{r.id}<span className="bo-sub">{r.name}</span></th>
      <Live a={a} x={x} />
      <Test p={r.half} />
      <Test p={r.month} />
      <td className="dn" data-sort={-r.half.fall}>{money(-r.half.fall)}</td>
      <td className={tone(r.two.pct)} data-sort={r.two.pct}>{pc(r.two.pct)}<span className="bo-sub">{`${pc(r.two.y1, 0)}, then ${pc(r.two.y2, 0)}`}</span></td>
      <td className={tone(r.real.pnl)} data-sort={r.real.pnl}>{money(r.real.pnl)}<span className="bo-sub">{r.real.n ? `${r.real.won} of ${r.real.n} won${r.real.open ? `, ${r.real.open} open` : ""}` : "no trade"}</span></td>
      <td className="l bo-rule">{r.rule}{r.src && <>{" "}<a href={r.src.url} target="_blank" rel="noreferrer">{r.src.at}</a></>}</td>
    </tr>
  );
}

/** The table of a list of these strategies, with each one's paper account (of `source`) as it stands now: these six, and the twelve
 *  more of ./BtcOptMore.tsx. */
export function BtcOptTable({ list, source, summary }: { list: BovRow[]; source: string; summary: Summary | null }) {
  const accts = useMemo(() => new Map((summary?.accounts ?? []).filter((a) => a.source === source).map((a) => [a.id, a])), [summary, source]);
  const [lev, setLev] = useState<Record<string, TenX>>({});
  // the accounts are written again every two minutes: read the trades again when one of them has a new trade or a new price
  const stamp = list.map((r) => { const a = accts.get(r.id); return a ? `${a.closed}/${a.open}/${a.equity}` : ""; }).join("|");
  // An answer still on its way when the accounts change is kept, not dropped: these reads queue behind the whole page's, and on
  // a slow line that can take longer than the two minutes between changes.
  const here = useRef(true);
  useEffect(() => {
    here.current = true;
    return () => { here.current = false; };
  }, []);
  useEffect(() => {
    list.forEach((r) => {
      const a = accts.get(r.id);
      if (!a) return;
      loadTrades(r.id, a.updated_at ?? "")
        .then((t) => { if (here.current) setLev((m) => ({ ...m, [r.id]: tenX(t as BovTrade[]) })); })
        .catch(() => undefined);                                   // the next read tries again; the cell keeps its last figure
    });
    // accts changes with every poll; stamp says when a figure behind these cells did
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [stamp]);
  return (
    <>
      <div className="bo-scroll">
        <table className="bo-tbl">
          <thead>
            <tr>
              <th scope="col">#</th>
              <th scope="col" className="l">Strategy</th>
              <th scope="col">Paper now, ₹10,00,000 account</th>
              <th scope="col">Paper now, ₹50,000 at 10x</th>
              <th scope="col">Backtest 6 months, 22 Jun – 21 Dec, ₹50,000 at 10x</th>
              <th scope="col">Backtest last month, 22 Nov – 21 Dec, ₹50,000 at 10x</th>
              <th scope="col">Worst fall in the 6 months</th>
              <th scope="col">Backtest 2 years, 1% a trade</th>
              <th scope="col">Real quotes, 10 – 23 Dec, ₹10,00,000</th>
              <th scope="col" className="l">Rules</th>
            </tr>
          </thead>
          <tbody>{list.map((r, i) => <Row key={r.id} r={r} n={i + 1} a={accts.get(r.id)} x={lev[r.id]} />)}</tbody>
        </table>
      </div>
      <p className="bo-cap">Ranked by the six months. Backtest: Delta&apos;s one-minute BTC option prices, 19 Dec 2024 – 21 Dec 2026, after fees and an estimated bid/ask gap, nothing reinvested. Open trades count at their latest price.</p>
      <style jsx global>{`
        .bo-intro { font-size: 13px; line-height: 1.6; color: var(--text-muted); margin: 0 0 8px; }
        .bo-notes { margin: 0 0 12px; padding: 0; list-style-position: inside; font-size: 12px; line-height: 1.55; color: var(--text-muted); }
        .bo-scroll { overflow-x: auto; }
        .bo-tbl { width: 100%; min-width: 1120px; border-collapse: collapse; font-size: 12px; font-variant-numeric: tabular-nums; margin: 4px 0 10px; }
        .bo-tbl th, .bo-tbl td { text-align: right; padding: 5px 6px; border-bottom: 1px solid var(--panel-border); white-space: nowrap; vertical-align: top; }
        .bo-tbl .l { text-align: left; }
        .bo-tbl td.bo-rule { white-space: normal; min-width: 280px; line-height: 1.45; }
        .bo-tbl thead th { font-size: 11px; color: var(--text-muted); font-weight: 700; vertical-align: bottom; white-space: normal; max-width: 120px; }
        .bo-tbl tbody th { font-weight: 600; }
        .bo-tbl .bo-sub { display: block; font-size: 10.5px; font-weight: 400; color: var(--text-muted); }
        .bo-tbl td.up { color: var(--gain); }
        .bo-tbl td.dn { color: var(--loss); }
        .bo-cap { font-size: 11.5px; line-height: 1.5; color: var(--text-muted); margin: 0; }
        .bo-h { font-size: 13.5px; font-weight: 700; margin: 18px 0 6px; }
        .bo-tbl.bo-months { min-width: 760px; }
        .bo-tbl tfoot th, .bo-tbl tfoot td { font-weight: 700; border-top: 1px solid var(--panel-border); }
        @media (max-width: 640px) {
          .bo .panel-head { flex-wrap: wrap; row-gap: 2px; }
          .bo .panel-note { white-space: normal; }
        }
      `}</style>
    </>
  );
}

const sum = (v: number[]) => v.reduce((a, b) => a + b, 0);

/** A month's profit as a share of the money behind it. */
function Share({ x, on }: { x: number; on: number }) {
  return <td className={tone(x)} data-sort={x}><b>{pc((100 * x) / on)}</b><span className="bo-sub">{money(x)}</span></td>;
}

/** The two years month by month, Rs 50,000 each at 10x. */
function Months() {
  const all = BOV_IDS.map((_, i) => sum(BOV_MONTHS.map((r) => r.v[i])));
  return (
    <>
      <h3 className="bo-h">Two years, month by month: ₹50,000 each at 10x</h3>
      <ul className="bo-notes">
        <li>{`Every trade counts at full size, whatever was left in the account. With only ₹50,000 each and nothing added, S306-V058 and S303-V493 would have lost all of it (they end at ${rupees(BOV_END[0])} and ${rupees(BOV_END[2])}).`}</li>
        <li>The profit comes from few days: without the 10 best of 731 buying days, the six together lost ₹10,675.</li>
      </ul>
      <div className="bo-scroll">
        <table className="bo-tbl bo-months">
          <thead>
            <tr>
              <th scope="col" className="l">Month</th>
              {BOV_IDS.map((id) => <th key={id} scope="col">{id}</th>)}
              <th scope="col">All six, of ₹3,00,000</th>
            </tr>
          </thead>
          <tbody>
            {BOV_MONTHS.map((r, i) => (
              <tr key={r.m}>
                <th scope="row" className="l" data-sort={i}>{r.m}</th>
                {r.v.map((x, j) => <Share key={BOV_IDS[j]} x={x} on={50_000} />)}
                <Share x={sum(r.v)} on={300_000} />
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr>
              <th scope="row" className="l">Two years</th>
              {all.map((x, j) => <Share key={BOV_IDS[j]} x={x} on={50_000} />)}
              <Share x={sum(all)} on={300_000} />
            </tr>
            <tr>
              <th scope="row" className="l">Months with a profit</th>
              {BOV_IDS.map((id, j) => <td key={id}>{`${BOV_MONTHS.filter((r) => r.v[j] > 0).length} of ${BOV_MONTHS.length}`}</td>)}
              <td>{`${BOV_MONTHS.filter((r) => sum(r.v) > 0).length} of ${BOV_MONTHS.length}`}</td>
            </tr>
          </tfoot>
        </table>
      </div>
      <p className="bo-cap">Delta&apos;s one-minute BTC option prices, 20 Dec 2024 – 21 Dec 2026, after fees and an estimated bid/ask gap. A trade counts in the month it was sold.</p>
    </>
  );
}

export default function BtcOptBest6({ summary }: { summary: Summary | null }) {
  return (
    <div className="bo">
      <GlassPanel title="Best 6 Bitcoin option buyers" note="Delta BTC options · buying only · paper">
        <p className="bo-intro">
          {`Each one watches Bitcoin's price on Delta. A signal up buys a call, a signal down buys a put, one trade at a time, at the real ask; it sells at the real bid. Paper trading from ${START_IST} IST.`}
        </p>
        <p className="bo-intro">
          {`Each has two accounts on the board above. The first starts with ₹10,00,000 and puts 1% of it in a trade; the ₹50,000 column below shows its trades at 10x. The second (name ending in -10X, from ${START10_IST} IST) really has ₹50,000: each trade controls ₹5,00,000 of Bitcoin, its price is paid in full, and nothing is reinvested.`}
        </p>
        <ul className="bo-notes">
          <li>{`Not proven. These six were picked out of ${BOV_TRIED} versions for these same past figures, so the figures flatter them. In the luck test, chance alone gave a best version this good 92 times in 100.`}</li>
          <li>Three days made almost all of the six months&apos; profit: 19 August, 3 and 4 December 2026. Without them the six together made ₹6,708, not ₹3,56,304.</li>
          <li>On the real quotes this desk recorded from 10 to 23 December 2026, five of the six lost money.</li>
          <li>₹50,000 at 10x can run out: in the six months S306-V058 fell to ₹8,022 before it recovered.</li>
          <li>Paper only: these accounts place no real orders.</li>
        </ul>
        <BtcOptTable list={BOV_LIST} source="btc_option_versions" summary={summary} />
        <Months />
      </GlassPanel>
    </div>
  );
}
