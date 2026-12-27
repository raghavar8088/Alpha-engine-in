"use client";

// The pictures of "All time high stocks trading": a rating with its bar, the small year line, columns, a price line with the all-time high. Colours: theme tokens; ratings: the steps of the Fundamental Rating module.

import { useState, type KeyboardEvent, type PointerEvent, type ReactNode } from "react";
import { GRADE_COLOR } from "../../lib/api";
import { PLANS, entry, grade, when, type AthList, type Share, type Signal, yearLine } from "../../lib/athStocks";
import { action, day, month, num, rs, sp, type Call } from "../../lib/stockCalls";
import { Icon, useWidth } from "./parts";

export const Back = ({ onBack, children }: { onBack: () => void; children: ReactNode }) => <button type="button" className="psc-btn" onClick={onBack}><Icon><path d="M15 5l-7 7 7 7" /></Icon>{children}</button>;

// ---------------------------------------------------------------- ratings
export function Rating({ v, label, big }: { v: number | null | undefined; label?: string; big?: boolean }) {
  const g = grade(v);
  return (
    <span className={`ath-rate${big ? " big" : ""}`} title={`${label ? `${label}: ` : ""}${v == null ? "no rating yet" : `${num(v, 1)} of 10, ${g.name}`}`}>
      {label && <small className="what">{label}</small>}
      <b>{v == null ? "—" : num(v, 1)}</b>
      <span className="ath-meter" aria-hidden="true">{v != null && <span style={{ width: `${10 * v}%`, background: GRADE_COLOR[g.key] }} />}</span>
      <small>{g.name}</small>
    </span>
  );
}
export function Ratings({ stock, fund, mom, big }: { stock: number | null | undefined; fund: number | null | undefined; mom: number | null | undefined; big?: boolean }) {
  return <div className={`ath-rates${big ? " big" : ""}`}><Rating v={stock} label="Stock rating" big={big} /><Rating v={fund} label="Fundamental" big={big} /><Rating v={mom} label="Momentum" big={big} /></div>;
}

// ---------------------------------------------------------------- signals
export const PlanChip = ({ s }: { s: Signal }) => <span className="psc-chip" title={PLANS[s.k].what}>{PLANS[s.k].name}</span>;
export function SignalChip({ s, c, big }: { s: Signal; c: Call; big?: boolean }) {
  const a = action(c);
  return <span className={`psc-act psc-act-${a.tone}${big ? " big" : ""}`}><Icon tone={a.tone} />{s.st === "wait" && s.k === "above" ? `Buy above ${rs(s.lo)}` : a.text}</span>;
}
/** Entry, stop loss and targets, one under the other, with the way from the entry level. */
export function Levels({ s }: { s: Signal }) {
  const at = entry(s), hit = s.hit ?? 0, moved = s.sl > s.sl0 + 1e-6;
  return (
    <dl className="ath-levels">
      <div className="in"><dt>Entry</dt><dd>{rs(s.lo)} to {num(s.hi, s.hi % 1 ? 2 : 0)}</dd><dd className="way">{s.st === "wait" ? `until ${day(s.until ?? "").slice(0, -5)}` : s.buy ? `bought ${rs(s.buy[2])}` : ""}</dd></div>
      <div className="stop"><dt>Stop loss{moved ? ", moved up" : ""}</dt><dd>{rs(s.sl)}</dd><dd className="way">{sp(s.sl / at - 1)}</dd></div>
      {s.t.map((t, i) => <div key={i} className={hit > i ? "goal hit" : "goal"}><dt>Target {i + 1}{hit > i && <Icon tone="win" />}</dt><dd>{rs(t)}</dd><dd className="way">{sp(t / at - 1)}</dd></div>)}
    </dl>
  );
}

// ---------------------------------------------------------------- the small line of one year
export function Spark({ s, list, w = 116, h = 34 }: { s: Share; list: AthList; w?: number; h?: number }) {
  const p = yearLine(s, list);
  if (p.length < 5) return <span className="psc-dim ath-young">{p.length ? "new share" : "—"}</span>;
  const lo = Math.min(...p.map((x) => x.v)), hi = Math.max(s.high, ...p.map((x) => x.v)), n = list.days.length + (list.live ? 1 : 0), from = n - p.length;
  const X = (i: number) => 3 + ((w - 8) * (from + i)) / (n - 1), Y = (v: number) => 4 + ((hi - v) / (hi - lo || 1)) * (h - 8);
  const rise = p[p.length - 1].v / p[0].v - 1;
  return (
    <svg className="ath-spark" width={w} height={h} viewBox={`0 0 ${w} ${h}`} role="img" aria-label={`${sp(rise, 0)} since ${day(p[0].day)}`}>
      <title>{`${sp(rise, 0)} since ${day(p[0].day)}, closing prices`}</title>
      <line x1={0} x2={w} y1={Y(s.high)} y2={Y(s.high)} className="top" />
      <polyline points={p.map((x, i) => `${X(i).toFixed(1)},${Y(x.v).toFixed(1)}`).join(" ")} />
      <circle cx={X(p.length - 1)} cy={Y(p[p.length - 1].v)} r={3} />
    </svg>
  );
}

