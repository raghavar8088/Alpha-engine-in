"use client";

// The P&L & Activity Tracker (5 Dec 2026): Strategy Performance (and one strategy's detail), the Wallet Ledger,
// Connection Health and Errors & Alerts. Read only: a strategy's switch is shown, never changed here.
import { useEffect, useMemo, useState } from "react";
import { Bars, ChartCard, HBars, LineChart } from "./trackerCharts";
import { DataTable, KV, type Col } from "./trackerTable";
import { Basis, Drawer, Empty, Light, M, Pill, Section, Select, Stat, uniq, useNav, type Filters } from "./trackerBits";
import { HEALTH_LIGHT, LIGHT, SEVERITY, TRACKER, ago, dayText, desc, dur, n2, pct, price, qs, tIST, useMoney, useNow, usePoll,
  type Alert, type Alerts, type Check, type Coverage, type Health, type Ledger, type LedgerRow, type Range, type StratDetail,
  type StratRow, type Strategies, type TradeRow } from "./trackerData";
import { apiFetch } from "../../lib/api";
import { PremiumAllButton, PremiumButton, PremiumFeed, PremiumUnder, usePremiumView } from "./PremiumUnder";

// ── Strategy Performance ─────────────────────────────────────────────────────────────────────────────────────────

const STATUS_WORD: Record<string, string> = { on: "ON", off: "OFF", dropped: "No longer picked" };

