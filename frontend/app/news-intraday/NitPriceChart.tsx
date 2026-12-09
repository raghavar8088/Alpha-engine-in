"use client";
// News-Based Intraday Trading: one stock's 5-minute closes and session VWAP for the day, with the news time and the paper
// entries marked. One price axis; two series told apart by hue AND line style, named in a legend and at their right
// ends; a crosshair tooltip on hover. Theme chart tokens only.
import { useMemo, useRef, useState } from "react";
import { type Any, hmIST, price } from "../../lib/newsIntraday";

type Series = { t: number[]; c: number[]; vwap: (number | null)[] };

export default function NitPriceChart({ series, newsAt, entries, levels, height = 260 }: {
  series: Series | null;
  newsAt?: number[];
  entries?: { t: number; price: number; label: string }[];
  levels?: { price: number; label: string; kind: "stop" | "target" | "level" }[];
  height?: number;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const [hover, setHover] = useState<number | null>(null);
  const W = 900;
  const H = height;
  const P = { top: 16, right: 96, bottom: 26, left: 56 };
  const n = series?.t?.length ?? 0;
  const geo = useMemo(() => {
    if (!series || n < 2) return null;
    const vals = [...series.c, ...series.vwap.filter((v): v is number => typeof v === "number"),
      ...(levels ?? []).map((l) => l.price), ...(entries ?? []).map((e) => e.price)];
    let lo = Math.min(...vals);
    let hi = Math.max(...vals);
    const pad = (hi - lo) * 0.06 || 1;
    lo -= pad; hi += pad;
    const t0 = series.t[0];
    const t1 = series.t[n - 1];
    const x = (t: number) => P.left + ((t - t0) / Math.max(t1 - t0, 1)) * (W - P.left - P.right);
    const y = (v: number) => P.top + (1 - (v - lo) / (hi - lo)) * (H - P.top - P.bottom);
    const path = (vs: (number | null)[]) => {
      let d = "";
      let pen = false;
      vs.forEach((v, i) => {
        if (typeof v !== "number") { pen = false; return; }
        d += `${pen ? "L" : "M"}${x(series.t[i]).toFixed(1)},${y(v).toFixed(1)}`;
        pen = true;
      });
      return d;
    };
    const ticks = [0, 0.25, 0.5, 0.75, 1].map((f) => lo + f * (hi - lo));
    return { x, y, lo, hi, t0, t1, close: path(series.c), vwap: path(series.vwap), ticks };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [series, levels, entries, H]);

  if (!series || n < 2 || !geo) {
    return <div className="empty">No 5-minute bars held for this stock today (the shared stream carries the universe; other names are read from Angel candles only while they are being scanned).</div>;
  }
  const lastC = series.c[n - 1];
  const lastV = [...series.vwap].reverse().find((v): v is number => typeof v === "number");
  const onMove = (e: React.MouseEvent) => {
    const r = ref.current?.getBoundingClientRect();
    if (!r) return;
    const fx = ((e.clientX - r.left) / r.width) * W;
    let best = 0;
    let dist = Infinity;
    series.t.forEach((t, i) => { const d = Math.abs(geo.x(t) - fx); if (d < dist) { dist = d; best = i; } });
    setHover(best);
  };
  const tag = (v: number) => `${(geo.y(v) / H) * 100}%`;
  return (
    <div className="npc">
      <div className="npc-legend" aria-hidden="true">
        <span><i className="sw close" />Close (5-minute)</span>
        <span><i className="sw vwap" />Session VWAP</span>
        {(newsAt ?? []).length > 0 && <span><i className="sw news" />News received</span>}
        {(entries ?? []).length > 0 && <span><i className="sw entry" />Paper entry</span>}
      </div>
      <div ref={ref} className="npc-wrap" onMouseMove={onMove} onMouseLeave={() => setHover(null)}>
        <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" role="img"
          aria-label={`5-minute closes from ${price(series.c[0])} to ${price(lastC)}`}>
          {geo.ticks.map((v) => <line key={v} x1={P.left} x2={W - P.right} y1={geo.y(v)} y2={geo.y(v)} stroke="var(--chart-grid)" strokeWidth={1} vectorEffect="non-scaling-stroke" />)}
          {(levels ?? []).map((l, i) => <line key={`l${i}`} x1={P.left} x2={W - P.right} y1={geo.y(l.price)} y2={geo.y(l.price)}
            stroke={l.kind === "stop" ? "var(--chart-down)" : l.kind === "target" ? "var(--chart-up)" : "var(--chart-neutral)"}
            strokeWidth={1} strokeDasharray="2 4" vectorEffect="non-scaling-stroke" />)}
          {(newsAt ?? []).filter((t) => t >= geo.t0 && t <= geo.t1 + 300).map((t, i) => <line key={`n${i}`} x1={geo.x(t)} x2={geo.x(t)} y1={P.top} y2={H - P.bottom}
            stroke="var(--chart-neutral)" strokeWidth={1.5} strokeDasharray="4 3" vectorEffect="non-scaling-stroke" />)}
          <path d={geo.vwap} fill="none" stroke="var(--chart-s2)" strokeWidth={2} strokeDasharray="6 4" vectorEffect="non-scaling-stroke" />
          <path d={geo.close} fill="none" stroke="var(--chart-s1)" strokeWidth={2} strokeLinejoin="round" vectorEffect="non-scaling-stroke" />
          {hover !== null && <line x1={geo.x(series.t[hover])} x2={geo.x(series.t[hover])} y1={P.top} y2={H - P.bottom} stroke="var(--chart-axis)" strokeWidth={1} strokeDasharray="3 3" vectorEffect="non-scaling-stroke" />}
        </svg>
        {/* markers and labels in HTML, so they keep their shape when the SVG stretches */}
        {(entries ?? []).filter((e) => e.t >= geo.t0 - 300 && e.t <= geo.t1 + 300).map((e, i) => (
          <span key={`e${i}`} className="npc-entry" title={`${e.label} at ${price(e.price)}`}
            style={{ left: `${(geo.x(Math.min(Math.max(e.t, geo.t0), geo.t1)) / W) * 100}%`, top: tag(e.price) }} />
        ))}
        <span className="npc-end s1" style={{ top: tag(lastC) }}>{price(lastC)}</span>
        {typeof lastV === "number" && Math.abs(geo.y(lastV) - geo.y(lastC)) > 14 && <span className="npc-end s2" style={{ top: tag(lastV) }}>VWAP {price(lastV)}</span>}
        {(levels ?? []).map((l, i) => <span key={`t${i}`} className="npc-level" style={{ top: tag(l.price) }}>{l.label} {price(l.price)}</span>)}
        {geo.ticks.map((v) => <span key={`y${v}`} className="npc-y" style={{ top: tag(v) }}>{v.toFixed(2)}</span>)}
        {hover !== null && (
          <div className="npc-tip" style={{ left: `${(geo.x(series.t[hover]) / W) * 100}%` }}>
            <div className="muted">{hmIST(series.t[hover])} IST</div>
            <div>Close {price(series.c[hover])}</div>
            <div>VWAP {price(series.vwap[hover])}</div>
          </div>
        )}
        <div className="npc-x"><span>{hmIST(geo.t0)}</span><span>{hmIST(geo.t1)}</span></div>
      </div>
      <style jsx>{`
        .npc-legend { display: flex; flex-wrap: wrap; gap: 6px 16px; font-size: 11.5px; color: var(--text-muted); padding: 0 4px 6px; }
        .npc-legend span { display: inline-flex; align-items: center; gap: 6px; }
        .sw { display: inline-block; width: 18px; height: 0; border-top: 2px solid; }
        .sw.close { border-color: var(--chart-s1); }
        .sw.vwap { border-color: var(--chart-s2); border-top-style: dashed; }
        .sw.news { border-color: var(--chart-neutral); border-top-style: dotted; width: 14px; }
        .sw.entry { width: 10px; height: 10px; border: 2px solid var(--canvas); border-radius: 50%; background: var(--text); }
        .npc-wrap { position: relative; padding-bottom: 18px; }
        svg { display: block; width: 100%; height: ${H}px; }
        .npc-entry { position: absolute; width: 10px; height: 10px; margin: -5px 0 0 -5px; border-radius: 50%; background: var(--text);
          border: 2px solid var(--canvas); box-shadow: 0 0 0 1px var(--text); }
        .npc-end, .npc-level { position: absolute; right: 0; transform: translateY(-50%); font-size: 10.5px; font-family: var(--font-data);
          background: var(--panel); border: 1px solid var(--panel-border); border-radius: 5px; padding: 1px 5px; color: var(--text); white-space: nowrap; }
        .npc-level { color: var(--text-muted); right: 0; }
        .npc-y { position: absolute; left: 0; transform: translateY(-50%); font-size: 10px; color: var(--text-faint); font-family: var(--font-data); }
        .npc-x { position: absolute; left: ${((P.left / W) * 100).toFixed(2)}%; right: ${((P.right / W) * 100).toFixed(2)}%; bottom: 0;
          display: flex; justify-content: space-between; font-size: 10.5px; color: var(--text-faint); }
        .npc-tip { position: absolute; top: 4px; transform: translateX(-50%); background: var(--tooltip); color: var(--tooltip-text);
          border-radius: 8px; padding: 6px 10px; font-size: 11px; pointer-events: none; white-space: nowrap; box-shadow: var(--shadow-md); z-index: 3; }
        .npc-tip .muted { color: var(--tooltip-muted); }
      `}</style>
    </div>
  );
}

/** The chart's inputs from /scanner/{symbol}. */
export function chartInputs(d: Any) {
  const s = d?.series;
  const series = s && Array.isArray(s.t) ? { t: s.t as number[], c: s.c as number[], vwap: (s.vwap ?? []) as (number | null)[] } : null;
  const newsAt = ((d?.events ?? []) as Any[]).map((e) => Date.parse(e.disseminated_at) / 1000).filter((x) => Number.isFinite(x));
  const entries = ((d?.positions ?? []) as Any[]).map((p) => ({
    t: Date.parse(p.opened_at) / 1000, price: Number(p.entry_price), label: `${p.strategy_id} ${p.side === "BUY" ? "long" : "short"}`,
  })).filter((e) => Number.isFinite(e.t) && Number.isFinite(e.price));
  return { series, newsAt, entries };
}
