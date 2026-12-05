"use client";

// The P&L & Activity Tracker's charts (5 Dec 2026), SVG, drawn to the dataviz rules: thin marks (bars <= 24 px, a 4 px
// rounded data end, square at the baseline; 2 px lines), hairline grid, one axis, profit green and loss red (from the
// theme's --chart-up / --chart-down; a bar's side of zero and the signed value carry the sign too), two compared series
// blue and orange (--chart-s1 / --chart-s2), a tooltip on every mark (hover or keyboard focus) and a table view of every
// chart. A bar is a button when the chart drills down.
import { useEffect, useRef, useState, type ReactNode } from "react";
import type { Cell } from "./trackerData";

// ── sizing and scales ────────────────────────────────────────────────────────────────────────────────────────────

function useWidth<T extends HTMLElement>(): [React.RefObject<T | null>, number] {
  const ref = useRef<T | null>(null);
  const [w, setW] = useState(0);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver((e) => setW(Math.floor(e[0].contentRect.width)));
    ro.observe(el);
    setW(Math.floor(el.getBoundingClientRect().width));
    return () => ro.disconnect();
  }, []);
  return [ref, w];
}

/** Clean ticks that cover [lo, hi] (the first tick at or below lo, the last at or above hi; zero when in range). */
function ticks(lo: number, hi: number, n = 4): number[] {
  if (lo === hi) { lo = Math.min(lo, 0); hi = Math.max(hi, 0); }
  if (lo === hi) { hi = lo + 1; }
  const raw = (hi - lo) / n;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const fits = (s: number) => Math.ceil(hi / s - 1e-9) - Math.floor(lo / s + 1e-9) <= n + 1;
  const step = [1, 2, 2.5, 5, 10, 20].map((m) => m * mag).find(fits) ?? 20 * mag;
  const a = Math.floor(lo / step + 1e-9), b = Math.ceil(hi / step - 1e-9);
  const out: number[] = [];
  for (let i = a; i <= b; i++) out.push(i === 0 ? 0 : Number((i * step).toPrecision(12)));
  return out;
}

/** A bar's path: square at the baseline, a `r` px rounded end at the value. */
function barPath(x: number, w: number, y0: number, y1: number, r = 4): string {
  const up = y1 < y0;
  const h = Math.abs(y1 - y0);
  const rr = Math.min(r, w / 2, h);
  if (h < 0.5) return "";
  if (up) {
    return `M${x},${y0}V${y1 + rr}Q${x},${y1} ${x + rr},${y1}H${x + w - rr}Q${x + w},${y1} ${x + w},${y1 + rr}V${y0}Z`;
  }
  return `M${x},${y0}V${y1 - rr}Q${x},${y1} ${x + rr},${y1}H${x + w - rr}Q${x + w},${y1} ${x + w},${y1 - rr}V${y0}Z`;
}

const signFill = (v: number) => (v >= 0 ? "var(--chart-up)" : "var(--chart-down)");

// ── the card: title, legend, chart or its table ──────────────────────────────────────────────────────────────────

export type TableView = { head: string[]; rows: Cell[][] };
export function ChartCard({ title, sub, legend, table, children, foot, wide, id }: { title: string; sub?: ReactNode;
  legend?: ReactNode; table?: TableView; children: ReactNode; foot?: ReactNode; wide?: boolean; id?: string }) {
  const [asTable, setAsTable] = useState(false);
  return (
    <figure className={`dtk-chart${wide ? " wide" : ""}`} id={id} aria-label={title}>
      <figcaption className="dtk-chart-h">
        <span className="dtk-chart-t">{title}</span>
        {table ? (
          <button type="button" className="dtk-link" aria-pressed={asTable} onClick={() => setAsTable((x) => !x)}>
            {asTable ? "Chart" : "Table"}
          </button>
        ) : null}
      </figcaption>
      {sub ? <div className="dtk-chart-sub">{sub}</div> : null}
      {legend && !asTable ? <div className="dtk-legend">{legend}</div> : null}
      {asTable && table ? (
        <div className="dtk-chart-table">
          <table>
            <thead><tr>{table.head.map((h) => <th key={h}>{h}</th>)}</tr></thead>
            <tbody>{table.rows.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j}>{c === null || c === undefined ? "—" : String(c)}</td>)}</tr>)}</tbody>
          </table>
        </div>
      ) : children}
      {foot ? <div className="dtk-chart-foot">{foot}</div> : null}
    </figure>
  );
}