export function StrategiesTab({ range, filters }: { range: Range; filters: Filters }) {
  const m = useMoney();
  const nav = useNav();
  const all = range.preset === "all";
  const sp = usePoll<Strategies>(`${TRACKER}/strategies${all ? "" : qs({ from: range.from, to: range.to })}`, 60000);
  const [desk, setDesk] = useState(filters.desk);
  const [product, setProduct] = useState(filters.product);
  const [status, setStatus] = useState("");
  const [traded, setTraded] = useState("traded");
  const prem = usePremiumView();      // each strategy's paper row of the Premium Strategies page (1 Jan 2027)
  const isTg = (r: StratRow) => r.desk.startsWith("tg_");      // a Telegram channel is not a Premium strategy
  const d = sp.data;
  const rows = useMemo(() => (d?.strategies ?? []).filter((r) => (!desk || r.desk === desk) && (!product || r.product === product)
    && (!status || r.status === status) && (traded !== "traded" || r.trades > 0)), [d, desk, product, status, traded]);
  const products = uniq((d?.strategies ?? []).map((r) => r.product));
  const cols: Col<StratRow>[] = [
    { key: "rank", label: "Rank", value: (r) => r.rank, w: 56 },
    { key: "strategy", label: "Strategy", value: (r) => r.strategy, align: "l", w: 92, title: (r) => desc(r),
      render: (r) => <button type="button" className="dtk-link" onClick={(e) => { e.stopPropagation(); nav.strategy(r.desk, r.strategy, r.mkt); }}>{r.strategy}</button> },
    { key: "premium", label: "Premium", value: () => null, align: "l", w: 190, sortable: false, act: true,
      render: (r) => (isTg(r) ? "—" : <PremiumButton view={prem} id={r.key} />) },
    { key: "name", label: "Name", value: (r) => r.strategy_name, align: "l", w: 200 },
    { key: "desk", label: "Desk", value: (r) => r.desk_title, align: "l", w: 150 },
    { key: "product", label: "Instrument", value: (r) => r.product, align: "l", w: 86 },
    { key: "status", label: "Switch", value: (r) => r.status, align: "l", w: 112,
      render: (r) => <><Pill cls={r.status === "on" && r.desk_mode === "live" ? "live" : ""}>{STATUS_WORD[r.status] ?? r.status}</Pill>{r.desk_mode !== "live" ? <small>{` desk ${r.desk_mode}`}</small> : null}</> },
    { key: "trades", label: "Trades", value: (r) => r.trades, w: 66 },
    { key: "open", label: "Open", value: (r) => r.open, w: 56 },
    { key: "wins", label: "Won", value: (r) => r.wins, w: 56 },
    { key: "losses", label: "Lost", value: (r) => r.losses, w: 56 },
    { key: "winpct", label: "Win %", value: (r) => r.win_pct, w: 66, render: (r) => (r.win_pct === null ? "—" : `${n2(r.win_pct, 1)}%`) },
    { key: "gross", label: "Gross", value: (r) => r.gross, w: 92, render: (r) => <M v={r.gross} /> },
    { key: "fees", label: "Fees", value: (r) => r.fees, w: 84, render: (r) => m.fmt(r.fees, { signed: false }) },
    { key: "funding", label: "Funding (est.)", value: (r) => r.funding_est, w: 100, render: (r) => <M v={r.funding_est} /> },
    { key: "net", label: "Net P&L", value: (r) => r.net, w: 96, render: (r) => <M v={r.net} />, help: "Closed trades, after fees (Delta's fills)" },
    { key: "unreal", label: "Unrealised", value: (r) => r.unrealised, w: 92, render: (r) => <M v={r.unrealised} /> },
    { key: "total", label: "Total", value: (r) => r.total, w: 92, render: (r) => <M v={r.total} />, help: "Net + funding share + unrealised" },
    { key: "app", label: "App's net", value: (r) => r.app_net, w: 92, render: (r) => <M v={r.app_net} /> },
    { key: "ret", label: "Return %", value: (r) => r.ret_pct, w: 84, render: (r) => pct(r.ret_pct, 2), help: "Net ÷ the most margin its trades held at one time" },
    { key: "avgday", label: "Avg a day", value: (r) => r.avg_day, w: 88, render: (r) => <M v={r.avg_day} /> },
    { key: "avgdayret", label: "Avg % a day", value: (r) => r.avg_day_ret_pct, w: 92, render: (r) => pct(r.avg_day_ret_pct, 3) },
    { key: "pf", label: "Profit factor", value: (r) => r.pf, w: 92, render: (r) => (r.pf === null ? "—" : n2(r.pf, 2)) },
    { key: "dd", label: "Max drawdown", value: (r) => r.max_dd, w: 100, render: (r) => <M v={r.max_dd} /> },
    { key: "exec", label: "Executed", value: (r) => r.exec_rate, w: 84, render: (r) => (r.exec_rate === null ? "—" : `${n2(r.exec_rate, 0)}%`),
      help: "Entries filled ÷ entries sent" },
    { key: "sent", label: "Sent", value: (r) => r.sent, w: 56 },
    { key: "rej", label: "Refused", value: (r) => r.rejected, w: 70, cls: (r) => (r.rejected ? "down" : "") },
    { key: "skip", label: "Skipped", value: (r) => r.skipped, w: 70 },
    { key: "slip", label: "Slippage", value: (r) => r.slippage_bps, w: 84, render: (r) => (r.slippage_bps === null ? "—" : `${n2(r.slippage_bps, 1)} bps`) },
    { key: "margin", label: "Margin now", value: (r) => r.margin_open, w: 92, render: (r) => m.fmt(r.margin_open, { signed: false }) },
    { key: "peak", label: "Peak margin", value: (r) => r.margin_peak, w: 92, render: (r) => m.fmt(r.margin_peak, { signed: false }) },
    { key: "est", label: "Estimated", value: (r) => r.estimated, w: 80, help: "Trades whose P&L is the app's figure (Delta's fills not all found)" },
    { key: "recon", label: "App vs Delta", value: (r) => r.recon, align: "l", w: 170, render: (r) => (r.recon ? <Light s={r.recon} map={LIGHT} /> : "—") },
  ];
  const avs = d?.account_vs_strategies;
  const top = rows.filter((r) => r.trades > 0);
  return (
    <>
      <Section title="Strategy performance" poll={sp} every="every 60 s" staleAfter={300}
        sub={<>{d ? `${d.from && d.to ? `${dayText(d.from)} – ${dayText(d.to)}` : "All time"}. ` : ""}Each strategy&apos;s real-money trades on each desk, from Delta&apos;s fills. {d?.method.strategy_return}</>}>
        {avs ? (
          <div className="dtk-stats tight">
            <Stat k="Account realised, after costs" v={<M v={avs.account_realised_net} />} info="Delta's ledger: every order on the account and all funding." />
            <Stat k="The strategies' net" v={<M v={avs.strategies_net} />} sub={<>funding share <M v={avs.strategies_funding_est} /></>} />
            <Stat k="Difference" v={<M v={avs.difference} />} info={`Explained by ${avs.explained_by}.`} />
            <Stat k="Strategies traded" v={top.length} sub={`${top.filter((r) => r.net > 0).length} in profit`} />
          </div>
        ) : null}
        {rows.length ? <PremiumAllButton view={prem} /> : null}
        <PremiumFeed view={prem} rows={rows.filter((r) => !isTg(r)).map((r) => ({ acct: r.strategy, mkt: r.mkt, id: r.key }))} />
        <DataTable rows={rows} cols={cols} rowKey={(r) => r.key} name="delta-strategies"
          under={(r) => (!isTg(r) && prem.on(r.key) ? <PremiumUnder under={r.key} acct={r.strategy} mkt={r.mkt} /> : null)} caption="Strategy leaderboard" sort={{ key: "rank", dir: 1 }}
          dim={sp.changing} onRow={(r) => nav.strategy(r.desk, r.strategy, r.mkt)}
          toolbar={<>
            <Select label="Desk" value={desk} set={setDesk} options={nav.desks} />
            <Select label="Instrument" value={product} set={setProduct} options={products} />
            <Select label="Switch" value={status} set={setStatus} options={[["on", "ON"], ["off", "OFF"]]} />
            <Select label="Show" value={traded} set={setTraded} options={[["traded", "Traded in the range"]]} all="Every strategy" />
          </>}
          empty="No strategy traded in this range." />
      </Section>
      {top.length ? (
        <div className="dtk-charts">
          <ChartCard title="Net P&L by strategy" sub="Click one for its detail." table={{ head: ["Strategy", "Desk", "Net"], rows: top.map((r) => [r.strategy, r.desk_title, r.net]) }}>
            <HBars label="Net P&L by strategy" rows={[...top].sort((a, b) => b.net - a.net).map((r) => ({ k: r.key, label: r.strategy, sub: `${r.desk_title} · ${r.trades} trades`, v: r.net }))}
              fmt={(v) => m.fmt(v, { signed: true })} onPick={(x) => { const r = top.find((y) => y.key === x.k); if (r) nav.strategy(r.desk, r.strategy, r.mkt); }} />
          </ChartCard>
          <ChartCard title="Return % on peak margin" table={{ head: ["Strategy", "Return %"], rows: top.map((r) => [r.strategy, r.ret_pct]) }}>
            <HBars label="Return on peak margin by strategy" rows={[...top].filter((r) => r.ret_pct !== null).sort((a, b) => (b.ret_pct ?? 0) - (a.ret_pct ?? 0))
              .map((r) => ({ k: r.key, label: r.strategy, sub: r.desk_title, v: r.ret_pct as number }))} fmt={(v) => pct(v, 2)} />
          </ChartCard>
        </div>
      ) : null}
    </>
  );
}

