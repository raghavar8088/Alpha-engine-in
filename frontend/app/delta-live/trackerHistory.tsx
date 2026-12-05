"use client";

// The P&L & Activity Tracker (5 Dec 2026): the Trade History and P&L Analytics tabs. Read only. A trade's P&L is built
// from Delta's own fills where they are all found (exchange-confirmed), else the app's record (marked); the account's
// P&L by day is Delta's ledger plus the change in unrealised, so the account and the strategies are never mixed up.
import { useMemo, useState } from "react";
import { Bars, ChartCard, HBars, Key, LineChart, PairBars, Waterfall, type BarD } from "./trackerCharts";
import { DataTable, KV, type Col } from "./trackerTable";
import { Basis, Empty, Info, M, Section, Select, Stat, uniq, useNav, type Filters } from "./trackerBits";
import { TRACKER, addDays, dayText, desc, dur, n2, pct, price, qs, sideText, signed, tIST, useMoney, usePoll,
  type Analytics, type FillRow, type OtherRow, type Range, type TradeRow, type Trades } from "./trackerData";
import { DayCalendar } from "../premium-strategies/dailyStrip";

const BASIS_OPTS: [string, string][] = [["confirmed", "Exchange-confirmed"], ["app", "App-calculated"], ["estimated", "Estimated"], ["open", "Open"]];
const WEEKDAY = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const lastOfMonth = (ym: string) => {
  const [y, mo] = ym.split("-").map(Number);
  return new Date(Date.UTC(y, mo, 0)).toISOString().slice(0, 10);
};

// ── Trade History ────────────────────────────────────────────────────────────────────────────────────────────────

function TradeDetail({ t }: { t: TradeRow }) {
  const m = useMoney();
  const nav = useNav();
  return (
    <div>
      <KV items={[
        ["Trade", `${t.desk_title} · ${t.id}`],
        ["Strategy", desc(t)],
        ["How it closed", t.how === "open" ? "still open" : `${t.how}${t.exit_reason ? ` (${t.exit_reason})` : ""}`],
        ["Signal → decision → entry", `${tIST(t.signal_at)} → ${tIST(t.decided_at)} → ${tIST(t.entry_at)}`],
        ["Planned entry", t.plan_px === null ? "—" : `${price(t.plan_px)}; filled ${price(t.entry_px)} (slippage ${t.slippage_bps === null ? "—" : `${n2(t.slippage_bps, 1)} bps`}, ${m.fmt(t.slippage_usd, { signed: true })})`],
        ["Stop / target", `${price(t.stop)} / ${price(t.target)}${t.rr_planned === null ? "" : ` (planned 1:${n2(t.rr_planned, 1)})`}`],
        ["Margin", m.fmt(t.margin, { signed: false })],
        ["Gross P&L", <M key="g" v={t.gross} />],
        ["Fees", <span key="f">{`${m.fmt(t.fees, { signed: false })} (entry ${m.fmt(t.entry_fee, { signed: false })}, exit ${m.fmt(t.exit_fee, { signed: false })}; GST ${m.fmt(t.gst, { signed: false })})`}</span>],
        ["Funding (estimated share)", <M key="fu" v={t.funding_est} />],
        ["Net P&L", <M key="n" v={t.net} />],
        ["The app's own net", <span key="a"><M v={t.app_net} />{t.diff_vs_app ? <> (difference <M v={t.diff_vs_app} />)</> : null}</span>],
        ["R multiple", t.r === null ? "—" : `${n2(t.r, 2)} R`],
        ["Delta's fills found", `${t.own_fills}`],
        ["Entry order on Delta", t.entry_order],
        ["Best / worst while open (MFE / MAE)", t.mfe === null && t.mae === null ? "Trace reads them from Delta's 1-minute candles" : `${m.fmt(t.mfe, { signed: true })} / ${m.fmt(t.mae, { signed: true })}`],
        ["Basis", <Basis key="b" b={t.basis} />],
      ]} />
      <div className="dtk-acts">
        <button type="button" className="dtk-btn" onClick={() => nav.trace(t.desk, t.id)}>Trace this trade</button>
        <button type="button" className="dtk-btn" onClick={() => nav.strategy(t.desk, t.strategy, t.mkt)}>{`Strategy ${t.strategy}`}</button>
      </div>
    </div>
  );
}

