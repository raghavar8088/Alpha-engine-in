"use client";

// Top 50 BTC Options, 50 Rounds (29 Dec 2026, the owner: "after completion, add the top 50 strategies for the paper trading and deploy the code now
// only"): the fifty best of the hundred accounts kept after round 50 of a search among Bitcoin option buyers on Delta's own 1-minute option prices.
// Their paper accounts (source btc_option_top50, premium-paper-service/btc_top50) show on the live board above this; here is what the tests said about
// each one, month by month, and the rules inside it. Data: /top50btc/top50.json, made from the study's results and from the rules the paper job trades.
// All fifty lost on the year the search had not seen, and the page says so first. Paper only: nothing here can place an order.
import { useEffect, useMemo, useState } from "react";
import GlassPanel from "../../components/GlassPanel";
import { ScrollBox } from "../../components/TopScrollbar";
import { MONTHS, inr, istTime, rupees, tone } from "./format";
import type { Account, Summary } from "./PaperDesk";
import { TBO, TBO_START } from "./top50Start";

/** [return %, winning days %, days won, lost, flat, without a trade, deepest fall %, trades, average won day %, average lost day %] */
type Period = [number, number, number, number, number, number, number, number, number, number];
/** [name, chart, signal, what it buys, only when, which option, when it sells]; times are India time */
type Rule = [string, string, string, string, string, string, string];
type Acc = {
  id: string; v: string; day: [string, string, "yes" | "no", number]; unseen: Period; kept: Period; chosen: Period; y24: Period; y25: Period;
  m: number[]; d: [number, number][]; rules: [number, number][];
};
type File = { rules: Rule[]; accounts: Acc[] };
type OwnDays = { won: number; lost: number; flat: number };

const VERSION = "3d527893";
let asked: Promise<File> | null = null;
const load = () => (asked ??= fetch(`/top50btc/top50.json?v=${VERSION}`)
  .then((r) => { if (!r.ok) throw new Error(`The tests' file could not be read (${r.status}).`); return r.json() as Promise<File>; })
  .catch((e) => { asked = null; throw e; }));

const START_IST = `${istTime(Date.parse(TBO_START) / 1000)} IST`;
const LAKH10 = 1_000_000;
const pc = (x: number, d = 1) => `${x > 0 ? "+" : x < 0 ? "−" : ""}${Math.abs(x).toLocaleString("en-IN", { minimumFractionDigits: d, maximumFractionDigits: d })}%`;
const share = (x: number) => `${x.toFixed(1)}%`;
const avg = (a: number[]) => a.reduce((x, y) => x + y, 0) / (a.length || 1);
/** A result on ₹10,00,000, in rupees with its %: "−₹9,17,000 (−91.7%)" */
const money = (x: number, d = 1) => `${inr((x / 100) * LAKH10)} (${pc(x, d)})`;
const YEARS = [{ y: 2023, say: "2023 · never seen by the search" }, { y: 2024, say: "2024" }, { y: 2025, say: "2025" }] as const;
const yearOf = (a: Acc, y: number) => (y === 2023 ? a.unseen : y === 2024 ? a.y24 : a.y25);

