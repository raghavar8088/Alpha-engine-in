"use client";

// Charts for the Bull-Run module: plain SVG, thin marks, one y-axis, a crosshair that snaps to the nearest session
// and a tooltip listing every series there. Series colours are the validated categorical slots (blue, orange, aqua)
// declared as --brs-s1..3 in styles.tsx for light and dark; text always uses the text tokens.
import { useMemo, useRef, useState } from "react";

export interface Series {
  key: string;
  label: string;
  color: string;           // a CSS colour, normally var(--brs-sN)
  values: (number | null)[];
  width?: number;
}

const W = 760;

function niceTicks(lo: number, hi: number, n = 5): number[] {
  if (!(hi > lo)) return [lo];
  const span = hi - lo;
  const step0 = span / n;
  const mag = Math.pow(10, Math.floor(Math.log10(step0)));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => span / s <= n) ?? mag * 10;
  const out: number[] = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi + 1e-9; v += step) out.push(+v.toFixed(10));
  return out;
}

const compact = (v: number) =>
  Math.abs(v) >= 100000 ? `${(v / 100000).toFixed(1)}L` : Math.abs(v) >= 10000 ? `${(v / 1000).toFixed(0)}K` :
    Math.abs(v) >= 1000 ? v.toLocaleString("en-IN", { maximumFractionDigits: 0 }) : v.toLocaleString("en-IN", { maximumFractionDigits: 2 });