// ---------------------------------------------------------------- charts with a reading line
/** clean steps for an axis from a to b */
function steps(a: number, b: number, n: number): number[] {
  const raw = (b - a) / n || 1, mag = 10 ** Math.floor(Math.log10(raw)), step = [1, 2, 2.5, 5, 10].map((k) => k * mag).find((k) => k >= raw) ?? raw, out: number[] = [];
  for (let v = Math.ceil(a / step - 1e-9) * step; v <= b + 1e-9; v += step) out.push(Math.abs(v) < step / 1e6 ? 0 : v);
  return out;
}
/** which point the mouse, the finger or the arrow keys stand on */
function useReading(n: number, left: number, right: number, width: number) {
  const [at, setAt] = useState<number | null>(null);
  const move = (e: PointerEvent<SVGSVGElement>) => { const r = e.currentTarget.getBoundingClientRect(); setAt(Math.min(n - 1, Math.max(0, Math.floor(((e.clientX - r.left - left) / Math.max(width - left - right, 1)) * n)))); };
  const key = (e: KeyboardEvent) => { if (e.key === "ArrowLeft" || e.key === "ArrowRight") { e.preventDefault(); setAt((v) => Math.min(n - 1, Math.max(0, (v ?? n) + (e.key === "ArrowLeft" ? -1 : 1)))); } };
  return { at: at != null && at < n ? at : null, on: { onPointerMove: move, onPointerDown: move, onPointerLeave: () => setAt(null), onKeyDown: key, onBlur: () => setAt(null) } };
}
const Tip = ({ x, W, w, head, lines }: { x: number; W: number; w: number; head: string; lines: [string, string][] }) => (
  <div className="psc-tip" style={{ left: Math.min(Math.max(x + (x > W / 2 ? -w - 12 : 12), 0), Math.max(W - w, 0)), minWidth: w, top: 6 }}><b>{head}</b>{lines.map(([k, v]) => <span key={k}>{k} <i>{v}</i></span>)}</div>
);

/** One column for each entry; the last one stands out and carries its number. */
export function Columns({ rows, what, height = 170, write = (v) => num(v) }: { rows: { key: string; head: string; axis?: string; v: number | null }[]; what: string; height?: number; write?: (v: number) => string }) {
  const [box, W] = useWidth<HTMLDivElement>();
  const n = rows.length, vals = rows.map((r) => r.v ?? 0), hi0 = Math.max(0, ...vals), lo0 = Math.min(0, ...vals), pad = (hi0 - lo0 || 1) * 0.12, hi = hi0 + pad, lo = lo0 < 0 ? lo0 - pad : 0;
  const ticks = steps(lo, hi, 3), L = 10 + 7 * Math.max(...ticks.map((t) => write(t).length), 1), R = 4, T = 16, B = 22, H = height;
  const slot = (W - L - R) / Math.max(n, 1), bar = Math.max(1.5, Math.min(24, slot - Math.max(2, slot * 0.25))), X = (i: number) => L + slot * (i + 0.5), Y = (v: number) => T + ((hi - v) / (hi - lo)) * (H - T - B);
  const { at, on } = useReading(n, L, R, W);
  const path = (i: number, v: number) => {                                   // round at the data end, square on the base line
    const x = X(i) - bar / 2, y0 = Y(0), y1 = Y(v), r = Math.min(4, bar / 2, Math.abs(y0 - y1)), s = y1 < y0 ? 1 : -1;
    return `M${x} ${y0}V${y1 + s * r}Q${x} ${y1} ${x + r} ${y1}H${x + bar - r}Q${x + bar} ${y1} ${x + bar} ${y1 + s * r}V${y0}Z`;
  };
  return (
    <div className="psc-chart ath-cols" ref={box} style={{ minHeight: H }}>
      {W > 0 && n > 0 && (
        <svg width={W} height={H} role="img" tabIndex={0} aria-label={`${what}. The last one: ${rows[n - 1].head}, ${rows[n - 1].v == null ? "not known" : write(rows[n - 1].v!)}. Use the arrow keys for the others.`} {...on}>
          {ticks.map((t) => <g key={t}><line x1={L} x2={W - R} y1={Y(t)} y2={Y(t)} className={t === 0 ? "zero" : "grid"} /><text x={L - 7} y={Y(t) + 4} textAnchor="end">{write(t)}</text></g>)}
          {rows.map((r, i) => r.v ? <path key={r.key} d={path(i, r.v)} className={`col${i === n - 1 ? " last" : ""}${r.v < 0 ? " minus" : ""}${at === i ? " on" : ""}`} /> : null)}
          {rows.map((r, i) => r.axis ? <text key={`a${r.key}`} x={X(i)} y={H - 6} textAnchor={n <= 13 ? "middle" : "start"}>{r.axis}</text> : null)}
          {at == null && n < 20 && rows[n - 1].v != null && <text x={Math.min(X(n - 1), W - 3)} y={Y(Math.max(rows[n - 1].v!, 0)) - 5} textAnchor={slot < 26 ? "end" : "middle"} className="cap">{write(rows[n - 1].v!)}</text>}
        </svg>
      )}
      {at != null && <Tip x={X(at)} W={W} w={150} head={rows[at].head} lines={[[what, rows[at].v == null ? "not known" : write(rows[at].v!)]]} />}
    </div>
  );
}

