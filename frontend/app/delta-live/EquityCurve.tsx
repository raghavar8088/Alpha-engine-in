"use client";

// 6 Dec 2026 (the owner's screenshot of the Live Trading page's "Equity" chart: "add this equity curve for the Delta
// Exchange Live Trading module main, and for gold and btc, and for the sub set of the strategies"), and the same day the
// owner's design ("change this design like this exactly"): a header with a Strategy (or Desk) picker and a Period
// picker, six figure cards, the curve with its axes and hover, the figures under it, and what it counts. Read only, from
// what the page already reads: a book's real-money days (the status's results.by_day - the strategy-level one for a desk
// or a set, as its boxes count - or each book's own added up for all desks, so each real trade counts once there), and
// each strategy's own days (GET /live/desk/{desk}/days). The curve is the running total of the net P&L after Delta's
// fees of the CLOSED real trades, one point for each IST day a real trade closed, from 0 on the day before the first; so
// at "All time" its last point is the "All" figure of the same boxes. Open trades are not in it: their P&L now is shown
// under it.
import { useEffect, useMemo, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { usd } from "../premium-strategies/LiveDelta";

export type EqDay = { date: string; pnl: number; trades: number; wins: number };
/** The server's own figures of a series over all its closed real trades (each trade counted, not day ends). */
export type EqStats = { net: number; trades: number; wins: number; maxDd?: number | null; returnPct?: number | null;
  /** the money a Return % is taken on (the most margin the book held at one time) */
  basisUsd?: number | null };
export type EqSeries = { key: string; label: string; days: EqDay[]; stats?: EqStats | null; openUsd: number; openN: number;
  /** when its first real trade opened (epoch seconds): where "From the start" begins (6 Dec 2026, the owner's ask) */
  startedAt?: number | null };

/** How the panel writes its money and words its trades. The same panel shows each strategy's curve in every "View all
 *  details" (6 Dec 2026, the owner's ask): rupees or dollars, real or paper trades. Absent: Delta's real-money dollars,
 *  as this page shows them. (`basisUsd` and `openUsd` above are then in this unit.) */
export type EqKind = {
  /** an amount; `signed`: with its + or − (a gain), else as a balance */
  money: (v: number, signed?: boolean) => string;
  /** the amounts' unit, for the axis: "USD", "INR" */
  unit: string;
  /** a trade, in words: "real trade", "paper trade" */
  trade: string;
  /** what its P&L is net of: "after Delta's fees" */
  after: string;
  /** a day, in words: "IST day", "trading day" */
  day: string;
  /** the note's lead: "Real money", "Paper" */
  lead: string;
  /** the Return card's tip, given the money a Return % is taken on (null: none) */
  returnTip: (basis: number | null) => string;
};
export const DELTA_KIND: EqKind = {
  money: (v, signed) => usd(v, signed),
  unit: "USD", trade: "real trade", after: "after Delta's fees", day: "IST day", lead: "Real money",
  returnTip: (b) => (b ? `Net P&L ÷ the most margin held at one time (${usd(b)}), the Total return basis of the boxes.`
    : "No one margin to take a return on here: each book has its own."),
};

/** Several day lists as one, the same date added up, oldest first. */
export function addDays(...lists: (EqDay[] | null | undefined)[]): EqDay[] {
  const m = new Map<string, EqDay>();
  for (const xs of lists) {
    for (const d of xs ?? []) {
      const x = m.get(d.date) ?? { date: d.date, pnl: 0, trades: 0, wins: 0 };
      x.pnl += Number(d.pnl) || 0;
      x.trades += Number(d.trades) || 0;
      x.wins += Number(d.wins) || 0;
      m.set(d.date, x);
    }
  }
  return [...m.values()].sort((a, b) => a.date.localeCompare(b.date));
}

// ── days and dates ─────────────────────────────────────────────────────────────────────────────────────────────────────
const DAY_MS = 86400000;
const dayMs = (iso: string) => Date.parse(`${iso}T00:00:00Z`);
const isoOf = (ms: number) => new Date(ms).toISOString().slice(0, 10);
const shift = (iso: string, n: number) => isoOf(dayMs(iso) + n * DAY_MS);
const todayIst = () => isoOf(Date.now() + 19800000);
const longDate = (iso: string) => new Date(dayMs(iso)).toLocaleDateString("en-US",
  { timeZone: "UTC", month: "short", day: "2-digit", year: "numeric" });
const shortDate = (iso: string) => new Date(dayMs(iso)).toLocaleDateString("en-US",
  { timeZone: "UTC", month: "short", day: "2-digit" });

// The Period picker, in this order (an array: an object's number-like keys would sort ahead of "all"). "From the start"
// (the default) = from the IST day the desk, set or strategy took its first real trade to today; "Last N days" = the N
// IST days ending today, today counted. The owner added 1 to 6 days and "from the start" on 6 Dec 2026.
type PeriodKey = "all" | "1" | "2" | "3" | "4" | "5" | "6" | "7" | "14" | "30" | "month" | "prev";
const PERIODS: { k: PeriodKey; name: string; days?: number }[] = [
  { k: "all", name: "From the start" },
  ...([1, 2, 3, 4, 5, 6, 7, 14, 30] as const).map((n) => ({ k: String(n) as PeriodKey, name: `Last ${n} day${n === 1 ? "" : "s"}`, days: n })),
  { k: "month", name: "This month" },
  { k: "prev", name: "Last month" },
];
/** A period's first and last IST day (both counted); `first` = the series' first day, for All time. */
function periodRange(k: PeriodKey, first: string | null, today: string): [string, string] {
  const n = PERIODS.find((p) => p.k === k)?.days;
  if (n) return [shift(today, -(n - 1)), today];
  switch (k) {
    case "month": return [`${today.slice(0, 7)}-01`, today];
    case "prev": {
      const start = isoOf(Date.UTC(Number(today.slice(0, 4)), Number(today.slice(5, 7)) - 2, 1));
      return [start, shift(`${today.slice(0, 7)}-01`, -1)];
    }
    default: return [first ?? today, today];
  }
}

/** An epoch second's IST day, "2026-11-14". */
const istDayOf = (t: number) => isoOf(t * 1000 + 19800000);

/** The curve: 0 at the start - the day before the first day, or `start` (the first real trade's day) when that is
 *  earlier - then the running total after each day. */
export function curvePoints(days: EqDay[], start?: string | null): { date: string; value: number }[] {
  if (!days.length) return [];
  let run = 0;
  const before = shift(days[0].date, -1);
  const out = [{ date: start && start < before ? start : before, value: 0 }];
  for (const d of days) {
    run += d.pnl;
    out.push({ date: d.date, value: Math.round(run * 10000) / 10000 });
  }
  return out;
}

const pct = (v: number | null | undefined) =>
  v === null || v === undefined || Number.isNaN(v) ? "—" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(2)}%`;
const tone = (v: number | null | undefined) => (!v ? "" : v > 0 ? "gain" : "loss");

// ── icons (stroke icons on a 24 grid) ──────────────────────────────────────────────────────────────────────────────────
const ICONS = {
  chart: <><path d="M3 3v18h18" /><path d="M8 17v-5" /><path d="M13 17V8" /><path d="M18 17v-9" /></>,
  up: <><polyline points="22 7 13.5 15.5 8.5 10.5 2 17" /><polyline points="16 7 22 7 22 13" /></>,
  down: <><polyline points="22 17 13.5 8.5 8.5 13.5 2 7" /><polyline points="16 17 22 17 22 11" /></>,
  layers: <><polygon points="12 2 2 7 12 12 22 7 12 2" /><polyline points="2 17 12 22 22 17" /><polyline points="2 12 12 17 22 12" /></>,
  calendar: <><rect x="3" y="4" width="18" height="18" rx="2" /><line x1="16" y1="2" x2="16" y2="6" /><line x1="8" y1="2" x2="8" y2="6" /><line x1="3" y1="10" x2="21" y2="10" /></>,
  target: <><circle cx="12" cy="12" r="10" /><circle cx="12" cy="12" r="6" /><circle cx="12" cy="12" r="2" /></>,
  bars: <><line x1="18" y1="20" x2="18" y2="10" /><line x1="12" y1="20" x2="12" y2="4" /><line x1="6" y1="20" x2="6" y2="14" /></>,
  info: <><circle cx="12" cy="12" r="10" /><line x1="12" y1="16" x2="12" y2="12" /><line x1="12" y1="8" x2="12.01" y2="8" /></>,
  chevron: <polyline points="6 9 12 15 18 9" />,
} satisfies Record<string, ReactNode>;
type IconName = keyof typeof ICONS;
function Icon({ name, size = 18 }: { name: IconName; size?: number }) {
  return (
    <svg viewBox="0 0 24 24" width={size} height={size} fill="none" stroke="currentColor" strokeWidth={2}
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">{ICONS[name]}</svg>
  );
}

// ── the chart ──────────────────────────────────────────────────────────────────────────────────────────────────────────
/** Round tick values covering lo..hi, about `n` of them. */
function niceTicks(lo: number, hi: number, n = 7): number[] {
  if (!(hi > lo)) hi = lo + 1;
  const raw = (hi - lo) / n;
  const p = 10 ** Math.floor(Math.log10(raw));
  const m = raw / p;
  const step = (m <= 1 ? 1 : m <= 2 ? 2 : m <= 2.5 ? 2.5 : m <= 5 ? 5 : 10) * p;
  const a = Math.floor(lo / step);
  const b = Math.ceil(hi / step);
  const out: number[] = [];
  for (let i = a; i <= b; i++) out.push(Math.round(i * step * 1e6) / 1e6);
  return out;
}

function CurveChart({ pts, height = 300, subject, kind = DELTA_KIND }: { pts: { date: string; value: number }[];
  height?: number; subject: string; kind?: EqKind }) {
  const usd = kind.money;
  const wrapRef = useRef<HTMLDivElement>(null);
  const [w, setW] = useState(900);
  const [hover, setHover] = useState<number | null>(null);
  useEffect(() => {
    const el = wrapRef.current;
    if (!el) return;
    const fit = () => setW(Math.max(300, Math.round(el.clientWidth)));
    fit();
    const ro = new ResizeObserver(fit);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  const narrow = w < 560;
  const pl = narrow ? 64 : 92;
  const pr = narrow ? 72 : 96;
  const pt = 18;
  const pb = narrow ? 50 : 58;
  const H = height;
  const g = useMemo(() => {
    const vals = pts.map((p) => p.value);
    const ticks = niceTicks(Math.min(0, ...vals), Math.max(0, ...vals), narrow ? 5 : 7);
    const lo = ticks[0];
    const hi = ticks[ticks.length - 1];
    const t0 = dayMs(pts[0].date);
    const t1 = Math.max(dayMs(pts[pts.length - 1].date), t0 + DAY_MS);
    const iw = w - pl - pr;
    const ih = H - pt - pb;
    const x = (iso: string) => pl + ((dayMs(iso) - t0) / (t1 - t0)) * iw;
    const y = (v: number) => pt + (1 - (v - lo) / (hi - lo)) * ih;
    const xs = pts.map((p) => x(p.date));
    const ys = pts.map((p) => y(p.value));
    const line = xs.map((px, i) => `${i ? "L" : "M"}${px.toFixed(1)},${ys[i].toFixed(1)}`).join("");
    const base = pt + ih;
    const area = `${line}L${xs[xs.length - 1].toFixed(1)},${base}L${xs[0].toFixed(1)},${base}Z`;
    // date ticks: whole days, spaced so the labels never touch; the last day always labelled
    const span = Math.round((t1 - t0) / DAY_MS);
    const room = Math.max(2, Math.floor(iw / (narrow ? 64 : 78)));
    const step = [1, 2, 3, 4, 7, 14, 21, 30, 60, 90].find((s) => span / s <= room) ?? Math.ceil(span / room);
    const xt: string[] = [];
    for (let d = 0; d <= span; d += step) xt.push(isoOf(t0 + d * DAY_MS));
    const last = isoOf(t1);
    if (xt[xt.length - 1] !== last) {
      if (xt.length > 1 && x(last) - x(xt[xt.length - 1]) < (narrow ? 54 : 62)) xt.pop();
      xt.push(last);
    }
    return { ticks, x, y, xs, ys, line, area, base, xt, iw, ih };
  }, [pts, w, H, narrow, pl, pr, pb]);

  const n = pts.length;
  const pick = (clientX: number) => {
    const r = wrapRef.current?.getBoundingClientRect();
    if (!r) return;
    const fx = clientX - r.left;
    let best = 0;
    for (let i = 1; i < n; i++) if (Math.abs(g.xs[i] - fx) < Math.abs(g.xs[best] - fx)) best = i;
    setHover(best);
  };
  const onKey = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
      e.preventDefault();
      setHover((h) => Math.min(n - 1, Math.max(0, (h ?? n - 1) + (e.key === "ArrowRight" ? 1 : -1))));
    } else if (e.key === "Home") { e.preventDefault(); setHover(0); }
    else if (e.key === "End") { e.preventDefault(); setHover(n - 1); }
    else if (e.key === "Escape") setHover(null);
  };
  const lastV = pts[n - 1].value;
  const h = hover;
  const gradId = `eqc-grad-${subject.replace(/[^a-z0-9]/gi, "")}`;
  return (
    <div ref={wrapRef} className="eqc-plot" tabIndex={0} role="img"
      aria-label={`${subject}: the cumulative net P&L from ${longDate(pts[0].date)} to ${longDate(pts[n - 1].date)}, ending at ${usd(lastV, true)}. Use the arrow keys to read each day.`}
      onPointerMove={(e) => pick(e.clientX)} onPointerDown={(e) => pick(e.clientX)} onPointerLeave={() => setHover(null)}
      onKeyDown={onKey} onBlur={() => setHover(null)}>
      <svg width={w} height={H} viewBox={`0 0 ${w} ${H}`} aria-hidden="true" focusable="false">
        <defs>
          <linearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" style={{ stopColor: "var(--chart-s1)", stopOpacity: 0.26 }} />
            <stop offset="100%" style={{ stopColor: "var(--chart-s1)", stopOpacity: 0.02 }} />
          </linearGradient>
        </defs>
        {g.ticks.map((v) => (
          <g key={v}>
            <line x1={pl} x2={w - pr} y1={g.y(v)} y2={g.y(v)} stroke="var(--chart-grid)" strokeWidth={1}
              strokeDasharray={v === 0 ? undefined : "4 4"} />
            <text x={pl - 10} y={g.y(v)} dy="0.35em" textAnchor="end" className="eqc-ytick">{usd(v)}</text>
          </g>
        ))}
        <line x1={pl} x2={w - pr} y1={g.base} y2={g.base} stroke="var(--chart-axis)" strokeWidth={1} />
        {g.xt.map((d, i) => (
          <g key={d}>
            <line x1={g.x(d)} x2={g.x(d)} y1={g.base} y2={g.base + 5} stroke="var(--chart-axis)" strokeWidth={1} />
            <text x={g.x(d)} y={g.base + 18} textAnchor="middle" className="eqc-xtick">{shortDate(d)}</text>
            {(i === 0 || i === g.xt.length - 1) && (
              <text x={g.x(d)} y={g.base + 31} textAnchor="middle" className="eqc-xtick">{d.slice(0, 4)}</text>
            )}
          </g>
        ))}
        <text x={pl + g.iw / 2} y={H - 6} textAnchor="middle" className="eqc-axis-t">Date</text>
        <text transform={`translate(14 ${pt + g.ih / 2}) rotate(-90)`} textAnchor="middle"
          className="eqc-axis-t">{narrow ? `P&L (${kind.unit})` : `Cumulative P&L (${kind.unit})`}</text>
        <path d={g.area} fill={`url(#${gradId})`} />
        <path d={g.line} fill="none" stroke="var(--chart-s1)" strokeWidth={2.5} strokeLinejoin="round" strokeLinecap="round" />
        {h !== null && (
          <>
            <line x1={g.xs[h]} x2={g.xs[h]} y1={pt} y2={g.base} stroke="var(--text-faint)" strokeWidth={1} strokeDasharray="4 4" />
            <circle cx={g.xs[h]} cy={g.ys[h]} r={5} fill="var(--chart-s1)" stroke="var(--panel)" strokeWidth={2} />
          </>
        )}
        <circle cx={g.xs[n - 1]} cy={g.ys[n - 1]} r={5.5} fill="var(--panel)" stroke="var(--chart-s1)" strokeWidth={2.5} />
      </svg>
      {/* the last value beside the last point; on a narrow chart above it, to its left, so it never leaves the card */}
      <span className={`eqc-last ${tone(lastV)}`} style={narrow
        ? { left: g.xs[n - 1] + 6, top: g.ys[n - 1] - 16, transform: "translate(-100%, -50%)" }
        : { left: g.xs[n - 1] + 12, top: g.ys[n - 1] }}>{usd(lastV, true)}</span>
      {h !== null && (
        <span className="eqc-tip" style={{ left: Math.min(Math.max(g.xs[h], 74), w - 74), top: Math.max(0, g.ys[h] - 66) }}>
          <span className="eqc-tip-d">{longDate(pts[h].date)}{h === 0 ? " · start" : ""}</span>
          <b>{usd(pts[h].value, true)}</b>
        </span>
      )}
      <table className="eqc-sr">
        <caption>{subject}: cumulative net P&amp;L at each day end</caption>
        <thead><tr><th scope="col">Day</th><th scope="col">{`Cumulative P&L (${kind.unit})`}</th></tr></thead>
        <tbody>{pts.map((p) => <tr key={p.date}><td>{longDate(p.date)}</td><td>{usd(p.value, true)}</td></tr>)}</tbody>
      </table>
    </div>
  );
}

