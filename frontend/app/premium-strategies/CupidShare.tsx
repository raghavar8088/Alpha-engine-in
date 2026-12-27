"use client";

// The five Cupid strategies (27 Dec 2026, the owner: "add these cupid strategies to paper trading"), in All Indian paper accounts > Equity daily > Stocks level
// day trading > Cupid stocks day trading: above their live board what each account does next and at
// which price, below it the share's chart with the two averages the rules watch and every buy and sale, the rules, and the backtest with what it is worth. The desk
// works the accounts out at every pass (premium-paper-service/cupid_share.py) and writes this page's part to status.cupid_share. Paper only: nothing here can
// place an order.
import { useEffect, useMemo, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import GlassPanel from "../../components/GlassPanel";
import { CUP_BEFORE, CUP_RISE, CUP_ROWS, type CupRow, type CupRun } from "./cupidData";
import { CUP_START } from "./cupidStart";
import { MONTHS, day, inr, istTime, pct, rupees, tone } from "./format";
import type { Summary } from "./PaperDesk";

type Level = { side: "buy" | "sell"; at: "open" | "close above" | "close under" | "above" | "stop"; price: number | null };
type Acct = { state: string; words: string; value: number; level: Level | null; stop: number | null };
type Point = [day: string, close: number, a21: number | null, a50: number | null];
type Page = { last: string; close: number; next: string; today: string | null; price: number; clock: string | null; chart: Point[];
  marks: [day: string, side: number, price: number, acct: string][]; accounts: Record<string, Acct>; note: string | null };

const START_MONEY = 1_000_000;
const DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
const FULL = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
const weekday = (iso: string) => DAYS[new Date(`${iso}T00:00:00Z`).getUTCDay()];
/** "2026-12-28" -> "Monday 28 December". */
const longDay = (iso: string) => `${weekday(iso)} ${parseInt(iso.slice(8, 10), 10)} ${FULL[parseInt(iso.slice(5, 7), 10) - 1]}`;
/** A share price in rupees and paise. */
const rs = (x: number) => `₹${x.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
/** The desk's words, with the rupee sign this page uses. */
const words = (s: string) => s.replace(/Rs (?=-?\d)/g, "₹");
const short = (id: string) => `Cupid ${parseInt(id.slice(-2), 10)}`;
const NAME = Object.fromEntries(CUP_ROWS.map((r) => [r.id, r.name]));
const START_IST = istTime(Date.parse(CUP_START) / 1000);

/** What the account does next, in a few words. */
function does(id: string, a: Acct, page: Page): string {
  const l = a.level;
  if (!l && /first hour is running/i.test(a.words)) return "Watches the first hour";
  if (!l) return id !== "CUP-05" ? "Nothing now" : page.today ? "Nothing more today" : a.state === "armed" ? `Watches ${weekday(page.next)}'s first hour` : `No trade on ${weekday(page.next)}`;
  const w = l.side === "buy" ? "Buys" : "Sells";
  if (l.at === "open") return `${w} at ${weekday(page.next)}'s open`;
  if (l.at === "above") return "Buys as soon as the price goes above";
  if (l.at === "stop") return "Sells at 15:15, or if the price falls to";
  return `${w} the morning after a ${l.at}`;
}