/** The new all-time highs a day of the last 60 trading days. */
export function HighsADay({ hist }: { hist: [string, number][] }) {
  let last = -99;
  return <Columns height={190} what="New all-time highs" rows={hist.map(([d, v], i) => {
    const fresh = i > 0 && hist[i - 1][0].slice(0, 7) !== d.slice(0, 7) && i - last > 8 && i < hist.length - 5;
    if (fresh) last = i;
    return { key: d, head: day(d), v, axis: fresh ? month(d).slice(0, 3) : undefined };
  })} />;
}

/** A line with a reading for every point; `record`: a dashed line with its name; `money`: the zero line is drawn and always inside. */
export function LineChart({ p, name, write, record, money }: { p: { day: string; v: number }[]; name: string; write: (v: number) => string; record?: { v: number; text: string }; money?: boolean }) {
  const [box, W] = useWidth<HTMLDivElement>();
  const n = p.length, small = W < 560, H = small ? 240 : 300, vals = [...p.map((x) => x.v), ...(record ? [record.v] : []), ...(money ? [0] : [])];
  const a = Math.min(...vals), b = Math.max(...vals), pad = (b - a) * 0.06 || 1, lo = money ? a - pad : Math.max(0, a - pad), hi = b + pad, ticks = steps(lo, hi, small ? 4 : 5);
  const tick = (v: number) => (money ? `${v < 0 ? "\u2212" : ""}${rs(Math.abs(v))}` : num(v, hi < 20 ? 1 : 0)), L = 14 + 6.6 * Math.max(...ticks.map((v) => tick(v).length), 1), R = small ? 14 : 24, T = record ? 30 : 14, B = 24;
  const X = (i: number) => L + ((W - L - R) * (i + 0.5)) / Math.max(n, 1), Y = (v: number) => T + ((hi - v) / (hi - lo)) * (H - T - B);
  const { at, on } = useReading(n, L, R, W);
  const months: number[] = [];
  p.forEach((x, i) => { if (i && p[i - 1].day.slice(0, 7) !== x.day.slice(0, 7) && X(i) - (months.length ? X(months[months.length - 1]) : -99) > 44 && X(i) < W - R - 24) months.push(i); });
  const line = p.map((x, i) => `${X(i).toFixed(1)},${Y(x.v).toFixed(1)}`).join(" "), base = money ? Y(0) : H - B;
  return (
    <div className="psc-chart ath-line" ref={box} style={{ minHeight: H }}>
      {W > 0 && n > 1 && (
        <svg width={W} height={H} role="img" tabIndex={0} aria-label={`${name}: ${write(p[0].v)} on ${day(p[0].day)}, ${write(p[n - 1].v)} on ${day(p[n - 1].day)}${record ? `; ${record.text}` : ""}. Use the arrow keys for single days.`} {...on}>
          {ticks.map((v) => <g key={v}><line x1={L} x2={W - R} y1={Y(v)} y2={Y(v)} className={money && v === 0 ? "zero" : "grid"} /><text x={L - 7} y={Y(v) + 4} textAnchor="end">{tick(v)}</text></g>)}
          {months.map((i) => <text key={i} x={X(i)} y={H - 7}>{month(p[i].day).slice(0, 3)}{p[i].day.slice(5, 7) === "01" ? ` ${p[i].day.slice(0, 4)}` : ""}</text>)}
          <polygon className="wash" points={`${X(0)},${base} ${line} ${X(n - 1)},${base}`} />
          {record && <><line x1={L} x2={W - R} y1={Y(record.v)} y2={Y(record.v)} className="record" /><text x={L + 4} y={Y(record.v) - 8} className="record-text">{record.text}</text></>}
          <polyline className="closes" points={line} />
          {at != null && <line x1={X(at)} x2={X(at)} y1={T} y2={H - B} className="cross" />}
          <circle cx={X(at ?? n - 1)} cy={Y(p[at ?? n - 1].v)} r={4.5} className="now" />
        </svg>
      )}
      {at != null && <Tip x={X(at)} W={W} w={176} head={day(p[at].day)} lines={[[money ? "Together" : "Price", write(p[at].v)], ...(record ? [["To the all-time high", sp(record.v / p[at].v - 1, 0)] as [string, string]] : [])]} />}
    </div>
  );
}
/** The closing prices of a year, and the all-time high as a line above them. */
export const YearChart = ({ s, list }: { s: Share; list: AthList }) => (
  <LineChart p={yearLine(s, list)} name={`Closing prices of ${s.sym}`} write={(v) => rs(v >= 100 ? Math.round(v) : Number(v.toFixed(1)))} record={{ v: s.high, text: `All-time high ${rs(s.high)}, ${when(s.highday)}` }} />
);
