"use client";

// 20 strongest shares (27 Dec 2026, the owner: "move this paper account to your server and show it in your app under Premium Strategies", "create separate tab for this"):
// one paper account of ₹10,00,000 that holds the 20 strongest of NSE's 200 most traded shares and is changed once a month. First the account against NIFTY 500 with the
// range the test calls normal, then what is booked next, the shares it holds, today's list, the months and every trade, and the rule with what to expect from it.
// An evening job on the server makes the list and books the account (premium-paper-service/strongest_shares_job); the desk passes its result on as
// status.strongest_shares (strongest_shares.page). Paper only: nothing here can place an order.
// The chart and the tables also serve the five momentum accounts (Momentum5.tsx).
import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import GlassPanel from "../../components/GlassPanel";
import LongBody from "../../components/leaderboard/LongBody";
import { MONTHS, inr, pct, rupees, tone } from "./format";
import type { Summary } from "./PaperDesk";
import { STRONG_BAND, STRONG_DEEPEST, STRONG_TEST } from "./strongest20Data";

type Row = { name: string; company: string; close: number; score: number; above: number; month: number; traded: number; cap: number | null; flag: string | null; have: boolean };
export type Order = { name: string; company: string; side: "BUY" | "SELL"; n: number; price: number; why: string };
export type Hold = { name: string; company: string; n: number; since: string; avg: number; price: number; paid: number; got: number; value: number; profit: number; pct: number; place: number | null; waits: boolean };
export type Done = { name: string; since: string; day: string; days: number; paid: number; got: number; profit: number; pct: number };
export type Month = { month: string; value: number; profit: number; pct: number; index: number; open: boolean };
export type Page = {
  day: string; start: string; first: string; running: boolean; sessions: number; money: number; checked: string; problem: string | null; next: { list: string; trade: string };
  cash: number; costs: number; board_off: number | null; value: [day: string, account: number, n500: number, n50: number, cash: number][]; final: boolean; list: Row[]; orders: Order[];
  hold: Hold[]; done: Done[]; done_all: [count: number, won: number, profit: number]; months: Month[]; trades: [day: string, side: string, name: string, n: number, price: number, amount: number, cost: number, why: string][];
  trades_all: number; notes: [day: string, name: string, text: string, before: number, after: number, cash: number][]; warn: string[];
};

const FULL = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
const WEEK = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
const at0 = (iso: string) => new Date(`${iso.slice(0, 10)}T00:00:00Z`);
/** "2026-12-31" -> "31 Dec 2026" */
export const date = (iso: string) => { const d = at0(iso); return `${d.getUTCDate()} ${MONTHS[d.getUTCMonth()]} ${d.getUTCFullYear()}`; };
/** "2026-12-31" -> "Thursday 31 December 2026" */
export const longDate = (iso: string) => { const d = at0(iso); return `${WEEK[d.getUTCDay()]} ${d.getUTCDate()} ${FULL[d.getUTCMonth()]} ${d.getUTCFullYear()}`; };
const grouped = (x: number, d = 0) => Math.abs(x).toLocaleString("en-IN", { minimumFractionDigits: d, maximumFractionDigits: d });
/** A percentage, never "−0.0%". */
export const pc = (x: number, d = 1) => pct(Number(x.toFixed(d)) + 0, d);
export const rs2 = (x: number) => `₹${grouped(x, 2)}`;
const crore = (x: number) => `₹${grouped(x)} crore`;
export const count = (n: number, one: string, many = `${one}s`) => `${grouped(n)} ${n === 1 ? one : many}`;
/** "+₹12,345 (+1.2%)" */
export const both = (rs: number, p: number) => `${inr(rs)} (${pc(p)})`;

export type Band = [sessions: number, low: number, middle: number, high: number][];
/** The normal range after i sessions, between the written rows. */
function rangeAt(band: Band, i: number): [number, number, number] {
  let a = band[0];
  for (const b of band) {
    if (b[0] >= i) {
      const f = b[0] === a[0] ? 0 : (i - a[0]) / (b[0] - a[0]);
      return b[0] === i ? [b[1], b[2], b[3]] : [a[1] + f * (b[1] - a[1]), a[2] + f * (b[2] - a[2]), a[3] + f * (b[3] - a[3])];
    }
    a = b;
  }
  return [a[1], a[2], a[3]];
}