function Next({ page }: { page: Page }) {
  const live = page.today && page.clock;
  return (
    <GlassPanel title="What each strategy does next" note={live ? `Cupid ${rs(page.price)} at ${page.clock} IST` : `Cupid closed at ${rs(page.close)} on ${day(page.last)}`}>
      <div className="ps-scroll">
        <table className="ps-table cu-next cu-stack" role="table">
          <thead><tr><th>Strategy</th><th>Account now</th><th className="cu-l">Next step</th><th>At this price</th><th title="From the last price">Distance</th><th className="cu-l">Why</th></tr></thead>
          <tbody>
            {CUP_ROWS.map(({ id, name }) => {
              const a = page.accounts[id];
              if (!a) return null;
              const p = a.level?.price, gain = a.value - START_MONEY;
              return (
                <tr key={id} role="row">
                  <td className="ps-name">{short(id)}<div className="pd-sub">{name}</div></td>
                  <td><b>{rupees(a.value)}</b><div className={`pd-sub ${tone(gain)}`}>{gain ? `${inr(gain)} (${pct((100 * gain) / START_MONEY)})` : "no trade yet"}</div></td>
                  <td className="cu-l cu-do">{does(id, a, page)}</td>
                  <td className={p == null ? "cu-none" : ""}>{p != null ? <b>{rs(p)}</b> : a.level?.at === "open" ? "market price" : "—"}</td>
                  <td className={p == null ? "cu-none" : "cu-far"}>{p != null ? pct(100 * (p / page.price - 1), 1) : "—"}</td>
                  <td className="cu-l cu-why">{words(a.words)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="ps-foot">These prices change a little every day, because the averages move.</p>
      {page.note && <p className="ps-foot"><b>{words(page.note.charAt(0).toUpperCase() + page.note.slice(1))}.</b></p>}
    </GlassPanel>
  );
}

/** The width of an element, followed as it changes. */
export function useWidth<T extends HTMLElement>() {
  const ref = useRef<T>(null);
  const [w, setW] = useState(0);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    setW(el.clientWidth);
    const o = new ResizeObserver(() => setW(el.clientWidth));
    o.observe(el);
    return () => o.disconnect();
  }, []);
  return [ref, w] as const;
}

/** Round steps for about n lines between lo and hi. */
function ticks(lo: number, hi: number, n: number): number[] {
  const raw = (hi - lo) / n, p = 10 ** Math.floor(Math.log10(raw)), step = [1, 2, 2.5, 5, 10].map((k) => k * p).find((s) => s >= raw) ?? raw;
  const out = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi + 1e-9; v += step) out.push(v);
  return out;
}

const LINES = [
  { k: 1, name: "Price", label: "Price", cls: "cu-price" },
  { k: 3, name: "50-day average", label: "50-day", cls: "cu-a50" },
  { k: 2, name: "21-day average", label: "21-day", cls: "cu-a21" },
] as const;

function Chart({ page }: { page: Page }) {
  const [box, w] = useWidth<HTMLDivElement>();
  const [at, setAt] = useState<number | null>(null);
  const pts = page.chart, n = pts.length, H = w && w < 560 ? 270 : 330;
  const m = { l: 46, r: w && w < 560 ? 88 : 104, t: 14, b: 28 };
  const g = useMemo(() => {
    const all = pts.flatMap((p) => [p[1], p[2], p[3]]).concat(page.marks.map((x) => x[2])).filter((v): v is number => v != null);
    const lo = Math.min(...all), hi = Math.max(...all), pad = (hi - lo) * 0.06;
    const X = (i: number) => m.l + (i * (w - m.l - m.r)) / Math.max(1, n - 1);
    const Y = (v: number) => m.t + ((hi + pad - v) * (H - m.t - m.b)) / (hi - lo + 2 * pad);
    const line = (k: 1 | 2 | 3) => pts.map((p, i) => [i, p[k]] as const).filter((x) => x[1] != null).map(([i, v], j) => `${j ? "L" : "M"}${X(i).toFixed(1)} ${Y(v as number).toFixed(1)}`).join("");
    // the names at the right ends, kept apart
    const ends = LINES.map((l) => { let i = n - 1; while (i > 0 && pts[i][l.k] == null) i -= 1; return { ...l, v: pts[i][l.k] as number, y: Y(pts[i][l.k] as number) }; }).sort((a, b) => a.y - b.y);
    for (let r = 0; r < 20; r += 1) for (let j = 1; j < ends.length; j += 1) { const d = 30 - (ends[j].y - ends[j - 1].y); if (d > 0) { ends[j - 1].y -= d / 2; ends[j].y += d / 2; } }
    const months = pts.map((p, i) => ({ i, m: p[0].slice(0, 7) })).filter((x, j, a) => j > 0 && a[j - 1].m !== x.m);
    const place = new Map(pts.map((p, i) => [p[0], i]));
    const marks = new Map<string, { i: number; side: number; price: number; ids: string[] }>();
    for (const [d, side, price, acct] of page.marks) {
      const i = place.get(d);
      if (i == null) continue;
      const key = `${d}|${side}|${price}`, x = marks.get(key);
      if (x) x.ids.push(acct); else marks.set(key, { i, side, price, ids: [acct] });
    }
    return { X, Y, lo: lo - pad, hi: hi + pad, line, ends, months, marks: [...marks.values()] };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [page, w, H]);
  const near = (e: PointerEvent<SVGSVGElement>) => {
    const x = e.clientX - e.currentTarget.getBoundingClientRect().left;
    setAt(Math.max(0, Math.min(n - 1, Math.round(((x - m.l) * (n - 1)) / (w - m.l - m.r)))));
  };
  const keys = (e: KeyboardEvent<SVGSVGElement>) => {
    const step = e.key === "ArrowLeft" ? -1 : e.key === "ArrowRight" ? 1 : 0;
    if (step) { e.preventDefault(); setAt((i) => Math.max(0, Math.min(n - 1, (i ?? n - 1) + step))); } else if (e.key === "Escape") setAt(null);
  };
  const p = at == null ? null : pts[at], did = at == null ? [] : g.marks.filter((x) => x.i === at);
  const left = at != null && g.X(at) > w * 0.55;
  const every = w < 560 ? 2 : 1;
  return (
    <GlassPanel title="The share and the two averages the rules watch" note={`${n} sessions to ${day(pts[n - 1][0])}, adjusted for splits and bonuses`}>
      <div className="cu-key" aria-hidden="true">
        {LINES.map((l) => <span key={l.k}><i className={`cu-sw ${l.cls}`} />{l.name}</span>)}
        <span><svg width="12" height="11" viewBox="-6 -6 12 11"><path className="cu-buy" d="M0 -5L5 4H-5Z" /></svg>a strategy bought</span>
        <span><svg width="12" height="11" viewBox="-6 -5 12 11"><path className="cu-sell" d="M0 5L5 -4H-5Z" /></svg>a strategy sold</span>
      </div>
      <div ref={box} className="cu-plot" style={{ height: H }}>
        {w > 0 && (
          <svg width={w} height={H} role="img" tabIndex={0} aria-label={`Cupid's closing price over ${n} sessions with its 21-day and 50-day averages. Last price ${rs(page.price)}. Use the arrow keys to read a day.`}
            onPointerMove={near} onPointerDown={near} onPointerLeave={() => setAt(null)} onKeyDown={keys} onBlur={() => setAt(null)}>
            {ticks(g.lo, g.hi, 5).map((v) => (
              <g key={v}><line className="cu-grid" x1={m.l} x2={w - m.r} y1={g.Y(v)} y2={g.Y(v)} /><text className="cu-tick" x={m.l - 8} y={g.Y(v) + 4} textAnchor="end">{`₹${v}`}</text></g>
            ))}
            {g.months.map((x, j) => (
              <g key={x.m}><line className="cu-axis" x1={g.X(x.i)} x2={g.X(x.i)} y1={H - m.b} y2={H - m.b + 5} />
                {j % every === 0 && <text className="cu-tick" x={g.X(x.i)} y={H - 8} textAnchor="middle">{MONTHS[+x.m.slice(5) - 1]}{x.m.endsWith("-01") ? ` ${x.m.slice(0, 4)}` : ""}</text>}</g>
            ))}
            <line className="cu-axis" x1={m.l} x2={w - m.r} y1={H - m.b} y2={H - m.b} />
            {[...LINES].reverse().map((l) => <path key={l.k} className={`cu-line ${l.cls}`} d={g.line(l.k)} />)}
            {g.ends.map((e) => (
              <g key={e.k}><rect className={`cu-dot ${e.cls}`} x={w - m.r + 6} y={e.y - 9} width={3} height={24} rx={1.5} />
                <text className="cu-end" x={w - m.r + 14} y={e.y + 1}>{e.label}</text><text className="cu-val" x={w - m.r + 14} y={e.y + 14}>{rs(e.v)}</text></g>
            ))}
            {g.marks.map((x) => <path key={`${x.i}${x.side}${x.price}`} className={x.side > 0 ? "cu-buy" : "cu-sell"} transform={`translate(${g.X(x.i)} ${g.Y(x.price)})`} d={x.side > 0 ? "M0 -7L7 5H-7Z" : "M0 7L7 -5H-7Z"} />)}
            {p && at != null && (
              <g pointerEvents="none"><line className="cu-cross" x1={g.X(at)} x2={g.X(at)} y1={m.t} y2={H - m.b} />
                {LINES.map((l) => p[l.k] != null && <circle key={l.k} className={`cu-spot ${l.cls}`} cx={g.X(at)} cy={g.Y(p[l.k] as number)} r={4.5} />)}</g>
            )}
          </svg>
        )}
        {p && at != null && (
          <div className="cu-tip" style={left ? { right: w - g.X(at) + 12 } : { left: g.X(at) + 12 }}>
            <b>{`${weekday(p[0]).slice(0, 3)} ${day(p[0])} ${p[0].slice(0, 4)}`}</b>
            {LINES.map((l) => p[l.k] != null && <p key={l.k}><span>{l.k === 1 && page.today === p[0] ? "Price now" : l.k === 1 ? "Close" : l.name}</span><b>{rs(p[l.k] as number)}</b></p>)}
            {did.map((x) => <p key={`${x.side}${x.price}`} className="cu-did"><span>{`${x.ids.map(short).join(", ")} ${x.side > 0 ? "bought" : "sold"}`}</span><b>{rs(x.price)}</b></p>)}
          </div>
        )}
      </div>
      <details className="cu-more">
        <summary>The last 20 sessions as a table</summary>
        <div className="ps-scroll">
          <table className="ps-table">
            <thead><tr><th>Day</th><th>Price</th><th>21-day average</th><th>50-day average</th><th className="cu-l">Trades</th></tr></thead>
            <tbody>
              {pts.slice(-20).reverse().map((x) => (
                <tr key={x[0]}><td className="ps-name">{day(x[0])}</td><td>{rs(x[1])}</td><td>{x[2] == null ? "—" : rs(x[2])}</td><td>{x[3] == null ? "—" : rs(x[3])}</td>
                  <td className="cu-l">{page.marks.filter((k) => k[0] === x[0]).map((k) => `${short(k[3])} ${k[1] > 0 ? "bought" : "sold"} at ${rs(k[2])}`).join(", ") || "none"}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </GlassPanel>
  );
}

function Rules() {
  return (
    <GlassPanel title="The rules" note="each account puts all its money in one position, buying only, nothing borrowed">
      <div className="ps-scroll">
        <table className="ps-table cu-rules cu-stack" role="table">
          <thead><tr><th>Strategy</th><th className="cu-l">Buys</th><th className="cu-l">Sells</th><th className="cu-l">Stop-loss</th></tr></thead>
          <tbody>
            {CUP_ROWS.map((r) => (
              <tr key={r.id} role="row"><td className="ps-name">{short(r.id)}<div className="pd-sub">{r.name}</div></td><td className="cu-l" data-l="Buys">{r.buys}</td><td className="cu-l" data-l="Sells">{r.sells}</td>
                <td className="cu-l" data-l="Stop-loss">{r.stop}</td></tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="ps-foot">Costs on every trade: 0.35% for buying and selling when a position is held for days, 0.15% for Cupid 5. That covers charges, taxes and slippage.</p>
    </GlassPanel>
  );
}

function Period({ title, share, hold, pick }: { title: string; share: string; hold: { end: number; fall: number }; pick: (r: CupRow) => CupRun }) {
  const cell = (end: number) => { const x = end - START_MONEY; return <td className={tone(x)}><b>{inr(x)}</b><div className="pd-sub">{`${x > 0 ? "+" : "−"}${Math.abs((100 * x) / START_MONEY).toLocaleString("en-IN", { maximumFractionDigits: 0 })}%`}</div></td>; };
  return (
    <>
      <h4 className="cu-h">{title}</h4>
      <p className="cu-p">{share}</p>
      <div className="ps-scroll">
        <table className="ps-table">
          <thead><tr><th>Strategy</th><th>Profit or loss</th><th title="The deepest fall from an earlier high of the account">Worst fall</th><th>Trades</th><th>Trades won</th><th>Average trade</th></tr></thead>
          <tbody>
            {CUP_ROWS.map((r) => { const x = pick(r); return (
              <tr key={r.id}><td className="ps-name">{short(r.id)}<div className="pd-sub">{r.name}</div></td>{cell(x.end)}<td className={tone(x.fall)}>{pct(x.fall, 1)}</td><td>{x.trades}</td><td>{x.won.toFixed(0)}%</td>
                <td className={tone(x.avg)}>{pct(x.avg, 1)}</td></tr>); })}
            <tr className="ps-total"><td>Just holding the share</td>{cell(hold.end)}<td className={tone(hold.fall)}>{pct(hold.fall, 1)}</td><td>1</td><td>—</td><td>—</td></tr>
          </tbody>
        </table>
      </div>
    </>
  );
}

function Backtest() {
  return (
    <GlassPanel title="Backtest" note="Cupid on NSE, ₹10,00,000 at the start of each period, after costs">
      <Period {...CUP_RISE} pick={(r) => r.rise} />
      <Period {...CUP_BEFORE} pick={(r) => r.before} />
      <div className="cu-honest">
        <h4>Do not expect these numbers</h4>
        <p className="cu-p"><b>This is one share, chosen after its price had already gone up almost 100 times.</b> In both periods simply holding it made more than any of the five.</p>
        <p className="cu-p">
          <b>The five are one bet, not five.</b> Up to four of them can hold the same share on the same day, so they win and lose together. And three times in 2026 the share fell 20% within one day
          (2 January, 8 July and 17 August). A stop-loss may not find a buyer on such a day.
        </p>
        <p className="cu-p">The exchange keeps Cupid under extra surveillance, so with real money some brokers do not allow same-day trades in it. The paper account of Cupid 5 does not feel that.</p>
        <p className="cu-p">{`The paper trades from ${START_IST} IST on are the real test. Use no real money before they have run for months.`}</p>
      </div>
    </GlassPanel>
  );
}

/** `part`: "next" goes above the live board (what each account does next), "more" below it (the chart, the rules, the backtest). */
export default function CupidShare({ summary, part }: { summary: Summary | null; part: "next" | "more" }) {
  const page = (summary?.status as { cupid_share?: Page } | undefined)?.cupid_share;
  if (part === "next" && !page) return null;
  return (
    <div className="cu" id={part === "more" ? "cupid-share" : undefined}>
      {part === "next" && page && <Next page={page} />}
      {part === "more" && page && page.chart.length > 1 && <Chart page={page} />}
      {part === "more" && <><Rules /><Backtest /></>}
      <style jsx global>{`
        .cu { display: flex; flex-direction: column; gap: 16px; scroll-margin-top: 16px; }
        .cu .ps-table .cu-l { text-align: left; }
        .cu .ps-table td { vertical-align: top; }
        .cu .cu-why, .cu .cu-rules td.cu-l { white-space: normal; min-width: 200px; line-height: 1.5; color: var(--text-muted); }
        .cu .cu-why { min-width: 215px; } .cu .cu-do { white-space: normal; min-width: 130px; }
        .cu-h { margin: 4px 0 2px; font-size: 13.5px; font-weight: 800; color: var(--text); }
        .cu .ps-scroll + .cu-h { margin-top: 20px; }
        .cu-p { margin: 0 0 10px; font-size: 13px; line-height: 1.6; color: var(--text-muted); max-width: 900px; }
        .cu-p b { color: var(--text); }
        .cu-honest { margin-top: 20px; }
        .cu-honest h4 { margin: 0 0 6px; font-size: 14px; font-weight: 800; color: var(--text); }
        .cu-key { display: flex; flex-wrap: wrap; gap: 6px 18px; font-size: 12px; color: var(--text-muted); margin-bottom: 8px; }
        .cu-key span { display: inline-flex; align-items: center; gap: 7px; }
        .cu-sw { width: 18px; height: 3px; border-radius: 2px; }
        .cu-sw.cu-price { background: var(--text); } .cu-sw.cu-a50 { background: var(--chart-s1); } .cu-sw.cu-a21 { background: var(--chart-s2); }
        .cu-plot { position: relative; }
        .cu-plot svg { display: block; touch-action: pan-y; outline-offset: 2px; }
        .cu-plot svg:focus-visible { outline: 2px solid var(--brand); border-radius: 6px; }
        .cu-grid { stroke: var(--chart-grid); } .cu-axis { stroke: var(--chart-axis); }
        .cu-tick { font-size: 11px; fill: var(--text-faint); font-variant-numeric: tabular-nums; }
        .cu-line { fill: none; stroke-width: 2; stroke-linejoin: round; stroke-linecap: round; }
        .cu-line.cu-price { stroke: var(--text); } .cu-line.cu-a50 { stroke: var(--chart-s1); } .cu-line.cu-a21 { stroke: var(--chart-s2); }
        .cu-dot.cu-price { fill: var(--text); } .cu-dot.cu-a50 { fill: var(--chart-s1); } .cu-dot.cu-a21 { fill: var(--chart-s2); }
        .cu-spot { stroke: var(--panel); stroke-width: 2; } .cu-spot.cu-price { fill: var(--text); } .cu-spot.cu-a50 { fill: var(--chart-s1); } .cu-spot.cu-a21 { fill: var(--chart-s2); }
        .cu-end { font-size: 11px; fill: var(--text-muted); } .cu-val { font-size: 12px; font-weight: 700; fill: var(--text); font-variant-numeric: tabular-nums; }
        .cu-buy { fill: var(--brand); stroke: var(--panel); stroke-width: 1.5; } .cu-sell { fill: var(--panel); stroke: var(--brand); stroke-width: 2; }
        .cu-cross { stroke: var(--chart-axis); stroke-width: 1; }
        .cu-tip { position: absolute; top: 14px; z-index: 2; pointer-events: none; min-width: 190px; padding: 9px 12px; border-radius: 10px; background: var(--tooltip); color: var(--tooltip-text);
          font-size: 12px; box-shadow: var(--shadow-md); }
        .cu-tip p { display: flex; justify-content: space-between; gap: 16px; margin: 4px 0 0; } .cu-tip span { color: var(--tooltip-muted); } .cu-tip p b { font-variant-numeric: tabular-nums; }
        .cu-did { border-top: 1px solid var(--chrome-border); padding-top: 4px; }
        .cu-more { margin-top: 10px; } .cu-more > summary { cursor: pointer; font-size: 12.5px; font-weight: 700; color: var(--brand); padding: 4px 0; }
        @media (max-width: 640px) {
          .cu .panel .panel-head { flex-wrap: wrap; row-gap: 2px; }
          .cu .panel .panel-note { white-space: normal; }
          .cu .cu-stack, .cu .cu-stack tbody { display: block; } .cu .cu-stack thead { display: none; }
          .cu .cu-stack tr { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 3px 14px; padding: 12px 0; border-bottom: 1px solid var(--panel-border); }
          .cu .cu-stack tr:first-child { padding-top: 0; } .cu .cu-stack tr:last-child { border-bottom: 0; }
          .cu .cu-stack tbody td { display: block; padding: 0; border: 0; min-width: 0; white-space: normal; } .cu .cu-stack tbody tr:hover td { background: none; }
          .cu .cu-next .cu-do { font-weight: 700; margin-top: 7px; } .cu .cu-next .cu-do + td { margin-top: 7px; }
          .cu .cu-next .cu-far { grid-column: 1 / -1; } .cu .cu-next .cu-far::after { content: " from the last price"; } .cu .cu-next .cu-none { display: none; }
          .cu .cu-next .cu-why, .cu .cu-rules td { grid-column: 1 / -1; }
          .cu .cu-rules td[data-l]::before { content: attr(data-l) ": "; font-weight: 700; color: var(--text); }
        }
      `}</style>
    </div>
  );
}
