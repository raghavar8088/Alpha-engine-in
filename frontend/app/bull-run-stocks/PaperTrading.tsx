"use client";

// Bull-Run paper trading: every stock on the All Qualified list gets its own Rs 10 lakh paper position, bought at the
// next session's open; stop -10%; half sold at +10%, the rest at +20%. Backend: app/services/bull_run/paper.py
// (GET /api/fundamentals/bull-run/paper). Paper only: no order is ever sent to a broker.
//
// The desk's results, daily boxes, trading calendar and "View all details" are the Delta Exchange Live Trading
// module's (4 Dec 2026, the owner's ask): the same components (premium-strategies/dailyStrip, DayByDay in its
// own-account mode) and the same definitions - a closed trade is each exit, a day is an IST day a trade closed, returns
// are on the most capital the desk held at one time, open positions sit beside the days until they close.
import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { createPortal } from "react-dom";
import DayByDay, { type DbdTarget } from "../premium-strategies/DayByDay";
import { DayBlock, DayCalendar } from "../premium-strategies/dailyStrip";
import { Any, ago, apiFetchPaper, day, fmt, inr, pct, signClass } from "../../lib/bullRun";
import { deskStats, paperDays, paperTrades, rupee } from "./paperDesk";

function Exits({ p }: { p: Any }) {
  const ex: Any[] = p.exits ?? [];
  if (!ex.length) return <span className="faint">—</span>;
  return <>{ex.map((e, i) => (
    <div key={i} style={{ whiteSpace: "nowrap" }}>{e.reason}: {fmt(e.qty, 0)} @ {inr(e.px)} <span className="faint">{day(e.day)}</span>{" "}
      <span className={signClass(e.pnl)}>{rupee(e.pnl, true)}</span></div>
  ))}</>;
}

const sp = (v: number | null | undefined, d = 2) => (v == null ? "—" : pct(v, d));

