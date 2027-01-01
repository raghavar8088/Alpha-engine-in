"use client";

// Delta Live Telegram Trading (1 Jan 2027, the owner: "UI should be exactly the Delta Exchange Live Trading module, in this two
// desks, one is crypto and one is gold"): REAL MONEY. The signals of the Telegram channels added in the Telegram Signals module
// become real positions on Delta Exchange India, on the same two sub-accounts as the Premium Crypto Desk and the Premium Gold
// Desk. The page is the Main Desk of /delta-live with these two desks: the boxes, every desk's equity curve, a card a desk and
// under it the shown desk's own curve and controls. Every request that changes a desk is LiveDelta's; this page only reads
// (GET /api/premium-paper/live/desk/tg_crypto and tg_gold). Backend: app/services/telegram_delta.py inside premium_live.
// ?desk=gold opens the gold desk, ?view=conversion the Conversion view.
import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import PageHeader from "../../components/PageHeader";
import { apiFetch } from "../../lib/api";
import LiveDelta, { MODE, ago, usd, tone, spct, signedN, bookLabel, type LiveStatus } from "../premium-strategies/LiveDelta";
import { DayBlock, DayCalendar } from "../premium-strategies/dailyStrip";
import { dollars } from "../premium-strategies/format";
import { useDeskDayRows } from "../premium-strategies/deltaDays";
import EquityCurve, { addDays, type EqDay, type EqSeries, type EqStats } from "../delta-live/EquityCurve";
import Conversion from "../delta-live/Conversion";
import { deltaSplit } from "../delta-live/deltaSplit";
import { readerLine } from "./TgSignals";

type DeskKey = "tg_crypto" | "tg_gold";
type View = "desks" | "conversion";
const DESKS: { key: DeskKey; q: "crypto" | "gold"; label: string; product: string; mate: string; mateView: string; tab: string; intro: string }[] = [
  { key: "tg_crypto", q: "crypto", label: "Crypto desk", product: "every coin on Delta", mate: "Premium Crypto Desk", mateView: "premium-crypto", tab: "Crypto",
    intro: "The signals of the channels you add in Telegram signals (Crypto tab) become real positions on the Premium Crypto Desk's Delta sub-account: both desks share its money. A signal is taken only if it was posted after you added the channel, its coin is on Delta, and it names a stop loss or a target." },
  { key: "tg_gold", q: "gold", label: "Gold desk", product: "XAUTUSD", mate: "Premium Gold Desk", mateView: "premium-gold", tab: "Gold",
    intro: "The signals of the channels you add in Telegram signals (Gold tab) become real positions in Delta's XAUTUSD on the Premium Gold Desk's Delta sub-account: both desks share its money. A signal is taken only if it was posted after you added the channel and names a stop loss or a target. No new trade while spot gold is closed (Saturday 3:30 AM to Monday 4:30 AM IST)." },
];
const POLL_MS = 15000;
const CV: Record<string, number> = { BTCUSD: 0.001, ETHUSD: 0.01, XAUTUSD: 0.001 };     // one contract, where the status does not say
const plural = (n: number, w: string) => `${n} ${w}${n === 1 ? "" : "s"}`;
const word = (m: LiveStatus["mode"]) => (m === "live" ? "LIVE" : m === "shadow" ? "SHADOW" : "OFF");

type Pick = LiveStatus["picks"][number];
const keyOf = (p: { acct: string; mkt: string }) => `${p.acct}|${p.mkt}`;
const openSum = (xs: LiveStatus["open"]) => xs.reduce((a, t) => a + (t.unrealised_usd ?? 0), 0);
const daysOf = (s: LiveStatus | null): EqDay[] => (s?.results?.by_day ?? []).map((d) => ({ date: d.day, pnl: d.pnl_usd, trades: d.trades, wins: d.wins }));
const statsOf = (r: Pick["results"] | LiveStatus["results"]): EqStats | null => (r
  ? { net: r.net_usd, trades: r.trades, wins: r.wins, maxDd: r.max_dd_usd, returnPct: r.return_pct, basisUsd: r.peak_margin_usd || null } : null);
const firstOf = (xs: (number | null | undefined)[]) => {
  const ok = xs.filter((x): x is number => typeof x === "number" && x > 0);
  return ok.length ? Math.min(...ok) : null;
};

