"use client";

// High Grade Strategies (27 Dec 2026, the owner: "add these 10 strategies for the paper trading in the Premium Strategies module, name this set of strategies
// as the High Grade Strategies"): below their live board, the next session's orders of each account, the shares they hold, their backtest and what it is
// worth, and the rules inside each account. The orders and the holdings are written every evening by the accounts' own job and passed on by the desk
// (premium-paper-service/high_grade.py, status.high_grade). Paper only: nothing here can place an order.
import dynamic from "next/dynamic";
import { useState } from "react";
import GlassPanel from "../../components/GlassPanel";
import { MONTHS, day, inr, istTime, pct, rupees, tone } from "./format";
import { HG_MONTHS, HG_ROWS, HG_UNSEEN } from "./highGradeData";
import { HG_START } from "./highGradeStart";
import type { Summary } from "./PaperDesk";

const Rules = dynamic(() => import("./HighGradeRules"), { ssr: false, loading: () => <p className="ps-foot">Loading the rules…</p> });

type Order = [share: string, strategy: string, how: string, price: number, close: number, stop: number | null, stopAtClose: number, longest: number, split: number | null];
type Hold = { stock: string; strategy: string; name: string; bought: string; price: number; shares: number; close: number; value: number; rs: number; days: number; longest: number; todo: string[] };
type Acct = { value: number; cash: number; orders: [line: number, shares: number][]; holds: Hold[] };
type Page = { last: string; next: string; shares: number; eligible: number; error?: string | null; orders: Order[]; names: Record<string, string>; accounts: Record<string, Acct> };

