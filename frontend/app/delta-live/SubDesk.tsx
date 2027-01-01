"use client";

// 8 Dec 2026 (the owner's ask): the Delta Exchange Live Trading page's Premium Crypto Desk and Premium Gold Desk -
// REAL money, each on a Delta Exchange India sub-account of its own with its own API key (premium_live's desks
// premium_crypto_desk and premium_gold_desk, on its sub-accounts crypto_sub and gold_sub). They trade the way the
// bitcoin and gold desks do - every signal of a strategy on them copied to Delta with that strategy's own stop and
// target - and nothing on them touches the six books that share the original account: their own switch, lots, trades,
// results and account check. Each opens from the page's view tabs (?view=premium-crypto, ?view=premium-gold) once the
// server has the desk (before that its route answers 404 and the page looks as it did). They start with no strategy
// (the owner sends the lists) and OFF.
//
// The view: the sub-account (its key set or not, the Delta user id its key reads, its wallet and what it holds), its
// own caution when Delta and the desk's trades differ - every action here names the desk, so the server reads and
// changes only this sub-account - what was matched from here, the desk's equity curve and the desk itself (LiveDelta,
// whose every request is the desk's own route).
// 1 Jan 2027: each of the two sub-accounts is shared with a desk of Delta Live Telegram Trading (/delta-telegram). The
// status then carries every open trade on the account (`account_open`); what Delta holds is compared with all of them, and
// the lines below name the other desk while it has a trade there. An older server sends none: everything reads as before.
import { useCallback, useEffect, useState } from "react";
import { apiFetch } from "../../lib/api";
import LiveDelta, { ago, usd, tone, px, ist, signedN, sideWord, bookConfirmText, bookedText, bookLabel,
  type LiveStatus, type BooksRow, type BookTrade, type BookFix } from "../premium-strategies/LiveDelta";
import EquityCurve, { type EqDay, type EqSeries, type EqStats } from "./EquityCurve";
import { useDeskDayRows } from "../premium-strategies/deltaDays";
import { deltaSplit } from "./deltaSplit";

export type SubKey = "premium_crypto_desk" | "premium_gold_desk";
export type SubView = "premium-crypto" | "premium-gold";
export type SubDeskDef = { key: SubKey; view: SubView; label: string; product: string; coins: string; like: string;
  gold: boolean };
export const SUB_DESKS: SubDeskDef[] = [
  { key: "premium_crypto_desk", view: "premium-crypto", label: "Premium Crypto Desk", product: "BTCUSD · ETHUSD",
    coins: "Delta's BTCUSD and ETHUSD", like: "the bitcoin desk", gold: false },
  { key: "premium_gold_desk", view: "premium-gold", label: "Premium Gold Desk", product: "XAUTUSD",
    coins: "Delta's XAUTUSD", like: "the gold desk", gold: true },
];
export const isSubView = (v: string | null | undefined): v is SubView => SUB_DESKS.some((d) => d.view === v);
const pathOf = (k: SubKey) => `/api/premium-paper/live/desk/${k}`;
const POLL_MS = 15000;          // the desk shown, as often as the page reads its six books
const IDLE_MS = 60000;          // the other one (its tab's state), and both while another view is shown

/** Both desks' status, read apart from the page's six books: their accounts are not the one those six share, so no
 *  box, caution or curve of the Desks view counts them. The shown one every 15 s, the other every minute. A server
 *  without them answers 404 ("Not Found"): their tabs stay hidden. */
export function useSubDesks(shown: SubKey | null) {
  const [st, setSt] = useState<Record<SubKey, LiveStatus | null>>({ premium_crypto_desk: null, premium_gold_desk: null });
  const [err, setErr] = useState<Record<SubKey, string | null>>({ premium_crypto_desk: null, premium_gold_desk: null });
  const [now, setNow] = useState(() => Date.now() / 1000);
  const load = useCallback(async (k: SubKey) => {
    try {
      const s = (await apiFetch(pathOf(k))) as LiveStatus;
      setSt((x) => ({ ...x, [k]: s }));
      setErr((x) => ({ ...x, [k]: null }));
    } catch (e) {
      setErr((x) => ({ ...x, [k]: e instanceof Error ? e.message : "could not be read" }));
    }
    setNow(Date.now() / 1000);
  }, []);
  useEffect(() => {
    const rest = () => { for (const d of SUB_DESKS) if (d.key !== shown) load(d.key); };
    rest();
    const t = setInterval(rest, IDLE_MS);
    return () => clearInterval(t);
  }, [load, shown]);
  useEffect(() => {
    if (!shown) return;
    load(shown);
    const t = setInterval(() => load(shown), POLL_MS);
    return () => clearInterval(t);
  }, [load, shown]);
  return { st, err, now, load };
}

const signed = (n: number) => signedN(n);
const plural = (n: number, w: string) => `${n} ${w}${n === 1 ? "" : "s"}`;
const FIX_WHAT: Record<BookFix["kind"], string> = { booked: "Booked closed here, no order", closed_on_delta: "Closed on Delta",
  close_failed: "Close on Delta failed", matched_on_delta: "Matched on Delta: the difference",
  match_failed: "Match on Delta failed" };