export const Key = ({ color, label, line }: { color: string; label: string; line?: boolean }) => (
  <span className="dtk-key"><i className={line ? "ln" : ""} style={{ background: color }} />{label}</span>
);

// ── the tooltip (values lead, labels follow) ─────────────────────────────────────────────────────────────────────

type TipLine = { v: string; label: string; color?: string };
type TipState = { x: number; y: number; title: string; lines: TipLine[] } | null;
function Tip({ tip, width }: { tip: TipState; width: number }) {
  if (!tip) return null;
  const left = Math.min(Math.max(tip.x + 12, 0), Math.max(0, width - 210));
  return (
    <div className="dtk-tip" style={{ left, top: Math.max(0, tip.y - 8) }} role="status">
      <div className="dtk-tip-t">{tip.title}</div>
      {tip.lines.map((l, i) => (
        <div key={i} className="dtk-tip-l">
          {l.color ? <i style={{ background: l.color }} /> : null}
          <b>{l.v}</b><span>{l.label}</span>
        </div>
      ))}
    </div>
  );
}

// ── bars over time or categories (signed: green above zero, red below) ───────────────────────────────────────────

export type BarD = { k: string; x: string; v: number | null; tip?: TipLine[]; title?: string };
export function Bars({ data, fmt, axis, h = 210, onPick, empty = "No data in this range.", label, colorOf }: {
  data: BarD[]; fmt: (v: number) => string; axis: (v: number) => string; h?: number; onPick?: (d: BarD) => void;
  empty?: string; label: string; colorOf?: (d: BarD) => string }) {
  const [ref, W] = useWidth<HTMLDivElement>();
  const [tip, setTip] = useState<TipState>(null);
  const [hot, setHot] = useState<string | null>(null);
  const vals = data.map((d) => d.v).filter((v): v is number => v !== null && Number.isFinite(v));
  const L = 58, R = 8, T = 10, B = 24;
  const pw = Math.max(10, W - L - R), ph = h - T - B;
  const tk = ticks(Math.min(0, ...vals), Math.max(0, ...vals));
  const lo = tk[0], hi = tk[tk.length - 1];
  const y = (v: number) => T + ph - ((v - lo) / (hi - lo || 1)) * ph;
  const band = data.length ? pw / data.length : pw;
  const bw = Math.max(1, Math.min(24, band * 0.72));
  const every = Math.max(1, Math.ceil(56 / Math.max(band, 1)));
  if (!data.length || !vals.length) return <div ref={ref} className="dtk-chart-empty">{empty}</div>;
  return (
    <div ref={ref} className="dtk-plot" onPointerLeave={() => { setTip(null); setHot(null); }}>
      {W > 0 ? (
        <svg width={W} height={h} role="img" aria-label={label}>
          {tk.map((t) => (
            <g key={t}>
              <line x1={L} x2={L + pw} y1={y(t)} y2={y(t)} className={t === 0 ? "dtk-ax0" : "dtk-grid"} />
              <text x={L - 6} y={y(t) + 4} className="dtk-tick" textAnchor="end">{axis(t)}</text>
            </g>
          ))}
          {data.map((d, i) => {
            const cx = L + i * band + band / 2;
            const x0 = cx - bw / 2;
            const has = d.v !== null && Number.isFinite(d.v);
            const fill = has ? (colorOf ? colorOf(d) : signFill(d.v as number)) : "none";
            const show = (e: { clientX?: number; clientY?: number } | null) => {
              const box = ref.current?.getBoundingClientRect();
              const px_ = e && e.clientX !== undefined && box ? e.clientX - box.left : cx;
              const py_ = e && e.clientY !== undefined && box ? e.clientY - box.top : y(has ? (d.v as number) : 0);
              setHot(d.k);
              setTip({ x: px_, y: py_, title: d.title ?? d.x,
                lines: d.tip ?? [{ v: has ? fmt(d.v as number) : "unavailable", label: "" }] });
            };
            return (
              <g key={d.k}>
                {has ? <path d={barPath(x0, bw, y(0), y(d.v as number))} fill={fill} opacity={hot && hot !== d.k ? 0.55 : 1} /> : (
                  <text x={cx} y={y(0) - 4} className="dtk-na" textAnchor="middle">n/a</text>
                )}
                <rect x={L + i * band} y={T} width={band} height={ph} fill="transparent"
                  className={onPick ? "dtk-hit dtk-pick" : "dtk-hit"} tabIndex={0}
                  role={onPick ? "button" : undefined} aria-label={`${d.title ?? d.x}: ${has ? fmt(d.v as number) : "unavailable"}`}
                  onPointerMove={(e) => show(e)} onFocus={() => show(null)} onBlur={() => { setTip(null); setHot(null); }}
                  onClick={onPick ? () => onPick(d) : undefined}
                  onKeyDown={onPick ? (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onPick(d); } } : undefined} />
                {i % every === 0 ? <text x={cx} y={h - 6} className="dtk-tick" textAnchor="middle">{d.x}</text> : null}
              </g>
            );
          })}
        </svg>
      ) : null}
      <Tip tip={tip} width={W} />
    </div>
  );
}