export function StrategyDrawer({ desk, acct, mkt, range, onClose }: { desk: string; acct: string; mkt: string; range: Range; onClose: () => void }) {
  const m = useMoney();
  const nav = useNav();
  const [whole, setWhole] = useState(false);
  const sp = usePoll<StratDetail>(`${TRACKER}/strategy${qs({ desk, acct, mkt, ...(whole || range.preset === "all" ? {} : { from: range.from, to: range.to }) })}`, 60000);
  const d = sp.data;
  const r = d?.row;
  const tcols: Col<TradeRow>[] = [
    { key: "at", label: "Closed (IST)", value: (t) => t.exit_at ?? t.entry_at, align: "l", w: 132, render: (t) => (t.exit_at ? tIST(t.exit_at) : `open since ${tIST(t.entry_at)}`) },
    { key: "dir", label: "Side", value: (t) => t.direction, align: "l", w: 64, render: (t) => <span className={t.side > 0 ? "up" : "down"}>{t.direction}</span> },
    { key: "qty", label: "Contracts", value: (t) => t.contracts, w: 76 },
    { key: "entry", label: "Entry", value: (t) => t.entry_px, w: 88, render: (t) => price(t.entry_px) },
    { key: "exit", label: "Exit", value: (t) => t.exit_px, w: 88, render: (t) => price(t.exit_px) },
    { key: "held", label: "Held", value: (t) => t.held_s, w: 84, render: (t) => dur(t.held_s) },
    { key: "net", label: "Net", value: (t) => (t.status === "closed" ? t.net : t.unrealised), w: 90, render: (t) => <M v={t.status === "closed" ? t.net : t.unrealised} /> },
    { key: "fees", label: "Fees", value: (t) => t.fees, w: 80, render: (t) => m.fmt(t.fees, { signed: false }) },
    { key: "why", label: "Exit", value: (t) => t.exit_reason ?? t.how, align: "l", w: 110 },
    { key: "basis", label: "Basis", value: (t) => t.basis, align: "l", w: 130, render: (t) => <Basis b={t.basis} /> },
    { key: "trace", label: "", value: () => "", sortable: false, w: 64, render: (t) => <button type="button" className="dtk-link" onClick={() => nav.trace(t.desk, t.id)}>Trace</button> },
  ];
  return (
    <Drawer title={`${acct} · ${nav.deskTitle(desk)} · ${mkt}`} onClose={onClose} wide>
      {sp.err ? <div className="dtk-err" role="alert">{sp.missing ? "This strategy has no real-money record on this desk in the range." : `Could not read it: ${sp.err}`}</div> : null}
      <label className="dtk-check"><input type="checkbox" checked={whole || range.preset === "all"} disabled={range.preset === "all"} onChange={(e) => setWhole(e.target.checked)} />{" "}All time (not only the range)</label>
      {r ? (
        <>
          <p className="dtk-note">{`${r.strategy_name ?? r.strategy} · ${r.desk_title} · switch ${STATUS_WORD[r.status] ?? r.status}, desk ${r.desk_mode.toUpperCase()}. The switch is shown here, never changed.`}</p>
          <div className="dtk-stats tight">
            <Stat k="Net P&L" v={<M v={r.net} />} sub={`${r.closed} closed · ${r.open} open`} />
            <Stat k="Return % (peak margin)" v={pct(r.ret_pct, 2)} sub={`peak ${m.fmt(r.margin_peak, { signed: false })}`} />
            <Stat k="Win rate" v={r.win_pct === null ? "—" : `${n2(r.win_pct, 1)}%`} sub={`${r.wins} won · ${r.losses} lost`} />
            <Stat k="Profit factor" v={r.pf === null ? "—" : n2(r.pf, 2)} />
            <Stat k="Max drawdown" v={<M v={r.max_dd} />} />
            <Stat k="Fees" v={m.fmt(r.fees, { signed: false })} sub={<>funding share <M v={r.funding_est} /></>} />
            <Stat k="Executed" v={r.exec_rate === null ? "—" : `${n2(r.exec_rate, 0)}%`} sub={`${r.filled}/${r.sent} filled · ${r.rejected} refused · ${r.skipped} skipped`} />
            <Stat k="Unrealised" v={<M v={r.unrealised} />} sub={`${r.contracts_open} contract(s) open`} />
          </div>
          {d && d.curve.length ? (
            <div className="dtk-two">
              <ChartCard title="Cumulative net P&L" table={{ head: ["Day", "Net", "Cumulative"], rows: d.curve.map((c) => [c.day, c.net, c.cum]) }}>
                <LineChart label={`${acct}: cumulative net`} name="cumulative net" signed h={180}
                  data={d.curve.map((c) => ({ k: c.day, x: c.day.slice(5), v: c.cum, title: dayText(c.day) }))} fmt={(v) => m.fmt(v, { signed: true })} axis={m.axis} />
              </ChartCard>
              <ChartCard title="Net P&L by day closed">
                <Bars label={`${acct}: net by day`} h={180} data={d.curve.map((c) => ({ k: c.day, x: c.day.slice(5), v: c.net, title: dayText(c.day) }))}
                  fmt={(v) => m.fmt(v, { signed: true })} axis={m.axis} />
              </ChartCard>
            </div>
          ) : null}
          <div className="dtk-mini-t">{`Its trades (${d?.trades.length ?? 0})`}</div>
          <DataTable rows={d?.trades ?? []} cols={tcols} rowKey={(t) => t.key} name={`delta-${acct}-trades`} caption={`${acct} trades`} sort={{ key: "at", dir: -1 }} maxHeight={380} />
          <div className="dtk-mini-t">Switch and lot changes</div>
          {d?.switch_log.length ? (
            <table className="dtk-mini">
              <thead><tr><th className="l">When (IST)</th><th className="l">From</th><th className="l">To</th></tr></thead>
              <tbody>{d.switch_log.map((s, i) => (
                <tr key={i}><td className="l">{tIST(s.at)}</td>
                  <td className="l">{`${s.from.on === undefined ? "" : s.from.on ? "ON" : "OFF"}${s.from.contracts !== undefined ? ` · ${s.from.contracts} lot(s)` : ""}`}</td>
                  <td className="l">{`${s.to.on === undefined ? "" : s.to.on ? "ON" : "OFF"}${s.to.contracts !== undefined ? ` · ${s.to.contracts} lot(s)` : ""}`}</td></tr>))}
              </tbody>
            </table>
          ) : <p className="dtk-note">No change recorded.</p>}
        </>
      ) : !sp.err ? <p className="dtk-note">Reading…</p> : null}
    </Drawer>
  );
}