type MatchOrder = NonNullable<BooksRow["match"]>;
const matchLabel = (m: MatchOrder, product: string) => `${m.side === "sell" ? "Sell" : "Buy"} ${m.size} ${product} on Delta`;
// a desk's figures at the strategy level when the server gives them (as the page's desk cards; 6 Dec 2026)
const levelOf = (s: LiveStatus | null): LiveStatus | null => {
  const L = s?.strategy_level;
  return s && L ? { ...s, today: { ...s.today, live: L.today }, totals: { ...s.totals, live: { ...s.totals.live, ...L.totals } },
    results: L.results, open: [...s.open, ...L.open] } : s;
};

export default function SubDesk({ d, s, err, now, reload }: { d: SubDeskDef; s: LiveStatus | null; err: string | null;
  now: number; reload: () => Promise<void> }) {
  // matching the sub-account from its caution: the action being sent, and its result
  const [fixBusy, setFixBusy] = useState<string | null>(null);
  const [fixMsg, setFixMsg] = useState<string | null>(null);
  const sub = s?.subaccount ?? null;
  const books = s?.books && Array.isArray(s.books.rows) ? s.books : null;
  const caution = (books?.rows ?? []).filter((r) => r.show);
  const canFix = !!books?.actions;
  const canMatch = canFix && !!books?.match;
  const fixes = books?.fixes ?? [];
  const open = s?.open ?? [];
  const openPnl = open.reduce((a, t) => a + (t.unrealised_usd ?? 0), 0);
  const cvOf = (p: string) => {
    const v = Number((s?.products?.[p] as { contract_value?: number } | undefined)?.contract_value);
    return v > 0 ? v : undefined;
  };
  // 1 Jan 2027: every open trade on the sub-account, the Telegram desk's too
  const onAcct = s?.account_open ?? open;
  const others = (s?.account_open ?? []).filter((t) => t.desk !== d.key);
  const mates = Array.from(new Set(others.map((t) => bookLabel(t.desk))));
  const shared = mates.length > 0;
  const whose = shared ? `this desk's and the ${mates.join(" and the ")}'s` : "this desk's";
  const theTrades = shared ? "the two desks' open trades" : "this desk's open trades";
  const split = s && books && !books.why ? deltaSplit(onAcct, books.account, cvOf) : null;
  const pos = sub?.positions ?? null;
  // 9 Dec 2026 (the owner: Delta showed nothing held while this desk listed open positions): Delta keeps ONE position
  // a coin on an account, the sum of every trade on it, so a long and a short of the same coin cancel there. Each
  // coin's open trades on the sub-account added up (both desks' since 1 Jan 2027) are what Delta holds.
  const nets = new Map<string, { long: number; short: number }>();
  for (const t of onAcct) {
    if (t.mode !== "live" || t.status === "entering") continue;      // not on Delta (shadow), or not yet
    const x = nets.get(t.product) ?? { long: 0, short: 0 };
    if (t.side > 0) x.long += t.contracts ?? 0;
    else x.short += t.contracts ?? 0;
    nets.set(t.product, x);
  }
  const heldOf = (sym: string) => (pos ?? []).filter((p) => (p.symbol ?? "") === sym).reduce((a, p) => a + p.size, 0);
  const syms = Array.from(new Set([...Array.from(nets.keys()), ...(pos ?? []).map((p) => p.symbol ?? "")]));
  // Delta, read every minute, holds exactly this desk's trades added up, coin by coin
  const same = !!pos && nets.size > 0
    && syms.every((sym) => heldOf(sym) === (nets.get(sym)?.long ?? 0) - (nets.get(sym)?.short ?? 0));
  const legs = Array.from(nets.entries()).map(([sym, x]) =>
    `${[x.long ? `${x.long} long` : "", x.short ? `${x.short} short` : ""].filter(Boolean).join(" and ")} ${sym}`).join(", ");
  const netText = syms.map((sym) => `${signed(heldOf(sym))} ${sym}`).join(", ");
  // Delta's unrealized, as 0 when it rounds to nothing at the 4 decimals shown (it was a red "−$0.0000" with nothing
  // held on Delta: what is left of adding the trades up, not money)
  const unreal = split ? (Math.abs(split.unrealised) < 0.00005 ? 0 : split.unrealised) : null;

  // the equity curve: the desk at the strategy level, and each of its strategies (the page's desk tabs, 6 Dec 2026)
  type EqPick = LiveStatus["picks"][number];
  const keyOf = (p: { acct: string; mkt: string }) => `${p.acct}|${p.mkt}`;
  const openSum = (xs: LiveStatus["open"]) => xs.reduce((a, t) => a + (t.unrealised_usd ?? 0), 0);
  const statsOf = (r: EqPick["results"] | LiveStatus["results"]): EqStats | null => (r
    ? { net: r.net_usd, trades: r.trades, wins: r.wins, maxDd: r.max_dd_usd, returnPct: r.return_pct, basisUsd: r.peak_margin_usd || null }
    : null);
  const lv = levelOf(s);
  const picks: EqPick[] = s?.picks ?? [];
  const eqRows = useDeskDayRows(d.key, String(picks.reduce((a, p) => a + (p.results?.trades ?? 0), 0)));
  const lvOpen = lv?.open ?? [];
  const days: EqDay[] = (lv?.results?.by_day ?? []).map((x) => ({ date: x.day, pnl: x.pnl_usd, trades: x.trades, wins: x.wins }));
  const series: EqSeries[] = [
    { key: "all", label: "All Strategies", days, stats: statsOf(lv?.results), openUsd: openSum(lvOpen), openN: lvOpen.length,
      startedAt: lv?.results?.first_at ?? null },
    ...(!eqRows.rows ? [] : picks
      .filter((p) => (p.results?.trades ?? 0) > 0 || lvOpen.some((t) => keyOf(t) === keyOf(p)))
      .map((p) => {
        const k = keyOf(p);
        const o = lvOpen.filter((t) => keyOf(t) === k);
        return { key: k, label: `${p.acct} · ${p.product}`, days: eqRows.rows?.[k] ?? [], stats: statsOf(p.results),
          openUsd: openSum(o), openN: o.length, startedAt: p.results?.first_at ?? null };
      })
      .sort((a, b) => a.label.localeCompare(b.label))),
  ];

  // the PIN only when the server requires one (none since the owner's choice of 15 Nov); null = the owner cancelled
  const pinFor = (what: string): string | null => {
    if (s?.pin_required !== true) return "";
    const p = (window.prompt(`Your PIN, to ${what}`) ?? "").trim();
    return p || null;
  };
  const send = async (key: string, path: string, body: Record<string, unknown>, done: (r: Record<string, unknown>) => string,
    who: string) => {
    setFixBusy(key);
    setFixMsg(null);
    try {
      const r = await apiFetch(path, { method: "POST", body: JSON.stringify(body) });
      setFixMsg(r?.ok ? done(r) : `${who}: ${r?.why ?? "Refused."}`);
    } catch (e) {
      setFixMsg(`${who}: ${e instanceof Error ? e.message : "the request failed"}`);
    } finally {
      setFixBusy(null);
      await reload();
    }
  };
  // every request below names this desk: the server reads and changes its sub-account only
  const bookOne = (r: BooksRow, x: BookTrade) => {
    if (fixBusy || !window.confirm(bookConfirmText(x, r, bookLabel(x.desk)))) return;
    const pin = pinFor(`book ${x.acct} closed`);
    if (pin === null) return;
    send(x.id, `/api/premium-paper/live/desk/${x.desk}/book-closed`, { id: x.id, confirm: "REAL MONEY", pin },
      (res) => bookedText(res as Parameters<typeof bookedText>[0]), `${x.acct} ${r.product}`);
  };
  const bookAll = (r: BooksRow) => {
    const n = r.book?.length ?? 0;
    const o = r.outside;
    if (fixBusy || !window.confirm(`${d.label}'s Delta sub-account holds no ${r.product}. Book all ${n} open ${r.product} trades `
      + `of ${shared ? "the two desks" : "this desk"} (${(r.book ?? []).map((x) => `${x.acct} ${sideWord(x.side)} ${x.contracts}${x.desk !== d.key ? `, ${bookLabel(x.desk)}` : ""}`).join("; ")}) closed here, `
      + `with NO order sent? Each one's own stop and target on Delta are cancelled first, and all are booked at one price: `
      + `${o ? `${px(o.avg_price)}, the ${o.side} of ${o.filled} on Delta at ${ist(o.at)} that this app did not send` : "the market's mid price now (no order that closed them was found)"}. `
      + "The server reads the sub-account again first and stops if it holds any.")) return;
    const pin = pinFor(`book the ${r.product} trades closed`);
    if (pin === null) return;
    send(`all:${r.product}`, "/api/premium-paper/live/books/book-all",
      { product: r.product, confirm: "REAL MONEY", pin, desk: d.key },
      (res) => `${plural(Number(res.n) || 0, `${r.product} trade`)} booked closed here: ${usd(Number(res.pnl_usd) || 0, true)} in all `
        + `after Delta's fees. No order was sent.${res.stopped ? ` Stopped: ${res.stopped}.` : ""}`, r.product);
  };
  const closeOnDelta = (r: BooksRow) => {
    const c = r.close;
    if (!c || fixBusy) return;
    if (!window.confirm(`Close ${c.size} ${r.product} on ${d.label}'s Delta sub-account now, with real money? It holds `
      + `${signed(r.account)} ${r.product} and ${theTrades} come to ${signed(r.trades)}, so `
      + `${plural(c.size, "contract")} there ${c.size === 1 ? "is" : "are"} owned by no trade here. One reduce-only market `
      + `${c.side} of ${c.size} is sent: it can only reduce the position, never open one, and no trade, switch or P&L of `
      + "this desk changes. The server reads the sub-account again first and refuses if the number has changed.")) return;
    const pin = pinFor(`close ${c.size} ${r.product} on Delta`);
    if (pin === null) return;
    send(`close:${r.product}`, "/api/premium-paper/live/books/close",
      { product: r.product, size: c.size, confirm: "REAL MONEY", pin, desk: d.key },
      (res) => `${res.side === "sell" ? "Sold" : "Bought"} ${res.filled} ${r.product} on Delta at ${px(Number(res.avg_price) || null)}, `
        + `reduce-only: the sub-account now holds ${signed(Number(res.account_after) || 0)} ${r.product}.`, r.product);
  };
  const matchOnDelta = (r: BooksRow) => {
    const m = r.match;
    if (!m || fixBusy) return;
    if (!window.confirm(`${matchLabel(m, r.product)} (${d.label}'s sub-account) now, with real money? It holds `
      + `${signed(r.account)} ${r.product} and ${theTrades} come to ${signed(r.trades)}. One market ${m.side} of ${m.size} is sent`
      + (m.reduce_only ? ", reduce-only (it can only reduce the position)" : " (not reduce-only)")
      + `, so that it then holds ${signed(r.trades)}, exactly what the trades hold. No trade, switch or P&L of this `
      + "desk changes. The server reads the sub-account again first and refuses if the numbers have changed.")) return;
    const pin = pinFor(`${m.side} ${m.size} ${r.product} on Delta`);
    if (pin === null) return;
    send(`match:${r.product}`, "/api/premium-paper/live/books/match",
      { product: r.product, side: m.side, size: m.size, confirm: "REAL MONEY", pin, desk: d.key },
      (res) => {
        const after = Number(res.account_after) || 0;
        return `${res.side === "sell" ? "Sold" : "Bought"} ${res.filled} ${r.product} on Delta at ${px(Number(res.avg_price) || null)}`
          + `${res.reduce_only ? ", reduce-only" : ""}: the sub-account now holds ${signed(after)} ${r.product}`
          + `${after === Number(res.trades) ? `, the same as ${shared ? "the two desks'" : "this desk's"} trades` : ""}.`;
      }, r.product);
  };
  const bookTable = (r: BooksRow, rows: BookTrade[]) => (
    <div className="dlx-fix-scroll">
      <table className="dlx-fix-t">
        <thead>
          <tr><th className="l">Strategy</th><th className="l"><span className="dlx-sr">Action</span></th>
            <th className="l">Side</th><th>Contracts</th><th>Filled</th><th className="l">Opened (IST)</th><th>Orders on Delta</th></tr>
        </thead>
        <tbody>
          {rows.map((x) => (
            <tr key={`${x.desk}|${x.id}`} className={x.bookable ? "" : "dim"}>
              <td className="l"><b>{x.acct}</b>{x.desk !== d.key ? ` (${bookLabel(x.desk)})` : null}</td>
              <td className="l">
                {x.bookable ? (
                  <button type="button" className="dlx-fix-btn" disabled={!!fixBusy}
                    aria-label={`Book ${x.acct} ${r.product} closed here, no order`} onClick={() => bookOne(r, x)}>
                    {fixBusy === x.id ? "Booking…" : "Book closed here"}
                  </button>
                ) : (
                  <span className="dlx-fix-no" title={x.status !== "open" ? `It is ${x.status} on Delta right now.`
                    : "Booking this one would pass what Delta holds: Delta may still hold it."}>
                    {x.status !== "open" ? x.status : "Delta may hold it"}
                  </span>
                )}
              </td>
              <td className="l"><span className={`dlx-side ${x.side > 0 ? "long" : "short"}`}>{x.side > 0 ? "Long" : "Short"}</span></td>
              <td>{x.contracts}</td>
              <td>{px(x.fill)}</td>
              <td className="l">{ist(x.opened_at)}</td>
              <td>{x.orders_on_delta}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );

  const n = s?.picks.length ?? 0;
  // what its strategies trade (9 Dec 2026: the owner's lists), else what the desk can trade
  const traded = Array.from(new Set((s?.picks ?? []).map((p) => p.product))).sort();
  const coins = traded.length ? `Delta's ${traded.join(" and ")}` : d.coins;
  // the gold desk's Strategy Factory strategies run on the Gold Desk's Factory tab, not on the Premium paper desk
  const factory = (s?.picks ?? []).filter((p) => (p as { src?: string }).src === "gold_sf").map((p) => p.acct);
  const intro = (
    <>
      {`${d.label}: real money on a Delta Exchange India sub-account of its own, apart from the account the bitcoin and gold `
        + `desks share. It trades ${coins} the way ${d.like} does: each signal of a strategy on it becomes a real order `
        + "on its sub-account, with that strategy's own stop and target there. "}
      {n ? `${n} ${n === 1 ? "strategy is" : "strategies are"} on it.` : "No strategy is on it yet: the ones you send are added here."}
      {" Its switch, lots, trades and results are its own, and it starts OFF."}
      {/* 9 Dec 2026 (the owner): the tab starts at zero - LiveDelta's fresh view leaves out everything from before */}
      {s?.picked_at ? ` It shows only its own data, from its start (${ist(Date.parse(s.picked_at) / 1000)} IST): its `
        + "strategies' older records and rank stay on the desks they came from, and an older paper trade shows only if "
        + "this desk copied it." : null}
    </>
  );

  return (
    <div className="sdx">
      <section className="dlx-account" aria-label={`${d.label}: its Delta sub-account`}>
        <div className="dlx-stat">
          <span className="dlx-k">Delta sub-account</span>
          <span className={`dlx-v ${sub ? (sub.keys ? "" : "loss") : ""}`}>
            {!s ? "—" : !sub ? "—" : !sub.keys ? "No key yet" : sub.uid?.length ? `user ${sub.uid.join(", ")}` : "Key set"}
          </span>
          <span className="dlx-s">
            {!s ? (err ? `could not be read: ${err}` : "loading…")
              : !sub ? "this server does not say which account the desk trades"
              : !sub.keys ? "its API key goes in this desk's own key file on the server, never in the repository; until then the switch cannot turn ON"
              : sub.error ? `Delta could not be read: ${sub.error}`
              : sub.uid?.length ? `the Delta user id its key reads (last four digits) · read ${ago(sub.at, now)}` : "reading Delta…"}
          </span>
        </div>
        <div className="dlx-stat">
          <span className="dlx-k">Sub-account wallet</span>
          <span className="dlx-v">{sub?.wallet ? usd(sub.wallet.balance) : "—"}</span>
          <span className="dlx-s">{sub?.wallet ? `${usd(sub.wallet.available)} free · ${usd(sub.wallet.blocked)} in use`
            : sub && !sub.keys ? "read once its key is set" : "read every minute"}</span>
        </div>
        <div className="dlx-stat">
          <span className="dlx-k">Held on Delta</span>
          <span className="dlx-v dlx-v-sm">{!pos ? "—" : pos.length ? pos.map((p) => `${signed(p.size)} ${p.symbol ?? ""}`).join(" · ") : "Nothing"}</span>
          <span className="dlx-s">{!pos ? "what the sub-account holds, read every minute"
            : same && !pos.length ? `${whose} ${legs} cancel out: Delta keeps one position a coin, their sum`
            : same ? `${whose} ${legs}, added up (Delta keeps one position a coin) · ${pos.map((p) => `at ${px(p.entry)}`).join(" · ")}, Delta's average entry`
            : pos.length ? `${pos.map((p) => `${p.symbol ?? ""} at ${px(p.entry)}`).join(" · ")} (Delta's average entry)`
              : "no open position on this sub-account"}</span>
        </div>
        <div className="dlx-stat">
          <span className="dlx-k">Open now</span>
          <span className={`dlx-v ${open.length ? tone(openPnl) : ""}`}>{!s ? "—" : open.length ? usd(openPnl, true) : "0"}</span>
          <span className="dlx-s">{`${plural(open.length, "position")} of this desk${shared ? ` · ${others.length} more of the ${mates.join(" and the ")} on this sub-account` : same ? ` (${legs}): on Delta one position a coin, ${netText}` : ""}`}</span>
        </div>
        <div className="dlx-stat">
          <span className="dlx-k">On Delta, unrealized</span>
          <span className={`dlx-v ${split && onAcct.length ? tone(unreal) : ""}`}>{!onAcct.length ? "0" : unreal !== null ? usd(unreal, true) : "—"}</span>
          <span className="dlx-s">{!onAcct.length ? "nothing open on Delta" : split
            ? `${usd(split.realised, true)} already realized · ${usd(-split.fees, true)} fees: the three add up to ${shared ? "both desks' open P&L" : "Open now"}`
            : `shown while the sub-account matches ${shared ? "the two desks'" : "the desk's"} trades`}</span>
        </div>
      </section>

      {caution.length ? (
        <section className="dlx-caution" role="alert" aria-label={`Caution: ${d.label}'s sub-account does not match its trades`}>
          <div className="dlx-caution-h">
            <span aria-hidden="true">⚠</span> {`Caution: ${d.label}'s Delta sub-account does not match its trades`}
          </div>
          {fixMsg ? <div className="dlx-fix-msg" role="status">{fixMsg}</div> : null}
          <ul>
            {caution.map((r) => {
              const unheld = r.unheld ?? 0;
              const unmanaged = r.unmanaged ?? 0;
              const list = canFix ? (r.book ?? []) : [];
              const sure = unheld > 0;
              const bkSide = sideWord(r.trades - r.account);
              const nBook = list.filter((x) => x.bookable).length;
              const o = r.outside;
              const m = canMatch ? r.match ?? null : null;
              const offset = sure && !o && r.history_read === true && !!m;
              const shown = r.account === 0 ? list : list.filter((x) => x.bookable);
              const loose = r.left;
              const mSign = m ? (m.side === "buy" ? 1 : -1) : 0;
              const grows = r.account === 0 || Math.sign(r.account) === mSign;
              return (
                <li key={r.product}>
                  <b>{r.product}</b>: the sub-account holds <b>{signed(r.account)}</b> contracts, {shared ? "the two desks'" : "the desk's"} open trades{" "}
                  <b>{signed(r.trades)}</b>
                  {r.desks.length
                    ? ` (${r.desks.map((x) => `${shared ? `${bookLabel(x.desk)} ` : ""}${signed(x.net)} in ${plural(x.trades, "trade")}`).join(", ")})`
                    : " (no open trade)"}
                  {`, since ${ago(r.since, now)}.`}
                  {!canFix ? (
                    <>
                      {" "}<b>To make them match: {r.fix}.</b> Left as it is, once these trades have
                      closed the sub-account keeps <b>{signed(r.left)} {r.product}</b> that no trade manages.
                    </>
                  ) : null}
                  {canFix && offset && m ? (
                    <div className="dlx-fix" aria-label={`${r.product}: match the sub-account to the trades`}>
                      <div className="dlx-fix-h">
                        {`The sub-account holds ${plural(Math.abs(loose), `${sideWord(Math.sign(loose))} contract`)} that no trade here owns: ${m.side} ${m.size} ${r.product} on Delta to match the trades`}
                      </div>
                      <p className="dlx-fix-p">
                        {`No trade here was closed on Delta: Delta's order history shows no order from outside this app that closed any of them. Delta nets ${r.product} into one position, so those ${Math.abs(loose)} hide inside it (the trades' ${signed(r.trades)} and ${signed(loose)} that no trade owns make the ${signed(r.account)} it holds). `}
                        {`One market ${m.side} of ${m.size} makes it hold ${signed(r.trades)}, exactly what the trades hold. `}
                        {m.reduce_only ? "It is reduce-only: it can only reduce the position. "
                          : grows ? `It is not reduce-only, since it ${r.account === 0 ? "opens" : "adds to"} the ${sideWord(mSign)} on Delta: the ${sideWord(mSign)} these trades already hold. `
                            : `It is not reduce-only, since it closes the ${sideWord(Math.sign(r.account))} on Delta and opens the ${sideWord(mSign)} these trades hold. `}
                        {`No trade, switch or P&L of this desk changes. Left as it is, the gap never closes by itself: once every trade here has closed, the sub-account keeps ${signed(loose)} ${r.product} that no trade manages.`}
                      </p>
                      <button type="button" className="dlx-fix-btn dlx-fix-order" disabled={!!fixBusy} onClick={() => matchOnDelta(r)}>
                        {fixBusy === `match:${r.product}` ? "Sending to Delta…" : matchLabel(m, r.product)}
                      </button>
                      {nBook ? (
                        <details className="dlx-fix-alt">
                          <summary>{`Closed some of these trades on Delta yourself? Book them closed here instead (${plural(nBook, `${sideWord(r.unheld_side)} trade`)})`}</summary>
                          <p className="dlx-fix-p">
                            {"Only for trades you closed on Delta's own site: no order is sent, each one's own stop and target on Delta are cancelled first, and it is booked at the market price then (no order that closed it was found). Booking trades Delta still holds leaves their contracts on Delta with no trade managing them."}
                          </p>
                          {bookTable(r, shown)}
                        </details>
                      ) : null}
                    </div>
                  ) : null}
                  {canFix && list.length && !offset ? (
                    <div className="dlx-fix" aria-label={`${r.product}: trades closed on Delta, still open here`}>
                      <div className="dlx-fix-h">
                        {sure ? `Closed on Delta, still open here: ${plural(unheld, `${sideWord(r.unheld_side)} contract`)} of these trades`
                          : `Closed on Delta? ${plural(nBook, `${bkSide} trade`)} here may no longer be on Delta`}
                      </div>
                      {sure ? (
                        <p className="dlx-fix-p">
                          {o ? `Delta closed them with an order this app did not send: a ${o.side} of ${o.filled} at ${px(o.avg_price)} on ${ist(o.at)}${o.reduce_only ? ", reduce-only" : ""}. `
                            : "No order on Delta that closed them was found; a booking uses the market price then. "}
                          {"Book them closed here: no order is sent, each trade's own stop and target on Delta are cancelled first (left resting, one could open a new position), and its result is booked at that price. "}
                          {`Left as it is, each is closed with a market order when its strategy exits, which opens a position on the sub-account that no trade owns (${signed(r.left)} ${r.product} in all).`}
                        </p>
                      ) : (
                        <p className="dlx-fix-p">
                          {`Delta nets ${r.product} into one position, so the gap between ${signed(r.account)} and ${signed(r.trades)} can be contracts no trade owns (below), or ${bkSide} trades here that were closed on Delta outside this app${o ? `: after they opened, an order this app did not send closed that side (a ${o.side} of ${o.filled} at ${px(o.avg_price)} on ${ist(o.at)}${o.reduce_only ? ", reduce-only" : ""})` : ""}. If that order closed one of these, book it closed here first: no order is sent, its own stop on Delta is cancelled first, and its result is booked at that order's price. Then close what is left on Delta. If it was not closed there, leave it: its strategy still manages it.`}
                        </p>
                      )}
                      {shown.length ? bookTable(r, shown) : null}
                      {r.account === 0 && list.length > 1 ? (
                        <button type="button" className="dlx-fix-btn dlx-fix-all" disabled={!!fixBusy} onClick={() => bookAll(r)}>
                          {fixBusy === `all:${r.product}` ? "Booking…" : `Book all ${list.length} closed here`}
                        </button>
                      ) : null}
                      {sure ? (
                        m ? (
                          <p className="dlx-fix-s">
                            {"To keep them instead, put them back on Delta: "}
                            <button type="button" className="dlx-fix-btn" disabled={!!fixBusy} onClick={() => matchOnDelta(r)}>
                              {fixBusy === `match:${r.product}` ? "Sending to Delta…" : matchLabel(m, r.product)}
                            </button>
                          </p>
                        ) : <p className="dlx-fix-s">{`To keep them instead, put them back on Delta: ${r.fix} (not from this page).`}</p>
                      ) : null}
                    </div>
                  ) : null}
                  {canFix && unmanaged > 0 && r.close && !offset ? (
                    <div className="dlx-fix" aria-label={`${r.product}: contracts open on the sub-account that no trade owns`}>
                      <div className="dlx-fix-h">
                        {`Open on Delta, owned by no trade here: ${unmanaged} ${sideWord(r.unmanaged_side)} ${r.product}`}
                      </div>
                      <p className="dlx-fix-p">
                        {`The sub-account holds ${plural(unmanaged, "contract")} beyond ${theTrades}: closed in this app or placed by hand, but still open on Delta. Close them on Delta: one reduce-only market ${r.close.side} of ${r.close.size}, which can only reduce the position, never open one; no trade, switch or P&L of this desk changes. Left as it is, the sub-account keeps them after every trade here has closed.`}
                        {!sure && nBook ? ` If one of the ${bkSide} trades above was closed on Delta, book it first: this number then drops by its contracts.` : ""}
                      </p>
                      <button type="button" className="dlx-fix-btn dlx-fix-order" disabled={!!fixBusy} onClick={() => closeOnDelta(r)}>
                        {fixBusy === `close:${r.product}` ? "Closing on Delta…" : `Close ${r.close.size} ${r.product} on Delta`}
                      </button>
                    </div>
                  ) : null}
                </li>
              );
            })}
          </ul>
          <div className="dlx-caution-s">
            {canFix
              ? "The desk keeps trading. Nothing here changes Delta until you press a button; each one reads the sub-account again first, and only this sub-account."
              : "The desk keeps trading; this check only reads Delta and never changes anything there."}
            {` Checked ${ago(books?.at, now)}.`}
          </div>
        </section>
      ) : null}

      {fixMsg && !caution.length ? <div className="dlx-fix-msg" role="status">{fixMsg}</div> : null}
      {canFix && fixes.length ? (
        <details className="dlx-fixes" open={!!caution.length || now - (fixes[0]?.at ?? 0) < 3600}>
          <summary>
            Matched with Delta from this tab <span className="dlx-book-n">{fixes.length}</span>
            <span className="dlx-fixes-sub"> last 7 days, newest first</span>
          </summary>
          <div className="dlx-fix-scroll">
            <table className="dlx-fix-t">
              <thead>
                <tr><th className="l">When (IST)</th><th className="l">What</th><th className="l">Strategy</th>
                  <th className="l">Product</th><th className="l">Side</th><th>Contracts</th><th>Price</th><th>P&amp;L</th>
                  <th className="l">How the price was found</th></tr>
              </thead>
              <tbody>
                {fixes.map((f, i) => {
                  const bookedRow = f.kind === "booked";
                  const filledRow = f.kind === "closed_on_delta" || f.kind === "matched_on_delta";
                  return (
                    <tr key={`${f.at}|${f.id ?? f.product}|${i}`}>
                      <td className="l">{ist(f.at)}</td>
                      <td className="l">{FIX_WHAT[f.kind] ?? f.kind}{f.all ? " (all)" : ""}</td>
                      <td className="l">{bookedRow ? <b>{f.acct}</b> : "no trade"}</td>
                      <td className="l">{f.product}</td>
                      <td className="l">{bookedRow ? sideWord(Number(f.side)) : String(f.side ?? "—")}</td>
                      <td>{bookedRow ? f.contracts : filledRow ? f.filled : f.size}</td>
                      <td>{px(bookedRow ? f.exit_price : f.avg_price)}</td>
                      <td className={bookedRow ? tone(f.pnl_usd) : ""}>{bookedRow ? usd(f.pnl_usd, true) : "—"}</td>
                      <td className="l dlx-fix-how">{bookedRow ? f.basis : f.kind === "closed_on_delta" ? "a reduce-only market order on Delta"
                        : f.kind === "matched_on_delta" ? `one market order on Delta for the difference${f.reduce_only ? ", reduce-only" : ""}: the sub-account held ${signed(Number(f.account))}, the trades ${signed(Number(f.trades))}`
                          : f.error}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </details>
      ) : null}

      <EquityCurve title={`Equity · ${d.label}`} series={series} wait={!s}
        why={!s && err ? err : null}
        basis={lv?.strategy_level ? "its strategies' closed real trades on every book of its sub-account that lists them"
          : "its closed real trades on its sub-account"} />

      {/* the page keys this view by its desk, so all of it starts afresh on the other desk's tab */}
      <LiveDelta desk={d.key} intro={intro} cols="delta" fresh />

      <details className="dlx-how">
        <summary>How this desk trades</summary>
        <p>
          {`The way ${d.like} does: each strategy on it runs on the Premium paper desk on Delta's live one-minute candles`
            + (factory.length ? ` (${factory.join(", ")}: on the Gold Desk's Strategy Factory tab, as on the gold desk)` : "")
            + ". When one of them enters, this desk sends the same trade to its Delta sub-account as a real order, a market entry "
            + "of that strategy's lots (1 contract unless you set more), with the strategy's own stop and target placed on "
            + "Delta; when the strategy exits, the real trade is closed. Every signal is taken: there is no daily loss stop."}
        </p>
        <p>
          {"Its own sub-account: the desk reads and trades only the Delta sub-account whose API key is in its own key file on "
            + "the server (never in the repository). Before it switches ON, the server checks that key: it refuses when the "
            + "key is the one of the account the bitcoin and gold desks trade, or reads that same Delta account. The other "
            + `desks never read or trade this sub-account${s?.account_open ? `, except the ${d.gold ? "Telegram Gold Desk" : "Telegram Crypto Desk"} (Delta Live Telegram Trading, 1 Jan 2027), which shares this account and its money with trades, lots and a switch of its own` : ""}, and this desk never reads or trades theirs. Switching ON sets `
            + "the leverage of its products on the sub-account to 10x, as on the other desks."}
        </p>
        <p>
          {"Its own switch (it starts OFF), lots, trades, results, history and account check. A strategy that is also on "
            + "another desk trades on both, each at its own desk's lots, since each account is traded on its own: one trade "
            + "a signal and one lot size a strategy hold within one Delta account."}
        </p>
        {d.gold ? (
          <p>
            {"Gold on Delta: a sub-account in portfolio margin mode cannot trade gold, so keep this one in isolated or cross "
              + "margin."}
          </p>
        ) : null}
      </details>

      <style jsx>{`
        .sdx { display: flex; flex-direction: column; gap: 16px; }
        .dlx-account { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 12px; }
        .dlx-stat { display: flex; flex-direction: column; gap: 4px; padding: 14px 16px; border-radius: 14px; background: var(--panel);
          border: 1px solid var(--panel-border); min-width: 0; }
        .dlx-k { font-size: 10.5px; font-weight: 800; letter-spacing: 0.06em; text-transform: uppercase; color: var(--text-faint); }
        .dlx-v { font-family: var(--font-data); font-size: 24px; font-weight: 700; color: var(--text); font-variant-numeric: tabular-nums;
          overflow-wrap: anywhere; }
        .dlx-v-sm { font-size: 18px; }
        .dlx-v.gain { color: var(--gain); }
        .dlx-v.loss { color: var(--loss); }
        .dlx-s { font-size: 12px; color: var(--text-muted); }
        .dlx-caution { padding: 12px 16px; border-radius: 14px; background: var(--warn-dim); border: 1px solid var(--warn-border);
          color: var(--text); }
        .dlx-caution-h { font-size: 14px; font-weight: 800; color: var(--warn); }
        .dlx-caution ul { margin: 8px 0 0; padding-left: 18px; display: flex; flex-direction: column; gap: 6px; font-size: 13px;
          line-height: 1.55; color: var(--text-secondary); }
        .dlx-caution li b { color: var(--text); }
        .dlx-caution-s { margin-top: 8px; font-size: 12px; color: var(--text-muted); }
        .dlx-fix { margin: 8px 0 2px; padding: 10px 12px; border-radius: 10px; background: var(--panel);
          border: 1px solid var(--warn-border); display: flex; flex-direction: column; gap: 8px; }
        .dlx-fix-h { font-size: 13px; font-weight: 800; color: var(--text); }
        .dlx-fix-p { margin: 0; font-size: 12.5px; line-height: 1.55; color: var(--text-secondary); }
        .dlx-fix-s { margin: 0; font-size: 12px; color: var(--text-muted); }
        .dlx-fix-scroll { overflow-x: auto; }
        .dlx-fix-t { width: 100%; border-collapse: collapse; font-size: 12.5px; font-variant-numeric: tabular-nums; }
        .dlx-fix-t th { font-size: 10.5px; font-weight: 800; letter-spacing: 0.04em; text-transform: uppercase;
          color: var(--text-faint); text-align: right; padding: 6px 8px; border-bottom: 1px solid var(--panel-border); white-space: nowrap; }
        .dlx-fix-t td { text-align: right; padding: 6px 8px; border-bottom: 1px solid var(--panel-border); color: var(--text);
          white-space: nowrap; }
        .dlx-fix-t .l { text-align: left; }
        .dlx-fix-t tr.dim td { color: var(--text-muted); }
        .dlx-fix-t td.gain { color: var(--gain); }
        .dlx-fix-t td.loss { color: var(--loss); }
        .dlx-fix-how { white-space: normal !important; min-width: 220px; color: var(--text-secondary) !important; }
        .dlx-fix-btn { font: inherit; font-size: 12px; font-weight: 800; padding: 5px 12px; border-radius: 8px; cursor: pointer;
          background: var(--panel); color: var(--brand); border: 1px solid var(--brand); white-space: nowrap; }
        .dlx-fix-btn:hover:not(:disabled) { background: var(--brand-dim); }
        .dlx-fix-btn:disabled { opacity: 0.55; cursor: default; }
        .dlx-fix-btn:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
        .dlx-fix-btn.dlx-fix-order { color: var(--loss); border-color: var(--loss); align-self: flex-start; }
        .dlx-fix-btn.dlx-fix-order:hover:not(:disabled) { background: rgba(var(--loss-rgb), 0.08); }
        .dlx-fix-all { align-self: flex-start; }
        .dlx-fix-no { font-size: 11.5px; color: var(--text-faint); }
        .dlx-fix-alt { margin-top: 2px; }
        .dlx-fix-alt > * + * { margin-top: 6px; }
        .dlx-fix-alt summary { cursor: pointer; font-size: 12.5px; font-weight: 700; color: var(--text-secondary); }
        .dlx-fix-msg { margin-top: 8px; padding: 8px 12px; border-radius: 10px; font-size: 13px; background: var(--panel);
          border: 1px solid var(--panel-border); color: var(--text); }
        .dlx-side { font-weight: 700; }
        .dlx-side.long { color: var(--gain); }
        .dlx-side.short { color: var(--loss); }
        .dlx-sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; }
        .dlx-fixes { padding: 12px 16px; border-radius: 14px; background: var(--panel); border: 1px solid var(--panel-border); }
        .dlx-fixes summary { cursor: pointer; font-size: 13px; font-weight: 800; color: var(--text); }
        .dlx-fixes-sub { font-size: 12px; font-weight: 600; color: var(--text-muted); }
        .dlx-fixes .dlx-fix-scroll { margin-top: 10px; }
        .dlx-book-n { font-family: var(--font-data); font-size: 11.5px; font-weight: 700; padding: 1px 7px; border-radius: 999px;
          background: var(--canvas-soft); border: 1px solid var(--panel-border); color: var(--text-muted); }
        .dlx-how { padding: 12px 16px; border-radius: 14px; background: var(--panel); border: 1px solid var(--panel-border); }
        .dlx-how summary { cursor: pointer; font-size: 13px; font-weight: 800; color: var(--text); }
        .dlx-how p { margin: 10px 0 0; font-size: 13px; line-height: 1.6; color: var(--text-secondary); }
        @media (max-width: 640px) {
          .dlx-v { font-size: 20px; }
          .dlx-v-sm { font-size: 16px; }
          .dlx-account { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; } .dlx-stat { padding: 12px; }
        }
      `}</style>
    </div>
  );
}