export default function PaperTrading({ nonce }: { nonce: number }) {
  const [b, setB] = useState<Any>(null);
  const [err, setErr] = useState<string | null>(null);
  const [dbd, setDbd] = useState<DbdTarget | null>(null);
  const load = useCallback(async () => {
    try {
      setB(await apiFetchPaper());
      setErr(null);
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    }
  }, []);
  useEffect(() => { load(); }, [load, nonce]);
  useEffect(() => {
    const id = setInterval(load, 60000);
    return () => clearInterval(id);
  }, [load]);
  const trades = useMemo(() => paperTrades(b), [b]);
  const days = useMemo(() => paperDays(trades), [trades]);
  const S = useMemo(() => deskStats(b, trades, days), [b, trades, days]);
  const closeDbd = useCallback(() => setDbd(null), []);

  if (err) {
    // a server that has not been given the paper desk yet answers "Not Found"
    return /not found|404/i.test(err) ? (
      <div className="card">
        <h3>Paper trading is waiting for its server part</h3>
        <p className="note">The rules are set and the first purchases are queued (the stocks qualified on the last scan, ₹10 lakh each,
          bought at the next session&apos;s open). The backend has not been restarted with the paper desk yet; this tab fills in as soon
          as it is.</p>
      </div>
    ) : <div className="err">{err}</div>;
  }
  if (!b) return <p className="note">Loading the paper desk…</p>;
  const r = b.rules ?? {};
  const cap = S.capital;
  const basis = cap > 0 ? `the most capital the desk held at one time (${rupee(cap)}, its Total return basis)` : "no capital held yet";
  const openDetails = () => setDbd({
    id: "BRS PAPER", name: "Fundamentally Strong Bull-Run Stocks · paper desk · ₹10 lakh a qualified stock, stop −10%, half at +10%, the rest at +20%",
    capital: cap > 0 ? cap : 1000000, market: "NSE cash",
    own: { load: () => Promise.resolve(trades),
      source: "Calculated from the Bull-Run paper desk's own records: every exit is a closed trade (target 1 sells half the shares, target 2 or the stop the rest), net of Angel One's delivery charges. Paper only: no order is sent to a broker." },
  });

  return (
    <div>
      <div className="banner"><b className="tag">Paper only</b><span>
        Every stock on the <b>All Qualified Stocks</b> list (fundamental and technical scores both strong, every gate passed)
        gets its own <b>₹{(r.capital ?? 1000000).toLocaleString("en-IN")}</b> paper position, bought at the next session&apos;s
        open. <b>Stop loss −{r.sl_pct ?? 10}%</b> on everything held. <b>Target 1 +{r.t1_pct ?? 10}%</b>: half the shares are sold.
        {" "}<b>Target 2 +{r.t2_pct ?? 20}%</b>: the other half is sold (it keeps the −{r.sl_pct ?? 10}% stop until then).
        Prices: Angel One every minute in market hours; each evening NSE&apos;s day high and low settle anything the minutes
        missed, taking the stop first when a day touched both. Angel One delivery charges on every order. No order is ever
        sent to a broker.</span></div>

      <div className="tiles">
        <div className="tile"><div className="l">Today, paper (IST)</div><div className={`v ${signClass(S.today)}`}>{rupee(S.today, true)}</div>
          <div className="d">trades closed today, after charges</div></div>
        <div className="tile"><div className="l">All closed trades</div><div className={`v ${signClass(S.all)}`}>{rupee(S.all, true)}</div>
          <div className="d">{S.closed} closed{S.winRate != null ? ` · ${S.winRate.toFixed(0)}% won` : ""} · charges {rupee(S.fees)}</div></div>
        <div className="tile"><div className="l">Open now</div><div className={`v ${signClass(S.openPnl)}`}>{rupee(S.openPnl, true)}</div>
          <div className="d">{S.positionsOpen} position{S.positionsOpen === 1 ? "" : "s"} open, marked at the last price</div></div>
        <div className="tile"><div className="l">To buy at the next open</div><div className="v">{S.pending}</div>
          <div className="d">qualified stocks, ₹10 lakh each</div></div>
        <div className="tile"><div className="l">Capital in use</div><div className="v">{rupee(b.stats?.in_use)}</div>
          <div className="d">peak {rupee(cap)} · {rupee(b.stats?.deployed)} bought in all</div></div>
        <div className="tile"><div className="l">Prices</div><div className="v" style={{ fontSize: 16 }}>{b.tick_at ? `live ${ago(b.tick_at)}` : "market closed"}</div>
          <div className="d">{b.eod_day ? `settled through ${day(b.eod_day)}` : "settled each evening from NSE's day file"}</div></div>
      </div>
      {b.tick_err && <div className="err">Last price check failed: {b.tick_err}</div>}

      <div className="card">
        <h3>Desk results, paper<span className="sub">{S.closed} closed trade{S.closed === 1 ? "" : "s"}{S.first ? ` since ${day(S.first)}` : ""} · return % is net P&amp;L ÷ {basis}</span>
          <button className="btn" style={{ marginLeft: 12 }} onClick={openDetails}>View all details</button></h3>
        <dl className="dres">
          <div><dt>Trading days</dt><dd>{S.tradingDays}</dd><dd className="s">{S.sessions != null ? `of ${S.sessions} NSE session${S.sessions === 1 ? "" : "s"} since ${day(S.first)}` : "no purchase yet"}</dd></div>
          <div><dt>Net P&amp;L</dt><dd className={signClass(S.all)}>{rupee(S.all, true)}</dd><dd className="s">closed trades · charges {rupee(S.fees)}</dd></div>
          <div><dt>Total return</dt><dd className={signClass(S.totalRet)}>{sp(S.totalRet)}</dd><dd className="s">{cap > 0 ? `on ${rupee(cap)} of peak capital` : "—"}</dd></div>
          <div><dt>Avg % / trading day</dt><dd className={signClass(S.avgDayPct)}>{sp(S.avgDayPct, 3)}</dd><dd className="s">{S.avgDayRs != null ? `${rupee(S.avgDayRs, true)} a trading day` : "—"}</dd></div>
          <div><dt>Avg % a trade</dt><dd className={signClass(S.avgTradePct)}>{sp(S.avgTradePct, 3)}</dd><dd className="s">{S.avgTradeRs != null ? `${rupee(S.avgTradeRs, true)} a trade` : "—"}</dd></div>
          <div><dt>Win rate</dt><dd>{S.winRate == null ? "—" : `${S.winRate.toFixed(1)}%`}</dd><dd className="s">{S.closed ? `${S.wins} of ${S.closed} won` : "—"}</dd></div>
          <div><dt>Profit factor</dt><dd>{S.pf == null ? "—" : S.pf.toFixed(2)}</dd><dd className="s">{S.pf == null ? (S.closed ? "no losing trade yet" : "—") : `won ${rupee(S.won)} · lost ${rupee(S.lost)}`}</dd></div>
          <div><dt>T-stat</dt><dd>{S.tstat == null ? "—" : S.tstat.toFixed(2)}</dd><dd className="s">2 or more would hint at a real edge</dd></div>
          <div><dt>Green days</dt><dd>{`${S.greenDays} / ${S.tradingDays}`}</dd><dd className="s">{S.bestDay && S.worstDay ? `best ${rupee(S.bestDay.pnl, true)} · worst ${rupee(S.worstDay.pnl, true)}` : "—"}</dd></div>
          <div><dt>Max drawdown</dt><dd className={S.maxDd > 0 ? "down" : ""}>{S.maxDd > 0 ? rupee(-S.maxDd) : rupee(0)}</dd><dd className="s">worst fall from a high, closed trades</dd></div>
          <div><dt>Best / worst trade</dt><dd>{S.bestTrade == null ? "—" : `${rupee(S.bestTrade, true)} / ${rupee(S.worstTrade, true)}`}</dd>
            <dd className="s">{S.avgHoldDays != null ? `average hold ${S.avgHoldDays.toFixed(1)} days` : "—"}</dd></div>
          <div><dt>Open now</dt><dd className={signClass(S.openPnl)}>{rupee(S.openPnl, true)}</dd><dd className="s">{`${S.open} trade${S.open === 1 ? "" : "s"}, not in the results yet`}</dd></div>
        </dl>
        <div className="dres-days">
          {days.length ? (<>
            <DayBlock days={days} capital={cap > 0 ? cap : undefined} money={(v: number) => rupee(v, true)} title="Daily performance"
              note="every position of this desk together: one box per IST day a trade closed, net of charges; hover a box for its day" />
            <div style={{ marginTop: 14 }}>
              <DayCalendar days={days} capital={cap > 0 ? cap : undefined} money={(v: number) => rupee(v, true)} basis={basis} />
            </div>
          </>) : (
            <p className="note"><b>Daily performance</b>: the first box appears on the first day a trade closes (target 1, target 2 or the
              stop). Open positions count in no day until they close; they are in &quot;Open now&quot;.</p>
          )}
        </div>
      </div>

      <div className="card">
        <h3>To buy at the next open<span className="sub">{fmt(S.pending, 0)} qualified stocks waiting for the session</span></h3>
        {(b.pending ?? []).length ? (
          <table className="brs-mini">
            <thead><tr><th>Stock</th><th>Qualified on</th><th>Close then</th><th>Overall</th><th>Fundamental</th><th>Bull-run</th><th>Stage</th></tr></thead>
            <tbody>{b.pending.map((p: Any) => (
              <tr key={p._id}><td><Link href={`/bull-run-stocks/${encodeURIComponent(p.sym)}`}><b>{p.sym}</b></Link> <span className="faint">{(p.name ?? "").slice(0, 26)}</span></td>
                <td>{day(p.signal_day)}</td><td>{inr(p.signal_px)}</td><td>{fmt(p.signal?.overall, 0)}</td><td>{fmt(p.signal?.fund, 0)}</td>
                <td>{fmt(p.signal?.bull, 0)}</td><td>{p.signal?.stage_label ?? "—"}</td></tr>
            ))}</tbody>
          </table>
        ) : <p className="note">Nothing waiting. A stock that qualifies in the evening scan is bought at the next session&apos;s open.</p>}
      </div>

      <div className="card">
        <h3>Open positions</h3>
        {(b.open ?? []).length ? (
          <div className="brs-scroll" style={{ maxHeight: 560 }}>
            <table className="brs-mini">
              <thead><tr><th>Stock</th><th>Bought</th><th>Price</th><th>Shares (held / bought)</th><th>Invested</th><th>Last price</th>
                <th>P&amp;L</th><th>Return</th><th>Stop (−10%)</th><th>Target 1 (+10%)</th><th>Target 2 (+20%)</th><th>Sold so far</th></tr></thead>
              <tbody>{b.open.map((p: Any) => (
                <tr key={p._id}>
                  <td><Link href={`/bull-run-stocks/${encodeURIComponent(p.sym)}`}><b>{p.sym}</b></Link> <span className="faint">{(p.name ?? "").slice(0, 22)}</span></td>
                  <td>{day(p.entry_day)}</td><td>{inr(p.entry_px)}</td><td>{fmt(p.qty_open, 0)} / {fmt(p.qty, 0)}</td>
                  <td>{rupee(p.entry_px * p.qty)}</td><td>{inr(p.last_px)} <span className="faint">{ago(p.last_at)}</span></td>
                  <td className={signClass(p.pnl)}>{rupee(p.pnl, true)}</td><td className={signClass(p.ret_pct)}>{pct(p.ret_pct, 2)}</td>
                  <td>{inr(p.sl_px)}</td><td>{p.t1_done ? "✓ sold half" : inr(p.t1_px)}</td><td>{inr(p.t2_px)}</td>
                  <td style={{ textAlign: "left" }}><Exits p={p} /></td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        ) : <p className="note">No open position yet.</p>}
      </div>

      <div className="card">
        <h3>Closed positions</h3>
        {(b.closed ?? []).length ? (
          <div className="brs-scroll" style={{ maxHeight: 560 }}>
            <table className="brs-mini">
              <thead><tr><th>Stock</th><th>Bought</th><th>Price</th><th>Shares</th><th>Exits</th><th>Closed</th><th>Reason</th><th>P&amp;L</th><th>Return</th><th>Charges</th></tr></thead>
              <tbody>{b.closed.map((p: Any) => (
                <tr key={p._id}>
                  <td><Link href={`/bull-run-stocks/${encodeURIComponent(p.sym)}`}><b>{p.sym}</b></Link></td>
                  <td>{day(p.entry_day)}</td><td>{inr(p.entry_px)}</td><td>{fmt(p.qty, 0)}</td>
                  <td style={{ textAlign: "left" }}><Exits p={p} /></td><td>{day(p.close_day)}</td><td>{p.close_reason}</td>
                  <td className={signClass(p.pnl)}>{rupee(p.pnl, true)}</td><td className={signClass(p.ret_pct)}>{pct(p.ret_pct, 2)}</td><td>{rupee(p.fees)}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        ) : <p className="note">No position has closed yet.</p>}
      </div>
      {(b.cancelled ?? []).length > 0 && (
        <p className="note">Not bought: {b.cancelled.map((p: Any) => `${p.sym} (${p.cancel_reason})`).join("; ")}.</p>
      )}
      {/* View all details: the Delta module's day-by-day panel, over the page */}
      {dbd && typeof document !== "undefined" && createPortal(<DayByDay target={dbd} onClose={closeDbd} />, document.body)}
    </div>
  );
}