export default function Top50Btc({ summary }: { summary: Summary | null }) {
  const [file, setFile] = useState<File | null>(null);
  const [err, setErr] = useState("");
  const [n, setN] = useState(0);
  const [year, setYear] = useState<number>(2023);
  useEffect(() => {
    let on = true;
    load().then((f) => on && setFile(f), (e: unknown) => on && setErr(e instanceof Error ? e.message : String(e)));
    return () => { on = false; };
  }, []);
  const live = useMemo(() => new Map((summary?.accounts ?? []).filter((a) => a.source === TBO).map((a) => [a.id, a as Account & { own_days?: OwnDays }])), [summary]);
  if (!file) return <GlassPanel title="Tests of the 50 accounts"><p className={`ps-foot${err ? " ps-neg" : ""}`}>{err || "Loading the tests of the 50 accounts…"}</p></GlassPanel>;

  const all = file.accounts, one = all[n], k = YEARS.findIndex((x) => x.y === year);
  const low = (f: (a: Acc) => number) => Math.min(...all.map(f)), high = (f: (a: Acc) => number) => Math.max(...all.map(f));
  const span = (f: (a: Acc) => number) => `${Math.round(low(f))}% to ${Math.round(high(f))}%`;
  const losers = (f: (a: Acc) => number) => all.filter((a) => f(a) < 0).length;
  return (
    <div className="tbo">
      <GlassPanel title="Tests of the 50 accounts" note="Delta's BTC option prices, after costs">
        <p className="tbo-p">{`The 50 best accounts after 50 rounds of optimising (25,05,000 versions tried). Each is a team of 24 option-buying rules that share one ₹10,00,000, results put back in. Paper trading from ${START_IST}.`}</p>
        <ul className="tbo-notes">
          <li><b>{`All ${losers((a) => a.unseen[0])} failed the final test.`}</b>{` On 2023, a year the search never saw, each lost ${Math.round(-high((a) => a.unseen[0]))}% to ${Math.round(-low((a) => a.unseen[0]))}% of its money, with ${span((a) => a.unseen[1])} winning days.`}</li>
          <li>{`The ${span((a) => a.chosen[1])} winning days of July 2024 to December 2025 come from picking the best of 25 lakh tries on those same months. Do not expect them again.`}</li>
          <li>{`Each account stops for the day once it is 0.1% up, so its winning days are small and its losing days large. In 2023 an average winning day made ${rupees(avg(all.map((a) => a.unseen[8])) * LAKH10 / 100)} and an average losing day cost ${rupees(Math.abs(avg(all.map((a) => a.unseen[9]))) * LAKH10 / 100)}, on ₹10,00,000.`}</li>
          <li>The paper account is the real test: it buys at the real ask and sells at the real bid, after Delta&apos;s fees. Many of the 50 share rules, so they often win and lose together.</li>
          <li>Paper only: these accounts place no real orders.</li>
        </ul>
        <ScrollBox className="ps-scroll">
          <table className="ps-table">
            <thead>
              <tr>
                <th scope="col">Account</th>
                <th scope="col">Paper profit now</th>
                <th scope="col">Paper days won</th>
                <th scope="col">Paper trades closed</th>
                <th scope="col">2023: never seen</th>
                <th scope="col">Days won, 2023</th>
                <th scope="col">Jan–Jun 2024: kept apart</th>
                <th scope="col">Days won, Jan–Jun 2024</th>
                <th scope="col">Jul 2024–Dec 2025: chosen on it</th>
                <th scope="col">Days won, Jul 2024–Dec 2025</th>
                <th scope="col">Deepest fall, Jul 2024–Dec 2025</th>
                <th scope="col">Trades a day</th>
                <th scope="col">Stops the day at a loss of</th>
                <th scope="col">Most in options</th>
                <th scope="col">Version</th>
              </tr>
            </thead>
            <tbody>
              {all.map((a) => {
                const acct = live.get(a.id), pnl = acct ? acct.equity - acct.capital : 0, od = acct?.own_days, days = od ? od.won + od.lost + od.flat : 0;
                const perDay = a.chosen[7] / (a.chosen[2] + a.chosen[3] + a.chosen[4] + a.chosen[5]);
                return (
                  <tr key={a.id}>
                    <td data-sort={a.id}><b>{a.id}</b></td>
                    <td className={tone(Math.round(pnl))} data-sort={pnl}>{acct ? `${inr(pnl)} (${pc((pnl / acct.capital) * 100, 2)})` : "not started"}</td>
                    <td data-sort={od && days ? od.won / days : -1}>{od && days ? `${od.won} of ${days}` : "—"}</td>
                    <td data-sort={acct?.closed ?? 0}>{acct ? `${acct.closed}${acct.open ? `, ${acct.open} open` : ""}` : "—"}</td>
                    <td className={tone(a.unseen[0])} data-sort={a.unseen[0]}>{money(a.unseen[0])}</td>
                    <td data-sort={a.unseen[1]}>{share(a.unseen[1])}</td>
                    <td className={tone(a.kept[0])} data-sort={a.kept[0]}>{money(a.kept[0])}</td>
                    <td data-sort={a.kept[1]}>{share(a.kept[1])}</td>
                    <td className={tone(a.chosen[0])} data-sort={a.chosen[0]}>{money(a.chosen[0])}</td>
                    <td data-sort={a.chosen[1]}>{`${share(a.chosen[1])}, ${a.chosen[3]} lost`}</td>
                    <td className="ps-neg" data-sort={-a.chosen[6]}>{pc(-a.chosen[6])}</td>
                    <td data-sort={perDay}>{perDay.toFixed(1)}</td>
                    <td data-sort={a.day[1]}>{a.day[1] === "none" ? "no limit" : a.day[1].replace("−", "")}</td>
                    <td data-sort={a.day[3]}>{a.day[3] === 100 ? "all of it" : `${a.day[3]}% of it`}</td>
                    <td>{a.v}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </ScrollBox>
        <p className="ps-foot">Bought at the option&apos;s price plus the bid/ask gap of that time, with today&apos;s Delta fees and GST. No borrowed money: the full premium is paid. The version name says which of the ten first strategies it comes from (F), the round (R) and its parent&apos;s place (P). Test results corrected on 29 Dec 2026: some old option prices had stood still in Delta&apos;s records, mostly from July 2023 to July 2024, and made 2024 look better than it was.</p>
      </GlassPanel>
      <div className="ps-chips" role="tablist" aria-label="Year of the monthly table">
        {YEARS.map((x) => (
          <button key={x.y} type="button" role="tab" aria-selected={year === x.y} className={`ps-chip${year === x.y ? " on" : ""}`} onClick={() => setYear(x.y)}>{x.say}</button>
        ))}
      </div>
      <GlassPanel title={`${year}, month by month`} note="each year starts with ₹10,00,000">
        <ScrollBox className="ps-scroll">
          <table className="ps-table">
            <thead><tr><th scope="col">Account</th><th scope="col">Whole year</th><th scope="col">Days won</th><th scope="col">Days lost</th><th scope="col">Average month</th>{MONTHS.map((m) => <th key={m} scope="col">{m}</th>)}</tr></thead>
            <tbody>
              {all.map((a) => {
                const p = yearOf(a, year), ms = a.m.slice(12 * k, 12 * k + 12), ds = a.d.slice(12 * k, 12 * k + 12);
                return (
                  <tr key={a.id}>
                    <td data-sort={a.id}><b>{a.id}</b></td>
                    <td className={tone(p[0])} data-sort={p[0]}>{money(p[0])}</td>
                    <td data-sort={p[1]}>{`${p[2]} (${share(p[1])})`}</td>
                    <td data-sort={p[3]}>{p[3]}</td>
                    <td className={tone(avg(ms))} data-sort={avg(ms)}>{pc(avg(ms))}</td>
                    {ms.map((x, i) => <td key={i} className={tone(x)} data-sort={x} title={`${MONTHS[i]} ${year}: ${ds[i][0]} days won, ${ds[i][1]} lost`}>{pc(x)}</td>)}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </ScrollBox>
        <p className="ps-foot">{`Average of the 50 in ${year}: ${money(Math.round(10 * avg(all.map((a) => yearOf(a, year)[0]))) / 10)} and ${share(avg(all.map((a) => yearOf(a, year)[1])))} winning days. ${50 - losers((a) => yearOf(a, year)[0])} of 50 ended the year with a profit. A day runs from midnight to midnight, India time.${year === 2024 ? " January to June 2024 were kept apart from the search; from July on it used every day." : ""}`}</p>
      </GlassPanel>
      <div className="ps-chips tbo-pick" role="tablist" aria-label="Account whose rules to show">
        {all.map((a, i) => (
          <button key={a.id} type="button" role="tab" aria-selected={n === i} aria-label={a.id} className={`ps-chip${n === i ? " on" : ""}`} onClick={() => setN(i)}>{a.id.slice(4)}</button>
        ))}
      </div>
      <GlassPanel title={`Rules inside ${one.id}`} note="India time; a day runs from 05:30">
        <p className="tbo-p">{`The account stops for the day once it is ${one.day[0].replace("+", "")} up${one.day[1] === "none" ? "" : ` or ${one.day[1].replace("−", "")} down`}. ${one.day[2] === "yes" ? "It sells everything before midnight." : "It may hold an option over midnight."} Each rule works on its own signal and buys an option with its share of the account. A signal up buys a call, a signal down buys a put. An option is sold at the first of its exits, and 30 minutes before its expiry unless the rule says otherwise.`}</p>
        <ScrollBox className="ps-scroll">
          <table className="ps-table tbo-rules">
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
              {one.rules.map(([r, part], i) => {
                const [name, chart, signal, buys, when, option, sells] = file.rules[r];
                return (
                  <tr key={`${n}-${i}`}>
                    <td data-sort={i + 1}>{i + 1}</td>
                    <td><b>{name}</b></td>
                    <td data-sort={part}>{`${part}%`}</td>
                    <td>{chart}</td>
                    <td className="tbo-w">{signal}</td>
                    <td>{buys}</td>
                    <td className="tbo-w">{when}</td>
                    <td className="tbo-w">{option}</td>
                    <td className="tbo-w tbo-x">{sells}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </ScrollBox>
      </GlassPanel>
      <style jsx global>{`
        .tbo-p { font-size: 13px; line-height: 1.6; color: var(--text-muted); margin: 0 0 8px; }
        .tbo-notes { margin: 0 0 12px; padding: 0; list-style-position: inside; font-size: 12px; line-height: 1.55; color: var(--text-muted); }
        .tbo > .ps-chips { margin-top: 14px; }
        .tbo-pick .ps-chip { min-width: 40px; justify-content: center; }
        .tbo-rules td { vertical-align: top; }
        .tbo-rules td.tbo-w { white-space: normal; min-width: 200px; line-height: 1.45; text-align: left; }
        .tbo-rules td.tbo-x { min-width: 380px; }
      `}</style>
    </div>
  );
}
