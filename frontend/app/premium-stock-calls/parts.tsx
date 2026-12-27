"use client";

// The pictures of the premium stock calls: action chip, share mark, price bar, candle chart, result line. Colours are the app's theme tokens (styles.tsx).

import { useCallback, useEffect, useRef, useState, type KeyboardEvent, type PointerEvent, type ReactNode } from "react";
import { HORIZONS, action, day, month, num, rs, sp, srs, type Call, type Horizon, type Series, type Tone } from "../../lib/stockCalls";

/** The width an element really has: the charts are drawn in true pixels, so their letters stay readable on a phone. */
export function useWidth<T extends HTMLElement>(): [React.RefObject<T | null>, number] {
  const ref = useRef<T>(null);
  const [w, setW] = useState(0);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const set = () => setW(Math.round(el.clientWidth));
    set();
    const o = new ResizeObserver(set);
    o.observe(el);
    return () => o.disconnect();
  }, []);
  return [ref, w];
}

const ICON: Record<Tone, ReactNode> = {
  buy: <path d="M12 19V5M6 11l6-6 6 6" />,
  hold: <path d="M9 6v12M15 6v12" />,
  part: <><circle cx="12" cy="12" r="8" /><path d="M12 4v16" /></>,
  win: <path d="M5 12.5l4.5 4.5L19 7.5" />,
  loss: <path d="M6 6l12 12M18 6L6 18" />,
  flat: <path d="M6 12h12" />,
};
export function Icon({ tone, children }: { tone?: Tone; children?: ReactNode }) {
  return <svg className="psc-i" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{children ?? (tone && ICON[tone])}</svg>;
}
export function ActionChip({ c, big }: { c: Call; big?: boolean }) {
  const a = action(c);
  return <span className={`psc-act psc-act-${a.tone}${big ? " big" : ""}`}><Icon tone={a.tone} />{a.text}</span>;
}
export const HorizonChip = ({ h }: { h: Horizon }) => <span className="psc-chip">{HORIZONS[h].name}</span>;
export const BackChip = ({ c }: { c: Call }) =>
  c.back ? <span className="psc-chip psc-chip-back" title="This call was not made on that day. It was worked out on 27 Dec 2026 with the same rules and the prices of that time.">Worked out afterwards</span>
    : <span className="psc-chip psc-chip-live" title="Made by the server on the evening of that day">Made live</span>;
export function Mark({ sym }: { sym: string }) {
  return <span className="psc-mark" aria-hidden="true">{sym.replace(/[^A-Z0-9]/g, "").slice(0, 2)}</span>;
}
export function Seg<T extends string>({ value, list, on, label, className = "" }: { value: T; list: [T, ReactNode][]; on: (v: T) => void; label: string; className?: string }) {
  return <div className={`psc-seg ${className}`} role="group" aria-label={label}>{list.map(([k, t]) => <button type="button" key={k} aria-pressed={value === k} onClick={() => on(k)}>{t}</button>)}</div>;
}
/** A head cell with this mark gets no sort arrows (components/SortableTables). */
export const NoSort = () => <span data-sort-mark="" hidden />;
export function Move({ pct }: { pct: number | null }) {
  if (pct == null) return null;
  if (Math.abs(pct) < 0.005) return <span className="psc-dim">unchanged</span>;
  const up = pct >= 0;
  return <span className={up ? "psc-up" : "psc-down"}><span aria-hidden="true">{up ? "▲" : "▼"}</span> {up ? "" : "−"}{num(Math.abs(pct), 2)}%</span>;
}