export function TradesTab({ range, filters }: { range: Range; filters: Filters }) {
  const m = useMoney();
  const nav = useNav();
  const [view, setView] = useState<"app" | "other" | "fills">(filters.kind === "outside" || filters.kind === "other" ? "other"
    : filters.kind === "fills" ? "fills" : "app");
  const [desk, setDesk] = useState(filters.desk);
  const [strategy, setStrategy] = useState(filters.strategy);
  const [product, setProduct] = useState(filters.product);
  const [basis, setBasis] = useState("");
  const [status, setStatus] = useState("");
  const [fkind, setFkind] = useState("");
  const tr = usePoll<Trades>(view !== "fills" ? `${TRACKER}/trades${qs({ from: range.from, to: range.to, desk, strategy, product,
    basis, status, q: filters.q, limit: 5000 })}` : null, 30000);
  const fl = usePoll<{ fills: FillRow[]; n: number; earliest: number | null; copied_to: number | null }>(view === "fills"
    ? `${TRACKER}/fills${qs({ from: range.from, to: range.to, product, desk, strategy, kind: fkind, limit: 3000 })}` : null, 30000);
  const d = tr.data;
  const strategies = useMemo(() => uniq([strategy, ...(d?.trades ?? []).map((t) => t.strategy)]), [d, strategy]);
  const products = uniq(["BTCUSD", "ETHUSD", "XAUTUSD", product, ...(d?.trades ?? []).map((t) => t.product)]);
  const filt = (
    <>
      <Select label="Desk" value={desk} set={setDesk} options={nav.desks} />
      <Select label="Strategy" value={strategy} set={setStrategy} options={strategies} />
      <Select label="Instrument" value={product} set={setProduct} options={products} />
      {view === "app" ? (
        <>
          <Select label="Basis" value={basis} set={setBasis} options={BASIS_OPTS} />
          <Select label="Status" value={status} set={setStatus} options={[["closed", "Closed"], ["open", "Open"]]} />
        </>
      ) : null}
      {view === "fills" ? (
        <Select label="Whose" value={fkind} set={setFkind} options={[["app", "This app's trades"], ["outside", "Outside this app"],
          ["safety", "Safety stop (this app)"], ["fix", "Page fixes (this app)"], ["unknown_app", "This app's id, no trade"],
          ["unlinked", "Order not read yet"], ["unattributed", "Order no longer served"]]} />
      ) : null}
    </>
  );
  const cols: Col<TradeRow>[] = [
    { key: "closed", label: "Closed (IST)", value: (t) => t.exit_at, align: "l", w: 132, render: (t) => (t.exit_at ? tIST(t.exit_at) : <span className="dtk-pill info">open</span>) },
    { key: "desk", label: "Desk", value: (t) => t.desk_title, align: "l", w: 150 },
    { key: "strategy", label: "Strategy", value: (t) => t.strategy, align: "l", w: 92, title: (t) => desc(t),
      render: (t) => <button type="button" className="dtk-link" onClick={(e) => { e.stopPropagation(); nav.strategy(t.desk, t.strategy, t.mkt); }}>{t.strategy}</button> },
    { key: "product", label: "Instrument", value: (t) => t.product, align: "l", w: 88 },
    { key: "dir", label: "Direction", value: (t) => t.direction, align: "l", w: 74, render: (t) => <span className={t.side > 0 ? "up" : "down"}>{t.direction}</span> },
    { key: "qty", label: "Contracts", value: (t) => t.contracts, w: 78 },
    { key: "entry", label: "Entry", value: (t) => t.entry_px, w: 92, render: (t) => price(t.entry_px) },
    { key: "exit", label: "Exit", value: (t) => t.exit_px, w: 92, render: (t) => price(t.exit_px) },
    { key: "opened", label: "Entry time (IST)", value: (t) => t.entry_at, align: "l", w: 132, render: (t) => tIST(t.entry_at) },
    { key: "held", label: "Held", value: (t) => t.held_s, w: 92, render: (t) => dur(t.held_s) },
    { key: "gross", label: "Gross P&L", value: (t) => t.gross, w: 100, render: (t) => <M v={t.gross} /> },
    { key: "fees", label: "Fees", value: (t) => t.fees, w: 88, render: (t) => m.fmt(t.fees, { signed: false }), help: "Delta's fees on the trade's fills, GST included" },
    { key: "funding", label: "Funding (est.)", value: (t) => t.funding_est, w: 100, render: (t) => <M v={t.funding_est} />,
      help: "The trade's estimated share of the funding Delta charged on the netted position" },
    { key: "net", label: "Net P&L", value: (t) => (t.status === "closed" ? t.net : t.unrealised), w: 104,
      render: (t) => (t.status === "closed" ? <M v={t.net} /> : <span title="unrealised, still open"><M v={t.unrealised} /> *</span>) },
    { key: "app", label: "App's net", value: (t) => t.app_net, w: 96, render: (t) => <M v={t.app_net} />, help: "The trade record's own net figure" },
    { key: "diff", label: "Vs app", value: (t) => t.diff_vs_app, w: 84, render: (t) => (t.diff_vs_app ? <M v={t.diff_vs_app} /> : "—"),
      help: "Exchange-confirmed net minus the app's own figure" },
    { key: "ret", label: "Return %", value: (t) => t.ret_pct, w: 84, render: (t) => pct(t.ret_pct, 2), help: "Net P&L ÷ the trade's margin" },
    { key: "r", label: "R", value: (t) => t.r, w: 64, render: (t) => (t.r === null ? "—" : n2(t.r, 2)), help: "Net P&L in units of the planned risk (entry to stop)" },
    { key: "why", label: "Exit reason", value: (t) => t.exit_reason ?? t.how, align: "l", w: 130 },
    { key: "slip", label: "Slippage", value: (t) => t.slippage_bps, w: 84, render: (t) => (t.slippage_bps === null ? "—" : `${n2(t.slippage_bps, 1)} bps`) },
    { key: "basis", label: "Basis", value: (t) => t.basis, align: "l", w: 136, render: (t) => <Basis b={t.basis} /> },
    { key: "source", label: "Source", value: (t) => t.source, align: "l", w: 96 },
  ];
  const otherCols: Col<OtherRow>[] = [
    { key: "at", label: "Time (IST)", value: (o) => o.entry_at, align: "l", w: 132, render: (o) => tIST(o.entry_at) },
    { key: "kind", label: "Whose", value: (o) => o.kind_text, align: "l", w: 150 },
    { key: "id", label: "Order", value: (o) => o.id, align: "l", w: 90 },
    { key: "product", label: "Instrument", value: (o) => o.product, align: "l", w: 88 },
    { key: "dir", label: "Side", value: (o) => o.direction, align: "l", w: 64, render: (o) => <span className={o.side === "buy" ? "up" : "down"}>{o.direction}</span> },
    { key: "qty", label: "Contracts", value: (o) => o.contracts, w: 80 },
    { key: "px", label: "Price", value: (o) => o.price, w: 92, render: (o) => price(o.price) },
    { key: "pos", label: "Position", value: (o) => o.pos_after, w: 120, render: (o) => `${signed(o.pos_before)} → ${signed(o.pos_after)}` },
    { key: "fees", label: "Fees", value: (o) => o.fees, w: 88, render: (o) => m.fmt(o.fees, { signed: false }) },
    { key: "fills", label: "Fills", value: (o) => o.fills, w: 56 },
    { key: "source", label: "Source", value: (o) => o.source, align: "l", w: 170 },
  ];
  const fillCols: Col<FillRow>[] = [
    { key: "at", label: "Time (IST)", value: (f) => f.at, align: "l", w: 132, render: (f) => tIST(f.at) },
    { key: "product", label: "Instrument", value: (f) => f.product, align: "l", w: 88 },
    { key: "side", label: "Side", value: (f) => f.side, align: "l", w: 56, render: (f) => <span className={f.side === "buy" ? "up" : "down"}>{sideText(f.side)}</span> },
    { key: "size", label: "Size", value: (f) => f.size, w: 60 },
    { key: "price", label: "Price", value: (f) => Number(f.price), w: 92, render: (f) => price(f.price) },
    { key: "fee", label: "Fee", value: (f) => Number(f.fee) || 0, w: 92, render: (f) => m.fmt(Number(f.fee) || 0, { signed: false }) },
    { key: "liq", label: "Liquidity", value: (f) => f.liquidity, align: "l", w: 74 },
    { key: "kind", label: "Whose", value: (f) => f.kind_text, align: "l", w: 150 },
    { key: "role", label: "Role", value: (f) => f.role_text, align: "l", w: 110 },
    { key: "desk", label: "Desk", value: (f) => (f.desk ? nav.deskTitle(f.desk) : ""), align: "l", w: 140 },
    { key: "strategy", label: "Strategy", value: (f) => f.strategy, align: "l", w: 86 },
    { key: "order", label: "Order", value: (f) => f.order_id, align: "l", w: 84 },
    { key: "pos", label: "Position after", value: (f) => f.pos_after, w: 96, render: (f) => signed(f.pos_after) },
    { key: "source", label: "Source", value: (f) => f.source, align: "l", w: 170 },
  ];
  const tot = d?.totals;
  return (
    <Section title="Trade history" poll={view === "fills" ? fl : tr} every="every 30 s" staleAfter={180}
      right={
        <span className="dtk-seg" role="tablist" aria-label="Trade history view">
          {([["app", `This app's trades${d ? ` (${d.n})` : ""}`], ["other", `Orders no strategy owns${tot ? ` (${tot.other_orders})` : ""}`], ["fills", "Every fill"]] as const).map(([k, t]) => (
            <button key={k} type="button" role="tab" aria-selected={view === k} className={view === k ? "on" : ""} onClick={() => setView(k)}>{t}</button>
          ))}
        </span>
      }
      sub="Trades that opened, closed or stayed open in the range. Net P&L is built from Delta's own fills where all of them are found (Exchange-confirmed); otherwise the app's record is shown and marked. Orders no strategy owns (outside this app, the safety stop, page fixes) are kept apart and never put under a strategy.">
      {view !== "fills" && tot ? (
        <div className="dtk-stats tight">
          <Stat k="Closed" v={tot.closed} sub={`${tot.open} open`} />
          <Stat k="Net (confirmed)" v={<M v={tot.net_confirmed} />} sub={`${tot.confirmed} trades`} info={d?.method.confirmed} />
          <Stat k="Net (app / estimated)" v={<M v={tot.net_estimated} />} sub={`${tot.estimated} trades`} />
          <Stat k="The app's own net" v={<M v={tot.app_net} />} info="The trade records' own figure for the same closed trades." />
          <Stat k="Fees" v={m.fmt(tot.fees, { signed: false })} />
          <Stat k="Funding (est.)" v={<M v={tot.funding_est} />} />
          <Stat k="Orders no strategy owns" v={tot.other_orders} sub={<>fees {m.fmt(tot.other_fees, { signed: false })}</>} />
        </div>
      ) : null}
      {view === "app" ? (
        <DataTable rows={d?.trades ?? []} cols={cols} rowKey={(t) => t.key} name="delta-trades" toolbar={filt} caption="This app's trades"
          sort={{ key: "closed", dir: -1 }} dim={tr.changing} expand={(t) => <TradeDetail t={t} />}
          empty="No trade opened, closed or open in this range." note={d && d.n > d.trades.length ? `${d.trades.length} of ${d.n} shown: narrow the dates or the filters.` : undefined} />
      ) : view === "other" ? (
        <DataTable rows={d?.other ?? []} cols={otherCols} rowKey={(o) => `${o.kind}|${o.id}`} name="delta-other-orders" toolbar={filt}
          caption="Orders no strategy owns" sort={{ key: "at", dir: -1 }} dim={tr.changing} rowCls={(o) => (o.kind === "outside" ? "ext" : "")}
          note={desk || strategy ? "Orders no strategy owns are never put under a desk or a strategy: clear those two filters to see them." : undefined}
          empty="No order outside the strategies in this range." />
      ) : (
        <DataTable rows={fl.data?.fills ?? []} cols={fillCols} rowKey={(f) => f.id} name="delta-fills" toolbar={filt} caption="Every fill on Delta"
          sort={{ key: "at", dir: -1 }} dim={fl.changing} rowCls={(f) => (f.kind === "outside" ? "ext" : "")}
          onRow={(f) => (f.kind === "app" && f.desk && f.trade_id ? nav.trace(f.desk, f.trade_id) : undefined)}
          note={fl.data ? `Delta's fills copied from ${tIST(fl.data.earliest)} to ${tIST(fl.data.copied_to)}. Click a fill of this app's trade to trace it.` : undefined}
          empty="No fill in this range." />
      )}
    </Section>
  );
}