const IDS = HG_ROWS.map((r) => r.id);
const DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
const FULL = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
/** "2026-12-28" -> "Monday 28 December". */
const longDay = (iso: string) => `${DAYS[new Date(`${iso}T00:00:00Z`).getUTCDay()]} ${parseInt(iso.slice(8, 10), 10)} ${FULL[parseInt(iso.slice(5, 7), 10) - 1]}`;
/** A share price in rupees and paise. */
const rs = (x: number) => `₹${x.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
/** The desk's words with each price as rupees and its distance from the last close. */
const words = (s: string, close: number) => {
  const t = s.replace(/Rs ([\d.]+)/g, (_, n: string) => `${rs(Number(n))} (${pct(100 * (Number(n) / close - 1), 1)})`);
  return t.charAt(0).toUpperCase() + t.slice(1);
};
/** What the opening price must do for an order to fill: far down, far up, or a normal opening. */
const needs = (o: Order): "down" | "up" | "normal" => (/between Rs/.test(o[2]) ? "up" : o[3] / o[4] - 1 <= -0.03 ? "down" : "normal");
const START_IST = istTime(Date.parse(HG_START) / 1000);

function Orders({ page }: { page: Page }) {
  const [id, setId] = useState(IDS[0]);
  const a = page.accounts[id];
  const rows = (a?.orders ?? []).map(([n, q]) => ({ o: page.orders[n], q })).filter((r) => r.o);
  const n = { down: 0, up: 0, normal: 0 };
  rows.forEach((r) => { n[needs(r.o)] += 1; });
  const likely = [...new Set(rows.filter((r) => needs(r.o) === "normal").map((r) => r.o[0]))];
  const likelyText = likely.slice(0, 8).join(", ") + (likely.length > 8 ? ` and ${likely.length - 8} more` : "");
  const holds = a?.holds ?? [];
  return (
    <GlassPanel title={`Orders for ${longDay(page.next)}`} note={`from the closing prices of ${day(page.last)}`}>
      <div className="ps-chips" role="group" aria-label="Account">
        {IDS.map((i) => (
          <button key={i} type="button" className={`ps-chip${id === i ? " on" : ""}`} aria-pressed={id === i} onClick={() => setId(i)}>
            {`${i} · ${page.accounts[i]?.orders.length ?? 0}`}
          </button>
        ))}
      </div>
      {!a ? <p className="ps-foot">This account is not in the last result.</p> : rows.length === 0 ? (
        <p className="ps-foot">
          {holds.length ? `${id} has no order for this day: its money is in ${holds.map((h) => h.stock).join(", ")}.` : `${id} has no order for this day: none of its rules was met at the last close.`}
        </p>
      ) : (<>
        <p className="hg-p">
          <b>{`${id} has ${rupees(a.cash)} free.`}</b>{" It tries these orders from the top. The first one whose condition is met usually takes most of the money; the ones below it get what is left. "}
          {n.normal === 0 ? `None of the ${rows.length} fills on a normal opening: ` : `${n.normal} of the ${rows.length} can fill on a normal day (${likelyText}); `}
          {[n.down ? `${n.down} need${n.down === 1 ? "s" : ""} the share to fall 3% or more first` : "", n.up ? `${n.up} need${n.up === 1 ? "s" : ""} it to open far up` : ""].filter(Boolean).join(", and ")}
          {n.down || n.up ? ". So a day without any trade is normal." : ""}
        </p>
        <div className="ps-scroll ps-tall">
          <table className="ps-table hg-orders">
            <thead><tr><th>#</th><th className="hg-l">Share</th><th className="hg-l">Buys</th><th>Last close</th><th>Shares</th><th>Amount</th><th>Stop-loss</th><th>Longest hold</th><th className="hg-l">Strategy</th></tr></thead>
            <tbody>
              {rows.map(({ o, q }, k) => (
                <tr key={`${o[0]}-${o[1]}-${k}`}>
                  <td>{k + 1}</td>
                  <td className="ps-name hg-l">{o[0]}{o[8] ? <div className="pd-sub">split that day: new price</div> : null}</td>
                  <td className="hg-l hg-how">{words(o[2], o[4])}</td>
                  <td>{rs(o[4])}</td>
                  <td>{q.toLocaleString("en-IN")}</td>
                  <td>{rupees(q * o[3])}</td>
                  <td>{o[5] ? <>{rs(o[5])}<div className="pd-sub">{pct(100 * (o[5] / o[3] - 1), 1)} from the buy price{o[6] ? ", checked at the close" : ""}</div></> : "none"}</td>
                  <td>{o[7]} trading days</td>
                  <td className="hg-l">{page.names[o[1]] ?? o[1]}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </>)}
      <p className="ps-foot">
        {`The percentages in brackets are the distance from the last close. ${page.eligible.toLocaleString("en-IN")} of ${page.shares.toLocaleString("en-IN")} NSE shares were liquid enough to be looked at (at least ₹10 crore traded a day). `}
        {"What was bought and sold shows here the same evening, once NSE has published the day's prices (usually between 18:00 and 20:00 IST)."}
      </p>
    </GlassPanel>
  );
}

function Holdings({ page }: { page: Page }) {
  const rows = IDS.flatMap((id) => (page.accounts[id]?.holds ?? []).map((h) => ({ id, h })));
  if (!rows.length) return null;
  return (
    <GlassPanel title={`Shares held (${rows.length})`} note={`at the close of ${day(page.last)}`}>
      <div className="ps-scroll ps-tall">
        <table className="ps-table">
          <thead><tr><th>Account</th><th className="hg-l">Share</th><th>Profit or loss</th><th>Bought</th><th>Buy price</th><th>Last close</th><th>Value</th><th>Held</th><th className="hg-l">What happens next</th><th className="hg-l">Strategy</th></tr></thead>
          <tbody>
            {rows.map(({ id, h }, k) => (
              <tr key={`${id}-${h.stock}-${k}`}>
                <td className="ps-name">{id}</td>
                <td className="ps-name hg-l">{h.stock}</td>
                <td className={tone(h.rs)}>{inr(h.rs)} ({pct((100 * h.rs) / Math.max(1, h.value - h.rs), 1)})</td>
                <td>{day(h.bought)}</td>
                <td>{rs(h.price)}</td>
                <td>{rs(h.close)}</td>
                <td>{rupees(h.value)}</td>
                <td>{`${h.days} of at most ${h.longest} trading days`}</td>
                <td className="hg-l hg-how">{h.todo.map((t) => <div key={t}>{words(t, h.close)}</div>)}</td>
                <td className="hg-l">{h.name}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="ps-foot">The percentages in brackets are the distance from the last close. Profit or loss is after the cost of buying (0.25%); selling costs another 0.25%.</p>
    </GlassPanel>
  );
}

function Backtest() {
  return (
    <GlassPanel title="Backtest, 1 Jan 2021 – 24 Dec 2026" note="₹10,00,000 at the start of every month, after costs">
      <div className="ps-scroll">
        <table className="ps-table">
          <thead>
            <tr><th>Account</th><th>Average a month</th><th>1–24 Dec 2026</th><th>Trades won</th><th>Average trade</th><th>Worst fall</th><th>Months in profit</th>
              <th title="The average month of the same rules when several shares qualify on one day and are taken in a random order">Shares picked at random</th></tr>
          </thead>
          <tbody>
            {HG_ROWS.map((r) => (
              <tr key={r.id}>
                <td className="ps-name">{r.id}<div className="pd-sub">{r.version}</div></td>
                <td className={tone(r.month)}><b>{pct(r.month, 1)}</b><div className="pd-sub">{inr(r.month * 10000)}</div></td>
                <td className={tone(r.dec)}>{pct(r.dec, 1)}<div className="pd-sub">{inr(r.dec * 10000)}</div></td>
                <td>{r.won.toFixed(1)}%<div className="pd-sub">of {r.trades} trades</div></td>
                <td className={tone(r.trade)}>{pct(r.trade, 1)}</td>
                <td className={tone(r.fall)}>{pct(r.fall, 1)}</td>
                <td>{r.up} of {HG_MONTHS}</td>
                <td className={tone(r.random)}>{pct(r.random, 1)}<div className="pd-sub">a month</div></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="hg-honest">
        <h4>Do not expect these numbers</h4>
        <p className="hg-p">
          These ten are the best of about 70 lakh versions, and they were picked on the same six years this table shows. When the same method had to trade a year it had not seen, it did this:
        </p>
        <div className="ps-scroll">
          <table className="ps-table hg-unseen">
            <thead><tr><th>Unseen year</th><th>Average of the accounts</th><th>NIFTY 50</th><th>Accounts in profit</th></tr></thead>
            <tbody>
              {HG_UNSEEN.map((u) => (
                <tr key={u.year}><td className="ps-name">{u.year}</td><td className={tone(u.made)}><b>{pct(u.made, 1)}</b></td><td className={tone(u.nifty)}>{pct(u.nifty, 1)}</td><td>{u.up} of {u.accounts}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="hg-p">
          <b>₹10,00,000 put through 2023, 2024, 2025 and 2026 in this way became about ₹4,00,000.</b>{" The paper trades from "}{START_IST}{" IST on are the real test. Use no real money before they have run for months."}
        </p>
        <p className="hg-p">
          The ten accounts share most of their rules and will often hold the same share on the same day. Together they are closer to one bet than to ten.
        </p>
      </div>
    </GlassPanel>
  );
}

export default function HighGrade({ summary }: { summary: Summary | null }) {
  const page = (summary?.status as { high_grade?: Page } | undefined)?.high_grade;
  const [open, setOpen] = useState(false);
  return (
    <div className="hg" id="high-grade-orders">
      {page?.error && (
        <div className="ps-banner" role="alert">
          <span className="ps-pill ps-pill-warn">Last evening not done</span>
          <span>{`The evening job could not finish: ${page.error}. It tries again by itself; the figures below are those of ${day(page.last)}.`}</span>
        </div>
      )}
      {page ? (<><Orders page={page} /><Holdings page={page} /></>) : summary ? (
        <GlassPanel title="Orders"><p className="ps-foot">The accounts&apos; first orders are not here yet. The desk brings them within an hour of the evening job.</p></GlassPanel>
      ) : null}
      <Backtest />
      <details className="hg-more" onToggle={(e) => { if (e.currentTarget.open) setOpen(true); }}>
        <summary>What is inside each account: its 40 rules in plain words</summary>
        {open && <Rules />}
      </details>
      <style jsx global>{`
        .hg { display: flex; flex-direction: column; gap: 16px; scroll-margin-top: 16px; }
        .hg-p { margin: 0 0 10px; font-size: 13px; line-height: 1.6; color: var(--text-muted); max-width: 980px; }
        .hg-p b { color: var(--text); }
        .hg .ps-table .hg-l { text-align: left; }
        .hg .ps-table td.hg-how { white-space: normal; min-width: 260px; max-width: 420px; line-height: 1.45; }
        .hg .ps-table td { vertical-align: top; }
        .hg-honest { margin-top: 16px; }
        .hg-honest h4 { margin: 0 0 6px; font-size: 14px; font-weight: 800; color: var(--text); }
        .hg-unseen { max-width: 620px; }
        .hg-honest .ps-scroll { margin-bottom: 12px; }
        .hg-more > summary { cursor: pointer; font-size: 13px; font-weight: 700; color: var(--brand); padding: 6px 0; }
        .hg-rule { padding: 10px 0; border-bottom: 1px solid var(--panel-border); }
        .hg-rule h5 { margin: 0 0 6px; font-size: 13px; font-weight: 800; color: var(--text); }
        .hg-rule dl { margin: 0; display: grid; gap: 4px; }
        .hg-rule dl > div { display: grid; grid-template-columns: 130px minmax(0, 1fr); gap: 12px; font-size: 12.5px; line-height: 1.55; }
        .hg-rule dt { font-weight: 700; color: var(--text); }
        .hg-rule dd { margin: 0; color: var(--text-muted); }
        @media (max-width: 640px) {
          .hg-rule dl > div { grid-template-columns: minmax(0, 1fr); gap: 0; }
          .hg .panel .panel-head { flex-wrap: wrap; row-gap: 2px; }
          .hg .panel .panel-note { white-space: normal; }
        }
      `}</style>
    </div>
  );
}
