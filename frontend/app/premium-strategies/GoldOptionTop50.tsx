"use client";

// Top 50 gold option buyers (29 Dec 2026, the owner's ask): the first fifty accounts of the study "every day in profit" with gold options on Delta.
// Their paper accounts (source gold_option_top50, premium-paper-service/gold_options50) show on the live board above this; here are each one's results
// in the study, on the years it was searched on and on prices it had not seen, and the rules inside it. Data: ./goldOptionTop50Data.ts. Paper only:
// nothing here can place an order. board="r50": the first twenty of them again, under the tab "Top Graded Strategies: Gold Options Scalping, Round 50";
// board="r70": the ten best after round 70 (30 Dec 2026), accounts of their own (source gold_option_r70, gold_options70), data ./goldOptionR70Data.ts;
// board="r246": the twenty best after round 246 (30 Dec 2026, source gold_option_r246, gold_options246), data ./goldOptionR246Data.ts, searched on 2025-26;
// board="r266": the twenty best after round 266 of the same search (31 Dec 2026, source gold_option_r266, gold_options266), data ./goldOptionR266Data.ts.
import { useMemo, useRef, useState, type ReactNode } from "react";
import GlassPanel from "../../components/GlassPanel";
import { ScrollBox } from "../../components/TopScrollbar";
import { inr, istTime, tone } from "./format";
import type { Summary } from "./PaperDesk";
import { GR246_ACCOUNTS, GR246_PARTS } from "./goldOptionR246Data";
import { GR246, GR246_START } from "./goldOptionR246Start";
import { GR266_ACCOUNTS, GR266_PARTS } from "./goldOptionR266Data";
import { GR266, GR266_START } from "./goldOptionR266Start";
import { GR70_ACCOUNTS, GR70_PARTS } from "./goldOptionR70Data";
import { GR70, GR70_START } from "./goldOptionR70Start";
import { GOB_ACCOUNTS, GOB_PARTS, type GobPart, type GobResult } from "./goldOptionTop50Data";
import { GOB, GOB20_IDS, GOB_START } from "./goldOptionTop50Start";

const CAPITAL = 1_000_000;
const COLUMNS = ["Rule", "Signal", "Buys", "Only when", "Option", "Sells at the first of these"];
const pc = (x: number, d = 1) => `${x > 0 ? "+" : x < 0 ? "−" : ""}${Math.abs(x).toLocaleString("en-IN", { minimumFractionDigits: d, maximumFractionDigits: d })}%`;
const money = (x: number, capital: number, d = 1) => `${inr(x)} (${pc((x / capital) * 100, d)})`;
type Period = 3 | 4 | 5;
type Accounts = typeof GOB_ACCOUNTS;
const TOP20 = GOB_ACCOUNTS.filter((a) => GOB20_IDS.has(a[0]));
const sum = (all: Accounts, k: Period, f: (r: GobResult) => number) => all.reduce((n, a) => n + f(a[k]), 0);
type Columns = [Period, string, string][];
const PERIODS: Columns = [
  [3, "2023 and 2024", "picked on these years"], [4, "2025", "not seen by the search"], [5, "Delta's own prices", "24 Jul – 18 Dec 2026, not seen"],
];
const lost = (k: Period) => GOB_ACCOUNTS.filter((a) => a[k][0] < 0).length;
const idsOf = (all: Accounts, ok: (a: Accounts[number]) => boolean) => all.filter(ok).map((a) => a[0]);
const both = (all: Accounts) => idsOf(all, (a) => a[4][0] > 0 && a[5][0] > 0);
/** "1 of the 20 made a profit (GOB-11)" */
const made = (all: Accounts, k: Period) => { const won = idsOf(all, (a) => a[k][0] > 0); return `${won.length || "none"} of the ${all.length} made a profit${won.length ? ` (${won.join(", ")})` : ""}`; };
const fitted = (all: Accounts) => `The search saw 2023 and 2024, so the returns of those years are fitted to the past, and their option prices are calculated. In 2025, ${made(all, 4)}. At Delta's real prices from 24 July to 18 December 2026, ${made(all, 5)}. ${both(all).join(", ") || "None"} made money in both.`;

/** lead: what these accounts are; first: notes before the others; proven, lose: what follows "Not proven." and "one lost day cost as much as"; days: the note
 *  on won and lost days in place of that one; periods: the result columns; side: the period of the last two columns and its name. */
