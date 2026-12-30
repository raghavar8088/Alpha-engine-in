"use client";

// Top 20 BTC Options, Round 123 (31 Dec 2026, the owner: "add these top 20 strategies of round 123 to paper trading in the premium strategies module and
// push the page live"): the twenty highest scores after round 123 of a search among Bitcoin option buyers on Delta's own 1-minute option prices, whose
// last rounds look for bigger winning days and smaller losing days. Their paper accounts (source btc_option_r123, premium-paper-service/btc_r123) show on
// the live board above this; here is what the backtest said about each one, month by month, and the rules inside it. Data: /btc123/top20.json, made from
// the search's results and from the rules the paper job trades. Nothing is proven, and the page says so first. Paper only: nothing here can place an order.
import { useEffect, useMemo, useState } from "react";
import GlassPanel from "../../components/GlassPanel";
import { ScrollBox } from "../../components/TopScrollbar";
import { inr, istTime, rupees, tone } from "./format";
import type { Account, Summary } from "./PaperDesk";
import { BO123, BO123_START } from "./round123Start";

/** [return %, winning days %, days won, lost, flat, without a trade, deepest fall %, trades, average won day %, average lost day %] */
type Period = [number, number, number, number, number, number, number, number, number, number];
/** One period of one account: `day` its average day % (days without a trade count as 0), `big` its days with +10% or more, `m` and `d` month by month. */
type Part = { p: Period; day: number; big: number; worst: number; m: number[]; d: [number, number][] };
/** [name, chart, signal, what it buys, only when, which option, when it sells]; times are India time */
type Rule = [string, string, string, string, string, string, string];
type Acc = { id: string; v: string; day: [string, string, "yes" | "no", number]; chosen: Part; unused: Part; rules: [number, number][] };
type File = { months: { chosen: string[]; unused: string[] }; rules: Rule[]; accounts: Acc[] };
type OwnDays = { won: number; lost: number; flat: number };

const VERSION = "e14a7e12";
let asked: Promise<File> | null = null;
const load = () => (asked ??= fetch(`/btc123/top20.json?v=${VERSION}`)
  .then((r) => { if (!r.ok) throw new Error(`The backtest's file could not be read (${r.status}).`); return r.json() as Promise<File>; })
  .catch((e) => { asked = null; throw e; }));

const START_IST = `${istTime(Date.parse(BO123_START) / 1000)} IST`;
const LAKH10 = 1_000_000;
const pc = (x: number, d = 1) => `${x > 0 ? "+" : x < 0 ? "−" : ""}${Math.abs(x).toLocaleString("en-IN", { minimumFractionDigits: d, maximumFractionDigits: d })}%`;
const share = (x: number) => `${x.toFixed(1)}%`;
const avg = (a: number[]) => a.reduce((x, y) => x + y, 0) / (a.length || 1);
/** A result on ₹10,00,000, in rupees with its %: "+₹80,000 (+8.0%)" */
const money = (x: number, d = 1) => `${inr((x / 100) * LAKH10)} (${pc(x, d)})`;
const NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
/** "2025-03" -> "Mar 2025"; a month of which only some days belong to the period says so (the column of December 2024 is July to December's: 1 to 28) */
const month = (k: string) => (k === "2024-12" ? "1–28 Dec 2024" : k === "2026-06" ? "1–21 Jun 2026" : `${NAMES[+k.slice(5) - 1]} ${k.slice(0, 4)}`);
const PARTS = [{ k: "chosen", say: "29 Dec 2024 to 21 Jun 2026 · chosen on it" }, { k: "unused", say: "Jul to Dec 2024 · not used to choose" }] as const;
const START = "BO123-".length;

