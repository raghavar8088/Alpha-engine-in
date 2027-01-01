"use client";

// 13 Dec 2026 (the owner's "Equity Curve" column on the Delta Exchange Live Trading module's strategies tables, after
// Daily performance and Monthly performance): each strategy's equity curve, small enough for its row. Read only, from
// the days the row already holds (GET /live/desk/{desk}/days: its closed real trades' net P&L after Delta's fees, by IST
// close day, on every desk that lists it), drawn by the full panel's own rule (curvePoints): 0 at its start, then the
// running total after each day. So its last value is the full Equity curve's (View all details) to the cent, and its
// shape is that panel's "From the start". Open trades are not in it. Green while the total is above zero, red below.
// Hover for a day's date and running total; click (or Enter) opens View all details, which starts with the full curve.
// The line is drawn once its row nears the view (useRowSeen); the total and dates show at once.
import { memo, useEffect, useMemo, useState, type MouseEvent } from "react";
import { createPortal } from "react-dom";
import { curvePoints } from "../delta-live/EquityCurve";
import { DayMonthCell, monthCellHeight, monthCellKey, type StripDay } from "./dailyStrip";
import { MONTHS, pct } from "./format";
import { useRowSeen } from "./rowSeen";

/** The row's own "View all details" button, pressed (13 Dec 2026): an Equity curve cell opens exactly the details its
 *  row's button opens - the same strategy, capital basis and trades. Nothing happens in a row without one. */
export function openRowDetails(_id: string, el: HTMLElement): void {
  const tr = el.closest("tr");
  const b = tr ? Array.from(tr.querySelectorAll<HTMLButtonElement>("button"))
    .find((x) => /^view all details$/i.test(x.textContent?.trim() ?? "")) : undefined;
  b?.click();
}

const W = 132, H = 38, PAD = 3;
const dayMs = (iso: string) => Date.parse(`${iso}T00:00:00Z`);
const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const short = (iso: string) => `${+iso.slice(8, 10)} ${MONTHS[+iso.slice(5, 7) - 1]}`;
const full = (iso: string) => `${WEEKDAYS[new Date(dayMs(iso)).getUTCDay()]}, ${short(iso)} ${iso.slice(0, 4)}`;

/** The running total of `days` from `start` (an IST day, "2026-11-14"), as the full panel draws it. */
export function sparkPoints(days: StripDay[], start?: string | null) {
  return curvePoints(days.map((d) => ({ date: d.date, pnl: d.pnl, trades: d.trades ?? 0, wins: d.wins ?? 0 })), start);
}

type Tip = { i: number; x: number; y: number };