function useDesks() {
  const [st, setSt] = useState<Record<DeskKey, LiveStatus | null>>({ tg_crypto: null, tg_gold: null });
  const [err, setErr] = useState<Record<DeskKey, string | null>>({ tg_crypto: null, tg_gold: null });
  const [now, setNow] = useState(() => Date.now() / 1000);
  const load = useCallback(async () => {
    await Promise.all(DESKS.map(async ({ key }) => {
      try {
        const s = (await apiFetch(`/api/premium-paper/live/desk/${key}`)) as LiveStatus;
        setSt((x) => ({ ...x, [key]: s }));
        setErr((x) => ({ ...x, [key]: null }));
      } catch (e) {
        setErr((x) => ({ ...x, [key]: e instanceof Error ? e.message : "could not be read" }));
      }
    }));
    setNow(Date.now() / 1000);
  }, []);
  useEffect(() => {
    load();
    const t = setInterval(load, POLL_MS), f = () => { void load(); };
    window.addEventListener("delta-picks-changed", f);          // a channel switched, sized or deleted below
    return () => { clearInterval(t); window.removeEventListener("delta-picks-changed", f); };
  }, [load]);
  return { st, err, now };
}

export default function DeltaTelegramPage() {
  const { st, err, now } = useDesks();
  const [desk, setDesk] = useState<DeskKey>("tg_crypto");
  const [view, setView] = useState<View>("desks");
  useEffect(() => {
    const sp = new URLSearchParams(window.location.search);
    if (sp.get("desk") === "gold") setDesk("tg_gold");
    if (sp.get("view") === "conversion") setView("conversion");
  }, []);
  const toUrl = (k: string, v: string | null) => {
    const u = new URL(window.location.href);
    if (v) u.searchParams.set(k, v); else u.searchParams.delete(k);
    window.history.replaceState(null, "", u.toString());
  };
  const choose = (k: DeskKey) => { setDesk(k); toUrl("desk", k === "tg_gold" ? "gold" : null); };
  const chooseView = (v: View) => { setView(v); toUrl("view", v === "desks" ? null : v); };

  const cur = DESKS.find((d) => d.key === desk)!, s0 = st[desk];
  const both = DESKS.map((d) => st[d.key]).filter((x): x is LiveStatus => !!x);
  const absent = DESKS.every((d) => err[d.key] === "Not Found" && !st[d.key]);      // the server does not have the module yet

  // ── the boxes: both desks' own trades added up ──
  const today = both.reduce((a, s) => a + s.today.live, 0);
  const allPnl = both.reduce((a, s) => a + s.totals.live.pnl_usd, 0);
  const closed = both.reduce((a, s) => a + s.totals.live.trades, 0), wins = both.reduce((a, s) => a + s.totals.live.wins, 0);
  const open = both.reduce((a, s) => a + s.open.length, 0), openPnl = both.reduce((a, s) => a + openSum(s.open), 0);
  // the two sub-accounts' money; each is shared with its Premium desk, and read every minute whatever the desks' switches
  const purse = (s: LiveStatus | null) => s?.subaccount?.wallet ?? s?.wallet ?? null;
  const pc = purse(st.tg_crypto), pg = purse(st.tg_gold);
  // Delta's own unrealized figure covers a sub-account whole (deltaSplit.ts), so its Premium desk's trades are in it too
  const onAcct = both.reduce((a, s) => a + (s.account_open ?? s.open).length, 0);
  const splits = both.map((s) => (s.books && !s.books.why ? deltaSplit(s.account_open ?? s.open, s.books.account,
    (p) => Number((s.products?.[p] as { contract_value?: number } | undefined)?.contract_value) || CV[p]) : null));
  const unreal = both.length === DESKS.length && splits.every((x) => x) ? splits.reduce((a, x) => a + x!.unrealised, 0) : null;

  // ── the equity curves, as /delta-live's ──
  const allSeries: EqSeries[] = [
    { key: "all", label: "All desks", days: addDays(...both.map(daysOf)), openUsd: openPnl, openN: open, stats: { net: allPnl, trades: closed, wins },
      startedAt: firstOf(both.map((s) => s.results?.first_at)) },
    ...DESKS.filter((d) => st[d.key]).map((d) => {
      const s = st[d.key]!;
      return { key: d.key, label: d.label, days: daysOf(s), stats: statsOf(s.results), openUsd: openSum(s.open), openN: s.open.length, startedAt: s.results?.first_at ?? null };
    }),
  ];
  const picks: Pick[] = s0?.picks ?? [], mine = s0?.open ?? [];
  const rows = useDeskDayRows(absent ? undefined : desk, String(picks.reduce((a, p) => a + (p.results?.trades ?? 0), 0)));
  const deskSeries: EqSeries[] = [
    { key: "all", label: "All channels", days: daysOf(s0), stats: statsOf(s0?.results), openUsd: openSum(mine), openN: mine.length, startedAt: s0?.results?.first_at ?? null },
    ...(!rows.rows ? [] : picks.filter((p) => (p.results?.trades ?? 0) > 0 || mine.some((t) => keyOf(t) === keyOf(p))).map((p) => {
      const k = keyOf(p), o = mine.filter((t) => keyOf(t) === k);
      return { key: k, label: p.acct, days: rows.rows?.[k] ?? [], stats: statsOf(p.results), openUsd: openSum(o), openN: o.length, startedAt: p.results?.first_at ?? null };
    }).sort((a, b) => a.label.localeCompare(b.label))),
  ];

  // what does not match on a sub-account: shown here, matched on the Premium desk's tab, where its buttons are
  const cautions = DESKS.flatMap((d) => (st[d.key]?.books?.rows ?? []).filter((r) => r.show).map((r) => ({ d, r, at: st[d.key]?.books?.at })));
  const reading = DESKS.filter((d) => st[d.key]?.picks.length).map((d) => ({ d, line: readerLine(st[d.key]!.telegram, now, st[d.key]!.picks.map((p) => p.acct)) }));
  const silent = reading.filter((x) => !x.line.ok);

  return (
    <div className="dlx">
      <PageHeader crumb="Delta Live Telegram Trading" title="Delta Live Telegram Trading"
        subtitle="Real money on Delta Exchange India: the signals of the Telegram channels you add become real positions, on a crypto desk and a gold desk."
        actions={
          <Link href={`/telegram-signals?tab=${cur.q}`} prefetch={false} style={{ fontSize: 12.5, fontWeight: 700, color: "var(--brand)", textDecoration: "none",
            padding: "6px 10px", border: "1px solid var(--panel-border)", borderRadius: 8, background: "var(--panel)", whiteSpace: "nowrap" }}>Telegram signals: add a channel ›</Link>
        } />

      {absent ? (
        <section className="dlx-caution" role="status">
          <div className="dlx-caution-h">The trading server does not have this module yet</div>
          <div className="dlx-caution-s">The page is ready; its two desks start working once the server part is installed. Nothing is traded until then.</div>
        </section>
      ) : (<>
      {cautions.length ? (
        <section className="dlx-caution" role="alert" aria-label="Caution: a Delta sub-account does not match its trades">
          <div className="dlx-caution-h"><span aria-hidden="true">⚠</span> Caution: a Delta sub-account does not match its trades</div>
          <ul>
            {cautions.map(({ d, r, at }) => (
              <li key={`${d.key}|${r.product}`}>
                <b>{r.product}</b>{`: the sub-account of the ${d.mate} and this page's ${d.label} holds `}<b>{signedN(r.account)}</b>{" contracts, their open trades "}<b>{signedN(r.trades)}</b>
                {r.desks.length ? ` (${r.desks.map((x) => `${bookLabel(x.desk)} ${signedN(x.net)} in ${plural(x.trades, "trade")}`).join(", ")})` : " (no open trade)"}
                {`, since ${ago(r.since, now)}. `}
                <Link href={`/delta-live?view=${d.mateView}`} prefetch={false} style={{ color: "var(--brand)", fontWeight: 700 }}>{`Match them on the ${d.mate}'s tab ›`}</Link>
                {` Checked ${ago(at, now)}.`}
              </li>
            ))}
          </ul>
          <div className="dlx-caution-s">The desks keep trading; this check only reads Delta and never changes anything there.</div>
        </section>
      ) : null}
      {silent.length ? (
        <section className="dlx-caution" role="alert" aria-label="The channels are not being read">
          <div className="dlx-caution-h"><span aria-hidden="true">⚠</span> Telegram channels</div>
          <ul>{[...new Map(silent.map((x) => [x.line.text, x])).values()].map(({ d, line }) => <li key={d.key}>{line.text}</li>)}</ul>
        </section>
      ) : null}

      <div className="dlx-views" role="tablist" aria-label="Page view">
        <button type="button" role="tab" aria-selected={view === "desks"} className={view === "desks" ? "on" : ""} onClick={() => chooseView("desks")}>Telegram desks</button>
        <button type="button" role="tab" aria-selected={view === "conversion"} className={view === "conversion" ? "on" : ""} onClick={() => chooseView("conversion")}>Conversion</button>
      </div>

      {view === "conversion" ? <Conversion books={DESKS.map((d) => st[d.key])} now={now} /> : (<>
      <section className="dlx-account" aria-label="Both desks' money">
        <div className="dlx-stat">
          <span className="dlx-k">Delta wallets</span>
          <span className="dlx-v">{pc || pg ? usd((pc?.balance ?? 0) + (pg?.balance ?? 0)) : "—"}</span>
          <span className="dlx-s">{pc || pg ? `${pc ? `crypto ${usd(pc.balance)}, ${usd(pc.available)} free` : "crypto not read"} · ${pg ? `gold ${usd(pg.balance)}, ${usd(pg.available)} free` : "gold not read"} · shared with the Premium desks` : "the two sub-accounts, read every minute"}</span>
        </div>
        <div className="dlx-stat">
          <span className="dlx-k">Today, both desks (IST)</span>
          <span className={`dlx-v ${tone(today)}`}>{both.length ? usd(today, true) : "—"}</span>
          <span className="dlx-s">real money, closed and open trades of the day</span>
        </div>
        <div className="dlx-stat">
          <span className="dlx-k">All real trades</span>
          <span className={`dlx-v ${tone(allPnl)}`}>{both.length ? usd(allPnl, true) : "—"}</span>
          <span className="dlx-s">{`${closed} closed · ${closed ? Math.round((100 * wins) / closed) : 0}% won`}</span>
        </div>
        <div className="dlx-stat">
          <span className="dlx-k">Open now</span>
          <span className={`dlx-v ${open ? tone(openPnl) : ""}`}>{open ? usd(openPnl, true) : "0"}</span>
          <span className="dlx-s">{`${plural(open, "position")} on both desks`}</span>
        </div>
        <div className="dlx-stat dlx-stat-delta" title="Delta adds up every trade of a coin on a sub-account into one position, so its own figure covers the Telegram desk and the Premium desk together.">
          <span className="dlx-k">On Delta, unrealized</span>
          <span className={`dlx-v ${onAcct ? tone(unreal) : ""}`}>{!onAcct ? "0" : unreal !== null ? usd(unreal, true) : "—"}</span>
          <span className="dlx-s">{!onAcct ? "nothing open on the two sub-accounts" : unreal !== null ? `both sub-accounts whole: ${onAcct - open ? `${plural(onAcct - open, "trade")} of the Premium desks included` : "only these desks' trades now"}`
            : "shown while Delta matches the desks' trades"}</span>
        </div>
      </section>

      <EquityCurve title="Equity · All Desks" pickLabel="Desk" series={allSeries} wait={!both.length}
        plotNote="Cumulative P&L of both desks (USD)" basis="both desks' closed real trades" />

      <div className="dlx-desks" role="tablist" aria-label="Desks">
        {DESKS.map((d) => {
          const s = st[d.key], m = s ? MODE[s.mode] ?? MODE.off : null, on = desk === d.key;
          const run = s?.picks.reduce((a, p) => a + (p.paper?.open.length ?? 0), 0) ?? 0, line = reading.find((x) => x.d.key === d.key)?.line;
          return (
            <button key={d.key} type="button" role="tab" aria-selected={on} aria-controls="dlx-panel" id={`dlx-tab-${d.key}`}
              className={`dlx-desk${on ? " on" : ""}`} onClick={() => choose(d.key)}>
              <span className="dlx-desk-top">
                <span className="dlx-desk-name">{d.label} <span className="dlx-prod">{d.product}</span></span>
                {m ? <span className={`dlx-pill ${m.cls}`}>{word(s!.mode)}</span> : <span className="dlx-pill off">{err[d.key] ? "unreadable" : "…"}</span>}
              </span>
              {s ? (
                <>
                  <span className="dlx-picks" title={s.picks.map((p) => p.acct).join(" · ")}>
                    {s.picks.length ? plural(s.picks.length, "channel") : "No channel yet"}
                    {s.picks.length ? <span className="dlx-on">{` · ${plural(run, "signal")} running`}</span> : null}
                  </span>
                  <span className="dlx-desk-nums">
                    <span>Today <b className={tone(s.today.live)}>{usd(s.today.live, true)}</b></span>
                    <span>All <b className={tone(s.totals.live.pnl_usd)}>{usd(s.totals.live.pnl_usd, true)}</b></span>
                    <span>Open now <b className={s.open.length ? tone(openSum(s.open)) : ""}>{s.open.length ? usd(openSum(s.open), true) : "0"}</b></span>
                    <span>{s.totals.live.trades} closed</span>
                    <span>{s.open.length} open</span>
                  </span>
                  {s.results && s.results.trades > 0 ? (
                    <span className="dlx-desk-stats" title={`Real money, closed trades. Return = net P&L ÷ the most margin the desk held at one time (${usd(s.results.peak_margin_usd)}).`}>
                      <span className="dlx-st"><span className="dlx-st-k">Trading days</span><b>{s.results.days}</b></span>
                      <span className="dlx-st"><span className="dlx-st-k">Total return</span><b className={tone(s.results.return_pct)}>{spct(s.results.return_pct)}</b></span>
                      <span className="dlx-st"><span className="dlx-st-k">Avg % / trading day</span><b className={tone(s.results.avg_day_pct)}>{spct(s.results.avg_day_pct)}</b></span>
                      <span className="dlx-st"><span className="dlx-st-k">Win rate</span><b>{s.results.win_pct === null ? "—" : `${s.results.win_pct.toFixed(1)}%`}</b></span>
                      <span className="dlx-st"><span className="dlx-st-k">Profit factor</span><b>{s.results.pf === null ? "—" : s.results.pf.toFixed(2)}</b></span>
                      <span className="dlx-st"><span className="dlx-st-k">Max drawdown</span><b className={tone(s.results.max_dd_usd)}>{usd(s.results.max_dd_usd, true)}</b></span>
                    </span>
                  ) : null}
                  {s.results?.by_day?.length ? (() => {
                    const byDay = s.results.by_day.map((x) => ({ date: x.day, pnl: x.pnl_usd, trades: x.trades })), cap = s.results.peak_margin_usd || undefined;
                    return (
                      <span className="dlx-desk-days">
                        <DayBlock days={byDay} capital={cap} money={dollars} />
                        <span className="dlx-desk-cal">
                          <DayCalendar days={byDay} capital={cap} money={dollars} months={2} basis={`the desk's peak margin (${usd(s.results.peak_margin_usd)}, its Total return basis)`} />
                        </span>
                      </span>
                    );
                  })() : null}
                  <span className="dlx-desk-foot">
                    {s.switched_off ? <span className="loss">Switched off: {s.switched_off}</span>
                      : `checked ${ago(s.last_cycle_at, now)}${s.errors_in_row ? ` · ${plural(s.errors_in_row, "venue error")} in a row` : ""}`}
                    {line?.ok ? ` · ${line.text.charAt(0).toLowerCase()}${line.text.slice(1)}` : null}
                  </span>
                  <span className="dlx-desk-book">
                    <span className="dlx-desk-book-k">Delta sub-account</span>
                    <span>{`shared with the ${d.mate}${purse(s) ? ` · ${usd(purse(s)!.available)} free of ${usd(purse(s)!.balance)}` : ""}`}</span>
                  </span>
                </>
              ) : <span className="dlx-desk-foot">{err[d.key] ? `could not be read: ${err[d.key]}` : "loading…"}</span>}
            </button>
          );
        })}
      </div>

      <div id="dlx-panel" role="tabpanel" aria-labelledby={`dlx-tab-${desk}`}>
        <div className="dlx-eq">
          <EquityCurve key={desk} title={`Equity · ${cur.label}`} pickLabel="Channel" series={deskSeries} wait={!s0} why={!s0 && err[desk] ? err[desk] : null}
            basis="its channels' closed real trades on this desk" />
        </div>
        <LiveDelta key={desk} desk={desk} intro={<>{cur.intro}</>} cols="delta" />
      </div>

      <details className="dlx-how">
        <summary>How these desks trade</summary>
        <p>
          <b>Adding a channel.</b>{" Open Telegram signals, Crypto or Gold tab, find the channel in the ranked table and press Add to live trading under its name. It joins the desk of its market at the lots you give and "
            + "is ON. Only signals posted after that are traded. Here each channel has its own ON/OFF switch and lots, and a switched-off one can be deleted."}
        </p>
        <p>
          <b>From post to position.</b>{" A program on the server reads the live channels' public pages every 5 seconds. A new signal goes in at the market price once its entry price is reached: a post that says now goes in at once. "
            + "When the first target or the stop is reached before the entry, the signal is dropped; after 2 days it is dropped too. A gold signal is judged on live spot gold, and its stop and targets are moved by the difference to Delta's XAUTUSD."}
        </p>
        <p>
          <b>Size.</b>{" On the gold desk 1 lot is one XAUTUSD contract (0.001 ounce). On the crypto desk 1 lot is about the money of one bitcoin contract (0.001 BTC), at least one contract of the coin. The lots are shared out over the "
            + "signal's targets, each part a trade of its own; 1 lot goes to the first target. Leverage is 10x."}
        </p>
        <p>
          <b>Getting out.</b>{" Each part closes at its own target or at the stop loss. A signal without a stop loss gets one 3% away. When the channel clearly answers its own signal with close, its trades are closed. After 7 days the rest is closed."}
        </p>
        <p>
          <b>The money.</b>{" The Crypto desk trades on the Premium Crypto Desk's Delta sub-account, the Gold desk on the Premium Gold Desk's. Each pair shares one wallet: what one desk holds as margin, the other cannot use, and a signal that finds no free "
            + "money within 10 minutes is not taken. Delta keeps one position a coin on a sub-account, the sum of both desks' trades; each trade still closes on its own. Each desk has its own Live trading switch and starts OFF. "}
          <Link href="/delta-live?view=premium-crypto" prefetch={false}>Premium Crypto Desk ›</Link>{" "}<Link href="/delta-live?view=premium-gold" prefetch={false}>Premium Gold Desk ›</Link>
        </p>
        <p>
          <b>What is not known.</b>{" No channel here was tested on past years. Many channels delete calls that lost, so their own record can look better than it was. The P&L & Activity Tracker of Delta Exchange Live Trading reads the main Delta account only, so these trades are not in it."}
        </p>
      </details>
      </>)}
      </>)}

      <style jsx>{`
        .dlx { padding: 0 0 40px; display: flex; flex-direction: column; gap: 16px; }
        .dlx-views { display: inline-flex; flex-wrap: wrap; max-width: 100%; align-self: flex-start; border: 1px solid var(--panel-border);
          border-radius: 10px; overflow: hidden; background: var(--panel); }
        .dlx-views button { font: inherit; font-size: 13px; font-weight: 800; padding: 8px 14px; border: 0; background: none; color: var(--text-muted);
          cursor: pointer; display: inline-flex; align-items: center; gap: 6px; }
        .dlx-views button + button { border-left: 1px solid var(--panel-border); }
        .dlx-views button.on { background: var(--brand-dim); color: var(--brand); }
        .dlx-views button:focus-visible { outline: 2px solid var(--brand); outline-offset: -2px; }
        .dlx-account { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 12px; }
        .dlx-eq { margin: 0 0 16px; }
        .dlx-stat { display: flex; flex-direction: column; gap: 4px; padding: 14px 16px; border-radius: 14px; background: var(--panel);
          border: 1px solid var(--panel-border); min-width: 0; }
        .dlx-k { font-size: 10.5px; font-weight: 800; letter-spacing: 0.06em; text-transform: uppercase; color: var(--text-faint); }
        .dlx-v { font-family: var(--font-data); font-size: 24px; font-weight: 700; color: var(--text); font-variant-numeric: tabular-nums; }
        .dlx-v.gain, .dlx-desk-nums b.gain { color: var(--gain); }
        .dlx-v.loss, .dlx-desk-nums b.loss, .dlx-desk-foot .loss { color: var(--loss); }
        .dlx-s { font-size: 12px; color: var(--text-muted); }
        .dlx-caution { padding: 12px 16px; border-radius: 14px; background: var(--warn-dim); border: 1px solid var(--warn-border);
          color: var(--text); }
        .dlx-caution-h { font-size: 14px; font-weight: 800; color: var(--warn); }
        .dlx-caution ul { margin: 8px 0 0; padding-left: 18px; display: flex; flex-direction: column; gap: 6px; font-size: 13px;
          line-height: 1.55; color: var(--text-secondary); }
        .dlx-caution li b { color: var(--text); }
        .dlx-caution-s { margin-top: 8px; font-size: 12px; color: var(--text-muted); }
        .dlx-desks { display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 12px; }
        .dlx-desk { display: flex; flex-direction: column; gap: 8px; text-align: left; padding: 14px 16px; border-radius: 14px;
          background: var(--panel); border: 1px solid var(--panel-border); color: var(--text); cursor: pointer; font: inherit;
          transition: border-color 0.15s, box-shadow 0.15s; }
        .dlx-desk:hover { border-color: var(--panel-border-hover); }
        .dlx-desk.on { border-color: var(--brand); box-shadow: 0 0 0 1px var(--brand) inset; background: var(--panel-tint, var(--panel)); }
        .dlx-desk:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
        .dlx-desk-top { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
        .dlx-desk-name { font-size: 15px; font-weight: 800; }
        .dlx-prod { font-size: 11px; font-weight: 700; padding: 1px 7px; border-radius: 999px; margin-left: 4px;
          background: var(--canvas-soft); border: 1px solid var(--panel-border); color: var(--text-muted); }
        .dlx-pill { font-size: 11.5px; font-weight: 800; padding: 3px 10px; border-radius: 999px; letter-spacing: 0.03em; }
        .dlx-pill.live { background: var(--loss); color: #fff; }
        .dlx-pill.shadow { background: var(--brand-dim); color: var(--brand); }
        .dlx-pill.off { background: var(--canvas-soft); color: var(--text-muted); border: 1px solid var(--panel-border); }
        .dlx-picks { font-size: 13px; font-weight: 700; color: var(--text-secondary); }
        .dlx-on { color: var(--brand); }
        .dlx-desk-nums { display: flex; flex-wrap: wrap; gap: 4px 16px; font-size: 12.5px; color: var(--text-muted); }
        .dlx-desk-nums b { font-family: var(--font-data); color: var(--text); }
        .dlx-desk-foot { font-size: 11.5px; color: var(--text-faint); }
        .dlx-desk-stats { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px 12px; padding: 10px 0 2px;
          border-top: 1px solid var(--panel-border); }
        .dlx-st { display: flex; flex-direction: column; gap: 1px; min-width: 0; }
        .dlx-st-k { font-size: 10px; font-weight: 800; letter-spacing: 0.05em; text-transform: uppercase; color: var(--text-faint); }
        .dlx-st b { font-family: var(--font-data); font-size: 15px; font-weight: 700; color: var(--text); font-variant-numeric: tabular-nums; }
        .dlx-st b.gain { color: var(--gain); }
        .dlx-st b.loss { color: var(--loss); }
        .dlx-how { padding: 12px 16px; border-radius: 14px; background: var(--panel); border: 1px solid var(--panel-border); }
        .dlx-how summary { cursor: pointer; font-size: 13px; font-weight: 800; color: var(--text); }
        .dlx-how p { margin: 10px 0 0; font-size: 13px; line-height: 1.6; color: var(--text-secondary); }
        .dlx-desk-days { display: block; padding: 10px 0 2px; border-top: 1px solid var(--panel-border); }
        .dlx-desk-cal { display: block; margin-top: 14px; }
        .dlx-desk-book { display: flex; flex-wrap: wrap; align-items: baseline; gap: 2px 8px; padding-top: 8px; font-size: 12px;
          color: var(--text-muted); border-top: 1px solid var(--panel-border); }
        .dlx-desk-book-k { font-size: 10px; font-weight: 800; letter-spacing: 0.05em; text-transform: uppercase; color: var(--text-faint); }
        @media (max-width: 640px) {
          .dlx-v { font-size: 20px; }
          .dlx-account { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; } .dlx-stat { padding: 12px; }
          .dlx-stat-delta { grid-column: 1 / -1; }
        }
        .dlx :global(table.eqc-sr) { display: block; }      /* the curve's table for screen readers: a table ignores its 1px width */
        .dlx-how p :global(a) { color: var(--brand); font-weight: 700; white-space: nowrap; }
      `}</style>
    </div>
  );
}