// ── two series per x (e.g. realised vs unrealised change): blue and orange ───────────────────────────────────────

export function PairBars({ data, names, fmt, axis, h = 210, label, onPick }: {
  data: { k: string; x: string; a: number | null; b: number | null; title?: string }[]; names: [string, string];
  fmt: (v: number) => string; axis: (v: number) => string; h?: number; label: string; onPick?: (k: string) => void }) {
  const [ref, W] = useWidth<HTMLDivElement>();
  const [tip, setTip] = useState<TipState>(null);
  const vals = data.flatMap((d) => [d.a, d.b]).filter((v): v is number => v !== null && Number.isFinite(v));
  const L = 58, R = 8, T = 10, B = 24;
  const pw = Math.max(10, W - L - R), ph = h - T - B;
  const tk = ticks(Math.min(0, ...vals), Math.max(0, ...vals));
  const lo = tk[0], hi = tk[tk.length - 1];
  const y = (v: number) => T + ph - ((v - lo) / (hi - lo || 1)) * ph;
  const band = data.length ? pw / data.length : pw;
  const bw = Math.max(1, Math.min(12, (band * 0.72) / 2 - 1));
  const every = Math.max(1, Math.ceil(56 / Math.max(band, 1)));
  if (!data.length || !vals.length) return <div ref={ref} className="dtk-chart-empty">No data in this range.</div>;
  const C = ["var(--chart-s1)", "var(--chart-s2)"];
  return (
    <div ref={ref} className="dtk-plot" onPointerLeave={() => setTip(null)}>
      {W > 0 ? (
        <svg width={W} height={h} role="img" aria-label={label}>
          {tk.map((t) => (
            <g key={t}>
              <line x1={L} x2={L + pw} y1={y(t)} y2={y(t)} className={t === 0 ? "dtk-ax0" : "dtk-grid"} />
              <text x={L - 6} y={y(t) + 4} className="dtk-tick" textAnchor="end">{axis(t)}</text>
            </g>
          ))}
          {data.map((d, i) => {
            const cx = L + i * band + band / 2;
            const show = (e: { clientX?: number; clientY?: number } | null) => {
              const box = ref.current?.getBoundingClientRect();
              setTip({ x: e && e.clientX !== undefined && box ? e.clientX - box.left : cx,
                y: e && e.clientY !== undefined && box ? e.clientY - box.top : T + 10, title: d.title ?? d.x,
                lines: [{ v: d.a === null ? "unavailable" : fmt(d.a), label: names[0], color: C[0] },
                  { v: d.b === null ? "unavailable" : fmt(d.b), label: names[1], color: C[1] }] });
            };
            return (
              <g key={d.k}>
                {d.a !== null ? <path d={barPath(cx - bw - 1, bw, y(0), y(d.a))} fill={C[0]} /> : null}
                {d.b !== null ? <path d={barPath(cx + 1, bw, y(0), y(d.b))} fill={C[1]} /> : null}
                <rect x={L + i * band} y={T} width={band} height={ph} fill="transparent" className={onPick ? "dtk-hit dtk-pick" : "dtk-hit"}
                  tabIndex={0} aria-label={`${d.title ?? d.x}: ${names[0]} ${d.a === null ? "unavailable" : fmt(d.a)}, ${names[1]} ${d.b === null ? "unavailable" : fmt(d.b)}`}
                  onPointerMove={(e) => show(e)} onFocus={() => show(null)} onBlur={() => setTip(null)}
                  onClick={onPick ? () => onPick(d.k) : undefined}
                  onKeyDown={onPick ? (e) => { if (e.key === "Enter") onPick(d.k); } : undefined} />
                {i % every === 0 ? <text x={cx} y={h - 6} className="dtk-tick" textAnchor="middle">{d.x}</text> : null}
              </g>
            );
          })}
        </svg>
      ) : null}
      <Tip tip={tip} width={W} />
    </div>
  );
}

