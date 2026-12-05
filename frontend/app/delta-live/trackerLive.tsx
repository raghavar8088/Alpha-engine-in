"use client";

// The P&L & Activity Tracker (5 Dec 2026): the Overview, Live Positions and Live Orders tabs. Read only: what Delta holds
// and has resting now (the server reads it every 2-5 s, shared by every viewer), beside every desk's open trades.
import { useMemo, useState } from "react";
import { Bars, LineChart, Meter } from "./trackerCharts";
import { DataTable, KV, type Col } from "./trackerTable";
import { Empty, Light, M, Pill, Section, Select, Stat, uniq, useNav } from "./trackerBits";
import { HEALTH_LIGHT, LIGHT, TRACKER, addDays, ago, dIST, desc, dur, n2, pct, price, qs, sideText, signed, tIST,
  useMoney, usePoll, type Analytics, type FailedOrder, type FillRow, type HistOrder, type Live, type OpenOrder,
  type Overview, type Poll, type Position, type PosTrade, type Range } from "./trackerData";

const PROT: Record<string, { dot: string; word: string; cls: string }> = {
  protected: { dot: "🟢", word: "Protected", cls: "ok" }, partial: { dot: "🟠", word: "Partly protected", cls: "att" },
  watched: { dot: "🟡", word: "Watched by the app", cls: "warn" }, settling: { dot: "🟡", word: "Settling", cls: "warn" },
  unprotected: { dot: "🔴", word: "Unprotected", cls: "bad" }, flat: { dot: "⚪", word: "Flat", cls: "unk" },
};
const SOURCE_WORD: Record<string, string> = { app: "This app", "app + outside": "This app + outside", outside: "Outside this app",
  none: "—" };
const MODE_WORD: Record<string, string> = { live: "LIVE", shadow: "SHADOW", off: "OFF" };

// ── Overview ─────────────────────────────────────────────────────────────────────────────────────────────────────

