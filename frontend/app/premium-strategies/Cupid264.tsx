"use client";

// Backtested Results of the Cupid tab (27 Dec 2026, the owner: "show these in the cupid tab"): the 264 Equity intraday and Equity daily paper strategies, each run on the Cupid share alone
// for two years. The board has what every board here has (filters, tick boxes, day boxes, calendars, curves, View all details). Its days are the change of the whole account, shares still
// held included, because the best of these strategies bought once and kept the share. The file is static (cupid264Data.ts); nothing here is live.
import { memo, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import GlassPanel from "../../components/GlassPanel";
import { ScrollBox } from "../../components/TopScrollbar";
import LongBody from "../../components/leaderboard/LongBody";
import { RowPickMark } from "../../components/leaderboard/RowPick";
import { whenDrawn } from "../../components/leaderboard/lbRows";
import { BACKTEST, setRowDays, type RowPick } from "../../components/leaderboard/lbRegistry";
import { useWidth } from "./CupidShare";
import { factsOfTrades, type FactorCol, type Facts } from "./factorMath";
import { FactorTds, FactorThs } from "./factors";
import { START, clockAt, endedBy, loadCx, tickTrades, type CxFile, type CxRow, type Kind } from "./cupid264Data";
import { DayLegend, DayMonthCell, DayStrip, WinLossBar, dayCounts, monthCellKey } from "./dailyStrip";
import { heldText } from "./DayByDay";
import { EquitySpark } from "./EquitySpark";
import { MONTHS, inr, rupees, tone } from "./format";
import { useRowSeen } from "./rowSeen";

const IN = (x: number, d = 0) => x.toLocaleString("en-IN", { minimumFractionDigits: d, maximumFractionDigits: d });
/** "+2,215.9%". */
const pc = (x: number, d = 1) => { const r = +x.toFixed(d); return `${r > 0 ? "+" : r < 0 ? "−" : ""}${IN(Math.abs(r), d)}%`; };
/** An amount for a calendar's small boxes: "+₹12.3K", "−₹4.5L", "+₹1.2Cr". */
const brief = (n: number) => {
  const a = Math.abs(n), [d, u] = a >= 9_950_000 ? [1e7, "Cr"] : a >= 99_500 ? [1e5, "L"] : a >= 999.5 ? [1e3, "K"] : [1, ""], v = a / (d as number);
  return `${n > 0 ? "+" : n < 0 ? "−" : ""}₹${u && v < 99.95 ? v.toFixed(1) : Math.round(v)}${u}`;
};
const long = (iso: string) => `${+iso.slice(8, 10)} ${MONTHS[+iso.slice(5, 7) - 1]} ${iso.slice(0, 4)}`;
const when = (m: number, clock: boolean) => { const s = clockAt(m); return `${long(s)}${clock ? `, ${s.slice(11, 16)}` : ""}`; };
const mid = (xs: number[]) => { const s = [...xs].sort((a, b) => a - b), k = s.length >> 1; return s.length % 2 ? s[k] : (s[k - 1] + s[k]) / 2; };
const ofStart = (rs: number) => (100 * rs) / START;

const KINDS: { k: Kind; name: string; sub: string }[] = [
  { k: "D", name: "Equity daily", sub: "holds for days or months" },
  { k: "N", name: "Equity intraday, keeps shares overnight", sub: "in the intraday list, but it does not sell the same day" },
  { k: "S", name: "Equity intraday, closes the same day", sub: "buys and short sales, nothing kept overnight" },
];
const TYPE = Object.fromEntries(KINDS.map((x) => [x.k, x.name])) as Record<Kind, string>;

function saveCsv(name: string, rows: (string | number | null)[][]) {
  const q = (v: string | number | null) => { const s = v == null ? "" : String(v); return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s; };
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([`\uFEFF${rows.map((r) => r.map(q).join(",")).join("\r\n")}\r\n`], { type: "text/csv;charset=utf-8" }));
  a.download = name;
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 10000);
}

// ── lines over the two years ─────────────────────────────────────────────────────────────────────────────────────────────
const STEPS = [1e5, 2e5, 5e5, 1e6, 2e6, 5e6, 1e7, 2e7];
const words = (v: number) => (v >= 1e7 ? `₹${IN(v / 1e7)} crore` : `₹${IN(v / 1e5)} lakh`);
type Serie = { name: string; v: number[]; cls: string };