// ── Wallet Ledger ────────────────────────────────────────────────────────────────────────────────────────────────

export function LedgerTab({ range, filters }: { range: Range; filters: Filters }) {
  const m = useMoney();
  const [kind, setKind] = useState(filters.kind && filters.kind !== "fills" ? filters.kind : "");
  const [product, setProduct] = useState(filters.product);
  const base = { from: range.from, to: range.to, kind, product };
  const path = `${TRACKER}/ledger${qs({ ...base, limit: 500 })}`;
  const lp = usePoll<Ledger>(path, 30000);
  const [older, setOlder] = useState<LedgerRow[]>([]);
  const [olderNext, setOlderNext] = useState<{ more: boolean; next: number | null } | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { setOlder([]); setOlderNext(null); }, [path]);
  const d = lp.data;
  const rows = useMemo(() => {
    const seen = new Set<string>();
    return [...(d?.rows ?? []), ...older].filter((r) => (seen.has(r.id) ? false : (seen.add(r.id), true)));
  }, [d, older]);
  const more = olderNext ? olderNext.more : d?.more;
  const next = olderNext ? olderNext.next : d?.next_before;
  const loadOlder = async () => {
    if (!next) return;
    setBusy(true);
    try {
      const x = (await apiFetch(`${TRACKER}/ledger${qs({ ...base, limit: 500, before: next })}`)) as Ledger;
      setOlder((o) => [...o, ...x.rows]);
      setOlderNext({ more: x.more, next: x.next_before });
    } finally {
      setBusy(false);
    }
  };
  const s = d?.summary;
  const cols: Col<LedgerRow>[] = [
    { key: "at", label: "Time (IST)", value: (r) => r.at, align: "l", w: 132, render: (r) => tIST(r.at) },
    { key: "kind", label: "Kind", value: (r) => r.kind_text, align: "l", w: 190 },
    { key: "type", label: "Delta's type", value: (r) => r.type, align: "l", w: 150 },
    { key: "amount", label: "Amount", value: (r) => Number(r.amount), w: 110, render: (r) => <M v={Number(r.amount)} /> },
    { key: "balance", label: "Balance after", value: (r) => (r.balance === null ? null : Number(r.balance)), w: 120, render: (r) => (r.balance === null ? "—" : m.fmt(Number(r.balance), { signed: false })) },
    { key: "gst", label: "GST", value: (r) => (r.gst === null ? null : Number(r.gst)), w: 84, render: (r) => (r.gst === null ? "—" : m.fmt(Math.abs(Number(r.gst)), { signed: false })) },
    { key: "product", label: "Instrument", value: (r) => r.product, align: "l", w: 88 },
    { key: "fill", label: "Fill", value: (r) => r.fill, align: "l", w: 90 },
    { key: "pnl", label: "In P&L", value: (r) => (r.in_pnl ? "yes" : "no"), w: 64, help: "Deposits, withdrawals and transfers are never P&L" },
    { key: "asset", label: "Asset", value: (r) => r.asset, align: "l", w: 56 },
    { key: "id", label: "Entry", value: (r) => r.id, align: "l", w: 96 },
  ];
  return (
    <>
      <Section title="Wallet ledger" poll={lp} every="every 30 s" staleAfter={180}
        sub={<>Delta&apos;s wallet transactions in the range: realised P&amp;L, fees, funding, other charges, and deposits, withdrawals and transfers (never counted as P&amp;L).{d?.earliest ? ` The ledger this tracker read starts ${tIST(d.earliest)}.` : ""}</>}>
        {s ? (
          <div className="dtk-stats tight">
            <Stat k="Opening balance" v={m.fmt(s.opening, { signed: false })} />
            <Stat k="Credits" v={<M v={s.credits} />} />
            <Stat k="Debits" v={<M v={s.debits} />} />
            <Stat k="Closing balance" v={m.fmt(s.closing, { signed: false })} />
            <Stat k="Trading P&L" v={<M v={s.trading_pnl} />} info="Realised P&L + fees + funding + other trading charges." />
            <Stat k="Not P&L" v={<M v={s.excluded_from_pnl} />} info="Deposits, withdrawals, transfers, bonuses: left out of every P&L figure." />
            <Stat k="Transactions" v={s.n} />
          </div>
        ) : null}
        {d ? (
          <ul className="dtk-checks">
            {d.reconciliation.map((c) => (
              <li key={c.check} className={c.ok ? "ok" : "bad"}>
                <span aria-hidden="true">{c.ok ? "🟢" : "🔴"}</span>{" "}<b>{c.check}</b>{" "}<span className="dtk-muted">{c.ok ? "matches" : "does not match"}: {c.detail}</span>
              </li>
            ))}
          </ul>
        ) : null}
      </Section>
      {s ? (
        <div className="dtk-charts">
          <ChartCard title="By kind" table={{ head: ["Kind", "Amount", "In P&L"], rows: s.by_kind.map((k) => [k.label, k.amount, k.in_pnl ? "yes" : "no"]) }}>
            <HBars label="Ledger by kind" rows={s.by_kind.map((k) => ({ k: k.kind, label: k.label, sub: k.in_pnl ? "in P&L" : "not P&L", v: k.amount }))} fmt={(v) => m.fmt(v, { signed: true })} />
          </ChartCard>
          <ChartCard title="By Delta's transaction type" table={{ head: ["Type", "Kind", "Credits", "Debits", "Net", "Count"], rows: s.by_type.map((t) => [t.type, t.kind, t.credits, t.debits, t.net, t.n]) }}>
            <HBars label="Ledger by type" rows={s.by_type.map((t) => ({ k: t.type, label: t.type, sub: `${t.n} entries`, v: t.net }))} fmt={(v) => m.fmt(v, { signed: true })} />
          </ChartCard>
        </div>
      ) : null}
      <Section title="Transactions" poll={lp} every="every 30 s">
        <DataTable rows={rows} cols={cols} rowKey={(r) => r.id} name="delta-wallet-ledger" caption="Wallet transactions" sort={{ key: "at", dir: -1 }}
          dim={lp.changing} rowCls={(r) => (r.in_pnl ? "" : "ext")}
          toolbar={<>
            <Select label="Kind" value={kind} set={setKind} options={Object.entries(d?.kinds ?? {})} />
            <Select label="Instrument" value={product} set={setProduct} options={["BTCUSD", "ETHUSD", "XAUTUSD"]} />
          </>}
          empty="No transaction in this range." />
        {more && next ? (
          <div className="dtk-more">
            <button type="button" className="dtk-btn" disabled={busy} onClick={loadOlder}>{busy ? "Reading…" : "Load older transactions"}</button>
          </div>
        ) : null}
      </Section>
    </>
  );
}

