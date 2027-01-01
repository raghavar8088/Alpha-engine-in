"use client";

// 10 Dec 2026 (the owner's ask): the Main Desk's "Total strategies" tab, one on the gold desk and one on the bitcoin
// desk (?tab=total, with ?desk=gold for gold). Every strategy of the market on every desk that trades it, each row naming
// its desk - gold: the gold desk, Premium Gold Strategies and the gold Premium Strategies Set 01 on the main Delta
// account, and the Premium Gold Desk on its own sub-account; crypto: the bitcoin desk, Premium 7 Strategies and the
// bitcoin Premium Strategies Set 01, and the Premium Crypto Desk on its own sub-account - with every open real trade and
// the latest closed ones. Read only, from the statuses the page already reads (nothing new from the server): switches,
// lots and trades are changed on each desk's own tab. The one control is a strategy's desks, on every row (DeltaAddPick:
// a checkbox for the Main Desk's desk of the market and one for its sub-account desk), as on the Main Desk's tables. A
// desk that cannot be read is named and left out of every sum.
// 13 Dec 2026 (the owner: the desk tables' Daily performance, Monthly performance and Equity curve, with the Winning
// streak filter, on every strategies table): each row's days and View all details are its desk's own tab's - the same
// read of the desk's real-money days, the same basis and the same details.
// 25 Dec 2026, night (the owner: the trades, days and equity curve of the strategies ticked in the table, together): the
// strategies table has the desks' own tick column, line, bar and combined view (Combined.tsx). A strategy on two books of
// the main account has ONE set of real trades, shown on both rows: ticking either ticks both, and they count once.
import { Fragment, useCallback, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { usd, tone, spct, px, ist, ago, freshStatus, deltaDayBasis, deltaDbdTarget, type LiveStatus, type LiveTrade, type Rank }
  from "../premium-strategies/LiveDelta";
import { DeltaAddPick, usePagePicks, type PageDeskKey } from "../../components/DeltaAddPick";
import EquityCurve, { addDays, type EqDay, type EqSeries } from "./EquityCurve";
import DayByDay, { type DbdTarget } from "../premium-strategies/DayByDay";
import { DayStrip, WinLossBar, dayCounts } from "../premium-strategies/dailyStrip";
import { EQ_HEAD_TITLE, MONTH_HEAD_TITLE, MonthEquityTds } from "../premium-strategies/EquitySpark";
import { useDesksDays } from "../premium-strategies/deltaDays";
import { dollars } from "../premium-strategies/format";
import { lbAttrs } from "../../components/leaderboard/lbRegistry";
import { ComboBar, ComboTools, SelBox, SelHead, selStore } from "./Combined";
import type { ComboItem, Prods } from "./combine";
import { PremiumAllButton, PremiumButton, PremiumFeed, PremiumUnder, usePremiumView } from "./PremiumUnder";

/** One desk of the market as the page reads it: its status, or why not; sub = on a Delta sub-account of its own. */
export type TotalDesk = { key: string; label: string; s: LiveStatus | null; err: string | null; sub: boolean };
type Pick = LiveStatus["picks"][number];
type Tier = NonNullable<Rank["tier"]>;
type Row = { d: TotalDesk; p: Pick; key: string; open: LiveTrade[]; openUsd: number; also: string[] };
type TradeRow = { d: TotalDesk; t: LiveTrade; open: boolean; at: number };
type Kind = "all" | "open" | "closed";

const keyOf = (p: { acct: string; mkt: string }) => `${p.acct}|${p.mkt}`;
// real money only: a desk's test trades (shadow) are not live trades
const liveOpen = (s: LiveStatus) => s.open.filter((t) => t.mode === "live");
const openSum = (xs: LiveTrade[]) => xs.reduce((a, t) => a + (t.unrealised_usd ?? 0), 0);
const plural = (n: number, w: string, ws = `${w}s`) => `${n} ${n === 1 ? w : ws}`;
const winPct = (w: number, n: number) => (n ? `${((100 * w) / n).toFixed(1)}%` : "—");
/** One number a cell, so the app-wide sorter sorts it: "+1.23" (the unit is in the heading). */
const sn = (v: number | null | undefined, d = 2) =>
  (v === null || v === undefined ? "—" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(d)}`);
const whyNot = (d: TotalDesk) => (d.err === "Not Found" ? "not on the server yet" : d.err ? "could not be read" : "loading…");
const TIER: Record<Tier, { label: string; cls: string }> = {
  proven: { label: "Proven", cls: "gain" }, promising: { label: "Promising", cls: "gain" },
  unproven: { label: "Unproven", cls: "" }, losing: { label: "Likely losing", cls: "loss" },
};
const STATE: Record<string, string> = { entering: "Entering", open: "Open", closing: "Closing", closed: "Closed" };
const daysOf = (s: LiveStatus): EqDay[] => (s.results?.by_day ?? []).map((x) => (
  { date: x.day, pnl: x.pnl_usd, trades: x.trades, wins: x.wins }));

// a status with its lists: a server without the desk's database answers {configured_db: false} and nothing else
const usable = (s: LiveStatus | null) => !!s && Array.isArray(s.picks) && Array.isArray(s.open) && Array.isArray(s.recent)
  && !!s.totals?.live;

/** The market's strategies across its desks, each once (acct|mkt): the tab's count. Null until a desk is read. */
export function totalUnique(desks: TotalDesk[]): number | null {
  const read = desks.filter((d) => usable(d.s));
  return read.length ? new Set(read.flatMap((d) => d.s!.picks.map(keyOf))).size : null;
}

export default function TotalStrategies({ market, desks, now, addTo = null, onOpen }: {
  market: "gold" | "crypto";
  /** the market's desks, in the order shown: the main account's first, the sub-account desk last */
  desks: TotalDesk[];
  now: number;
  /** the desk a main-account strategy can be added to from its row (as on the Main Desk's tables); absent, none */
  addTo?: PageDeskKey[] | null;
  /** opens a desk's own tab or view */
  onOpen?: (key: string) => void;
}) {
  const [only, setOnly] = useState("all");           // the desk filter: "all" or a desk's key
  const [kind, setKind] = useState<Kind>("all");     // the trades: all, open, closed
  const [q, setQ] = useState("");                    // a strategy's id or name
  const prem = usePremiumView();                     // each strategy's paper row of the Premium Strategies page (1 Jan 2027)
  const pagePicks = usePagePicks(!!addTo?.length);
  const coin = market === "gold" ? "gold" : "crypto";
  // a sub-account desk as its own tab shows it (9 Dec 2026): its own data only, from its start
  const all = desks.map((d): TotalDesk => (!d.s ? d : !usable(d.s) ? { ...d, s: null, err: d.err ?? "its database is not configured" }
    : d.sub ? { ...d, s: freshStatus(d.s) } : d));
  const read = all.filter((d) => !!d.s);
  const unread = all.filter((d) => !d.s);
  const failed = unread.filter((d) => !!d.err);      // named, and left out of every sum
  const loading = unread.filter((d) => !d.err);      // left out until read
  const sum = (f: (s: LiveStatus) => number) => read.reduce((a, d) => a + f(d.s!), 0);
  // 13 Dec 2026: each desk's strategies' real-money days, read again when one of them closes a real trade (the stamp its
  // own tab gives, so the two share one read), and a strategy's View all details
  const dd = useDesksDays(read.filter((d) => !!d.s!.desk).map((d) => ({ desk: d.s!.desk!,
    stamp: String(d.s!.picks.reduce((a, p) => a + (p.results?.trades ?? 0), 0)) })));
  const [dbd, setDbd] = useState<DbdTarget | null>(null);
  const closeDbd = useCallback(() => setDbd(null), []);

  // the boxes: each desk's OWN figures added up, so each real trade counts once
  const openN = sum((s) => liveOpen(s).length);
  const openUsd = sum((s) => openSum(liveOpen(s)));
  const closedN = sum((s) => s.totals.live.trades);
  const wins = sum((s) => s.totals.live.wins);
  const net = sum((s) => s.totals.live.pnl_usd);
  const fees = sum((s) => s.totals.live.fees_usd);
  const today = sum((s) => s.today.live);
  const listings = sum((s) => s.picks.length);
  const holders = new Map<string, string[]>();      // acct|mkt -> the desks that list it
  for (const d of read) for (const p of d.s!.picks) {
    const k = keyOf(p);
    holders.set(k, [...(holders.get(k) ?? []), d.label]);
  }
  const multi = [...holders.values()].filter((x) => x.length > 1).length;
  const inTrade = new Set(read.flatMap((d) => liveOpen(d.s!).map(keyOf))).size;

  // the strategies: one row a desk and strategy, the desks in order, then the most real profit first
  const order = new Map(all.map((d, i) => [d.key, i]));
  const rows: Row[] = read.flatMap((d) => d.s!.picks.map((p) => {
    const key = keyOf(p);
    const open = liveOpen(d.s!).filter((t) => keyOf(t) === key);
    return { d, p, key, open, openUsd: openSum(open), also: (holders.get(key) ?? []).filter((x) => x !== d.label) };
  }));
  rows.sort((a, b) => (order.get(a.d.key) ?? 0) - (order.get(b.d.key) ?? 0)
    || (b.p.results?.net_usd ?? -Infinity) - (a.p.results?.net_usd ?? -Infinity)
    || a.p.acct.localeCompare(b.p.acct));
  const needle = q.trim().toLowerCase();
  const hit = (acct: string, name?: string | null) => !needle || acct.toLowerCase().includes(needle)
    || (name ?? "").toLowerCase().includes(needle);
  const inDesk = (d: TotalDesk) => only === "all" || d.key === only;
  const rowsShown = rows.filter((r) => inDesk(r.d) && hit(r.p.acct, r.p.name));

  // the strategies as the combined view takes them, each set of real trades once: a main-account strategy with its open
  // trades on every main-account book, a sub-account desk's with that desk's own
  const table = useRef<HTMLTableElement>(null);
  const ticks = selStore(`total:${market}`);
  const idOf = (r: Row) => `${r.d.sub ? r.d.key : "main"}|${r.key}`;
  const byId = new Map<string, ComboItem>();
  for (const r of rows) {
    const id = idOf(r), had = byId.get(id), open = r.open.map((t) => ({ ...t, book: t.book ?? r.d.key }));
    if (had) {
      had.open = [...had.open, ...open];
      had.where = `${had.where}, ${r.d.label}`;
      had.on = had.on || r.p.cfg?.on !== false;
      continue;
    }
    byId.set(id, { id, key: r.key, desk: r.d.key, acct: r.p.acct, name: r.p.name, product: r.p.product, where: r.d.label,
      on: r.p.cfg?.on !== false, res: r.p.results ?? null, open, days: (dd[r.d.s!.desk ?? ""]?.days?.[r.key] ?? []).map((x) => (
        { date: x.date, pnl: x.pnl, trades: x.trades ?? 0, wins: x.wins ?? 0 })) });
  }
  const combo = [...byId.values()];
  const prods = Object.assign({}, ...read.map((d) => d.s!.products ?? {})) as Prods;
  const daysWait = read.some((d) => !!d.s!.desk && (dd[d.s!.desk!]?.state ?? "loading") === "loading");

  // the trades: every open real trade and the latest closed ones each desk reports, newest first
  const trades: TradeRow[] = [];
  for (const d of read) {
    const seen = new Set<string>();
    for (const t of liveOpen(d.s!)) {
      seen.add(t.id);
      trades.push({ d, t, open: true, at: t.opened_at ?? t.created_at });
    }
    for (const t of d.s!.recent) {
      if (t.mode !== "live" || t.status !== "closed" || seen.has(t.id)) continue;
      seen.add(t.id);
      trades.push({ d, t, open: false, at: t.closed_at ?? t.opened_at ?? t.created_at });
    }
  }
  trades.sort((a, b) => b.at - a.at);
  const tradesIn = trades.filter((x) => inDesk(x.d) && hit(x.t.acct, x.t.name));
  const tradeN: Record<Kind, number> = { all: tradesIn.length, open: tradesIn.filter((x) => x.open).length,
    closed: tradesIn.filter((x) => !x.open).length };
  const tradesShown = tradesIn.filter((x) => kind === "all" || (kind === "open") === x.open);

  // the equity curve: every desk's own days added up (each trade once), and each desk's own
  const firsts = read.map((d) => d.s!.results?.first_at).filter((x): x is number => typeof x === "number" && x > 0);
  const series: EqSeries[] = [
    { key: "all", label: `All ${coin} desks`, days: addDays(...read.map((d) => daysOf(d.s!))), openUsd, openN,
      stats: { net, trades: closedN, wins }, startedAt: firsts.length ? Math.min(...firsts) : null },
    ...read.map((d) => {
      const s = d.s!;
      const r = s.results;
      const o = liveOpen(s);
      return { key: d.key, label: d.label, days: daysOf(s), openUsd: openSum(o), openN: o.length,
        stats: r ? { net: r.net_usd, trades: r.trades, wins: r.wins, maxDd: r.max_dd_usd, returnPct: r.return_pct,
          basisUsd: r.peak_margin_usd || null } : null,
        startedAt: r?.first_at ?? null };
    }),
  ];

  // the desks the intro names: not one this server does not have
  const mains = all.filter((d) => !d.sub && d.err !== "Not Found").map((d) => d.label);
  const subs = all.filter((d) => d.sub && d.err !== "Not Found").map((d) => d.label);
  const listText = (xs: string[]) => (xs.length > 1 ? `${xs.slice(0, -1).join(", ")} and ${xs[xs.length - 1]}` : xs[0] ?? "");
  // a desk's name (it opens the desk's own tab); a sub-account desk says its money is its own account's
  const deskCell = (d: TotalDesk, long = false) => (
    <>
      {onOpen ? (
        <button type="button" className="dts-link" onClick={() => onOpen(d.key)} title={`Open the ${d.label}'s own tab`}>
          {d.label}
        </button>
      ) : d.label}
      {d.sub ? (
        <span className="dts-tag" title="Its money is on its own Delta sub-account, not in the main account's wallet">
          {long ? "its money is on its own sub-account" : "own sub-account"}
        </span>
      ) : null}
    </>
  );

  return (
    <div className="dts">
      <p className="dts-intro">
        {`Every ${coin} strategy on every desk that trades ${coin}: the ${listText(mains)} on the main Delta account`}
        {subs.length ? `, and the ${listText(subs)} on its own Delta sub-account` : ""}
        {". One row a desk and strategy, so a strategy on two desks has a row on each. Read only: switches, lots and "
          + "trades are changed on each desk's own tab (a desk's name below opens it). The boxes add up each desk's own "
          + "real trades, so each trade counts once"}
        {subs.length ? `; the ${listText(subs)}'s money is on its own sub-account, not in the main account's wallet.` : "."}
      </p>

      <section className="dts-boxes" aria-label={`All ${coin} desks`}>
        <div className="dts-stat">
          <span className="dts-k">Strategies</span>
          <span className="dts-v">{read.length ? holders.size : "—"}</span>
          <span className="dts-s">{read.length ? `${plural(listings, "listing")} on ${plural(read.length, "desk")}${multi ? ` · ${multi} on two or more` : ""}` : "no desk read yet"}</span>
        </div>
        <div className="dts-stat">
          <span className="dts-k">Live trades open now</span>
          <span className={`dts-v ${openN ? tone(openUsd) : ""}`}>{read.length ? openN : "—"}</span>
          <span className="dts-s">{openN ? `${usd(openUsd, true)} open P&L · ${plural(inTrade, "strategy", "strategies")} in a trade` : "no real trade open"}</span>
        </div>
        <div className="dts-stat">
          <span className="dts-k">Closed real trades</span>
          <span className="dts-v">{read.length ? closedN : "—"}</span>
          <span className="dts-s">{`${wins} won · ${closedN - wins} lost or flat`}</span>
        </div>
        <div className="dts-stat">
          <span className="dts-k">Net P&amp;L</span>
          <span className={`dts-v ${tone(net)}`}>{read.length ? usd(net, true) : "—"}</span>
          <span className="dts-s">{`closed real trades, after ${usd(fees)} of Delta's fees`}</span>
        </div>
        <div className="dts-stat">
          <span className="dts-k">Win rate</span>
          <span className="dts-v">{read.length ? winPct(wins, closedN) : "—"}</span>
          <span className="dts-s">{`of ${plural(closedN, "closed real trade")}`}</span>
        </div>
        <div className="dts-stat">
          <span className="dts-k">Today (IST)</span>
          <span className={`dts-v ${tone(today)}`}>{read.length ? usd(today, true) : "—"}</span>
          <span className="dts-s">real money, closed and open trades of the day</span>
        </div>
      </section>
      {failed.length ? (
        <p className="dts-warn" role="status">
          {`Left out of every sum: ${failed.map((d) => `the ${d.label} (${whyNot(d)})`).join(", ")}.`}
        </p>
      ) : null}
      {loading.length && read.length ? (
        <p className="dts-foot">{`Still reading the ${listText(loading.map((d) => d.label))}: the sums leave it out until then.`}</p>
      ) : null}

      <div className="dts-scroll">
        <table className="dts-t">
          <thead>
            <tr><th className="l">Desk</th><th className="l">Trading</th><th>Strategies</th><th>ON</th><th>Open now</th>
              <th>{"Open P&L"}</th><th>Closed trades</th><th>Win %</th><th>{"Net P&L"}</th><th>Today</th>
              <th className="l">Checked</th></tr>
          </thead>
          <tbody>
            {all.map((d) => {
              const s = d.s;
              const o = s ? liveOpen(s) : [];
              return (
                <tr key={d.key}>
                  <td className="l">{deskCell(d, true)}</td>
                  <td className="l">
                    {s ? (
                      <>
                        <span className={`dts-pill ${s.mode === "live" ? "live" : s.mode === "shadow" ? "shadow" : "off"}`}>
                          {s.mode === "live" ? "LIVE" : s.mode === "shadow" ? "SHADOW" : "OFF"}
                        </span>
                        {s.switched_off ? <span className="dts-sub loss">{` switched off: ${s.switched_off}`}</span> : null}
                      </>
                    ) : <span className={d.err && d.err !== "Not Found" ? "loss" : "dts-dim"}>{whyNot(d)}</span>}
                  </td>
                  <td>{s ? s.picks.length : "—"}</td>
                  <td>{s ? s.picks.filter((p) => p.cfg?.on !== false).length : "—"}</td>
                  <td>{s ? o.length : "—"}</td>
                  <td className={o.length ? tone(openSum(o)) : ""}>{s && o.length ? usd(openSum(o), true) : "—"}</td>
                  <td>{s ? s.totals.live.trades : "—"}</td>
                  <td>{s ? winPct(s.totals.live.wins, s.totals.live.trades) : "—"}</td>
                  <td className={s ? tone(s.totals.live.pnl_usd) : ""}>{s ? usd(s.totals.live.pnl_usd, true) : "—"}</td>
                  <td className={s ? tone(s.today.live) : ""}>{s ? usd(s.today.live, true) : "—"}</td>
                  <td className="l dts-dim">{s ? ago(s.last_cycle_at, now) : "—"}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <div className="dts-eq">
        <EquityCurve key={market} title={`Equity · all ${coin} desks`} pickLabel="Desk" series={series}
          wait={!read.length && loading.length > 0} why={!read.length && !loading.length ? "no desk could be read" : null}
          plotNote={`Cumulative P&L of every ${coin} desk (USD)`}
          basis={`every ${coin} desk's closed real trades (each desk's own, so each trade counts once, as the boxes above)`} />
      </div>

      <div className="dts-bar">
        <span className="dts-chips" role="group" aria-label="Show the desk">
          <button type="button" className={`dts-chip${only === "all" ? " on" : ""}`} aria-pressed={only === "all"}
            onClick={() => setOnly("all")}>All desks <span>{listings}</span></button>
          {all.map((d) => (
            <button key={d.key} type="button" className={`dts-chip${only === d.key ? " on" : ""}`} aria-pressed={only === d.key}
              disabled={!d.s} title={d.s ? undefined : whyNot(d)} onClick={() => setOnly(d.key)}>
              {d.label} <span>{d.s ? d.s.picks.length : "—"}</span>
            </button>
          ))}
        </span>
        <input type="search" className="dts-find" value={q} onChange={(e) => setQ(e.target.value)}
          placeholder="Find a strategy (id or name)" aria-label="Find a strategy by its id or name" />
      </div>

      <h4 className="dts-h">
        {`Strategies (${rowsShown.length}${rowsShown.length !== rows.length ? ` of ${rows.length}` : ""})`}
      </h4>
      <p className="dts-foot">
        {"Real results are each strategy's real-money trades as its desk's own table counts them: on a main-account "
          + "desk, its trades on every book of the main account that lists it (since 6 Dec), so a strategy listed on "
          + "two of them shows the same figures on both rows; on a sub-account desk, that desk's own. Open now is the "
          + "desk's own. The paper record and rank are the desk's own table's too."}
      </p>
      {combo.length > 1 ? <ComboTools store={ticks} table={table} items={combo} /> : null}
      {rowsShown.length ? <PremiumAllButton view={prem} /> : null}
      <PremiumFeed view={prem} rows={rowsShown.map((r) => ({ mkt: r.p.mkt, acct: r.p.acct, id: `${r.d.key}|${r.key}` }))} />
      {rowsShown.length ? (
        <div className="dts-scroll dts-tall">
          <table className="dts-t dts-strats" ref={table}>
            <thead>
              <tr><th className="cmb-c"><SelHead store={ticks} table={table} /></th>
                <th className="l">Desk</th><th className="l">Strategy</th><th className="l">Product</th>
                <th><span title="Its own switch on that desk (the desk's own Live trading switch is in the table above)">Switch</span></th>
                <th>Lots</th><th><span title="Its open real trades on that desk">Open now</span></th><th>{"Open P&L"}</th>
                <th><span title="Closed real trades">Real trades</span></th><th>Win %</th><th>{"Net P&L"}</th><th>Return %</th>
                <th className="l" title={"One box per IST day this strategy closed a real trade, as its desk's own tab shows them: the number "
                  + "is the day of the month, boxes read oldest to latest under each month, the latest day is outlined; the latest 12 show, +N "
                  + "more days shows the rest; green in profit, red in loss, grey flat. Hover a box for its date, net P&L after Delta's fees, "
                  + "return on the most margin it held and trades"}>Daily performance</th>
                <th className="l" title={MONTH_HEAD_TITLE}>Monthly performance</th>
                <th className="l" title={EQ_HEAD_TITLE}>Equity curve</th>
                <th title="Days in profit, of the days with a closed real trade">Win days</th>
                <th title="Days in loss, of the days with a closed real trade">Loss days</th>
                <th className="l" title="Days in profit as a share of the days with a closed real trade; the bar shows profit, flat and loss days">Win/Loss %</th>
                <th><span title="Its paper trades closed (on a sub-account desk: since that desk started)">Paper trades</span></th>
                <th>Paper win %</th><th><span title="Its paper trades' R added up">Paper R</span></th>
                <th><span title="Its rank on that desk">Rank</span></th><th className="l">Tier</th></tr>
            </thead>
            <tbody>
              {rowsShown.map((r) => {
                const { p, d } = r;
                const res = p.results;
                const k = p.rank;
                const tier = k?.tier ? TIER[k.tier] as { label: string; cls: string } | undefined : undefined;
                const on = p.cfg ? p.cfg.on !== false : null;
                // 13 Dec 2026: its days on its desk, as the desk's own tab reads them (none on a desk without the route)
                const dk = d.s!.desk;
                const got = dk ? dd[dk] : undefined;
                const dayState = !dk || got?.state === "missing" ? "none" : got?.days ? "ready" : got?.state === "error" ? "error" : "loading";
                const ds = dayState === "ready" ? got!.days![r.key] ?? [] : null;
                const dc = ds ? dayCounts(ds) : null;
                const basis = deltaDayBasis(p);
                const row = `${d.key}|${r.key}`;
                return (
                  <Fragment key={row}>
                  <tr data-fold={row} data-sel={idOf(r)} className={on === false ? "dts-off" : r.open.length ? "dts-in" : ""}>
                    <td className="cmb-c"><SelBox store={ticks} id={idOf(r)} label={`${p.acct} ${p.product}`} /></td>
                    <td className="l">{deskCell(d)}</td>
                    <td className="l dts-strat" {...(dk ? lbAttrs(r.key, { kind: "delta", desk: dk }, { name: p.name, market: p.product }) : {})}>
                      <b>{p.acct}</b>
                      {p.src === "gold_h1" ? <span className="dts-tag">Gold Desk H1</span> : null}
                      {p.src === "gold_sf" ? <span className="dts-tag">Strategy Factory</span> : null}
                      <div className="dts-sub">{p.name}</div>
                      {r.also.length ? <div className="dts-sub dts-also">{`also on: ${r.also.join(", ")}`}</div> : null}
                      {addTo?.length ? (
                        <DeltaAddPick strategyKey={r.key} mkt={p.mkt} name={p.name} targets={addTo} pagePicks={pagePicks} />
                      ) : null}
                      {dayState !== "none" ? (
                        <button type="button" className="dts-dbd" onClick={() => setDbd(deltaDbdTarget(d.s!, p))}
                          title="Its day-by-day real-money P&L on this desk, as its desk's own tab shows it: the daily boxes, win and loss days, the daily table, cumulative curve, overall figures, a projection and every real trade">
                          View all details
                        </button>
                      ) : null}
                      <PremiumButton view={prem} id={row} />
                    </td>
                    <td className="l">{p.product}</td>
                    <td className={on ? "gain" : "dts-dim"}>{on === null ? "—" : on ? "ON" : "OFF"}</td>
                    <td>{p.cfg?.contracts ?? "—"}</td>
                    <td>{r.open.length}</td>
                    <td className={r.open.length ? tone(r.openUsd) : ""}>{r.open.length ? usd(r.openUsd, true) : "—"}</td>
                    <td>{res ? res.trades : 0}</td>
                    <td>{res && typeof res.win_pct === "number" ? `${res.win_pct.toFixed(1)}%` : "—"}</td>
                    <td className={res ? tone(res.net_usd) : ""}>{res && res.trades ? usd(res.net_usd, true) : "—"}</td>
                    <td className={res ? tone(res.return_pct) : ""}>{res ? spct(res.return_pct) : "—"}</td>
                    <td className="l dts-dayc" data-lb-days={dayState === "none" ? undefined : dayState}>
                      {ds && ds.length ? <DayStrip days={ds} max={12} capital={res?.peak_margin_usd || undefined} money={dollars} />
                        : <span className="dts-dim">{ds ? "no closed real trade yet" : dayState === "loading" ? "…" : dayState === "error" ? "could not read" : "—"}</span>}
                    </td>
                    <MonthEquityTds id={`${d.key}|${r.key}`} label={`${p.acct} ${p.name}`} days={ds} capital={basis.capital} start={basis.start}
                      state={dayState === "loading" ? "loading" : "ready"} money={dollars} />
                    <td className="gain">{dc && dc.n ? dc.up : "—"}</td>
                    <td className="loss">{dc && dc.n ? dc.down : "—"}</td>
                    <td className="l dts-dayc">{ds && ds.length ? <WinLossBar days={ds} /> : "—"}</td>
                    <td>{p.paper ? p.paper.trades : "—"}</td>
                    <td>{p.paper ? winPct(p.paper.wins, p.paper.trades) : "—"}</td>
                    <td className={p.paper ? tone(p.paper.sum_r) : ""}>{p.paper && p.paper.trades ? sn(p.paper.sum_r) : "—"}</td>
                    <td title={k ? `Rank ${k.pos} of ${k.of} on the ${d.label}` : "not ranked"}>{k ? k.pos : "—"}</td>
                    <td className={`l ${tier ? tier.cls : "dts-dim"}`}>{tier ? tier.label : k?.tier ?? "—"}</td>
                  </tr>
                  {prem.on(row) ? <PremiumUnder under={row} acct={p.acct} mkt={p.mkt} src={p.src} /> : null}
                  </Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="dts-dim dts-empty">
          {read.length ? (needle ? `No strategy matches "${q.trim()}".` : "No strategy on this desk.") : "No desk read yet."}
        </p>
      )}
      {combo.length > 1 ? <ComboBar store={ticks} table={table} items={combo} prods={prods} wait={daysWait}
        tab={`Total strategies, ${coin}`} /> : null}

      <h4 className="dts-h dts-h-row">
        <span>{`Live trades: open now and the latest closed (${tradesShown.length})`}</span>
        <span className="dts-chips" role="group" aria-label="Show the trades">
          {(["all", "open", "closed"] as Kind[]).map((x) => (
            <button key={x} type="button" className={`dts-chip${kind === x ? " on" : ""}`} aria-pressed={kind === x}
              onClick={() => setKind(x)}>
              {x === "all" ? "All" : x === "open" ? "Open now" : "Closed"} <span>{tradeN[x]}</span>
            </button>
          ))}
        </span>
      </h4>
      <p className="dts-foot">
        {"Real money only, newest first: every open real trade of these desks, and the closed ones among each desk's "
          + "latest 150 decisions (each desk's own tab lists its whole history). P&L is after Delta's fees; an open "
          + "trade's is its P&L now."}
      </p>
      {tradesShown.length ? (
        <div className="dts-scroll dts-tall">
          <table className="dts-t">
            <thead>
              <tr><th className="l">Opened (IST)</th><th className="l">Closed (IST)</th><th className="l">Desk</th>
                <th className="l">Strategy</th><th className="l">Side</th><th>Contracts</th><th>Entry</th>
                <th><span title="An open trade's mark now, a closed one's exit">Mark / exit</span></th><th>{"P&L $"}</th><th>Fees</th>
                <th className="l">Status</th><th className="l">Close reason</th></tr>
            </thead>
            <tbody>
              {tradesShown.map(({ d, t, open }) => {
                const pnl = open ? t.unrealised_usd : t.pnl_usd;
                return (
                  <tr key={`${d.key}|${t.id}`} className={open ? "dts-in" : ""}>
                    <td className="l">{ist(t.opened_at ?? t.created_at)}</td>
                    <td className="l">{open ? "—" : ist(t.closed_at)}</td>
                    <td className="l">{deskCell(d)}</td>
                    <td className="l dts-strat"><b>{t.acct}</b> <span className="dts-tag">{t.product}</span>
                      {t.name ? <div className="dts-sub">{t.name}</div> : null}</td>
                    <td className={`l dts-side ${t.side > 0 ? "long" : "short"}`}>{t.side > 0 ? "Long" : "Short"}</td>
                    <td>{t.contracts ?? t.plan?.contracts ?? "—"}</td>
                    <td>{px(t.fill ?? null)}</td>
                    <td>{px((open ? t.mark : t.exit_price) ?? null)}</td>
                    <td className={tone(pnl)}>{pnl !== undefined && pnl !== null ? usd(pnl, true) : "—"}</td>
                    <td>{open ? (t.entry_fee != null ? usd(t.entry_fee) : "—") : t.fees != null ? usd(t.fees) : "—"}</td>
                    <td className="l">{STATE[t.status] ?? t.status}</td>
                    <td className="l dts-why">{t.close_reason || "—"}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="dts-dim dts-empty">
          {!read.length ? "No desk read yet." : kind === "open" ? "No real trade is open now." : "No real trade to show."}
        </p>
      )}

      {dbd && typeof document !== "undefined" && createPortal(<DayByDay target={dbd} onClose={closeDbd} />, document.body)}

      <style jsx>{`
        .dts-t td.dts-dayc { min-width: 150px; white-space: normal; }
        .dts-dayc :global(.ps-pos) { color: var(--gain); }
        .dts-dayc :global(.ps-neg) { color: var(--loss); }
        /* :global - MonthEquityTds builds the Monthly performance and Equity curve cells, where styled-jsx adds no scope class */
        .dts-t :global(td.mec-mon), .dts-t :global(td.mec-eq) { padding: 6px 8px; border-bottom: 1px solid var(--panel-border);
          vertical-align: top; }
        .dts-t tr.dts-in :global(td.mec-mon), .dts-t tr.dts-in :global(td.mec-eq) { background: var(--panel-tint, transparent); }
        .dts-dbd { display: block; margin-top: 6px; padding: 3px 10px; border: 1px solid var(--panel-border); border-radius: 8px;
          background: var(--canvas-soft); color: var(--text-muted); font-size: 11px; font-weight: 700; cursor: pointer; white-space: nowrap; }
        .dts-dbd:hover { border-color: var(--panel-border-hover); color: var(--text); }
        .dts { display: flex; flex-direction: column; gap: 12px; }
        .dts-intro { margin: 0; font-size: 13px; line-height: 1.6; color: var(--text-secondary); }
        .dts-boxes { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 10px; }
        .dts-stat { display: flex; flex-direction: column; gap: 4px; padding: 12px 14px; border-radius: 14px; background: var(--panel);
          border: 1px solid var(--panel-border); min-width: 0; }
        .dts-k { font-size: 10.5px; font-weight: 800; letter-spacing: 0.06em; text-transform: uppercase; color: var(--text-faint); }
        .dts-v { font-family: var(--font-data); font-size: 22px; font-weight: 700; color: var(--text); font-variant-numeric: tabular-nums; }
        .dts-v.gain { color: var(--gain); }
        .dts-v.loss { color: var(--loss); }
        .dts-s { font-size: 12px; color: var(--text-muted); }
        .dts-warn { margin: 0; padding: 8px 12px; border-radius: 10px; font-size: 12.5px; color: var(--text);
          background: var(--warn-dim); border: 1px solid var(--warn-border); }
        .dts-eq { margin: 4px 0; }
        .dts-bar { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px; }
        .dts-chips { display: inline-flex; flex-wrap: wrap; gap: 6px; }
        .dts-chip { font: inherit; font-size: 12px; font-weight: 800; padding: 4px 11px; border-radius: 999px; cursor: pointer;
          color: var(--text-secondary); background: var(--panel); border: 1px solid var(--panel-border); }
        .dts-chip span { font-family: var(--font-data); font-weight: 700; color: var(--text-muted); margin-left: 2px; }
        .dts-chip.on { color: var(--brand); border-color: var(--brand); box-shadow: 0 0 0 1px var(--brand) inset; }
        .dts-chip:disabled { opacity: 0.5; cursor: default; }
        .dts-chip:focus-visible, .dts :global(.dts-link:focus-visible) { outline: 2px solid var(--accent); outline-offset: 2px; }
        .dts-find { font: inherit; font-size: 12.5px; padding: 5px 10px; min-width: 230px; border-radius: 8px;
          border: 1px solid var(--border); background: var(--panel); color: var(--text); }
        .dts-h { margin: 8px 0 0; font-size: 14px; font-weight: 800; color: var(--text); }
        .dts-h-row { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px; }
        .dts-foot { margin: 0; font-size: 12px; line-height: 1.5; color: var(--text-muted); }
        .dts-scroll { overflow-x: auto; border-radius: 12px; border: 1px solid var(--panel-border); background: var(--panel); }
        .dts-tall { max-height: 72vh; overflow-y: auto; }
        .dts-t { width: 100%; border-collapse: collapse; font-size: 12.5px; font-variant-numeric: tabular-nums; }
        .dts-t th { position: sticky; top: 0; z-index: 1; background: var(--panel); font-size: 10.5px; font-weight: 800;
          letter-spacing: 0.04em; text-transform: uppercase; color: var(--text-faint); text-align: right; padding: 7px 8px;
          border-bottom: 1px solid var(--panel-border); white-space: nowrap; }
        .dts-t td { text-align: right; padding: 6px 8px; border-bottom: 1px solid var(--panel-border); color: var(--text);
          white-space: nowrap; vertical-align: top; }
        .dts-t .l { text-align: left; }
        .dts-t td.gain { color: var(--gain); }
        .dts-t td.loss { color: var(--loss); }
        .dts-t tr.dts-in td { background: var(--panel-tint, transparent); }
        .dts-t tr.dts-off td { color: var(--text-muted); }
        .dts-strats .cmb-c { width: 38px; min-width: 38px; padding: 4px 2px; text-align: center; }
        .dts-strat { white-space: normal !important; min-width: 220px; max-width: 360px; }
        .dts-why { white-space: normal !important; min-width: 160px; color: var(--text-secondary) !important; }
        .dts-sub { font-size: 11.5px; color: var(--text-muted); }
        .dts-sub.loss { color: var(--loss); }
        .dts-also { color: var(--text-faint); }
        /* :global - deskCell builds these outside the returned tree, where styled-jsx adds no scope class */
        .dts :global(.dts-tag) { display: inline-block; margin-left: 6px; font-size: 10.5px; font-weight: 700; padding: 0 7px;
          border-radius: 999px; background: var(--canvas-soft); border: 1px solid var(--panel-border); color: var(--text-muted);
          white-space: nowrap; }
        .dts :global(.dts-link) { font: inherit; font-weight: 700; padding: 0; border: 0; background: none; color: var(--brand);
          cursor: pointer; text-align: left; }
        .dts :global(.dts-link:hover) { text-decoration: underline; }
        .dts-pill { font-size: 10.5px; font-weight: 800; padding: 1px 8px; border-radius: 999px; letter-spacing: 0.03em; }
        .dts-pill.live { background: var(--loss-dim); color: var(--loss); border: 1px solid var(--loss); }
        .dts-pill.shadow { background: var(--brand-dim); color: var(--brand); }
        .dts-pill.off { background: var(--canvas-soft); color: var(--text-muted); border: 1px solid var(--panel-border); }
        .dts-side.long { color: var(--gain); font-weight: 700; }
        .dts-side.short { color: var(--loss); font-weight: 700; }
        .dts-dim { color: var(--text-muted); }
        .dts-empty { margin: 0; font-size: 13px; }
        .gain { color: var(--gain); }
        .loss { color: var(--loss); }
      `}</style>
    </div>
  );
}