// ── a line (with an area wash) and a crosshair that snaps to the nearest point ───────────────────────────────────

export type LinePt = { k: string; x: string; v: number | null; title?: string; extra?: TipLine[] };
export function LineChart({ data, fmt, axis, h = 220, color = "var(--chart-s1)", area = true, label, name, signed = false,
  onPick, below = false }: {
  data: LinePt[]; fmt: (v: number) => string; axis: (v: number) => string; h?: number; color?: string; area?: boolean;
  label: string; name: string; signed?: boolean; onPick?: (k: string) => void; below?: boolean }) {
  const [ref, W] = useWidth<HTMLDivElement>();
  const [i, setI] = useState<number | null>(null);
  const vals = data.map((d) => d.v).filter((v): v is number => v !== null && Number.isFinite(v));
  const L = 62, R = 12, T = 12, B = 24;
  const pw = Math.max(10, W - L - R), ph = h - T - B;
  const vlo = Math.min(...vals), vhi = Math.max(...vals);
  const pad = (vhi - vlo) * 0.08 || Math.abs(vhi) * 0.05 || 1;
  const tk = signed || below ? ticks(Math.min(0, vlo), Math.max(0, vhi)) : ticks(vlo - pad, vhi + pad);
  const lo = tk[0], hi = tk[tk.length - 1];
  const x = (j: number) => L + (data.length <= 1 ? pw / 2 : (j / (data.length - 1)) * pw);
  const y = (v: number) => T + ph - ((v - lo) / (hi - lo || 1)) * ph;
  const every = Math.max(1, Math.ceil(70 / Math.max(pw / Math.max(1, data.length - 1), 1)));
  if (!data.length || !vals.length) return <div ref={ref} className="dtk-chart-empty">No data in this range.</div>;
  // the path, broken where a value is unavailable
  let dLine = "", dArea = "", run: number[] = [];
  const base = signed || below ? y(0) : y(lo);     // a signed series washes to zero, a level (equity) to the floor
  const flush = () => {
    if (!run.length) return;
    dLine += run.map((j, n) => `${n ? "L" : "M"}${x(j)},${y(data[j].v as number)}`).join("");
    dArea += `M${x(run[0])},${base}` + run.map((j) => `L${x(j)},${y(data[j].v as number)}`).join("") + `L${x(run[run.length - 1])},${base}Z`;
    run = [];
  };
  data.forEach((d, j) => { if (d.v === null || !Number.isFinite(d.v)) flush(); else run.push(j); });
  flush();
  const pick = (clientX: number) => {
    const box = ref.current?.getBoundingClientRect();
    if (!box) return;
    const rel = clientX - box.left - L;
    const j = Math.round((rel / pw) * Math.max(1, data.length - 1));
    setI(Math.max(0, Math.min(data.length - 1, j)));
  };
  const cur = i !== null ? data[i] : null;
  return (
    <div ref={ref} className="dtk-plot" onPointerLeave={() => setI(null)}>
      {W > 0 ? (
        <svg width={W} height={h} role="img" aria-label={label} tabIndex={0}
          onKeyDown={(e) => {
            if (e.key === "ArrowRight") setI((p) => Math.min(data.length - 1, (p ?? -1) + 1));
            else if (e.key === "ArrowLeft") setI((p) => Math.max(0, (p ?? data.length) - 1));
            else if (e.key === "Enter" && i !== null && onPick) onPick(data[i].k);
          }}
          onFocus={() => setI((p) => p ?? data.length - 1)} onBlur={() => setI(null)}>
          {tk.map((t) => (
            <g key={t}>
              <line x1={L} x2={L + pw} y1={y(t)} y2={y(t)} className={t === 0 ? "dtk-ax0" : "dtk-grid"} />
              <text x={L - 6} y={y(t) + 4} className="dtk-tick" textAnchor="end">{axis(t)}</text>
            </g>
          ))}
          {area ? <path d={dArea} fill={color} fillOpacity={0.1} /> : null}
          <path d={dLine} fill="none" stroke={color} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
          {data.map((d, j) => (j % every === 0 || j === data.length - 1) && (j === data.length - 1 || data.length - 1 - j >= every / 2) ? (
            <text key={d.k} x={x(j)} y={h - 6} className="dtk-tick" textAnchor={j === 0 ? "start" : j === data.length - 1 ? "end" : "middle"}>{d.x}</text>
          ) : null)}
          {(() => {                       // the latest value, labelled at the line's end
            const j = data.length - 1;
            const v = data[j].v;
            return v === null ? null : <circle cx={x(j)} cy={y(v)} r={4} fill={color} stroke="var(--panel)" strokeWidth={2} />;
          })()}
          {cur && cur.v !== null ? (
            <g>
              <line x1={x(i as number)} x2={x(i as number)} y1={T} y2={T + ph} className="dtk-cross" />
              <circle cx={x(i as number)} cy={y(cur.v)} r={5} fill={color} stroke="var(--panel)" strokeWidth={2} />
            </g>
          ) : null}
          <rect x={L} y={T} width={pw} height={ph} fill="transparent" className={onPick ? "dtk-pick" : undefined}
            onPointerMove={(e) => pick(e.clientX)} onClick={onPick && i !== null ? () => onPick(data[i].k) : undefined} />
        </svg>
      ) : null}
      {cur ? (
        <Tip width={W} tip={{ x: x(i as number), y: cur.v === null ? T : y(cur.v), title: cur.title ?? cur.x,
          lines: [{ v: cur.v === null ? "unavailable" : fmt(cur.v), label: name, color }, ...(cur.extra ?? [])] }} />
      ) : null}
    </div>
  );
}