// ── Connection Health ────────────────────────────────────────────────────────────────────────────────────────────

const GROUP_WORD: Record<string, string> = { connection: "Connection to Delta", execution: "Execution" };

export function CoverageTable({ c }: { c: Coverage }) {
  const now = useNow(10000);
  return (
    <table className="dtk-mini">
      <thead><tr><th className="l">Copied from Delta</th><th>Rows</th><th className="l">Earliest</th><th className="l">Newest</th><th className="l">Complete</th>
        <th className="l">Last read</th><th className="l">Last error</th><th>Holes</th></tr></thead>
      <tbody>{Object.entries(c).map(([k, x]) => (
        <tr key={k} className={x.last_err && (x.last_err_at ?? 0) > (x.last_ok ?? 0) ? "bad" : ""}>
          <td className="l">{x.what}</td><td>{x.rows}</td><td className="l">{tIST(x.earliest)}</td><td className="l">{tIST(x.newest)}</td>
          <td className="l">{x.complete ? "yes" : "still copying"}</td><td className="l">{ago(x.last_ok, now)}</td>
          <td className="l">{x.last_err ? `${x.last_err} (${ago(x.last_err_at, now)})` : "—"}</td><td>{x.holes}</td>
        </tr>))}
      </tbody>
    </table>
  );
}