// ── the panel ──────────────────────────────────────────────────────────────────────────────────────────────────────────
export default function EquityCurve({ title, pickLabel = "Strategy", series, basis, plotNote, wait, why,
  kind = DELTA_KIND, until }: {
  /** e.g. "Equity · Bitcoin desk" */
  title: string;
  /** the first picker's name: "Strategy" on a desk, set or view; "Desk" for all desks */
  pickLabel?: string;
  /** series[0] is the whole (all strategies, all desks); the rest are what the picker offers */
  series: EqSeries[];
  /** whose closed real trades the curve adds up, for the line at the bottom */
  basis: string;
  /** the line under "Equity Curve" */
  plotNote?: string;
  /** still loading: no "no closed trades" yet */
  wait?: boolean;
  /** the figures could not be read: why */
  why?: string | null;
  /** its money and words; absent: Delta's real-money dollars */
  kind?: EqKind;
  /** the last day of a record that ended before today (a backtest): every period ends there; absent, today */
  until?: string;
}) {
  const usd = kind.money;
  const [sel, setSel] = useState<string | null>(null);
  const [period, setPeriod] = useState<PeriodKey>("all");
  // the panel's own width picks its layout (the page's column is narrower than the window beside the sidebar)
  const boxRef = useRef<HTMLElement>(null);
  const [size, setSize] = useState<"xl" | "l" | "m" | "s">("xl");
  useEffect(() => {
    const el = boxRef.current;
    if (!el) return;
    const fit = () => {
      const bw = el.clientWidth;
      setSize(bw >= 1180 ? "xl" : bw >= 900 ? "l" : bw >= 560 ? "m" : "s");
    };
    fit();
    const ro = new ResizeObserver(fit);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  const s: EqSeries | undefined = series.find((x) => x.key === sel) ?? series[0];
  const today = until ?? todayIst();
  // "From the start": the day of its first real trade (the server's first_at), or of its first close when unknown
  const startDay = s?.startedAt ? istDayOf(s.startedAt) : null;
  const firstClose = s?.days[0]?.date ?? null;
  const first = startDay && (!firstClose || startDay < firstClose) ? startDay : firstClose;
  const [from, to] = periodRange(period, first, today);
  const days = useMemo(() => (s?.days ?? []).filter((d) => d.date >= from && d.date <= to), [s, from, to]);
  const pts = useMemo(() => curvePoints(days, period === "all" ? startDay : null), [days, period, startDay]);

  // the figures: the server's own over every trade at All time, else this period's days added up
  const sum = days.reduce((a, d) => ({ net: a.net + d.pnl, trades: a.trades + d.trades, wins: a.wins + d.wins }),
    { net: 0, trades: 0, wins: 0 });
  const whole = period === "all" && s?.stats ? s.stats : null;
  const net = whole ? whole.net : sum.net;
  const trades = whole ? whole.trades : sum.trades;
  const wins = whole ? whole.wins : sum.wins;
  let top = 0;
  let fall = 0;
  for (const p of pts) { top = Math.max(top, p.value); fall = Math.min(fall, p.value - top); }
  const perTrade = whole?.maxDd !== null && whole?.maxDd !== undefined;
  const maxDd = perTrade ? Math.min(Number(whole?.maxDd), fall) : fall;
  const basisUsd = s?.stats?.basisUsd ?? null;
  const ret = whole && whole.returnPct !== undefined ? whole.returnPct : basisUsd ? (100 * net) / basisUsd : null;
  const rangeText = (p: (typeof PERIODS)[number]) => {
    const [a, b] = periodRange(p.k, first, today);
    if (a === b) return `${p.name} · ${longDate(a)}`;
    return p.k === "all" ? `${p.name} · ${longDate(a)} – ${longDate(b)}` : `${p.name} · ${shortDate(a)} – ${longDate(b)}`;
  };
  const opts = series.slice(1);
  const kpis: { k: string; v: string; icon: IconName; cls: string; tip: string }[] = [
    { k: "Net P&L", v: usd(net, true), icon: net < 0 ? "down" : "up", cls: tone(net),
      tip: `The closed ${kind.trade}s' net P&L ${kind.after}, in the period shown.` },
    { k: "Total Trades", v: String(trades), icon: "layers", cls: "", tip: `Closed ${kind.trade}s in the period shown.` },
    { k: "Trading Days", v: String(days.length), icon: "calendar", cls: "",
      tip: `${kind.day.charAt(0).toUpperCase()}${kind.day.slice(1)}s on which a ${kind.trade} closed.` },
    { k: "Win Rate", v: trades ? `${((100 * wins) / trades).toFixed(1)}%` : "—", icon: "target", cls: "",
      tip: `Closed ${kind.trade}s that made money ${kind.after}, of all closed.` },
    { k: "Max Drawdown", v: usd(maxDd, true), icon: "down", cls: maxDd < 0 ? "loss" : "",
      tip: perTrade ? "The deepest fall of the running P&L from its peak, trade by trade."
        : "The deepest fall of the curve from its peak, at day ends." },
    { k: "Return", v: pct(ret), icon: "bars", cls: tone(ret), tip: kind.returnTip(basisUsd) },
  ];
  return (
    <section ref={boxRef} className={`eqc eqc-${size}`} aria-label={title}>
      <header className="eqc-head">
        <div className="eqc-title">
          <span className="eqc-logo"><Icon name="chart" size={22} /></span>
          <span>
            <h3>{title}</h3>
            <span className="eqc-sub">Equity Curve &amp; Performance Analytics</span>
          </span>
        </div>
        <div className="eqc-ctrls">
          <label className="eqc-ctrl">
            <span className="eqc-ctrl-k">{pickLabel}</span>
            <span className="eqc-sel">
              <select value={s?.key ?? ""} onChange={(e) => setSel(e.target.value)} disabled={!opts.length}>
                {series.map((o) => <option key={o.key} value={o.key}>{o.label}</option>)}
              </select>
              <span className="eqc-chev"><Icon name="chevron" size={16} /></span>
            </span>
          </label>
          <label className="eqc-ctrl">
            <span className="eqc-ctrl-k">Period</span>
            <span className="eqc-sel eqc-sel-date">
              <span className="eqc-cal"><Icon name="calendar" size={16} /></span>
              <select value={period} onChange={(e) => setPeriod(e.target.value as PeriodKey)}>
                {PERIODS.map((p) => <option key={p.k} value={p.k}>{rangeText(p)}</option>)}
              </select>
              <span className="eqc-chev"><Icon name="chevron" size={16} /></span>
            </span>
          </label>
        </div>
      </header>

      <div className="eqc-kpis">
        {kpis.map((c) => (
          <div key={c.k} className="eqc-kpi" title={c.tip}>
            <span className={`eqc-kpi-i ${c.cls}`}><Icon name={c.icon} size={20} /></span>
            <span className="eqc-kpi-t">
              <span className="eqc-kpi-k">{c.k}</span>
              <span className={`eqc-kpi-v ${c.cls}`} title={c.v}>{c.v}</span>
            </span>
          </div>
        ))}
      </div>

      <div className="eqc-card">
        <div className="eqc-card-h">
          <span className="eqc-card-t">Equity Curve <span className="eqc-i" title={basis}><Icon name="info" size={15} /></span></span>
          <span className="eqc-card-s">{plotNote ?? `Cumulative strategy P&L (${kind.unit})`}</span>
        </div>
        {pts.length >= 2 ? (
          <CurveChart key={`${s?.key}:${period}`} pts={pts} kind={kind}
            subject={`${title}${s && s !== series[0] ? ` · ${s.label}` : ""}`} />
        ) : (
          <div className="eqc-empty">{why ? `The figures could not be read: ${why}` : wait ? "Loading…"
            : period === "all" ? `The curve appears once a ${kind.trade} has closed.` : `No ${kind.trade} closed in this period.`}</div>
        )}
      </div>

      <div className="eqc-foot">
        <div><span className="eqc-f-k">Closed</span><b className={tone(sum.net)}>{usd(sum.net, true)}</b></div>
        <div><span className="eqc-f-k">Total Trades</span><b>{sum.trades}</b></div>
        <div><span className="eqc-f-k">Trading Days</span><b>{days.length}</b></div>
        <div><span className="eqc-f-k">Day-end Peak</span><b className={tone(top)}>{usd(top, true)}</b></div>
        <div><span className="eqc-f-k">Fall from the Peak</span><b className={fall < 0 ? "loss" : ""}>{usd(fall, true)}</b></div>
        <div><span className="eqc-f-k">Open Now</span>
          <span className="eqc-f-row">
            <b className={s?.openN ? tone(s.openUsd) : ""}>{s?.openN ? usd(s.openUsd, true) : "0"}</b>
            <span className="eqc-f-s">{`(${s?.openN ?? 0} open, not in the curve)`}</span>
          </span></div>
      </div>

      <p className="eqc-note">
        <span className="eqc-note-i"><Icon name="info" size={16} /></span>
        <span><b>{`${kind.lead}:`}</b>{` the running total of ${basis}, ${kind.after}, at the end of each ${kind.day} a trade closed.`}</span>
      </p>

      <style jsx>{`
        .eqc { display: flex; flex-direction: column; gap: 14px; padding: 20px; background: var(--panel);
          border: 1px solid var(--panel-border); border-radius: 18px; box-shadow: var(--shadow-sm); min-width: 0; }
        .eqc-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 14px 20px; flex-wrap: wrap; }
        .eqc-title { display: flex; align-items: center; gap: 14px; min-width: 0; }
        .eqc-logo { flex: none; display: inline-flex; align-items: center; justify-content: center; width: 46px; height: 46px;
          border-radius: 12px; background: var(--brand-dim); color: var(--chart-s1); }
        .eqc-title h3 { margin: 0; font-family: var(--font-display); font-size: 21px; font-weight: 800; color: var(--text);
          line-height: 1.2; }
        .eqc-sub { display: block; margin-top: 3px; font-size: 13.5px; color: var(--text-muted); }
        .eqc-ctrls { display: flex; gap: 14px; flex-wrap: wrap; }
        .eqc-ctrl { display: flex; flex-direction: column; gap: 5px; min-width: 0; }
        .eqc-ctrl-k { font-size: 12px; color: var(--text-muted); }
        .eqc-sel { position: relative; display: inline-flex; align-items: center; }
        .eqc-sel select { appearance: none; -webkit-appearance: none; font: inherit; font-size: 13.5px; color: var(--text);
          background: var(--panel); border: 1px solid var(--panel-border); border-radius: 9px; padding: 8px 34px 8px 12px;
          min-width: 170px; max-width: 100%; cursor: pointer; }
        .eqc-sel-date select { padding-left: 36px; min-width: 270px; }
        .eqc-sel select:focus-visible { outline: 2px solid var(--chart-s1); outline-offset: 1px; }
        .eqc-sel select:disabled { cursor: default; color: var(--text-muted); }
        .eqc-chev, .eqc-cal { position: absolute; display: inline-flex; pointer-events: none; color: var(--text-muted); }
        .eqc-chev { right: 11px; }
        .eqc-cal { left: 12px; }
        .eqc-kpis { display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 12px; }
        .eqc-kpi { display: flex; align-items: center; gap: 12px; padding: 14px; border: 1px solid var(--panel-border);
          border-radius: 12px; background: var(--panel); min-width: 0; }
        .eqc-kpi-i { flex: none; display: inline-flex; align-items: center; justify-content: center; width: 40px; height: 40px;
          border-radius: 10px; background: var(--canvas-soft); color: var(--text-muted); }
        .eqc-kpi-i.gain { background: var(--gain-dim); color: var(--gain); }
        .eqc-kpi-i.loss { background: var(--loss-dim); color: var(--loss); }
        .eqc-kpi-t { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
        .eqc-kpi-k { font-size: 12.5px; color: var(--text-muted); white-space: nowrap; }
        .eqc-kpi-v { font-family: var(--font-display); font-size: 21px; font-weight: 800; color: var(--text);
          font-variant-numeric: tabular-nums; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
        .eqc-kpi-v.gain { color: var(--gain); }
        .eqc-kpi-v.loss { color: var(--loss); }
        .eqc-card { border: 1px solid var(--panel-border); border-radius: 14px; padding: 16px 18px 10px; min-width: 0; }
        .eqc-card-h { display: flex; flex-direction: column; gap: 2px; margin-bottom: 6px; }
        .eqc-card-t { display: inline-flex; align-items: center; gap: 8px; font-family: var(--font-display); font-size: 17px;
          font-weight: 800; color: var(--text); }
        .eqc-i { display: inline-flex; color: var(--text-faint); cursor: help; }
        .eqc-card-s { font-size: 12.5px; color: var(--text-muted); }
        .eqc-empty { padding: 48px 8px; text-align: center; color: var(--text-faint); font-size: 13px; }
        .eqc-foot { display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); border: 1px solid var(--panel-border);
          border-radius: 12px; }
        .eqc-foot > div { display: flex; flex-direction: column; gap: 3px; padding: 12px 18px; min-width: 0; }
        .eqc-foot > div + div { border-left: 1px solid var(--panel-border); }
        .eqc-f-k { font-size: 12.5px; color: var(--text-muted); }
        .eqc-f-row { display: flex; align-items: baseline; gap: 6px; flex-wrap: wrap; }
        .eqc-foot b { font-family: var(--font-display); font-size: 19px; font-weight: 800; color: var(--text);
          font-variant-numeric: tabular-nums; }
        .eqc-foot b.gain { color: var(--gain); }
        .eqc-foot b.loss { color: var(--loss); }
        .eqc-f-s { font-size: 11.5px; color: var(--text-faint); }
        .eqc-note { display: flex; align-items: flex-start; gap: 10px; margin: 0; padding: 11px 14px; border-radius: 10px;
          background: var(--brand-dim); color: var(--text); font-size: 13px; line-height: 1.45; }
        .eqc-note-i { flex: none; display: inline-flex; margin-top: 1px; color: var(--chart-s1); }
        /* by the panel's own width (eqc-xl / l / m / s), not the window's */
        .eqc-l .eqc-kpis { gap: 10px; }
        .eqc-l .eqc-kpi { padding: 12px 10px; gap: 9px; }
        .eqc-l .eqc-kpi-i { width: 34px; height: 34px; }
        .eqc-l .eqc-kpi-k { font-size: 12px; }
        .eqc-l .eqc-kpi-v { font-size: 18px; }
        .eqc-l .eqc-foot > div { padding: 12px 14px; }
        .eqc-l .eqc-foot b { font-size: 17px; }
        .eqc-m .eqc-kpis { grid-template-columns: repeat(3, minmax(0, 1fr)); }
        .eqc-m .eqc-foot { grid-template-columns: repeat(3, minmax(0, 1fr)); }
        .eqc-m .eqc-foot > div:nth-child(4) { border-left: 0; }
        .eqc-m .eqc-foot > div:nth-child(n + 4) { border-top: 1px solid var(--panel-border); }
        .eqc-s { padding: 14px; }
        .eqc-s .eqc-title h3 { font-size: 19px; }
        .eqc-s .eqc-ctrls, .eqc-s .eqc-ctrl, .eqc-s .eqc-sel, .eqc-s .eqc-sel select { width: 100%; }
        .eqc-s .eqc-sel select, .eqc-s .eqc-sel-date select { min-width: 0; }
        .eqc-s .eqc-kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
        .eqc-s .eqc-kpi { flex-direction: column; align-items: flex-start; padding: 11px; gap: 8px; }
        .eqc-s .eqc-kpi-i { width: 30px; height: 30px; border-radius: 8px; }
        .eqc-s .eqc-kpi-t { width: 100%; }
        .eqc-s .eqc-kpi-v { font-size: 18px; }
        .eqc-s .eqc-card { padding: 12px 8px 6px; }
        .eqc-s .eqc-card-h { padding: 0 6px; }
        .eqc-s .eqc-foot { grid-template-columns: repeat(2, minmax(0, 1fr)); }
        .eqc-s .eqc-foot > div { padding: 10px 12px; }
        .eqc-s .eqc-foot > div:nth-child(odd) { border-left: 0; }
        .eqc-s .eqc-foot > div:nth-child(n + 3) { border-top: 1px solid var(--panel-border); }
        .eqc-s .eqc-foot b { font-size: 17px; }
      `}</style>
      <style jsx global>{`
        .eqc-plot { position: relative; outline: none; touch-action: pan-y; }
        .eqc-plot:focus-visible { box-shadow: 0 0 0 2px var(--chart-s1); border-radius: 8px; }
        .eqc-plot svg { display: block; }
        .eqc-ytick, .eqc-xtick { font-family: var(--font-display); font-size: 11.5px; fill: var(--text-muted);
          font-variant-numeric: tabular-nums; }
        .eqc-axis-t { font-family: var(--font-display); font-size: 12px; fill: var(--text-muted); }
        .eqc-last { position: absolute; transform: translateY(-50%); padding: 3px 8px; border-radius: 8px;
          border: 1.5px solid var(--panel-border); background: var(--panel); color: var(--text); font-family: var(--font-display);
          font-size: 13px; font-weight: 800; font-variant-numeric: tabular-nums; pointer-events: none; white-space: nowrap; }
        .eqc-last.gain { border-color: var(--gain); color: var(--gain); }
        .eqc-last.loss { border-color: var(--loss); color: var(--loss); }
        .eqc-tip { position: absolute; transform: translateX(-50%); display: flex; flex-direction: column; align-items: center;
          gap: 2px; padding: 7px 12px; border-radius: 8px; background: var(--brand); color: var(--panel); pointer-events: none;
          white-space: nowrap; z-index: 3; box-shadow: var(--shadow-md); }
        .eqc-tip-d { font-size: 12px; opacity: 0.85; }
        .eqc-tip b { font-family: var(--font-display); font-size: 16px; font-variant-numeric: tabular-nums; }
        .eqc-sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; }
      `}</style>
    </section>
  );
}
