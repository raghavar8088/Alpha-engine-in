"use client";

// Momentum in the NIFTY 500 (1 Jan 2027, the owner: "extract the strategies properly and backtest it", then "yes, put all four strategies on paper"): the five strategies of
// the video "How to Find Your Trading Edge in 2027", each with a paper account of ₹10,00,000 that is changed once a month. First the five against each other and against
// NIFTY 500, then the chosen one: its value in the range the test calls normal, what is booked next, its shares, today's list, the months, every trade and the rule.
// An evening job on the server makes the lists and books the accounts (premium-paper-service/momentum5_job); the desk passes its result on as
// status.momentum_nifty500 (momentum_nifty500.page). Paper only: nothing here can place an order.
import { useMemo, useState } from "react";
import GlassPanel from "../../components/GlassPanel";
import LongBody from "../../components/leaderboard/LongBody";
import { rupees, tone } from "./format";
import type { Summary } from "./PaperDesk";
import { MOM5_BAND, MOM5_FACTS, MOM5_INDEX, MOM5_TEST } from "./momentum5Data";
import { Chart, CopyList, Gain, Holdings, Months, Orders, S20Style, Share, Trades, both, count, date, longDate, pc, rs2, type Done, type Hold, type Month, type Order, type Page as Book } from "./Strongest20";

type Acc = {
  rule: string; places: number; running: boolean; final: boolean; due: { trade: string; list: string } | null; cash: number; costs: number; off: number | null;
  /** one number for each of the page's days: the account, and the cash in it */
  value: number[]; idle: number[];
  list: [name: string, rsi: number, strength: number | null, high: number, close: number, have: number][];
  orders: [side: string, name: string, n: number, price: number, why: string][];
  hold: [name: string, n: number, since: string, avg: number, price: number, paid: number, got: number, value: number, profit: number, pct: number, place: number | null, rsi: number, waits: number][];
  months: [month: string, value: number, profit: number, pct: number, index: number, open: number][];
  done: [name: string, since: string, day: string, days: number, paid: number, got: number, profit: number, pct: number][];
  done_all: Book["done_all"]; trades: Book["trades"]; trades_all: number; notes: Book["notes"]; skipped: [day: string, name: string, why: string][];
};
type Page = {
  day: string; start: string; first: string; list0: string; sessions: number; money: number; checked: string; problem: string | null; next: { list: string; trade: string };
  members: { day: string; count: number }; warn: string[]; days: string[]; index: number[]; names: Record<string, string>; accounts: Record<string, Acc>;
};

const STRENGTH = "Strength is the average gain over 2 weeks, 1 month, 3 months and 6 months.";
const FIVE: { id: string; name: string; short: string; sold: string; steps: string[] }[] = [
  { id: "M500-01", name: "RSI only", short: "every share with a monthly RSI above 70, until it falls under 60", sold: "A share is sold when its monthly RSI is under 60 at a month's end or it has left the NIFTY 500.",
    steps: ["Buy every share whose monthly RSI (14) is above 70.", "Keep it while that RSI is 60 or more and the share is still in the NIFTY 500."] },
  { id: "M500-02", name: "Strongest 10", short: "the ten shares that rose most in the last weeks and months", sold: "A share is sold when it is no longer among the 10 strongest on a new list.",
    steps: [STRENGTH, "The 10 strongest shares are the list."] },
  { id: "M500-03", name: "Strongest 10 + RSI", short: "the ten strongest with a monthly RSI above 70", sold: "A share is sold when it is not on a new list any more.",
    steps: ["Take only shares whose monthly RSI (14) is above 70; a share the account holds may stay from 60.", `Of these, the 10 strongest are the list. ${STRENGTH}`] },
  { id: "M500-04", name: "Full system", short: "the same, and the price at most 10% under its 52-week high", sold: "A share is sold when it is not on a new list any more.",
    steps: ["Take only shares whose monthly RSI (14) is above 70; a share the account holds may stay from 60.", "Of these, only shares at most 10% under their highest price of the last 52 weeks.", `Of these, the 10 strongest are the list. ${STRENGTH}`] },
  { id: "M500-05", name: "Full system, held longer", short: "bought like the full system, kept until the monthly RSI falls under 60", sold: "A share is sold only when its monthly RSI is under 60 at a month's end.",
    steps: ["Keep every share until its monthly RSI (14) is under 60, also when it has left the index or is far from its high.", `Free places go to the strongest shares with an RSI above 70 and a price at most 10% under the 52-week high. ${STRENGTH}`, "At most 10 shares."] },
];
const part = (a: Acc) => (a.places ? `1/${a.places} of the account` : "the same part of the account, as many parts as there are shares on the list");

