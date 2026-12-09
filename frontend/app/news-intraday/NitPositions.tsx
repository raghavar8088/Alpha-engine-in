"use client";
// News-Based Intraday Trading -> Open Positions: every PAPER position of the eight accounts that is still open (or whose
// square-off failed and waits for reconciliation), marked to the latest quote the engine read. Unrealized P&L is net of
// the charges it would cost to close now; nothing here is a broker position.
import { useMemo, useState } from "react";
import {
  type Any, exitWord, getPositions, inr, inrSigned, minutes, pct, price, tIST, tone, usePoll,
} from "../../lib/newsIntraday";
import { Empty, ErrorLine, ExportButtons, Pill, Th, cells, useSort } from "./NitBits";
import { exportTable } from "./nitExport";
import { TradeAnalysis } from "./NitTrades";

const side = (p: Any) => (p.side === "BUY" ? 1 : -1);
/** What the position would lose from the current price to its stop (0 when the stop is already past the price). */
export const riskToStop = (p: Any) => {
  const ltp = Number(p.ltp ?? p.entry_price);
  const stop = Number(p.stoploss);
  if (!Number.isFinite(ltp) || !Number.isFinite(stop)) return null;
  return Math.max(0, side(p) * (ltp - stop)) * Number(p.qty || 0);
};
/** Gross P&L from the entry if the stop is hit (negative = a loss; positive = the stop has moved into profit). */
export const pnlAtStop = (p: Any) => {
  const stop = Number(p.stoploss);
  return Number.isFinite(stop) ? side(p) * (stop - Number(p.entry_price)) * Number(p.qty || 0) : null;
};
const returnPct = (p: Any) => (p.capital_deployed ? (Number(p.unrealized_pnl || 0) / Number(p.capital_deployed)) * 100 : null);

function exitStatus(p: Any): { word: string; cls: string; detail: string } {
  if (p.status === "EXIT_FAILED") {
    return {
      word: "SQUARE-OFF FAILED", cls: "st-stop",
      detail: `${p.exit_failed_reason ?? "no fresh quote"} · after the 15:30 close it is settled at the worst price `
        + "between 15:10 and 15:30 (or NSE’s official close), never at an invented price; until then its account takes no new entries",
    };
  }
  const r = p.exit_rules ?? {};
  const moves = (p.stop_moves ?? []) as Any[];
  const last = moves.length ? moves[moves.length - 1] : null;
  const rules = [r.breakeven_r > 0 ? `break-even at +${r.breakeven_r}R` : null, r.trail_r > 0 ? `trailing from +${r.trail_r}R` : null]
    .filter(Boolean).join(", ");
  return {
    word: last ? (last.rule === "break-even" ? "OPEN · STOP AT BREAK-EVEN" : "OPEN · TRAILING") : "OPEN",
    cls: "st-go",
    detail: `stop, target and the 15:05 square-off are checked on every bar${rules ? ` · ${rules}` : ""}`,
  };
}

export const POSITION_HEAD = ["Position ID", "Strategy", "Symbol", "Company", "Direction", "Headline", "News URL", "Entry time (IST)",
  "Entry price", "Current price", "Price time (IST)", "Quantity", "Capital used", "Leverage", "Initial stop-loss", "Current stop-loss",
  "Target", "Current P&L (net of closing charges)", "Return %", "Holding (min)", "Risk remaining to stop", "P&L if stopped",
  "News score", "Technical score", "Status"];
const positionRow = (p: Any) => cells([p._id, p.strategy_id, p.symbol, p.company, p.direction, p.headline, p.news_url, tIST(p.opened_at),
  p.entry_price, p.ltp, tIST(p.ltp_at), p.qty, p.capital_deployed, p.leverage, p.initial_stoploss ?? p.stoploss, p.stoploss, p.target,
  p.unrealized_pnl, returnPct(p), p.holding_min, riskToStop(p), pnlAtStop(p), p.news_score, p.tech_score, p.status]);