export function LineChart({ x, series, height = 260, yFmt = compact, yDomain, title, xFmt, markers = [], tableRows = 30 }: {
  x: string[];
  series: Series[];
  height?: number;
  yFmt?: (v: number) => string;
  yDomain?: [number, number];
  title: string;
  xFmt?: (s: string) => string;
  markers?: { i: number; label: string }[];
  tableRows?: number;
}) {
  const [hover, setHover] = useState<number | null>(null);
  const [table, setTable] = useState(false);
  const ref = useRef<SVGSVGElement>(null);
  const pad = { l: 56, r: 92, t: 12, b: 26 };
  const n = x.length;
  const [lo, hi] = useMemo(() => {
    if (yDomain) return yDomain;
    let a = Infinity, b = -Infinity;
    for (const s of series) for (const v of s.values) if (v !== null && Number.isFinite(v)) { a = Math.min(a, v); b = Math.max(b, v); }
    if (!Number.isFinite(a)) return [0, 1];
    const m = (b - a) * 0.06 || Math.abs(a) * 0.05 || 1;
    return [a - m, b + m];
  }, [series, yDomain]);
  const ticks = niceTicks(lo, hi, 5);
  const X = (i: number) => pad.l + (n <= 1 ? 0 : (i / (n - 1)) * (W - pad.l - pad.r));
  const Y = (v: number) => pad.t + (1 - (v - lo) / (hi - lo || 1)) * (height - pad.t - pad.b);
  const path = (vals: (number | null)[]) => {
    let d = "", pen = false;
    vals.forEach((v, i) => {
      if (v === null || !Number.isFinite(v)) { pen = false; return; }
      d += `${pen ? "L" : "M"}${X(i).toFixed(1)},${Y(v).toFixed(1)}`;
      pen = true;
    });
    return d;
  };
  const xt = useMemo(() => {
    const k = Math.max(1, Math.floor(n / 6));
    const out: number[] = [];
    for (let i = 0; i < n; i += k) out.push(i);
    return out;
  }, [n]);
  const onMove = (e: React.PointerEvent<SVGSVGElement>) => {
    const r = ref.current?.getBoundingClientRect();
    if (!r || n === 0) return;
    const px = ((e.clientX - r.left) / r.width) * W;
    const i = Math.round(((px - pad.l) / (W - pad.l - pad.r)) * (n - 1));
    setHover(Math.max(0, Math.min(n - 1, i)));
  };
  const lastIdx = (vals: (number | null)[]) => { for (let i = vals.length - 1; i >= 0; i--) if (vals[i] !== null) return i; return -1; };
  const fx = xFmt ?? ((s: string) => s);
  return (
    <figure className="brs-chart">
      <figcaption>
        <span className="t">{title}</span>
        {series.length >= 2 && (
          <span className="legend">
            {series.map((s) => (
              <span key={s.key} className="lg"><i style={{ background: s.color }} />{s.label}</span>
            ))}
          </span>
        )}
        <button className="linkish" onClick={() => setTable((t) => !t)}>{table ? "Chart" : "Table"}</button>
      </figcaption>
      {table ? (
        <div className="brs-scroll">
          <table className="brs-mini"><thead><tr><th>Date</th>{series.map((s) => <th key={s.key}>{s.label}</th>)}</tr></thead>
            <tbody>{x.slice(-tableRows).map((d, k) => {
              const i = n - Math.min(tableRows, n) + k;
              return <tr key={d}><td>{fx(d)}</td>{series.map((s) => <td key={s.key}>{s.values[i] === null ? "—" : yFmt(s.values[i] as number)}</td>)}</tr>;
            })}</tbody></table>
        </div>
      ) : (
        <div className="plot">
          <svg ref={ref} viewBox={`0 0 ${W} ${height}`} role="img" aria-label={title} onPointerMove={onMove}
            onPointerLeave={() => setHover(null)} style={{ touchAction: "none" }}>
            {ticks.map((t) => (
              <g key={t}>
                <line x1={pad.l} x2={W - pad.r} y1={Y(t)} y2={Y(t)} className="grid" />
                <text x={pad.l - 8} y={Y(t) + 4} className="ax" textAnchor="end">{yFmt(t)}</text>
              </g>
            ))}
            {xt.map((i) => <text key={i} x={X(i)} y={height - 6} className="ax" textAnchor="middle">{fx(x[i])}</text>)}
            {markers.map((m) => (
              <g key={`${m.i}-${m.label}`}>
                <line x1={X(m.i)} x2={X(m.i)} y1={pad.t} y2={height - pad.b} className="mark-line" />
                <text x={X(m.i) + 4} y={pad.t + 10} className="ax">{m.label}</text>
              </g>
            ))}
            {series.map((s) => (
              <path key={s.key} d={path(s.values)} fill="none" stroke={s.color} strokeWidth={s.width ?? 2}
                strokeLinejoin="round" strokeLinecap="round" />
            ))}
            {series.map((s) => {
              const i = lastIdx(s.values);
              if (i < 0) return null;
              return (
                <g key={s.key + "-end"}>
                  <circle cx={X(i)} cy={Y(s.values[i] as number)} r={4} fill={s.color} className="ring" />
                  <text x={X(i) + 8} y={Y(s.values[i] as number) + 4} className="end">{series.length > 1 ? `${s.label} ` : ""}{yFmt(s.values[i] as number)}</text>
                </g>
              );
            })}
            {hover !== null && (
              <g>
                <line x1={X(hover)} x2={X(hover)} y1={pad.t} y2={height - pad.b} className="cross" />
                {series.map((s) => s.values[hover] === null ? null : (
                  <circle key={s.key} cx={X(hover)} cy={Y(s.values[hover] as number)} r={4} fill={s.color} className="ring" />
                ))}
              </g>
            )}
          </svg>
          {hover !== null && (
            <div className="tip" style={{ left: `${(X(hover) / W) * 100}%` }}>
              <div className="tip-h">{fx(x[hover])}</div>
              {series.map((s) => (
                <div key={s.key} className="tip-r"><i style={{ background: s.color }} /><b>{s.values[hover] === null ? "—" : yFmt(s.values[hover] as number)}</b><span>{s.label}</span></div>
              ))}
            </div>
          )}
        </div>
      )}
    </figure>
  );
}

export function Bars({ items, title, fmtV = (v: number) => v.toLocaleString("en-IN"), max }: {
  items: { label: string; value: number; note?: string }[];
  title: string;
  fmtV?: (v: number) => string;
  max?: number;
}) {
  const [hover, setHover] = useState<number | null>(null);
  const m = max ?? Math.max(1, ...items.map((i) => Math.abs(i.value)));
  return (
    <figure className="brs-bars">
      <figcaption><span className="t">{title}</span></figcaption>
      <div className="rows">
        {items.map((it, i) => (
          <div key={it.label} className={`row${hover === i ? " on" : ""}`} onPointerEnter={() => setHover(i)}
            onPointerLeave={() => setHover(null)} tabIndex={0} onFocus={() => setHover(i)} onBlur={() => setHover(null)}
            title={`${it.label}: ${fmtV(it.value)}${it.note ? ` (${it.note})` : ""}`}>
            <span className="lbl">{it.label}</span>
            <span className="track"><span className="bar" style={{ width: `${Math.max(0.5, (Math.abs(it.value) / m) * 100)}%` }} /></span>
            <span className="val">{fmtV(it.value)}</span>
          </div>
        ))}
      </div>
    </figure>
  );
}
