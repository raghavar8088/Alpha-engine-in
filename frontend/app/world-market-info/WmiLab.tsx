"use client";

// BTC Strategy Lab & Paper Trading (World Market Info tab, 6 Dec 2026, the owner's brief): rule-based BTC strategies
// built from this module's research, paper traded forward on Delta Exchange India's live BTCUSD perpetual data with
// Rs 10 lakh of paper capital. No backtest anywhere: every number on these sub-tabs is a forward paper record. Two
// layers: every strategy version keeps its own forward record (a notional Rs 10 lakh, every signal, one position at a
// time) for the leaderboard, and the shared Rs 10 lakh desk trades the signals under all the risk limits. The engine
// runs in its own container, 24x7, with the browser closed; this page only reads it and, with the module's write key,
// changes its settings, switches strategies and sends emergency commands. PAPER ONLY - nothing here reaches an order.
import { useMemo, useState } from "react";
import { type Any } from "./wmi";
import { Status, Badge, Card, Tile, Drawer, Seg, KV } from "./WmiParts";
import { lab, labPost, usePoll, rs, pc, n0, px, rr, tone, pf, t2, words, toStrip, Side, StatusBadge, Action, useWrite,
  LabStyles, LabLine } from "./WmiLabParts";
import { DayBlock } from "../premium-strategies/dailyStrip";
import { PositionsTab, TradesTab, DailyTab, PerformanceTab, RiskTab, LogsTab, SettingsTab } from "./WmiLabBooks";
import { RowPickMark } from "../../components/leaderboard/RowPick";
import { istDayOf } from "../../components/leaderboard/positionTrades";
import type { DbdTrade } from "../premium-strategies/dailyPnl";

export type LabSub = "overview" | "market" | "research" | "library" | "board" | "signals" | "positions" | "trades" | "daily"
  | "perf" | "risk" | "logs" | "settings";
const SUBS: [LabSub, string][] = [
  ["overview", "Overview"], ["market", "Live Market Intelligence"], ["research", "Research Insights"],
  ["library", "Strategy Library"], ["board", "Strategy Leaderboard"], ["signals", "Live Trading Signals"],
  ["positions", "Open Positions"], ["trades", "Trade History"], ["daily", "Daily P&L Analysis"],
  ["perf", "Performance Analytics"], ["risk", "Risk Management"], ["logs", "Execution Logs"], ["settings", "Settings"],
];
const enc = encodeURIComponent;

export function LabTab({ writeKey, setKey }: { writeKey: string; setKey: (k: string, remember: boolean) => void }) {
  const [sub, setSub] = useState<LabSub>("overview");
  const [focus, setFocus] = useState<string | null>(null);
  const ov = usePoll(() => lab("/overview"), 20000);
  const open = (k: string) => { setFocus(k); setSub("library"); };
  const e: Any = ov.data?.engine || {};
  const f: Any = e.feed || {};
  const dk: Any = e.desk || {};
  const started = Boolean(e.t);
  return (
    <div className="lab">
      <div className="lab-head">
        <span className="lab-paper">PAPER ONLY</span>
        {ov.error ? <Badge tone="loss">engine not reachable</Badge>
          : !started ? <Badge tone="warn">engine not started yet</Badge>
          : <Badge tone={e.running ? "on" : "loss"}>{e.running ? "engine running" : `engine silent ${Math.round(e.age_s || 0)} s`}</Badge>}
        {started && <Badge tone={e.health?.live ? "on" : "warn"} title={(e.health?.why || []).join("; ")}>
          {e.health?.live ? "Delta India data live" : "data not live"}</Badge>}
        {started && <span><b>BTCUSD {px(f.price)}</b> <span className="wmi-muted">spread {n0(f.spread_bp, 2)} bp</span></span>}
        {started && <span className="sep">·</span>}
        {started && <span>Desk <b>{rs(dk.equity, false)}</b> <span className={tone(dk.day_pnl)}>({rs(dk.day_pnl)} today)</span></span>}
        {started && <span className="sep">·</span>}
        {started && <span className="wmi-muted">{n0(dk.positions)} desk positions · {n0(e.strategies?.active)} of {n0(e.strategies?.total)} strategies active</span>}
        {started && e.settings && !e.settings.master_on && <Badge tone="loss">master switch OFF</Badge>}
        {started && dk.risk?.dd_halt && <Badge tone="loss">drawdown halt</Badge>}
        {started && dk.risk?.daily_halt && <Badge tone="warn">daily loss halt</Badge>}
      </div>
      <nav className="lab-subs" aria-label="BTC Strategy Lab sections">
        {SUBS.map(([k, label]) => (
          <button key={k} className={`lab-sub${sub === k ? " on" : ""}`} onClick={() => setSub(k)}>{label}</button>
        ))}
      </nav>
      {sub === "overview" && (
        <Status loading={ov.loading && !ov.data} error={ov.error}>
          <Overview ov={ov.data || {}} open={open} go={setSub} />
        </Status>
      )}
      {sub === "market" && <MarketTab />}
      {sub === "research" && <ResearchTab open={open} />}
      {sub === "library" && <LibraryTab focus={focus} setFocus={setFocus} writeKey={writeKey} />}
      {sub === "board" && <BoardTab open={open} writeKey={writeKey} />}
      {sub === "signals" && <SignalsTab open={open} />}
      {sub === "positions" && <PositionsTab open={open} writeKey={writeKey} />}
      {sub === "trades" && <TradesTab open={open} />}
      {sub === "daily" && <DailyTab open={open} />}
      {sub === "perf" && <PerformanceTab open={open} />}
      {sub === "risk" && <RiskTab writeKey={writeKey} />}
      {sub === "logs" && <LogsTab />}
      {sub === "settings" && <SettingsTab writeKey={writeKey} setKey={setKey} />}
      <LabStyles />
    </div>
  );
}