/** The deepest fall from a high so far, in %. */
function deepest(v: number[]) {
  let top = v[0], low = 0;
  for (const x of v) { top = Math.max(top, x); low = Math.min(low, x / top - 1); }
  return 100 * low;
}

/** The five and NIFTY 500, side by side. */
function Compare({ p, id, pick }: { p: Page; id: string; pick: (id: string) => void }) {
  const run = p.sessions > 0, M = p.money, end = p.days.length - 1, ix = p.index[end];
  const rows = FIVE.filter((f) => p.accounts[f.id]).map((f) => ({ ...f, a: p.accounts[f.id] }));
  const most = Math.max(...rows.map((r) => Math.abs(r.a.value[end] - M)), Math.abs(ix - M), 1);
  const points = (v: number) => (100 * (v - ix)) / M;
  return (
    <GlassPanel title="Five strategies, ₹10,00,000 of paper money each" note={run ? `at the close of ${date(p.day)}, after costs` : `first purchases on ${longDate(p.first)}`}>
      <p className="s20-p">
        {"From the video “How to Find Your Trading Edge in 2027” (Saketh Ramakrishna). All five buy shares of the NIFTY 500 and change them once a month: no borrowed money, no stop-loss. "}
        {run ? "" : `The first lists are of ${longDate(p.list0)}. `}{"Click a name to see its shares and trades below."}
      </p>
      <div className="ps-scroll">
        <table className="ps-table m5-cmp">
          <thead>
            <tr><th className="s20-l">Strategy</th><th>Profit or loss</th><th>Value now</th><th>Against NIFTY 500</th><th>Shares</th><th>Cash</th><th>Deepest fall so far</th><th>Test 2017 to 2026, a year</th><th>Deepest fall in the test</th></tr>
          </thead>
          <tbody>
            {rows.map(({ id: i, name, short, a }) => {
              const v = a.value[end], t = MOM5_TEST[i], buys = a.orders.filter((o) => o[0] === "BUY").length, diff = Number(points(v).toFixed(1));
              return (
                <tr key={i} className={i === id ? "m5-on" : undefined}>
                  <td className="ps-name s20-l m5-name"><button type="button" aria-pressed={i === id} onClick={() => pick(i)}>{name}</button><div className="pd-sub">{short}</div></td>
                  <Gain rs={v - M} p={100 * (v / M - 1)} most={most} /><td data-sort={v}>{rupees(v)}</td>
                  <td data-sort={diff} className={run ? tone(diff) : ""}>{run ? `${pc(diff).replace("%", "")} points` : "—"}</td>
                  <td data-sort={a.hold.length || buys}>{a.running ? grouped(a.hold.length) : `${buys} to buy`}</td><td>{rupees(a.cash)}</td><td data-sort={deepest(a.value)}>{run ? pc(deepest(a.value)) : "—"}</td>
                  <td data-sort={t.year}>{pc(t.year)}</td><td data-sort={t.fall}>{pc(t.fall)}</td>
                </tr>
              );
            })}
            <tr className="m5-ix">
              <td className="ps-name s20-l">NIFTY 500 with dividends<div className="pd-sub">the same money in the whole index</div></td>
              <Gain rs={ix - M} p={100 * (ix / M - 1)} most={most} /><td data-sort={ix}>{rupees(ix)}</td><td>—</td><td>500</td><td>—</td><td data-sort={deepest(p.index)}>{run ? pc(deepest(p.index)) : "—"}</td>
              <td data-sort={MOM5_INDEX.year}>{pc(MOM5_INDEX.year)}</td><td data-sort={MOM5_INDEX.fall}>{pc(MOM5_INDEX.fall)}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p className="ps-foot"><b>None is proven.</b>{" The rules were made with the test years in view, so the real results will probably be lower. Five at once: the best of them is partly luck. First fair judgement: 31 December 2027."}</p>
    </GlassPanel>
  );
}
const grouped = (n: number) => n.toLocaleString("en-IN");