type Board = {
  all: Accounts; parts: GobPart[]; source: string; start: string; few: string; lead: string; first?: ReactNode; proven: string; lose?: string; days?: ReactNode;
  periods?: Columns; side?: [Period, string];
};
const BOARDS: Record<"top50" | "r50" | "r70" | "r246" | "r266", Board> = {
  top50: {
    all: GOB_ACCOUNTS, parts: GOB_PARTS, source: GOB, start: GOB_START, few: "fifty",
    lead: "These are the first fifty accounts of the search for gold option buying with a profit on every trading day (28 Dec 2026).",
    proven: `They were picked as the best of 25 lakh versions on 2023 and 2024, so those returns are fitted to the past. ${lost(4)} of the fifty lost money in 2025 and ${lost(5)} at Delta's own prices of 2026. Only ${both(GOB_ACCOUNTS).join(", ")} made money in both.`,
    lose: "nine won days. At the prices the desk recorded from 14 to 28 December they won 83% of their days, yet lost ₹11.8 lakh together, almost all of it on 23 December.",
  },
  r50: {
    all: TOP20, parts: GOB_PARTS, source: GOB, start: GOB_START, few: "twenty",
    lead: "These are the 20 highest scores after round 50 of the search for gold option buying with a profit on every trading day (28 Dec 2026), at most one from each of its 100 lines.",
    first: <li><b>{`The same accounts as ${TOP20[0][0]} to ${TOP20[TOP20.length - 1][0]}`}</b>{" in the tab Top 50 gold option buyers, shown here as well. Nothing is counted twice."}</li>,
    proven: fitted(TOP20),
    lose: "nine won days. At the prices the desk recorded from 14 to 28 December they won 86% of their days, yet lost ₹4.5 lakh together (2.3% of their money): 23 December alone cost ₹5.35 lakh (2.7%).",
  },
  r70: {
    all: GR70_ACCOUNTS, parts: GR70_PARTS, source: GR70, start: GR70_START, few: "ten",
    lead: "These are the 10 highest scores after round 70 of the search for gold option buying with a profit on every trading day (30 Dec 2026), at most one from each of its 100 lines.",
    first: <li><b>Twenty more rounds did not help.</b>{" In 2025, which the search had not seen, the middle account of these ten lost ₹1.81 lakh (18.1%); the middle one of round 50's ten lost ₹0.90 lakh (9.0%)."}</li>,
    proven: fitted(GR70_ACCOUNTS),
    lose: "eleven won days. At the prices the desk recorded from 14 to 28 December they won 86% of their days, yet lost ₹1.41 lakh together (1.4% of their money): 23 December alone cost ₹1.84 lakh (1.8%).",
  },
  r246: {
    all: GR246_ACCOUNTS, parts: GR246_PARTS, source: GR246, start: GR246_START, few: "twenty",
    periods: [[4, "2025", "picked on these years"], [5, "2026 to 24 Dec", "picked on these years"], [3, "2023 and 2024", "not used by rounds 227 to 246"]],
    side: [3, "2023 and 2024"],
    lead: "These are the 20 highest scores after round 246 of the gold option search (30 Dec 2026), at most one from each of its 100 lines. Rounds 227 to 246 looked for big winning days and small losing days, with 10% of the account on every trading day as the goal.",
    proven: "The search saw 2025 and 2026, so the returns of those years are fitted to the past. Even there the average day brought 1.2% to 1.7% of the account, not 10%. In 2023 and 2024, which rounds 227 to 246 did not use, all 20 made a profit, but nearly all of it in 2024; in 2023 only 10 of the 20 did. That is no clean test either: these strategies descend from rounds 1 to 70, which were picked on those two years.",
    days: <li><b>Deep falls are possible.</b>{" In 2025 and 2026 the accounts won 65% of their days, and a won day brought twice what a lost day cost. In 2023 and 2024 they won only 44% of their days, and at the worst moment they were 16% to 75% below their highest point."}</li>,
  },
  r266: {
    all: GR266_ACCOUNTS, parts: GR266_PARTS, source: GR266, start: GR266_START, few: "twenty",
    periods: [[4, "2025", "picked on these years"], [5, "2026 to 24 Dec", "picked on these years"], [3, "2023 and 2024", "not used by rounds 227 to 266"]],
    side: [3, "2023 and 2024"],
    lead: "These are the 20 highest scores after round 266 of the gold option search (30 Dec 2026), at most one from each of its 100 lines. Rounds 227 to 266 looked for big winning days and small losing days, with 10% of the account on every trading day as the goal.",
    first: <li><b>Close relatives of round 246.</b>{" All 20 are new versions, but 11 of them come from the same lines as accounts of round 246, so the two boards will often win and lose on the same days."}</li>,
    proven: "The search saw 2025 and 2026, so the returns of those years are fitted to the past. Even there the average day brought 1.4% to 1.7% of the account, not 10%. In 2023 and 2024, which rounds 227 to 266 did not use, all 20 made a profit, but nine tenths of it in 2024; in 2023 only 14 of the 20 did. That is no clean test either: these strategies descend from rounds 1 to 70, which were picked on those two years.",
    days: <li><b>Deep falls are possible.</b>{" In 2025 and 2026 the accounts won 65% of their days, and a won day brought twice what a lost day cost. In 2023 and 2024 they won only 43% of their days, and at the worst moment they were 14% to 57% below their highest point."}</li>,
  },
};