// ================================================================================================ Overview
function Overview({ ov, open, go }: { ov: Any; open: (k: string) => void; go: (s: LabSub) => void }) {
  const e: Any = ov.engine || {};
  const desk: Any = ov.desk || {};
  const s: Any = desk.summary || {};
  const dk: Any = e.desk || {};
  const st: Any = e.strategies || {};
  const rec: Any = ov.records || {};
  const tot: Any = rec.totals || {};
  const cap = Number(desk.capital || dk.capital || 1000000);
  const eq = dk.equity ?? desk.equity ?? cap;
  const m: Any = ov.market || {};
  const sel: Any = ov.selftest || {};
  return (
    <>
      {!e.t && (
        <div className="wmi-err">The lab engine has not written a heartbeat yet. It runs in its own container on the server; once it starts
          it warms up on Delta India&apos;s candles, connects to the live feed and begins forward paper trading. Nothing below is filled
          until then.</div>
      )}
      <div className="wmi-tiles">
        <Tile k="Desk paper capital" v={rs(eq, false)} s={<>of {rs(cap, false)} · <span className={tone(eq - cap)}>{pc(((eq - cap) / cap) * 100)}</span></>} />
        <Tile k="Today (IST day)" v={<span className={tone(dk.day_pnl)}>{rs(dk.day_pnl)}</span>} s="closed trades and open positions" />
        <Tile k="Desk net P&L (closed)" v={<span className={tone(s.net_inr)}>{rs(s.net_inr)}</span>}
          s={`${n0(s.trades)} trades · charges ${rs(s.charges_inr, false)} · funding ${rs(s.funding_inr)}`} />
        <Tile k="Desk win rate" v={s.win_rate == null ? "—" : `${n0(s.win_rate, 1)}%`}
          s={`PF ${pf(s.pf)} · max drawdown ${pc(s.max_dd_pct)}`} />
        <Tile k="Open positions" v={n0(dk.positions)} s={`desk (max ${n0(e.settings?.max_positions)}) · ${n0(e.records?.positions)} on strategy records`} />
        <Tile k="Strategies" v={`${n0(st.active)} / ${n0(st.total)}`} s={`active · ${n0(st.flagged)} flagged · ${n0(st.off)} off`} />
        <Tile k="Strategy records" v={<span className={tone(tot.net_inr)}>{rs(tot.net_inr)}</span>}
          s={`${n0(tot.trades)} trades · ${n0(tot.profitable)} in profit, ${n0(tot.losing)} in loss`} />
        <Tile k="Verification" v={sel.strategies ? `${n0(sel.strategies_ok)} / ${n0(sel.strategies)}` : "—"}
          s={`strategy self-tests · paper broker ${sel.broker_ok == null ? "—" : sel.broker_ok ? "checks pass" : "checks FAIL"}`} />
      </div>

      <div className="wmi-grid2">
        <Card title="How the lab trades" foot="Forward paper trading only: no strategy was backtested or selected on past profit; each starts at zero and earns its record on live data.">
          <div className="wmi-pad wmi-stack">
            <p className="wmi-p"><b>The desk</b>{" "}holds the lab&apos;s Rs 10 lakh of paper capital. It trades the strategies&apos; signals under every risk
              limit: {n0(e.settings?.risk_pct, 2)}% risk a trade, {n0(e.settings?.daily_loss_pct, 1)}% daily loss stop, at most {n0(e.settings?.max_positions)} positions
              and {n0(e.settings?.max_open_risk_pct, 1)}% open risk together, a {n0(e.settings?.max_dd_pct, 0)}% drawdown halt, a cooldown after {n0(e.settings?.loss_streak)} losses
              in a row. When several strategies signal at once it takes the one with the better forward record first.</p>
            <p className="wmi-p"><b>Strategy records</b>{": "}every strategy version also trades every one of its own signals on a separate notional Rs 10
              lakh, one position at a time, so each strategy&apos;s numbers on the leaderboard are its own and independent of the desk&apos;s choices.</p>
            <p className="wmi-p"><b>Fills</b>{" "}come from Delta India&apos;s live BTCUSD order book and trade prints: market orders walk the book, resting orders fill
              only when the tape trades through them; taker 0.05% / maker 0.02% fees plus 18% GST, funding at 00/08/16 UTC, converted to rupees.</p>
            <div className="wmi-row">
              <button className="wmi-btn" onClick={() => go("board")}>Leaderboard</button>
              <button className="wmi-btn" onClick={() => go("positions")}>Open positions</button>
              <button className="wmi-btn" onClick={() => go("library")}>Strategy library</button>
              <button className="wmi-btn" onClick={() => go("risk")}>Risk &amp; emergency close</button>
            </div>
          </div>
        </Card>
        <Card title="Market right now" right={m.t ? <span className="wmi-muted">{t2(m.t)} IST</span> : null}
          foot="Computed by the engine every 15 seconds from Delta India's live feed; details in Live Market Intelligence.">
          {m.t ? (
            <div className="wmi-pad">
              <dl className="wmi-kv">
                <div><dt>Regime</dt><dd><Badge tone="soft">{words(m.regime)}</Badge></dd></div>
                <div><dt>Trend 15m / 1h / 4h</dt><dd>{["15m", "1h", "4h"].map((k) => words(m.trend?.[k]?.state)).join(" / ")}</dd></div>
                <div><dt>Volatility</dt><dd>{words(m.volatility?.state)} (ATR 1h {n0(m.volatility?.atr1h_pct, 3)}%{m.volatility?.compression ? ", compressed" : ""})</dd></div>
                <div><dt>Momentum</dt><dd>{words(m.momentum?.state)} (RSI 1h {n0(m.momentum?.rsi1h, 1)})</dd></div>
                <div><dt>Breakout</dt><dd>{words(m.breakout?.state)}{m.breakout?.reversal_signal ? ` · ${words(m.breakout.reversal_signal)}` : ""}</dd></div>
                <div><dt>Order flow (15 min)</dt><dd>{words(m.pressure?.state)} · taker buys {pc((m.pressure?.taker_buy_share_15m ?? NaN) * 100, 1).replace("+", "")}</dd></div>
                <div><dt>Open interest</dt><dd>{n0(m.open_interest?.now_btc, 1)} BTC · 1h {pc(m.open_interest?.change_1h_pct)} · 24h {pc(m.open_interest?.change_24h_pct)}</dd></div>
                <div><dt>Funding</dt><dd>{n0(m.funding?.rate_pct_8h, 5)}% / 8h · {words(m.funding?.state)}</dd></div>
                <div><dt>Squeeze</dt><dd>{words(m.squeeze)}</dd></div>
                <div><dt>Entries allowed</dt><dd>{m.conditions?.tradeable ? <Badge tone="on">yes</Badge> : <><Badge tone="warn">paused</Badge> {(m.conditions?.why || []).join("; ")}</>}</dd></div>
              </dl>
            </div>
          ) : <p className="wmi-muted wmi-pad">No market read yet.</p>}
        </Card>
      </div>

      {(desk.daily || []).length > 0 && (
        <Card title="Desk: the last 14 trading days">
          <div className="wmi-pad"><DayBlock days={toStrip(desk.daily)} capital={cap} title="Daily performance" note="net P&L after charges and funding" /></div>
        </Card>
      )}

      <div className="wmi-grid2">
        <Card title="Best strategy records" right={<button className="wmi-link" onClick={() => go("board")}>All {n0(tot.strategies)}</button>}>
          <MiniBoard rows={rec.top || []} open={open} empty="No strategy has closed a trade yet." />
        </Card>
        <Card title="Weakest strategy records">
          <MiniBoard rows={rec.bottom || []} open={open} empty="No strategy has closed a trade yet." />
        </Card>
      </div>

      <Card title="Latest signals" right={<button className="wmi-link" onClick={() => go("signals")}>All signals</button>}>
        <SignalTable rows={ov.signals || []} open={open} compact />
      </Card>
    </>
  );
}