export const EquitySpark = memo(function EquitySpark({ id, label, days, start, capital, money, onOpen }: {
  /** the strategy's key, handed back to onOpen */
  id: string;
  /** its name, for the button's label */
  label: string;
  days: StripDay[];
  /** the IST day its first real trade opened: the curve's 0 sits there when it is before its first close day */
  start?: string | null;
  /** its capital (the row's daily boxes' and calendar's return basis): its total return from its start is the total as a
   *  % of it, as the full panel's Return card (13 Dec 2026, the owner). Absent or 0: no % */
  capital?: number;
  money: (n: number, signed?: boolean) => string;
  /** a click: open its full curve; absent, the row's own View all details button is pressed (openRowDetails) */
  onOpen?: (id: string, el: HTMLElement) => void }) {
  const [ref, seen] = useRowSeen<HTMLButtonElement>();
  const [tip, setTip] = useState<Tip | null>(null);
  useEffect(() => {          // the card is placed on the page, so any scroll drops it (as the day boxes' card)
    if (!tip) return;
    const off = () => setTip(null);
    window.addEventListener("scroll", off, true);
    return () => window.removeEventListener("scroll", off, true);
  }, [tip]);
  const pts = useMemo(() => sparkPoints(days, start), [days, start]);
  const g = useMemo(() => {
    if (pts.length < 2) return null;
    const vals = pts.map((p) => p.value);
    const lo = Math.min(0, ...vals), hi = Math.max(0, ...vals);
    const t0 = dayMs(pts[0].date), t1 = Math.max(dayMs(pts[pts.length - 1].date), t0 + 86400000);
    const x = (iso: string) => PAD + ((dayMs(iso) - t0) / (t1 - t0)) * (W - 2 * PAD);
    const y = (v: number) => PAD + (1 - (v - lo) / (hi - lo || 1)) * (H - 2 * PAD);
    const xs = pts.map((p) => x(p.date)), ys = pts.map((p) => y(p.value));
    const line = xs.map((px, i) => `${i ? "L" : "M"}${px.toFixed(1)},${ys[i].toFixed(1)}`).join("");
    const zero = y(0);
    const area = `${line}L${xs[xs.length - 1].toFixed(1)},${zero.toFixed(1)}L${xs[0].toFixed(1)},${zero.toFixed(1)}Z`;
    return { xs, ys, line, area, zero };
  }, [pts]);
  if (!pts.length) return null;
  const end = pts[pts.length - 1].value;
  const cls = end > 0 ? "up" : end < 0 ? "down" : "flat";
  const cap = capital && capital > 0 ? capital : null;
  const ret = (v: number) => (cap ? (100 * v) / cap : null);   // the full panel's Return: 100 × net ÷ its basis
  const capText = cap ? money(cap).replace(/^\+/, "") : "";      // an amount, not a gain: the tables' formats sign it
  const from = pts[0].date, to = pts[pts.length - 1].date;
  const span = from.slice(0, 4) === to.slice(0, 4) ? `${short(from)} – ${short(to)}`
    : `${short(from)} ${from.slice(0, 4)} – ${short(to)} ${to.slice(0, 4)}`;

  const onMove = (e: MouseEvent<SVGSVGElement>) => {
    if (!g) return;
    const r = e.currentTarget.getBoundingClientRect();
    const mx = ((e.clientX - r.left) / r.width) * W;
    let i = 0;
    for (let k = 1; k < g.xs.length; k += 1) if (Math.abs(g.xs[k] - mx) < Math.abs(g.xs[i] - mx)) i = k;
    const px = r.left + (g.xs[i] / W) * r.width, py = r.top + (g.ys[i] / H) * r.height;
    setTip((t) => (t && t.i === i ? t : { i, x: px, y: py }));
  };
  const at = tip ? pts[tip.i] : null;
  const dayPnl = tip && tip.i > 0 ? pts[tip.i].value - pts[tip.i - 1].value : null;

  return (
    <button ref={ref} type="button" className={`eqs ${cls}`}
      aria-label={`${label}: cumulative closed net P&L ${money(end, true)}${cap ? `, a total return of ${pct(ret(end))} on ${capText}` : ""} from ${full(from)} to ${full(to)}. Open its full equity curve and day-by-day record.`}
      title={`${cap ? `Total return since ${full(from)}: ${pct(ret(end))}, its ${money(end, true)} on ${capText} of capital (the basis of its daily boxes and calendar).\n` : ""}Open its full equity curve and day-by-day record (View all details)`}
      onClick={(e) => { e.stopPropagation(); setTip(null); (onOpen ?? openRowDetails)(id, e.currentTarget); }}>
      <span className="eqs-head">
        <span className="eqs-val">{money(end, true)}</span>
        {cap ? <span className="eqs-pct">{pct(ret(end))}</span> : null}
      </span>
      {seen && g ? (
        <svg className="eqs-svg" viewBox={`0 0 ${W} ${H}`} width={W} height={H} aria-hidden="true"
          onMouseMove={onMove} onMouseLeave={() => setTip(null)}>
          <line className="eqs-zero" x1={PAD} x2={W - PAD} y1={g.zero} y2={g.zero} />
          <path className="eqs-area" d={g.area} />
          <path className="eqs-line" d={g.line} />
          <circle className="eqs-end" cx={g.xs[g.xs.length - 1]} cy={g.ys[g.ys.length - 1]} r={2.4} />
          {tip ? <circle className="eqs-dot" cx={g.xs[tip.i]} cy={g.ys[tip.i]} r={3} /> : null}
        </svg>
      ) : <span className="eqs-svg" style={{ display: "block", width: W, height: H }} aria-hidden="true" />}
      <span className="eqs-dates">{span}</span>
      {tip && at && typeof document !== "undefined" ? createPortal(
        <span className="dst-tip eqs-tip" style={{ left: tip.x, top: tip.y - 8 }} role="tooltip">
          <b className="dst-tip-date">{full(at.date)}</b>
          <span className="dst-tip-seq">{tip.i === 0 ? "its start, before its first closed real trade" : "end of the IST day"}</span>
          <span className="dst-tip-row"><span>Cumulative net P&amp;L</span><b>{money(at.value, true)}</b></span>
          {cap ? <span className="dst-tip-row"><span>Return so far</span><b>{pct(ret(at.value))}</b></span> : null}
          {dayPnl !== null ? <span className="dst-tip-row"><span>That day</span><b>{money(dayPnl, true)}</b></span> : null}
        </span>, document.body) : null}
      <style jsx global>{`
        .eqs { display: inline-flex; flex-direction: column; align-items: flex-start; gap: 2px; padding: 2px 4px; margin: -2px -4px;
          border: 1px solid transparent; border-radius: 7px; background: none; font: inherit; color: inherit; text-align: left; cursor: pointer; }
        .eqs:hover, .eqs:focus-visible { border-color: var(--panel-border-hover); background: var(--canvas-soft); }
        .eqs-head { display: inline-flex; align-items: baseline; gap: 7px; white-space: nowrap; }
        .eqs-val { font-family: var(--font-data); font-size: 13px; font-weight: 800; font-variant-numeric: tabular-nums; white-space: nowrap; }
        .eqs-pct { font-family: var(--font-data); font-size: 11.5px; font-weight: 800; font-variant-numeric: tabular-nums; white-space: nowrap; }
        .eqs.up .eqs-val, .eqs.up .eqs-pct { color: var(--gain); }
        .eqs.down .eqs-val, .eqs.down .eqs-pct { color: var(--loss); }
        .eqs.flat .eqs-val, .eqs.flat .eqs-pct { color: var(--text-muted); }
        .eqs-svg { display: block; overflow: visible; }
        .eqs-zero { stroke: var(--panel-border); stroke-width: 1; stroke-dasharray: 2 2; }
        .eqs-line { fill: none; stroke-width: 1.6; stroke-linejoin: round; stroke-linecap: round; }
        .eqs-area { stroke: none; opacity: .12; }
        .eqs.up .eqs-line { stroke: var(--gain); }
        .eqs.up .eqs-area, .eqs.up .eqs-end, .eqs.up .eqs-dot { fill: var(--gain); }
        .eqs.down .eqs-line { stroke: var(--loss); }
        .eqs.down .eqs-area, .eqs.down .eqs-end, .eqs.down .eqs-dot { fill: var(--loss); }
        .eqs.flat .eqs-line { stroke: var(--text-muted); }
        .eqs.flat .eqs-area, .eqs.flat .eqs-end, .eqs.flat .eqs-dot { fill: var(--text-muted); }
        .eqs-dot { stroke: var(--panel); stroke-width: 1.5; }
        .eqs-dates { font-size: 10.5px; color: var(--text-faint); white-space: nowrap; font-variant-numeric: tabular-nums; }
        .eqs-tip { min-width: 190px; }
      `}</style>
    </button>
  );
});