export default function NitPositions({ strategyNames }: { strategyNames: Record<string, string> }) {
  const pos = usePoll(() => getPositions(), 10000, []);
  const [open, setOpen] = useState<string | null>(null);
  const [strategy, setStrategy] = useState("");
  const rows = useMemo(() => ((pos.data?.items ?? []) as Any[]).filter((p) => !strategy || p.strategy_id === strategy), [pos.data, strategy]);
  const get = (p: Any, k: string) => (k === "ret" ? returnPct(p) : k === "risk" ? riskToStop(p) : p[k]);
  const { sorted, sort, click } = useSort(rows, get, { key: "opened_at", desc: true });
  const totals = useMemo(() => ({
    pnl: rows.reduce((s, p) => s + Number(p.unrealized_pnl || 0), 0),
    capital: rows.reduce((s, p) => s + Number(p.capital_deployed || 0), 0),
    risk: rows.reduce((s, p) => s + (riskToStop(p) ?? 0), 0),
    failed: rows.filter((p) => p.status === "EXIT_FAILED").length,
  }), [rows]);
  const ids = Object.keys(strategyNames);

  return (
    <section className="panel">
      <div className="head">
        <div>
          <h2>Open positions <span className="tag">paper · refreshed every 10 s</span></h2>
          <p>
            Positions the eight paper accounts hold now. Current P&amp;L is marked to the latest quote the engine read and is
            already net of the charges it would cost to close. “Risk remaining” is what the position gives back if the price
            goes from here to its stop. Every position closes by 15:05 at the latest.
          </p>
        </div>
        <div className="ctrl">
          <label className="muted" style={{ fontSize: 12 }}>
            Strategy{" "}
            <select value={strategy} onChange={(e) => setStrategy(e.target.value)}>
              <option value="">All</option>
              {ids.map((id) => <option key={id} value={id}>{id}</option>)}
            </select>
          </label>
          <ExportButtons label="open positions" make={(fmt) => exportTable(fmt, "news-intraday-open-positions", "Open positions",
            POSITION_HEAD, sorted.map(positionRow))} />
        </div>
      </div>
      <ErrorLine error={pos.error} onRetry={pos.reload} />
      {rows.length > 0 && (
        <div className="funnel">
          <span><b>{rows.length}</b>open</span>
          <span><b className={tone(totals.pnl)}>{inrSigned(totals.pnl)}</b>current P&amp;L</span>
          <span><b>{inr(totals.capital)}</b>capital used</span>
          <span><b>{inr(totals.risk)}</b>risk remaining to the stops</span>
          {totals.failed > 0 && <span><b className="down">{totals.failed}</b>square-off failed</span>}
        </div>
      )}
      {!pos.data && !pos.error ? <Empty>Loading…</Empty>
        : rows.length === 0 ? <Empty>No open paper position{strategy ? ` for ${strategy}` : ""}. A position opens only when qualifying exchange news AND a technical confirmation line up within the entry window (09:15-14:30).</Empty>
          : (
            <div className="scroll">
              <table>
                <thead>
                  <tr>
                    <Th k="strategy_id" sort={sort} onSort={click} className="l">Strategy</Th>
                    <Th k="symbol" sort={sort} onSort={click} className="l">Stock</Th>
                    <Th k="side" sort={sort} onSort={click} className="l">Direction</Th>
                    <Th className="l">Related news</Th>
                    <Th k="opened_at" sort={sort} onSort={click}>Entry time</Th>
                    <Th k="entry_price" sort={sort} onSort={click}>Entry price</Th>
                    <Th k="ltp" sort={sort} onSort={click}>Current price</Th>
                    <Th k="qty" sort={sort} onSort={click}>Quantity</Th>
                    <Th k="capital_deployed" sort={sort} onSort={click}>Capital used</Th>
                    <Th k="stoploss" sort={sort} onSort={click}>Stop-loss</Th>
                    <Th k="target" sort={sort} onSort={click}>Target</Th>
                    <Th k="unrealized_pnl" sort={sort} onSort={click} title="Marked to the latest quote, net of the charges to close now">Current P&amp;L</Th>
                    <Th k="ret" sort={sort} onSort={click} title="Current P&L / capital used">Return %</Th>
                    <Th k="holding_min" sort={sort} onSort={click}>Holding</Th>
                    <Th k="risk" sort={sort} onSort={click} title="What the position gives back if the price goes from here to the stop">Risk remaining</Th>
                    <Th k="status" sort={sort} onSort={click} className="l">Exit status</Th>
                    <Th className="l">Details</Th>
                  </tr>
                </thead>
                <tbody>
                  {sorted.map((p) => {
                    const st = exitStatus(p);
                    const r = returnPct(p);
                    const atStop = pnlAtStop(p);
                    const moved = p.initial_stoploss !== undefined && p.initial_stoploss !== p.stoploss;
                    return (
                      <tr key={p._id}>
                        <td className="l"><strong>{p.strategy_id}</strong><small>{strategyNames[p.strategy_id] ?? ""}</small></td>
                        <td className="l"><strong>{p.symbol}</strong><small>{p.company ?? ""}</small></td>
                        <td className="l"><Pill cls={p.side === "BUY" ? "s-pos" : "s-neg"}>{p.side === "BUY" ? "LONG" : "SHORT"}</Pill>{p.leverage > 1 && <small>{p.leverage}x (verified)</small>}</td>
                        <td className="l wrap">
                          {p.news_url ? <a href={p.news_url} target="_blank" rel="noopener noreferrer">{p.headline ?? "filing"}</a> : (p.headline ?? "—")}
                          <small>news {p.news_score ?? "—"} · technical {p.tech_score ?? "—"} · {String(p.category ?? "").replaceAll("_", " ")}</small>
                        </td>
                        <td className="mono">{tIST(p.opened_at)}</td>
                        <td className="mono">{price(p.entry_price)}</td>
                        <td className="mono">{price(p.ltp)}<small>{tIST(p.ltp_at, false)}</small></td>
                        <td className="mono">{p.qty?.toLocaleString("en-IN")}</td>
                        <td className="mono">{inr(p.capital_deployed)}</td>
                        <td className="mono">{price(p.stoploss)}{moved && <small>from {price(p.initial_stoploss)}</small>}</td>
                        <td className="mono">{price(p.target)}</td>
                        <td className={`mono ${tone(p.unrealized_pnl)}`}><strong>{inrSigned(p.unrealized_pnl)}</strong></td>
                        <td className={`mono ${tone(r)}`}>{pct(r)}</td>
                        <td className="mono">{minutes(p.holding_min)}</td>
                        <td className="mono">{inr(riskToStop(p))}<small className={tone(atStop)}>{`at the stop ${inrSigned(atStop)} gross`}</small></td>
                        <td className="l wrap" style={{ minWidth: 220 }}><Pill cls={st.cls}>{st.word}</Pill><small>{st.detail}</small></td>
                        <td className="l"><button type="button" className="btn" onClick={() => setOpen(p._id)}>View</button></td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
      <p className="note">
        Exit order on every bar: stop-loss first, then target (a bar that touches both counts as the stop). Break-even and trailing
        stops move only from closed bars and only ever tighten. {exitWord("SQUARE_OFF")} closes anything left against a fresh quote;
        a position without a fresh quote by 15:10 is marked “square-off failed” and settled after the close - never at an invented price.
      </p>
      {open && <TradeAnalysis id={open} onClose={() => setOpen(null)} />}
    </section>
  );
}