export function HealthTab() {
  const hp = usePoll<Health>(`${TRACKER}/health`, 10000);
  const now = useNow(5000);
  const h = hp.data;
  const groups = useMemo(() => {
    const g: Record<string, Check[]> = {};
    for (const c of h?.checks ?? []) (g[c.group] ??= []).push(c);
    return g;
  }, [h]);
  return (
    <>
      <Section title="Connection health" poll={hp} every="every 10 s" staleAfter={60}>
        {h ? (
          <div className="dtk-health-sum">
            <div className="dtk-health-big"><Light s={h.overall.status} map={HEALTH_LIGHT} /></div>
            <div className="dtk-health-cols">
              <span>Connection <Light s={h.overall.connection} map={HEALTH_LIGHT} /></span>
              <span>Execution <Light s={h.overall.execution} map={HEALTH_LIGHT} /></span>
            </div>
            {h.overall.reasons.length ? <ul className="dtk-reasons">{h.overall.reasons.map((r) => <li key={r}>{r}</li>)}</ul> : null}
            <p className="dtk-note">{h.overall.note}</p>
          </div>
        ) : null}
      </Section>
      <div className="dtk-grid2">
        {Object.entries(groups).map(([g, list]) => (
          <Section key={g} title={GROUP_WORD[g] ?? g} poll={hp} every="every 10 s">
            <ul className="dtk-checklist">
              {list.map((c) => (
                <li key={c.key} className={HEALTH_LIGHT[c.status]?.cls ?? "unk"}>
                  <Light s={c.status} map={HEALTH_LIGHT} />
                  <b>{c.label}</b>
                  <span className="dtk-check-v">{c.value ?? "—"}</span>
                  {c.detail ? <small>{c.detail}{c.at ? ` · ${ago(c.at, now)}` : ""}</small> : null}
                </li>
              ))}
            </ul>
          </Section>
        ))}
      </div>
      {h ? (
        <div className="dtk-grid2">
          <Section title="Delta API calls (this tracker)" poll={hp}>
            {h.api ? <KV items={[["Answered", `${h.api.ok}`], ["Failed", `${h.api.failed}`], ["Rate-limited (429)", `${h.api.rate_limited}${h.api.last_429_at ? `, last ${ago(h.api.last_429_at, now)}` : ""}`],
              ["Last good answer", ago(h.api.last_ok_at, now)], ["Last failure", h.api.last_fail ? `${h.api.last_fail} (${ago(h.api.last_fail_at, now)})` : "none"],
              ["Counting since", tIST(h.api.since)]]} /> : <Empty>Not counted yet.</Empty>}
            <div className="dtk-mini-t">The tracker&apos;s copier</div>
            <KV items={[["Running", h.runner.enabled ? "yes" : "no (switched off on the server)"], ["Started", tIST(h.runner.started_at)], ["Passes", `${h.runner.passes}`],
              ["Last pass", h.runner.last_pass_at ? `${ago(h.runner.last_pass_at, now)} (took ${n2(h.runner.last_pass_s, 2)} s)` : "—"],
              ["Every", `${h.runner.loop_s} s`], ["Last error", h.runner.last_error ? `${h.runner.last_error} (${ago(h.runner.last_error_at, now)})` : "none"]]} />
          </Section>
          <Section title="Delta's history copied" poll={hp} sub="The tracker copies Delta's fills, orders and wallet ledger into its own collections (dtk_*), read only; the desks' records are never written.">
            <CoverageTable c={h.coverage} />
          </Section>
        </div>
      ) : null}
    </>
  );
}