export default function Top20Btc123({ summary }: { summary: Summary | null }) {
  const [file, setFile] = useState<File | null>(null);
  const [err, setErr] = useState("");
  const [n, setN] = useState(0);
  const [part, setPart] = useState<"chosen" | "unused">("chosen");
  useEffect(() => {
    let on = true;
    load().then((f) => on && setFile(f), (e: unknown) => on && setErr(e instanceof Error ? e.message : String(e)));
    return () => { on = false; };
  }, []);
  const live = useMemo(() => new Map((summary?.accounts ?? []).filter((a) => a.source === BO123).map((a) => [a.id, a as Account & { own_days?: OwnDays }])), [summary]);
  if (!file) return <GlassPanel title="Backtest of the 20 accounts"><p className={`ps-foot${err ? " ps-neg" : ""}`}>{err || "Loading the backtest of the 20 accounts…"}</p></GlassPanel>;

  const all = file.accounts, one = all[n], keys = file.months[part].map((k, i) => ({ k, i })).filter((x) => part === "unused" || x.k !== "2024-12");
  const span = (f: (a: Acc) => number, d = 0) => { const x = all.map(f); return `${pc(Math.min(...x), d)} to ${pc(Math.max(...x), d)}`; };
  const mean = (f: (a: Acc) => number) => avg(all.map(f));
  const up = (f: (a: Acc) => number) => all.filter((a) => f(a) > 0).length;
  return (
    <div className="b123">
      <GlassPanel title="Backtest of the 20 accounts" note="Delta's BTC option prices, after costs">
        <p className="b123-p">{`The 20 highest scores after round 123 (61,55,000 versions tried). Each is a team of 24 option-buying rules that share one ₹10,00,000, results put back in. The last rounds look for bigger winning days and smaller losing days. Paper trading from ${START_IST}.`}</p>
        <ul className="b123-notes">
          <li><b>Not proven.</b>{` The very large returns of 29 Dec 2024 to 21 Jun 2026 come from picking the best of 61 lakh tries on those same months. Do not expect them again.`}</li>
          <li>{`On July to December 2024, which the choosing did not use, ${up((a) => a.unused.p[0])} of 20 made a profit: ${span((a) => a.unused.p[0])} in six months, with falls of ${Math.round(Math.min(...all.map((a) => a.unused.p[6])))}% to ${Math.round(Math.max(...all.map((a) => a.unused.p[6])))}% on the way.`}</li>
          <li>{`The goal of +10% a day is not reached. The average day made ${pc(mean((a) => a.chosen.day), 2)} on the chosen months and ${pc(mean((a) => a.unused.day), 2)} on July to December 2024.`}</li>
          <li>{`About ${Math.round(mean((a) => a.chosen.p[1]))} of 100 trading days were won on the chosen months: a winning day made ${pc(mean((a) => a.chosen.p[8]))} and a losing day cost ${pc(mean((a) => a.chosen.p[9]))} on average.`}</li>
          <li>22 June to 28 December 2026 has not been tested for these 20. The 50 best of the search before this one all lost money on those months.</li>
          <li>Most are improved copies of the Round 117 accounts, with up to 22 of 24 rules the same, and many are close to each other. The two sets will often win and lose together. Paper only: these accounts place no real orders.</li>
        </ul>
        <ScrollBox className="ps-scroll">
          <table className="ps-table">
            <thead>
              <tr>
                <th scope="col">Account</th>
                <th scope="col">Paper profit now</th>
                <th scope="col">Paper days won</th>
                <th scope="col">Paper trades closed</th>
                <th scope="col">Jul–Dec 2024: not used to choose</th>
                <th scope="col">Days won, Jul–Dec 2024</th>
                <th scope="col">Deepest fall, Jul–Dec 2024</th>
                <th scope="col">29 Dec 2024–21 Jun 2026: chosen on it</th>
                <th scope="col">Average day</th>
                <th scope="col">Days won</th>
                <th scope="col">Average winning day</th>
                <th scope="col">Average losing day</th>
                <th scope="col">Worst day</th>
                <th scope="col">Days with +10%</th>
                <th scope="col">Deepest fall</th>
                <th scope="col">Trades a day</th>
                <th scope="col">Stops the day at a gain of</th>
                <th scope="col">Stops the day at a loss of</th>
                <th scope="col">Most in options</th>
                <th scope="col">Version</th>
              </tr>
            </thead>
            <tbody>
              {all.map((a) => {
                const acct = live.get(a.id), pnl = acct ? acct.equity - acct.capital : 0, od = acct?.own_days, days = od ? od.won + od.lost + od.flat : 0;
                const c = a.chosen.p, u = a.unused.p, perDay = c[7] / (c[2] + c[3] + c[4] + c[5]);
                return (
                  <tr key={a.id}>
                    <td data-sort={a.id}><b>{a.id}</b></td>
                    <td className={tone(Math.round(pnl))} data-sort={pnl}>{acct ? `${inr(pnl)} (${pc((pnl / acct.capital) * 100, 2)})` : "not started"}</td>
                    <td data-sort={od && days ? od.won / days : -1}>{od && days ? `${od.won} of ${days}` : "—"}</td>
                    <td data-sort={acct?.closed ?? 0}>{acct ? `${acct.closed}${acct.open ? `, ${acct.open} open` : ""}` : "—"}</td>
                    <td className={tone(u[0])} data-sort={u[0]}>{money(u[0])}</td>
                    <td data-sort={u[1]}>{`${share(u[1])}, ${u[3]} lost`}</td>
                    <td className="ps-neg" data-sort={-u[6]}>{pc(-u[6])}</td>
                    <td className={tone(c[0])} data-sort={c[0]}>{money(c[0], 0)}</td>
                    <td className={tone(a.chosen.day)} data-sort={a.chosen.day}>{pc(a.chosen.day, 2)}</td>
                    <td data-sort={c[1]}>{`${share(c[1])}, ${c[3]} lost`}</td>
                    <td className={tone(c[8])} data-sort={c[8]}>{pc(c[8], 2)}</td>
                    <td className={tone(c[9])} data-sort={c[9]}>{pc(c[9], 2)}</td>
                    <td className={tone(a.chosen.worst)} data-sort={a.chosen.worst}>{pc(a.chosen.worst)}</td>
                    <td data-sort={a.chosen.big}>{`${a.chosen.big} of 540`}</td>
                    <td className="ps-neg" data-sort={-c[6]}>{pc(-c[6])}</td>
                    <td data-sort={perDay}>{perDay.toFixed(1)}</td>
                    <td data-sort={a.day[0]}>{a.day[0] === "none" ? "no limit" : a.day[0]}</td>
                    <td data-sort={a.day[1]}>{a.day[1] === "none" ? "no limit" : a.day[1].replace("−", "")}</td>
                    <td data-sort={a.day[3]}>{a.day[3] === 100 ? "all of it" : `${a.day[3]}% of it`}</td>
                    <td>{a.v}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </ScrollBox>
        <p className="ps-foot">{`Bought at the option's price plus the bid/ask gap of that time, with today's Delta fees and GST. No borrowed money: the full premium is paid. In the backtest the profits stay in the account, so ₹10,00,000 grows to ${rupees(LAKH10 * (1 + mean((a) => a.chosen.p[0]) / 100))} on average; from a few crores on, the number of contracts Delta's order book shows holds it back. The version name says which of the ten first strategies it comes from (Y), the round (R) and its parent's place (P).`}</p>
      </GlassPanel>
      <div className="ps-chips" role="tablist" aria-label="Period of the monthly table">
        {PARTS.map((x) => (
          <button key={x.k} type="button" role="tab" aria-selected={part === x.k} className={`ps-chip${part === x.k ? " on" : ""}`} onClick={() => setPart(x.k)}>{x.say}</button>
        ))}
      </div>
      <GlassPanel title="Month by month" note={part === "chosen" ? "29 Dec 2024 to 21 Jun 2026, starts with ₹10,00,000" : "1 Jul to 28 Dec 2024, starts with ₹10,00,000"}>
        <ScrollBox className="ps-scroll">
          <table className="ps-table">
            <thead><tr><th scope="col">Account</th><th scope="col">Whole period</th><th scope="col">Days won</th><th scope="col">Days lost</th><th scope="col">Average month</th>{keys.map((x) => <th key={x.k} scope="col">{month(x.k)}</th>)}</tr></thead>
            <tbody>
              {all.map((a) => {
                const q = a[part], ms = keys.map((x) => q.m[x.i]);
                return (
                  <tr key={a.id}>
                    <td data-sort={a.id}><b>{a.id}</b></td>
                    <td className={tone(q.p[0])} data-sort={q.p[0]}>{money(q.p[0], part === "chosen" ? 0 : 1)}</td>
                    <td data-sort={q.p[1]}>{`${q.p[2]} (${share(q.p[1])})`}</td>
                    <td data-sort={q.p[3]}>{q.p[3]}</td>
                    <td className={tone(avg(ms))} data-sort={avg(ms)}>{pc(avg(ms))}</td>
                    {keys.map((x) => <td key={x.k} className={tone(q.m[x.i])} data-sort={q.m[x.i]} title={`${month(x.k)}: ${q.d[x.i][0]} days won, ${q.d[x.i][1]} lost`}>{pc(q.m[x.i])}</td>)}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </ScrollBox>
        <p className="ps-foot">{part === "chosen"
          ? "These months chose the 20, so they look better than what follows. The three days of December 2024 count in the whole period and have no column. A day runs from midnight to midnight, India time."
          : `Average of the 20: ${money(Math.round(10 * mean((a) => a.unused.p[0])) / 10)} and ${share(mean((a) => a.unused.p[1]))} winning days. These months were shown after every round but never counted in the choice; the ten first strategies had seen a few days of them. A day runs from midnight to midnight, India time.`}</p>
      </GlassPanel>
      <div className="ps-chips b123-pick" role="tablist" aria-label="Account whose rules to show">
        {all.map((a, i) => (
          <button key={a.id} type="button" role="tab" aria-selected={n === i} aria-label={a.id} className={`ps-chip${n === i ? " on" : ""}`} onClick={() => setN(i)}>{a.id.slice(START)}</button>
        ))}
      </div>
      <GlassPanel title={`Rules inside ${one.id}`} note="India time; a day runs from 05:30">
        <p className="b123-p">{`${one.day[0] === "none" ? "The account has no profit stop for the day" : `The account stops for the day once it is ${one.day[0].replace("+", "")} up`}${one.day[1] === "none" ? "" : ` or ${one.day[1].replace("−", "")} down`}. ${one.day[2] === "yes" ? "It sells everything before midnight." : "It may hold an option over midnight."} Each rule works on its own signal and buys an option with its share of the account. A signal up buys a call, a signal down buys a put. An option is sold at the first of its exits, and 30 minutes before its expiry unless the rule says otherwise.`}</p>
        <ScrollBox className="ps-scroll">
          <table className="ps-table b123-rules">
            <thead>
              <tr>
                <th scope="col">#</th>
                <th scope="col">Rule</th>
                <th scope="col">Share of the account</th>
                <th scope="col">Chart</th>
                <th scope="col">Signal</th>
                <th scope="col">Buys</th>
                <th scope="col">Only when</th>
                <th scope="col">Option</th>
                <th scope="col">Sells</th>
              </tr>
            </thead>
            <tbody>
              {one.rules.map(([r, size], i) => {
                const [name, chart, signal, buys, when, option, sells] = file.rules[r];
                return (
                  <tr key={`${n}-${i}`}>
                    <td data-sort={i + 1}>{i + 1}</td>
                    <td><b>{name}</b></td>
                    <td data-sort={size}>{`${size}%`}</td>
                    <td>{chart}</td>
                    <td className="b123-w">{signal}</td>
                    <td>{buys}</td>
                    <td className="b123-w">{when}</td>
                    <td className="b123-w">{option}</td>
                    <td className="b123-w b123-x">{sells}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </ScrollBox>
      </GlassPanel>
      <style jsx global>{`
        .b123-p { font-size: 13px; line-height: 1.6; color: var(--text-muted); margin: 0 0 8px; }
        .b123-notes { margin: 0 0 12px; padding: 0; list-style-position: inside; font-size: 12px; line-height: 1.55; color: var(--text-muted); }
        .b123 > .ps-chips { margin-top: 14px; }
        .b123-pick .ps-chip { min-width: 40px; justify-content: center; }
        .b123-rules td { vertical-align: top; }
        .b123-rules td.b123-w { white-space: normal; min-width: 200px; line-height: 1.45; text-align: left; }
        .b123-rules td.b123-x { min-width: 380px; }
      `}</style>
    </div>
  );
}