/** The account and NIFTY 500 in the normal range of the test; before the start the range alone. others: more accounts, as thin lines behind it. */
export function Chart({ p, range = STRONG_BAND, name = "Account", others = [] }: { p: Pick<Page, "value" | "running" | "sessions" | "money" | "start">; range?: Band; name?: string;
  others?: { name: string; value: number[] }[] }) {
  const normal = (i: number) => rangeAt(range, i);
  const box = useRef<HTMLDivElement>(null);
  const [W, setW] = useState(960);
  const [at, setAt] = useState<number | null>(null);
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setW(Math.max(300, Math.round(el.clientWidth))));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  const V = p.value, run = p.running && p.sessions > 0, M = p.money, small = W < 620;
  const n = run ? Math.min(504, Math.max(63, Math.ceil(p.sessions * 1.15))) : 248;
  const H = small ? 260 : 330, L = 66, R = small ? 14 : 122, T = 14, B = 32;
  const band: [number, number, number, number][] = range.filter((b) => b[0] < n).map((b) => [b[0], b[1], b[2], b[3]]);
  band.push([n, ...normal(n)]);
  const rupee = (x: number) => M * (1 + x / 100);
  const all = [M, ...band.flatMap((b) => [rupee(b[1]), rupee(b[3])]), ...(run ? [...V.flatMap((v) => [v[1], v[2]]), ...others.flatMap((o) => o.value)] : [])];
  const step = [25e3, 5e4, 1e5, 2e5, 25e4, 5e5, 1e6].find((z) => (Math.max(...all) - Math.min(...all)) / z <= 6) ?? 2e6;
  const lo = Math.floor(Math.min(...all) / step) * step, hi = Math.ceil(Math.max(...all) / step) * step;
  const X = (i: number) => L + ((W - L - R) * i) / n;
  const Y = (v: number) => T + ((H - T - B) * (hi - v)) / (hi - lo);
  const line = (pts: [number, number][]) => pts.map(([x, y], i) => `${i ? "L" : "M"}${x.toFixed(1)},${y.toFixed(1)}`).join("");
  const grid: number[] = [];
  for (let v = lo; v <= hi + 1; v += step) grid.push(v);
  const ticks: [number, string][] = [];
  if (run) {
    let before = V[0][0].slice(0, 7);
    V.forEach((v, i) => {
      const m = v[0].slice(0, 7), k = parseInt(m.slice(5), 10) - 1;
      if (m !== before && (V.length < 150 || k % 3 === 0)) ticks.push([i, `${MONTHS[k]}${k === 0 ? ` ${m.slice(0, 4)}` : ""}`]);
      before = m;
    });
  } else {
    for (let m = 0; m <= 12; m += small ? 6 : 2) ticks.push([Math.min(n, m * 20.667), m ? `${m} months` : "Start"]);
  }
  const end = V.length - 1, now = V[end];
  let ya = Y(now[1]), yb = Y(now[2]);
  if (Math.abs(ya - yb) < 34) { const m = (ya + yb) / 2, u = ya <= yb ? -1 : 1; ya = m + 17 * u; yb = m - 17 * u; }
  const pick = (i: number) => setAt(Math.max(0, Math.min(run ? end : n, i)));
  const keys = (e: KeyboardEvent) => {
    const d = e.key === "ArrowLeft" ? -1 : e.key === "ArrowRight" ? 1 : 0;
    if (d) { e.preventDefault(); pick((at ?? (run ? end : n)) + d); }
  };
  const label = (x: number, y: number, a: string, b: string, key: string) => (
    <text key={key} x={x + 10} y={y + 4} className="s20-label">{a}<tspan x={x + 10} dy={15} className="s20-tick">{b}</tspan></text>
  );
  const tipX = at == null ? 0 : X(at);
  const nr = at == null ? null : normal(at);
  return (
    <>
      <div className="s20-legend">
        {run && <span><i />{name}</span>}
        {run && <span><i className="g" />NIFTY 500 with dividends</span>}
        {run && others.length > 0 && <span><i className="o" />The other {others.length}</span>}
        <span><i className="w" />Normal range, 8 of 10 times</span>
        <span><i className="m" />Middle of the test</span>
      </div>
      <div className="s20-chart" ref={box}>
        <svg viewBox={`0 0 ${W} ${H}`} width={W} height={H} role="img" tabIndex={0}
          aria-label={run ? `The account at ${rupees(now[1])}, NIFTY 500 at ${rupees(now[2])}, from ${rupees(M)} on ${date(p.start)}` : "The normal range of the result in the first 12 months"}
          onPointerMove={(e) => { const r = e.currentTarget.getBoundingClientRect(); pick(Math.round((((e.clientX - r.left) * W) / r.width - L) / (W - L - R) * n)); }}
          onPointerLeave={() => setAt(null)} onFocus={() => pick(run ? end : n)} onBlur={() => setAt(null)} onKeyDown={keys}>
          {grid.map((v) => (
            <g key={v}>
              <line x1={L} x2={W - R} y1={Y(v)} y2={Y(v)} className={v === M ? "s20-base" : "s20-grid"} />
              <text x={L - 9} y={Y(v) + 4} textAnchor="end" className="s20-tick">{`₹${grouped(v / 1e5, step < 1e5 ? (step % 1e5 === 25e3 ? 2 : 1) : 0)} lakh`}</text>
            </g>
          ))}
          {ticks.map(([i, x]) => <text key={`${i}`} x={X(i)} y={H - 9} textAnchor={X(i) > W - 40 ? "end" : "middle"} className="s20-tick">{x}</text>)}
          <path d={`${line(band.map((b) => [X(b[0]), Y(rupee(b[3]))]))}${line([...band].reverse().map((b) => [X(b[0]), Y(rupee(b[1]))])).replace("M", "L")}Z`} className="s20-band" />
          <path d={line(band.map((b) => [X(b[0]), Y(rupee(b[2]))]))} className="s20-mid" />
          {run ? (
            <>
              {others.map((o) => <path key={o.name} d={line(o.value.map((v, i) => [X(i), Y(v)]))} className="s20-line o" />)}
              <path d={line(V.map((v, i) => [X(i), Y(v[2])]))} className="s20-line g" />
              <path d={line(V.map((v, i) => [X(i), Y(v[1])]))} className="s20-line" />
              <circle cx={X(end)} cy={Y(now[2])} r={5} className="s20-dot g" />
              <circle cx={X(end)} cy={Y(now[1])} r={5} className="s20-dot" />
              {!small && label(X(end), ya, pc(100 * (now[1] / M - 1)), others.length ? "This one" : name, "a")}
              {!small && label(X(end), yb, pc(100 * (now[2] / M - 1)), "NIFTY 500", "b")}
            </>
          ) : !small && [["good", 2], ["middle", 1], ["bad", 0]].map(([w, k]) => label(W - R, Y(rupee(normal(n)[k as number])), pc(normal(n)[k as number], 0), w as string, w as string))}
          {at != null && <line x1={tipX} x2={tipX} y1={T} y2={H - B} className="s20-cross" />}
        </svg>
        {at != null && nr && (
          <div className="s20-tip" style={small ? { right: 0 } : tipX > W / 2 ? { right: W - tipX + 14 } : { left: tipX + 14 }}>
            <b>{run ? longDate(V[at][0]) : at ? `After ${count(at, "session")}` : "Start"}</b>
            {run && <span><i /><b>{`${rupees(V[at][1])} (${pc(100 * (V[at][1] / M - 1))})`}</b>{name}</span>}
            {run && <span><i className="g" /><b>{`${rupees(V[at][2])} (${pc(100 * (V[at][2] / M - 1))})`}</b>NIFTY 500</span>}
            {run && others.map((o) => <span key={o.name}><i className="o" /><b>{pc(100 * (o.value[at] / M - 1))}</b>{o.name}</span>)}
            <span><i className="w" /><b>{`${pc(nr[0])} to ${pc(nr[2])}`}</b>normal</span>
            <span><i className="m" /><b>{pc(nr[1])}</b>middle</span>
          </div>
        )}
      </div>
      <details className="s20-more">
        <summary>The same as a table</summary>
        <div className="ps-scroll ps-tall">
          {run ? (
            <table className="ps-table">
              <thead><tr><th>Day</th><th>{name}</th><th>NIFTY 500 with dividends</th>{others.length ? others.map((o) => <th key={o.name}>{o.name}</th>) : <th>NIFTY 50 with dividends</th>}<th>Cash</th></tr></thead>
              <tbody>
                {V.map((v, i) => [v, i] as const).reverse().map(([v, i]) => (
                  <tr key={v[0]}>
                    <td data-sort={v[0]}>{date(v[0])}</td><td data-sort={v[1]}>{`${rupees(v[1])} (${pc(100 * (v[1] / M - 1))})`}</td><td data-sort={v[2]}>{`${rupees(v[2])} (${pc(100 * (v[2] / M - 1))})`}</td>
                    {(others.length ? others.map((o) => o.value[i]) : [v[3]]).map((x, k) => <td key={k} data-sort={x}>{`${rupees(x)} (${pc(100 * (x / M - 1))})`}</td>)}<td>{rupees(v[4])}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <table className="ps-table">
              <thead><tr><th>After</th><th>Bad: 1 of 10 is worse</th><th>Middle</th><th>Good: 1 of 10 is better</th></tr></thead>
              <tbody>
                {([[21, 1], [63, 3], [126, 6], [189, 9], [248, 12]] as const).map(([i, m]) => (
                  <tr key={i}><td>{count(m, "month")}</td>{normal(i).map((x, k) => <td key={k} data-sort={x}>{`${rupees(rupee(x))} (${pc(x)})`}</td>)}</tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </details>
    </>
  );
}

function Tile({ k, v, d, hero, cls }: { k: string; v: string; d: ReactNode; hero?: boolean; cls?: string }) {
  return <div className={`s20-tile${hero ? " hero" : ""}`}><span className="k">{k}</span><span className={`v ${cls ?? ""}`}>{v}</span><span className="d">{d}</span></div>;
}

/** A share: its symbol, and the company under it. */
export const Share = ({ name, company }: { name: string; company: string }) => <td className="ps-name s20-l">{name}{company !== name && <div className="pd-sub">{company}</div>}</td>;

/** Profit or loss as a bar from a middle line, with its numbers. most: the largest of the column. */
export function Gain({ rs, p, most }: { rs: number; p: number; most: number }) {
  const w = most && Math.round(rs) ? Math.max(1.5, (50 * Math.abs(rs)) / most) : 0;
  return (
    <td data-sort={rs} className="s20-gain">
      <span className={`n ${tone(Math.round(rs))}`}>{both(rs, p)}</span>
      <span className="b" aria-hidden><i className={rs < 0 ? "down" : "up"} style={rs < 0 ? { right: "50%", width: `${w}%` } : { left: "50%", width: `${w}%` }} /></span>
    </td>
  );
}

export function CopyList({ rows, label = "Copy the 20 for TradingView" }: { rows: { name: string }[]; label?: string }) {
  const [done, setDone] = useState(false);
  const copy = async () => {
    const text = rows.map((r) => `NSE:${r.name.replace(/[^A-Z0-9]/g, "_")}`).join(",");
    try { await navigator.clipboard.writeText(text); } catch {
      const a = document.createElement("textarea");
      a.value = text; document.body.append(a); a.select(); document.execCommand("copy"); a.remove();
    }
    setDone(true);
    setTimeout(() => setDone(false), 1800);
  };
  return <button type="button" className="ps-chip s20-copy" onClick={copy}>{done ? "Copied" : label}</button>;
}

function List({ p }: { p: Page }) {
  const most = Math.max(...p.list.map((r) => r.score), 0.01), held = p.hold.length > 0;
  return (
    <GlassPanel title={p.final ? `The list of ${date(p.day)}` : "The 20 strongest today"} note={p.final ? "made after the close" : `a preview from the close of ${date(p.day)}`}>
      <div className="s20-row">
        <p className="s20-p">
          {p.final ? `These shares are held from ${longDate(p.next.trade)} on. ` : `The ${p.running ? "next" : "first"} real list is made after the close of ${longDate(p.next.list)}. `}
          {"Strength is the gain from 189 to 21 sessions ago, about 8 months; the last month does not count."}
        </p>
        <CopyList rows={p.list} />
      </div>
      <div className="ps-scroll">
        <table className="ps-table">
          <thead>
            <tr><th>#</th><th className="s20-l">Share</th><th className="s20-l">Strength</th><th>Price</th><th>Above the 200-day average</th><th>Last month</th><th>Traded a day</th><th>Company value</th><th className="s20-l">NSE watch list</th>{held && <th>In the account</th>}</tr>
          </thead>
          <tbody>
            {p.list.map((r, i) => (
              <tr key={r.name}>
                <td data-sort={i + 1}>{`No. ${i + 1}`}</td>
                <Share name={r.name} company={r.company} />
                <td className="s20-l" data-sort={r.score}><span className="s20-bar"><i style={{ width: `${Math.max(2, (100 * r.score) / most)}%` }} /></span><b>{pc(r.score)}</b></td>
                <td>{rs2(r.close)}</td><td>{pc(r.above)}</td><td className={tone(Number(r.month.toFixed(1)))}>{pc(r.month)}</td>
                <td data-sort={r.traded}>{crore(r.traded)}</td><td data-sort={r.cap ?? ""}>{r.cap ? crore(r.cap) : "—"}</td>
                <td className="s20-l s20-flag">{r.flag == null ? "not known" : r.flag ? <span className="s20-tag">{r.flag}</span> : "no"}</td>
                {held && <td>{r.have ? "yes" : "no"}</td>}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {p.list.some((r) => r.flag) && <p className="ps-foot">NSE watch list (ASM, GSM, ESM): NSE watches these shares because their prices moved fast. A broker may ask for the full money or refuse some orders. The rule buys them anyway, as in the test.</p>}
    </GlassPanel>
  );
}

/** off: the place of a share that is not on today's list. leaves: when a share is sold. */
export function Holdings({ p, off = "not rising", leaves = "A share leaves the account only when it is no longer among the 20 on a new list." }: { p: Pick<Page, "hold" | "day">; off?: string; leaves?: string }) {
  const most = Math.max(...p.hold.map((h) => Math.abs(h.profit)), 1);
  return (
    <GlassPanel title={`Shares in the account (${p.hold.length})`} note={`at the close of ${date(p.day)}`}>
      <div className="ps-scroll">
        <table className="ps-table">
          <thead><tr><th className="s20-l">Share</th><th>Profit or loss</th><th>Value</th><th>Number</th><th>Average purchase price</th><th>Price</th><th>Paid, with costs</th><th>Received</th><th>Held since</th><th>Place today</th></tr></thead>
          <LongBody rows={p.hold}>
            {(h) => (
              <tr key={`${h.name}-${h.since}`}>
                <Share name={h.name} company={h.company} />
                <Gain rs={h.profit} p={h.pct} most={most} />
                <td>{rupees(h.value)}</td><td data-sort={h.n}>{count(h.n, "share")}</td><td>{rs2(h.avg)}</td><td>{rs2(h.price)}</td><td>{rupees(h.paid)}</td><td>{rupees(h.got)}</td><td data-sort={h.since}>{date(h.since)}</td>
                <td data-sort={h.place ?? 999}>{h.waits ? "sale waits for a price" : h.place ? `No. ${h.place}` : off}</td>
              </tr>
            )}
          </LongBody>
        </table>
      </div>
      <p className="ps-foot">Profit or loss = value + received − paid. Received: part sales, dividends and cash from rights issues or demergers. {leaves}</p>
    </GlassPanel>
  );
}

export function Orders({ p }: { p: Pick<Page, "orders" | "day" | "next"> }) {
  const buys = p.orders.filter((o) => o.side === "BUY").length;
  return (
    <GlassPanel title={`To be booked on ${longDate(p.next.trade)}`} note={`${count(buys, "purchase")}, ${count(p.orders.length - buys, "sale")}`}>
      <p className="s20-p">At the average price of that day. The numbers of shares are counted with the close of {date(p.day)} and will change a little.</p>
      <div className="ps-scroll">
        <table className="ps-table">
          <thead><tr><th className="s20-l">Buy or sell</th><th className="s20-l">Share</th><th>Number</th><th>Last close</th><th>Amount</th><th className="s20-l">Reason</th></tr></thead>
          <LongBody rows={p.orders}>
            {(o) => (
              <tr key={`${o.side}-${o.name}`}>
                <td className="s20-l"><span className={`s20-tag ${o.side === "BUY" ? "b" : ""}`}>{o.side === "BUY" ? "Buy" : "Sell"}</span></td>
                <Share name={o.name} company={o.company} />
                <td data-sort={o.n}>{count(o.n, "share")}</td><td>{rs2(o.price)}</td><td>{rupees(o.n * o.price)}</td><td className="s20-l">{o.why}</td>
              </tr>
            )}
          </LongBody>
        </table>
      </div>
    </GlassPanel>
  );
}

export function Months({ p }: { p: Pick<Page, "months"> }) {
  const most = Math.max(...p.months.map((m) => Math.abs(m.profit)), 1);
  return (
    <GlassPanel title="Month by month" note="after costs">
      <div className="ps-scroll">
        <table className="ps-table">
          <thead><tr><th>Month</th><th>Result</th><th>NIFTY 500 with dividends</th><th>Better or worse</th><th>Value at the end</th></tr></thead>
          <tbody>
            {[...p.months].reverse().map((m) => (
              <tr key={m.month}>
                <td data-sort={m.month}>{`${FULL[parseInt(m.month.slice(5), 10) - 1]} ${m.month.slice(0, 4)}${m.open ? " (so far)" : ""}`}</td>
                <Gain rs={m.profit} p={m.pct} most={most} />
                <td>{pc(m.index)}</td><td className={tone(Number((m.pct - m.index).toFixed(1)))} data-sort={m.pct - m.index}>{`${pc(m.pct - m.index).replace("%", "")} points`}</td><td>{rupees(m.value)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </GlassPanel>
  );
}

export function Trades({ p }: { p: Pick<Page, "done" | "done_all" | "trades" | "trades_all" | "costs" | "notes"> }) {
  const [n, won, sum] = p.done_all, most = Math.max(...p.done.map((e) => Math.abs(e.profit)), 1);
  if (!p.trades.length) return null;
  return (
    <GlassPanel title="Trades" note={`${count(p.trades_all, "purchase or sale", "purchases and sales")}, costs ${rupees(p.costs)}`}>
      {n > 0 ? (
        <>
          <p className="s20-p"><b>{count(n, "finished trade")}</b>, {won} with a profit, together <b className={tone(sum)}>{inr(sum)}</b>.</p>
          <div className="ps-scroll ps-tall">
            <table className="ps-table">
              <thead><tr><th className="s20-l">Share</th><th>Profit or loss</th><th>Bought</th><th>Sold</th><th>Held</th><th>Paid</th><th>Received</th></tr></thead>
              <tbody>
                {[...p.done].reverse().map((e) => (
                  <tr key={`${e.name}-${e.since}`}>
                    <td className="ps-name s20-l">{e.name}</td>
                    <Gain rs={e.profit} p={e.pct} most={most} />
                    <td data-sort={e.since}>{date(e.since)}</td><td data-sort={e.day}>{date(e.day)}</td><td data-sort={e.days}>{count(e.days, "day")}</td><td>{rupees(e.paid)}</td><td>{rupees(e.got)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      ) : <p className="s20-p">No trade is finished yet: shares are sold only when a new list leaves them out.</p>}
      <details className="s20-more">
        <summary>Every purchase and sale{p.trades_all > p.trades.length ? `, the last ${p.trades.length}` : ""}</summary>
        <div className="ps-scroll ps-tall">
          <table className="ps-table">
            <thead><tr><th>Day</th><th className="s20-l">Buy or sell</th><th className="s20-l">Share</th><th>Number</th><th>Average price of the day</th><th>Amount</th><th>Costs</th><th className="s20-l">Reason</th></tr></thead>
            <tbody>
              {[...p.trades].reverse().map((e, i) => (
                <tr key={`${e[0]}-${e[1]}-${e[2]}-${i}`}>
                  <td data-sort={e[0]}>{date(e[0])}</td><td className="s20-l"><span className={`s20-tag ${e[1] === "BUY" ? "b" : ""}`}>{e[1] === "BUY" ? "Buy" : "Sell"}</span></td><td className="ps-name s20-l">{e[2]}</td>
                  <td data-sort={e[3]}>{count(e[3], "share")}</td><td>{rs2(e[4])}</td><td>{rupees(e[5])}</td><td>{rupees(e[6])}</td><td className="s20-l">{e[7]}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
      {p.notes.length > 0 && (
        <details className="s20-more">
          <summary>Dividends, splits and bonus issues</summary>
          <div className="ps-scroll ps-tall">
            <table className="ps-table">
              <thead><tr><th>Day</th><th className="s20-l">Share</th><th>Booked as cash</th><th>Shares before</th><th>Shares after</th><th className="s20-l">NSE&apos;s words</th></tr></thead>
              <tbody>
                {[...p.notes].reverse().map((e, i) => (
                  <tr key={`${e[0]}-${e[1]}-${i}`}><td data-sort={e[0]}>{date(e[0])}</td><td className="ps-name s20-l">{e[1]}</td><td>{rupees(e[5])}</td><td>{grouped(e[3])}</td><td>{grouped(e[4])}</td><td className="s20-l s20-wide">{e[2].toLowerCase()}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      )}
    </GlassPanel>
  );
}

const RULE = [
  "Once a month, after the close of the last session: take the 200 most traded companies of NSE.",
  "Keep only rising shares: the price is above the average of the last 200 closes.",
  "Sort them by strength, the gain from 189 to 21 sessions ago. The best 20 are the list.",
  "Next session, at the average price of that day: sell what is no longer on the list and bring every share on it to 1/20 of the account. Differences under ₹2,000 are left alone.",
  "Between two lists nothing is sold. There is no stop-loss and no target: this is how the rule was tested.",
  "Costs: 0.25% of every purchase and sale, and ₹16 for each company sold. Dividends are added, before tax.",
];

export default function Strongest20({ summary, error, onBoard }: { summary: Summary | null; error: string | null; onBoard: () => void }) {
  const p = (summary?.status as { strongest_shares?: Page } | undefined)?.strongest_shares;
  if (!p) {
    return (
      <GlassPanel title="20 strongest shares">
        <p className={`ps-foot${error ? " ps-neg" : ""}`}>{error ?? (summary ? "The first result of the evening job is not here yet. The desk brings it within half an hour." : "Loading the account…")}</p>
      </GlassPanel>
    );
  }
  const now = p.value[p.value.length - 1], run = p.running && p.sessions > 0, M = p.money;
  const inShares = p.hold.reduce((a, h) => a + h.value, 0), waiting = p.hold.filter((h) => h.waits).length;
  let top = p.value[0], deepest = 0;
  p.value.forEach((v) => { if (v[1] > top[1]) top = v; deepest = Math.min(deepest, v[1] / top[1] - 1); });
  return (
    <div className="s20">
      {p.problem && (
        <div className="ps-banner" role="alert">
          <span className="ps-pill ps-pill-warn">Please look</span>
          <span>{`${p.problem}. The numbers below are those of ${date(p.day)}; the job tries again by itself.`}</span>
        </div>
      )}
      <div className="s20-tiles">
        <Tile hero k={`Account value on ${date(p.day)}`} v={rupees(now[1])}
          d={run ? <b className={tone(Math.round(now[1] - M))}>{`${both(now[1] - M, 100 * (now[1] / M - 1))} since ${date(p.start)}`}</b> : `Paper money. The first purchases are booked on ${longDate(p.first)}.`} />
        <Tile k="Same money in NIFTY 500" v={rupees(run ? now[2] : M)}
          d={run ? <><span className={tone(Math.round(now[2] - M))}>{both(now[2] - M, 100 * (now[2] / M - 1))}</span>, dividends included</> : "dividends included, starts on the same day"} />
        <Tile k={p.final ? "The new list is ready" : p.running ? "Next list" : "First list"} v={date(p.next.list)} d={p.final ? `booked on ${longDate(p.next.trade)}` : `after the close, booked on ${longDate(p.next.trade)}`} />
        <Tile k="Shares held" v={`${p.hold.length - waiting} of 20`}
          d={`${run ? `${rupees(inShares)} in shares, ` : ""}${rupees(p.cash)} cash${waiting ? `; ${count(waiting, "sale")} waiting for a price` : ""}`} />
      </div>

      <GlassPanel title={run ? "The account against NIFTY 500" : "What is normal in the first 12 months"} note={run ? `since ${date(p.first)}, ${count(p.sessions, "session")}` : `the account and NIFTY 500 are drawn in from ${date(p.first)}`}>
        <p className="s20-p">{"The light area is the normal range: in the test on 2014 to 2024, 8 of 10 results were inside it. A loss in the first months is normal too."}</p>
        <Chart p={p} />
        {run && (
          <p className="ps-foot">
            {`Highest day: ${rupees(top[1])} on ${date(top[0])}; now ${now[1] < top[1] ? `${pc(100 * (now[1] / top[1] - 1))} from it` : "the account is at its highest"}. Deepest fall so far ${pc(100 * deepest)}. `}
            {`In the test the deepest fall was −${STRONG_DEEPEST}%; a deeper one would mean that something is wrong.`}
          </p>
        )}
      </GlassPanel>

      {p.final && p.orders.length > 0 && <Orders p={p} />}
      {p.hold.length > 0 && <Holdings p={p} />}
      <List p={p} />
      {p.months.length > 0 && <Months p={p} />}
      <Trades p={p} />
      {(p.warn.length > 0 || p.board_off != null) && (
        <GlassPanel title="To check">
          <ul className="ps-list">
            {p.warn.map((w) => <li key={w}>{w}</li>)}
            {p.board_off != null && <li>{`The row on the board shows ${inr(p.board_off)} against this page: a finished trade there stays as it was recorded, while NSE's list brought a later payment.`}</li>}
          </ul>
        </GlassPanel>
      )}

      <GlassPanel title="The rule and what to expect" note="written down before the start, not changed while the account runs">
        <div className="s20-two">
          <ol>{RULE.map((x) => <li key={x}>{x}</li>)}</ol>
          <div className="s20-facts">{STRONG_TEST.map(([v, w]) => <div key={v}><b>{v}</b><span>{w}</span></div>)}</div>
        </div>
        <p className="s20-p s20-honest">
          <b>Not proven yet.</b>{" The rule was chosen after looking at old years, so the real result will probably be lower than the test. Judge it after 12 months, not after one good or bad month, and use no real money before that."}
        </p>
      </GlassPanel>

      <p className="ps-foot s20-foot">
        {`Newest prices from NSE: ${date(p.day)}. Last look at NSE: ${date(p.checked)}, ${p.checked.slice(11)} IST. The server looks by itself every evening, usually done between 18:00 and 20:00 IST; this page needs no laptop. `}
        {"The same account stands in the ranking with the other strategies: "}
        <button type="button" className="ps-chip" onClick={onBoard}>Indian Market › Equity daily</button>
      </p>
      <S20Style />
    </div>
  );
}

export function S20Style() {
  return (
      <style jsx global>{`
        .s20 { display: flex; flex-direction: column; gap: 16px; }
        .s20-tiles { display: grid; grid-template-columns: 1.5fr 1fr 1fr 1fr; gap: 14px; }
        .s20-tile { display: flex; flex-direction: column; gap: 8px; padding: 18px 20px; border-radius: 16px; background: var(--panel);
                    border: 1px solid var(--panel-border); box-shadow: var(--shadow-sm); }
        .s20-tile.hero { border-top: 3px solid var(--chart-s1); }
        .s20-tile .k { font-size: 12.5px; color: var(--text-muted); font-weight: 600; }
        .s20-tile .v { font-size: 23px; line-height: 1.15; font-weight: 800; color: var(--text); letter-spacing: -0.02em; }
        .s20-tile.hero .v { font-size: clamp(32px, 3.4vw, 46px); }
        .s20-tile .d { font-size: 13px; color: var(--text-muted); line-height: 1.45; }
        .s20-p { margin: 0 0 12px; font-size: 13px; line-height: 1.6; color: var(--text-muted); max-width: 900px; }
        .s20-p b { color: var(--text); }
        .s20-row { display: flex; flex-wrap: wrap; gap: 8px 20px; justify-content: space-between; align-items: flex-start; }
        .s20-copy { flex: none; margin-bottom: 10px; color: var(--brand); }
        .s20-legend { display: flex; flex-wrap: wrap; gap: 6px 20px; font-size: 12.5px; color: var(--text-muted); }
        .s20-legend span { display: inline-flex; align-items: center; gap: 8px; }
        .s20-legend i, .s20-tip i { width: 18px; height: 0; border-top: 2px solid var(--chart-s1); flex: none; }
        .s20-legend i.g, .s20-tip i.g { border-color: var(--text-faint); }
        .s20-legend i.o, .s20-tip i.o { border-top: 1px solid var(--chart-neutral); }
        .s20-legend i.w, .s20-tip i.w { height: 11px; border: 0; border-radius: 3px; background: var(--chart-s1); opacity: 0.2; }
        .s20-legend i.m, .s20-tip i.m { border-top: 2px dashed var(--text-faint); }
        .s20-chart { position: relative; margin-top: 8px; }
        .s20-chart svg { display: block; width: 100%; height: auto; touch-action: pan-y; }
        .s20-chart svg:focus-visible { outline: 2px solid var(--brand); outline-offset: 2px; border-radius: 6px; }
        .s20-grid { stroke: var(--chart-grid); }
        .s20-base { stroke: var(--chart-axis); }
        .s20-tick { font-size: 12px; font-weight: 400; fill: var(--text-muted); font-variant-numeric: tabular-nums; }
        .s20-label { font-size: 13px; font-weight: 800; fill: var(--text); paint-order: stroke; stroke: var(--panel); stroke-width: 4px; stroke-linejoin: round; }
        .s20-band { fill: var(--chart-s1); fill-opacity: 0.12; }
        .s20-mid { fill: none; stroke: var(--text-faint); stroke-width: 1.5; stroke-dasharray: 6 4; }
        .s20-line { fill: none; stroke: var(--chart-s1); stroke-width: 2; stroke-linejoin: round; stroke-linecap: round; }
        .s20-line.g { stroke: var(--text-faint); }
        .s20-line.o { stroke: var(--chart-neutral); stroke-width: 1; }
        .s20-dot { fill: var(--chart-s1); stroke: var(--panel); stroke-width: 2; }
        .s20-dot.g { fill: var(--text-faint); }
        .s20-cross { stroke: var(--text-faint); }
        .s20-tip { position: absolute; top: 14px; z-index: 2; pointer-events: none; display: flex; flex-direction: column; gap: 3px; padding: 10px 12px; border-radius: 10px; background: var(--panel);
                   border: 1px solid var(--panel-border); box-shadow: var(--shadow-md); font-size: 12.5px; color: var(--text-muted); white-space: nowrap; }
        .s20-tip b { color: var(--text); font-weight: 700; }
        .s20-tip span { display: flex; align-items: center; gap: 8px; }
        .s20-more { margin-top: 12px; }
        .s20-more > summary { cursor: pointer; font-size: 13px; font-weight: 700; color: var(--brand); padding: 4px 0; }
        .s20 .ps-table .s20-l { text-align: left; }
        .s20 .ps-table th { white-space: normal; vertical-align: bottom; }
        .s20 .ps-table td { vertical-align: middle; }
        .s20 .ps-table td.s20-wide { white-space: normal; min-width: 260px; }
        .s20 .ps-table td.s20-flag { white-space: normal; min-width: 88px; }
        .s20-bar { display: inline-block; width: 68px; height: 13px; margin-right: 9px; vertical-align: -2px; }
        .s20-bar i { display: block; height: 100%; border-radius: 0 4px 4px 0; background: var(--chart-s1); }
        .s20-gain .n { display: block; font-weight: 700; }
        .s20-gain .b { position: relative; display: block; height: 7px; min-width: 150px; margin-top: 4px; background: linear-gradient(var(--chart-axis), var(--chart-axis)) center / 1px 100% no-repeat; }
        .s20-gain .b i { position: absolute; top: 0; height: 100%; background: var(--gain-solid); border-radius: 0 4px 4px 0; }
        .s20-gain .b i.down { background: var(--loss-solid); border-radius: 4px 0 0 4px; }
        .s20-tag { display: inline-block; padding: 2px 8px; border-radius: 6px; font-size: 12px; font-weight: 700; background: var(--warn-dim); color: var(--warn); }
        .s20-tag.b { background: var(--brand-dim); color: var(--brand); }
        .s20-two { display: grid; grid-template-columns: 1.2fr 1fr; gap: 26px; align-items: start; }
        .s20-two ol { margin: 0; padding-left: 20px; font-size: 13.5px; line-height: 1.6; color: var(--text); }
        .s20-two li { margin-bottom: 7px; }
        .s20-facts { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
        .s20-facts div { padding: 12px 14px; border-radius: 12px; background: var(--brand-dim); }
        .s20-facts b { display: block; font-size: 19px; font-weight: 800; letter-spacing: -0.01em; color: var(--text); }
        .s20-facts span { font-size: 12.5px; line-height: 1.45; color: var(--text-muted); }
        .s20-honest { margin: 14px 0 0; }
        .s20-foot { margin: 0; }
        @media (max-width: 1000px) {
          .s20-tiles { grid-template-columns: 1fr 1fr; }
          .s20-tile.hero { grid-column: 1 / -1; }
          .s20-two { grid-template-columns: minmax(0, 1fr); }
        }
        @media (max-width: 520px) {
          .s20-tiles { grid-template-columns: minmax(0, 1fr); }
          .s20-facts { grid-template-columns: minmax(0, 1fr); }
          .s20 .panel .panel-head { flex-wrap: wrap; row-gap: 2px; }
          .s20 .panel .panel-note { white-space: normal; }
        }
      `}</style>
  );
}