export function OverviewTab({ ov, live, today }: { ov: Poll<Overview>; live: Poll<Live>; today: string }) {
  const m = useMoney();
  const nav = useNav();
  const from30 = addDays(today, -29);
  const an = usePoll<Analytics>(`${TRACKER}/analytics${qs({ from: from30, to: today })}`, 60000);
  const o = ov.data;
  const a = live.data?.account ?? o?.account;
  const p = o?.periods;
  const act = o?.activity;
  const pr = (k: keyof NonNullable<typeof p>) => p?.[k];
  const netCell = (k: "today" | "yesterday" | "week" | "month" | "lifetime") => {
    const x = pr(k);
    if (!x) return "—";
    return x.net === null ? <span className="dtk-na-t" title={`${x.days_unavailable} day(s) cannot be worked out`}>unavailable</span>
      : <M v={x.net} />;
  };
  const series = an.data?.series ?? [];
  return (
    <div className="dtk-grid2">
      <Section title="Account on Delta" poll={live.data ? live : ov} every="every 2 s" staleAfter={30}
        sub={a?.inr_rate ? `USD/INR ${a.inr_rate.toFixed(2)}: ${a.inr_rate_src ?? "Delta's own rate"}` : undefined}>
        {a && a.ok ? (
          <div className="dtk-stats">
            <Stat big k="Equity" v={m.fmt(a.equity, { signed: false })} info="Wallet balance + the open positions' unrealised P&L (Delta's net equity)." />
            <Stat k="Wallet balance" v={m.fmt(a.balance, { signed: false })} info="Delta's wallet balance (USD), realised P&L, fees and funding included." />
            <Stat k="Available margin" v={m.fmt(a.available, { signed: false })} info="What Delta lets new orders use now." />
            <Stat k="Used margin" v={m.fmt(a.used_margin, { signed: false })} sub={`positions ${m.fmt(a.position_margin, { signed: false })} · orders ${m.fmt(a.order_margin, { signed: false })}`}
              info="Margin held by open positions and resting orders." />
            <Stat k="Blocked funds" v={m.fmt(a.blocked, { signed: false })} sub={`fees reserved ${m.fmt(a.fee_reserved, { signed: false })}`}
              info="Funds Delta has blocked (and the fees it holds back for open orders)." />
            <Stat k="Margin utilisation" v={<>{pct(a.margin_util_pct, 1, false)} <Meter value={a.margin_util_pct} label="Margin utilisation" /></>}
              info="Used margin ÷ equity." />
            <Stat k="Exposure" v={m.fmt(a.exposure, { signed: false })} info="The open positions' notional value: |contracts| × contract value × mark, summed." />
            <Stat k="Effective leverage" v={a.leverage === null ? "—" : `${n2(a.leverage, 2)}×`} info="Exposure ÷ equity." />
            <Stat k="Liquidation risk" v={a.liq_min_distance_pct === null ? "none open" : pct(a.liq_min_distance_pct, 2, false)}
              cls={a.liq_min_distance_pct !== null && a.liq_min_distance_pct < 7 ? "down" : ""}
              sub={a.liq_min_distance_pct === null ? undefined : "the nearest position's mark to its liquidation price"}
              info="The smallest distance, in %, between a position's mark price and its liquidation price." />
          </div>
        ) : <Empty>{a?.error ? `Delta's wallet could not be read: ${a.error}` : "The wallet has not been read yet."}</Empty>}
      </Section>

      <Section title="P&L" poll={ov} every="every 10 s" staleAfter={60}
        sub="Net P&L = realised + fees + funding + other charges + the change in unrealised, by IST day; deposits and withdrawals never count. Exchange-confirmed (Delta's ledger and fills).">
        {p ? (
          <>
            <div className="dtk-stats">
              <Stat big k="Today's net" v={netCell("today")} sub={p.today.ret_pct === null ? undefined : `${pct(p.today.ret_pct, 3)} on ${p.today.ret_basis}`}
                info="Today (IST): realised + fees + funding + charges + today's change in unrealised P&L. Earlier days' unrealised P&L is not in it." />
              <Stat k="Today realised" v={<M v={p.today.realised} />} sub={<>after costs <M v={p.today.realised_net} /></>}
                info="Delta's realised P&L today (its cashflow entries), and the same after today's fees and funding." />
              <Stat k="Today's unrealised change" v={<M v={p.today.unreal_change} />} info="How much the open positions' value changed today (marks at 00:00 IST to now, with today's fills)." />
              <Stat k="Open P&L" v={<M v={a?.unrealised ?? o?.open_pnl} />} info="Delta's unrealised P&L of the open positions now." />
              <Stat k="Yesterday" v={netCell("yesterday")} />
              <Stat k="This week" v={netCell("week")} sub={p.week.ret_pct === null ? undefined : pct(p.week.ret_pct, 3)} info="Monday to today (IST), the days' returns chained." />
              <Stat k="This month" v={netCell("month")} sub={p.month.ret_pct === null ? undefined : pct(p.month.ret_pct, 3)} />
              <Stat k="Lifetime" v={netCell("lifetime")} sub={`since ${p.lifetime.from}`} info="Every day in Delta's history that this tracker could read." />
              <Stat k="Fees (lifetime)" v={<M v={o?.lifetime.fees} />} sub={<>GST (taxes) <M v={o?.lifetime.gst} /></>}
                info="Delta's trading fees, GST included (Delta's own GST figure on each fee)." />
              <Stat k="Funding (lifetime)" v={<M v={p.lifetime.funding} />}
                sub={<>paid <M v={p.lifetime.funding_paid} /> · received <M v={p.lifetime.funding_received} /></>} info="Funding paid (−) and received (+), from Delta's ledger." />
              <Stat k="Net return" v={pct(o?.lifetime.return_pct_twr ?? null, 3)} cls={(o?.lifetime.return_pct_twr ?? 0) >= 0 ? "up" : "down"}
                info="The daily returns chained (time-weighted): each day's net ÷ its equity at 00:00 IST." />
              <Stat k="Max drawdown" v={<M v={o?.lifetime.max_dd} />} sub={o?.lifetime.max_dd_pct === null || o?.lifetime.max_dd_pct === undefined ? undefined : pct(o.lifetime.max_dd_pct, 2)}
                info="The largest fall of cumulative net P&L from its peak; in % of the time-weighted return." />
            </div>
            {o && o.lifetime.unavailable_days ? <p className="dtk-note">{`${o.lifetime.unavailable_days} day(s) could not be worked out (a position at 00:00 IST whose mark is not known); they are left out, never counted as zero.`}</p> : null}
          </>
        ) : null}
      </Section>

      <Section title="Activity" poll={ov} every="every 10 s" staleAfter={60}>
        {act ? (
          <div className="dtk-stats">
            <Stat k="Open positions" v={act.open_positions} />
            <Stat k="Open orders" v={act.open_orders} />
            <Stat k="Trades today" v={act.entered_today} sub={`${act.closed_today} closed`} info="Real-money trades of the app's strategies entered today (IST)." />
            <Stat k="Wins / losses" v={`${act.wins} / ${act.losses}`} sub={act.win_rate === null ? "no closed trade today" : `${n2(act.win_rate, 1)}% won`} info="Today's closed trades, net of fees." />
            <Stat k="Active strategies" v={act.active_strategies} info="Strategies switched on, on desks that are LIVE." />
            <Stat k="Rejected orders" v={act.rejected_today} cls={act.rejected_today ? "down" : ""} info="Entries Delta refused today." />
            <Stat k="Failed executions" v={act.failed_today} cls={act.failed_today ? "down" : ""} info="Refused entries and entries that did not fill, today." />
            <Stat k="Mismatches" v={act.mismatches} cls={act.mismatches ? "down" : ""} sub={<button type="button" className="dtk-link" onClick={() => nav.drill({ tab: "recon" })}>App vs Delta ›</button>} />
            <Stat k="Unmanaged positions" v={act.unmanaged_products} cls={act.unmanaged_products ? "down" : ""} sub={`${act.unmanaged_contracts} contract(s) no trade owns`} />
            <Stat k="Outside orders (24 h)" v={act.outside_orders_24h} cls={act.outside_orders_24h ? "down" : ""} info="Orders on the account that this app did not send (Delta's website or app, another API program)." />
          </div>
        ) : null}
      </Section>

      <Section title="Health" poll={ov} every="every 10 s"
        right={<button type="button" className="dtk-link" onClick={() => nav.drill({ tab: "health" })}>Connection Health ›</button>}>
        {o ? (
          <div className="dtk-health-sum">
            <div className="dtk-health-big"><Light s={o.health.status} map={HEALTH_LIGHT} /></div>
            <div className="dtk-health-cols">
              <span>Connection <Light s={o.health.connection} map={HEALTH_LIGHT} /></span>
              <span>Execution <Light s={o.health.execution} map={HEALTH_LIGHT} /></span>
              <span>
                Alerts{" "}
                <button type="button" className="dtk-link" onClick={() => nav.drill({ tab: "alerts" })}>
                  {`${o.alerts_active?.critical ?? 0} critical · ${o.alerts_active?.warning ?? 0} warning ›`}
                </button>
              </span>
            </div>
            {o.health.reasons.length ? <ul className="dtk-reasons">{o.health.reasons.map((r) => <li key={r}>{r}</li>)}</ul> : null}
            <p className="dtk-note">{o.health.note}</p>
          </div>
        ) : null}
        {live.data ? (
          <div className="dtk-desks">
            {Object.entries(live.data.desks).map(([k, d]) => (
              <span key={k} className="dtk-desk">
                <b>{d.title}</b>
                <Pill cls={d.mode === "live" ? "live" : ""}>{MODE_WORD[d.mode] ?? d.mode}</Pill>
                <small>{`${d.picks_n} strategies · cycle ${ago(d.last_cycle_at, Date.now() / 1000)}${d.errors_in_row ? ` · ${d.errors_in_row} errors in a row` : ""}`}</small>
              </span>
            ))}
          </div>
        ) : null}
      </Section>

      <Section title="Last 30 days" poll={an} every="every 60 s" id="dtk-ov-30" right={
        <button type="button" className="dtk-link" onClick={() => nav.drill({ tab: "analytics", from: from30, to: today })}>P&amp;L Analytics ›</button>}>
        {series.length ? (
          <div className="dtk-two">
            <div>
              <div className="dtk-mini-t">Daily net P&amp;L <span>(click a day for its trades)</span></div>
              <Bars label="Daily net P&L, last 30 days" data={series.map((d) => ({ k: d.day, x: d.day.slice(8), v: d.net, title: d.day }))}
                fmt={(v) => m.fmt(v, { signed: true })} axis={m.axis} h={170}
                onPick={(d) => nav.drill({ tab: "trades", from: d.k, to: d.k })} />
            </div>
            <div>
              <div className="dtk-mini-t">Cumulative net P&amp;L</div>
              <LineChart label="Cumulative net P&L, last 30 days" name="cumulative net" signed
                data={series.map((d) => ({ k: d.day, x: d.day.slice(5), v: d.cum, title: d.day }))}
                fmt={(v) => m.fmt(v, { signed: true })} axis={m.axis} h={170} color="var(--chart-s1)" />
            </div>
          </div>
        ) : <Empty>No day with activity in the last 30 days.</Empty>}
      </Section>
    </div>
  );
}