function MiniBoard({ rows, open, empty }: { rows: Any[]; open: (k: string) => void; empty: string }) {
  if (!rows.length) return <p className="wmi-muted wmi-pad">{empty}</p>;
  return (
    <div className="wmi-scroll">
      <table className="wmi-table">
        <thead><tr><th className="l">Strategy</th><th>Trades</th><th>Win rate</th><th>Net P&amp;L</th><th>Return</th><th>PF</th></tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.key}>
              <td className="l"><button className="wmi-link" onClick={() => open(r.key)}>{r.key}</button> <span className="wmi-muted">{r.name}</span></td>
              <td>{n0(r.trades)}</td><td>{r.win_rate == null ? "—" : `${n0(r.win_rate, 1)}%`}</td>
              <td className={tone(r.net_inr)}>{rs(r.net_inr)}</td><td className={tone(r.return_pct)}>{pc(r.return_pct, 3)}</td>
              <td>{pf(r.pf)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

// ================================================================================================ Market
function MarketTab() {
  const [hours, setHours] = useState<"24" | "72" | "168">("24");
  const { data, error, loading } = usePoll(() => lab(`/market?hours=${hours}`), 20000, [hours]);
  const eng = usePoll(() => lab("/overview"), 20000);
  const sig = usePoll(() => lab("/signals?limit=300"), 30000);
  const m: Any = data?.now || {};
  const hist: Any[] = data?.history || [];
  const e: Any = eng.data?.engine || {};
  const f: Any = e.feed || {};
  const recent = useMemo(() => {
    const cut = Date.now() / 1000 - 6 * 3600;
    const by: Record<string, Any> = {};
    for (const s of sig.data?.signals || []) {
      if (s.t < cut) continue;
      const k = s.key;
      by[k] = by[k] || { key: k, name: s.name, cat: s.cat, tf: s.tf, n: 0, last: 0, regime: s.regime, side: s.side, opened: 0 };
      by[k].n += 1;
      if (s.t > by[k].last) { by[k].last = s.t; by[k].side = s.side; by[k].regime = s.regime; }
      if (s.desk?.action === "opened" || s.desk?.action === "rested") by[k].opened += 1;
    }
    return Object.values(by).sort((a, b) => b.last - a.last);
  }, [sig.data]);
  return (
    <Status loading={loading && !data} error={error}>
      {!m.t ? <p className="wmi-muted wmi-pad">No market read yet: the engine writes one every 15 seconds once it runs.</p> : (
        <>
          <div className="wmi-tiles">
            <Tile k="BTCUSD (Delta India)" v={px(m.price)} s={`bid ${px(f.bid)} · ask ${px(f.ask)} · mark ${px(f.mark)}`} />
            <Tile k="Market regime" v={words(m.regime)} s={`trend 1h ${words(m.trend?.["1h"]?.state)} · 4h ${words(m.trend?.["4h"]?.state)}`} />
            <Tile k="Volatility" v={words(m.volatility?.state)} s={`ATR 1h ${n0(m.volatility?.atr1h_pct, 3)}% · rank ${n0((m.volatility?.atr1h_pct_rank ?? NaN) * 100, 0)} of 100 (30 days)`} />
            <Tile k="Momentum" v={words(m.momentum?.state)} s={`RSI 1h ${n0(m.momentum?.rsi1h, 1)} · 15m ${n0(m.momentum?.rsi15m, 1)} · 4h ${pc(m.momentum?.roc4h_pct)}`} />
            <Tile k="Order flow, 15 min" v={words(m.pressure?.state)} s={`taker buys ${n0((m.pressure?.taker_buy_share_15m ?? NaN) * 100, 1)}% of ${n0(m.pressure?.trades_15m)} prints · book ${n0(m.pressure?.book_imbalance_10, 3)}`} />
            <Tile k="Open interest" v={`${n0(m.open_interest?.now_btc, 1)} BTC`} s={`1h ${pc(m.open_interest?.change_1h_pct)} · 4h ${pc(m.open_interest?.change_4h_pct)} · 24h ${pc(m.open_interest?.change_24h_pct)}`} />
            <Tile k="Funding" v={`${n0(m.funding?.rate_pct_8h, 5)}%`} s={`per 8 h · ${words(m.funding?.state)} · rank ${n0((m.funding?.pct_rank_90d ?? NaN) * 100, 0)} of 100 (90 days)`} />
            <Tile k="Entries" v={m.conditions?.tradeable ? "allowed" : "paused"} s={m.conditions?.tradeable ? `spread ${n0(m.conditions?.spread_bp, 2)} bp` : (m.conditions?.why || []).join("; ")} />
          </div>
          <Card title="BTCUSD price" right={<Seg value={hours} options={[["24", "24 h"], ["72", "3 days"], ["168", "7 days"]]} onChange={setHours} />}
            foot="Five-minute snapshots of the engine's read; the regime under each point is in the table below.">
            <LabLine pts={hist.filter((h) => typeof h.price === "number").map((h) => ({ t: h.t, v: h.price }))} fmt={(v) => px(v)} label="BTCUSD price" />
          </Card>
          <div className="wmi-grid2">
            <Card title="Trend, breakout and structure">
              <div className="wmi-pad">
                <dl className="wmi-kv">
                  {["15m", "1h", "4h"].map((k) => (
                    <div key={k}><dt>Trend {k}</dt><dd>{words(m.trend?.[k]?.state)}{m.trend?.[k]?.adx != null ? ` · ADX ${n0(m.trend[k].adx, 1)}` : ""}</dd></div>
                  ))}
                  <div><dt>24 h range</dt><dd>{px(m.breakout?.low_24h)} – {px(m.breakout?.high_24h)} · at {n0((m.breakout?.position_in_range ?? NaN) * 100, 0)}% of it</dd></div>
                  <div><dt>Breakout</dt><dd>{words(m.breakout?.state)}</dd></div>
                  <div><dt>Reversal signal</dt><dd>{m.breakout?.reversal_signal ? words(m.breakout.reversal_signal) : "none (1h RSI divergence)"}</dd></div>
                  <div><dt>Accumulation</dt><dd>{words(m.accumulation?.state)} · 12 h volume {n0(m.accumulation?.volume_12h_vs_7d, 2)}x of 7 days</dd></div>
                  <div><dt>Bollinger width rank</dt><dd>{n0((m.volatility?.bb_width_pct_rank ?? NaN) * 100, 0)} of 100{m.volatility?.compression ? " (compressed)" : ""}</dd></div>
                  <div><dt>Realised volatility</dt><dd>{n0(m.volatility?.realised_1h_annual_pct, 1)}% a year (last hour)</dd></div>
                </dl>
              </div>
            </Card>
            <Card title="Derivatives, squeezes and liquidations">
              <div className="wmi-pad">
                <dl className="wmi-kv">
                  <div><dt>Squeeze read</dt><dd>{words(m.squeeze)}</dd></div>
                  <div><dt>Funding now</dt><dd>{n0(m.funding?.rate_pct_8h, 5)}% / 8 h ({n0(m.funding?.annualised_pct, 2)}% a year)</dd></div>
                  <div><dt>Predicted funding</dt><dd>{f.predicted_funding == null ? "—" : `${n0(f.predicted_funding, 5)}%`}</dd></div>
                  <div><dt>Next settlement</dt><dd>{t2(m.funding?.next_settlement ?? f.next_funding_t)} IST</dd></div>
                  <div><dt>Open interest rank</dt><dd>{n0((m.open_interest?.pct_rank_30d ?? NaN) * 100, 0)} of 100 (30 days)</dd></div>
                  <div><dt>OI value</dt><dd>{f.oi_usd != null ? `$${n0(f.oi_usd, 0)}` : "—"}</dd></div>
                  <div><dt>24 h turnover</dt><dd>{f.turnover_24h_usd != null ? `$${n0(f.turnover_24h_usd, 0)}` : "—"}</dd></div>
                </dl>
              </div>
            </Card>
            <Card title="Global markets" foot="ETH and tokenised gold from Delta India; NASDAQ-100 futures from Yahoo Finance (5-minute, delayed). Correlations: 5-minute returns over the last 24 h.">
              <div className="wmi-pad">
                <dl className="wmi-kv">
                  {(Object.entries(m.global || {}) as [string, Any][]).map(([k, g]) => (
                    <div key={k}><dt>{k === "XAUTUSD" ? "Gold (XAUT)" : k === "ETHUSD" ? "Ether" : "NASDAQ-100 fut."}</dt>
                      <dd>{pc(g.change_1h_pct)} in 1 h · corr {n0(g.corr_5m_24h ?? g.corr_5m, 2)}{g.fresh ? "" : " · stale"}</dd></div>
                  ))}
                  {!Object.keys(m.global || {}).length && <div><dt>—</dt><dd>loading</dd></div>}
                </dl>
              </div>
            </Card>
            <Card title="News, scheduled events, on-chain">
              <div className="wmi-pad">
                <dl className="wmi-kv">
                  <div><dt>Next release</dt><dd>{m.news?.next_event ? `${m.news.next_event.label} (${t2(m.news.next_event.t)} IST)` : "none scheduled"}</dd></div>
                  <div><dt>Event window</dt><dd>{m.news?.event_window ? <Badge tone="warn">inside an hour of a release</Badge> : "no"}</dd></div>
                  <div><dt>Price shock (15 min)</dt><dd>{m.news?.price_shock_15m ? `${n0(m.news.price_shock_15m.max_z, 1)} sd move ${m.news.price_shock_15m.minutes_ago} min ago` : "none"}</dd></div>
                  <div><dt>On-chain (daily)</dt><dd>{m.onchain?.date ? `MVRV ${n0(m.onchain.CapMVRVCur, 2)} · exchange netflow ${n0((m.onchain.FlowInExNtv ?? NaN) - (m.onchain.FlowOutExNtv ?? NaN), 0)} BTC · CoinMetrics ${m.onchain.date}` : "—"}</dd></div>
                  <div><dt>Mempool</dt><dd>{m.mempool?.fees_sat_vb ? `fastest ${n0(m.mempool.fees_sat_vb.fastestFee)} sat/vB · difficulty ${pc(m.mempool.difficulty_change_pct)} in ${n0(m.mempool.remaining_blocks)} blocks` : "—"}</dd></div>
                </dl>
              </div>
            </Card>
          </div>
          <Card title="Strategies the market activated (last 6 hours)" foot="A strategy acts only when its own conditions hold: its regime, volatility, flow, funding or session filter. This lists those whose conditions produced a signal in the last six hours, and how many the desk took.">
            {recent.length ? (
              <div className="wmi-scroll">
                <table className="wmi-table">
                  <thead><tr><th className="l">Strategy</th><th className="l">Category</th><th>TF</th><th>Signals</th><th>Taken by desk</th><th>Last side</th><th className="l">Regime then</th><th>Last</th></tr></thead>
                  <tbody>{recent.map((r) => (
                    <tr key={r.key}><td className="l"><b>{r.key}</b> <span className="wmi-muted">{r.name}</span></td><td className="l">{words(r.cat)}</td>
                      <td>{r.tf}</td><td>{r.n}</td><td>{r.opened}</td><td><Side side={r.side} /></td><td className="l">{words(r.regime)}</td><td>{t2(r.last)}</td></tr>
                  ))}</tbody>
                </table>
              </div>
            ) : <p className="wmi-muted wmi-pad">No strategy has signalled in the last six hours.</p>}
          </Card>
          <Card title="Data connections" foot="Entries pause automatically whenever the live data is stale; open positions are still managed.">
            <div className="wmi-pad">
              <dl className="wmi-kv">
                <div><dt>Delta India websocket</dt><dd>{e.ws?.connected ? <Badge tone="on">connected</Badge> : <Badge tone="loss">disconnected</Badge>} {n0(e.ws?.reconnects)} reconnects · {n0(e.msgs)} messages</dd></div>
                <div><dt>Order book</dt><dd>{n0(f.book_levels?.[0])} bids / {n0(f.book_levels?.[1])} asks · {n0(f.book_age_s, 1)} s old</dd></div>
                <div><dt>Last trade print</dt><dd>{n0(f.last_trade_age_s, 1)} s ago</dd></div>
                <div><dt>USD/INR</dt><dd>{n0(e.fx?.usd_inr, 4)} · {e.fx?.source}</dd></div>
                <div><dt>Health</dt><dd>{e.health?.live ? "all live" : (e.health?.why || []).join("; ") || "—"}</dd></div>
              </dl>
            </div>
          </Card>
          <Card title="Snapshots" foot="Every five minutes; regime, volatility, momentum, taker-buy share, funding and open interest.">
            <div className="wmi-scroll" style={{ maxHeight: 360 }}>
              <table className="wmi-table">
                <thead><tr><th className="l">Time (IST)</th><th>Price</th><th className="l">Regime</th><th className="l">Volatility</th><th>ATR 1h</th><th className="l">Momentum</th><th>Taker buys</th><th>Funding</th><th>OI (BTC)</th><th className="l">Squeeze</th></tr></thead>
                <tbody>{hist.slice().reverse().slice(0, 300).map((h) => (
                  <tr key={h.t}><td className="l">{t2(h.t)}</td><td>{px(h.price)}</td><td className="l">{words(h.regime)}</td><td className="l">{words(h.vol)}</td>
                    <td>{n0(h.atr1h_pct, 3)}%</td><td className="l">{words(h.momentum)}</td><td>{h.pressure == null ? "—" : `${n0(h.pressure * 100, 1)}%`}</td>
                    <td>{n0(h.funding, 5)}%</td><td>{n0(h.oi, 1)}</td><td className="l">{words(h.squeeze)}</td></tr>
                ))}</tbody>
              </table>
            </div>
          </Card>
        </>
      )}
    </Status>
  );
}

// ================================================================================================ Research
function ResearchTab({ open }: { open: (k: string) => void }) {
  const { data, error, loading } = usePoll(() => lab("/research"), 0);
  const [view, setView] = useState<"cats" | "cards" | "evidence" | "watch">("cats");
  const an: Any = data?.analysis || {};
  const counts: Any = an.counts || {};
  const ev = Object.entries(an.evidence || {}) as [string, Any][];
  return (
    <Status loading={loading} error={error}>
      {!an.t ? <p className="wmi-muted wmi-pad">The engine has not analysed the research yet (it does so at start and every 30 minutes).</p> : (
        <>
          <div className="wmi-tiles">
            <Tile k="Research records analysed" v={n0(an.total_records)} s={`as of ${t2(an.t)} IST`} />
            <Tile k="Claims" v={n0(counts.claims)} s="typed by evidence class" />
            <Tile k="Techniques" v={n0(counts.techniques)} s="trading techniques" />
            <Tile k="Strategy cards" v={n0(counts.cards)} s="research cards" />
            <Tile k="Analyses" v={n0(counts.experiments)} s="descriptive data studies" />
            <Tile k="Sources / videos" v={`${n0(counts.sources)} / ${n0(counts.videos)}`} s={`${n0(counts.segments)} cited moments`} />
            <Tile k="Evidence used" v={n0(ev.length)} s="records cited by the strategies" />
            <Tile k="New versions" v={n0((data?.versions || []).length)} s="added by the research watcher" />
          </div>
          <Seg value={view} options={[["cats", "Categories"], ["cards", "Strategy cards"], ["evidence", "Evidence used"], ["watch", "Research watcher"]]} onChange={setView} />
          {view === "cats" && (
            <Card title={`${(an.categories || []).length} categories and the strategies built for each`}
              foot={(an.categories || []).some((c: Any) => !(c.strategies || []).length)
                ? "A category with no strategy had no research support for a rule that could be traded on the BTCUSD perpetual with live public data."
                : "Every category has at least one strategy, each resting on the research records listed under Evidence used."}>
              <div className="wmi-scroll">
                <table className="wmi-table">
                  <thead><tr><th className="l">Category</th><th>Strategies</th><th className="l">Strategy versions</th></tr></thead>
                  <tbody>{(an.categories || []).map((c: Any) => (
                    <tr key={c.key}><td className="l"><b>{c.label}</b></td><td>{(c.strategies || []).length}</td>
                      <td className="l wmi-wrap">{(c.strategies || []).map((k: string) => (
                        <button key={k} className="wmi-link" style={{ marginRight: 10 }} onClick={() => open(k)}>{k}</button>))}</td></tr>
                  ))}</tbody>
                </table>
              </div>
            </Card>
          )}
          {view === "cards" && (
            <Card title="Every strategy research card and what the lab did with it">
              <div className="wmi-scroll">
                <table className="wmi-table">
                  <thead><tr><th className="l">Card</th><th className="l">Lifecycle</th><th className="l">Technique</th><th className="l">How it is used</th><th className="l">Strategies</th></tr></thead>
                  <tbody>{(an.cards || []).map((c: Any) => (
                    <tr key={c.id}><td className="l wmi-wrap"><b>{c.name}</b><div className="wmi-code">{c.id}</div></td><td className="l">{words(c.lifecycle)}</td>
                      <td className="l wmi-code">{c.technique || "—"}</td>
                      <td className="l wmi-note"><Badge tone={c.how === "implemented" ? "on" : c.how.startsWith("rejected") ? "loss" : "muted"}>{c.how}</Badge></td>
                      <td className="l">{(c.strategies || []).map((k: string) => <button key={k} className="wmi-link" style={{ marginRight: 8 }} onClick={() => open(k)}>{k}</button>)}</td></tr>
                  ))}</tbody>
                </table>
              </div>
            </Card>
          )}
          {view === "evidence" && (
            <Card title="Research records the strategies rest on" foot="'contradicts' marks evidence AGAINST a rule that was kept on purpose, so the record can show whether it holds.">
              <div className="wmi-scroll">
                <table className="wmi-table">
                  <thead><tr><th className="l">Record</th><th className="l">Type</th><th className="l">Title</th><th className="l">Used by</th></tr></thead>
                  <tbody>{ev.sort((a, b) => b[1].used_by.length - a[1].used_by.length).map(([id, x]) => (
                    <tr key={id}><td className="l wmi-code">{id}</td><td className="l">{x.item?.type || "—"}</td>
                      <td className="l wmi-note">{x.item?.title || <span className="wmi-muted">not in this database</span>}</td>
                      <td className="l wmi-note">{x.used_by.map((u: Any) => (
                        <span key={u.key} style={{ marginRight: 8 }}><button className="wmi-link" onClick={() => open(u.key)}>{u.key}</button>
                          {u.stance !== "supports" && <Badge tone={u.stance === "contradicts" ? "loss" : "muted"}>{u.stance}</Badge>}</span>))}</td></tr>
                  ))}</tbody>
                </table>
              </div>
            </Card>
          )}
          {view === "watch" && (
            <>
              <Card title="Research watcher" foot="Every 30 minutes the engine reads new or changed research. A card whose technique has a rule template becomes a NEW strategy version (its own record from zero) after it passes verification; a duplicate is not added; anything else is listed here for the owner. A flagged strategy gets an improvement version beside it - running rules are never edited.">
                <div className="wmi-pad wmi-stack">
                  <div>Items tracked: <b>{n0(data?.ledger?.items)}</b> · first read {t2(data?.ledger?.first)} IST · last {t2(data?.ledger?.t)} IST</div>
                  <div>Templates: {Object.entries(an.templates || {}).map(([k, v]) => <Badge key={k} title={k}>{String(v)} ← {k.replace("tec.", "")}</Badge>)}</div>
                </div>
              </Card>
              <Card title="Candidates and outcomes">
                <div className="wmi-scroll">
                  <table className="wmi-table">
                    <thead><tr><th className="l">When</th><th className="l">Kind</th><th className="l">What</th><th className="l">Outcome</th></tr></thead>
                    <tbody>{(data?.candidates || []).map((c: Any) => (
                      <tr key={c._id}><td className="l">{t2(c.t)}</td><td className="l">{words(c.kind)}</td>
                        <td className="l wmi-note">{c.key ? <button className="wmi-link" onClick={() => open(c.key)}>{c.key}</button> : c.card} {c.change || c.technique || ""}</td>
                        <td className="l wmi-note">{c.kind === "version" ? (c.verified ? <Badge tone="on">verified, trading</Badge> : <Badge tone="loss">failed verification</Badge>) : c.why}</td></tr>
                    ))}{!(data?.candidates || []).length && <tr><td className="l wmi-muted" colSpan={4}>No candidates yet.</td></tr>}</tbody>
                  </table>
                </div>
              </Card>
              <Card title="Watcher runs">
                <div className="wmi-pad wmi-stack">
                  {(data?.watches || []).map((w: Any) => (
                    <div key={w._id}><b>{t2(w.t)}</b><ul className="wmi-list">{(w.notes || []).slice(0, 12).map((n: string, i: number) => <li key={i}>{n}</li>)}</ul></div>
                  ))}
                  {!(data?.watches || []).length && <p className="wmi-muted">No changes found since the first read.</p>}
                </div>
              </Card>
              <Card title="Version history">
                <div className="wmi-scroll">
                  <table className="wmi-table">
                    <thead><tr><th className="l">Version</th><th className="l">From</th><th className="l">Origin</th><th className="l">What changed</th><th>Created</th></tr></thead>
                    <tbody>{(data?.versions || []).map((v: Any) => (
                      <tr key={v._id}><td className="l"><button className="wmi-link" onClick={() => open(v._id)}>{v._id}</button></td><td className="l">{v.parent || "—"}</td>
                        <td className="l">{words(v.origin)}</td><td className="l wmi-note">{v.change}</td><td>{t2(v.created_t)}</td></tr>
                    ))}{!(data?.versions || []).length && <tr><td className="l wmi-muted" colSpan={5}>Only the catalogue&apos;s first versions so far.</td></tr>}</tbody>
                  </table>
                </div>
              </Card>
            </>
          )}
        </>
      )}
    </Status>
  );
}

// ================================================================================================ Library
const RULES: [string, string][] = [
  ["long_entry", "Long entry"], ["short_entry", "Short entry"], ["confirmation", "Confirmation"], ["stop", "Stop loss"],
  ["target", "Target"], ["rr", "Risk : reward"], ["trailing", "Trailing stop"], ["breakeven", "Breakeven"],
  ["sizing", "Position sizing"], ["leverage", "Leverage"], ["exit", "Exit conditions"], ["max_hold", "Maximum holding time"],
  ["avoid", "Avoid trading when"],
];

function LibraryTab({ focus, setFocus, writeKey }: { focus: string | null; setFocus: (k: string | null) => void; writeKey: string }) {
  const { data, error, loading, reload } = usePoll(() => lab("/strategies"), 60000);
  const [cat, setCat] = useState("");
  const [q, setQ] = useState("");
  const all: Any[] = data?.strategies || [];
  const list = all.filter((s) => (!cat || s.category === cat) &&
    (!q || `${s._id} ${s.name} ${s.description}`.toLowerCase().includes(q.toLowerCase())));
  return (
    <Status loading={loading && !data} error={error}>
      {focus && <StrategyDrawer k={focus} close={() => setFocus(null)} writeKey={writeKey} after={reload} />}
      <Card title={`${all.length} strategy versions`} right={
        <span className="wmi-row">
          <select className="wmi-select" value={cat} onChange={(e) => setCat(e.target.value)} aria-label="category">
            <option value="">All categories</option>
            {(data?.categories || []).map((c: Any) => <option key={c.key} value={c.key}>{c.label}</option>)}
          </select>
          <input className="wmi-input" style={{ flex: "0 1 220px" }} value={q} onChange={(e) => setQ(e.target.value)} placeholder="search" aria-label="search" />
        </span>}>
        <div className="wmi-cards">
          {list.map((s) => (
            <button key={s._id} className="wmi-item" onClick={() => setFocus(s._id)}>
              <span className="wmi-item-k">{s._id} · {s.category_label} · {s.timeframe}</span>
              <b>{s.name}</b>
              <span className="wmi-muted">{(s.description || "").slice(0, 160)}{(s.description || "").length > 160 ? "…" : ""}</span>
              <span className="wmi-row">
                <StatusBadge s={s.board?.status || (s.on ? s.status : "off")} />
                {s.origin !== "catalog" && <Badge tone="soft">{words(s.origin)}</Badge>}
                <span className={tone(s.board?.net_inr)}>{s.board?.trades ? `${rs(s.board.net_inr)} · ${s.board.trades} trades` : "no trade yet"}</span>
              </span>
            </button>
          ))}
        </div>
      </Card>
    </Status>
  );
}

function StrategyDrawer({ k, close, writeKey, after }: { k: string; close: () => void; writeKey: string; after: () => void }) {
  const { data, error, loading, reload } = usePoll(() => lab(`/strategies/${enc(k)}`), 30000, [k]);
  const w = useWrite(writeKey, () => { reload(); after(); });
  const d: Any = data || {};
  const b: Any = d.board || {};
  const det: Any = d.detail || {};
  const cap = Number(b.capital || 1000000);
  return (
    <Drawer title={<>{k} · {d.name || ""}</>} onClose={close}>
      <Status loading={loading && !data} error={error}>
        <div className="wmi-row">
          <StatusBadge s={b.status || (d.on === false ? "off" : d.status)} />
          <Badge>{d.category_label}</Badge><Badge>{d.timeframe}</Badge>
          {d.scan && <Badge tone="soft">also scans live prints</Badge>}
          <Badge tone={d.verification?.ok ? "on" : "loss"} title={d.verification?.why || ""}>{d.verification?.ok ? "verified" : "not verified"}</Badge>
          <button className={`wmi-btn${d.on === false ? " on" : " danger"}`} disabled={w.busy}
            onClick={() => w.run(() => labPost(`/strategies/${enc(k)}/toggle`, { on: d.on === false }, writeKey), d.on === false ? "Switched ON." : "Switched OFF.")}>
            {d.on === false ? "Switch ON" : "Switch OFF"}</button>
        </div>
        {w.note}
        <p className="wmi-lead">{d.description}</p>
        {d.origin !== "catalog" && d.origin && (
          <p className="wmi-muted">Version {d.version} of {d.sid}, {words(d.origin)} from {d.parent}: {d.change}. It keeps its own record from zero.</p>
        )}
        <div className="wmi-tiles">
          <Tile k="Trades" v={n0(b.trades)} s={`${n0(b.wins)} won · ${n0(b.losses)} lost`} />
          <Tile k="Net P&L" v={<span className={tone(b.net_inr)}>{rs(b.net_inr)}</span>} s={`on its own ${rs(cap, false)} · ${pc(b.return_pct, 3)}`} />
          <Tile k="Win rate · PF" v={b.win_rate == null ? "—" : `${n0(b.win_rate, 1)}%`} s={`PF ${pf(b.pf)} · expectancy ${rr(b.expectancy_r)}`} />
          <Tile k="Max drawdown" v={pc(b.max_dd_pct)} s={`${n0(b.trading_days)} trading days`} />
        </div>
        <h4>Rules</h4>
        <dl className="lab-rules">{RULES.map(([rk, label]) => d.rules?.[rk] ? <div key={rk} style={{ display: "contents" }}><dt>{label}</dt><dd>{d.rules[rk]}</dd></div> : null)}</dl>
        <h4>Research evidence</h4>
        <ul className="wmi-list">{(d.research || []).map((r: Any) => (
          <li key={r.id}><span className="wmi-code">{r.id}</span> <Badge tone={r.stance === "contradicts" ? "loss" : r.stance === "supports" ? "soft" : "muted"}>{r.stance}</Badge> {r.note}</li>
        ))}</ul>
        <h4>Parameters</h4>
        <KV data={d.params || {}} />
        {d.mods && Object.keys(d.mods).length > 0 && (<><h4>Changes against its parent</h4><KV data={d.mods} /></>)}
        {(det.curve || []).length > 1 && (<><h4>Its record&apos;s equity</h4>
          <LabLine pts={det.curve.map((p: Any) => ({ t: p.t, v: p.equity }))} fmt={(v) => rs(v, false)} label="equity" /></>)}
        {(det.daily || []).length > 0 && <DayBlock days={toStrip(det.daily)} capital={cap} title="Daily performance (its own record)" />}
        {(d.positions || []).length > 0 && (<><h4>Open now</h4>
          <ul className="wmi-list">{d.positions.map((p: Any) => (
            <li key={p._id}>{p.book === "desk" ? "Desk" : "Record"}: <Side side={p.side} /> {p.qty} ct {p.status} at {px(p.entry_px ?? p.limit)}, stop {px(p.stop)}, target {px(p.target)} · <span className={tone(p.pnl_inr)}>{rs(p.pnl_inr)}</span></li>))}</ul></>)}
        <h4>Recent trades (its own record and the desk)</h4>
        <TradeMini rows={d.trades || []} />
        <h4>Recent signals</h4>
        <SignalTable rows={d.signals || []} open={() => undefined} compact />
      </Status>
    </Drawer>
  );
}

function TradeMini({ rows }: { rows: Any[] }) {
  if (!rows.length) return <p className="wmi-muted">No closed trade yet.</p>;
  return (
    <div className="wmi-scroll">
      <table className="wmi-table">
        <thead><tr><th className="l">Closed</th><th className="l">Book</th><th>Side</th><th>Entry</th><th>Exit</th><th className="l">Reason</th><th>Net</th><th>R</th></tr></thead>
        <tbody>{rows.slice(0, 40).map((t) => (
          <tr key={t._id}><td className="l">{t2(t.exit_t)}</td><td className="l">{t.book === "desk" ? "Desk" : "Record"}</td><td><Side side={t.side} /></td>
            <td>{px(t.entry_px)}</td><td>{px(t.exit_px)}</td><td className="l">{t.reason}</td>
            <td className={tone(t.net_inr)}>{rs(t.net_inr)}</td><td className={tone(t.r)}>{rr(t.r)}</td></tr>
        ))}</tbody>
      </table>
    </div>
  );
}

// ================================================================================================ Leaderboard
/** One strategy's own forward record (book = its record, not the shared desk's trades of it). */
async function labTrades(key: string): Promise<DbdTrade[]> {
  const out: Any[] = [];
  for (let skip = 0; skip < 20000; skip += 1000) {
    const xs: Any[] = (await lab(`/trades?book=records&key=${enc(key)}&limit=1000&skip=${skip}`))?.trades ?? [];
    out.push(...xs);
    if (xs.length < 1000) break;
  }
  return out.map((t): DbdTrade => ({ id: String(t._id ?? ""), date: istDayOf(t.exit_t ?? null), pnl: t.net_inr ?? 0, sym: "BTCUSD",
    side: Number(t.side) || (t.side === "long" ? 1 : t.side === "short" ? -1 : undefined), qty: t.qty ?? null, entry: t.entry_px ?? null, exit: t.exit_px ?? null,
    entry_t: t.entry_t ?? null, exit_t: t.exit_t ?? null, reason: t.reason ?? null }));
}
function BoardTab({ open, writeKey }: { open: (k: string) => void; writeKey: string }) {
  const { data, error, loading, reload } = usePoll(() => lab("/board"), 30000);
  const w = useWrite(writeKey, reload);
  const [cat, setCat] = useState("");
  const [stat, setStat] = useState("");
  const [traded, setTraded] = useState(false);
  const rec: Any = data?.records || {};
  const rows: Any[] = (rec.rows || []).filter((r: Any) => (!cat || r.cat === cat) && (!stat || r.status === stat) && (!traded || r.trades));
  const cats = Array.from(new Set((rec.rows || []).map((r: Any) => `${r.cat}|${r.cat_label}`))) as string[];
  return (
    <Status loading={loading && !data} error={error}>
      <Card title="Strategy leaderboard - forward paper records only"
        right={<span className="wmi-muted">{rec.t ? `updated ${t2(rec.t)} IST` : ""}</span>}
        foot={<>Each row is one strategy version&apos;s own forward record: a notional {rs(rec.capital_each, false)}, every signal it gives, one position at a time,
          {" "}the Settings&apos; risk a trade (0.5% by default), real Delta India fills, fees, GST and funding. Ranked by net P&amp;L; click any column to sort. &quot;Utilised&quot; is the
          margin its open position holds now. A record is flagged after 30 trades with a profit factor under 0.8 - it keeps trading on its own record, but the
          desk skips it. Desk columns show what the shared Rs 10 lakh desk took from it.</>}>
        <div className="wmi-pad wmi-row">
          <select className="wmi-select" value={cat} onChange={(e) => setCat(e.target.value)} aria-label="category">
            <option value="">All categories</option>
            {cats.map((c) => { const [k, l] = c.split("|"); return <option key={k} value={k}>{l}</option>; })}
          </select>
          <select className="wmi-select" value={stat} onChange={(e) => setStat(e.target.value)} aria-label="status">
            <option value="">Any status</option>
            {["active", "off", "flagged", "unverified", "error"].map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
          <label className="wmi-row wmi-muted"><input type="checkbox" checked={traded} onChange={(e) => setTraded(e.target.checked)} /> traded only</label>
          <span style={{ flex: 1 }} />
          <button className="wmi-btn" disabled={w.busy} onClick={() => w.run(() => labPost("/strategies/toggle-all", { on: true, keys: rows.map((r) => r.key) }, writeKey), `Switched ${rows.length} ON.`)}>All shown ON</button>
          <button className="wmi-btn danger" disabled={w.busy} onClick={() => { if (window.confirm(`Switch OFF the ${rows.length} strategies shown? Open positions keep their stops.`)) w.run(() => labPost("/strategies/toggle-all", { on: false, keys: rows.map((r) => r.key) }, writeKey), `Switched ${rows.length} OFF.`); }}>All shown OFF</button>
        </div>
        {w.note && <div className="wmi-pad">{w.note}</div>}
        <div className="wmi-scroll">
          <table className="wmi-table lab-sticky">
            <thead><tr>
              <th>Rank</th><th className="l">Strategy</th><th className="l">Category</th><th>TF</th><th className="l">Status</th>
              <th>Capital</th><th>Utilised</th><th>Trades</th><th>Won</th><th>Lost</th><th>Win rate</th><th>Gross P&amp;L</th>
              <th>Charges</th><th>Net P&amp;L</th><th>Return</th><th>Days</th><th>Profit days</th><th>Loss days</th>
              <th>Avg day</th><th>Avg day %</th><th>Max DD</th><th>PF</th><th>R:R</th><th>Expect.</th><th>Max wins</th><th>Max losses</th>
              <th className="l">Position now</th><th>Last trade</th><th>Desk trades</th><th>Desk net</th><th>ON/OFF</th>
            </tr></thead>
            <tbody>{rows.map((r) => (
              <tr key={r.key}>
                <td>{r.rank}</td>
                <td className="l"><RowPickMark pick={{ board: "wmi-lab", id: r.key, name: r.name, market: "BTCUSD", capital: r.capital, net: r.net_inr, trades: r.trades,
                  stamp: `${r.trades}|${r.position ? 1 : 0}`, load: () => labTrades(r.key) }} />
                  <span className="lab-name"><button className="wmi-link" onClick={() => open(r.key)}>{r.name}</button><small>{r.key}</small></span></td>
                <td className="l">{r.cat_label}</td><td>{r.tf}</td><td className="l"><StatusBadge s={r.status} /></td>
                <td>{rs(r.capital, false)}</td><td>{r.utilised_now ? rs(r.utilised_now, false) : "—"}</td>
                <td>{n0(r.trades)}</td><td>{n0(r.wins)}</td><td>{n0(r.losses)}</td><td>{r.win_rate == null ? "—" : `${n0(r.win_rate, 1)}%`}</td>
                <td className={tone(r.gross_inr)}>{rs(r.gross_inr)}</td><td>{rs(r.charges_inr, false)}</td>
                <td className={tone(r.net_inr)}><b>{rs(r.net_inr)}</b></td><td className={tone(r.return_pct)}>{pc(r.return_pct, 3)}</td>
                <td>{n0(r.trading_days)}</td><td>{n0(r.profit_days)}</td><td>{n0(r.loss_days)}</td>
                <td className={tone(r.avg_day_inr)}>{rs(r.avg_day_inr)}</td><td className={tone(r.avg_day_pct)}>{pc(r.avg_day_pct, 3)}</td>
                <td className={tone(r.max_dd_pct)}>{pc(r.max_dd_pct)}</td><td>{pf(r.pf)}</td><td>{r.rr == null ? "—" : n0(r.rr, 2)}</td>
                <td className={tone(r.expectancy_r)}>{rr(r.expectancy_r)}</td><td>{n0(r.max_wins)}</td><td>{n0(r.max_losses)}</td>
                <td className="l">{r.position ? <><Side side={r.position.side} /> {r.position.qty} ct {r.position.status === "pending" ? "resting" : ""} <span className={tone(r.position.pnl_inr)}>{rs(r.position.pnl_inr)}</span></> : <span className="wmi-muted">flat</span>}</td>
                <td>{r.last_trade_t ? t2(r.last_trade_t) : "—"}</td>
                <td>{r.desk ? n0(r.desk.trades) : "—"}</td><td className={tone(r.desk?.net_inr)}>{r.desk ? rs(r.desk.net_inr) : "—"}</td>
                <td><button className={`wmi-btn${r.on ? " on" : ""}`} disabled={w.busy}
                  onClick={() => w.run(() => labPost(`/strategies/${enc(r.key)}/toggle`, { on: !r.on }, writeKey), `${r.key} switched ${r.on ? "OFF" : "ON"}.`)}>{r.on ? "ON" : "OFF"}</button></td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      </Card>
    </Status>
  );
}

// ================================================================================================ Signals
function SignalsTab({ open }: { open: (k: string) => void }) {
  const [action, setAction] = useState<"" | "opened" | "rested" | "skipped">("");
  const { data, error, loading } = usePoll(() => lab(`/signals?limit=300${action ? `&action=${action}` : ""}`), 20000, [action]);
  return (
    <Status loading={loading && !data} error={error}>
      <Card title="Live trading signals" right={<Seg value={action} options={[["", "All"], ["opened", "Opened"], ["rested", "Resting orders"], ["skipped", "Skipped"]]} onChange={setAction} />}
        foot="Every signal a strategy gave on a closed bar or a live print, with what its own record and the desk did and why. 'Rested' is a post-only limit order waiting at the touch or better.">
        <SignalTable rows={data?.signals || []} open={open} />
      </Card>
    </Status>
  );
}

export function SignalTable({ rows, open, compact }: { rows: Any[]; open: (k: string) => void; compact?: boolean }) {
  if (!rows.length) return <p className="wmi-muted wmi-pad">No signal yet.</p>;
  return (
    <div className="wmi-scroll">
      <table className="wmi-table">
        <thead><tr><th className="l">Time (IST)</th><th className="l">Strategy</th><th>Side</th><th>Entry</th><th>Price</th><th>Stop</th><th>Target</th><th>R:R</th>
          {!compact && <th className="l">Regime</th>}<th>Own record</th><th>Desk</th>{!compact && <th className="l">Why</th>}</tr></thead>
        <tbody>{rows.map((s) => (
          <tr key={s._id}>
            <td className="l">{t2(s.t)}</td>
            <td className="l"><button className="wmi-link" onClick={() => open(s.key)}>{s.key}</button>{!compact && <div className="wmi-muted">{s.name}</div>}</td>
            <td><Side side={s.side} /></td><td>{s.entry === "limit" ? `limit ${px(s.limit)}` : "market"}</td><td>{px(s.ref)}</td>
            <td>{px(s.stop)}</td><td>{px(s.target)}</td><td>{s.rr == null ? "—" : n0(s.rr, 2)}</td>
            {!compact && <td className="l">{words(s.regime)}</td>}
            <td><Action a={s.rec} /></td><td><Action a={s.desk} /></td>
            {!compact && <td className="l wmi-note">{s.note}</td>}
          </tr>
        ))}</tbody>
      </table>
    </div>
  );
}

