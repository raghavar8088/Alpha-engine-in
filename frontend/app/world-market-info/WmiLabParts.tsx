"use client";

// BTC Strategy Lab & Paper Trading (World Market Info tab, 6 Dec 2026): the shared pieces of its sub-tabs - the API
// calls (/api/wmi/lab/...), a polling loader, rupee and percent formats, side and status badges, the write-key gate
// for changes, and two small SVG charts (a line with a hover crosshair, daily bars with a hover card). PAPER ONLY:
// every change the page can make goes to the lab's own settings or command collection with the module's write key;
// nothing here reaches an order, an account or a credential.
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { type Any, wmiGet, wmiPost } from "./wmi";
import { Badge } from "./WmiParts";

export const lab = (path: string): Promise<Any> => wmiGet(`/lab${path}`);
export const labPost = (path: string, body: Any, key: string): Promise<Any> => wmiPost(`/lab${path}`, body, key);

/** Load once, then again every `ms` while the page is visible, without blanking what is shown. */
export function usePoll<T = Any>(fn: () => Promise<T>, ms: number, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const live = useRef(true);
  const run = useCallback(async (quiet = false) => {
    if (!quiet) setLoading(true);
    try {
      const d = await fn();
      if (live.current) {
        setData(d);
        setError(null);
      }
    } catch (e) {
      if (live.current && !quiet) setError(e instanceof Error ? e.message : String(e));
    } finally {
      if (live.current && !quiet) setLoading(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  useEffect(() => {
    live.current = true;
    run();
    const id = ms > 0 ? window.setInterval(() => {
      if (document.visibilityState === "visible") run(true);
    }, ms) : 0;
    return () => {
      live.current = false;
      if (id) window.clearInterval(id);
    };
  }, [run, ms]);
  return { data, error, loading, reload: () => run(true) };
}

// ------------------------------------------------------------------------------------------------ numbers
const sgn = (x: number) => (x > 0 ? "+" : x < 0 ? "−" : "");
const isNum = (x: unknown): x is number => typeof x === "number" && isFinite(x);

/** Rupees with Indian grouping; `signed` puts + on a gain. */
export function rs(v: unknown, signed = true, d = 0): string {
  if (!isNum(v)) return "—";
  const a = Math.abs(v);
  const s = a.toLocaleString("en-IN", { minimumFractionDigits: d, maximumFractionDigits: d });
  return `${signed ? sgn(v) : v < 0 ? "−" : ""}₹${s}`;
}
export const pc = (v: unknown, d = 2): string => (isNum(v) ? `${sgn(v)}${Math.abs(v).toFixed(d)}%` : "—");
export const n0 = (v: unknown, d = 0): string => (isNum(v) ? v.toLocaleString("en-IN", { maximumFractionDigits: d }) : "—");
export const px = (v: unknown): string => (isNum(v) ? v.toLocaleString("en-US", { minimumFractionDigits: 1, maximumFractionDigits: 1 }) : "—");
export const rr = (v: unknown, d = 2): string => (isNum(v) ? `${sgn(v)}${Math.abs(v).toFixed(d)}R` : "—");
export const tone = (v: unknown) => (!isNum(v) || v === 0 ? "" : v > 0 ? "lab-pos" : "lab-neg");
/** Profit factor; the engine writes 999 when a record has wins and no loss yet. */
export const pf = (v: unknown): string => (!isNum(v) ? "—" : v >= 999 ? "∞" : v.toFixed(2));

export const CAT_LABEL: Record<string, string> = {
  scalping: "Scalping", intraday: "Intraday", momentum: "Momentum trading", trend: "Trend following",
  breakout: "Breakout and breakdown", reversal: "Trend reversal", mean_reversion: "Mean reversion",
  liquidity_sweep: "Liquidity sweep", smc: "Smart Money Concepts", order_block: "Order block trading",
  fvg: "Fair Value Gap trading", open_interest: "Open interest analysis", funding: "Funding rate strategies",
  order_flow: "Volume and order flow", volatility: "Volatility expansion", liquidation: "Liquidation-based strategies",
  squeeze: "Short and long squeeze", global: "Global market correlation", news: "News and economic events",
  sessions: "Asian, London and New York sessions", mtf: "Multi-timeframe confirmation", levels: "Support and resistance",
  price_action: "Price action", onchain: "On-chain data strategies", hybrid: "Hybrid and multi-factor",
};

/** The rendered width of a box, so a chart's SVG units are pixels and its text is never stretched. */
function useWidth(fallback: number): [React.RefObject<HTMLDivElement | null>, number] {
  const ref = useRef<HTMLDivElement | null>(null);
  const [w, setW] = useState(fallback);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const set = () => {
      const cs = window.getComputedStyle(el);
      const inner = el.clientWidth - (parseFloat(cs.paddingLeft) || 0) - (parseFloat(cs.paddingRight) || 0);
      setW(Math.max(260, Math.floor(inner)));
    };
    set();
    const ro = new ResizeObserver(set);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return [ref, w];
}

/** Epoch seconds in India time: "6 Dec 14:05". */
const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
export function t2(t: unknown, withDay = true): string {
  if (!isNum(t)) return "—";
  const d = new Date((t + 19800) * 1000);
  const hm = `${String(d.getUTCHours()).padStart(2, "0")}:${String(d.getUTCMinutes()).padStart(2, "0")}`;
  return withDay ? `${d.getUTCDate()} ${MON[d.getUTCMonth()]} ${hm}` : hm;
}
export const dayLabel = (iso: string) => `${parseInt(iso.slice(8, 10), 10)} ${MON[parseInt(iso.slice(5, 7), 10) - 1]}`;
export function dur(s: unknown): string {
  if (!isNum(s)) return "—";
  if (s < 3600) return `${Math.round(s / 60)} min`;
  if (s < 172800) return `${(s / 3600).toFixed(1)} h`;
  return `${(s / 86400).toFixed(1)} d`;
}
export const words = (s: unknown) => (typeof s === "string" ? s.replace(/_/g, " ") : "—");

/** The engine's daily rows ({day, net_inr, trades}) as the Premium Strategies day boxes read them. */
export const toStrip = (days: Any[] | undefined) =>
  (days || []).filter((d) => d && d.day).map((d) => ({ date: String(d.day), pnl: Number(d.net_inr) || 0, trades: d.trades }));

// ------------------------------------------------------------------------------------------------ badges
export function Side({ side }: { side?: number }) {
  if (side == null) return <span className="wmi-muted">—</span>;
  return <span className={`lab-side ${side > 0 ? "long" : "short"}`}>{side > 0 ? "Long" : "Short"}</span>;
}

const STATUS: Record<string, [string, string]> = {
  active: ["on", "Active"], off: ["muted", "Off"], flagged: ["warn", "Flagged"], unverified: ["loss", "Unverified"],
  error: ["loss", "Error"], failed_verification: ["loss", "Failed verification"],
};
export function StatusBadge({ s }: { s?: string }) {
  const [t, l] = STATUS[s || ""] || ["", s || "—"];
  return <Badge tone={t}>{l}</Badge>;
}

export function Action({ a }: { a?: Any | null }) {
  if (!a) return <span className="wmi-muted">—</span>;
  const t = a.action === "opened" ? "on" : a.action === "rested" ? "soft" : "muted";
  return (
    <span className="lab-act">
      <Badge tone={t}>{a.action}{a.qty ? ` ${a.qty} ct` : ""}</Badge>
      {a.why ? <span className="wmi-muted">{a.why}</span> : null}
    </span>
  );
}

// ------------------------------------------------------------------------------------------------ changes
/** Changes need the module's write key (the same one as Jobs & Settings). Returns a runner and its message. */
export function useWrite(writeKey: string, after?: () => void) {
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const run = async (fn: () => Promise<Any>, ok: string) => {
    setErr(null);
    setMsg(null);
    if (!writeKey) {
      setErr("Enter the module's write key first (Settings sub-tab, or Jobs & Settings).");
      return;
    }
    setBusy(true);
    try {
      const r = await fn();
      setMsg(r?.note ? `${ok} ${r.note}.` : ok);
      after?.();
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };
  const note = (msg || err) ? <div className={err ? "wmi-err" : "lab-ok"}>{err || msg}</div> : null;
  return { run, busy, note };
}

export function KeyBox({ writeKey, setKey }: { writeKey: string; setKey: (k: string, remember: boolean) => void }) {
  const [draft, setDraft] = useState("");
  const [remember, setRemember] = useState(false);
  return (
    <div className="wmi-row">
      <input className="wmi-input" type="password" autoComplete="off" value={draft} onChange={(e) => setDraft(e.target.value)}
        placeholder={writeKey ? "a key is entered" : "write key"} aria-label="write key" />
      <label className="wmi-row wmi-muted"><input type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} />
        keep for this browser session</label>
      <button className="wmi-btn on" onClick={() => { setKey(draft.trim(), remember); setDraft(""); }} disabled={!draft.trim()}>Use key</button>
      {writeKey && <button className="wmi-btn" onClick={() => setKey("", false)}>Forget key</button>}
      <Badge tone={writeKey ? "on" : "muted"}>{writeKey ? "key entered" : "no key"}</Badge>
    </div>
  );
}

// ------------------------------------------------------------------------------------------------ charts
type Pt = { t: number; v: number };

/** One series over time: 2px line, recessive grid, one axis, a crosshair and a card on hover. `area` shades to zero
 *  (drawdown), `zero` draws the zero line. Values and labels wear text colours; the line carries the series. */
export function LabLine({ pts, fmt, color = "var(--brand)", area = false, zero = false, height = 200, label }: {
  pts: Pt[]; fmt: (v: number) => string; color?: string; area?: boolean; zero?: boolean; height?: number; label: string }) {
  const [h, setH] = useState<number | null>(null);
  const ref = useRef<SVGSVGElement>(null);
  const [box, W] = useWidth(720);
  const H = height, L = 8, R = 78, T = 12, B = 22;
  const g = useMemo(() => {
    if (pts.length < 2) return null;
    const vs = pts.map((p) => p.v);
    let lo = Math.min(...vs), hi = Math.max(...vs);
    if (zero || area) { lo = Math.min(lo, 0); hi = Math.max(hi, 0); }
    if (hi === lo) { hi += 1; lo -= 1; }
    const pad = (hi - lo) * 0.08;
    lo -= area && lo >= 0 ? 0 : pad; hi += area && hi <= 0 ? 0 : pad;
    const t0 = pts[0].t, t1 = pts[pts.length - 1].t || t0 + 1;
    const x = (t: number) => L + ((t - t0) / Math.max(1, t1 - t0)) * (W - L - R);
    const y = (v: number) => T + (1 - (v - lo) / (hi - lo)) * (H - T - B);
    const d = pts.map((p, i) => `${i ? "L" : "M"}${x(p.t).toFixed(1)},${y(p.v).toFixed(1)}`).join("");
    const a = area ? `${d}L${x(t1).toFixed(1)},${y(0).toFixed(1)}L${x(t0).toFixed(1)},${y(0).toFixed(1)}Z` : "";
    const grid = [0, 0.5, 1].map((f) => lo + f * (hi - lo));
    return { x, y, d, a, grid, lo, hi };
  }, [pts, zero, area, H, W]);
  if (!g) return <div ref={box} className="wmi-muted wmi-pad">Not enough points yet: {label} fills in as the paper desk runs.</div>;
  const move = (e: React.MouseEvent) => {
    const r = ref.current?.getBoundingClientRect();
    if (!r) return;
    const tx = ((e.clientX - r.left) / r.width) * W;
    let best = 0, bd = Infinity;
    pts.forEach((p, i) => { const dd = Math.abs(g.x(p.t) - tx); if (dd < bd) { bd = dd; best = i; } });
    setH(best);
  };
  const last = pts[pts.length - 1];
  const hp = h != null ? pts[h] : null;
  return (
    <div className="lab-chart" ref={box}>
      <svg ref={ref} viewBox={`0 0 ${W} ${H}`} width={W} height={H} role="img" aria-label={label}
        onMouseMove={move} onMouseLeave={() => setH(null)}>
        {g.grid.map((v, i) => (
          <g key={i}>
            <line className="lab-grid" x1={L} x2={W - R} y1={g.y(v)} y2={g.y(v)} />
            <text className="lab-ax" x={W - R + 6} y={g.y(v) + 3}>{fmt(v)}</text>
          </g>
        ))}
        {zero && g.lo < 0 && g.hi > 0 && <line className="lab-zero" x1={L} x2={W - R} y1={g.y(0)} y2={g.y(0)} />}
        {area && <path d={g.a} fill={color} opacity={0.14} />}
        <path d={g.d} fill="none" stroke={color} strokeWidth={2} vectorEffect="non-scaling-stroke" strokeLinejoin="round" />
        <circle cx={g.x(last.t)} cy={g.y(last.v)} r={3.5} fill={color} stroke="var(--panel)" strokeWidth={2} />
        {hp && <line className="lab-cross" x1={g.x(hp.t)} x2={g.x(hp.t)} y1={T} y2={H - B} />}
        {hp && <circle cx={g.x(hp.t)} cy={g.y(hp.v)} r={4.5} fill={color} stroke="var(--panel)" strokeWidth={2} />}
      </svg>
      <div className="lab-axis-x"><span>{t2(pts[0].t)}</span><span>{t2(last.t)}</span></div>
      {hp && (
        <div className="lab-tip" style={{ left: `${Math.min(82, Math.max(2, (g.x(hp.t) / W) * 100))}%` }}>
          <div className="lab-tip-k">{t2(hp.t)} IST</div><div className="lab-tip-v">{fmt(hp.v)}</div>
        </div>
      )}
    </div>
  );
}

/** Daily bars around zero (gain up, loss down; colour + sign + the card, never colour alone). Hover a bar for its day. */
export function DayBars({ days, value, fmt, label, extra }: { days: Any[]; value: (d: Any) => number; fmt: (v: number) => string;
  label: string; extra?: (d: Any) => string }) {
  const [h, setH] = useState<number | null>(null);
  const [box, W] = useWidth(720);
  if (!days.length) return <div ref={box} className="wmi-muted wmi-pad">No closed trade yet: {label} starts with the first closed paper trade.</div>;
  const H = 190, T = 12, B = 22, L = 8, R = 78;
  const vs = days.map(value);
  const top = Math.max(1e-9, ...vs.map((v) => Math.abs(v)));
  const lo = Math.min(0, ...vs), hi = Math.max(0, ...vs);
  const span = Math.max(hi - lo, top * 0.1);
  const y = (v: number) => T + (1 - (v - lo) / span) * (H - T - B);
  const slot = (W - L - R) / days.length;
  const bw = Math.max(2, Math.min(28, slot - 2));
  const r = Math.min(4, bw / 2);
  const bar = (i: number, v: number) => {
    const x = L + i * slot + (slot - bw) / 2, y0 = y(0), y1 = y(v);
    const hgt = Math.max(1, Math.abs(y1 - y0));
    if (v >= 0) {   // rounded at the data end, square at the baseline
      const t = y0 - hgt, rr2 = Math.min(r, hgt);
      return `M${x},${y0}V${t + rr2}Q${x},${t} ${x + rr2},${t}H${x + bw - rr2}Q${x + bw},${t} ${x + bw},${t + rr2}V${y0}Z`;
    }
    const b = y0 + hgt, rr2 = Math.min(r, hgt);
    return `M${x},${y0}V${b - rr2}Q${x},${b} ${x + rr2},${b}H${x + bw - rr2}Q${x + bw},${b} ${x + bw},${b - rr2}V${y0}Z`;
  };
  const hd = h != null ? days[h] : null;
  return (
    <div className="lab-chart" ref={box}>
      <svg viewBox={`0 0 ${W} ${H}`} width={W} height={H} role="img" aria-label={label} onMouseLeave={() => setH(null)}>
        {[0, lo, hi].filter((v, i, a) => a.indexOf(v) === i && (v === 0 || Math.abs(y(v) - y(0)) >= 14)).map((v) => (
          <g key={v}>
            <line className={v === 0 ? "lab-zero" : "lab-grid"} x1={L} x2={W - R} y1={y(v)} y2={y(v)} />
            <text className="lab-ax" x={W - R + 6} y={y(v) + 3}>{fmt(v)}</text>
          </g>
        ))}
        {days.map((d, i) => (
          <g key={d.day || i} onMouseEnter={() => setH(i)}>
            <rect x={L + i * slot} y={T} width={slot} height={H - T - B} fill="transparent" />
            <path d={bar(i, vs[i])} className={vs[i] >= 0 ? "lab-bar-up" : "lab-bar-dn"} opacity={h == null || h === i ? 1 : 0.55} />
          </g>
        ))}
      </svg>
      <div className="lab-axis-x"><span>{days[0].day ? dayLabel(days[0].day) : ""}</span><span>{days[days.length - 1].day ? dayLabel(days[days.length - 1].day) : ""}</span></div>
      {hd && (
        <div className="lab-tip" style={{ left: `${Math.min(82, Math.max(2, ((L + (h! + 0.5) * slot) / W) * 100))}%` }}>
          <div className="lab-tip-k">{hd.day ? dayLabel(hd.day) : ""}</div>
          <div className="lab-tip-v">{fmt(vs[h!])}</div>
          {extra && <div className="lab-tip-k">{extra(hd)}</div>}
        </div>
      )}
    </div>
  );
}

/** A breakdown (by side, regime, timeframe, category, exit reason) as a table: trades, win rate, net, PF, average R. */
export function Breakdown({ rows, label, first = "Group", fmtKey }: { rows?: Any[]; label: string; first?: string;
  fmtKey?: (k: string) => string }) {
  if (!rows || !rows.length) return <p className="wmi-muted wmi-pad">No closed trade yet for {label}.</p>;
  const top = Math.max(1, ...rows.map((r) => Math.abs(r.net_inr || 0)));
  return (
    <div className="wmi-scroll">
      <table className="wmi-table">
        <thead><tr><th className="l">{first}</th><th>Trades</th><th>Win rate</th><th>Net P&amp;L</th><th className="l">Net (bar)</th>
          <th>Charges</th><th>PF</th><th>Avg R</th></tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={String(r.key)}>
              <td className="l">{fmtKey ? fmtKey(String(r.key)) : words(String(r.key))}</td>
              <td>{n0(r.trades)}</td><td>{pc(r.win_rate, 1).replace("+", "")}</td>
              <td className={tone(r.net_inr)}>{rs(r.net_inr)}</td>
              <td className="l"><span className="lab-hbar"><i className={(r.net_inr || 0) >= 0 ? "up" : "dn"}
                style={{ width: `${(Math.abs(r.net_inr || 0) / top) * 100}%` }} /></span></td>
              <td>{rs(r.charges_inr, false)}</td><td>{pf(r.pf)}</td><td className={tone(r.avg_r)}>{rr(r.avg_r)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

// ------------------------------------------------------------------------------------------------ styles
export function LabStyles() {
  return (
    <style jsx global>{`
      .lab { display: flex; flex-direction: column; gap: 14px; min-width: 0; }
      .lab-head { display: flex; flex-wrap: wrap; gap: 8px 14px; align-items: center; padding: 10px 14px; border-radius: 14px;
        background: var(--panel); border: 1px solid var(--panel-border); }
      .lab-head b { font-size: 13px; }
      .lab-head .sep { color: var(--text-faint); }
      .lab-subs { display: flex; flex-wrap: wrap; gap: 4px; padding: 4px; border-radius: 12px; background: var(--canvas-soft);
        border: 1px solid var(--panel-border); }
      .lab-sub { font: inherit; font-size: 12px; font-weight: 700; padding: 6px 10px; border-radius: 8px; cursor: pointer; border: 0;
        background: transparent; color: var(--text-muted); }
      .lab-sub:hover { color: var(--brand); }
      .lab-sub.on { background: var(--panel); color: var(--brand); box-shadow: var(--shadow-sm); }
      .lab-pos { color: var(--gain) !important; }
      .lab-neg { color: var(--loss) !important; }
      .lab-ok { padding: 10px 14px; border-radius: 10px; background: var(--brand-dim); color: var(--brand); font-size: 13px; }
      .lab-side { display: inline-block; font-size: 11px; font-weight: 800; padding: 1px 8px; border-radius: 6px; }
      .lab-side.long { background: var(--gain-dim, var(--brand-dim)); color: var(--gain); }
      .lab-side.short { background: var(--loss-dim); color: var(--loss); }
      .lab-act { display: inline-flex; flex-direction: column; align-items: flex-end; gap: 2px; max-width: 260px; white-space: normal; }
      .lab-act .wmi-muted { font-size: 11px; text-align: right; }
      .lab-chart { position: relative; padding: 8px 12px 4px; }
      .lab-chart svg { display: block; overflow: visible; max-width: 100%; }
      .lab-grid-wide { display: grid; grid-template-columns: repeat(auto-fit, minmax(460px, 1fr)); gap: 14px; }
      @media (max-width: 560px) { .lab-grid-wide { grid-template-columns: 1fr; } }
      .lab-grid { stroke: var(--panel-border); stroke-width: 1; vector-effect: non-scaling-stroke; }
      .lab-zero { stroke: var(--text-faint); stroke-width: 1; vector-effect: non-scaling-stroke; }
      .lab-cross { stroke: var(--text-faint); stroke-width: 1; stroke-dasharray: 3 3; vector-effect: non-scaling-stroke; }
      .lab-ax { font-size: 10px; fill: var(--text-faint); font-family: var(--font-data); }
      .lab-bar-up { fill: var(--gain); }
      .lab-bar-dn { fill: var(--loss); }
      .lab-axis-x { display: flex; justify-content: space-between; font-size: 10.5px; color: var(--text-faint); font-family: var(--font-data);
        padding: 0 78px 0 0; }
      .lab-tip { position: absolute; top: 6px; transform: translateX(-50%); pointer-events: none; padding: 6px 9px; border-radius: 8px;
        background: var(--panel); border: 1px solid var(--panel-border); box-shadow: var(--shadow-md); white-space: nowrap; z-index: 3; }
      .lab-tip-k { font-size: 11px; color: var(--text-muted); }
      .lab-tip-v { font-family: var(--font-data); font-size: 13px; font-weight: 700; color: var(--text); }
      .lab-hbar { display: inline-block; width: 120px; height: 8px; border-radius: 4px; background: var(--canvas-soft); overflow: hidden; vertical-align: middle; }
      .lab-hbar i { display: block; height: 100%; border-radius: 4px; }
      .lab-hbar i.up { background: var(--gain); }
      .lab-hbar i.dn { background: var(--loss); }
      .lab-sticky th:first-child, .lab-sticky td:first-child, .lab-sticky th:nth-child(2), .lab-sticky td:nth-child(2) { position: sticky; z-index: 1; }
      .lab-sticky th:first-child, .lab-sticky td:first-child { left: 0; width: 48px; min-width: 48px; max-width: 48px;
        box-sizing: border-box; padding-left: 8px; padding-right: 8px; }
      .lab-sticky th:nth-child(2), .lab-sticky td:nth-child(2) { left: 48px; }
      /* with the tick boxes of "See strategies together" in the first column, it is wider by their strip */
      .lab-sticky[data-lbp] th:first-child, .lab-sticky[data-lbp] td:first-child { width: 76px; min-width: 76px; max-width: 76px; }
      .lab-sticky[data-lbp] th:nth-child(2), .lab-sticky[data-lbp] td:nth-child(2) { left: 76px; }
      .lab-name { display: flex; flex-direction: column; gap: 1px; min-width: 190px; text-align: left; white-space: normal; }
      .lab-name small { color: var(--text-faint); font-family: var(--font-data); font-size: 10.5px; }
      .lab-matrix td { padding: 4px 6px; font-size: 11px; }
      .lab-cell-up { background: color-mix(in srgb, var(--gain) 18%, var(--panel)) !important; }
      .lab-cell-dn { background: color-mix(in srgb, var(--loss) 18%, var(--panel)) !important; }
      .lab-rules { display: grid; grid-template-columns: minmax(120px, 160px) 1fr; gap: 6px 14px; font-size: 13px; line-height: 1.55; }
      .lab-rules dt { font-weight: 800; color: var(--text); }
      .lab-rules dd { margin: 0; color: var(--text-secondary); }
      .lab-meter { height: 8px; border-radius: 4px; background: var(--canvas-soft); overflow: hidden; margin-top: 4px; }
      .lab-meter i { display: block; height: 100%; border-radius: 4px; background: var(--brand); }
      .lab-meter i.warn { background: var(--warn); }
      .lab-meter i.loss { background: var(--loss); }
      .lab-set { display: grid; grid-template-columns: repeat(auto-fill, minmax(250px, 1fr)); gap: 10px; }
      .lab-set label { display: flex; flex-direction: column; gap: 4px; padding: 10px 12px; border: 1px solid var(--panel-border); border-radius: 10px; }
      .lab-set label > span { font-size: 12px; font-weight: 700; color: var(--text); }
      .lab-set label > small { font-size: 11px; color: var(--text-faint); line-height: 1.4; }
      .lab-set input { font: inherit; font-size: 13px; padding: 6px 9px; border-radius: 8px; border: 1px solid var(--panel-border);
        background: var(--panel); color: var(--text); }
      .lab-paper { font-size: 11px; font-weight: 800; letter-spacing: 0.06em; padding: 2px 9px; border-radius: 999px;
        background: var(--warn-dim); color: var(--warn); border: 1px solid var(--warn-border); }
      @media (max-width: 640px) { .lab-rules { grid-template-columns: 1fr; } .lab-axis-x { padding-right: 0; } }
    `}</style>
  );
}