// ── the two columns, for any strategies table that has Daily performance (13 Dec 2026, the owner: "do this for all the
// strategies tables in this application") ─────────────────────────────────────────────────────────────────────────────
export const MONTH_HEAD_TITLE = "Its own trading calendar, one month at a time: the latest month with a closed trade first, "
  + "‹ › for the others, the month's return beside its name. A day on which it closed a trade shows its date and, under it, "
  + "that day's return on the capital its daily boxes use (its net P&L where there is none), shaded green or red by its size "
  + "against its biggest day; a day without one shows only its date; the latest day is outlined. Hover a day for its card. "
  + "Sorts by the return of the month it shows first.";
export const EQ_HEAD_TITLE = "The running total of its closed trades' net P&L after costs, one point for each day it closed a "
  + "trade, from 0 before its first: the same curve as its full Equity curve in View all details, whose last value it "
  + "always equals. Open trades are not in it. Green above zero, red below. Beside the total, its total return from its "
  + "start: the total as a % of its capital (the basis of its daily boxes and calendar), as the full curve's Return card. "
  + "Hover the line for a day's total; click it for the full curve and its day-by-day record. Sorts by the total.";

/** A strategy row's Monthly performance and Equity curve cells, from the same days and return basis as its Daily
 *  performance boxes. `days` null: still being read (`state`); `cellProps` go on both cells (e.g. a table's own marker). */
export function MonthEquityTds({ id, label, days, capital, money, start, state = "ready", near = true, cellProps }: {
  id: string; label: string; days: StripDay[] | null; capital?: number; money: (n: number, signed?: boolean) => string;
  start?: string | null; state?: "ready" | "loading" | "error"; cellProps?: Record<string, string>;
  /** false: the row is far from the screen; its cells keep what a sort reads, the pictures come when it is near */
  near?: boolean }) {
  const has = !!days && days.length > 0;
  const empty = <span className="dst-count">{state === "loading" ? "…" : "—"}</span>;
  return (<>
    <td {...cellProps} className="mec-mon" data-sort={has ? (monthCellKey(days!, capital)?.toFixed(4) ?? "") : ""}>
      {has && near ? <DayMonthCell days={days!} capital={capital} money={money} />
        : has ? <span className="dst-count" style={{ display: "inline-block", minHeight: monthCellHeight(days!) }}>…</span> : empty}
    </td>
    <td {...cellProps} className="mec-eq" data-sort={has ? days!.reduce((a, d) => a + d.pnl, 0).toFixed(4) : ""}>
      {has && near ? <EquitySpark id={id} label={label} days={days!} start={start} capital={capital} money={money} /> : has ? <span className="dst-count">…</span> : empty}
    </td>
    <style jsx global>{`
      .mec-mon, .mec-eq { text-align: left !important; }
      .mec-mon { min-width: 318px; }
      .mec-eq { min-width: 150px; }
    `}</style>
  </>);
}