function List({ p, a }: { p: Page; a: Acc }) {
  const byRsi = a.rule === "rsi", most = Math.max(...a.list.map((r) => r[2] ?? 0), 0.01), rows = a.list.map((r, i) => [r, i] as const);
  const bar = (w: number) => <span className="s20-bar"><i style={{ width: `${Math.min(100, Math.max(2, w))}%` }} /></span>;
  return (
    <GlassPanel title={a.final ? `The list of ${date(p.day)} (${a.list.length})` : `The shares that pass today (${a.list.length})`} note={a.final ? "made after the close" : `a preview from the close of ${date(p.day)}`}>
      <div className="s20-row">
        <p className="s20-p">
          {a.final && a.due ? `These shares are held from ${longDate(a.due.trade)} on. ` : `The next real list is made after the close of ${longDate(p.next.list)} and booked on ${longDate(p.next.trade)}. `}
          {`RSI is the 14-month RSI, as on a monthly chart. ${STRENGTH}`}
        </p>
        {a.list.length > 0 && <CopyList rows={a.list.map((r) => ({ name: r[0] }))} label={`Copy the ${a.list.length} for TradingView`} />}
      </div>
      {a.list.length ? (
        <div className="ps-scroll">
          <table className="ps-table">
            <thead><tr><th>#</th><th className="s20-l">Share</th><th className={byRsi ? "s20-l" : ""}>Monthly RSI</th><th className={byRsi ? "" : "s20-l"}>Strength</th><th>From the 52-week high</th><th>Price</th><th>In the account</th></tr></thead>
            <LongBody rows={rows} of={a.rule}>
              {([[name, rsi, strength, high, close, have], i]) => (
                <tr key={name}>
                  <td data-sort={i + 1}>{`No. ${i + 1}`}</td><Share name={name} company={p.names[name] ?? name} />
                  <td className={byRsi ? "s20-l" : ""} data-sort={rsi}>{byRsi && bar(rsi)}{byRsi ? <b>{rsi.toFixed(1)}</b> : rsi.toFixed(1)}</td>
                  <td className={byRsi ? "" : "s20-l"} data-sort={strength ?? ""}>{!byRsi && bar((100 * (strength ?? 0)) / most)}{strength == null ? "—" : byRsi ? pc(strength) : <b>{pc(strength)}</b>}</td>
                  <td data-sort={high}>{pc(high)}</td><td>{rs2(close)}</td><td>{have ? "yes" : "no"}</td>
                </tr>
              )}
            </LongBody>
          </table>
        </div>
      ) : <p className="ps-foot">No share passes today. The money would wait in cash.</p>}
    </GlassPanel>
  );
}

