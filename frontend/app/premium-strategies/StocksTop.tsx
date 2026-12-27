"use client";

// Stocks Intraday Top 10 (27 Dec 2026, the owner: "1,350  34,198%  take this round top 10 strategies, deploy this top 10 strategies for the paper trading"):
// below their live board, the orders that wait for a price right now, what the ten did on a year the search had not seen and on the two years they were
// picked on, and the 40 versions inside each account. A job of their own works the accounts out after every 5-minute candle and the desk passes it on
// (premium-paper-service/stocks_top.py, status.stocks_top). Paper only: nothing here can place an order.
import dynamic from "next/dynamic";
import { useState } from "react";
import GlassPanel from "../../components/GlassPanel";
import { inr, istTime, pct, rupees, tone } from "./format";
import type { Summary } from "./PaperDesk";
import { ST_ROWS } from "./stocksTopData";
import { SIT_START } from "./stocksTopStart";

const Rules = dynamic(() => import("./StocksTopRules"), { ssr: false, loading: () => <p className="ps-foot">Loading the versions…</p> });

type Wait = { share: string; side: number; price: number; shares: number; name: string };
type Page = { made: string; day: string | null; clock: string | null; shares: number | null; final: string; over: boolean; error?: string | null;
  accounts: Record<string, { money: number; waiting: Wait[] }> };

const DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
const FULL = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
/** "2026-12-28" -> "Monday 28 December". */
const longDay = (iso: string) => `${DAYS[new Date(`${iso}T00:00:00Z`).getUTCDay()]} ${parseInt(iso.slice(8, 10), 10)} ${FULL[parseInt(iso.slice(5, 7), 10) - 1]}`;
/** A share price in rupees and paise. */
const rs = (x: number) => `₹${x.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
const START_IST = istTime(Date.parse(SIT_START) / 1000);
/** A return on ₹10,00,000, with the money. */
function Money({ v, d = 1 }: { v: number; d?: number }) {
  return <><b>{d === 0 ? `${v > 0 ? "+" : "−"}${Math.abs(v).toLocaleString("en-IN")}%` : pct(v, d)}</b><div className="pd-sub">{inr(v * 10000)}</div></>;
}

function Now({ page }: { page: Page }) {
  const rows = ST_ROWS.flatMap((r) => (page.accounts[r.id]?.waiting ?? []).map((w) => ({ id: r.id, w })));
  const head = page.day ? longDay(page.day) : "The first session";
  return (
    <GlassPanel title={`Orders waiting for a price · ${head}`} note={page.day && !page.over ? `candles to ${page.clock} IST, ${page.shares} shares watched` : undefined}>
      {!page.day ? <p className="ps-foot">{`The accounts are ready. The first session opens on ${longDay(SIT_START.slice(0, 10))} at 09:15 IST; their first trades are possible from 09:20.`}</p>
        : page.over ? <p className="ps-foot">{`${longDay(page.day)} is over: every position was closed by 15:10. New orders come in the next session.`}</p>
        : rows.length === 0 ? <p className="ps-foot">No order is waiting for a price now. Most versions buy or sell short at once, so their trades show on the board above.</p> : (
          <div className="ps-scroll ps-tall">
            <table className="ps-table">
              <thead><tr><th>Account</th><th className="st-l">Share</th><th className="st-l">Order</th><th>Shares</th><th>Value</th><th className="st-l">Strategy</th></tr></thead>
              <tbody>
                {rows.map(({ id, w }, k) => (
                  <tr key={`${id}-${w.share}-${k}`}>
                    <td className="ps-name">{id}</td><td className="ps-name st-l">{w.share}</td><td className="st-l">{`${w.side > 0 ? "Buy" : "Sell short"} at ${rs(w.price)}`}</td>
                    <td>{w.shares.toLocaleString("en-IN")}</td><td>{rupees(w.shares * w.price)}</td><td className="st-l">{w.name}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
    </GlassPanel>
  );
}

function Backtest() {
  return (
    <GlassPanel title="Backtest" note="NSE shares, in and out within the session, no leverage, ₹10,00,000 at the start, after costs">
      <h4 className="st-h">2024, a year the search had not seen (1 January – 18 December)</h4>
      <div className="ps-scroll">
        <table className="ps-table">
          <thead>
            <tr><th className="st-l">Account</th><th>Profit or loss</th><th title="The deepest fall from an earlier high of the account">Worst fall</th><th>Trades</th><th>Trades won</th><th>Months in profit</th>
              <th title="The same trades with twice the slippage">With twice the slippage</th><th title="Every entry one 5-minute candle later">Entries 5 minutes later</th></tr>
          </thead>
          <tbody>
            {ST_ROWS.map(({ id, lead, name, seen }) => (
              <tr key={id}>
                <td className="ps-name st-l">{id}<div className="pd-sub">{`${name} (${lead}) first`}</div></td>
                <td className={tone(seen.ret)}><Money v={seen.ret} /></td>
                <td className={tone(seen.fall)}>{pct(seen.fall, 1)}</td>
                <td>{seen.trades}</td>
                <td>{seen.won.toFixed(1)}%</td>
                <td>{seen.months.filter((m) => m > 0).length} of {seen.months.length}</td>
                <td className={tone(seen.double)}>{pct(seen.double, 1)}</td>
                <td className={tone(seen.late)}>{pct(seen.late, 1)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <h4 className="st-h">The two years they were picked on (19 December 2024 – 18 December 2026)</h4>
      <div className="ps-scroll">
        <table className="ps-table">
          <thead><tr><th className="st-l">Account</th><th>Profit or loss</th><th>Worst fall</th><th>Trades</th><th>Trades won</th></tr></thead>
          <tbody>
            {ST_ROWS.map(({ id, lead, name, two }) => (
              <tr key={id}>
                <td className="ps-name st-l">{id}<div className="pd-sub">{`${name} (${lead}) first`}</div></td>
                <td className={tone(two.ret)}><Money v={two.ret} d={0} /></td>
                <td className={tone(two.fall)}>{pct(two.fall, 1)}</td>
                <td>{two.trades.toLocaleString("en-IN")}</td>
                <td>{two.won.toFixed(1)}%</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="st-honest">
        <h4>Do not expect these numbers</h4>
        <p className="st-p">
          The second table shows how well the search fitted the past. These ten are the best of about 1.4 crore versions, picked on exactly those two years. The first table is
          closer to the truth, and it is only one year.
        </p>
        <p className="st-p">
          <b>With ₹10,00,000 an account makes only one or two trades a day, each with a large part of its money.</b> So one bad day can cost several percent, and in 2024 every
          account fell between 17% and 32% from a high at some time. The thousands of trades in the second table came later, when the accounts had grown to crores.
        </p>
        <p className="st-p">
          The entry price matters a lot: when every entry came five minutes later, two of the ten lost money in 2024. The ten also share the same 23 strategies and often take the
          same trade, so together they are closer to one bet than to ten.
        </p>
        <p className="st-p">{`The paper trades from ${START_IST} IST on are the real test. Use no real money before they have run for months.`}</p>
      </div>
    </GlassPanel>
  );
}

export default function StocksTop({ summary }: { summary: Summary | null }) {
  const page = (summary?.status as { stocks_top?: Page } | undefined)?.stocks_top;
  const [open, setOpen] = useState(false);
  return (
    <div className="st" id="stocks-top">
      {page?.error && (
        <div className="ps-banner" role="alert">
          <span className="ps-pill ps-pill-warn">Last run not finished</span>
          <span>{`The accounts' job could not finish: ${page.error}. It tries again by itself every five minutes of a session, and in the evening.`}</span>
        </div>
      )}
      {page && <Now page={page} />}
      <Backtest />
      <details className="st-more" onToggle={(e) => { if (e.currentTarget.open) setOpen(true); }}>
        <summary>What is inside each account: its 40 versions in plain words</summary>
        {open && <Rules />}
      </details>
      <style jsx global>{`
        .st { display: flex; flex-direction: column; gap: 16px; scroll-margin-top: 16px; }
        .st-p { margin: 0 0 10px; font-size: 13px; line-height: 1.6; color: var(--text-muted); max-width: 980px; }
        .st-p b { color: var(--text); }
        .st-h { margin: 4px 0 8px; font-size: 13.5px; font-weight: 800; color: var(--text); }
        .st .ps-scroll + .st-h { margin-top: 18px; }
        .st .ps-table .st-l { text-align: left; }
        .st .ps-table td { vertical-align: top; }
        .st-honest { margin-top: 18px; }
        .st-honest h4 { margin: 0 0 6px; font-size: 14px; font-weight: 800; color: var(--text); }
        .st-more > summary { cursor: pointer; font-size: 13px; font-weight: 700; color: var(--brand); padding: 6px 0; }
        .st-rule { padding: 10px 0; border-bottom: 1px solid var(--panel-border); }
        .st-rule h5 { margin: 0 0 6px; font-size: 13px; font-weight: 800; color: var(--text); }
        .st-rule h5 span { font-weight: 500; color: var(--text-muted); }
        .st-rule dl { margin: 0; display: grid; gap: 4px; }
        .st-rule dl > div { display: grid; grid-template-columns: 170px minmax(0, 1fr); gap: 12px; font-size: 12.5px; line-height: 1.55; }
        .st-rule dt { font-weight: 700; color: var(--text); }
        .st-rule dd { margin: 0; color: var(--text-muted); }
        @media (max-width: 640px) {
          .st-rule dl > div { grid-template-columns: minmax(0, 1fr); gap: 0; }
          .st .panel .panel-head { flex-wrap: wrap; row-gap: 2px; }
          .st .panel .panel-note { white-space: normal; }
        }
      `}</style>
    </div>
  );
}