// ---------------------------------------------------------------- the price bar
/** From the stop loss on the left to the last target on the right, and where the price is. `big`: with names and prices. */
export function Track({ c, price, big }: { c: Call; price: number | null; big?: boolean }) {
  const [box, w] = useWidth<HTMLDivElement>();
  const at0 = c.buy ? c.buy[2] : c.hi, top = c.t[c.t.length - 1], p = price ?? c.end?.[1] ?? null;
  const a = Math.min(c.sl0, p ?? c.sl0), b = Math.max(top, p ?? top), gap = (b - a) * 0.03, lo = a - gap, hi = b + gap;
  const x = (v: number) => (100 * (v - lo)) / (hi - lo);
  const side = c.st === "wait" ? "flat" : p != null && p >= at0 ? "up" : "down", raised = c.sl > c.sl0 + 1e-6;
  const words = `Stop loss ${rs(c.sl)}, buy range ${rs(c.lo)} to ${rs(c.hi)}, ${c.t.map((t, i) => `target ${i + 1} ${rs(t)}${(c.hit ?? 0) > i ? " reached" : ""}`).join(", ")}${p != null ? `, ${c.st === "done" ? "sold at" : "price now"} ${rs(p)}` : ""}`;
  const bar = (
    <div className="psc-track-bar">
      <span className="psc-track-risk" style={{ left: 0, width: `${x(at0)}%` }} />
      {p != null && c.buy && <span className={`psc-track-fill ${side}`} style={{ left: `${Math.min(x(at0), x(p))}%`, width: `${Math.abs(x(p) - x(at0))}%` }} />}
      <span className="psc-track-range" style={{ left: `${x(c.lo)}%`, width: `${Math.max(x(c.hi) - x(c.lo), 0.8)}%` }} />
      <span className="psc-track-stop" style={{ left: `${x(c.sl)}%` }} />
      {c.t.map((t, i) => <span key={i} className={`psc-track-goal${(c.hit ?? 0) > i ? " hit" : ""}`} style={{ left: `${x(t)}%` }}>{(c.hit ?? 0) > i && <Icon tone="win" />}</span>)}
      {p != null && <span className={`psc-track-now ${side}`} style={{ left: `${x(p)}%` }} />}
    </div>
  );
  if (!big) return <div className="psc-track" role="img" aria-label={words} title={words}>{bar}</div>;

  // names above and below the bar; those too close to each other are pushed apart
  const spread = (list: { key: string; v: number; w: number }[]) => {
    const s = list.map((e) => ({ ...e, x: (x(e.v) / 100) * w })).sort((m, n) => m.x - n.x);
    for (const e of s) e.x = Math.min(Math.max(e.x, e.w / 2), w - e.w / 2);
    for (let i = 1; i < s.length; i++) s[i].x = Math.max(s[i].x, s[i - 1].x + (s[i - 1].w + s[i].w) / 2 + 4);
    for (let i = s.length - 1; i >= 0; i--) { const most = i === s.length - 1 ? w - s[i].w / 2 : s[i + 1].x - (s[i + 1].w + s[i].w) / 2 - 4; s[i].x = Math.min(s[i].x, most); }
    return new Map(s.map((e) => [e.key, e.x]));
  };
  const small = w < 520, wide = (t: string) => Math.max(small ? 50 : 62, t.length * (small ? 6.2 : 7) + (small ? 6 : 14));
  const above = spread([{ key: "buy", v: (c.lo + c.hi) / 2, w: wide(`${rs(c.lo)}–${num(c.hi)}`) }, ...c.t.map((t, i) => ({ key: `t${i}`, v: t, w: wide(rs(t)) + (small ? 2 : 10) }))]);
  const below = spread([{ key: "sl", v: c.sl, w: raised && !small ? 118 : 74 }, ...(p != null ? [{ key: "now", v: p, w: c.st === "done" ? 74 : 82 }] : [])]);
  const hidden = w > 0 ? undefined : { visibility: "hidden" as const };     // the room for the names is there from the first moment, so that nothing jumps
  return (
    <div className="psc-track big" role="img" aria-label={words}>
      <div ref={box} className="psc-track-in">
        <div className="psc-track-row top" style={hidden}>
          <span className="buy" style={{ left: above.get("buy") }}><small>Buy range</small><b>{rs(c.lo)}–{num(c.hi, c.hi % 1 ? 2 : 0)}</b></span>
          {c.t.map((t, i) => <span key={i} className={(c.hit ?? 0) > i ? "goal hit" : "goal"} style={{ left: above.get(`t${i}`) }}><small>{small ? `T${i + 1}` : `Target ${i + 1}`}{(c.hit ?? 0) > i ? " ✓" : ""}</small><b>{rs(t)}</b></span>)}
        </div>
        {bar}
        <div className="psc-track-row bottom" style={hidden}>
          <span className="stop" style={{ left: below.get("sl") }}><small>{raised && !small ? "Stop loss, moved up" : "Stop loss"}</small><b>{rs(c.sl)}</b></span>
          {p != null && <span className={`now ${side}`} style={{ left: below.get("now") }}><small>{c.st === "done" ? "Sold at" : "Price now"}</small><b>{rs(p)}</b></span>}
        </div>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- candles
const NAMES: Record<string, string> = { buy: "Bought", stop: "Sold", time: "Sold", "no trading": "Sold" };
function ticks(a: number, b: number, n: number): number[] {
  const raw = (b - a) / n, mag = 10 ** Math.floor(Math.log10(raw)), step = [1, 2, 2.5, 5, 10].map((k) => k * mag).find((k) => k >= raw) ?? raw, out: number[] = [];
  for (let v = Math.ceil(a / step) * step; v <= b; v += step) out.push(v);
  return out;
}
export function CandleChart({ c, s, price, word = "Call" }: { c: Call; s: Series; price: number | null; word?: string }) {
  const [box, W] = useWidth<HTMLDivElement>();
  const [at, setAt] = useState<number | null>(null);
  const n = s.c.length, small = W < 560, H = small ? 300 : 380, R = small ? 84 : 118, L = small ? 40 : 52, T = 14, B = 24;
  const ended = !!c.end, a = Math.min(...s.l, c.sl0), b = Math.max(...s.h, ended ? Math.max(...c.t.slice(0, (c.hit ?? 0) + 1)) : c.t[c.t.length - 1]), pad = (b - a) * 0.05;
  const lo = a - pad, hi = b + pad, pw = Math.max(W - L - R, 10), step = pw / n, X = (i: number) => L + step * (i + 0.5), Y = (v: number) => T + ((hi - v) / (hi - lo)) * (H - T - B);
  const find = (d: string) => { const i = s.days.findIndex((q) => q >= d); return i < 0 ? n - 1 : i; };
  const from = s.closesOnly ? 0 : find(c.made), to = c.end && !s.closesOnly ? find(c.end[0]) : n - 1, body = Math.max(1, Math.min(9, step * 0.64));

  // names of the levels on the right, pushed apart where they would touch
  const levels = [
    ...c.t.map((t, i) => ({ v: t, text: `T${i + 1}${(c.hit ?? 0) > i ? " ✓" : ""}`, cls: "goal", dash: false })),
    { v: (c.lo + c.hi) / 2, text: "Buy", cls: "range", dash: false },
    { v: c.sl, text: "Stop", cls: "stop", dash: true },
    ...(!ended && price ? [{ v: price, text: "Now", cls: "now", dash: true }] : []),
  ].filter((e) => e.v >= lo && e.v <= hi).map((e) => ({ ...e, y: Y(e.v) })).sort((m, k) => m.y - k.y);
  for (let i = 1; i < levels.length; i++) levels[i].y = Math.max(levels[i].y, levels[i - 1].y + 15);
  for (let i = levels.length - 1; i >= 0; i--) levels[i].y = Math.min(levels[i].y, i === levels.length - 1 ? H - B - 2 : levels[i + 1].y - 15);

  const months: { i: number; text: string }[] = [];
  s.days.forEach((d, i) => { if (d && i > 0 && s.days[i - 1].slice(0, 7) !== d.slice(0, 7) && X(i) - (months.length ? X(months[months.length - 1].i) : -99) > 46 && X(i) < W - R - 20) months.push({ i, text: month(d).slice(0, 3) + (d.slice(5, 7) === "01" ? ` ${d.slice(0, 4)}` : "") }); });
  const marks = s.closesOnly ? [] : c.ev.filter((e) => e[1] !== "cash" && e[1] !== "split").map((e) => ({ e, i: find(e[0]) }));
  const pick = useCallback((e: PointerEvent<SVGSVGElement>) => {
    const r = e.currentTarget.getBoundingClientRect(), i = Math.floor((e.clientX - r.left - L) / step);
    setAt(i >= 0 && i < n ? i : null);
  }, [n, step]);
  const key = (e: KeyboardEvent) => {
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    e.preventDefault();
    setAt((v) => Math.min(n - 1, Math.max(0, (v ?? n) + (e.key === "ArrowLeft" ? -1 : 1))));
  };
  const h = at != null && at < n ? at : null;
  return (
    <div className="psc-chart" ref={box}>
      {W > 0 && n > 1 && (
        <svg width={W} height={H} role="img" tabIndex={0} aria-label={`Daily prices of ${c.sym} with the levels of the ${word.toLowerCase()}. Use the arrow keys for one day.`} onPointerMove={pick} onPointerDown={pick} onPointerLeave={() => setAt(null)} onKeyDown={key} onBlur={() => setAt(null)}>
          {ticks(lo, hi, small ? 4 : 6).map((v) => <g key={v}><line x1={L} x2={W - R} y1={Y(v)} y2={Y(v)} className="grid" /><text x={L - 7} y={Y(v) + 4} textAnchor="end" className="axis">{num(v, v < 20 ? 1 : 0)}</text></g>)}
          {months.map((m) => <g key={m.i}><line x1={X(m.i) - step / 2} x2={X(m.i) - step / 2} y1={H - B} y2={H - B + 4} className="tick" /><text x={X(m.i) - step / 2 + 3} y={H - 7} className="axis">{m.text}</text></g>)}
          {/* the levels stand from the call to its end */}
          <rect x={X(from)} width={Math.max(X(to) - X(from), 2) + (ended ? 0 : step / 2)} y={Y(c.hi)} height={Math.max(Y(c.lo) - Y(c.hi), 2)} className="range" />
          {c.t.map((t, i) => t <= hi && <line key={i} x1={X(from)} x2={ended ? X(to) : W - R} y1={Y(t)} y2={Y(t)} className="goal" />)}
          <line x1={X(from)} x2={ended ? X(to) : W - R} y1={Y(c.sl0)} y2={Y(c.sl0)} className={c.sl > c.sl0 + 1e-6 ? "stop old" : "stop"} />
          {c.sl > c.sl0 + 1e-6 && <line x1={X(find(c.ev.find((e) => e[1] === "T1")?.[0] ?? c.made))} x2={ended ? X(to) : W - R} y1={Y(c.sl)} y2={Y(c.sl)} className="stop" />}
          {!s.closesOnly && <line x1={X(from)} x2={X(from)} y1={T} y2={H - B} className="made" />}
          {s.closesOnly ? <polyline className="closes" points={s.c.map((v, i) => `${X(i)},${Y(v)}`).join(" ")} />
            : s.c.map((v, i) => { const up = v >= s.o[i]; return (
              <g key={i} className={up ? "up" : "down"}>
                <line x1={X(i)} x2={X(i)} y1={Y(s.h[i])} y2={Y(s.l[i])} />
                <rect x={X(i) - body / 2} width={body} y={Y(Math.max(s.o[i], v))} height={Math.max(1, Math.abs(Y(s.o[i]) - Y(v)))} rx={body > 4 ? 1 : 0} />
              </g>); })}
          {!s.closesOnly && <text x={Math.min(X(from) + 4, W - R - 30)} y={T + 8} className="made-text">{word}</text>}
          {marks.map(({ e, i }) => { const sell = e[1] !== "buy", y = sell ? Y(s.h[i]) - 9 : Y(s.l[i]) + 9, d = sell ? -1 : 1, win = /^T/.test(e[1]) || (c.res ?? 0) > 0; return (
            <g key={`${e[0]}${e[1]}`} className={`mark ${sell ? (win ? "win" : "loss") : "in"}`}>
              <path d={`M${X(i)} ${y}l-5 ${8 * d}h10z`} /><text x={Math.min(Math.max(X(i), 22), W - R - 18)} y={y + (sell ? -12 : 19)} textAnchor="middle">{NAMES[e[1]] ?? e[1]}</text>
            </g>); })}
          {!ended && price && <circle cx={X(n - 1)} cy={Y(price)} r={4} className="now" />}
          {levels.map((e) => <g key={e.text} className={`level ${e.cls}`}><line x1={W - R} x2={W - R + 6} y1={Y(e.v)} y2={e.y} /><text x={W - R + 9} y={e.y + 4}>{e.text} <tspan>{e.cls === "range" ? (small ? `≤ ${num(c.hi, c.hi < 100 ? 2 : 0)}` : `${num(c.lo, c.hi < 100 ? 2 : 0)}–${num(c.hi, c.hi < 100 ? 2 : 0)}`) : num(e.v, e.v % 1 && e.v < 1000 ? 2 : 0)}</tspan></text></g>)}
          {h != null && <line x1={X(h)} x2={X(h)} y1={T} y2={H - B} className="cross" />}
        </svg>
      )}
      {h != null && (
        <div className="psc-tip" style={{ left: Math.min(Math.max(X(h) + (X(h) > W / 2 ? -172 : 14), 0), Math.max(W - 160, 0)) }}>
          <b>{s.days[h] ? day(s.days[h]) : "Closing price"}</b>
          {s.closesOnly ? <span>Close <i>{rs(s.c[h])}</i></span> : <>
            <span>Open <i>{rs(s.o[h])}</i></span><span>High <i>{rs(s.h[h])}</i></span><span>Low <i>{rs(s.l[h])}</i></span><span>Close <i>{rs(s.c[h])}</i></span></>}
          {h > 0 && <span>Day <i className={s.c[h] >= s.c[h - 1] ? "psc-up" : "psc-down"}>{sp(s.c[h] / s.c[h - 1] - 1, 2)}</i></span>}
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------- all calls against the index
export function ResultLine({ rows, pot }: { rows: { day: string; rs: number; ix: number }[]; pot: number }) {
  const [box, W] = useWidth<HTMLDivElement>();
  const [at, setAt] = useState<number | null>(null);
  const n = rows.length, small = W < 560, H = small ? 240 : 300, L = small ? 44 : 54, R = small ? 74 : 104, T = 14, B = 24;
  const mine = rows.map((r) => (100 * r.rs) / pot), idx = rows.map((r) => 100 * (r.ix / rows[0].ix - 1)), all = [...mine, ...idx.filter(Number.isFinite), 0];
  const a = Math.min(...all), b = Math.max(...all), pad = Math.max((b - a) * 0.08, 0.5), lo = a - pad, hi = b + pad;
  const X = (i: number) => L + ((W - L - R) * i) / Math.max(n - 1, 1), Y = (v: number) => T + ((hi - v) / (hi - lo)) * (H - T - B);
  const path = (v: number[]) => v.map((y, i) => (Number.isFinite(y) ? `${i ? "L" : "M"}${X(i).toFixed(1)} ${Y(y).toFixed(1)}` : "")).join("");
  const move = (e: PointerEvent<SVGSVGElement>) => { const r = e.currentTarget.getBoundingClientRect(); setAt(Math.min(n - 1, Math.max(0, Math.round(((e.clientX - r.left - L) / (W - L - R)) * (n - 1))))); };
  const key = (e: KeyboardEvent) => { if (e.key === "ArrowLeft" || e.key === "ArrowRight") { e.preventDefault(); setAt((v) => Math.min(n - 1, Math.max(0, (v ?? n - 1) + (e.key === "ArrowLeft" ? -1 : 1)))); } };
  const months: number[] = [];
  rows.forEach((r, i) => { if (i && rows[i - 1].day.slice(0, 7) !== r.day.slice(0, 7) && X(i) - (months.length ? X(months[months.length - 1]) : -99) > (small ? 40 : 52)) months.push(i); });
  let y1 = Y(mine[n - 1] ?? 0), y2 = Y(idx[n - 1] ?? 0);
  if (Math.abs(y1 - y2) < 30) { const m = (y1 + y2) / 2, up = y1 <= y2 ? -1 : 1; y1 = m + 15 * up; y2 = m - 15 * up; }
  const h = at != null && at < n ? at : null, pt = (v: number) => sp(v / 100, 1);
  return (
    <div className="psc-chart" ref={box}>
      <div className="psc-legend"><span className="s1">These calls</span><span className="s2">NIFTY 500 with dividends</span></div>
      {W > 0 && n > 1 && (
        <svg width={W} height={H} role="img" tabIndex={0} aria-label="Result of all calls in percent of the pot, against the NIFTY 500. Use the arrow keys for one day." onPointerMove={move} onPointerDown={move} onPointerLeave={() => setAt(null)} onKeyDown={key} onBlur={() => setAt(null)}>
          {ticks(lo, hi, 5).map((v) => <g key={v}><line x1={L} x2={W - R} y1={Y(v)} y2={Y(v)} className={Math.abs(v) < 1e-9 ? "zero" : "grid"} /><text x={L - 7} y={Y(v) + 4} textAnchor="end" className="axis">{sp(v / 100, 0)}</text></g>)}
          {months.map((i) => <text key={i} x={X(i)} y={H - 7} className="axis">{month(rows[i].day).slice(0, 3)}{rows[i].day.slice(5, 7) === "01" ? ` ${rows[i].day.slice(0, 4)}` : ""}</text>)}
          <path d={path(idx)} className="s2" /><path d={path(mine)} className="s1" />
          <circle cx={X(n - 1)} cy={Y(mine[n - 1])} r={4} className="s1" /><circle cx={X(n - 1)} cy={Y(idx[n - 1])} r={4} className="s2" />
          <text x={X(n - 1) + 9} y={y1 - 1} className="end"><tspan>{pt(mine[n - 1])}</tspan><tspan x={X(n - 1) + 9} dy="13" className="who">These calls</tspan></text>
          <text x={X(n - 1) + 9} y={y2 - 1} className="end"><tspan>{pt(idx[n - 1])}</tspan><tspan x={X(n - 1) + 9} dy="13" className="who">NIFTY 500</tspan></text>
          {h != null && <><line x1={X(h)} x2={X(h)} y1={T} y2={H - B} className="cross" /><circle cx={X(h)} cy={Y(mine[h])} r={4} className="s1" />{Number.isFinite(idx[h]) && <circle cx={X(h)} cy={Y(idx[h])} r={4} className="s2" />}</>}
        </svg>
      )}
      {h != null && (
        <div className="psc-tip" style={{ left: Math.min(Math.max(X(h) + (X(h) > W / 2 ? -196 : 14), 0), Math.max(W - 184, 0)) }}>
          <b>{day(rows[h].day)}</b><span>These calls <i>{pt(mine[h])}</i></span><span> <i>{srs(rows[h].rs)}</i></span><span>NIFTY 500 <i>{pt(idx[h])}</i></span>
        </div>
      )}
    </div>
  );
}