// ── ranked horizontal bars (by strategy, desk, instrument, side), diverging at zero ──────────────────────────────

export type HBarD = { k: string; label: string; sub?: string; v: number; tip?: string };
export function HBars({ rows, fmt, onPick, max = 15, label }: { rows: HBarD[]; fmt: (v: number) => string;
  onPick?: (r: HBarD) => void; max?: number; label: string }) {
  const [all, setAll] = useState(false);
  if (!rows.length) return <div className="dtk-chart-empty">No data in this range.</div>;
  const shown = all ? rows : rows.slice(0, max);
  const top = Math.max(...rows.map((r) => Math.abs(r.v)), 1e-12);
  const mixed = rows.some((r) => r.v < 0) && rows.some((r) => r.v > 0);
  return (
    <div className="dtk-hbars" role="list" aria-label={label}>
      {shown.map((r) => {
        const w = (Math.abs(r.v) / top) * (mixed ? 50 : 100);
        const left = mixed ? (r.v >= 0 ? 50 : 50 - w) : 0;
        const Tag = onPick ? "button" : "div";
        return (
          <Tag key={r.k} type={onPick ? "button" : undefined} role={onPick ? undefined : "listitem"} className={`dtk-hbar${onPick ? " pick" : ""}`}
            onClick={onPick ? () => onPick(r) : undefined} title={r.tip ?? `${r.label}: ${fmt(r.v)}`}>
            <span className="dtk-hbar-l"><b>{r.label}</b>{r.sub ? <small>{r.sub}</small> : null}</span>
            <span className="dtk-hbar-track">
              {mixed ? <i className="dtk-hbar-zero" /> : null}
              <i className="dtk-hbar-fill" style={{ left: `${left}%`, width: `${Math.max(w, 0.6)}%`, background: signFill(r.v),
                borderRadius: r.v >= 0 ? "0 4px 4px 0" : "4px 0 0 4px" }} />
            </span>
            <span className={`dtk-hbar-v ${r.v > 0 ? "up" : r.v < 0 ? "down" : ""}`}>{fmt(r.v)}</span>
          </Tag>
        );
      })}
      {rows.length > max ? (
        <button type="button" className="dtk-link" onClick={() => setAll((x) => !x)}>
          {all ? `Show the top ${max}` : `Show all ${rows.length}`}
        </button>
      ) : null}
    </div>
  );
}

