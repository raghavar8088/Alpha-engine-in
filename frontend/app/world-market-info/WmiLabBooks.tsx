"use client";

// BTC Strategy Lab & Paper Trading: the sub-tabs about the paper books - open positions, trade history, daily P&L,
// performance analytics, risk management, execution logs and settings. Reads /api/wmi/lab/...; every change goes
// through the module's write key to the lab's own settings or command collection. PAPER ONLY.
import { useEffect, useMemo, useState } from "react";
import { type Any } from "./wmi";
import { Status, Badge, Card, Tile, Seg } from "./WmiParts";
import { lab, labPost, usePoll, rs, pc, n0, px, rr, tone, pf, t2, dur, words, dayLabel, toStrip, Side, useWrite, KeyBox, LabLine,
  DayBars, Breakdown, CAT_LABEL } from "./WmiLabParts";
import { DayCalendar, Consistency } from "../premium-strategies/dailyStrip";
import MonthlyHeatmap from "../../components/charts/MonthlyHeatmap";
import RankedBars from "../../components/charts/RankedBars";

const enc = encodeURIComponent;
const now = () => Date.now() / 1000;
const bookName = (b: string) => (b === "desk" ? "Desk" : "Record");

// ================================================================================================ Open positions
export function PositionsTab({ open, writeKey }: { open: (k: string) => void; writeKey: string }) {
  const [book, setBook] = useState<"desk" | "records" | "">("desk");
  const { data, error, loading, reload } = usePoll(() => lab(`/positions${book ? `?book=${book}` : ""}`), 10000, [book]);
  const w = useWrite(writeKey, reload);
  const rows: Any[] = data?.positions || [];
  const live = rows.filter((p) => p.status === "open");
  const pnl = rows.reduce((a, p) => a + (p.pnl_inr || 0), 0);
  const risk = live.reduce((a, p) => a + (p.risk_inr || 0), 0);
  const margin = live.reduce((a, p) => a + (p.margin_inr || 0), 0);
  const closeAll = (scope: "desk" | "all") => {
    const what = scope === "desk" ? "every open desk position and resting desk order" : "EVERY paper position (desk and all strategy records)";
    if (window.confirm(`Emergency close ${what} at the live price? Paper only.`)) {
      w.run(() => labPost("/command", { cmd: "close_all", scope }, writeKey), "Emergency close sent.");
    }
  };
  return (
    <Status loading={loading && !data} error={error}>
      <div className="wmi-tiles">
        <Tile k="Open" v={n0(live.length)} s={`${n0(rows.length - live.length)} resting limit orders`} />
        <Tile k="Open P&L (incl. charges)" v={<span className={tone(pnl)}>{rs(pnl)}</span>} s={`marked at ${px(data?.price)}`} />
        <Tile k="Risk to stops" v={rs(risk, false)} s="if every stop fills" />
        <Tile k="Margin held" v={rs(margin, false)} s={`USD/INR ${n0(data?.fx, 2)}`} />
        <Tile k="Long / short" v={`${live.filter((p) => p.side > 0).length} / ${live.filter((p) => p.side < 0).length}`} s="open positions" />
      </div>
      <Card title="Open positions" right={<Seg value={book} options={[["desk", "Desk (Rs 10 lakh)"], ["records", "Strategy records"], ["", "All"]]} onChange={setBook} />}
        foot="Stops, targets, breakeven moves, partial exits and trailing stops are applied on every live trade print. The stop fills at the worse of the print and the book (no better than the market gave); liquidation is checked too. A resting order fills only when the tape trades through its price.">
        <div className="wmi-pad wmi-row">
          <button className="wmi-btn danger" disabled={w.busy} onClick={() => closeAll("desk")}>Emergency: close all desk positions</button>
          <button className="wmi-btn danger" disabled={w.busy} onClick={() => closeAll("all")}>Close every paper position</button>
        </div>
        {w.note && <div className="wmi-pad">{w.note}</div>}
        {!rows.length ? <p className="wmi-muted wmi-pad">No open position.</p> : (
          <div className="wmi-scroll">
            <table className="wmi-table">
              <thead><tr><th className="l">Book</th><th className="l">Strategy</th><th>Side</th><th className="l">Status</th><th>Contracts</th>
                <th>Entry</th><th>Now</th><th>Stop</th><th>Target</th><th>Liq.</th><th>Lev.</th><th>Margin</th><th>Risk</th><th>R now</th>
                <th>P&amp;L</th><th>Opened</th><th>Time left</th><th className="l">Note</th><th></th></tr></thead>
              <tbody>{rows.map((p) => (
                <tr key={p._id}>
                  <td className="l">{bookName(p.book)}</td>
                  <td className="l"><button className="wmi-link" onClick={() => open(p.key)}>{p.key}</button><div className="wmi-muted">{p.name}</div></td>
                  <td><Side side={p.side} /></td>
                  <td className="l">{p.status === "pending" ? <Badge tone="soft">resting limit</Badge> : <Badge tone="on">open</Badge>}
                    {p.be_done && <Badge>breakeven</Badge>}{p.partial_done && <Badge>partial taken</Badge>}{p.trail && <Badge tone="muted">trailing</Badge>}</td>
                  <td>{n0(p.qty)} <span className="wmi-muted">({n0(p.qty * 0.001, 3)} BTC)</span></td>
                  <td>{px(p.entry_px ?? p.limit)}</td><td>{px(data?.price)}</td>
                  <td>{px(p.stop)}{p.stop !== p.stop0 && <div className="wmi-muted">from {px(p.stop0)}</div>}</td>
                  <td>{px(p.target)}</td><td>{px(p.liq_px)}</td><td>{n0(p.lev, 1)}x</td>
                  <td>{p.margin_inr ? rs(p.margin_inr, false) : "—"}</td><td>{rs(p.risk_inr, false)}</td>
                  <td className={tone(p.r_now)}>{rr(p.r_now)}</td>
                  <td className={tone(p.pnl_inr)}><b>{rs(p.pnl_inr)}</b></td>
                  <td>{t2(p.entry_t ?? p.created_t)}</td>
                  <td>{p.status === "pending" ? dur((p.expires || 0) - now()) : p.deadline ? dur(p.deadline - now()) : "—"}</td>
                  <td className="l wmi-note">{p.note}{p.size_note ? ` (${p.size_note})` : ""}</td>
                  <td><button className="wmi-btn" disabled={w.busy} onClick={() => {
                    if (window.confirm(`Close ${p.key} (${bookName(p.book)}) at the live price?`)) w.run(() => labPost("/command", { cmd: "close", pos: p._id }, writeKey), "Close sent.");
                  }}>Close</button></td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        )}
      </Card>
    </Status>
  );
}

// ================================================================================================ Trade history
const PAGE = 100;
export function TradesTab({ open }: { open: (k: string) => void }) {
  const [book, setBook] = useState<"desk" | "records" | "">("desk");
  const [key, setKey] = useState("");
  const [day, setDay] = useState("");
  const [page, setPage] = useState(0);
  useEffect(() => setPage(0), [book, key, day]);
  const qs = `limit=${PAGE}&skip=${page * PAGE}${book ? `&book=${book}` : ""}${key ? `&key=${enc(key)}` : ""}${day ? `&day=${day}` : ""}`;
  const { data, error, loading } = usePoll(() => lab(`/trades?${qs}`), 30000, [qs]);
  const board = usePoll(() => lab("/board"), 0);
  const keys: Any[] = (board.data?.records?.rows || []).slice().sort((a: Any, b: Any) => a.key.localeCompare(b.key));
  const rows: Any[] = data?.trades || [];
  const total = Number(data?.total || 0);
  const sum = (f: string) => rows.reduce((a, t) => a + (t[f] || 0), 0);
  return (
    <Status loading={loading && !data} error={error}>
      <Card title={`Trade history · ${n0(total)} trades`} right={<Seg value={book} options={[["desk", "Desk"], ["records", "Strategy records"], ["", "All"]]} onChange={setBook} />}
        foot="Charges = exchange fees plus 18% GST on them; funding is paid or received at 00/08/16 UTC on open positions. Net = gross - charges + funding, converted at the USD/INR rate of the trade. R = net / the risk taken at entry. MFE / MAE = the best and worst move while open, in R.">
        <div className="wmi-pad wmi-row">
          <select className="wmi-select" value={key} onChange={(e) => setKey(e.target.value)} aria-label="strategy">
            <option value="">All strategies</option>
            {keys.map((r) => <option key={r.key} value={r.key}>{r.key} · {r.name}</option>)}
          </select>
          <input className="wmi-select" type="date" value={day} onChange={(e) => setDay(e.target.value)} aria-label="IST day" />
          {day && <button className="wmi-btn" onClick={() => setDay("")}>Any day</button>}
          <span style={{ flex: 1 }} />
          <span className="wmi-muted">this page: net <b className={tone(sum("net_inr"))}>{rs(sum("net_inr"))}</b> · charges {rs(sum("charges_inr"), false)}</span>
        </div>
        {!rows.length ? <p className="wmi-muted wmi-pad">No closed trade{day || key ? " for this filter" : " yet"}.</p> : (
          <div className="wmi-scroll">
            <table className="wmi-table">
              <thead><tr><th className="l">Closed (IST)</th><th className="l">Book</th><th className="l">Strategy</th><th>Side</th><th>Contracts</th>
                <th>Entry</th><th>Exit</th><th>Held</th><th className="l">Exit reason</th><th>Gross</th><th>Fees</th><th>GST</th><th>Funding</th>
                <th>Net</th><th>R</th><th>MFE</th><th>MAE</th><th className="l">Entry fill</th><th>Lev.</th><th className="l">Regime</th></tr></thead>
              <tbody>{rows.map((t) => (
                <tr key={t._id}>
                  <td className="l">{t2(t.exit_t)}</td><td className="l">{bookName(t.book)}</td>
                  <td className="l"><button className="wmi-link" onClick={() => open(t.key)}>{t.key}</button><div className="wmi-muted">{t.name}</div></td>
                  <td><Side side={t.side} /></td><td>{n0(t.qty)}</td>
                  <td>{px(t.entry_px)}<div className="wmi-muted">{t2(t.entry_t)}</div></td><td>{px(t.exit_px)}</td><td>{dur(t.hold_s)}</td>
                  <td className="l">{t.reason}</td>
                  <td className={tone(t.gross_inr)}>{rs(t.gross_inr)}</td><td>{rs(t.fees_inr, false)}</td><td>{rs(t.gst_inr, false)}</td>
                  <td className={tone(t.funding_inr)}>{rs(t.funding_inr)}</td>
                  <td className={tone(t.net_inr)}><b>{rs(t.net_inr)}</b></td><td className={tone(t.r)}>{rr(t.r)}</td>
                  <td>{rr(t.mfe_r)}</td><td>{rr(-(t.mae_r || 0))}</td>
                  <td className="l">{t.maker_entry ? "maker (resting)" : `taker, ${n0(t.slip_bp, 2)} bp slip`}</td><td>{n0(t.lev, 1)}x</td>
                  <td className="l">{words(t.regime)}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        )}
        {total > PAGE && (
          <div className="wmi-pad wmi-row">
            <button className="wmi-btn" disabled={page === 0} onClick={() => setPage((p) => p - 1)}>Newer</button>
            <span className="wmi-muted">{page * PAGE + 1}–{Math.min(total, (page + 1) * PAGE)} of {n0(total)}</span>
            <button className="wmi-btn" disabled={(page + 1) * PAGE >= total} onClick={() => setPage((p) => p + 1)}>Older</button>
          </div>
        )}
      </Card>
    </Status>
  );
}

// ================================================================================================ Daily P&L
const dayEnd = (d: string) => Date.parse(`${d}T23:59:59+05:30`) / 1000;

function monthly(days: Any[]) {
  const by: Record<string, { net: number; base: number }> = {};
  for (const d of days) {
    const ym = String(d.day).slice(0, 7);
    if (!by[ym]) by[ym] = { net: 0, base: Number(d.open_equity) || 0 };
    by[ym].net += Number(d.net_inr) || 0;
  }
  return Object.entries(by).map(([ym, v]) => ({ year: +ym.slice(0, 4), month: +ym.slice(5, 7), return_pct: v.base ? (v.net / v.base) * 100 : 0 }));
}

export function DailyTab({ open }: { open: (k: string) => void }) {
  const { data, error, loading } = usePoll(() => lab("/daily"), 60000);
  const [basis, setBasis] = useState<"desk" | "records">("desk");
  const desk: Any = data?.desk || {};
  const cap = Number(desk.capital || 1000000);
  const days: Any[] = (basis === "desk" ? desk.daily : data?.records_daily) || [];
  const base = basis === "desk" ? cap : Number(days[0]?.open_equity) || 0;
  const cum = useMemo(() => {
    let c = 0;
    const pts = days.map((d) => { c += Number(d.net_inr) || 0; return { t: dayEnd(d.day), v: base ? (c / base) * 100 : 0 }; });
    return pts.length ? [{ t: pts[0].t - 86400, v: 0 }, ...pts] : pts;
  }, [days, base]);
  const strip = toStrip(days);
  const matrix: Record<string, Record<string, number>> = data?.matrix || {};
  const mdays = useMemo(() => Array.from(new Set(Object.values(matrix).flatMap((m) => Object.keys(m)))).sort().slice(-14), [matrix]);
  const mrows = useMemo(() => Object.entries(matrix).map(([k, m]) => ({ k, m, tot: Object.values(m).reduce((a, b) => a + b, 0) }))
    .sort((a, b) => b.tot - a.tot), [matrix]);
  return (
    <Status loading={loading && !data} error={error}>
      <div className="wmi-row">
        <Seg value={basis} options={[["desk", "Desk (Rs 10 lakh paper capital)"], ["records", "All strategy records combined"]]} onChange={setBasis} />
        <span className="wmi-muted">{basis === "desk" ? "The lab's real paper account." : "Every strategy's own record added together; return % on their combined notional capital."}</span>
      </div>
      {!days.length ? <p className="wmi-muted wmi-pad">No closed trade yet: the daily analysis starts with the first closed paper trade.</p> : (
        <>
          <div className="wmi-tiles">
            <Tile k="Trading days" v={n0(days.length)} s={`${strip.filter((d) => d.pnl > 0).length} in profit · ${strip.filter((d) => d.pnl < 0).length} in loss`} />
            <Tile k="Net P&L" v={<span className={tone(cum[cum.length - 1]?.v)}>{rs(days.reduce((a, d) => a + (d.net_inr || 0), 0))}</span>} s={`${pc(cum[cum.length - 1]?.v, 3)} cumulative`} />
            <Tile k="Average day" v={rs(days.reduce((a, d) => a + (d.net_inr || 0), 0) / days.length)} s={`${pc(days.reduce((a, d) => a + (d.return_pct || 0), 0) / days.length, 3)} a day`} />
            <Tile k="Best day" v={<span className="lab-pos">{rs(Math.max(...days.map((d) => d.net_inr || 0)))}</span>} />
            <Tile k="Worst day" v={<span className="lab-neg">{rs(Math.min(...days.map((d) => d.net_inr || 0)))}</span>} />
          </div>
          <div className="wmi-grid2">
            <Card title="Daily net P&L"><DayBars days={days} value={(d) => d.net_inr || 0} fmt={(v) => rs(v)} label="daily net P&L" extra={(d) => `${d.trades} trades · ${d.wins} won`} /></Card>
            <Card title="Daily return %"><DayBars days={days} value={(d) => d.return_pct || 0} fmt={(v) => pc(v, 3)} label="daily return" extra={(d) => `on ${rs(d.open_equity, false)} at the day's open`} /></Card>
          </div>
          <div className="wmi-grid2">
            <Card title="Cumulative return %"><LabLine pts={cum} fmt={(v) => pc(v, 3)} zero label="cumulative return" /></Card>
            <Card title="Daily consistency"><div className="wmi-pad"><Consistency days={strip} /></div></Card>
          </div>
          <Card title="Trading calendar">
            <div className="wmi-pad"><DayCalendar days={strip} capital={basis === "desk" ? cap : undefined} basis="the desk's Rs 10 lakh" /></div>
          </Card>
          <Card title="Monthly returns" foot="Each month's net P&L on the equity at its first trading day."><div className="wmi-pad"><MonthlyHeatmap data={monthly(days)} /></div></Card>
          <Card title="Day by day" foot="IST days, by the day each trade closed. Long and short: the day's net P&L from each side.">
            <div className="wmi-scroll">
              <table className="wmi-table">
                <thead><tr><th className="l">Day</th><th>Trades</th><th>Won</th><th>Lost</th><th>Gross</th><th>Charges</th><th>Funding</th><th>Net</th>
                  <th>Return</th><th>Long net</th><th>Short net</th><th>Equity at open</th></tr></thead>
                <tbody>{days.slice().reverse().map((d) => (
                  <tr key={d.day}><td className="l">{dayLabel(d.day)} {d.day.slice(0, 4)}</td><td>{d.trades}</td><td>{d.wins}</td><td>{d.losses}</td>
                    <td className={tone(d.gross_inr)}>{rs(d.gross_inr)}</td><td>{rs(d.charges_inr, false)}</td><td className={tone(d.funding_inr)}>{rs(d.funding_inr)}</td>
                    <td className={tone(d.net_inr)}><b>{rs(d.net_inr)}</b></td><td className={tone(d.return_pct)}>{pc(d.return_pct, 3)}</td>
                    <td className={tone(d.long_net)}>{rs(d.long_net)}</td><td className={tone(d.short_net)}>{rs(d.short_net)}</td><td>{rs(d.open_equity, false)}</td></tr>
                ))}</tbody>
              </table>
            </div>
          </Card>
        </>
      )}
      {mrows.length > 0 && (
        <Card title="Strategy by day (own records, last 14 days)" foot="Each cell: the strategy record's net P&L that IST day. Green in profit, red in loss, blank without a closed trade.">
          <div className="wmi-scroll">
            <table className="wmi-table lab-matrix">
              <thead><tr><th className="l">Strategy</th>{mdays.map((d) => <th key={d}>{dayLabel(d)}</th>)}<th>Total</th></tr></thead>
              <tbody>{mrows.map((r) => (
                <tr key={r.k}><td className="l"><button className="wmi-link" onClick={() => open(r.k)}>{r.k}</button></td>
                  {mdays.map((d) => { const v = r.m[d]; return <td key={d} className={v == null ? "" : v > 0 ? "lab-cell-up" : v < 0 ? "lab-cell-dn" : ""}>{v == null ? "" : rs(v)}</td>; })}
                  <td className={tone(r.tot)}><b>{rs(r.tot)}</b></td></tr>
              ))}</tbody>
            </table>
          </div>
        </Card>
      )}
    </Status>
  );
}

// ================================================================================================ Performance
export function PerformanceTab({ open }: { open: (k: string) => void }) {
  const { data, error, loading } = usePoll(() => lab("/performance"), 60000);
  const [basis, setBasis] = useState<"desk" | "records">("desk");
  const desk: Any = data?.desk || {};
  const an: Any = data?.analytics || {};
  const s: Any = desk.summary || {};
  const cap = Number(desk.capital || 1000000);
  const src: Any = basis === "desk" ? desk : an;
  const eq: Any[] = data?.equity || [];
  const curve: Any[] = desk.curve || [];
  const ret = curve.length ? [{ t: curve[0].t - 60, v: 0 }, ...curve.map((p) => ({ t: p.t, v: (p.equity / cap - 1) * 100 }))] : [];
  const dd = curve.length ? [{ t: curve[0].t - 60, v: 0 }, ...curve.map((p) => ({ t: p.t, v: p.dd_pct }))] : [];
  const cmp = ((basis === "desk" ? desk.by_key : an.by_key) || []).map((r: Any) => ({
    key: String(r.key), label: String(r.key), value: (r.net_inr / cap) * 100, sublabel: `${r.trades} trades · ${rs(r.net_inr)}`,
    badge: r.pf != null && r.trades >= 10 ? { text: `PF ${pf(r.pf)}`, tone: r.pf >= 1 ? "gain" : "loss" } : undefined,
  }));
  const diag = Object.entries(an.diagnoses || {}).filter(([, v]) => Array.isArray(v) && v.length) as [string, Any[]][];
  const sideKey = (k: string) => (k === "1" || k === "long" ? "Long" : k === "-1" || k === "short" ? "Short" : k);
  return (
    <Status loading={loading && !data} error={error}>
      <div className="wmi-tiles">
        <Tile k="Desk trades" v={n0(s.trades)} s={`${n0(s.wins)} won · ${n0(s.losses)} lost · ${s.win_rate == null ? "—" : `${n0(s.win_rate, 1)}%`}`} />
        <Tile k="Net P&L" v={<span className={tone(s.net_inr)}>{rs(s.net_inr)}</span>} s={`${pc(s.return_pct, 3)} on ${rs(cap, false)}`} />
        <Tile k="Profit factor" v={pf(s.pf)} s={`expectancy ${rr(s.expectancy_r)} a trade`} />
        <Tile k="Average win / loss" v={`${rs(s.avg_win_inr, false)} / ${rs(-(s.avg_loss_inr || 0))}`} s={`reward : risk ${s.rr == null ? "—" : n0(s.rr, 2)}`} />
        <Tile k="Max drawdown" v={<span className={tone(s.max_dd_pct)}>{pc(s.max_dd_pct)}</span>} s={`streaks: ${n0(s.max_wins)} wins, ${n0(s.max_losses)} losses`} />
        <Tile k="Long vs short" v={`${n0(s.long_trades)} / ${n0(s.short_trades)}`} s={<><span className={tone(s.long_net)}>{rs(s.long_net)}</span> / <span className={tone(s.short_net)}>{rs(s.short_net)}</span></>} />
        <Tile k="Execution" v={s.maker_share == null ? "—" : `${n0(s.maker_share * 100, 0)}% maker`} s={`taker slippage ${n0(s.avg_slip_bp, 2)} bp · hold ${n0(s.avg_hold_min, 0)} min`} />
        <Tile k="Charges and funding" v={rs(s.charges_inr, false)} s={`funding ${rs(s.funding_inr)}`} />
      </div>
      <Card title="Desk equity" foot="Five-minute snapshots: closed trades plus open positions marked at the live price.">
        <LabLine pts={eq.map((p) => ({ t: p.t, v: p.equity }))} fmt={(v) => rs(v, false)} label="desk equity" />
      </Card>
      <div className="wmi-grid2">
        <Card title="Cumulative return % (closed trades)"><LabLine pts={ret} fmt={(v) => pc(v, 3)} zero label="cumulative return" /></Card>
        <Card title="Drawdown from the peak"><LabLine pts={dd} fmt={(v) => pc(v, 2)} area color="var(--loss)" label="drawdown" /></Card>
      </div>
      <div className="wmi-row">
        <Seg value={basis} options={[["desk", "Desk trades"], ["records", "All strategy records"]]} onChange={setBasis} />
        <span className="wmi-muted">Breakdowns and the comparison below: {basis === "desk" ? "the desk's trades" : "every strategy record's trades"}.</span>
      </div>
      <Card title="Strategy comparison" foot={`Net P&L as a return on ${rs(cap, false)}; PF shown from 10 trades. Click a strategy for its rules and record.`}>
        <div className="wmi-pad"><RankedBars rows={cmp} unit="%" labelWidth={130} maxRows={60} onSelect={open} emptyNote="No closed trade yet" /></div>
      </Card>
      <div className="lab-grid-wide">
        <Card title="Long vs short"><Breakdown rows={src.by_side} label="each side" first="Side" fmtKey={sideKey} /></Card>
        <Card title="By market condition (regime at entry)"><Breakdown rows={src.by_regime} label="each regime" first="Regime" /></Card>
        <Card title="By timeframe"><Breakdown rows={src.by_tf} label="each timeframe" first="Timeframe" fmtKey={(k) => k} /></Card>
        <Card title="By exit reason"><Breakdown rows={src.by_reason} label="each exit" first="Exit" /></Card>
      </div>
      <Card title="By category"><Breakdown rows={src.by_cat} label="each category" first="Category" fmtKey={(k) => CAT_LABEL[k] || words(k)} /></Card>
      {diag.length > 0 && (
        <Card title="Underperformance diagnoses (strategy records)" foot="What the engine found in each record's trades. A flagged record gets an improvement VERSION beside it from the research watcher; the original keeps running unchanged.">
          <div className="wmi-scroll">
            <table className="wmi-table">
              <thead><tr><th className="l">Strategy</th><th className="l">Finding</th></tr></thead>
              <tbody>{diag.map(([k, v]) => (
                <tr key={k}><td className="l"><button className="wmi-link" onClick={() => open(k)}>{k}</button></td>
                  <td className="l wmi-note">{v.map((x: Any) => <div key={x.code}><Badge tone="warn">{words(x.code)}</Badge> {x.msg}</div>)}</td></tr>
              ))}</tbody>
            </table>
          </div>
        </Card>
      )}
    </Status>
  );
}

// ================================================================================================ Risk
function Meter({ k, used, limit, fmt, s }: { k: string; used: number; limit: number; fmt: (v: number) => string; s?: string }) {
  const f = limit > 0 ? Math.min(1, Math.max(0, used / limit)) : 0;
  return (
    <div className="wmi-tile">
      <span className="wmi-k">{k}</span>
      <span className="wmi-v" style={{ fontSize: 17 }}>{fmt(used)} <span className="wmi-muted" style={{ fontSize: 12 }}>of {fmt(limit)}</span></span>
      <div className="lab-meter" role="meter" aria-valuenow={Math.round(f * 100)} aria-valuemin={0} aria-valuemax={100} aria-label={k}>
        <i className={f >= 1 ? "loss" : f >= 0.7 ? "warn" : ""} style={{ width: `${f * 100}%` }} /></div>
      {s && <span className="wmi-s">{s}</span>}
    </div>
  );
}

export function RiskTab({ writeKey }: { writeKey: string }) {
  const { data, error, loading, reload } = usePoll(() => lab("/risk"), 10000);
  const w = useWrite(writeKey, reload);
  const d: Any = data?.desk || {};
  const st: Any = data?.settings || {};
  const rk: Any = d.risk || {};
  const eq = Number(d.equity || 0);
  const peak = Number(d.peak || eq || 1);
  const dayOpen = Number(d.day_open || eq || 1);
  const cool = Object.entries(rk.cool || {}).filter(([, t]) => Number(t) > now()) as [string, number][];
  const send = (cmd: string, body: Any, ok: string, ask: string) => { if (window.confirm(ask)) w.run(() => labPost("/command", { cmd, ...body }, writeKey), ok); };
  return (
    <Status loading={loading && !data} error={error}>
      {!d.capital ? <p className="wmi-muted wmi-pad">The engine has not reported the desk yet.</p> : (
        <>
          <div className="wmi-tiles">
            <Meter k="Daily loss" used={Math.max(0, -(d.day_pnl || 0))} limit={(dayOpen * (st.daily_loss_pct || 0)) / 100} fmt={(v) => rs(v, false)}
              s={`${pc(st.daily_loss_pct, 1).replace("+", "")} of the day's opening ${rs(dayOpen, false)}; IST day`} />
            <Meter k="Drawdown from peak" used={Math.max(0, ((peak - eq) / peak) * 100)} limit={st.max_dd_pct || 0} fmt={(v) => `${v.toFixed(2)}%`}
              s={`peak ${rs(peak, false)} · equity ${rs(eq, false)}`} />
            <Meter k="Open risk" used={eq ? ((d.open_risk || 0) / eq) * 100 : 0} limit={st.max_open_risk_pct || 0} fmt={(v) => `${v.toFixed(2)}%`}
              s={`${rs(d.open_risk, false)} to the stops`} />
            <Meter k="Positions" used={d.positions || 0} limit={st.max_positions || 0} fmt={(v) => n0(v)} s={`max ${n0(st.max_same_direction)} in one direction`} />
            <Meter k="Margin used" used={eq ? ((d.margin || 0) / eq) * 100 : 0} limit={100} fmt={(v) => `${v.toFixed(1)}%`} s={`${rs(d.margin, false)} at up to ${n0(st.leverage, 0)}x`} />
          </div>
          <div className="wmi-grid2">
            <Card title="Desk state" foot="A daily-loss halt lifts at the next IST day; a drawdown halt stays until the owner resumes; streak pauses expire on their own.">
              <div className="wmi-pad">
                <dl className="wmi-kv">
                  <div><dt>Master switch</dt><dd>{st.master_on ? <Badge tone="on">ON</Badge> : <Badge tone="loss">OFF - no new entries</Badge>}</dd></div>
                  <div><dt>Daily loss halt</dt><dd>{rk.daily_halt ? <Badge tone="warn">halted for {String(rk.daily_halt)}</Badge> : "no"}</dd></div>
                  <div><dt>Drawdown halt</dt><dd>{rk.dd_halt ? <Badge tone="loss">since {t2(rk.dd_halt.t)} at {rs(rk.dd_halt.equity, false)}</Badge> : "no"}</dd></div>
                  <div><dt>Desk pause</dt><dd>{Number(rk.pause_until) > now() ? `until ${t2(rk.pause_until)} IST (losses in a row)` : "no"}</dd></div>
                  <div><dt>Desk losing streak</dt><dd>{n0(rk.streak)} (pause at {n0(st.loss_streak)})</dd></div>
                  <div><dt>Strategies cooling down</dt><dd>{cool.length ? cool.map(([k, t]) => <Badge key={k} tone="warn">{k} until {t2(t, false)}</Badge>) : "none"}</dd></div>
                  <div><dt>Equity</dt><dd>{rs(eq, false)} = {rs(d.capital, false)} {rs(d.realised)} realised {rs(d.unrealised)} open</dd></div>
                  <div><dt>Live data</dt><dd>{data?.health?.live ? <Badge tone="on">live</Badge> : <><Badge tone="warn">entries paused</Badge> {(data?.health?.why || []).join("; ")}</>}</dd></div>
                </dl>
              </div>
            </Card>
            <Card title="Emergency controls" foot="Paper positions only. Each command is written for the engine, which runs it within a few seconds; the result appears below. Needs the module's write key.">
              <div className="wmi-pad wmi-stack">
                <div className="wmi-row">
                  <button className="wmi-btn danger" disabled={w.busy} onClick={() => send("close_all", { scope: "desk" }, "Emergency close sent.", "Close every open desk position and cancel resting desk orders at the live price?")}>Close all desk positions</button>
                  <button className="wmi-btn danger" disabled={w.busy} onClick={() => send("close_all", { scope: "all" }, "Close-all sent.", "Close EVERY paper position (desk and all strategy records)?")}>Close every paper position</button>
                  <button className="wmi-btn" disabled={w.busy} onClick={() => send("resume", {}, "Resume sent.", "Lift the drawdown halt, the daily halt and the desk pause, and restart the peak from the current equity?")}>Resume the desk</button>
                </div>
                {w.note}
                <div className="wmi-scroll">
                  <table className="wmi-table">
                    <thead><tr><th className="l">Sent</th><th className="l">Command</th><th className="l">Status</th><th className="l">Result</th></tr></thead>
                    <tbody>{(data?.commands || []).map((c: Any) => (
                      <tr key={c._id}><td className="l">{t2(c.t)}</td><td className="l">{words(c.cmd)}{c.scope ? ` (${c.scope})` : ""}</td>
                        <td className="l"><Badge tone={c.status === "done" ? "on" : "warn"}>{c.status}</Badge></td><td className="l wmi-note">{c.result || ""}</td></tr>
                    ))}{!(data?.commands || []).length && <tr><td className="l wmi-muted" colSpan={4}>No command sent yet.</td></tr>}</tbody>
                  </table>
                </div>
              </div>
            </Card>
          </div>
          <div className="wmi-grid2">
            <Card title="Risk limits in force">
              <div className="wmi-pad">
                <dl className="wmi-kv">
                  <div><dt>Risk a trade</dt><dd>{n0(st.risk_pct, 2)}% of the desk&apos;s current equity</dd></div>
                  <div><dt>Daily loss stop</dt><dd>{n0(st.daily_loss_pct, 2)}% of the day&apos;s opening equity</dd></div>
                  <div><dt>Positions</dt><dd>at most {n0(st.max_positions)} together, {n0(st.max_same_direction)} in one direction (correlated BTC exposure)</dd></div>
                  <div><dt>Open risk</dt><dd>at most {n0(st.max_open_risk_pct, 2)}% of equity to all stops together</dd></div>
                  <div><dt>Drawdown halt</dt><dd>{n0(st.max_dd_pct, 1)}% below the equity peak</dd></div>
                  <div><dt>Cooldown</dt><dd>{n0(st.loss_streak)} desk losses in a row: that strategy pauses {n0(st.cooldown_min)} min; the desk&apos;s own {n0(st.loss_streak)} in a row pause it {n0(st.desk_streak_pause_min)} min</dd></div>
                  <div><dt>Costs guard</dt><dd>skip a trade whose round-trip costs exceed {n0(st.max_cost_r, 2)}R</dd></div>
                  <div><dt>Spread guard</dt><dd>no entry above {n0(st.max_spread_bp, 1)} bp spread</dd></div>
                  <div><dt>Release blackout</dt><dd>{n0(st.event_blackout_min)} min around scheduled FOMC / CPI releases</dd></div>
                  <div><dt>Leverage</dt><dd>up to {n0(st.leverage, 1)}x, lowered so every stop sits well inside the liquidation price</dd></div>
                  <div><dt>Duplicates</dt><dd>one desk position per strategy; no opposite position while one is open</dd></div>
                </dl>
              </div>
            </Card>
            <Card title="Risk events">
              <div className="wmi-scroll" style={{ maxHeight: 380 }}>
                <table className="wmi-table">
                  <thead><tr><th className="l">Time</th><th className="l">Event</th><th className="l">Detail</th></tr></thead>
                  <tbody>{(rk.events || []).slice().reverse().map((e: Any, i: number) => (
                    <tr key={i}><td className="l">{t2(e.t)}</td><td className="l"><Badge tone="warn">{words(e.kind)}</Badge></td><td className="l wmi-note">{e.msg}</td></tr>
                  ))}{!(rk.events || []).length && <tr><td className="l wmi-muted" colSpan={3}>No risk event yet.</td></tr>}</tbody>
                </table>
              </div>
            </Card>
          </div>
          <Card title={`Paper broker self-checks: ${data?.broker_ok ? "all pass" : data?.broker_ok === false ? "a check FAILS" : "not run yet"}`}
            foot="Run by the engine at every start on fixed order books and prints: fills, stops, targets, partials, breakeven, trailing, funding, liquidation, fees and GST.">
            <div className="wmi-scroll" style={{ maxHeight: 340 }}>
              <table className="wmi-table">
                <thead><tr><th className="l">Check</th><th className="l">Result</th><th className="l">Detail</th></tr></thead>
                <tbody>{(data?.broker_checks || []).map((c: Any, i: number) => (
                  <tr key={i}><td className="l">{c.check}</td><td className="l"><Badge tone={c.ok ? "on" : "loss"}>{c.ok ? "pass" : "FAIL"}</Badge></td><td className="l wmi-note">{String(c.detail ?? "").replace(/(\d+\.\d{2})\d{3,}/g, "$1")}</td></tr>
                ))}</tbody>
              </table>
            </div>
          </Card>
        </>
      )}
    </Status>
  );
}

// ================================================================================================ Logs
export function LogsTab() {
  const [view, setView] = useState<"logs" | "orders">("logs");
  const [level, setLevel] = useState<"" | "info" | "warn" | "error">("");
  const [draft, setDraft] = useState("");
  const [q, setQ] = useState("");
  const logs = usePoll(() => lab(`/logs?limit=500${level ? `&level=${level}` : ""}${q ? `&q=${enc(q)}` : ""}`), 20000, [level, q]);
  const orders = usePoll(() => lab("/orders?limit=400"), 30000);
  return (
    <>
      <div className="wmi-row">
        <Seg value={view} options={[["logs", "Engine log"], ["orders", "Desk order log"]]} onChange={setView} />
        {view === "logs" && <Seg value={level} options={[["", "All"], ["info", "Info"], ["warn", "Warnings"], ["error", "Errors"]]} onChange={setLevel} />}
        {view === "logs" && (
          <form className="wmi-row" onSubmit={(e) => { e.preventDefault(); setQ(draft.trim()); }}>
            <input className="wmi-input" style={{ flex: "0 1 240px" }} value={draft} onChange={(e) => setDraft(e.target.value)} placeholder="search the log" aria-label="search the log" />
            <button className="wmi-btn">Search</button>
          </form>
        )}
      </div>
      {view === "logs" ? (
        <Status loading={logs.loading && !logs.data} error={logs.error}>
          <Card title="Engine log" foot="Kept 14 days. Entries, exits, skipped signals worth noting, data reconnects, funding settlements, risk events and errors.">
            <div className="wmi-scroll" style={{ maxHeight: 640 }}>
              <table className="wmi-table">
                <thead><tr><th className="l">Time (IST)</th><th className="l">Level</th><th className="l">Book</th><th className="l">Message</th></tr></thead>
                <tbody>{(logs.data?.logs || []).map((l: Any, i: number) => (
                  <tr key={i}><td className="l">{t2(l.t)}:{String(Math.floor((l.t || 0) % 60)).padStart(2, "0")}</td>
                    <td className="l"><Badge tone={l.level === "error" ? "loss" : l.level === "warn" ? "warn" : "muted"}>{l.level}</Badge></td>
                    <td className="l">{l.book ? bookName(l.book) : ""}</td><td className="l wmi-note">{l.msg}</td></tr>
                ))}{!(logs.data?.logs || []).length && <tr><td className="l wmi-muted" colSpan={4}>Nothing logged{q || level ? " for this filter" : ""}.</td></tr>}</tbody>
              </table>
            </div>
          </Card>
        </Status>
      ) : (
        <Status loading={orders.loading && !orders.data} error={orders.error}>
          <Card title="Desk order log" foot="Every simulated order of the Rs 10 lakh desk: entries (market or post-only limit), stops, targets, partials, cancels. Simulated against Delta India's live book; nothing is sent to any exchange.">
            <div className="wmi-scroll" style={{ maxHeight: 640 }}>
              <table className="wmi-table">
                <thead><tr><th className="l">Time (IST)</th><th className="l">Strategy</th><th className="l">Type</th><th className="l">Side</th><th>Contracts</th><th>Price</th><th className="l">Status</th><th className="l">Note</th></tr></thead>
                <tbody>{(orders.data?.orders || []).map((o: Any) => (
                  <tr key={o._id}><td className="l">{t2(o.t)}</td><td className="l">{o.key}</td><td className="l">{o.type}</td>
                    <td className="l"><Side side={o.side === "buy" ? 1 : -1} /> {o.side}</td><td>{n0(o.qty)}</td><td>{px(o.px)}</td>
                    <td className="l"><Badge tone={o.status === "filled" ? "on" : o.status === "open" ? "soft" : "muted"}>{o.status}</Badge></td>
                    <td className="l wmi-note">{o.note}</td></tr>
                ))}{!(orders.data?.orders || []).length && <tr><td className="l wmi-muted" colSpan={8}>No desk order yet.</td></tr>}</tbody>
              </table>
            </div>
          </Card>
        </Status>
      )}
    </>
  );
}

// ================================================================================================ Settings
const FIELDS: [string, string, string][] = [
  ["risk_pct", "Risk a trade (% of equity)", "0.5% by default; contracts = risk / stop distance"],
  ["daily_loss_pct", "Daily loss limit (%)", "the desk stops opening for the rest of the IST day"],
  ["max_positions", "Maximum open positions", "on the desk at once"],
  ["max_open_risk_pct", "Maximum combined open risk (%)", "all desk stops together"],
  ["max_dd_pct", "Maximum drawdown (%)", "from the equity peak: halts the desk until you resume it"],
  ["loss_streak", "Losses in a row before a cooldown", "per strategy on the desk, and the desk as a whole"],
  ["cooldown_min", "Strategy cooldown (minutes)", "after that many desk losses in a row"],
  ["desk_streak_pause_min", "Desk pause (minutes)", "after the desk's own losses in a row"],
  ["max_same_direction", "Positions in one direction", "correlated exposure: every position is BTC"],
  ["leverage", "Leverage (x)", "margin only; lowered automatically so stops sit inside liquidation"],
  ["max_cost_r", "Cost guard (R)", "skip a trade whose round-trip costs exceed this share of its risk"],
  ["max_spread_bp", "Maximum spread (bp)", "no entry while the spread is wider"],
  ["event_blackout_min", "Release blackout (minutes)", "before and after scheduled FOMC / CPI releases"],
  ["usd_inr_fixed", "Fixed USD/INR (blank = market rate)", "enter Delta India's platform rate to use it instead"],
];

export function SettingsTab({ writeKey, setKey }: { writeKey: string; setKey: (k: string, remember: boolean) => void }) {
  const { data, error, loading, reload } = usePoll(() => lab("/settings"), 0);
  const w = useWrite(writeKey, reload);
  const v: Any = data?.values || {};
  const lim: Any = data?.limits || {};
  const facts: Any = data?.facts || {};
  const [draft, setDraft] = useState<Record<string, string>>({});
  useEffect(() => {
    if (!data) return;
    const d: Record<string, string> = {};
    for (const [k] of FIELDS) d[k] = data.values?.[k] == null ? "" : String(data.values[k]);
    setDraft(d);
  }, [data]);
  const changed = FIELDS.filter(([k]) => (draft[k] ?? "") !== (v[k] == null ? "" : String(v[k])));
  const save = () => {
    const values: Any = {};
    for (const [k] of changed) values[k] = draft[k] === "" ? null : Number(draft[k]);
    w.run(() => labPost("/settings", { values }, writeKey), "Saved.");
  };
  const flip = (k: string, label: string) => w.run(() => labPost("/settings", { values: { [k]: !v[k] } }, writeKey), `${label} switched ${v[k] ? "OFF" : "ON"}.`);
  return (
    <Status loading={loading && !data} error={error}>
      <Card title="Write key" foot="Reads are open; every change needs the module's write key (the same as Jobs & Settings). It stays in this tab's memory, or this browser session if ticked, and is sent only to this app's backend. Every change is audited.">
        <div className="wmi-pad"><KeyBox writeKey={writeKey} setKey={setKey} /></div>
      </Card>
      {w.note}
      <div className="wmi-grid2">
        <Card title="Switches">
          <div className="wmi-pad wmi-stack">
            <div className="wmi-row"><b style={{ minWidth: 200 }}>Master switch (desk entries)</b>
              <Badge tone={v.master_on ? "on" : "loss"}>{v.master_on ? "ON" : "OFF"}</Badge>
              <button className={`wmi-btn${v.master_on ? " danger" : " on"}`} disabled={w.busy} onClick={() => flip("master_on", "Master")}>{v.master_on ? "Switch OFF" : "Switch ON"}</button>
              <span className="wmi-muted">OFF: no new entries anywhere; open positions are still managed to their exits.</span></div>
            <div className="wmi-row"><b style={{ minWidth: 200 }}>Strategy records</b>
              <Badge tone={v.records_on ? "on" : "muted"}>{v.records_on ? "ON" : "OFF"}</Badge>
              <button className="wmi-btn" disabled={w.busy} onClick={() => flip("records_on", "Strategy records")}>{v.records_on ? "Switch OFF" : "Switch ON"}</button>
              <span className="wmi-muted">each strategy&apos;s own forward record keeps trading its signals.</span></div>
            <div className="wmi-row"><b style={{ minWidth: 200 }}>Desk skips flagged strategies</b>
              <Badge tone={v.desk_skip_flagged ? "on" : "muted"}>{v.desk_skip_flagged ? "ON" : "OFF"}</Badge>
              <button className="wmi-btn" disabled={w.busy} onClick={() => flip("desk_skip_flagged", "Skip flagged")}>{v.desk_skip_flagged ? "Switch OFF" : "Switch ON"}</button>
              <span className="wmi-muted">flag: {n0(facts.flag_min_trades)}+ trades and profit factor under {n0(facts.flag_max_pf, 2)}.</span></div>
            <div className="wmi-row"><b style={{ minWidth: 200 }}>Real-money trading</b><Badge tone="loss">DISABLED</Badge>
              <span className="wmi-muted">the lab has no order code and no exchange credentials; it can only simulate.</span></div>
            <div className="wmi-row"><b style={{ minWidth: 200 }}>Paper capital</b><span>{rs(v.capital_inr, false)}</span>
              <span className="wmi-muted">the desk&apos;s dedicated paper capital; each strategy record uses the same amount, notionally.</span></div>
          </div>
        </Card>
        <Card title="Instrument and costs" foot="Delta Exchange India's BTCUSD perpetual: 0.001 BTC a contract, settled in USD; fees from Delta India's published schedule, 18% GST on fees; P&L converted to rupees.">
          <div className="wmi-pad">
            <dl className="wmi-kv">
              <div><dt>Instrument</dt><dd>{facts.symbol} perpetual, Delta Exchange India</dd></div>
              <div><dt>Contract</dt><dd>{n0(facts.contract_btc, 3)} BTC · tick {n0(facts.tick, 1)}</dd></div>
              <div><dt>Taker / maker fee</dt><dd>{n0((facts.taker_fee || 0) * 100, 3)}% / {n0((facts.maker_fee || 0) * 100, 3)}% of notional</dd></div>
              <div><dt>GST</dt><dd>{n0((facts.gst || 0) * 100, 0)}% on fees</dd></div>
              <div><dt>Funding</dt><dd>every 8 h at {(facts.funding_hours_utc || []).map((h: number) => `${String(h).padStart(2, "0")}:00`).join(", ")} UTC</dd></div>
              <div><dt>Maintenance margin</dt><dd>{n0((facts.maint_margin || 0) * 100, 2)}%</dd></div>
            </dl>
          </div>
        </Card>
      </div>
      <Card title="Risk settings" right={<span className="wmi-row">
        {changed.length > 0 && <span className="wmi-muted">{changed.length} changed</span>}
        <button className="wmi-btn" disabled={!changed.length} onClick={() => reload()}>Undo</button>
        <button className="wmi-btn on" disabled={!changed.length || w.busy} onClick={save}>Save</button></span>}
        foot="Values outside a setting's range are clamped by the server. The engine applies a change within 10 seconds; open positions keep the stops they were opened with.">
        <div className="wmi-pad lab-set">
          {FIELDS.map(([k, label, help]) => (
            <label key={k}>
              <span>{label}</span>
              <input type="number" step="any" value={draft[k] ?? ""} onChange={(e) => setDraft((d) => ({ ...d, [k]: e.target.value }))}
                placeholder={k === "usd_inr_fixed" ? "market rate" : ""} />
              <small>{help}{lim[k] ? ` · ${lim[k][0]} to ${lim[k][1]}` : ""} · default {data?.defaults?.[k] == null ? "market" : String(data.defaults[k])}</small>
            </label>
          ))}
        </div>
      </Card>
      <Card title="Change history">
        <div className="wmi-scroll">
          <table className="wmi-table">
            <thead><tr><th className="l">When (IST)</th><th className="l">Changed</th></tr></thead>
            <tbody>{(data?.history || []).slice().reverse().map((h: Any, i: number) => (
              <tr key={i}><td className="l">{t2(h.t)}</td><td className="l wmi-note">{Object.entries(h.changed || {}).map(([k, x]) => `${k} = ${x}`).join(", ") || "no change"}</td></tr>
            ))}{!(data?.history || []).length && <tr><td className="l wmi-muted" colSpan={2}>The defaults are in force; nothing changed yet.</td></tr>}</tbody>
          </table>
        </div>
      </Card>
    </Status>
  );
}