// ── P&L Analytics ────────────────────────────────────────────────────────────────────────────────────────────────

type MF = "money" | "cost" | "pct" | "pctu" | "n" | "x";
const METRICS: [string, string, MF][] = [
  ["net_total", "Net P&L", "money"], ["realised_net", "Realised net", "money"], ["return_pct_twr", "Return (time-weighted)", "pct"],
  ["trading_days", "Trading days", "n"], ["profitable_days", "Profitable days", "n"], ["losing_days", "Losing days", "n"],
  ["daily_win_rate", "Daily win rate", "pctu"], ["avg_day", "Average day", "money"], ["avg_day_ret_pct", "Average daily return", "pct"],
  ["best_day", "Best day", "money"], ["worst_day", "Worst day", "money"], ["trades", "Closed trades", "n"],
  ["trade_win_rate", "Trade win rate", "pctu"], ["avg_win", "Average win", "money"], ["avg_loss", "Average loss", "money"],
  ["largest_win", "Largest win", "money"], ["largest_loss", "Largest loss", "money"], ["win_loss_ratio", "Win / loss ratio", "x"],
  ["profit_factor", "Profit factor", "x"], ["expectancy", "Expectancy a trade", "money"], ["max_dd", "Max drawdown", "money"],
  ["max_dd_pct", "Max drawdown %", "pct"], ["current_dd", "Current drawdown", "money"], ["recovery_factor", "Recovery factor", "x"],
  ["max_win_streak", "Longest win streak", "n"], ["max_loss_streak", "Longest loss streak", "n"], ["fees", "Fees (GST incl.)", "money"],
  ["gst", "GST in the fees", "money"], ["funding", "Funding", "money"], ["costs", "Trading costs", "cost"],
  ["costs_pct_gross_profit", "Costs % of gross profit", "pctu"], ["unavailable_days", "Days not worked out", "n"],
];
const EXTRA_HELP: Record<string, string> = {
  profitable_days: "IST days whose net P&L was above zero.", losing_days: "IST days whose net P&L was below zero.",
};