// ── a waterfall: gross, then each cost, to net ───────────────────────────────────────────────────────────────────

export function Waterfall({ steps, fmt, axis, h = 220, label }: { steps: { k: string; label: string; v: number; total?: boolean }[];
  fmt: (v: number) => string; axis: (v: number) => string; h?: number; label: string }) {
  const [ref, W] = useWidth<HTMLDivElement>();
  const [tip, setTip] = useState<TipState>(null);
  let run = 0;
  const bars = steps.map((s) => {
    const a = s.total ? 0 : run;
    const b = s.total ? s.v : run + s.v;
    if (!s.total) run += s.v;
    return { ...s, a, b };
  });
  const vals = bars.flatMap((b) => [b.a, b.b]);
  const L = 62, R = 8, T = 10, B = 24;
  const pw = Math.max(10, W - L - R), ph = h - T - B;
  const tk = ticks(Math.min(0, ...vals), Math.max(0, ...vals));
  const lo = tk[0], hi = tk[tk.length - 1];
  const y = (v: number) => T + ph - ((v - lo) / (hi - lo || 1)) * ph;
  const band = pw / Math.max(1, bars.length);
  const bw = Math.min(48, band * 0.6);
  return (
    <div ref={ref} className="dtk-plot" onPointerLeave={() => setTip(null)}>
      {W > 0 ? (
        <svg width={W} height={h} role="img" aria-label={label}>
          {tk.map((t) => (
            <g key={t}>
              <line x1={L} x2={L + pw} y1={y(t)} y2={y(t)} className={t === 0 ? "dtk-ax0" : "dtk-grid"} />
              <text x={L - 6} y={y(t) + 4} className="dtk-tick" textAnchor="end">{axis(t)}</text>
            </g>
          ))}
          {bars.map((b, i) => {
            const x0 = L + i * band + (band - bw) / 2;
            const top = Math.min(y(b.a), y(b.b)), hh = Math.max(1, Math.abs(y(b.a) - y(b.b)));
            const fill = b.total ? (b.v >= 0 ? "var(--chart-up)" : "var(--chart-down)") : b.v >= 0 ? "var(--chart-up)" : "var(--chart-down)";
            const show = () => setTip({ x: x0 + bw, y: top, title: b.label, lines: [{ v: fmt(b.v), label: b.total ? "total" : "step" }] });
            return (
              <g key={b.k}>
                <rect x={x0} y={top} width={bw} height={hh} rx={3} fill={fill} opacity={b.total ? 1 : 0.85} />
                {i < bars.length - 1 ? <line x1={x0 + bw} x2={x0 + band} y1={y(b.b)} y2={y(b.b)} className="dtk-grid" /> : null}
                <rect x={L + i * band} y={T} width={band} height={ph} fill="transparent" tabIndex={0} className="dtk-hit"
                  aria-label={`${b.label}: ${fmt(b.v)}`} onPointerMove={show} onFocus={show} onBlur={() => setTip(null)} />
                <text x={x0 + bw / 2} y={h - 6} className="dtk-tick" textAnchor="middle">{b.label}</text>
              </g>
            );
          })}
        </svg>
      ) : null}
      <Tip tip={tip} width={W} />
    </div>
  );
}

// ── the gap between the account and the trades over an episode (a step line) ─────────────────────────────────────

