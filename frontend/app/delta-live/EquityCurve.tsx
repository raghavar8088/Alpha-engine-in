"use client";

// 6 Dec 2026 (the owner's screenshot of the Live Trading page's "Equity" chart: "add this equity curve for the Delta
// Exchange Live Trading module main, and for gold and btc, and for the sub set of the strategies"). Read only, from what
// the page already reads: a book's real-money days (the status's results.by_day - the strategy-level one for a desk or a
// set, as its boxes count - or each book's own added up for all desks, so each real trade counts once there), or a view's
// strategies' own days (GET /live/desk/{desk}/days) added up. The curve is the running total of the net P&L after Delta's
// fees of the CLOSED real trades, one point for each IST day a real trade closed (the desk's Trading days), from 0 on the
// day before the first; so its last point is the "All" figure of the same boxes. Open trades are not in it: their P&L now
// is said under it.
import GlassPanel from "../../components/GlassPanel";
import LineChart from "../../components/charts/LineChart";
import { usd } from "../premium-strategies/LiveDelta";

export type EqDay = { date: string; pnl: number; trades?: number };

/** Several day lists as one, the same date added up, oldest first. */
export function addDays(...lists: (EqDay[] | null | undefined)[]): EqDay[] {
  const m = new Map<string, EqDay>();
  for (const xs of lists) {
    for (const d of xs ?? []) {
      const x = m.get(d.date) ?? { date: d.date, pnl: 0, trades: 0 };
      x.pnl += Number(d.pnl) || 0;
      x.trades = (x.trades ?? 0) + (d.trades ?? 0);
      m.set(d.date, x);
    }
  }
  return [...m.values()].sort((a, b) => a.date.localeCompare(b.date));
}

/** "2026-12-05" for "2026-12-06". */
const dayBefore = (iso: string) => {
  const t = Date.parse(`${iso}T00:00:00Z`);
  return Number.isNaN(t) ? iso : new Date(t - 86400000).toISOString().slice(0, 10);
};

/** The curve: 0 on the day before the first day, then the running total after each day. */
export function curvePoints(days: EqDay[]): { ts: string; value: number }[] {
  if (!days.length) return [];
  let run = 0;
  const out = [{ ts: dayBefore(days[0].date), value: 0 }];
  for (const d of days) {
    run += d.pnl;
    out.push({ ts: d.date, value: Math.round(run * 10000) / 10000 });
  }
  return out;
}

/** The deepest fall of the curve from its own peak (0 or below). */
const maxDrop = (pts: { value: number }[]) => {
  let top = 0;
  let dd = 0;
  for (const p of pts) {
    top = Math.max(top, p.value);
    dd = Math.min(dd, p.value - top);
  }
  return dd;
};

export default function EquityCurve({ title, days, openUsd, openN, basis, wait, why }: {
  title: string;
  days: EqDay[];
  openUsd: number;
  openN: number;
  /** whose closed real trades the curve adds up, for the line under it */
  basis: string;
  /** still loading: no "no closed trades" yet */
  wait?: boolean;
  /** the days could not be read: why */
  why?: string | null;
}) {
  const pts = curvePoints(days);
  const last = pts.length ? pts[pts.length - 1].value : 0;
  const trades = days.reduce((a, d) => a + (d.trades ?? 0), 0);
  const peak = pts.reduce((a, p) => Math.max(a, p.value), 0);
  const drop = maxDrop(pts);
  return (
    <GlassPanel title={title}>
      {pts.length >= 2 ? (
        <LineChart points={pts} height={210} formatValue={(v) => usd(v, true)} />
      ) : (
        <div className="eq-empty">{why ? `The days could not be read: ${why}` : wait ? "Loading…"
          : "The curve appears once a real trade has closed."}</div>
      )}
      <div className="eq-foot">
        {pts.length >= 2 ? (
          <span className="eq-nums">
            <span>Closed <b className={last > 0 ? "gain" : last < 0 ? "loss" : ""}>{usd(last, true)}</b></span>
            <span>{`${trades} trade${trades === 1 ? "" : "s"} · ${days.length} trading day${days.length === 1 ? "" : "s"}`}</span>
            <span>Day-end peak <b>{usd(peak, true)}</b></span>
            <span title="The deepest fall of this curve from its own peak, at day ends (the desk's Max drawdown counts each trade, so it can be deeper)">
              Fall from the peak <b className={drop < 0 ? "loss" : ""}>{usd(drop, true)}</b></span>
            <span>Open now <b className={openN && openUsd ? (openUsd > 0 ? "gain" : "loss") : ""}>{openN ? usd(openUsd, true) : "0"}</b>
              {` (${openN} open, not in the curve)`}</span>
          </span>
        ) : null}
        <span className="eq-basis">{`Real money: the running total of ${basis}, after Delta's fees, at the end of each IST day a trade closed.`}</span>
      </div>
      <style jsx>{`
        .eq-empty { padding: 24px 20px; color: var(--text-faint); font-size: 13px; }
        .eq-foot { display: flex; flex-direction: column; gap: 6px; padding: 10px 20px 14px; border-top: 1px solid var(--panel-border); }
        .eq-nums { display: flex; flex-wrap: wrap; gap: 6px 18px; font-size: 12.5px; color: var(--text-muted); }
        .eq-nums b { font-family: var(--font-data); font-variant-numeric: tabular-nums; color: var(--text); }
        .eq-nums b.gain { color: var(--gain); }
        .eq-nums b.loss { color: var(--loss); }
        .eq-basis { font-size: 11.5px; color: var(--text-faint); }
      `}</style>
    </GlassPanel>
  );
}
