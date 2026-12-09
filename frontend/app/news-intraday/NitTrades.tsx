"use client";
// News-Based Intraday Trading -> Trade History: every CLOSED paper trade of the eight accounts, filtered on the server
// (so the page totals, the pages and the export all mean the same set), with "View Complete Trade Analysis": the
// news-to-trade story from the recorded data, every condition, the timestamps, the fills and the charges.
import { useMemo, useState } from "react";
import {
  type Any, EXIT_WORD, catWord, exitWord, fixed, getTrade, getTrades, inr, inrSigned, minutes, num, pct, price, rate, tIST,
  tone, usePoll,
} from "../../lib/newsIntraday";
import { Checks, Drawer, Empty, ErrorLine, ExportButtons, Pill, Th, showValue, useSort } from "./NitBits";
import { TRADE_HEAD, tradeRow } from "./NitLeaderboard";
import { exportTable } from "./nitExport";

const PAGE = 200;
const NEWS_MAX: Record<string, number> = { source: 15, materiality: 25, freshness: 15, clarity: 15, unexpected: 10, evidence: 10, corroboration: 10 };
const PART_WORD: Record<string, string> = {
  source: "Source reliability", materiality: "Materiality", freshness: "Freshness", clarity: "Clarity",
  unexpected: "Unexpectedness", evidence: "Evidence quality", corroboration: "Independent corroboration",
};
const CHARGE_WORD: Record<string, string> = {
  brokerage: "Brokerage", stt: "Securities transaction tax", exchange_txn: "Exchange transaction charge", sebi: "SEBI turnover fee",
  ipft: "IPFT", stamp_duty: "Stamp duty", gst: "GST", dp_charge: "DP charge",
};
const SNAP_WORD: Record<string, string> = {
  t: "Bar (IST)", o: "Open", h: "High", l: "Low", c: "Close", v: "Volume", vwap: "VWAP", ema9: "EMA 9", ema20: "EMA 20", ema50: "EMA 50",
  ema200: "EMA 200", rsi: "RSI (14)", macd_hist: "MACD histogram", adx: "ADX (14)", pdi: "+DI", mdi: "−DI", rvol: "Relative volume (day)",
  rvol_bar: "Relative volume (bar)", atr: "ATR (14)", or_high: "Opening-range high", or_low: "Opening-range low", gap_pct: "Gap %",
  ret_open_pct: "Move from the open %", st_dir: "Supertrend direction", trend15: "15-minute trend", pdh: "Previous day high", pdl: "Previous day low",
};

type F = {
  from: string; to: string; strategy: string; symbol: string; side: string; category: string; exit_reason: string;
  sector: string; sentiment: string; min_news: string; min_tech: string; outcome: string;
};
const EMPTY: F = { from: "", to: "", strategy: "", symbol: "", side: "", category: "", exit_reason: "", sector: "", sentiment: "", min_news: "", min_tech: "", outcome: "" };