export function GapSteps({ points, label }: { points: { at: number; gap: number; what: string }[]; label: string }) {
  const [ref, W] = useWidth<HTMLDivElement>();
  const [tip, setTip] = useState<TipState>(null);
  if (points.length < 2) return null;
  const h = 130, L = 40, R = 10, T = 10, B = 20;
  const pw = Math.max(10, W - L - R), ph = h - T - B;
  const t0 = points[0].at, t1 = points[points.length - 1].at;
  const vals = points.map((p) => p.gap);
  const tk = ticks(Math.min(0, ...vals), Math.max(0, ...vals), 3);
  const lo = tk[0], hi = tk[tk.length - 1];
  const x = (t: number) => L + ((t - t0) / (t1 - t0 || 1)) * pw;
  const y = (v: number) => T + ph - ((v - lo) / (hi - lo || 1)) * ph;
  let d = `M${x(points[0].at)},${y(points[0].gap)}`;
  for (let j = 1; j < points.length; j++) d += `H${x(points[j].at)}V${y(points[j].gap)}`;
  return (
    <div ref={ref} className="dtk-plot" onPointerLeave={() => setTip(null)}>
      {W > 0 ? (
        <svg width={W} height={h} role="img" aria-label={label}>
          {tk.map((t) => (
            <g key={t}>
              <line x1={L} x2={L + pw} y1={y(t)} y2={y(t)} className={t === 0 ? "dtk-ax0" : "dtk-grid"} />
              <text x={L - 6} y={y(t) + 4} className="dtk-tick" textAnchor="end">{t > 0 ? `+${t}` : t}</text>
            </g>
          ))}
          <path d={d} fill="none" stroke="var(--chart-down)" strokeWidth={2} />
          {points.map((p, j) => (
            <circle key={j} cx={x(p.at)} cy={y(p.gap)} r={4} fill={p.gap === 0 ? "var(--chart-up)" : "var(--chart-down)"}
              stroke="var(--panel)" strokeWidth={2} tabIndex={0} aria-label={`${p.what}: gap ${p.gap}`}
              onPointerEnter={() => setTip({ x: x(p.at), y: y(p.gap), title: p.what, lines: [{ v: `${p.gap > 0 ? "+" : ""}${p.gap}`, label: "contracts (Delta − app)" }] })}
              onFocus={() => setTip({ x: x(p.at), y: y(p.gap), title: p.what, lines: [{ v: `${p.gap > 0 ? "+" : ""}${p.gap}`, label: "contracts (Delta − app)" }] })}
              onBlur={() => setTip(null)} />
          ))}
        </svg>
      ) : null}
      <Tip tip={tip} width={W} />
    </div>
  );
}

// ── small figures ────────────────────────────────────────────────────────────────────────────────────────────────

export function Meter({ value, label, warn = 60, bad = 85 }: { value: number | null; label: string; warn?: number; bad?: number }) {
  const v = value === null ? null : Math.max(0, Math.min(100, value));
  const cls = v === null ? "" : v >= bad ? "bad" : v >= warn ? "warn" : "ok";
  return (
    <span className={`dtk-meter ${cls}`} role="meter" aria-label={label} aria-valuemin={0} aria-valuemax={100}
      aria-valuenow={v ?? undefined}>
      <i style={{ width: `${v ?? 0}%` }} />
    </span>
  );
}

export function Spark({ values, h = 36, label }: { values: (number | null)[]; h?: number; label: string }) {
  const [ref, W] = useWidth<HTMLDivElement>();
  const v = values.filter((x): x is number => x !== null);
  if (v.length < 2) return <div ref={ref} className="dtk-spark" />;
  const lo = Math.min(...v, 0), hi = Math.max(...v, 0);
  const x = (j: number) => 2 + (j / (values.length - 1)) * (W - 4);
  const y = (n: number) => 2 + (h - 4) - ((n - lo) / (hi - lo || 1)) * (h - 4);
  const pts = values.map((n, j) => (n === null ? null : `${x(j)},${y(n)}`)).filter(Boolean).join(" L");
  const last = v[v.length - 1];
  return (
    <div ref={ref} className="dtk-spark">
      {W > 0 ? (
        <svg width={W} height={h} role="img" aria-label={label}>
          <line x1={0} x2={W} y1={y(0)} y2={y(0)} className="dtk-ax0" />
          <path d={`M${pts}`} fill="none" stroke={last >= 0 ? "var(--chart-up)" : "var(--chart-down)"} strokeWidth={2} />
        </svg>
      ) : null}
    </div>
  );
}
