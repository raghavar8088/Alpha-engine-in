"use client";
// News-Based Intraday Trading -> Rejected Signals: setups that had qualifying news and were refused - by a strategy
// rule, a data-quality check or a risk limit - each with its exact reasons. What the stock did afterwards is measured
// after the session and shown in its own, clearly marked columns: it is hypothetical and never part of any account.
import { useMemo, useState } from "react";
import {
  type Any, STATUS_WORD, catWord, getRejections, num, pct, price, statusClass, tIST, todayIST, usePoll,
} from "../../lib/newsIntraday";
import { Checks, Drawer, Empty, ErrorLine, ExportButtons, Pill, Th, cells, useSort } from "./NitBits";
import { exportTable, exportWorkbook } from "./nitExport";

const CODES = ["REJECTED", "RISK_LIMIT", "PRICE_OVEREXTENDED", "INSUFFICIENT_VOLUME", "DATA_UNAVAILABLE"];
const sideWord = (s: unknown) => (s === 1 || s === "BUY" ? "Long" : s === -1 || s === "SELL" ? "Short" : "—");

export const REJECTION_HEAD = ["Session", "Strategy", "Symbol", "Category", "Direction", "Decision", "Reasons", "News score", "Technical score",
  "Failed conditions", "Times seen", "First seen (IST)", "Last seen (IST)", "Price at refusal",
  "HYPOTHETICAL: move after 15 min %", "HYPOTHETICAL: after 30 min %", "HYPOTHETICAL: after 60 min %", "HYPOTHETICAL: to the close %",
  "HYPOTHETICAL: best move %", "HYPOTHETICAL: worst move %"];
export const rejectionRow = (r: Any) => cells([r.session, r.strategy_id, r.symbol, r.category, sideWord(r.side), r.label ?? r.code,
  (r.reasons ?? []).join("; "), r.news_score, r.tech_score, ((r.checks ?? []) as Any[]).map((c) => `${c.name} (${c.status})`).join("; "),
  r.count, tIST(r.first_seen), tIST(r.last_seen), r.price_at_reject, r.after?.m15, r.after?.m30, r.after?.m60, r.after?.eod,
  r.after?.max_favourable_pct, r.after?.max_adverse_pct]);
const SIGNAL_HEAD = ["Decided (IST)", "Strategy", "Symbol", "Direction", "Status", "Reason", "News score", "Technical score", "Level", "Stop"];
const signalRow = (s: Any) => cells([tIST(s.decided_at), s.strategy_id, s.symbol, sideWord(s.side), s.status, s.reject_reason,
  s.news_score, s.tech_score, s.level, s.stop]);