// ── Errors & Alerts ──────────────────────────────────────────────────────────────────────────────────────────────

export function AlertsTab({ range, filters }: { range: Range; filters: Filters }) {
  const nav = useNav();
  const now = useNow(5000);
  const [status, setStatus] = useState("");
  const [severity, setSeverity] = useState("");
  const [product, setProduct] = useState(filters.product);
  const [strategy, setStrategy] = useState(filters.strategy);
  const [inRange, setInRange] = useState(false);
  const ap = usePoll<Alerts>(`${TRACKER}/alerts${qs({ status, severity, product, strategy, ...(inRange ? { from: range.from, to: range.to } : {}), limit: 1000 })}`, 15000);
  const d = ap.data;
  const cols: Col<Alert>[] = [
    { key: "sev", label: "Severity", value: (a) => (a.severity === "critical" ? 0 : a.severity === "warning" ? 1 : 2), align: "l", w: 100, render: (a) => <Light s={a.severity} map={SEVERITY} /> },
    { key: "status", label: "Status", value: (a) => a.status, align: "l", w: 86, render: (a) => <Pill cls={a.status === "active" ? "bad" : ""}>{a.status === "active" ? "Active" : "Resolved"}</Pill> },
    { key: "title", label: "Alert", value: (a) => a.title, align: "l", w: 260 },
    { key: "desc", label: "What", value: (a) => a.description, align: "l", w: 320 },
    { key: "product", label: "Instrument", value: (a) => a.product, align: "l", w: 88 },
    { key: "desk", label: "Desk", value: (a) => (a.desk ? nav.deskTitle(a.desk) : ""), align: "l", w: 140 },
    { key: "strategy", label: "Strategy", value: (a) => a.strategy, align: "l", w: 86 },
    { key: "impact", label: "Impact", value: (a) => a.impact, align: "l", w: 200 },
    { key: "first", label: "First seen (IST)", value: (a) => a.first_seen, align: "l", w: 132, render: (a) => tIST(a.first_seen) },
    { key: "last", label: "Last seen", value: (a) => a.last_seen, align: "l", w: 100, render: (a) => ago(a.last_seen, now) },
    { key: "resolved", label: "Resolved (IST)", value: (a) => a.resolved_at, align: "l", w: 132, render: (a) => tIST(a.resolved_at) },
    { key: "count", label: "Seen", value: (a) => a.count, w: 60 },
  ];
  return (
    <Section title="Errors and alerts" poll={ap} every="every 15 s" staleAfter={90}
      sub="Raised by the tracker from what it reads (mismatches, refusals, missing stops, a stale feed, a slow API, an order from outside this app), each with its evidence, impact and what to do; resolved by itself once the condition clears. Alerts never act.">
      {d ? (
        <div className="dtk-stats tight">
          <Stat k="Active critical" v={d.active.critical ?? 0} cls={d.active.critical ? "down" : ""} />
          <Stat k="Active warnings" v={d.active.warning ?? 0} />
          <Stat k="Active info" v={d.active.info ?? 0} />
          <Stat k="Listed" v={d.n} />
        </div>
      ) : null}
      <DataTable rows={d?.alerts ?? []} cols={cols} rowKey={(a) => a.id} name="delta-alerts" caption="Alerts" sort={{ key: "first", dir: -1 }} dim={ap.changing}
        rowCls={(a) => (a.status === "active" ? (a.severity === "critical" ? "bad" : "warn") : "")}
        toolbar={<>
          <Select label="Status" value={status} set={setStatus} options={[["active", "Active"], ["resolved", "Resolved"]]} />
          <Select label="Severity" value={severity} set={setSeverity} options={[["critical", "Critical"], ["warning", "Warning"], ["info", "Info"]]} />
          <Select label="Instrument" value={product} set={setProduct} options={["BTCUSD", "ETHUSD", "XAUTUSD"]} />
          <input className="dtk-search sm" value={strategy} onChange={(e) => setStrategy(e.target.value.trim().toUpperCase())} placeholder="Strategy" aria-label="Strategy" />
          <label className="dtk-check"><input type="checkbox" checked={inRange} onChange={(e) => setInRange(e.target.checked)} />{" "}In the date range only</label>
        </>}
        expand={(a) => (
          <div>
            <KV items={[["What", a.description], ["Impact", a.impact], ["What to do", a.action], ["Kind", a.kind], ["Key", a.key],
              ...(a.evidence ? Object.entries(a.evidence).map(([k, v]) => [`Evidence: ${k}`, typeof v === "number" && v > 1.6e9 && v < 2.2e9 ? tIST(v) : typeof v === "object" ? JSON.stringify(v) : String(v)] as [string, string]) : [])]} />
            {a.product ? <button type="button" className="dtk-btn" onClick={() => nav.drill({ tab: "timeline", product: a.product as string })}>{`${a.product} on the timeline`}</button> : null}
          </div>
        )}
        empty="No alert with these filters." />
    </Section>
  );
}