function Result({ r }: { r: GobResult }) {
  const [net, won, gone] = r;
  return (
    <td className={tone(net)} data-sort={net}>
      <b>{money(net, CAPITAL)}</b>
      <span className="gob-sub">{`${won.toLocaleString("en-IN")} of ${(won + gone).toLocaleString("en-IN")} days won (${Math.round((100 * won) / (won + gone))}%)`}</span>
    </td>
  );
}

export default function GoldOptionTop50({ summary, board = "top50" }: { summary: Summary | null; board?: keyof typeof BOARDS }) {
  const { all, parts, source, start, few, lead, first, proven, lose, days, periods = PERIODS, side = [4, "2025"] } = BOARDS[board];
  const [n, setN] = useState(0);
  const rules = useRef<HTMLDivElement>(null);
  const live = useMemo(() => new Map((summary?.accounts ?? []).filter((a) => a.source === source).map((a) => [a.id, a])), [summary, source]);
  const one = all[n];
  const open = (i: number) => {
    setN(i);
    rules.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  };
  return (
    <div className="gob">
      <GlassPanel title={`Backtest of the ${few} accounts`} note="gold options on Delta · ₹10,00,000 each">
        <p className="gob-p">{`${lead} Each runs up to five rules, pays at most ₹50,000 for a trade and sells before gold's day ends. Paper trading from ${istTime(Date.parse(start) / 1000)} IST.`}</p>
        <ul className="gob-notes">
          <li><b>Not proven.</b>{` ${proven}`}</li>
          {first}
          {days ?? <li><b>They win most days and still lose money.</b>{` They take small profits: in 2025 one lost day cost as much as ${lose}`}</li>}
          <li>{"Delta has had gold options only since 24 July 2026. The option prices before that are worked out from gold's real prices."}</li>
          <li>{"The paper accounts buy at Delta's ask, sell at the bid and pay its fees with tax. The desk works them out every five minutes, so a trade shows here 3 to 8 minutes late."}</li>
          <li>{`The ${few} share many rules, so they often win and lose on the same days.`}</li>
          <li>Paper only: these accounts place no real orders.</li>
        </ul>
        <ScrollBox className="ps-scroll">
          <table className="ps-table gob-tbl">
            <thead>
              <tr>
                <th scope="col">Account</th>
                <th scope="col">Paper profit now</th>
                {periods.map(([k, a, b]) => <th key={k} scope="col">{a}<span className="gob-sub">{b}</span></th>)}
                <th scope="col">{`Worst fall in ${side[1]}`}</th>
                <th scope="col">{`Trades in ${side[1]}`}</th>
              </tr>
            </thead>
            <tbody>
              {all.map((a, i) => {
                const acct = live.get(a[0]);
                const pnl = acct ? acct.equity - acct.capital : 0;
                return (
                  <tr key={a[0]}>
                    <td className="gob-w" data-sort={i + 1}>
                      <button type="button" className="gob-id" title={`Show the rules inside ${a[0]}`} onClick={() => open(i)}>{a[0]}</button>
                      <span className="gob-sub">{a[1]}</span>
                    </td>
                    <td className={tone(Math.round(pnl))} data-sort={pnl}>
                      {acct ? <b>{money(pnl, acct.capital, 2)}</b> : "not started"}
                      {acct && <span className="gob-sub">{`${acct.closed} trade${acct.closed === 1 ? "" : "s"} closed${acct.open ? `, ${acct.open} open` : ""}`}</span>}
                    </td>
                    {periods.map(([k]) => <Result key={k} r={a[k]} />)}
                    <td className="ps-neg" data-sort={a[side[0]][5]}>{pc(a[side[0]][5])}</td>
                    <td data-sort={a[side[0]][4]}>{a[side[0]][4].toLocaleString("en-IN")}</td>
                  </tr>
                );
              })}
            </tbody>
            <tfoot>
              <tr>
                <th scope="row">Average account</th>
                <td />
                {periods.map(([k]) => (
                  <Result key={k} r={[sum(all, k, (r) => r[0]) / all.length, sum(all, k, (r) => r[1]), sum(all, k, (r) => r[2]), 0, 0, 0]} />
                ))}
                <td />
                <td />
              </tr>
            </tfoot>
          </table>
        </ScrollBox>
        <p className="ps-foot">After Delta&apos;s fees with GST and an estimated bid/ask gap. No borrowed money: the full price of an option is paid.</p>
      </GlassPanel>
      <div ref={rules} className="gob-rules">
        <GlassPanel title={`Rules inside ${one[0]}`} note="times are India time">
          <label className="gob-pick">
            {"Account "}
            <select value={n} onChange={(e) => setN(Number(e.target.value))}>
              {all.map((a, i) => <option key={a[0]} value={i}>{a[0]}</option>)}
            </select>
          </label>
          <p className="gob-p"><b>{"The account's own limits: "}</b>{`${one[2]}. If several rules want to buy, the earlier signal goes first.`}</p>
          <ScrollBox className="ps-scroll">
            <table className="ps-table gob-tbl gob-parts">
              <thead>
                <tr>
                  <th scope="col">#</th>
                  {COLUMNS.map((c) => <th key={c} scope="col" className="gob-l">{c}</th>)}
                </tr>
              </thead>
              <tbody>
                {one[6].map((p, i) => (
                  <tr key={`${n}-${i}`}>
                    <td>{i + 1}</td>
                    <td className="gob-w"><b>{parts[p][0]}</b></td>
                    {parts[p].slice(1).map((x, j) => <td key={j} className="gob-w">{x}</td>)}
                  </tr>
                ))}
              </tbody>
            </table>
          </ScrollBox>
          <p className="ps-foot">{"A day range is how far gold moves on an average day, taken over the last 14 days. A usual move is how far gold typically goes until the option expires, read from the option prices. Gold's day runs from 04:30 to 03:30 IST in winter; an option that expires that day is sold by 21:00. One Delta contract is 0.001 ounce of gold; the board shows sizes in ounces."}</p>
        </GlassPanel>
      </div>
      <style jsx global>{`
        .gob-p { font-size: 13px; line-height: 1.6; color: var(--text-muted); margin: 0; padding: 12px 20px 8px; }
        .gob-p b, .gob-notes b { color: var(--text); }
        .gob-notes { margin: 0; padding: 0 20px 10px 38px; list-style: disc; font-size: 12px; line-height: 1.55; color: var(--text-muted); }
        .gob .ps-foot { margin: 0; padding: 10px 20px 16px; }
        .gob-tbl td, .gob-tbl tfoot th { vertical-align: top; }
        .gob-tbl thead th { white-space: normal; vertical-align: bottom; }
        .gob-tbl th:first-child, .gob-tbl td:first-child { padding-left: 20px; }
        .gob-tbl th.gob-l { text-align: left; }
        .gob-tbl td.gob-w { white-space: normal; min-width: 210px; line-height: 1.45; text-align: left; }
        .gob-parts td.gob-w { min-width: 110px; }
        .gob-parts td.gob-w:nth-child(5) { min-width: 190px; }
        .gob-parts td.gob-w:nth-child(7) { min-width: 250px; }
        .gob-tbl .gob-sub { display: block; font-size: 10.5px; font-weight: 400; color: var(--text-muted); }
        .gob-id { padding: 0; border: 0; background: none; color: inherit; font: inherit; font-weight: 700; text-decoration: underline; text-underline-offset: 3px; cursor: pointer; }
        .gob-rules { scroll-margin-top: 80px; }
        .gob-pick { display: block; margin: 0; padding: 12px 20px 0; font-size: 12px; color: var(--text-muted); }
        .gob-pick select { margin-left: 4px; padding: 4px 8px; border: 1px solid var(--panel-border); border-radius: 6px; background: var(--panel); color: var(--text); font: inherit; }
      `}</style>
    </div>
  );
}