export default function NitRejections({ strategyIds }: { strategyIds: string[] }) {
  const [day, setDay] = useState(todayIST());
  const [strategy, setStrategy] = useState("");
  const [code, setCode] = useState("");
  const [symbol, setSymbol] = useState("");
  const [sym, setSym] = useState("");
  const [open, setOpen] = useState<Any | null>(null);
  const live = day === todayIST();
  const rj = usePoll(() => getRejections({ day, strategy, code, symbol: sym, limit: 2000 }), live ? 30000 : 0, [day, strategy, code, sym]);
  const rows = useMemo(() => (rj.data?.items ?? []) as Any[], [rj.data]);
  const refused = (rj.data?.signals_refused_at_fill ?? []) as Any[];
  const counts = (rj.data?.counts ?? {}) as Record<string, number>;
  const get = (r: Any, k: string) => (k.startsWith("after.") ? r.after?.[k.slice(6)] : r[k]);
  const { sorted, sort, click } = useSort(rows, get, { key: "last_seen", desc: true });
  const measured = rows.filter((r) => r.after).length;

  const exportAll = (fmt: "csv" | "xlsx") => {
    const name = `news-intraday-rejected-signals-${day || "all-days"}`;
    if (fmt === "csv") exportTable("csv", name, "Rejected signals", REJECTION_HEAD, sorted.map(rejectionRow));
    else exportWorkbook(name, [
      { name: "Rejected setups", head: REJECTION_HEAD, rows: sorted.map(rejectionRow) },
      { name: "Refused at the fill", head: SIGNAL_HEAD, rows: refused.map(signalRow) },
    ]);
  };

  return (
    <section className="panel">
      <div className="head">
        <div>
          <h2>Rejected signals <span className="tag">{live ? "today · refreshed every 30 s" : day ? `session ${day}` : "all sessions"}</span></h2>
          <p>
            Setups with qualifying news that a strategy refused, and why - a failed rule, missing or stale data, or a risk limit. One row per
            strategy, stock, news and reason; “times seen” counts the 5-minute scans that gave the same answer. The columns on the right,
            measured after the session, show what the stock did afterwards: hypothetical, before costs, never added to any account.
          </p>
        </div>
        <ExportButtons label="rejected signals" make={exportAll} />
      </div>
      <div className="filters">
        <label>Session<input type="date" value={day} onChange={(e) => setDay(e.target.value)} /></label>
        <label className="inline"><input type="checkbox" checked={!day} onChange={(e) => setDay(e.target.checked ? "" : todayIST())} />All sessions</label>
        <label>Strategy<select value={strategy} onChange={(e) => setStrategy(e.target.value)}><option value="">All</option>{strategyIds.map((s) => <option key={s} value={s}>{s}</option>)}</select></label>
        <label>Reason<select value={code} onChange={(e) => setCode(e.target.value)}><option value="">All</option>{CODES.map((c) => <option key={c} value={c}>{STATUS_WORD[c] ?? c}</option>)}</select></label>
        <label>Stock<input value={symbol} onChange={(e) => setSymbol(e.target.value)} onBlur={() => setSym(symbol.trim().toUpperCase())}
          onKeyDown={(e) => { if (e.key === "Enter") setSym(symbol.trim().toUpperCase()); }} placeholder="e.g. TCS" style={{ width: 110 }} /></label>
      </div>
      <ErrorLine error={rj.error} onRetry={rj.reload} />
      {Object.keys(counts).length > 0 && (
        <div className="funnel">
          {Object.entries(counts).sort((a, b) => b[1] - a[1]).map(([c, n]) => (
            <button key={c} type="button" className="btn" onClick={() => setCode(code === c ? "" : c)} aria-pressed={code === c}>
              <b>{n}</b>{STATUS_WORD[c] ?? c}
            </button>
          ))}
        </div>
      )}
      {!rj.data && !rj.error ? <Empty>Loading…</Empty>
        : rows.length === 0 ? <Empty>{`No refused setup${day ? ` in the session of ${day}` : ""} for these filters. A refusal is recorded only for news that qualified and reached a strategy’s checks.`}</Empty>
          : (
            <div className="scroll">
              <table>
                <thead>
                  <tr>
                    <Th k="last_seen" sort={sort} onSort={click} className="l">Last seen</Th>
                    <Th k="strategy_id" sort={sort} onSort={click} className="l">Strategy</Th>
                    <Th k="symbol" sort={sort} onSort={click} className="l">Stock</Th>
                    <Th k="category" sort={sort} onSort={click} className="l">News</Th>
                    <Th k="side" sort={sort} onSort={click} className="l">Direction</Th>
                    <Th k="code" sort={sort} onSort={click} className="l">Decision</Th>
                    <Th className="l">Exact reasons</Th>
                    <Th k="news_score" sort={sort} onSort={click}>News score</Th>
                    <Th k="tech_score" sort={sort} onSort={click}>Technical score</Th>
                    <Th k="count" sort={sort} onSort={click}>Times seen</Th>
                    <Th k="price_at_reject" sort={sort} onSort={click}>Price at refusal</Th>
                    <Th k="after.m30" sort={sort} onSort={click} className="hyp" title="Hypothetical: the move in the setup’s direction 30 minutes after the refusal, before costs">After 30 min*</Th>
                    <Th k="after.eod" sort={sort} onSort={click} className="hyp" title="Hypothetical: the move to the close">To the close*</Th>
                    <Th k="after.max_favourable_pct" sort={sort} onSort={click} className="hyp" title="Hypothetical: the best and worst move after the refusal">Best / worst*</Th>
                    <Th className="l">Conditions</Th>
                  </tr>
                </thead>
                <tbody>
                  {sorted.map((r) => (
                    <tr key={r._id}>
                      <td className="l mono">{tIST(r.last_seen)}</td>
                      <td className="l"><strong>{r.strategy_id}</strong></td>
                      <td className="l"><strong>{r.symbol}</strong></td>
                      <td className="l">{catWord(r.category)}</td>
                      <td className="l">{sideWord(r.side)}</td>
                      <td className="l"><Pill cls={statusClass(r.code)}>{r.label ?? STATUS_WORD[r.code] ?? r.code}</Pill></td>
                      <td className="l wrap">{(r.reasons ?? []).join("; ") || "—"}</td>
                      <td className="mono">{num(r.news_score, 1)}</td>
                      <td className="mono">{num(r.tech_score, 1)}</td>
                      <td className="mono">{num(r.count, 0)}</td>
                      <td className="mono">{price(r.price_at_reject)}</td>
                      <td className="mono hyp">{r.after ? pct(r.after.m30) : "…"}</td>
                      <td className="mono hyp">{r.after ? pct(r.after.eod) : "…"}</td>
                      <td className="mono hyp">{r.after ? `${pct(r.after.max_favourable_pct)} / ${pct(r.after.max_adverse_pct)}` : "…"}</td>
                      <td className="l"><button type="button" className="btn" onClick={() => setOpen(r)}>{`${(r.checks ?? []).length} not passed`}</button></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
      <p className="note">
        {`* Hypothetical, measured after the session from the refusal time, in the setup’s direction, before costs (${measured} of ${rows.length} measured so far; “…” = not measured yet). `}
        These columns are research only: they are never part of an account, a leaderboard or a live decision.
      </p>

      <div className="head" style={{ paddingTop: 4 }}>
        <div>
          <h2>Refused at the fill</h2>
          <p>Setups that confirmed and were queued, then refused when the paper fill was attempted - no fresh quote, a wide spread, the price ran away, the entry window closed, or a risk limit at the fill price.</p>
        </div>
      </div>
      {refused.length === 0 ? <Empty>None{day ? " in this session" : ""}.</Empty> : (
        <div className="scroll">
          <table>
            <thead><tr><Th className="l">Decided</Th><Th className="l">Strategy</Th><Th className="l">Stock</Th><Th className="l">Direction</Th><Th className="l">Status</Th><Th className="l">Reason</Th><Th>News</Th><Th>Technical</Th><Th>Level</Th><Th>Stop</Th></tr></thead>
            <tbody>{refused.map((s) => (
              <tr key={s._id}>
                <td className="l mono">{tIST(s.decided_at)}</td><td className="l">{s.strategy_id}</td><td className="l"><strong>{s.symbol}</strong></td>
                <td className="l">{sideWord(s.side)}</td><td className="l"><Pill cls="st-stop">{String(s.status).toUpperCase()}</Pill></td>
                <td className="l wrap">{s.reject_reason ?? (s.status === "duplicate" ? "the same entry already exists (one entry per strategy, stock, news, session and setup)" : "—")}</td>
                <td className="mono">{num(s.news_score, 1)}</td><td className="mono">{num(s.tech_score, 1)}</td>
                <td className="mono">{price(s.level)}</td><td className="mono">{price(s.stop)}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      )}
      {open && (
        <Drawer title={`${open.strategy_id} · ${open.symbol} · ${open.label ?? open.code}`} sub={`Session ${open.session} · seen ${open.count} time${open.count === 1 ? "" : "s"}, last at ${tIST(open.last_seen)} IST`} onClose={() => setOpen(null)}>
          <div className="section-title">Exact reasons</div>
          <ul style={{ margin: 0, paddingLeft: 18, fontSize: 12.5, lineHeight: 1.6 }}>{(open.reasons ?? []).map((x: string, i: number) => <li key={i}>{x}</li>)}</ul>
          <div className="section-title">Conditions that did not pass (the latest scan)</div>
          <Checks checks={open.checks ?? []} />
          <div className="section-title">Afterwards (hypothetical)</div>
          {open.after ? <dl className="kv">
            <dt>15 minutes</dt><dd className="mono">{pct(open.after.m15)}</dd>
            <dt>30 minutes</dt><dd className="mono">{pct(open.after.m30)}</dd>
            <dt>60 minutes</dt><dd className="mono">{pct(open.after.m60)}</dd>
            <dt>To the close</dt><dd className="mono">{pct(open.after.eod)}</dd>
            <dt>Best / worst</dt><dd className="mono">{pct(open.after.max_favourable_pct)} / {pct(open.after.max_adverse_pct)}</dd>
            <dt>Measured</dt><dd>{tIST(open.after.measured_at)} IST</dd>
          </dl> : <Empty>Measured after the session closes.</Empty>}
          <p className="muted" style={{ fontSize: 11.5 }}>What the stock did after the refusal, in the setup’s direction and before costs. Not a trade; never added to any account.</p>
        </Drawer>
      )}
    </section>
  );
}