export function AnalyticsTab({ range }: { range: Range }) {
  const m = useMoney();
  const nav = useNav();
  const an = usePoll<Analytics>(`${TRACKER}/analytics${qs({ from: range.from, to: range.to })}`, 60000);
  const a = an.data;
  const [dowBasis, setDowBasis] = useState<"days" | "trades">("days");
  const money = (v: number) => m.fmt(v, { signed: true });
  const metric = (k: string, f: MF) => {
    const v = a?.metrics[k];
    if (v === null || v === undefined || typeof v === "boolean") return { t: "—", cls: "" };
    switch (f) {
      case "money": return { t: m.fmt(v, { signed: true }), cls: v > 0 ? "up" : v < 0 ? "down" : "" };
      case "cost": return { t: m.fmt(v, { signed: false }), cls: v > 0 ? "down" : "" };
      case "pct": return { t: pct(v, 3), cls: v > 0 ? "up" : v < 0 ? "down" : "" };
      case "pctu": return { t: pct(v, 1, false), cls: "" };
      case "x": return { t: n2(v, 2), cls: "" };
      default: return { t: String(v), cls: "" };
    }
  };
  const drillDay = (from: string, to = from) => nav.drill({ tab: "trades", from, to });
  const s = useMemo(() => a?.series ?? [], [a]);
  const avail = s.filter((d) => d.available);
  const short = (d: string) => (s.length > 70 ? d.slice(2, 7) : d.slice(5));
  if (!a) {
    return <Section title="P&L analytics" poll={an} every="every 60 s"><Empty>{an.loading ? "Reading…" : "No analytics yet."}</Empty></Section>;
  }
  const dayBars: BarD[] = s.map((d) => ({ k: d.day, x: short(d.day), v: d.net, title: dayText(d.day),
    tip: d.net === null ? [{ v: "unavailable", label: d.why_missing ?? "" }] : [
      { v: money(d.net), label: "net" }, { v: money(d.realised_net ?? 0), label: "realised, after costs" },
      { v: money(d.unreal_change ?? 0), label: "change in unrealised" }, { v: `${d.fills}`, label: "fills" }] }));
  const wf = [
    { k: "gross", label: "Gross", v: a.gross_vs_net.gross },
    { k: "fees", label: "Fees", v: a.costs.fees },
    { k: "funding", label: "Funding", v: a.costs.funding_paid + a.costs.funding_received },
    { k: "other", label: "Other", v: a.costs.other_trading },
    { k: "net", label: "Net", v: a.gross_vs_net.net, total: true },
  ];
  const dow = WEEKDAY.map((w, i) => {
    const dd = a.by_weekday_days.find((x) => x.weekday === i);
    const tt = a.by_weekday_trades.find((x) => x.weekday === i);
    return dowBasis === "days"
      ? { k: w, x: w, v: dd && dd.days ? dd.net : null, title: w,
        tip: [{ v: dd ? money(dd.net) : "—", label: "net (account)" }, { v: dd?.avg === null || !dd ? "—" : money(dd.avg), label: "a day on average" }, { v: `${dd?.days ?? 0}`, label: "days" }] }
      : { k: w, x: w, v: tt && tt.trades ? tt.net : null, title: w,
        tip: [{ v: tt ? money(tt.net) : "—", label: "net of the trades closed" }, { v: `${tt?.trades ?? 0}`, label: "trades" }, { v: tt?.win_pct === null || !tt ? "—" : `${n2(tt.win_pct, 1)}%`, label: "won" }] };
  });
  return (
    <>
      <Section title="P&L analytics" poll={an} every="every 60 s" staleAfter={300}
        sub={<>{`${dayText(a.from)} – ${dayText(a.to)} (IST days). `}{a.method.net}{" "}<Info text={`${a.method.return} ${a.method.drawdown} ${a.method.costs}`} label="How these are worked out" />
          {a.coverage.days_unavailable.length ? <b className="down">{` ${a.coverage.days_unavailable.length} day(s) could not be worked out and are left out (never counted as zero).`}</b> : null}
          {a.coverage.first_day && a.coverage.first_day > a.from ? ` Delta's history this tracker read starts ${dayText(a.coverage.first_day)}.` : ""}</>}>
        <div className="dtk-metrics">
          {METRICS.map(([k, label, f]) => {
            const x = metric(k, f);
            return <Stat key={k} k={label} v={x.t} cls={x.cls} info={a.help[k] ?? EXTRA_HELP[k]} />;
          })}
        </div>
      </Section>

      <div className="dtk-charts">
        <ChartCard title="1 · Equity curve" wide sub="Delta's equity at the end of each IST day (wallet + open unrealised). Deposits and withdrawals move it; the cumulative net beside it does not."
          table={{ head: ["Day", "Equity", "Wallet", "Cumulative net"], rows: s.map((d) => [d.day, d.equity_end, d.balance_end, d.cum]) }}
          legend={<><Key color="var(--chart-s1)" label="Equity" line /></>}>
          <LineChart label="Equity at the end of each day" name="equity" data={s.map((d) => ({ k: d.day, x: short(d.day), v: d.equity_end, title: dayText(d.day),
            extra: [{ v: money(d.cum), label: "cumulative net" }, { v: d.balance_end === null ? "—" : m.fmt(d.balance_end, { signed: false }), label: "wallet" }] }))}
            fmt={(v) => m.fmt(v, { signed: false })} axis={m.axis} onPick={(k) => drillDay(k)} />
        </ChartCard>

        <ChartCard title="2 · Daily net P&L" wide sub="Click a day for its trades."
          table={{ head: ["Day", "Net", "Realised after costs", "Unrealised change", "Fills"], rows: s.map((d) => [d.day, d.net, d.realised_net, d.unreal_change, d.fills]) }}>
          <Bars label="Daily net P&L" data={dayBars} fmt={money} axis={m.axis} onPick={(d) => drillDay(d.k)} />
        </ChartCard>

        <ChartCard title="3 · Daily return %" sub="Each day's net ÷ its equity at 00:00 IST."
          table={{ head: ["Day", "Return %", "Chained %"], rows: s.map((d) => [d.day, d.ret_pct, d.twr_pct ?? null]) }}>
          <Bars label="Daily return %" data={s.map((d) => ({ k: d.day, x: short(d.day), v: d.ret_pct, title: dayText(d.day),
            tip: [{ v: pct(d.ret_pct, 3), label: "that day" }, { v: pct(d.twr_pct ?? null, 3), label: "chained to then" }] }))}
            fmt={(v) => pct(v, 3)} axis={(v) => `${n2(v, Math.abs(v) < 1 ? 2 : 1)}%`} onPick={(d) => drillDay(d.k)} />
        </ChartCard>

        <ChartCard title="4 · Monthly net P&L" table={{ head: ["Month", "Net", "Days"], rows: a.months.map((x) => [x.month, x.net, x.days]) }}>
          <Bars label="Monthly net P&L" data={a.months.map((x) => ({ k: x.month, x: x.month, v: x.net, title: x.month,
            tip: [{ v: money(x.net), label: "net" }, { v: `${x.days}`, label: "days" }] }))}
            fmt={money} axis={m.axis} onPick={(d) => drillDay(`${d.k}-01`, lastOfMonth(d.k))} />
        </ChartCard>

        <ChartCard title="5 · Calendar" wide sub="Each IST day's net P&L, green for profit and red for loss, darker for bigger."
          table={{ head: ["Day", "Net"], rows: avail.map((d) => [d.day, d.net]) }}>
          {avail.length ? (
            <div className="dtk-cal">
              <DayCalendar days={avail.filter((d) => d.net !== null).map((d) => ({ date: d.day, pnl: d.net as number, trades: d.fills }))}
                money={(v) => m.fmt(v, { signed: true })} months={6} />
            </div>
          ) : <div className="dtk-chart-empty">No day in this range.</div>}
        </ChartCard>

        <ChartCard title="6 · Weekly net P&L" sub="Weeks start on Monday (IST)." table={{ head: ["Week of", "Net", "Days"], rows: a.weeks.map((x) => [x.week, x.net, x.days]) }}>
          <Bars label="Weekly net P&L" data={a.weeks.map((x) => ({ k: x.week, x: x.week.slice(5), v: x.net, title: `Week of ${dayText(x.week)}`,
            tip: [{ v: money(x.net), label: "net" }, { v: `${x.days}`, label: "days" }] }))}
            fmt={money} axis={m.axis} onPick={(d) => drillDay(d.k, addDays(d.k, 6))} />
        </ChartCard>

        <ChartCard title="7 · By instrument" sub="The account's net by product (Delta's ledger and marks). Click for its trades."
          table={{ head: ["Instrument", "Net", "Realised", "Fees", "Funding", "Unrealised change", "Volume", "Fills"],
            rows: a.by_product.map((x) => [x.product, x.net, x.realised, x.fees, x.funding, x.unreal_change, x.volume, x.fills]) }}>
          <HBars label="Net P&L by instrument" rows={a.by_product.map((x) => ({ k: x.product, label: x.product, sub: `${x.fills} fills · fees ${m.fmt(x.fees, { signed: false })}`, v: x.net }))}
            fmt={money} onPick={(r) => nav.drill({ tab: "trades", product: r.k })} />
        </ChartCard>

        <ChartCard title="8 · By strategy" sub="Each strategy's closed trades, net of fees (Delta's fills). Click for its trades."
          table={{ head: ["Desk", "Strategy", "Instrument", "Trades", "Net", "Win %", "Fees"],
            rows: a.by_strategy.map((x) => [x.desk_title, x.strategy, x.product, x.trades, x.net, x.win_pct, x.fees]) }}>
          <HBars label="Net P&L by strategy" rows={[...a.by_strategy].sort((p, q) => q.net - p.net).map((x) => ({ k: `${x.desk}|${x.strategy}|${x.product}`,
            label: x.strategy, sub: `${x.desk_title} · ${x.product} · ${x.trades} trades`, v: x.net }))}
            fmt={money} onPick={(r) => { const [dk, st, pr] = r.k.split("|"); nav.drill({ tab: "trades", desk: dk, strategy: st, product: pr }); }} />
        </ChartCard>

        <ChartCard title="9 · By desk" table={{ head: ["Desk", "Trades", "Net", "Win %", "Gross", "Fees"], rows: a.by_desk.map((x) => [x.desk_title, x.trades, x.net, x.win_pct, x.gross, x.fees]) }}>
          <HBars label="Net P&L by desk" rows={a.by_desk.map((x) => ({ k: x.desk, label: x.desk_title, sub: `${x.trades} trades · ${x.win_pct === null ? "—" : `${n2(x.win_pct, 1)}% won`}`, v: x.net }))}
            fmt={money} onPick={(r) => nav.drill({ tab: "trades", desk: r.k })} />
        </ChartCard>

        <ChartCard title="10 · Realised vs unrealised" sub={<>Realised after costs <M v={a.realised_vs_unrealised.realised_net} /> · change in unrealised <M v={a.realised_vs_unrealised.unreal_change} /> · open now <M v={a.realised_vs_unrealised.open_now} /></>}
          legend={<><Key color="var(--chart-s1)" label="Realised, after costs" /><Key color="var(--chart-s2)" label="Change in unrealised" /></>}
          table={{ head: ["Day", "Realised after costs", "Unrealised change"], rows: s.map((d) => [d.day, d.realised_net, d.unreal_change]) }}>
          <PairBars label="Realised and unrealised by day" names={["realised, after costs", "change in unrealised"]}
            data={s.map((d) => ({ k: d.day, x: short(d.day), a: d.realised_net, b: d.unreal_change, title: dayText(d.day) }))}
            fmt={money} axis={m.axis} onPick={(k) => drillDay(k)} />
        </ChartCard>

        <ChartCard title="11 · Gross to net" sub={<>Gross P&L (realised + change in unrealised), less each cost, to net. The strategies&apos; own trades: gross <M v={a.gross_vs_net.trades_gross} />, net <M v={a.gross_vs_net.trades_net} />.</>}
          table={{ head: ["Step", "Amount"], rows: wf.map((x) => [x.label, x.v]) }}>
          <Waterfall label="Gross to net P&L" steps={wf} fmt={money} axis={m.axis} />
        </ChartCard>

        <ChartCard title="12 · Fees and funding" sub={<>Fees <M v={a.costs.fees} /> (ex GST <M v={a.costs.fees_ex_gst} />, GST <M v={a.costs.gst} />) · funding paid <M v={a.costs.funding_paid} />, received <M v={a.costs.funding_received} /> · other <M v={a.costs.other_trading} /></>}
          legend={<><Key color="var(--chart-s1)" label="Fees" /><Key color="var(--chart-s2)" label="Funding" /></>}
          table={{ head: ["Day", "Fees", "Funding", "Other"], rows: s.map((d) => [d.day, d.fees, d.funding, d.other]) }}>
          <PairBars label="Fees and funding by day" names={["fees", "funding"]}
            data={s.map((d) => ({ k: d.day, x: short(d.day), a: d.fees, b: d.funding, title: dayText(d.day) }))} fmt={money} axis={m.axis} />
        </ChartCard>

        <ChartCard title="13 · Drawdown" wide sub="Cumulative net P&L below its running peak (dollars); the tooltip adds the % fall of the time-weighted return."
          table={{ head: ["Day", "Drawdown", "Drawdown %", "Cumulative net"], rows: s.map((d) => [d.day, d.dd, d.dd_pct, d.cum]) }}>
          <LineChart label="Drawdown" name="drawdown" below color="var(--chart-down)" data={s.map((d) => ({ k: d.day, x: short(d.day), v: d.dd, title: dayText(d.day),
            extra: [{ v: pct(d.dd_pct, 2), label: "of the time-weighted return" }, { v: money(d.cum), label: "cumulative net" }] }))}
            fmt={money} axis={m.axis} onPick={(k) => drillDay(k)} />
        </ChartCard>

        <ChartCard title="14 · Long vs short" table={{ head: ["Side", "Trades", "Net", "Win %", "Gross", "Fees"], rows: a.by_side.map((x) => [x.side, x.trades, x.net, x.win_pct, x.gross, x.fees]) }}>
          <HBars label="Net P&L long and short" rows={a.by_side.map((x) => ({ k: x.side, label: x.side, sub: `${x.trades} trades · ${x.win_pct === null ? "—" : `${n2(x.win_pct, 1)}% won`}`, v: x.net }))} fmt={money} />
        </ChartCard>

        <ChartCard title="15 · By hour (IST)" sub="Closed trades by the hour they opened."
          table={{ head: ["Hour", "Trades", "Net", "Win %"], rows: a.by_hour.map((x) => [x.hour, x.trades, x.net, x.win_pct]) }}>
          <Bars label="Net P&L by hour of entry" data={Array.from({ length: 24 }, (_, h) => {
            const x = a.by_hour.find((y) => y.hour === h);
            return { k: String(h), x: String(h).padStart(2, "0"), v: x && x.trades ? x.net : null, title: `${String(h).padStart(2, "0")}:00–${String(h).padStart(2, "0")}:59 IST`,
              tip: [{ v: x ? money(x.net) : "—", label: "net" }, { v: `${x?.trades ?? 0}`, label: "trades" }, { v: x?.win_pct === null || !x ? "—" : `${n2(x.win_pct, 1)}%`, label: "won" }] };
          })} fmt={money} axis={m.axis} />
        </ChartCard>

        <ChartCard title="16 · Day of the week" sub={
          <span className="dtk-seg sm" role="tablist" aria-label="Day of the week basis">
            {([["days", "The account's days"], ["trades", "Closed trades"]] as const).map(([k, t]) => (
              <button key={k} type="button" role="tab" aria-selected={dowBasis === k} className={dowBasis === k ? "on" : ""} onClick={() => setDowBasis(k)}>{t}</button>
            ))}
          </span>}
          table={{ head: ["Day", "Account net", "Days", "Trades' net", "Trades"], rows: WEEKDAY.map((w, i) => {
            const dd = a.by_weekday_days.find((x) => x.weekday === i); const tt = a.by_weekday_trades.find((x) => x.weekday === i);
            return [w, dd?.net ?? null, dd?.days ?? 0, tt?.net ?? null, tt?.trades ?? 0];
          }) }}>
          <Bars label="Net P&L by day of the week" data={dow} fmt={money} axis={m.axis} />
        </ChartCard>
      </div>
    </>
  );
}