// ── Live Positions ───────────────────────────────────────────────────────────────────────────────────────────────

function PositionDetail({ p, orders, today }: { p: Position; orders: OpenOrder[]; today: string }) {
  const m = useMoney();
  const nav = useNav();
  const fills = usePoll<{ fills: FillRow[] }>(`${TRACKER}/fills${qs({ product: p.product, from: addDays(today, -6), to: today, limit: 25 })}`, 30000);
  const mine = orders.filter((o) => o.product === p.product);
  return (
    <div className="dtk-pd">
      <div className="dtk-pd-h">{`${p.product}: Delta holds ${signed(p.size)}; the app's open trades ${signed(p.app_net)}. One netted position on Delta; its P&L is Delta's own figure, counted once. The trades inside it:`}</div>
      {p.trades.length ? (
        <table className="dtk-mini">
          <thead><tr><th className="l">Desk</th><th className="l">Strategy</th><th className="l">Side</th><th>Contracts</th><th>Filled</th>
            <th className="l">Opened (IST)</th><th>Unrealised</th><th className="l">Protection</th><th>Stop</th><th>Target</th><th /></tr></thead>
          <tbody>
            {p.trades.map((t: PosTrade) => (
              <tr key={`${t.desk}|${t.trade_id}`}>
                <td className="l">{t.desk_title}</td>
                <td className="l">
                  {t.strategy ? <button type="button" className="dtk-link" title={t.strategy_name ?? undefined}
                    onClick={() => nav.strategy(t.desk, t.strategy as string, p.product)}>{t.strategy}</button> : "—"}
                </td>
                <td className="l">{sideText(t.side)}</td>
                <td>{t.contracts}</td>
                <td>{price(t.fill)}</td>
                <td className="l">{tIST(t.opened_at)}</td>
                <td><M v={t.unrealised_usd} /></td>
                <td className="l"><Light s={t.protection.state} map={PROT} /></td>
                <td title={t.protection.stop_on_delta ? "resting on Delta" : t.protection.stop_watched ? "watched by the app" : "not resting"}>
                  {price(t.protection.stop as number)}{t.protection.stop_on_delta ? " · Delta" : t.protection.stop_watched ? " · app" : ""}
                </td>
                <td>{price(t.protection.target as number)}{t.protection.target_on_delta ? " · Delta" : t.protection.target_watched ? " · app" : ""}</td>
                <td><button type="button" className="dtk-link" onClick={() => nav.trace(t.desk, t.trade_id)}>Trace</button></td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : <p className="dtk-note">No open trade of this app owns any of it: every contract was placed outside this app or left by a closed trade.</p>}
      <div className="dtk-pd-h">{`Resting on Delta for ${p.product} (${mine.length})`}</div>
      {mine.length ? (
        <table className="dtk-mini">
          <thead><tr><th className="l">Order</th><th className="l">Role</th><th className="l">Strategy</th><th className="l">Side</th><th>Size</th>
            <th>Trigger</th><th>Limit</th><th className="l">State</th><th className="l">Placed (IST)</th></tr></thead>
          <tbody>{mine.map((o) => (
            <tr key={o.id} className={o.orphan ? "warn" : ""}>
              <td className="l">{o.id}</td><td className="l">{o.role_text ?? (o.kind === "outside" ? "Outside this app" : o.kind)}{o.orphan ? " · orphaned" : ""}</td>
              <td className="l">{o.strategy ?? "—"}</td><td className="l">{sideText(o.side)}</td><td>{o.unfilled}/{o.size}</td>
              <td>{price(o.stop_px)}</td><td>{price(o.limit_px)}</td><td className="l">{o.state}</td><td className="l">{tIST(o.created)}</td>
            </tr>))}
          </tbody>
        </table>
      ) : <p className="dtk-note">No resting order on this product.</p>}
      <div className="dtk-pd-h">Recent fills (7 days)</div>
      {fills.data?.fills.length ? (
        <table className="dtk-mini">
          <thead><tr><th className="l">Time (IST)</th><th className="l">Side</th><th>Size</th><th>Price</th><th>Fee</th><th className="l">Whose</th>
            <th className="l">Strategy</th><th>Position after</th></tr></thead>
          <tbody>{fills.data.fills.map((f) => (
            <tr key={f.id}><td className="l">{tIST(f.at)}</td><td className="l">{sideText(f.side)}</td><td>{f.size}</td><td>{price(f.price)}</td>
              <td>{m.fmt(Number(f.fee), { signed: false })}</td><td className="l">{f.kind_text}{f.role_text ? ` · ${f.role_text}` : ""}</td>
              <td className="l">{f.strategy ?? "—"}</td><td>{signed(f.pos_after)}</td></tr>))}
          </tbody>
        </table>
      ) : <p className="dtk-note">{fills.loading ? "Reading…" : fills.err ? `Fills could not be read: ${fills.err}` : "No fill in the last 7 days."}</p>}
    </div>
  );
}

export function PositionsTab({ live, today }: { live: Poll<Live>; today: string }) {
  const m = useMoney();
  const d = live.data;
  const rows = useMemo(() => (d?.positions ?? []).filter((p) => p.size || p.trades.length), [d]);
  const cols: Col<Position>[] = [
    { key: "product", label: "Instrument", value: (p) => p.product, align: "l", w: 96, render: (p) => <b>{p.product}</b> },
    { key: "dir", label: "Direction", value: (p) => p.direction, align: "l", w: 80,
      render: (p) => <span className={p.size > 0 ? "up" : p.size < 0 ? "down" : ""}>{p.size ? p.direction : "Flat"}</span> },
    { key: "size", label: "Contracts", value: (p) => p.size, w: 84, render: (p) => signed(p.size) },
    { key: "entry", label: "Entry", value: (p) => p.entry, w: 96, render: (p) => price(p.entry) },
    { key: "last", label: "Current price", value: (p) => p.last, w: 100, render: (p) => price(p.last) },
    { key: "mark", label: "Mark", value: (p) => p.mark, w: 96, render: (p) => price(p.mark) },
    { key: "value", label: "Value", value: (p) => p.value_usd, w: 96, render: (p) => m.fmt(p.value_usd, { signed: false }) },
    { key: "margin", label: "Margin", value: (p) => p.margin_usd, w: 92, render: (p) => m.fmt(p.margin_usd, { signed: false }) },
    { key: "lev", label: "Leverage", value: (p) => p.leverage, w: 78, render: (p) => (p.leverage === null ? "—" : `${n2(p.leverage, 1)}×`) },
    { key: "liq", label: "Liq. price", value: (p) => p.liq, w: 96,
      render: (p) => <span className={p.liq_risk === "critical" ? "down" : ""} title={p.liq_distance_pct === null ? undefined : `${n2(p.liq_distance_pct, 2)}% from the mark`}>{price(p.liq)}</span> },
    { key: "upnl", label: "Unrealised P&L", value: (p) => p.unrealised_usd, w: 112, render: (p) => <M v={p.unrealised_usd} /> },
    { key: "pnlpct", label: "P&L %", value: (p) => p.pnl_pct_margin, w: 82, help: "Unrealised P&L ÷ the position's margin on Delta",
      render: (p) => <span title="of the position's margin">{pct(p.pnl_pct_margin, 2)}</span> },
    { key: "stop", label: "Stops", value: (p) => p.stop_cover, w: 112, help: "Contracts covered by resting stop orders on the closing side",
      render: (p) => <span title={`${p.stops_resting} stop order(s) resting${p.safety ? `; safety stop ${p.safety.size} at ${p.safety.trigger}` : ""}`}>
        {`${p.stop_cover} of ${Math.abs(p.size)} covered`}{p.watched ? ` · ${p.watched} watched` : ""}</span> },
    { key: "target", label: "Targets", value: (p) => p.targets_resting, w: 70 },
    { key: "desks", label: "Desk", value: (p) => p.desks.join(", "), align: "l", w: 150,
      render: (p) => p.trades.length ? [...new Set(p.trades.map((t) => t.desk_title))].join(", ") : "—" },
    { key: "strats", label: "Strategy", value: (p) => p.strategies.join(", "), align: "l", w: 160,
      render: (p) => (p.strategies.length > 3 ? `${p.strategies.slice(0, 3).join(", ")} +${p.strategies.length - 3}` : p.strategies.join(", ") || "—") },
    { key: "opened", label: "Entry time (IST)", value: (p) => p.opened_at, align: "l", w: 132, render: (p) => tIST(p.opened_at) },
    { key: "held", label: "Holding", value: (p) => p.held_s, w: 96, render: (p) => dur(p.held_s) },
    { key: "source", label: "Source", value: (p) => p.source, align: "l", w: 132, render: (p) => SOURCE_WORD[p.source] ?? p.source },
    { key: "sync", label: "Sync", value: (p) => p.sync, align: "l", w: 150, render: (p) => <Light s={p.sync} map={LIGHT} /> },
    { key: "prot", label: "Protection", value: (p) => p.protection, align: "l", w: 140, render: (p) => <Light s={p.protection} map={PROT} /> },
  ];
  const fr = d?.fresh?.positions;
  return (
    <Section title="Live positions" poll={live} every="every 2 s" staleAfter={10}
      sub={<>One row per product: Delta nets every desk&apos;s trades in a product into one position, so a position and its P&amp;L appear once; open a row for the trades inside it, its resting orders and its fills. Unrealised P&amp;L is Delta&apos;s own figure.{fr?.stale ? <b className="down">{" "}Delta&apos;s positions read is stale: {fr.error ?? "no fresh answer"}.</b> : null}</>}>
      {d ? (
        <DataTable rows={rows} cols={cols} rowKey={(p) => p.product} name="delta-positions" caption="Live positions"
          expand={(p) => <PositionDetail p={p} orders={d.orders} today={today} />} sort={{ key: "value", dir: -1 }}
          empty="No open position on Delta, and no open trade in the app." />
      ) : null}
    </Section>
  );
}

// ── Live Orders: resting now, Delta's order history, the app's failed requests ──────────────────────────────────

const typeText = (otype: string | null, stype: string | null) =>
  `${(otype ?? "").replace("_order", "")}${stype ? ` · ${stype.replace("_order", "").replace(/_/g, " ")}` : ""}`;

export function OrdersTab({ live, range, filters }: { live: Poll<Live>; range: Range; filters: { product: string; desk: string; strategy: string } }) {
  const [view, setView] = useState<"open" | "history" | "failed">("open");
  const nav = useNav();
  const m = useMoney();
  const [product, setProduct] = useState(filters.product);
  const [desk, setDesk] = useState(filters.desk);
  const hist = usePoll<{ orders: HistOrder[]; note: string; more: boolean; n: number }>(view === "history"
    ? `${TRACKER}/orders${qs({ scope: "history", from: range.from, to: range.to, product, desk, limit: 1000 })}` : null, 30000);
  const failed = usePoll<{ orders: FailedOrder[]; n: number }>(view === "failed"
    ? `${TRACKER}/orders${qs({ scope: "failed", from: range.from, to: range.to, limit: 1000 })}` : null, 30000);
  const open = (live.data?.orders ?? []).filter((o) => (!product || o.product === product) && (!desk || o.desk === desk));
  const products = uniq([...(live.data?.positions ?? []).map((p) => p.product), ...open.map((o) => o.product)]);
  const deskOpts: [string, string][] = Object.entries(live.data?.desks ?? {}).map(([k, v]) => [k, v.title]);
  const bar = (
    <>
      <Select label="Instrument" value={product} set={setProduct} options={products.length ? products : ["BTCUSD", "ETHUSD", "XAUTUSD"]} />
      <Select label="Desk" value={desk} set={setDesk} options={deskOpts} />
    </>
  );
  const openCols: Col<OpenOrder>[] = [
    { key: "id", label: "Exchange id", value: (o) => o.id, align: "l", w: 96 },
    { key: "cid", label: "Client id", value: (o) => o.cid, align: "l", w: 150, render: (o) => <code>{o.cid ?? "—"}</code> },
    { key: "strategy", label: "Strategy", value: (o) => o.strategy, align: "l", w: 96, title: (o) => desc(o) },
    { key: "desk", label: "Desk", value: (o) => o.desk, align: "l", w: 140, render: (o) => (o.desk ? nav.deskTitle(o.desk) : o.kind === "outside" ? "Outside this app" : "—") },
    { key: "product", label: "Instrument", value: (o) => o.product, align: "l", w: 92 },
    { key: "side", label: "Side", value: (o) => o.side, align: "l", w: 60, render: (o) => <span className={o.side === "buy" ? "up" : "down"}>{sideText(o.side)}</span> },
    { key: "type", label: "Type", value: (o) => typeText(o.otype, o.stype), align: "l", w: 140 },
    { key: "role", label: "Role", value: (o) => o.role_text ?? o.kind, align: "l", w: 110,
      render: (o) => <>{o.role_text ?? (o.kind === "outside" ? "Outside this app" : o.kind)}{o.orphan ? <Pill cls="warn">orphaned</Pill> : null}</> },
    { key: "size", label: "Requested", value: (o) => o.size, w: 84 },
    { key: "filled", label: "Filled", value: (o) => o.filled, w: 66 },
    { key: "left", label: "Remaining", value: (o) => o.unfilled, w: 84 },
    { key: "limit", label: "Requested price", value: (o) => Number(o.limit_px) || null, w: 110, render: (o) => price(o.limit_px) },
    { key: "trig", label: "Trigger", value: (o) => Number(o.stop_px) || null, w: 110,
      render: (o) => (o.stop_px ? `${price(o.stop_px)}${o.trig ? ` (${o.trig.replace("_price", "")})` : ""}` : "—") },
    { key: "avg", label: "Avg price", value: (o) => Number(o.avg) || null, w: 92, render: (o) => price(o.avg) },
    { key: "ro", label: "Reduce-only", value: (o) => (o.reduce_only ? "yes" : "no"), w: 92 },
    { key: "created", label: "Created (IST)", value: (o) => o.created, align: "l", w: 132, render: (o) => tIST(o.created) },
    { key: "updated", label: "Updated (IST)", value: (o) => o.updated, align: "l", w: 132, render: (o) => tIST(o.updated) },
    { key: "state", label: "Status", value: (o) => o.state, align: "l", w: 84 },
    { key: "source", label: "Source", value: (o) => o.source, align: "l", w: 150 },
  ];
  const histCols: Col<HistOrder>[] = [
    { key: "id", label: "Exchange id", value: (o) => o.id, align: "l", w: 96 },
    { key: "cid", label: "Client id", value: (o) => o.cid, align: "l", w: 150, render: (o) => <code>{o.cid ?? "—"}</code> },
    { key: "strategy", label: "Strategy", value: (o) => o.strategy, align: "l", w: 92, title: (o) => desc(o) },
    { key: "desk", label: "Desk", value: (o) => o.desk_title ?? (o.kind === "outside" ? "Outside this app" : o.kind), align: "l", w: 140 },
    { key: "product", label: "Instrument", value: (o) => o.product, align: "l", w: 92 },
    { key: "side", label: "Side", value: (o) => o.side, align: "l", w: 60, render: (o) => <span className={o.side === "buy" ? "up" : "down"}>{sideText(o.side)}</span> },
    { key: "type", label: "Type", value: (o) => typeText(o.otype, o.stype), align: "l", w: 140 },
    { key: "role", label: "Role", value: (o) => o.role_text ?? o.kind, align: "l", w: 110 },
    { key: "size", label: "Requested", value: (o) => o.size, w: 84 },
    { key: "filled", label: "Filled", value: (o) => o.filled, w: 66 },
    { key: "left", label: "Remaining", value: (o) => o.unfilled, w: 84 },
    { key: "limit", label: "Requested price", value: (o) => Number(o.limit_px) || null, w: 110, render: (o) => price(o.limit_px) },
    { key: "avg", label: "Avg price", value: (o) => Number(o.avg) || null, w: 92, render: (o) => price(o.avg) },
    { key: "trig", label: "Trigger", value: (o) => Number(o.stop_px) || null, w: 96, render: (o) => price(o.stop_px) },
    { key: "slip", label: "Slippage", value: (o) => o.slippage_bps, w: 90, help: "Fill price against the reference (the plan for an entry, the trigger for a stop), in basis points; + is worse",
      render: (o) => (o.slippage_bps === null ? "—" : <span className={o.slippage_bps > 0 ? "down" : "up"} title={`against ${o.slippage_ref}`}>{`${n2(o.slippage_bps, 1)} bps`}</span>) },
    { key: "lat", label: "Latency", value: (o) => o.latency_s, w: 80, help: "From the desk's decision to the order reaching Delta (entries)", render: (o) => (o.latency_s === null ? "—" : `${n2(o.latency_s, 1)} s`) },
    { key: "fee", label: "Fee", value: (o) => Number(o.fee) || 0, w: 92, render: (o) => m.fmt(Number(o.fee) || 0, { signed: false }) },
    { key: "created", label: "Created (IST)", value: (o) => o.created, align: "l", w: 132, render: (o) => tIST(o.created) },
    { key: "updated", label: "Updated (IST)", value: (o) => o.updated, align: "l", w: 132, render: (o) => tIST(o.updated) },
    { key: "state", label: "Status", value: (o) => o.state, align: "l", w: 84 },
    { key: "why", label: "Rejection / cancel reason", value: (o) => o.cancel, align: "l", w: 170 },
    { key: "source", label: "Source", value: (o) => o.source, align: "l", w: 150 },
  ];
  const failCols: Col<FailedOrder>[] = [
    { key: "at", label: "Time (IST)", value: (o) => o.at, align: "l", w: 132, render: (o) => tIST(o.at) },
    { key: "desk", label: "Desk", value: (o) => nav.deskTitle(o.desk), align: "l", w: 150 },
    { key: "strategy", label: "Strategy", value: (o) => o.strategy, align: "l", w: 96 },
    { key: "product", label: "Instrument", value: (o) => o.product, align: "l", w: 92 },
    { key: "side", label: "Side", value: (o) => sideText(o.side), align: "l", w: 64 },
    { key: "contracts", label: "Requested", value: (o) => o.contracts, w: 84 },
    { key: "price", label: "Planned price", value: (o) => o.plan?.price ?? null, w: 104, render: (o) => price(o.plan?.price ?? null) },
    { key: "status", label: "Status", value: (o) => (o.status === "error" ? "refused / failed" : "not entered"), align: "l", w: 120 },
    { key: "reason", label: "Rejection reason", value: (o) => o.reason, align: "l", w: 360 },
  ];
  return (
    <Section title="Orders" poll={view === "open" ? live : view === "history" ? hist : failed}
      every={view === "open" ? "every 2 s" : "every 30 s"} staleAfter={view === "open" ? 10 : 120}
      right={
        <span className="dtk-seg" role="tablist" aria-label="Orders view">
          {([["open", `Resting now (${live.data?.orders.length ?? "…"})`], ["history", "Delta's order history"], ["failed", "Failed app requests"]] as const).map(([k, t]) => (
            <button key={k} type="button" role="tab" aria-selected={view === k} className={view === k ? "on" : ""} onClick={() => setView(k)}>{t}</button>
          ))}
        </span>
      }>
      {view === "open" ? (
        <DataTable rows={open} cols={openCols} rowKey={(o) => o.id} name="delta-open-orders" toolbar={bar} caption="Orders resting on Delta"
          sort={{ key: "created", dir: -1 }} empty="No order is resting on Delta."
          rowCls={(o) => (o.orphan ? "warn" : o.kind === "outside" ? "ext" : "")}
          expand={(o) => <KV items={[["Lifecycle", `placed ${tIST(o.created)}${o.updated ? `, last changed ${tIST(o.updated)}` : ""}; ${o.state}; ${o.filled} of ${o.size} filled`],
            ["Whose", o.kind === "outside" ? "Outside this app: no trade here owns it" : o.orphan ? "This app's, but its trade is no longer open (orphaned)" : `${nav.deskTitle(o.desk)} · ${o.strategy ?? "—"} (trade ${o.trade_id ?? "—"}, ${o.trade_status ?? "—"})`],
            ["Time in force", o.tif], ["Fee reserved", o.fee], ["Source", o.source]]} />} />
      ) : view === "history" ? (
        <DataTable rows={hist.data?.orders ?? []} cols={histCols} rowKey={(o) => o.id} name="delta-order-history" toolbar={bar}
          caption="Delta's order history" sort={{ key: "created", dir: -1 }} dim={hist.changing}
          note={hist.data ? `${hist.data.note}${hist.data.more ? " More orders exist in this range: narrow the dates or the filters." : ""}` : undefined}
          rowCls={(o) => (o.kind === "outside" ? "ext" : "")}
          expand={(o) => (
            <div>
              <KV items={[["Created", tIST(o.created)], ["Last update", tIST(o.updated)], ["State", `${o.state}${o.cancel ? ` (${o.cancel})` : ""}`],
                ["Delta's P&L on it", o.delta_pnl ? `${o.delta_pnl} (net ${o.delta_net_pnl ?? "—"})` : "—"],
                ["Trade", o.trade_id ? <button type="button" className="dtk-link" onClick={() => nav.trace(o.desk as string, o.trade_id as string)}>{`${o.trade_id} · Trace`}</button> : "—"]]} />
              {o.fills.length ? (
                <table className="dtk-mini">
                  <thead><tr><th className="l">Fill</th><th className="l">Time (IST)</th><th>Size</th><th>Price</th><th>Fee</th><th className="l">Liquidity</th><th>Position after</th></tr></thead>
                  <tbody>{o.fills.map((f) => <tr key={f.id}><td className="l">{f.id}</td><td className="l">{tIST(f.at)}</td><td>{f.size}</td><td>{price(f.price)}</td>
                    <td>{m.fmt(Number(f.fee), { signed: false })}</td><td className="l">{f.role ?? "—"}</td><td>{signed(f.pos_after)}</td></tr>)}</tbody>
                </table>
              ) : <p className="dtk-note">No fill on this order.</p>}
            </div>
          )} />
      ) : (
        <DataTable rows={failed.data?.orders ?? []} cols={failCols} rowKey={(o) => `${o.desk}|${o.trade_id}`} name="delta-failed-requests"
          caption="The app's failed requests" sort={{ key: "at", dir: -1 }} dim={failed.changing}
          note="The app's own record of an entry Delta refused or that did not fill (Delta keeps no order for a refusal)."
          expand={(o) => <KV items={[["Trade", o.trade_id], ["Reason", o.reason], ["Plan", o.plan ? `${o.plan.contracts ?? "?"} at ${o.plan.price ?? "?"}, margin ${o.plan.margin_usd ?? "?"}` : "—"],
            ["Entry order", o.entry_order?.id ?? "none reached Delta"], ["When", `${tIST(o.at)} (${dIST(o.at)})`]]} />}
          empty="No failed request in this range." />
      )}
    </Section>
  );
}