/** `log`: each step up is a multiple (10 lakh to 20 lakh is as far as 20 to 40), so a small and a very big account can both be read. */
function Lines({ series, dates, log, label }: { series: Serie[]; dates: string[]; log?: boolean; label: string }) {
  const [box, w] = useWidth<HTMLDivElement>();
  const [at, setAt] = useState<number | null>(null);
  const n = dates.length, small = w > 0 && w < 560, H = small ? 260 : 310, m = { l: small ? 62 : 70, r: small ? 92 : 112, t: 12, b: 28 };
  const g = useMemo(() => {
    const all = series.flatMap((s) => s.v), low = Math.min(START, ...all), high = Math.max(START, ...all), f = log ? Math.log : (v: number) => v;
    const lo = log ? Math.log(low * 0.93) : 0, hi = log ? Math.log(high * 1.1) : high * 1.06;
    const X = (i: number) => m.l + (i * (w - m.l - m.r)) / (n - 1), Y = (v: number) => m.t + ((hi - f(v)) * (H - m.t - m.b)) / (hi - lo);
    const grid: number[] = [];
    // the start first, then the others that keep clear of those already there
    for (const v of (log ? [START, ...STEPS] : [0, 2e6, 4e6, 6e6, 8e6])) if ((!log || (v >= low * 0.93 && v <= high * 1.1)) && grid.every((k) => Math.abs(Y(k) - Y(v)) >= 22)) grid.push(v);
    const ends = series.map((s) => ({ ...s, end: s.v[n - 1], y: Y(s.v[n - 1]) })).sort((a, b) => a.y - b.y);
    for (let j = 1; j < ends.length; j += 1) { const d = 32 - (ends[j].y - ends[j - 1].y); if (d > 0) { ends[j - 1].y -= d / 2; ends[j].y += d / 2; } }
    const over = ends.length ? ends[ends.length - 1].y + 16 - (H - m.b) : 0;
    if (over > 0) ends.forEach((e) => { e.y -= over; });
    const months = dates.map((d, i) => ({ i, ym: d.slice(0, 7) })).filter((x, j, a) => j > 0 && a[j - 1].ym !== x.ym && (small ? ["01", "07"] : ["01", "04", "07", "10"]).includes(x.ym.slice(5)));
    return { X, Y, grid, ends, months, path: series.map((s) => s.v.map((v, i) => `${i ? "L" : "M"}${X(i).toFixed(1)} ${Y(v).toFixed(1)}`).join("")) };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [series, dates, log, w, H]);
  const near = (e: PointerEvent<SVGSVGElement>) => setAt(Math.max(0, Math.min(n - 1, Math.round(((e.clientX - e.currentTarget.getBoundingClientRect().left - m.l) * (n - 1)) / (w - m.l - m.r)))));
  const keys = (e: KeyboardEvent<SVGSVGElement>) => {
    const step = e.key === "ArrowLeft" ? -5 : e.key === "ArrowRight" ? 5 : 0;
    if (step) { e.preventDefault(); setAt((i) => Math.max(0, Math.min(n - 1, (i ?? n - 1) + step))); } else if (e.key === "Escape" && at != null) { e.stopPropagation(); setAt(null); }
  };
  return (
    <div>
      <div className="cx-key" aria-hidden="true">{series.map((s) => <span key={s.name}><i className={`cx-sw ${s.cls}`} />{s.name}</span>)}</div>
      <div ref={box} className="cx-plot" style={{ height: H }}>
        {w > 0 && (
          <svg width={w} height={H} role="img" tabIndex={0} aria-label={`${label} Use the arrow keys to read a day.`} onPointerMove={near} onPointerDown={near} onPointerLeave={() => setAt(null)} onKeyDown={keys}
            onBlur={() => setAt(null)}>
            {g.grid.map((v) => (
              <g key={v}><line className={v === START ? "cx-start" : "cx-grid"} x1={m.l} x2={w - m.r} y1={g.Y(v)} y2={g.Y(v)} /><text className="cx-tick" x={m.l - 8} y={g.Y(v) + 4} textAnchor="end">{v ? words(v) : "₹0"}</text></g>
            ))}
            {g.months.map((x) => (
              <g key={x.ym}><line className="cx-axis" x1={g.X(x.i)} x2={g.X(x.i)} y1={H - m.b} y2={H - m.b + 5} />
                <text className="cx-tick" x={g.X(x.i)} y={H - 8} textAnchor="middle">{`${MONTHS[+x.ym.slice(5) - 1]}${x.ym.endsWith("-01") ? ` ${x.ym.slice(0, 4)}` : ""}`}</text></g>
            ))}
            <line className="cx-axis" x1={m.l} x2={w - m.r} y1={H - m.b} y2={H - m.b} />
            {g.path.map((d, i) => <path key={series[i].name} className={`cx-line ${series[i].cls}`} d={d} />)}
            {g.ends.map((e) => (
              <g key={e.name}><rect className={`cx-dot ${e.cls}`} x={w - m.r + 6} y={e.y - 10} width={3} height={25} rx={1.5} />
                <text className="cx-end" x={w - m.r + 14} y={e.y + 1}>{e.name}</text><text className="cx-val" x={w - m.r + 14} y={e.y + 14}>{rupees(e.end)}</text></g>
            ))}
            {at != null && (
              <g pointerEvents="none"><line className="cx-cross" x1={g.X(at)} x2={g.X(at)} y1={m.t} y2={H - m.b} />
                {series.map((s) => <circle key={s.name} className={`cx-spot ${s.cls}`} cx={g.X(at)} cy={g.Y(s.v[at])} r={4.5} />)}</g>
            )}
          </svg>
        )}
        {at != null && (
          <div className="cx-tip" style={g.X(at) > w * 0.5 ? { right: w - g.X(at) + 12 } : { left: g.X(at) + 12 }}>
            <b>{long(dates[at])}</b>
            {series.map((s) => <p key={s.name}><span>{s.name}</span><b>{`${rupees(s.v[at])} (${pc(ofStart(s.v[at] - START))})`}</b></p>)}
          </div>
        )}
      </div>
    </div>
  );
}

// ── one strategy ─────────────────────────────────────────────────────────────────────────────────────────────────────────
function Details({ r, f, onClose }: { r: CxRow; f: CxFile; onClose: () => void }) {
  const box = useRef<HTMLDivElement>(null);
  const [all, setAll] = useState(false);
  useEffect(() => {
    const from = document.activeElement as HTMLElement | null, k = (e: globalThis.KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", k);
    box.current?.focus();
    return () => { window.removeEventListener("keydown", k); from?.focus?.({ preventScroll: true }); };
  }, [onClose]);
  const series = useMemo<Serie[]>(() => [{ name: r.id, v: r.account, cls: "a" }, { name: "Just holding", v: f.hold, cls: "b" }], [r, f]);
  const months = useMemo(() => {
    const out: { ym: string; from: number; to: number; cFrom: number; cTo: number }[] = [];
    if (r.trades) f.dates.forEach((d, i) => {
      const ym = d.slice(0, 7);
      if (out[out.length - 1]?.ym !== ym) out.push({ ym, from: i ? r.account[i - 1] : START, to: 0, cFrom: i ? f.hold[i - 1] : START, cTo: 0 });
      out[out.length - 1].to = r.account[i]; out[out.length - 1].cTo = f.hold[i];
    });
    return out;
  }, [r, f]);
  const trades = useMemo(() => [...r.list].reverse(), [r]);      // newest first, as in every trade history of the app
  const shown = all || trades.length <= 400 ? trades : trades.slice(0, 200);
  const tile = (name: string, v: string, cls = "", sub = "") => <div className="pd-tile" key={name}><span className="ps-stat-label">{name}</span><span className={`pd-tile-val ${cls}`}>{v}</span>{sub && <span className="pd-tile-sub">{sub}</span>}</div>;
  const csv = () => saveCsv(`${r.id}_cupid_backtest_trades.csv`, [["In (IST)", "Out (IST)", "Side", "Price in (Rs, adjusted)", "Price out (Rs, adjusted)", "Net result (%)", "Net P&L (Rs)", "Ended by"],
    ...r.list.map((t) => [when(t.inM, r.clock), when(t.outM, r.clock), t.side > 0 ? "Buy" : "Short sale", t.entry, t.exit, t.net, t.pnl, endedBy(t)])]);
  return (
    <div className="cx-back" onClick={onClose} role="presentation" data-lbf-off="">
      <div className="cx-box" ref={box} tabIndex={-1} role="dialog" aria-modal="true" aria-label={`${r.id} on Cupid, two-year backtest`} onClick={(e) => e.stopPropagation()}>
        <div className="cx-head">
          <div><div className="cx-title">{`${r.id} on Cupid`}</div><div className="pd-sub cx-who">{`Backtest, ${long(f.dates[0])} to ${long(f.dates[f.dates.length - 1])} · ${TYPE[r.kind]}${r.channel ? ` · ${r.channel}` : ""}`}</div></div>
          <span className="cx-acts">{r.trades > 0 && <button type="button" className="ps-chip" onClick={csv}>Download trades (CSV)</button>}<button type="button" className="ps-chip" onClick={onClose}>Close</button></span>
        </div>
        <p className="cx-rule"><b>The rule: </b>{`${r.name}.`}</p>
        {r.notes.length > 0 && <ul className="ps-list cx-notes">{r.notes.map((k) => <li key={k}>{k}</li>)}</ul>}
        {r.trades > 0 && (<>
          <div className="pd-tiles cx-tiles">
            {tile("P&L, after costs", inr(r.pnl), tone(r.pnl), `₹10,00,000 became ${rupees(r.end)}`)}
            {tile("Total return", pc(r.ret), tone(r.ret), `just holding: ${pc(ofStart(f.hold[f.hold.length - 1] - START))}`)}
            {tile("Year 1", pc(r.y1), tone(r.y1), `to 24 Dec 2025; holding ${pc(f.holdY1)}`)}
            {tile("Year 2", pc(r.y2), tone(r.y2), `to 24 Dec 2026; holding ${pc(f.holdY2)}`)}
            {tile("Worst fall", pc(r.fall), tone(r.fall), "from an earlier high of the account")}
            {tile("Trades", IN(r.trades), "", `${Math.round((100 * r.wins) / r.trades)}% won${r.shorts ? `, ${IN(r.shorts)} short sales` : ""}${r.nights ? `, ${IN(r.nights)} kept overnight` : ""}`)}
            {r.twice != null && tile("With double costs", inr(r.twice - START), tone(r.twice - START), pc(ofStart(r.twice - START)))}
          </div>
          <h4 className="cx-h">Its account against just holding the share</h4>
          <Lines series={series} dates={f.dates} log label={`The account of ${r.id} went from ₹10,00,000 to ${rupees(r.end)}. Just holding the share made ${rupees(f.hold[f.hold.length - 1])}.`} />
          <p className="ps-foot">The value at the end of each day, with shares still held at that day&apos;s closing price. Each step up the chart is a multiple, not a fixed amount.</p>
          <h4 className="cx-h">Month by month</h4>
          <div className="cx-months">
            {months.map((x) => { const a = 100 * (x.to / x.from - 1), c = 100 * (x.cTo / x.cFrom - 1); return (
              <div key={x.ym} className="cx-month"><span>{`${MONTHS[+x.ym.slice(5) - 1]} ${x.ym.slice(0, 4)}`}</span><b className={tone(+a.toFixed(1))}>{pc(a)}</b><span>{inr(x.to - x.from)}</span><span className="cx-share">{`share ${pc(c)}`}</span></div>); })}
          </div>
          <h4 className="cx-h">{`Trades (${IN(r.trades)}), newest first`}</h4>
          <div className="ps-scroll cx-trades">
            <table className="ps-table">
              <thead><tr><th>In (IST)</th><th>Out (IST)</th><th>Side</th><th>Price in</th><th>Price out</th><th>Held</th><th>Net result</th><th>Net P&amp;L</th><th>Ended by</th></tr></thead>
              <tbody>
                {shown.map((t, i) => (
                  <tr key={i}>
                    <td data-sort={t.inM}>{when(t.inM, r.clock)}</td><td data-sort={t.outM}>{t.why === "still held" ? "still held" : when(t.outM, r.clock)}</td><td>{t.side > 0 ? "Buy" : "Short sale"}</td>
                    <td>{`₹${IN(t.entry, 2)}`}</td><td>{`₹${IN(t.exit, 2)}`}</td><td data-sort={t.outM - t.inM}>{r.clock && t.outM === t.inM ? "within 5 min" : heldText(60 * (t.outM - t.inM))}</td>
                    <td className={tone(t.net)}>{pc(t.net, 2)}</td><td className={tone(t.pnl)}>{inr(t.pnl)}</td><td>{endedBy(t)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {shown.length < trades.length && <button type="button" className="ps-chip cx-more" onClick={() => setAll(true)}>{`Show all ${IN(trades.length)} trades`}</button>}
          <p className="ps-foot">
            {`Prices are adjusted for the bonus shares: before 9 March 2026 the price on the screen was five times higher.${/^(SIT|HG|CUP|VWAP)-/.test(r.id) ? "" : ` They include the desk's price slip of ${r.kind === "D" ? "0.03" : "0.02"}%, which is part of the costs.`}${r.id.startsWith("SIT-") ? "" : " The whole account went into each trade, so the size of a trade follows the money in the account."}${trades.some((t) => t.half) ? " Half closed earlier: the price out is that of the last half, the result counts both." : ""}`}
          </p>
        </>)}
      </div>
    </div>
  );
}

// ── the board ────────────────────────────────────────────────────────────────────────────────────────────────────────────
const NO = <span className="dst-count">—</span>;
const HAS: FactorCol[] = ["dd"];      // Worst fall is its own column
const Row = memo(function Row({ r, onOpen }: { r: CxRow; onOpen: (id: string) => void }) {
  const cell = useRef<HTMLTableCellElement>(null);
  const [ref, seen] = useRowSeen<HTMLSpanElement>();
  useLayoutEffect(() => { setRowDays(cell.current, { days: r.days, capital: START }); }, [r]);
  const n = r.trades, label = `${r.id} ${r.name}`, c = dayCounts(r.days);
  const pick = useMemo<RowPick | null>(() => (r.trades ? { board: "cupid-264", id: r.id, name: r.name, market: "Cupid", capital: START, words: BACKTEST, days: r.days, net: r.pnl, trades: r.trades,
    load: () => Promise.resolve(tickTrades(r)) } : null), [r]);
  const f = useMemo((): Facts => ({ ...factsOfTrades(tickTrades(r), START, true), net: r.pnl, days: r.days, ddPct: r.fall == null ? null : Math.abs(r.fall) }), [r]);
  const num = (x: number, text: string, big = "") => (n ? <td className={`${big} ${tone(+x.toFixed(1))}`} data-sort={x}>{text}</td> : <td data-sort="">—</td>);
  return (
    <tr className="pd-row sg-still" data-cx={r.id}>
      <td data-sort={r.rank ?? ""}><b>{r.rank ?? "—"}</b><RowPickMark pick={pick} /></td>
      <td className="cx-strat" data-sort={r.id}>
        <div className="cx-name" title={r.name}><span className="pd-id">{r.id}</span> {r.name}</div>
        <div className="pd-sub">{[r.channel, r.seen ? "seen before" : ""].filter(Boolean).join(" · ")}</div>
        {n ? <div className="cx-phone"><b className={tone(r.pnl)}>{inr(r.pnl)}</b> <span className={tone(r.pnl)}>{`(${pc(r.ret)})`}</span></div> : <div className="pd-sub cx-none">{r.notes[0]}</div>}
        <button type="button" className="ps-chip cx-open" title="Its rule, its account against just holding the share, its months and every trade" onClick={(e) => { e.stopPropagation(); onOpen(r.id); }}>View all details</button>
      </td>
      <td className="pd-mkts">{TYPE[r.kind]}</td>
      {num(r.pnl, inr(r.pnl), "ps-strong")}{num(r.ret, pc(r.ret), "ps-strong")}{num(r.y1, pc(r.y1))}{num(r.y2, pc(r.y2))}{num(r.fall, pc(r.fall))}
      <td>{IN(n)}</td>
      <td data-sort={n ? (100 * r.wins) / n : ""}>{n ? `${((100 * r.wins) / n).toFixed(1)}%` : "—"}</td>
      <td className="cx-left" data-sort={n ? r.pnl : ""}>{n ? <EquitySpark id={r.id} label={label} days={r.days} capital={START} money={inr} /> : NO}</td>
      <td ref={cell} className="dst-td" data-lb-days="ready" data-lb-id={r.id} data-lb-name={label} data-lb-cap={String(START)} data-lb-mkt="Cupid">
        <span ref={ref}>{!n ? NO : seen ? <DayStrip days={r.days} max={12} near /> : <span className="dst-count">…</span>}</span>
      </td>
      <td className="cx-left cx-cal" data-sort={n ? monthCellKey(r.days) ?? "" : ""}>{n ? <DayMonthCell days={r.days} money={brief} /> : NO}</td>
      <td className="dst-num ps-pos">{n ? c.up : "—"}</td>
      <td className="dst-num ps-neg">{n ? c.down : "—"}</td>
      <td>{n ? <WinLossBar days={r.days} /> : "—"}</td>
      <FactorTds f={f} skip={HAS} />
    </tr>
  );
});

function Types({ f }: { f: CxFile }) {
  const g = KINDS.map((x) => { const xs = f.rows.filter((r) => r.kind === x.k && r.trades); return { ...x, n: xs.length, up: xs.filter((r) => r.pnl > 0).length, mid: mid(xs.map((r) => r.pnl)), best: xs[0], weak: xs[xs.length - 1] }; });
  const one = f.rows.filter((r) => r.kind === "S" && r.trades && !r.seen)[0], hold = f.hold[f.hold.length - 1] - START;
  const cell = (name: string, rs: number, sub?: string) => <td data-l={name}><b className={tone(rs)}>{inr(rs)}</b><div className="pd-sub">{`${pc(ofStart(rs))}${sub ? `, ${sub}` : ""}`}</div></td>;
  return (
    <GlassPanel title="Slow daily rules worked in Cupid, quick same-day trading did not" note="P&L in two years on ₹10,00,000, after costs">
      <div className="ps-scroll">
        <table className="ps-table cx-types">
          <thead><tr><th>Type</th><th>In profit</th><th title="As many strategies ended above it as below it">Middle strategy</th><th>Best</th><th>Weakest</th></tr></thead>
          <tbody>
            <tr className="ps-total"><td>Just holding the share</td><td colSpan={4}><b className={tone(hold)}>{inr(hold)}</b>{` (${pc(ofStart(hold))}), worst fall on the way ${pc(f.holdFall)}`}</td></tr>
            {g.map((x) => <tr key={x.k}><td className="ps-name">{x.name}<div className="pd-sub">{x.sub}</div></td><td data-l="In profit">{`${x.up} of ${x.n}`}</td>{cell("Middle strategy", x.mid)}{cell("Best", x.best.pnl, x.best.id)}{cell("Weakest", x.weak.pnl, x.weak.id)}</tr>)}
          </tbody>
        </table>
      </div>
      <p className="ps-foot">
        {`The top daily strategies are close to plain holding: G78-04, NJ-19, G84-01 and J30-02 bought once, between May and July 2025, and still hold. SIT-10 is one account for 40 versions of many rules; `
          + `the best single rule that closes the same day is ${one.id}: ${inr(one.pnl)} (${pc(one.ret)}).`}
      </p>
    </GlassPanel>
  );
}

const TRADED: [string, number, number][] = [["1 to 20", 1, 20], ["21 to 50", 21, 50], ["51 to 100", 51, 100], ["101 to 200", 101, 200], ["201 to 400", 201, 400], ["over 400", 401, 1e9]];
function Why({ f }: { f: CxFile }) {
  const night = useMemo<Serie[]>(() => [{ name: "Only at night", v: f.night, cls: "a" }, { name: "Market hours", v: f.day, cls: "b" }], [f]);
  const same = f.rows.filter((r) => r.kind === "S" && r.trades), daily = f.rows.filter((r) => r.kind === "D" && r.trades);
  const bars = TRADED.map(([l, a, b]) => { const xs = same.filter((r) => r.trades >= a && r.trades <= b); return { l, n: xs.length, end: START + mid(xs.map((r) => r.pnl)) }; });
  return (
    <GlassPanel title="Why same-day trading stayed behind">
      <div className="cx-two">
        <div>
          <h4 className="cx-h">Most of the rise came overnight</h4>
          <p className="cx-p">₹10,00,000 in Cupid only at night (from the close to the next opening price), or only during market hours, before costs.</p>
          <Lines series={night} dates={f.dates} label={`Before costs, ₹10,00,000 held only at night became ${rupees(f.night[f.night.length - 1])}. Held only during market hours it became ${rupees(f.day[f.day.length - 1])}.`} />
        </div>
        <div>
          <h4 className="cx-h">More trades left less money</h4>
          <p className="cx-p">{`What ₹10,00,000 became for the middle strategy, by its number of trades in two years. Only the ${same.length} that close the same day.`}</p>
          <div className="cx-bars">
            {bars.map((b) => (
              <div key={b.l}><span>{`${b.l} trades`}<i>{`${b.n} strategies`}</i></span><span className="cx-track"><i style={{ width: `${Math.min(100, (100 * b.end) / START)}%` }} /></span>
                <b>{rupees(b.end)} <em className={tone(b.end - START)}>{`(${pc(ofStart(b.end - START))})`}</em></b></div>
            ))}
          </div>
        </div>
      </div>
      <p className="ps-foot">
        {`Costs did a large part of this. Without any costs ${f.cost.free} of ${f.cost.of} intraday strategies would have ended in profit. With normal costs it is ${f.cost.normal}, with double costs ${f.cost.double}. `
          + `(The ten Stocks Intraday accounts are not counted here; they use their own costs.) For Equity daily it is ${daily.filter((r) => r.pnl > 0).length} of ${daily.length} in all three cases.`}
      </p>
    </GlassPanel>
  );
}

function Care({ f }: { f: CxFile }) {
  const top = f.rows.slice(0, 10).filter((r) => r.trades <= 8).length, seen = f.rows.filter((r) => r.seen).length, none = f.rows.filter((r) => !r.trades).length - 1;
  const same = f.rows.filter((r) => r.kind === "S"), sum = (k: "trades" | "shorts") => same.reduce((s, r) => s + r[k], 0);
  return (<>
    <GlassPanel title="Before you trade any of this">
      <ul className="ps-list">
        <li><b>The share was picked after its rise.</b> Cupid went up about 26 times in these two years. On such a share almost every buying rule looks good. Nothing here is proven.</li>
        <li><b>The top results come from very few trades.</b> {`${top} of the ten best strategies made only 1 to 8 trades in two years. They won because they stayed in the share.`}</li>
        <li><b>{`${seen} strategies already knew these years.`}</b> The ten High Grade, the ten Stocks Intraday, the ten J08 versions and the five Cupid ones were chosen on the same prices. They are marked &quot;seen before&quot;.</li>
        <li><b>A broker may block same-day orders.</b> {`Since January 2026 Cupid is on NSE's extra surveillance list (ASM). Zerodha, for example, takes no intraday (MIS) orders in such shares. Almost half of the same-day trades here (${IN(sum("shorts"))} of ${IN(sum("trades"))}) are short sales.`}</li>
        <li><b>The first months are too good to be true.</b> In early 2025 only ₹2 to 6 crore of Cupid changed hands on a normal day. An order of ₹10 lakh would have moved the price, and the test does not count that.</li>
      </ul>
    </GlassPanel>
    <GlassPanel title="How the test was done">
      <ul className="ps-list">
        <li><b>Time.</b> {`${long(f.dates[0])} to ${long(f.dates[f.dates.length - 1])}, ${f.dates.length} trading days. Year 1 ends on 24 December 2025.`}</li>
        <li><b>Prices.</b> Angel One 5-minute candles for the intraday list, NSE&apos;s official daily prices for the daily list. Cupid shares only, no futures or options. Prices before 9 March 2026 are adjusted for the bonus shares.</li>
        <li><b>Rules.</b> The same code that runs on the paper desk, unchanged. Rules that compare shares still saw the desk&apos;s 200 most traded shares, with Cupid added, and traded it only when it was their pick.</li>
        <li><b>Money.</b> The whole account goes into each trade, one trade at a time, and profits stay in. No borrowed money; on the paper desk intraday strategies may use 5 times their money.</li>
        <li><b>Costs.</b> 0.15% for a same-day trade and 0.35% for one kept overnight, charges and price slip together. The ten Stocks Intraday accounts use their own cost and order size rules.</li>
        <li><b>Locked prices.</b> A buy or a short sale in a 5-minute candle without any movement was not filled.</li>
        <li><b>Let in.</b> {`${f.letIn} strategies are made for NIFTY 50 shares or a fixed short list. Cupid was allowed in only for this test.`}</li>
        <li><b>No result.</b> {`${none} strategies never traded Cupid. TOP20-01 is left out: it holds 20 shares from a monthly list, so it cannot run on one share.`}</li>
      </ul>
    </GlassPanel>
  </>);
}

export default function Cupid264() {
  const [f, setF] = useState<CxFile | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [kind, setKind] = useState<"all" | Kind>("all");
  const [openId, setOpenId] = useState<string | null>(null);
  const table = useRef<HTMLTableElement>(null);
  useEffect(() => {
    let live = true;
    loadCx().then((x) => { if (live) setF(x); }).catch((e) => { if (live) setErr(e instanceof Error ? e.message : "Could not read the backtest file."); });
    return () => { live = false; };
  }, []);
  const rows = useMemo(() => (f?.rows ?? []).filter((r) => kind === "all" || r.kind === kind), [f, kind]);
  const open = useCallback((id: string) => setOpenId(id), []);
  const close = useCallback(() => setOpenId(null), []);

  if (err) return <GlassPanel title="Backtested Results"><p className="ps-foot ps-neg">{err}</p></GlassPanel>;
  if (!f) return <GlassPanel title="Backtested Results"><p className="ps-foot">Loading the backtested results…</p></GlassPanel>;
  const hold = f.hold[f.hold.length - 1] - START, best = (k: Kind) => f.rows.filter((r) => r.kind === k)[0], beat = f.rows.filter((r) => r.trades && r.pnl > hold).length;
  const opened = openId ? f.rows.find((r) => r.id === openId) : undefined;
  const tile = (name: string, rs: number, sub: string) => <div className="pd-tile"><span className="ps-stat-label">{name}</span><span className={`pd-tile-val ${tone(rs)}`}>{inr(rs)}</span><span className="pd-tile-sub">{sub}</span></div>;
  const [d, night, day] = [best("D"), best("N"), best("S")];

  /** The rows as the table shows them now: its filters and its order. */
  const download = () => {
    const by = new Map(f.rows.map((r) => [r.id, r]));
    const ids = Array.from(table.current?.tBodies[0]?.rows ?? []).filter((tr) => !tr.hasAttribute("data-lbf-hide")).map((tr) => tr.dataset.cx ?? "");
    const list = ids.map((id) => by.get(id)).filter((r): r is CxRow => !!r);
    saveCsv(`cupid_backtest_${list.length}_strategies.csv`, [["Rank", "Strategy", "Rule", "Source", "Type", "P&L (Rs)", "Total return (%)", "Year 1 (%)", "Year 2 (%)", "Worst fall (%)", "Trades", "Win rate (% of trades)", "Short sales",
      "Kept overnight", "P&L with double costs (Rs)", "Seen before", "Notes"], ...list.map((r) => { const v = (x: number, p = 1) => (r.trades ? +x.toFixed(p) : null); return [r.rank, r.id, r.name, r.channel, TYPE[r.kind], v(r.pnl, 0),
      v(r.ret), v(r.y1), v(r.y2), v(r.fall), r.trades, v((100 * r.wins) / (r.trades || 1)), r.shorts, r.nights, r.twice == null ? null : r.twice - START, r.seen ? "yes" : "no", r.notes.join(" ")]; })]);
  };

  return (
    <div className="sg-seg cx">
      <div className="ps-banner" role="note">
        <span className="ps-pill ps-pill-warn">Backtest</span>
        <span>
          <b>{`Past results on the Cupid share only, ${long(f.dates[0])} to ${long(f.dates[f.dates.length - 1])}, after costs. These are not the paper trades.`}</b>
          {` All ${f.rows.length} equity paper strategies started with ₹10,00,000 and could trade only Cupid. ${beat ? `${beat} of them made` : "None of them made"} more than just holding the share, and none of them is proven.`}
        </span>
      </div>
      <div className="pd-tiles">
        {tile("Just holding the share", hold, `${pc(ofStart(hold))}: ₹10,00,000 became ${rupees(START + hold)}`)}
        {tile(`Best Equity daily: ${d.id}`, d.pnl, `${pc(d.ret)}, ${d.trades} trade${d.trades === 1 ? "" : "s"}`)}
        {tile(`Best Equity intraday: ${night.id}`, night.pnl, `${pc(night.ret)}, keeps shares overnight`)}
        {tile(`Best that closes the same day: ${day.id}`, day.pnl, `${pc(day.ret)}, ${IN(day.trades)} trades`)}
      </div>
      <Types f={f} />
      <GlassPanel title={`All ${f.rows.length} strategies on Cupid`} note="the most money first">
        <div className="ps-chips" role="group" aria-label="Type">
          {([["all", "All"], ...KINDS.map((x) => [x.k, x.name])] as ["all" | Kind, string][]).map(([k, t]) => (
            <button key={k} type="button" className={`ps-chip${kind === k ? " on" : ""}`} aria-pressed={kind === k} onClick={() => setKind(k)}>{`${t} · ${k === "all" ? f.rows.length : f.rows.filter((r) => r.kind === k).length}`}</button>
          ))}
          <button type="button" className="ps-chip cx-csv" title="Every figure of the rows shown below, in their order" onClick={() => { if (table.current) whenDrawn(table.current, download); }}>Download CSV</button>
        </div>
        <ScrollBox className="ps-scroll cx-tall">
          <table className="ps-table sg-table cx-board" ref={table}>
            <thead><tr>
              <th title="By the money at the end">Rank</th><th>Strategy</th><th>Type</th><th title="Net P&L after all costs in the two years, on the ₹10,00,000 it started with">P&amp;L</th><th>Total return</th>
              <th title="26 December 2024 to 24 December 2025">Year 1</th><th title="24 December 2025 to 24 December 2026">Year 2</th><th title="The deepest fall from an earlier high of the account, at the end of a day">Worst fall</th>
              <th>Trades</th><th>Win rate</th><th title="Its account's profit or loss after each day, shares still held included">Equity curve</th>
              <th title="One box for each day on which its account changed: the number is the day of the month, green a day in profit, red a day in loss; the latest 12 show, +N more days shows the rest">Daily performance</th>
              <th title="The change of its account on each day of a month; ‹ › for the other months">Monthly performance</th><th title="Days on which its account went up">Win days</th><th title="Days on which its account went down">Loss days</th>
              <th title="Days up as a share of the days on which its account changed">Win/Loss %</th><FactorThs skip={HAS} />
            </tr></thead>
            <LongBody rows={rows} of={kind}>{(r) => <Row key={r.id} r={r} onOpen={open} />}</LongBody>
          </table>
        </ScrollBox>
        <p className="ps-foot"><DayLegend /></p>
        <p className="ps-foot">
          The whole account goes into each trade, and profits and losses stay in it (the ten Stocks Intraday accounts use their own order sizes). A day counts the change of the whole account, shares still held included, so a
          strategy that holds has many days and few trades.
          &quot;Seen before&quot;: chosen earlier on these same two years, so its good result proves less.
        </p>
      </GlassPanel>
      <Why f={f} />
      <Care f={f} />
      {opened && <Details r={opened} f={f} onClose={close} />}
      <style jsx global>{`
        .cx-board .cx-strat { text-align: left; white-space: normal; min-width: 270px; max-width: 350px; }
        .cx-board th:nth-child(11), .cx-board th:nth-child(12), .cx-board th:nth-child(13), .cx-left { text-align: left !important; }
        .cx-board .cx-cal { min-width: 318px; }
        /* the 264 rows scroll in a box of their own, under their column heads, so what follows them stays in reach */
        .cx-tall { max-height: min(82vh, 900px); overflow-y: auto; } .cx-board th { z-index: 3; }
        .cx-name { font-weight: 700; line-height: 1.45; display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 3; overflow: hidden; }
        .cx-open { margin-top: 5px; padding: 3px 10px !important; font-size: 11px !important; }
        .cx-none { font-weight: 700; } .cx-phone { display: none; }
        .cx-csv { margin-left: auto; } .cx-types td { vertical-align: top; }
        .cx-h { margin: 22px 0 8px; font-size: 14px; font-weight: 800; color: var(--text); }
        .cx-p { margin: 0 0 10px; font-size: 12.5px; line-height: 1.55; color: var(--text-muted); }
        .cx-two { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 430px), 1fr)); gap: 24px 36px; } .cx-two > * { min-width: 0; } .cx-two .cx-h { margin-top: 0; }
        .cx-bars { display: flex; flex-direction: column; gap: 12px; }
        .cx-bars > div { display: grid; grid-template-columns: 124px minmax(40px, 1fr) auto; align-items: center; gap: 12px; font-size: 12.5px; color: var(--text); }
        .cx-bars i { font-style: normal; } .cx-bars > div > span:first-child i { display: block; font-size: 11px; color: var(--text-faint); }
        .cx-bars b { font-variant-numeric: tabular-nums; white-space: nowrap; } .cx-bars em { font-style: normal; font-weight: 700; }
        .cx-track { height: 12px; border-radius: 4px; background: var(--canvas-soft); box-shadow: inset 0 0 0 1px var(--panel-border); overflow: hidden; } .cx-track i { display: block; height: 100%; border-radius: 0 4px 4px 0; background: var(--chart-s1); }
        .cx-key { display: flex; flex-wrap: wrap; gap: 6px 18px; font-size: 12px; color: var(--text-muted); margin-bottom: 8px; } .cx-key span { display: inline-flex; align-items: center; gap: 7px; }
        .cx-sw { width: 18px; height: 3px; border-radius: 2px; } .cx-sw.a { background: var(--chart-s1); } .cx-sw.b { background: var(--chart-s2); }
        .cx-plot { position: relative; } .cx-plot svg { display: block; touch-action: pan-y; outline-offset: 2px; } .cx-plot svg:focus-visible { outline: 2px solid var(--brand); border-radius: 6px; }
        .cx-grid { stroke: var(--chart-grid); } .cx-axis, .cx-cross { stroke: var(--chart-axis); } .cx-start { stroke: var(--chart-axis); stroke-dasharray: 4 3; }
        .cx-tick { font-size: 11px; fill: var(--text-faint); font-variant-numeric: tabular-nums; }
        .cx-line { fill: none; stroke-width: 2; stroke-linejoin: round; stroke-linecap: round; } .cx-line.a { stroke: var(--chart-s1); } .cx-line.b { stroke: var(--chart-s2); }
        .cx-dot.a, .cx-spot.a { fill: var(--chart-s1); } .cx-dot.b, .cx-spot.b { fill: var(--chart-s2); } .cx-spot { stroke: var(--panel); stroke-width: 2; }
        .cx-end { font-size: 11px; fill: var(--text-muted); } .cx-val { font-size: 12px; font-weight: 700; fill: var(--text); font-variant-numeric: tabular-nums; }
        .cx-tip { position: absolute; top: 12px; z-index: 2; pointer-events: none; min-width: 180px; padding: 9px 12px; border-radius: 10px; background: var(--tooltip); color: var(--tooltip-text); font-size: 12px; box-shadow: var(--shadow-md); }
        .cx-tip p { display: flex; justify-content: space-between; gap: 14px; margin: 4px 0 0; } .cx-tip span { color: var(--tooltip-muted); white-space: nowrap; } .cx-tip p b { font-variant-numeric: tabular-nums; white-space: nowrap; }
        .cx-back { position: fixed; inset: 0; z-index: 1000; background: rgba(8, 14, 30, 0.55); display: flex; justify-content: center; align-items: flex-start; overflow-y: auto; padding: 32px 16px; }
        .cx-box { width: 100%; max-width: 1040px; background: var(--panel); border: 1px solid var(--panel-border); border-radius: 14px; padding: 18px 22px 22px; color: var(--text); outline: none; box-shadow: var(--shadow-lg); }
        .cx-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; } .cx-acts { display: inline-flex; flex-wrap: wrap; justify-content: flex-end; gap: 6px; flex: none; }
        .cx-title { font-size: 17px; font-weight: 800; } .cx-who { max-width: none; font-size: 12.5px; color: var(--text-muted); }
        .cx-rule { margin: 14px 0 0; font-size: 13px; line-height: 1.6; color: var(--text-muted); max-width: 900px; } .cx-rule b { color: var(--text); }
        .cx-notes { margin-top: 8px; gap: 4px; } .cx-tiles { margin-top: 14px; grid-template-columns: repeat(auto-fit, minmax(min(100%, 205px), 1fr)); } .cx-tiles .pd-tile-val { font-size: 19px; white-space: nowrap; } .cx-tiles .pd-tile { background: var(--canvas-soft); }
        .cx-months { display: grid; grid-template-columns: repeat(auto-fill, minmax(118px, 1fr)); gap: 8px; }
        .cx-month { display: flex; flex-direction: column; gap: 2px; padding: 8px 10px; border-radius: 9px; background: var(--canvas-soft); font-size: 11.5px; color: var(--text-muted); font-variant-numeric: tabular-nums; }
        .cx-month b { font-size: 13.5px; } .cx-share { color: var(--text-faint); }
        .cx-trades { max-height: 460px; overflow-y: auto; } .cx-more { margin-top: 10px; }
        @media (max-width: 640px) {
          .cx .panel .panel-head { flex-wrap: wrap; row-gap: 2px; } .cx .panel .panel-note { white-space: normal; } .cx-csv { margin-left: 0; }
          .cx > .pd-tiles .pd-tile { padding: 12px 12px; } .cx > .pd-tiles .pd-tile-val { font-size: 17px; white-space: nowrap; }
          .cx-types, .cx-types tbody { display: block; } .cx-types thead { display: none; } .cx-types tr { display: block; padding: 10px 0; border-bottom: 1px solid var(--panel-border); }
          .cx-types tbody td { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 0 12px; padding: 2px 8px; border: 0; white-space: normal; text-align: left; } .cx-types tbody td.ps-name { display: block; }
          .cx-types tbody td:not([data-l]) { display: block; } .cx-types td[data-l]::before { content: attr(data-l); margin-right: auto; color: var(--text-muted); } .cx-types td[data-l] .pd-sub { margin: 0; align-self: center; }
          .cx-board .cx-strat { min-width: 208px; max-width: 208px; } .cx-phone { display: block; margin-top: 4px; font-size: 13px; }
          .cx-board th:first-child [data-sort-mark], .cx-board th:first-child [data-lbf-btn] { display: none; }
          .cx-tall { max-height: 74vh; } .cx-tiles { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; } .cx-tiles .pd-tile { padding: 10px 12px; } .cx-tiles .pd-tile-val { font-size: 16px; }
          .cx-back { padding: 12px 8px; } .cx-box { padding: 14px 14px 18px; } .cx-head { flex-direction: column; } .cx-acts { justify-content: flex-start; }
          .cx-bars > div { grid-template-columns: 1fr auto; } .cx-track { grid-column: 1 / -1; order: 3; }
        }
      `}</style>
    </div>
  );
}