export default function Momentum5({ summary, error, onBoard }: { summary: Summary | null; error: string | null; onBoard: () => void }) {
  const [id, setId] = useState(FIVE[0].id);
  const p = (summary?.status as { momentum_nifty500?: Page } | undefined)?.momentum_nifty500;
  const a = p?.accounts[id], f = FIVE.find((x) => x.id === id) ?? FIVE[0];
  // the chosen account in the words of the tables of the 20 strongest shares
  const book = useMemo(() => {
    if (!p || !a) return null;
    const company = (n: string) => p.names[n] ?? n;
    return {
      value: p.days.map((d, i): Book["value"][number] => [d, a.value[i], p.index[i], 0, a.idle[i]]), running: a.running, sessions: p.sessions, money: p.money, start: p.start, day: p.day, next: { ...p.next, trade: a.due?.trade ?? p.next.trade },
      orders: a.orders.filter((o) => o[0] !== "NONE").map(([side, name, n, price, why]): Order => ({ side: side === "BUY" ? "BUY" : "SELL", name, company: company(name), n, price, why })),
      hold: a.hold.map(([name, n, since, avg, price, paid, got, value, profit, pct, place, , waits]): Hold => ({ name, company: company(name), n, since, avg, price, paid, got, value, profit, pct, place, waits: !!waits })),
      months: a.months.map(([month, value, profit, pct, index, open]): Month => ({ month, value, profit, pct, index, open: !!open })),
      done: a.done.map(([name, since, day, days, paid, got, profit, pct]): Done => ({ name, since, day, days, paid, got, profit, pct })),
      done_all: a.done_all, trades: a.trades, trades_all: a.trades_all, notes: a.notes, costs: a.costs,
    };
  }, [p, a]);
  if (!p || !a || !book) {
    return (
      <GlassPanel title="Momentum: 5 strategies">
        <p className={`ps-foot${error ? " ps-neg" : ""}`}>{error ?? (summary ? "The first result of the evening job is not here yet. The desk brings it within half an hour." : "Loading the accounts…")}</p>
      </GlassPanel>
    );
  }
  const run = p.sessions > 0, end = p.days.length - 1, v = a.value[end], M = p.money, out = a.orders.filter((o) => o[0] === "NONE");
  const skipped: [string, string][] = a.due ? out.map((o) => [o[1], o[4]]) : a.skipped.map((x) => [x[1], x[2]]);
  const whys = [...new Set(skipped.map((x) => x[1]))];
  return (
    <div className="s20 m5">
      {p.problem && (
        <div className="ps-banner" role="alert">
          <span className="ps-pill ps-pill-warn">Please look</span>
          <span>{`${p.problem}. The numbers below are those of ${date(p.day)}; the job tries again by itself.`}</span>
        </div>
      )}
      <Compare p={p} id={id} pick={setId} />

      <div className="ps-chips m5-chips" role="tablist" aria-label="The five strategies">
        {FIVE.map((x) => <button key={x.id} type="button" role="tab" aria-selected={x.id === id} className={`ps-chip${x.id === id ? " on" : ""}`} onClick={() => setId(x.id)}>{x.name}</button>)}
      </div>

      <GlassPanel title={run ? `${f.name}: the account against NIFTY 500` : `${f.name}: what is normal in the first 12 months`} note={run ? `since ${date(p.first)}, ${count(p.sessions, "session")}` : `the account and NIFTY 500 are drawn in from ${date(p.first)}`}>
        <p className="s20-p">
          {run && <><b className={tone(Math.round(v - M))}>{both(v - M, 100 * (v / M - 1))}</b>{`, NIFTY 500 ${pc(100 * (p.index[end] / M - 1))}. `}</>}
          {"The light area is the normal range of this strategy: in the test on 2017 to 2026, 8 of 10 results were inside it. A loss in the first months is normal too."}
        </p>
        <Chart p={book} range={MOM5_BAND[id]} name={f.name} others={FIVE.filter((x) => x.id !== id && p.accounts[x.id]).map((x) => ({ name: x.name, value: p.accounts[x.id].value }))} />
        {run && <p className="ps-foot">{`Deepest fall so far ${pc(deepest(a.value))}. In the test the deepest fall was ${pc(MOM5_TEST[id].fall)}; a deeper one would mean that something is wrong.`}</p>}
      </GlassPanel>

      {a.due && book.orders.length > 0 && <Orders p={book} />}
      {book.hold.length > 0 && <Holdings p={book} off="not on the list" leaves={f.sold} />}
      {skipped.length > 0 && (
        <p className="ps-foot s20-foot">{`On the list but ${a.due ? "probably not bought" : "not bought"}: ${whys.map((w) => `${skipped.filter((x) => x[1] === w).map((x) => x[0]).join(", ")} (${w})`).join("; ")}.`}</p>
      )}
      <List p={p} a={a} />
      {book.months.length > 0 && <Months p={book} />}
      <Trades p={book} />
      {(p.warn.length > 0 || a.off != null) && (
        <GlassPanel title="To check">
          <ul className="ps-list">
            {p.warn.map((w) => <li key={w}>{w}</li>)}
            {a.off != null && <li>{`The row on the board shows ${both(a.off, (100 * a.off) / M)} against this page: a finished trade there stays as it was recorded, while NSE's list brought a later payment.`}</li>}
          </ul>
        </GlassPanel>
      )}

      <GlassPanel title={`The rule: ${f.name}`} note="written down before the start, not changed while the account runs">
        <div className="s20-two">
          <ol>
            <li>Once a month, after the close of the last session: take the shares of the NIFTY 500, NSE&apos;s official list of that day.</li>
            {f.steps.map((x) => <li key={x}>{x}</li>)}
            <li>{`Next session, at the average price of that day: sell what is no longer on the list and bring every share on it to ${part(a)}. A change of less than 2% of that part is left alone.`}</li>
            <li>Between two lists nothing is sold. There is no stop-loss and no target.</li>
            <li>Costs: 0.25% of every purchase and sale, and ₹16 for each company sold. Dividends are added, before tax.</li>
          </ol>
          <div className="s20-facts">{MOM5_FACTS[id].map(([x, w]) => <div key={w}><b>{x}</b><span>{w}</span></div>)}</div>
        </div>
        <p className="s20-p s20-honest"><b>Not proven yet.</b>{" Judge it after 12 months, not after one good or bad month, and use no real money before that."}</p>
      </GlassPanel>

      <p className="ps-foot s20-foot">
        {`Newest prices from NSE: ${date(p.day)}. NSE's list of the NIFTY 500 of ${date(p.members.day)}, without its property trusts: ${count(p.members.count, "share")}. Last look: ${date(p.checked)}, ${p.checked.slice(11)} IST. The server looks by itself every evening, usually done between 18:00 and 20:00 IST. `}
        {"The same five accounts stand in the ranking with the other strategies: "}
        <button type="button" className="ps-chip" onClick={onBoard}>Indian Market › Equity daily</button>
      </p>
      <S20Style />
      <style jsx global>{`
        .m5 .m5-name { white-space: normal; min-width: 230px; max-width: 340px; }
        .m5 .m5-name button { padding: 0; border: 0; background: none; font: inherit; font-weight: 800; color: var(--brand); cursor: pointer; text-align: left; }
        .m5 .m5-name button:hover { text-decoration: underline; }
        .m5 .m5-name button:focus-visible { outline: 2px solid var(--brand); outline-offset: 2px; border-radius: 4px; }
        .m5 .ps-table tr.m5-on td { background: var(--brand-dim); }
        .m5 .ps-table tr.m5-ix td { border-top: 2px solid var(--panel-border); }
        .m5 .m5-chips { margin: 4px 0 0; }
        @media (max-width: 620px) {
          .m5 .m5-cmp th, .m5 .m5-cmp td { padding-left: 6px; padding-right: 6px; }
          .m5 .m5-cmp td.ps-name { white-space: normal; min-width: 0; width: 112px; }
          .m5 .m5-cmp .pd-sub { display: none; }
          .m5 .m5-cmp .s20-gain .b { min-width: 120px; }
        }
      `}</style>
    </div>
  );
}