export default function NitTrades({ strategyIds }: { strategyIds: string[] }) {
  const [form, setForm] = useState<F>(EMPTY);
  const [applied, setApplied] = useState<F>(EMPTY);
  const [page, setPage] = useState(0);
  const [open, setOpen] = useState<string | null>(null);
  const [exporting, setExporting] = useState(false);
  const query = useMemo(() => ({ ...applied, symbol: applied.symbol.trim().toUpperCase() }), [applied]);
  const tr = usePoll(() => getTrades({ ...query, limit: PAGE, skip: page * PAGE }), 60000, [JSON.stringify(query), page]);
  const rows = (tr.data?.items ?? []) as Any[];
  const total = Number(tr.data?.total ?? 0);
  const sums = tr.data?.sums ?? {};
  const get = (p: Any, k: string) => p[k];
  const { sorted, sort, click } = useSort(rows, get, null);
  const set = (k: keyof F) => (e: { target: { value: string } }) => setForm((f) => ({ ...f, [k]: e.target.value }));
  const apply = () => { setPage(0); setApplied(form); };
  const clear = () => { setPage(0); setForm(EMPTY); setApplied(EMPTY); };
  const exportAll = async (fmt: "csv" | "xlsx") => {
    setExporting(true);
    try {
      const all = await getTrades({ ...query, limit: 5000, full: true });
      exportTable(fmt, "news-intraday-trade-history", "Trade history", TRADE_HEAD, ((all.items ?? []) as Any[]).map(tradeRow));
    } finally {
      setExporting(false);
    }
  };

  return (
    <section className="panel">
      <div className="head">
        <div>
          <h2>Trade history <span className="tag">closed paper trades · newest first</span></h2>
          <p>
            Every closed trade with its news, its scores and its exit. Net P&amp;L is after the modelled Angel One intraday charges
            (brokerage, STT, exchange, SEBI, stamp duty, GST); slippage is already inside the fill prices, so it is counted once.
          </p>
        </div>
        <ExportButtons label={exporting ? "trades (preparing…)" : `all ${total.toLocaleString("en-IN")} filtered trades`} make={(fmt) => { void exportAll(fmt); }} />
      </div>
      <form className="filters" onSubmit={(e) => { e.preventDefault(); apply(); }}>
        <label>From<input type="date" value={form.from} onChange={set("from")} /></label>
        <label>To<input type="date" value={form.to} onChange={set("to")} /></label>
        <label>Strategy<select value={form.strategy} onChange={set("strategy")}><option value="">All</option>{strategyIds.map((s) => <option key={s} value={s}>{s}</option>)}</select></label>
        <label>Stock<input value={form.symbol} onChange={set("symbol")} placeholder="e.g. TCS" style={{ width: 110 }} /></label>
        <label>Direction<select value={form.side} onChange={set("side")}><option value="">Both</option><option value="BUY">Long</option><option value="SELL">Short</option></select></label>
        <label>Sector<select value={form.sector} onChange={set("sector")}><option value="">All</option>{((tr.data?.sectors ?? []) as string[]).map((s) => <option key={s} value={s}>{s}</option>)}</select></label>
        <label>Category<select value={form.category} onChange={set("category")}><option value="">All</option>{((tr.data?.categories ?? []) as string[]).map((c) => <option key={c} value={c}>{catWord(c)}</option>)}</select></label>
        <label>Sentiment<select value={form.sentiment} onChange={set("sentiment")}><option value="">All</option><option value="positive">Positive</option><option value="negative">Negative</option></select></label>
        <label>Min news score<input type="number" min={0} max={100} value={form.min_news} onChange={set("min_news")} /></label>
        <label>Min technical score<input type="number" min={0} max={100} value={form.min_tech} onChange={set("min_tech")} /></label>
        <label>Result<select value={form.outcome} onChange={set("outcome")}><option value="">All</option><option value="profit">Profitable</option><option value="loss">Losing</option></select></label>
        <label>Exit reason<select value={form.exit_reason} onChange={set("exit_reason")}><option value="">All</option>{Object.keys(EXIT_WORD).map((k) => <option key={k} value={k}>{EXIT_WORD[k]}</option>)}</select></label>
        <button type="submit" className="btn primary">Apply</button>
        <button type="button" className="btn" onClick={clear}>Clear</button>
      </form>
      <ErrorLine error={tr.error} onRetry={tr.reload} />
      {total > 0 && (
        <div className="funnel">
          <span><b>{total.toLocaleString("en-IN")}</b>trades</span>
          <span><b className={tone(sums.net)}>{inrSigned(sums.net)}</b>net P&amp;L</span>
          <span><b>{inrSigned(sums.gross)}</b>gross</span>
          <span><b>{inr(sums.charges)}</b>charges</span>
          <span><b>{rate(total ? Number(sums.wins || 0) / total : null)}</b>win rate</span>
          {total < 30 && <Pill cls="warn">fewer than 30 trades: not enough to call any result proven</Pill>}
        </div>
      )}
      {!tr.data && !tr.error ? <Empty>Loading…</Empty>
        : rows.length === 0 ? <Empty>No closed paper trade matches these filters yet.</Empty>
          : (
            <div className="scroll">
              <table>
                <thead>
                  <tr>
                    <Th k="closed_at" sort={sort} onSort={click} className="l">Exit time</Th>
                    <Th k="strategy_id" sort={sort} onSort={click} className="l">Strategy</Th>
                    <Th k="symbol" sort={sort} onSort={click} className="l">Stock</Th>
                    <Th k="side" sort={sort} onSort={click} className="l">Direction</Th>
                    <Th className="l">News</Th>
                    <Th k="opened_at" sort={sort} onSort={click}>Entry time</Th>
                    <Th k="entry_price" sort={sort} onSort={click}>Entry</Th>
                    <Th k="exit_price" sort={sort} onSort={click}>Exit</Th>
                    <Th k="qty" sort={sort} onSort={click}>Qty</Th>
                    <Th k="capital_deployed" sort={sort} onSort={click}>Capital</Th>
                    <Th k="gross_pnl" sort={sort} onSort={click}>Gross P&amp;L</Th>
                    <Th k="charges" sort={sort} onSort={click}>Charges</Th>
                    <Th k="realized_pnl" sort={sort} onSort={click}>Net P&amp;L</Th>
                    <Th k="return_pct" sort={sort} onSort={click} title="Net P&L / capital used">Return %</Th>
                    <Th k="r_multiple" sort={sort} onSort={click} title="Price move / initial risk per share">R</Th>
                    <Th k="exit_reason" sort={sort} onSort={click} className="l">Exit reason</Th>
                    <Th k="news_score" sort={sort} onSort={click}>News</Th>
                    <Th k="tech_score" sort={sort} onSort={click}>Technical</Th>
                    <Th k="holding_min" sort={sort} onSort={click}>Holding</Th>
                    <Th k="mfe_ps" sort={sort} onSort={click} title="Best and worst move per share while open">Best / worst</Th>
                    <Th className="l">Analysis</Th>
                  </tr>
                </thead>
                <tbody>
                  {sorted.map((p) => (
                    <tr key={p._id}>
                      <td className="l mono">{tIST(p.closed_at)}</td>
                      <td className="l"><strong>{p.strategy_id}</strong></td>
                      <td className="l"><strong>{p.symbol}</strong><small>{p.sector ?? ""}</small></td>
                      <td className="l"><Pill cls={p.side === "BUY" ? "s-pos" : "s-neg"}>{p.side === "BUY" ? "LONG" : "SHORT"}</Pill></td>
                      <td className="l wrap">{p.news_url ? <a href={p.news_url} target="_blank" rel="noopener noreferrer">{p.headline ?? "filing"}</a> : (p.headline ?? "—")}<small>{catWord(p.category)}</small></td>
                      <td className="mono">{tIST(p.opened_at, false)}</td>
                      <td className="mono">{price(p.entry_price)}</td>
                      <td className="mono">{price(p.exit_price)}</td>
                      <td className="mono">{num(p.qty, 0)}</td>
                      <td className="mono">{inr(p.capital_deployed)}</td>
                      <td className={`mono ${tone(p.gross_pnl)}`}>{inrSigned(p.gross_pnl, 2)}</td>
                      <td className="mono">{inr(p.charges, 2)}</td>
                      <td className={`mono ${tone(p.realized_pnl)}`}><strong>{inrSigned(p.realized_pnl, 2)}</strong></td>
                      <td className={`mono ${tone(p.return_pct)}`}>{pct(p.return_pct)}</td>
                      <td className={`mono ${tone(p.r_multiple)}`}>{fixed(p.r_multiple, 2)}</td>
                      <td className="l">{exitWord(p.exit_reason)}</td>
                      <td className="mono">{num(p.news_score, 1)}</td>
                      <td className="mono">{num(p.tech_score, 1)}</td>
                      <td className="mono">{minutes(p.holding_min)}</td>
                      <td className="mono">{inrSigned(p.mfe_ps, 2)} / {inrSigned(p.mae_ps, 2)}</td>
                      <td className="l"><button type="button" className="btn" onClick={() => setOpen(p._id)}>View Complete Trade Analysis</button></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
      {total > PAGE && (
        <div className="filters" style={{ paddingTop: 12 }}>
          <button type="button" className="btn" disabled={page === 0} onClick={() => setPage((x) => x - 1)}>Newer</button>
          <span className="muted" style={{ fontSize: 12 }}>{`Trades ${(page * PAGE + 1).toLocaleString("en-IN")}-${Math.min(total, (page + 1) * PAGE).toLocaleString("en-IN")} of ${total.toLocaleString("en-IN")}`}</span>
          <button type="button" className="btn" disabled={(page + 1) * PAGE >= total} onClick={() => setPage((x) => x + 1)}>Older</button>
        </div>
      )}
      {open && <TradeAnalysis id={open} onClose={() => setOpen(null)} />}
    </section>
  );
}

const kvRows = (o: Record<string, unknown> | null | undefined, words?: Record<string, string>) =>
  Object.entries(o ?? {}).filter(([, v]) => v !== null && v !== undefined && v !== "").map(([k, v]) => (
    <span key={k} style={{ display: "contents" }}>
      <dt>{words?.[k] ?? k.replaceAll("_", " ")}</dt>
      <dd className="mono">{k === "t" && typeof v === "number" ? `${tIST(v)} IST` : showValue(v)}</dd>
    </span>
  ));

/** "View Complete Trade Analysis": the whole recorded path from the news to the exit of one paper position. */
export function TradeAnalysis({ id, onClose }: { id: string; onClose: () => void }) {
  const d = usePoll(() => getTrade(id), 0, [id]);
  const p: Any = d.data?.position;
  const sig: Any = d.data?.signal;
  const fills = (d.data?.fills ?? []) as Any[];
  const ev: Any = p?.evidence ?? {};
  const news: Any = ev.news ?? {};
  const tech: Any = ev.technical ?? {};
  const closed = p?.status === "CLOSED";
  const riskGross = p ? Number(p.initial_risk_ps || 0) * Number(p.qty || 0) : null;
  const rewardGross = p ? Number(p.target_r || 0) * Number(p.initial_risk_ps || 0) * Number(p.qty || 0) : null;
  const parts = Object.entries((news.score_parts ?? {}) as Record<string, number>);
  const moves = (p?.stop_moves ?? []) as Any[];
  const charges = Object.entries((p?.charges_breakdown ?? {}) as Record<string, unknown>).filter(([k, v]) => k in CHARGE_WORD && Number(v) > 0);
  const pnl = closed ? p?.realized_pnl : p?.unrealized_pnl;
  return (
    <Drawer wide onClose={onClose}
      title={p ? `${p.strategy_id} · ${p.side === "BUY" ? "Long" : "Short"} ${p.symbol}` : "Trade analysis"}
      sub={p ? `${p.company ?? ""} · ${p.sector ?? ""} · paper position ${p._id}` : undefined}>
      <ErrorLine error={d.error} onRetry={d.reload} />
      {!p ? <Empty>{d.error ? "Could not load it." : "Loading…"}</Empty> : <>
        <div className="ctrl" style={{ marginBottom: 10 }}>
          <Pill cls="brand">PAPER TRADE</Pill>
          <Pill cls={p.side === "BUY" ? "s-pos" : "s-neg"}>{p.side === "BUY" ? "LONG" : "SHORT"}</Pill>
          <Pill cls={closed ? "st-mute" : p.status === "EXIT_FAILED" ? "st-stop" : "st-go"}>{p.status}</Pill>
          {closed && <Pill cls={tone(pnl) === "up" ? "s-pos" : tone(pnl) === "down" ? "s-neg" : "s-neu"}>{`${inrSigned(pnl, 2)} net · ${exitWord(p.exit_reason)}`}</Pill>}
          {p.news_url && <a className="btn" href={p.news_url} target="_blank" rel="noopener noreferrer">Open the filing on NSE</a>}
        </div>

        <div className="section-title">From the news to the trade (written from the recorded data)</div>
        <div className="explain">{p.explanation ?? "—"}</div>

        <div className="grid2" style={{ marginTop: 6 }}>
          <div>
            <div className="section-title">The trade</div>
            <dl className="kv">
              <dt>Strategy</dt><dd>{p.strategy_id} · rules {p.strategy_version} · settings version {p.settings_version ?? "—"}</dd>
              <dt>News score</dt><dd>{num(p.news_score, 1)} / 100 ({p.news_class ?? "—"}) · {catWord(p.category)} · {catWord(p.timing)}</dd>
              <dt>Technical score</dt><dd>{num(p.tech_score, 1)} / 100</dd>
              <dt>Entry</dt><dd>{price(p.entry_price)} at {tIST(p.opened_at)} IST</dd>
              <dt>Quantity</dt><dd>{num(p.qty, 0)}{p.partial_fill ? ` of ${num(p.requested_qty, 0)} wanted (the book was thinner)` : ""}</dd>
              <dt>Stop-loss</dt><dd>{price(p.initial_stoploss ?? p.stoploss)}{p.initial_stoploss !== undefined && p.initial_stoploss !== p.stoploss ? `, moved to ${price(p.stoploss)}` : ""}</dd>
              <dt>Target</dt><dd>{price(p.target)} ({fixed(p.target_r, 2)}R)</dd>
              <dt>Gross price risk</dt><dd>{inr(riskGross, 2)} ({price(p.initial_risk_ps)} a share)</dd>
              <dt>Planned gross reward</dt><dd>{inr(rewardGross, 2)}</dd>
              <dt>Reward-to-risk</dt><dd>{fixed(p.rr, 2)} before costs · {fixed(p.net_rr, 2)} after estimated costs</dd>
              <dt>Estimated charges</dt><dd>{inr(p.estimated_charges, 2)} for the round trip at the target (estimate at entry, shown separately)</dd>
              <dt>Capital used</dt><dd>{inr(p.capital_deployed, 2)} · notional {inr(p.notional, 2)} · {p.leverage ?? 1}x ({p.leverage_note ?? "1x"})</dd>
            </dl>
          </div>
          <div>
            <div className="section-title">{closed ? "The result" : "Now"}</div>
            <dl className="kv">
              {closed ? <>
                <dt>Exit</dt><dd>{price(p.exit_price)} at {tIST(p.closed_at)} IST · {exitWord(p.exit_reason)}</dd>
                <dt>Gross P&amp;L</dt><dd className={tone(p.gross_pnl)}>{inrSigned(p.gross_pnl, 2)}</dd>
                <dt>Charges (booked)</dt><dd>{inr(p.charges, 2)}</dd>
                <dt>Net P&amp;L</dt><dd className={tone(p.realized_pnl)}><strong>{inrSigned(p.realized_pnl, 2)}</strong></dd>
                <dt>Return on capital used</dt><dd className={tone(p.return_pct)}>{pct(p.return_pct)}</dd>
                <dt>R multiple</dt><dd>{fixed(p.r_multiple, 2)}</dd>
                <dt>Held</dt><dd>{minutes(p.holding_min)}</dd>
              </> : <>
                <dt>Last price</dt><dd>{price(p.ltp)} at {tIST(p.ltp_at)} IST</dd>
                <dt>Current P&amp;L</dt><dd className={tone(p.unrealized_pnl)}><strong>{inrSigned(p.unrealized_pnl, 2)}</strong> (net of the charges to close now)</dd>
                {p.exit_failed_reason && <><dt>Square-off</dt><dd className="down">{`failed: ${p.exit_failed_reason}`}</dd></>}
              </>}
              <dt>Best / worst move</dt><dd>{inrSigned(p.mfe_ps, 2)} / {inrSigned(p.mae_ps, 2)} a share</dd>
            </dl>
            <div className="section-title">Timestamps (IST)</div>
            <dl className="kv">
              <dt>News disseminated by NSE</dt><dd>{tIST(news.disseminated_at ?? p.disseminated_at)}</dd>
              <dt>Received by the app</dt><dd>{tIST(news.first_received_at)}</dd>
              <dt>Classified and scored</dt><dd>{tIST(news.processed_at)}</dd>
              <dt>Setup confirmed (decision)</dt><dd>{tIST(sig?.decided_at ?? p.decided_at)}</dd>
              <dt>Quote used for the fill</dt><dd>{tIST(p.quote_received_at)}</dd>
              <dt>Entry</dt><dd>{tIST(p.opened_at)}</dd>
              <dt>Exit</dt><dd>{tIST(p.closed_at)}</dd>
            </dl>
            <p className="muted" style={{ fontSize: 11.5 }}>
              The entry is filled against a quote received after the decision, never at a price from before the app received the news.
            </p>
          </div>
        </div>

        <div className="section-title">News impact score at entry: {num(p.news_score, 1)} / 100</div>
        {parts.length ? <Checks checks={parts.map(([k, v]) => ({
          name: PART_WORD[k] ?? k, status: Number(v) > 0 ? "pass" : "na", value: v, need: "", points: Number(v), max: NEWS_MAX[k] ?? 0,
        }))} /> : <Empty>No score parts recorded.</Empty>}
        <p className="muted" style={{ fontSize: 11.5 }}>Missing evidence scores zero. Repeats of the same filing are not counted as corroboration.</p>

        <div className="section-title">Strategy conditions at the decision</div>
        <Checks checks={tech.checks ?? []} />

        <div className="section-title">Technical confirmation: {num(tech.tech?.total, 1)} / 100</div>
        {tech.tech?.groups && <div className="ctrl" style={{ fontSize: 12, marginBottom: 6 }}>{Object.entries(tech.tech.groups as Record<string, Any>).map(([g, v]) => (
          <Pill key={g} cls="st-mute">{`${g.replaceAll("_", " ")} ${Number(v.points).toFixed(1)}/${v.max}`}</Pill>))}</div>}
        <Checks checks={tech.tech?.checks ?? []} />
        {tech.trigger && <p className="muted" style={{ fontSize: 12 }}>{`Trigger: ${tech.trigger.level_name ?? "level"} ${price(tech.trigger.level)} · stop ${price(tech.trigger.stop)} · target ${tech.trigger.target_r ?? "—"}R · setup ${tech.trigger.setup_id ?? "—"}`}</p>}

        <div className="grid2">
          <div>
            <div className="section-title">Indicators on the decision bar</div>
            <dl className="kv">{kvRows(tech.snapshot, SNAP_WORD)}</dl>
          </div>
          <div>
            <div className="section-title">Market and sector at the decision</div>
            <dl className="kv">{kvRows(ev.market?.market)}{kvRows(ev.market?.relative)}</dl>
            <div className="section-title">Sizing</div>
            <dl className="kv">{kvRows(p.sizing)}</dl>
          </div>
        </div>

        <div className="section-title">Fills (paper)</div>
        {fills.length ? <div className="scroll"><table>
          <thead><tr><Th className="l">Leg</Th><Th className="l">Time (IST)</Th><Th className="l">Side</Th><Th>Qty</Th><Th>Price</Th><Th>Reference</Th><Th>Cost (bp)</Th><Th className="l">How</Th></tr></thead>
          <tbody>{fills.map((f) => (
            <tr key={f._id}><td className="l">{f.leg}</td><td className="l mono">{tIST(f.at)}</td><td className="l">{f.side}</td>
              <td className="mono">{num(f.qty, 0)}</td><td className="mono">{price(f.price)}</td><td className="mono">{price(f.ref_price)}</td>
              <td className="mono">{num(f.effective_bp, 2)}</td><td className="l">{[f.method, f.quote_source, f.reason].filter(Boolean).join(" · ") || "—"}</td></tr>
          ))}</tbody>
        </table></div> : <Empty>No fill recorded.</Empty>}

        <div className="section-title">Charges</div>
        {charges.length ? <div className="scroll"><table>
          <thead><tr><Th className="l">Charge</Th><Th>Amount</Th></tr></thead>
          <tbody>
            {charges.map(([k, v]) => <tr key={k}><td className="l">{CHARGE_WORD[k]}</td><td className="mono">{inr(Number(v), 2)}</td></tr>)}
            <tr><td className="l"><strong>Total</strong></td><td className="mono"><strong>{inr(p.charges, 2)}</strong></td></tr>
          </tbody>
        </table></div> : <Empty>{closed ? "No charge breakdown recorded." : `Booked at the close. Estimated now: ${inr(p.estimated_charges, 2)}.`}</Empty>}

        {moves.length > 0 && <>
          <div className="section-title">Stop moves</div>
          <div className="scroll"><table>
            <thead><tr><Th className="l">Bar (IST)</Th><Th className="l">Rule</Th><Th>From</Th><Th>To</Th><Th>Best price so far</Th></tr></thead>
            <tbody>{moves.map((m, i) => <tr key={i}><td className="l mono">{tIST(m.bar_t)}</td><td className="l">{m.rule}</td>
              <td className="mono">{price(m.from)}</td><td className="mono">{price(m.to)}</td><td className="mono">{price(m.best)}</td></tr>)}</tbody>
          </table></div>
        </>}
        {sig && <p className="muted" style={{ fontSize: 11.5, marginTop: 12 }}>{`Signal ${sig._id}: decided ${tIST(sig.decided_at)} IST, status ${sig.status}. One entry per strategy, stock, news, session and setup.`}</p>}
      </>}
    </Drawer>
  );
}
