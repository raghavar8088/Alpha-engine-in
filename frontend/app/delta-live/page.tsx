"use client";

// Delta Exchange Live Trading (14 Nov 2026; both desks from 16 Nov): REAL money on Delta Exchange India for the
// Premium strategies the owner picked - the bitcoin desk (TH-05, TL-04, TH-01, TD-02, and from 18 Nov eleven more, 15
// on BTCUSD) and the gold desk (RU-02, CP-23, YT-14, DR-01, CP-05, CP-06, TL-04's gold book from 16 Nov, and from
// 18 Nov seventeen more Premium gold books and six Gold Desk H1 templates, 30 on XAUTUSD). Each desk card shows how
// many of its strategies are in a paper trade; the desk view shows each one's own paper trades (18 Nov). Each desk is
// premium_live's: it copies the paper desk's trades of its picks (their signals come from Delta's live candles) into
// real Delta orders, each with its stop and target held on Delta, at one contract a trade (or $1 to $5 of risk picked
// on the page) and a $20 daily loss stop. Each desk has its own ON/OFF switch (one confirmation; no PIN since 15 Nov,
// the owner's choice). The page shows both desks at a glance and one desk in full; the gold desk is also on Premium
// Strategies. Every request that changes a desk is LiveDelta's (unchanged); the overview only reads. From 21 Nov each
// desk card also shows its real-money trading days, total return, avg % a trading day, win rate, PF and drawdown.
// 22 Nov: the owner's third list - the bitcoin desk 24 (seven more bitcoin books and DD-04's and BX-02's ether books on
// ETHUSD, its second product), the gold desk 99 (ten Premium gold books, a seventh H1 template, 38 more Factory ones).
// 24 Nov: the owner's fourth list - the bitcoin desk 32 (NJ-43, TD-03, NJ-28, SC-02, NJ-37 and DD-04's bitcoin book;
// the ether books of DD-03 and BX-01), the gold desk 102 (JR-05, BG-05, JR-01).
// 24 Nov (evening): the gold desk's second tab, "Premium Gold Strategies": a SEPARATE real-money book (premium_live's
// desk premium_gold) of six Gold Desk H1 templates the owner chose, each of their signals a second position beside the
// gold desk's own copy, at the book's own lots; it starts OFF. The overview counts it with the two desks; the gold card
// says how it stands. ?desk=gold&book=premium opens it.
// 27 Nov: the owner's fifth list - the gold desk 254 (152 more of the Gold Desk Factory board's top 209).
// 28 Nov: the owner's sixth list - the gold desk 344 (the other 90 gold books of the Premium paper desk: all 127).
// 29 Nov (evening, the owner's ask): four more gold desk tabs after the two (which are unchanged): "Premium Strategies
// books", "Gold Desk module (Factory + H1)", "Best performers: Gold Desk module" and "Best performers: Premium
// Strategies books" - the same gold desk shown for those strategies only (LiveDelta's scope). ?desk=gold&tab=books,
// module, best-module or best-books opens one.
// 29 Nov (night, the owner's order): every strategies table here runs Rank, Strategy, Trading, Lots, Capital invested,
// Returns, Return % on capital, the real results, then the rank's figures and the paper side (LiveDelta cols="delta").
// 29 Nov (night, the owner: "the same kind of structuring in the btc desk"): four more bitcoin desk tabs after its two
// (unchanged): "Bitcoin strategies (BTCUSD)", "Ether strategies (ETHUSD)", "Best performers: Bitcoin" and "Best
// performers: Ether" - its strategies all come from Premium Strategies, so its views split them by coin. ?tab=btc, eth,
// best-btc or best-eth opens one.
// 5 Dec 2026 (the owner's ask): the bitcoin desk's third tab, "Premium Strategies Set 01" - a SEPARATE real-money
// book (premium_live's desk premium_set01) of the four new strategies among the twelve Premium Crypto rows the owner
// sent (TD-11 and CP-14 on bitcoin, the ether books of SA-02 and DD-01; the other eight were bitcoin desk picks, so
// they were skipped). It starts OFF. ?book=set01 (or ?desk=premium_set01) opens it; the tab shows once the server has
// the book (before that its route answers 404 and the page looks as it did).
// 5 Dec 2026 (night, the owner's ask): the gold desk's third tab, its own "Premium Strategies Set 01" - a SEPARATE
// real-money book (premium_live's desk premium_gold_set01) of twenty Premium gold books the owner picked, nineteen
// of them the gold desk's too; its page shows their real trades on the gold desk as their history. It starts OFF.
// ?desk=gold&book=set01 (or ?desk=premium_gold_set01) opens it; it shows once the server has the book.
// 8 Dec 2026 (the owner's ask): two more views, "Premium Crypto Desk" and "Premium Gold Desk" - real money, each on a
// Delta sub-account of its own (SubDesk.tsx). Nothing above counts them: their accounts are not the one the six books
// share. ?view=premium-crypto or premium-gold opens one; each tab shows once the server has its desk.
// 10 Dec 2026 (the owner's asks): every strategies table of the Main Desk sets the desks a strategy trades on from its
// row (DeltaAddPick, a checkbox a desk: gold on the Main Gold Desk, the Premium Gold Desk or both; crypto on the Main BTC
// Desk, the Premium Crypto Desk or both), and each desk has a "Total strategies" tab (TotalStrategies.tsx): every
// strategy of its market on every desk that trades it, with
// the live trades, read only. ?tab=total (with ?desk=gold for gold) opens it.
import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import PageHeader from "../../components/PageHeader";
import { apiFetch } from "../../lib/api";
import LiveDelta, { MODE, ago, usd, tone, spct, px, ist, signedN, sideWord, bookConfirmText, bookedText, SCOPES, SCOPE_KEYS,
  DESK_SCOPES, BEST_MIN_TRADES, BEST_TOP, scopePicks, type LiveStatus, type ScopeKey, type AccountBooks, type BooksRow,
  type BookTrade, type BookFix, type AlsoOn } from "../premium-strategies/LiveDelta";
import { DayBlock, DayCalendar } from "../premium-strategies/dailyStrip";
import { dollars } from "../premium-strategies/format";
import { deltaSplit } from "./deltaSplit";
// 5 Dec 2026 (the owner's ask): the page's second view, the read-only P&L & Activity Tracker (?view=tracker)
import PnlTracker from "./PnlTracker";
// 7 Dec 2026 (the owner's ask): the third view, Conversion (?view=conversion) - BTC, ETH and gold in coins, lots, $ and Rs
import Conversion from "./Conversion";
// 6 Dec 2026 (the owner's screenshot): the equity curves - all desks, the shown desk or set, a desk's views
import EquityCurve, { addDays, type EqDay, type EqSeries, type EqStats } from "./EquityCurve";
import { useDeskDayRows } from "../premium-strategies/deltaDays";
import SubDesk, { SUB_DESKS, isSubView, useSubDesks, type SubView, type SubKey } from "./SubDesk";
import TotalStrategies, { totalUnique, type TotalDesk } from "./TotalStrategies";
import type { PageDeskKey } from "../../components/DeltaAddPick";

type DeskKey = "crypto" | "gold";
type BookKey = DeskKey | "premium_gold" | "premium_btc" | "premium_set01" | "premium_gold_set01";
type GoldTab = "all" | "premium" | "set01" | ScopeKey | "total";
const isScope = (t: string | null): t is ScopeKey => !!t && (SCOPE_KEYS as string[]).includes(t);
// the four views' own lines at the top of their tab (29 Nov, evening)
const SCOPE_INTRO: Record<ScopeKey, string> = {
  books: "The gold desk's Premium Strategies books: the gold books of the Premium paper desk (the Premium Strategies module), picked from 13 Nov on, and every one of them since 28 Nov. They trade on the gold desk, with its switch, its Delta account and each one's own lots; this tab shows only them, with their own open positions, paper trades and decisions.",
  module: "The gold desk's Gold Desk module strategies: the Gold Desk Strategy Factory board's picks (from 19 Nov, its whole top 209 since 27 Nov) and the templates of the Gold Desk's H1 test (from 18 Nov). They trade on the gold desk, with its switch, its Delta account and each one's own lots; this tab shows only them, with their own open positions, paper trades and decisions.",
  "best-module": `The Gold Desk module's best performers on real money so far: in profit after Delta's fees, with ${BEST_MIN_TRADES} or more closed trades, the ${BEST_TOP} with the most profit first. They trade on the gold desk like every other strategy there; this tab shows only them.`,
  "best-books": `The Premium Strategies books' best performers on real money so far: in profit after Delta's fees, with ${BEST_MIN_TRADES} or more closed trades, the ${BEST_TOP} with the most profit first. They trade on the gold desk like every other strategy there; this tab shows only them.`,
  // the bitcoin desk's four views (29 Nov, night)
  btc: "The bitcoin desk's strategies that trade bitcoin, on Delta's BTCUSD. Every strategy on the bitcoin desk is a Premium Strategies book, so its tabs split them by coin. They trade on the bitcoin desk, with its switch, its Delta account and each one's own lots; this tab shows only them, with their own open positions, paper trades and decisions.",
  eth: "The bitcoin desk's strategies that trade ether, on Delta's ETHUSD (the ether books of DD-04, BX-02, DD-03 and BX-01 when this tab was made). Every strategy on the bitcoin desk is a Premium Strategies book, so its tabs split them by coin. They trade on the bitcoin desk, with its switch, its Delta account and each one's own lots; this tab shows only them, with their own open positions, paper trades and decisions.",
  "best-btc": `The best performers on bitcoin (BTCUSD) on real money so far: in profit after Delta's fees, with ${BEST_MIN_TRADES} or more closed trades, the ${BEST_TOP} with the most profit first. They trade on the bitcoin desk like every other strategy there; this tab shows only them.`,
  "best-eth": `The best performers on ether (ETHUSD) on real money so far: in profit after Delta's fees, with ${BEST_MIN_TRADES} or more closed trades, the ${BEST_TOP} with the most profit first. They trade on the bitcoin desk like every other strategy there; this tab shows only them.`,
};
const DESKS: { key: DeskKey; label: string; product: string; path: string; intro: string }[] = [
  { key: "crypto", label: "Bitcoin desk", product: "BTCUSD · ETHUSD", path: "/api/premium-paper/live/desk/crypto",
    intro: "TH-05, TL-04 and TH-01 were picked on 14 Nov, TD-02 on 15 Nov, eleven more on 18 Nov from the Premium leaderboard (TH-06, DT-02, RU-06, NJ-47, RU-03, TH-04, DT-01, TH-07, NJ-27, PT-04, SB-04), and nine on 22 Nov from its Crypto tab: seven on bitcoin (DT-05, TL-03, RU-04, KA-01, DD-01, TD-04, TC-04) and the ether books of DD-04 and BX-02, which trade Delta's ETHUSD, and eight on 24 Nov from the same tab: six on bitcoin (NJ-43, TD-03, NJ-28, SC-02, NJ-37 and DD-04's bitcoin book) and the ether books of DD-03 and BX-01; each after 0 to 27 paper trades. Every signal of the 32 is copied to Delta at one contract, however late it is seen and however far the price has moved." },
  { key: "gold", label: "Gold desk", product: "XAUTUSD", path: "/api/premium-paper/live",
    intro: "RU-02, CP-23, YT-14, DR-01 and CP-05 were picked on 13 Nov, CP-06 on 15 Nov, TL-04's gold book on 16 Nov, and on 18 Nov seventeen more gold books from the Premium leaderboard and six templates of the Gold Desk's H1 test (EMA Ribbon, Round Number, Donchian fast and slow, Pivot R1/S1, Keltner), each after 0 to 20 paper trades, and on 19 Nov the Gold Desk Strategy Factory board's top 20 (SF0181, SF0020, SF0245 and on). On 22 Nov ten more gold books from the Premium Gold tab (CP-21, YT-18, TF-01, CP-01, FL-02, MH-01, DT-02, BG-08, RU-06, JR-03), the H1 test's Prior Session High/Low Break and 38 more of the Factory board's top 56 joined, on 24 Nov three more Premium gold books (JR-05, BG-05, JR-01), on 27 Nov 152 more of the Factory board's top 209 (every one of its top 209 not already here), and on 28 Nov the other 90 gold books of the Premium paper desk, so all 127 of its gold books are here, the never-backtested and the not-yet-traded ones too. Every gold signal comes from Delta's own XAUTUSD data. Every open paper trade of the 344 is copied to Delta at one contract, however late it is seen and however far the price has moved." },
];
// the gold desk's second tab (24 Nov 2026, evening): the six Gold Desk H1 templates the owner chose, traded as a
// SEPARATE real-money book beside the gold desk's own copies of them
const PG = { key: "premium_gold" as const, label: "Premium Gold Strategies", product: "XAUTUSD",
  path: "/api/premium-paper/live/desk/premium_gold",
  intro: "The six Gold Desk H1 templates you picked on 24 Nov: EMA Ribbon Compression, Pivot R1/S1 Break, Donchian Breakout (fast), Round Number Break, Donchian Breakout (slow) and Keltner Breakout, all on 4-hour XAUTUSD bars from Delta's own data. This is a separate real-money book: the gold desk trades these six too, at its own lots, and each of their signals opens a second position here, at the lots set on this tab, beside the gold desk's copy. Their records were frozen at 24 Nov 20:30 IST (7 to 23 closed trades each, t-stats 0.5 to 1.0): none is proven to make money. The book starts OFF, and its own Live trading switch turns it on." };
const PB = { key: "premium_btc" as const, label: "Premium 7 Strategies", product: "BTCUSD",
  path: "/api/premium-paper/live/desk/premium_btc",
  intro: "DT-05, TH-05, TL-03, DT-02, TH-01, PV-04 and TD-02 in a separate BTC book. It has its own lots, switches, notes, trades and results. It starts OFF. When both books are enabled, a shared signal can open a separate copy in each book, using the same Delta wallet." };
// the bitcoin desk's third tab (5 Dec 2026): the four of the owner's twelve Premium Crypto picks that were not already
// here, as a SEPARATE real-money book (premium_live's desk premium_set01); the other eight are bitcoin desk picks
const PS1 = { key: "premium_set01" as const, label: "Premium Strategies Set 01", product: "BTCUSD · ETHUSD",
  path: "/api/premium-paper/live/desk/premium_set01",
  intro: "The four strategies you picked on 5 Dec from the Premium Strategies Crypto tab that were not already here: TD-11 (the first pullback to the previous session's point of control) and CP-14 (order-flow absorption) on bitcoin, and the ether books of SA-02 (KAMA trend) and DD-01 (over-extended RSI) on Delta's ETHUSD. The other eight you sent (DT-05, RU-06, TH-05, SC-02, TH-06, DT-02, SB-04 and DT-01) were already on the bitcoin desk, so they trade there, at its switches and lots. This is a separate real-money book with its own switch, lots, notes, trades and results; their records were frozen at 5 Dec 17:30 IST (5 to 35 closed paper trades each, t-stats 0.2 to 1.4, never backtested): none is proven to make money. It starts OFF, and its own Live trading switch turns it on." };
// the gold desk's third tab (5 Dec 2026, night): twenty Premium gold books the owner picked, as a SEPARATE real-money
// book (premium_live's desk premium_gold_set01); nineteen are the gold desk's too, their real trades there its history
const PGS1 = { key: "premium_gold_set01" as const, label: "Premium Strategies Set 01", product: "XAUTUSD",
  path: "/api/premium-paper/live/desk/premium_gold_set01",
  intro: "Twenty gold strategies you picked on 5 Dec from the Premium Strategies board, as a group of their own: YT-18, "
    + "TNU-02, TC-11, RU-02, FL-02, FZ-02, CP-22, RU-03, TL-04, CP-27, DT-03, RU-06, DT-01, CP-24, RU-04, MH-01, TS-04, "
    + "TF-01, DT-02 and TP-02. Nineteen of them also trade on the gold desk, at its switches and lots; their real trades "
    + "there are shown here as their history. TNU-02 is on no other book. A separate real-money book with its own "
    + "lots, switches, trades and results. It starts OFF. With both books on, a shared signal opens a separate copy "
    + "in each book, at each book's lots." };
const BOOKS: { key: BookKey; label: string; product: string; path: string; intro: string }[] = [...DESKS, PG, PB, PS1, PGS1];
// 6 Dec 2026 (the owner: "all set addition should happen at the strategy level; a strategy in several sets that made $1
// adds $1 once when every set is added up"): a desk's card shows its figures at the strategy level - its strategies' real
// trades on every book that lists them (the server's strategy_level) - while the all-desks boxes add up each book's OWN
// figures: each real trade belongs to one book, so it counts once there. An older server: its own figures, as before.
const levelOf = (s: LiveStatus | null): LiveStatus | null => {
  const L = s?.strategy_level;
  return s && L ? { ...s, today: { ...s.today, live: L.today }, totals: { ...s.totals, live: { ...s.totals.live, ...L.totals } },
    results: L.results, open: [...s.open, ...L.open] } : s;
};
const openN = (s: LiveStatus) => s.open.length + (s.strategy_level?.open.length ?? 0);
const POLL_MS = 15000;
// 5 Dec 2026 (the owner): Delta's own figure, in its own box beside "Open now" (see deltaSplit.ts)
const SPLIT_TIP = "Delta adds up each coin's trades into one position. When one strategy buys while others are short (or "
  + "the other way round), Delta books that part as realized at once - that money has already moved in the wallet - and "
  + "shows only the rest as unrealized. The app keeps each strategy's trade open at its own price until it exits. Open "
  + "now = Delta's unrealized + what Delta already realized from these same trades - their entry fees.";
// 1 Dec 2026, the owner: "if anything is not matching with this module's trades, show it there at the top, like a
// caution". Every desk's status carries `books` (premium_live.books_report, read at most every 20 s): per product, what
// the Delta account holds against the sum of every desk's open real trades, whatever the desks' modes. A gap shows once
// it has lasted 30 s and no order is in flight on that product; the desks keep trading either way (the owner's choice).
// 3 Dec 2026, the owner: "if the positions are closed [on Delta] give one list of the closed trades in this module, allow
// to close in this application also; and if the trades are closed in this application but still open on Delta, give an
// option to close them on Delta in this module". Each caution now lists the trades Delta no longer holds, each with "Book
// closed here" (no order: its own stop and target on Delta cancelled, its result booked at the order that closed it, which
// the server finds in Delta's order history), "Book all closed here" when Delta holds none of the product, and "Close N on
// Delta" for contracts Delta holds that no trade owns (one reduce-only market order). The server reads the account again
// before each and refuses when it no longer applies; everything matched here is listed below the caution.
// 4 Dec 2026, the owner: "trades in the application and delta exchange are not matching, fix this". XAUTUSD read -26
// against the trades' -48: the same 22 contracts Delta has held beyond the trades since 1 Dec, now behind a short net,
// which the nets alone called "22 short contracts closed on Delta" (no order on Delta showed it). When Delta's order
// history shows no order from outside this app that closed them, the caution now says so and offers the order that
// matches the account to the trades ("Sell 22 XAUTUSD on Delta": one market order for the difference, reduce-only when
// it only reduces); booking stays behind a fold, for trades closed on Delta by hand. Lists show only bookable trades
// (every trade only when Delta holds none, for Book all).
const signed = (n: number) => signedN(n);
const plural = (n: number, w: string) => `${n} ${w}${n === 1 ? "" : "s"}`;
const FIX_WHAT: Record<BookFix["kind"], string> = { booked: "Booked closed here, no order", closed_on_delta: "Closed on Delta",
  close_failed: "Close on Delta failed", matched_on_delta: "Matched on Delta: the difference",
  match_failed: "Match on Delta failed" };
type MatchOrder = NonNullable<BooksRow["match"]>;
const matchLabel = (m: MatchOrder, product: string) => `${m.side === "sell" ? "Sell" : "Buy"} ${m.size} ${product} on Delta`;

function useDesks() {
  const [st, setSt] = useState<Record<BookKey, LiveStatus | null>>({ crypto: null, gold: null, premium_gold: null, premium_btc: null,
    premium_set01: null, premium_gold_set01: null });
  const [err, setErr] = useState<Record<BookKey, string | null>>({ crypto: null, gold: null, premium_gold: null, premium_btc: null,
    premium_set01: null, premium_gold_set01: null });
  const [now, setNow] = useState(() => Date.now() / 1000);
  const load = useCallback(async () => {
    await Promise.all(BOOKS.map(async (d) => {
      try {
        const s = (await apiFetch(d.path)) as LiveStatus;
        setSt((x) => ({ ...x, [d.key]: s }));
        setErr((x) => ({ ...x, [d.key]: null }));
      } catch (e) {
        setErr((x) => ({ ...x, [d.key]: e instanceof Error ? e.message : "could not be read" }));
      }
    }));
    setNow(Date.now() / 1000);
  }, []);
  useEffect(() => {
    load();
    const t = setInterval(load, POLL_MS);
    return () => clearInterval(t);
  }, [load]);
  return { st, err, now, load };
}

export default function DeltaLiveTradingPage() {
  const { st, err, now, load } = useDesks();
  // matching the account from the caution (3 Dec 2026): the action being sent, and its result
  const [fixBusy, setFixBusy] = useState<string | null>(null);
  const [fixMsg, setFixMsg] = useState<string | null>(null);
  const [desk, setDesk] = useState<DeskKey>("crypto");
  const [tab, setTab] = useState<GoldTab>("all");    // the gold desk's tab: its own strategies, or Premium Gold (24 Nov)
  // 5 Dec 2026: the page's two views - the desks (as before) or the read-only P&L & Activity Tracker (?view=tracker)
  const [pageView, setPageView] = useState<"desks" | "tracker" | "conversion" | SubView>("desks");
  useEffect(() => {                                   // ?desk=gold opens the gold desk (a link can name one)
    try {
      const sp = new URLSearchParams(window.location.search);
      const q = sp.get("desk");
      if (q === "gold" || q === "crypto") setDesk(q);
      // ?desk=gold&book=premium, or ?desk=premium_gold, opens the gold desk's Premium Gold Strategies tab
      if (q === "premium_gold" || (q === "gold" && sp.get("book") === "premium")) { setDesk("gold"); setTab("premium"); }
      if (q === "premium_btc" || ((q === "crypto" || !q) && sp.get("book") === "premium")) { setDesk("crypto"); setTab("premium"); }
      // ?book=set01, or ?desk=premium_set01, opens the bitcoin desk's third tab, Premium Strategies Set 01 (5 Dec)
      if (q === "premium_set01" || ((q === "crypto" || !q) && sp.get("book") === "set01")) { setDesk("crypto"); setTab("set01"); }
      // ?desk=gold&book=set01, or ?desk=premium_gold_set01, opens the gold desk's third tab, its own Set 01 (5 Dec, night)
      if (q === "premium_gold_set01" || (q === "gold" && sp.get("book") === "set01")) { setDesk("gold"); setTab("set01"); }
      // ?desk=gold&tab=books (module, best-module, best-books) opens one of the gold desk's four views (29 Nov), and
      // ?tab=btc (eth, best-btc, best-eth) one of the bitcoin desk's (29 Nov, night)
      const v = sp.get("tab");
      if (isScope(v) && (SCOPES[v].desk === "gold" ? q === "gold" : q === "crypto" || !q)) { setDesk(SCOPES[v].desk); setTab(v); }
      // ?tab=total opens the bitcoin desk's Total strategies tab, ?desk=gold&tab=total the gold desk's (10 Dec 2026)
      if (v === "total" && (q === "gold" || q === "crypto" || !q)) { setDesk(q === "gold" ? "gold" : "crypto"); setTab("total"); }
      if (sp.get("view") === "tracker") setPageView("tracker");
      if (sp.get("view") === "conversion") setPageView("conversion");
      const sv = sp.get("view");
      if (isSubView(sv)) setPageView(sv);                  // a sub-account desk's view (8 Dec 2026)
    } catch { /* no URL */ }
  }, []);
  const toUrl = (k: DeskKey, t: GoldTab) => {
    try {
      const u = new URL(window.location.href);
      if (k === "crypto") u.searchParams.delete("desk"); else u.searchParams.set("desk", k);
      if (t === "premium" || t === "set01") u.searchParams.set("book", t); else u.searchParams.delete("book");
      if ((isScope(t) && SCOPES[t].desk === k) || t === "total") u.searchParams.set("tab", t); else u.searchParams.delete("tab");
      window.history.replaceState(null, "", u.toString());
    } catch { /* no URL */ }
  };
  const choose = (k: DeskKey) => { setDesk(k); setTab("all"); toUrl(k, "all"); };
  const chooseView = (v: "desks" | "tracker" | "conversion" | SubView) => {
    setPageView(v);
    try {
      const u = new URL(window.location.href);
      if (v === "desks") u.searchParams.delete("view"); else u.searchParams.set("view", v);
      if (v !== "tracker") u.searchParams.delete("tt");
      window.history.replaceState(null, "", u.toString());
    } catch { /* no URL */ }
  };
  const chooseTab = (t: GoldTab) => { setTab(t); toUrl(desk, t); };
  // 5 Dec 2026: Premium Strategies Set 01 shows once the server has the book (before that its route answers 404)
  const ps1Missing = err.premium_set01 === "Not Found";
  const pgs1Missing = err.premium_gold_set01 === "Not Found";       // the gold desk's own Set 01 (5 Dec, night)
  useEffect(() => {
    if (tab === "set01" && ((desk === "crypto" && ps1Missing) || (desk === "gold" && pgs1Missing))) setTab("all");
  }, [ps1Missing, pgs1Missing, tab, desk]);
  // 8 Dec 2026: the two desks on Delta sub-accounts of their own, read apart from BOOKS (SubDesk.tsx); a tab shows once
  // the server has its desk (no flash of a tab an older server would then take away), its view only then
  const subDef = SUB_DESKS.find((x) => x.view === pageView) ?? null;
  // 10 Dec 2026: the Total strategies tab lists its market's sub-account desk too: read it as often as the six books
  const totalSub: SubKey | null = pageView === "desks" && tab === "total"
    ? (desk === "gold" ? "premium_gold_desk" : "premium_crypto_desk") : null;
  const subs = useSubDesks(subDef?.key ?? totalSub);
  // 10 Dec 2026: a strategy's desks changed from a row here (DeltaAddPick): the six books and both sub-account desks
  // read again, so the tables, their labels and the Total strategies tab show it at once
  const subLoad = subs.load;
  useEffect(() => {
    const f = () => { void load(); for (const x of SUB_DESKS) void subLoad(x.key); };
    window.addEventListener("delta-picks-changed", f);
    return () => window.removeEventListener("delta-picks-changed", f);
  }, [subLoad, load]);
  const subHas = (k: (typeof SUB_DESKS)[number]["key"]) => !!subs.st[k] || (!!subs.err[k] && subs.err[k] !== "Not Found");
  const subMissing = !!subDef && subs.err[subDef.key] === "Not Found";
  useEffect(() => {
    if (subMissing) setPageView("desks");
  }, [subMissing]);
  // 9 Dec 2026 (the owner): a Main Desk strategy that is also on the Premium Crypto or Premium Gold Desk is labelled
  // under its name in the strategies tables - matched by account and market (acct|mkt), from the two desks' own
  // statuses, which this page reads every minute
  const alsoOn = useMemo(() => {
    const m: Record<string, AlsoOn[]> = {};
    for (const x of SUB_DESKS) {
      const ss = subs.st[x.key];
      if (!ss) continue;
      for (const p of ss.picks) {
        const k = `${p.acct}|${p.mkt}`;
        (m[k] = m[k] ?? []).push({ label: x.label, view: x.view, mode: ss.mode, on: p.cfg?.on !== false,
          lots: p.cfg?.contracts ?? null });
      }
    }
    return m;
  }, [subs.st]);
  // 10 Dec 2026 (the owner): every strategies table of the Main Desk sets the desks of its market a strategy trades on -
  // the Main Desk's own and the sub-account one, either or both
  const addTo: PageDeskKey[] = desk === "gold" ? ["gold", "premium_gold_desk"] : ["crypto", "premium_crypto_desk"];
  // ... and the Total strategies tab's desks: every desk that trades the shown desk's market, the sub-account one last
  const tDesk = (k: BookKey): TotalDesk => ({ key: k, label: BOOKS.find((b) => b.key === k)?.label ?? k, s: st[k],
    err: err[k], sub: false });
  const tSub = (k: SubKey): TotalDesk => ({ key: k, label: SUB_DESKS.find((x) => x.key === k)?.label ?? k, s: subs.st[k],
    err: subs.err[k], sub: true });
  const totalDesks: TotalDesk[] = desk === "gold"
    ? [tDesk("gold"), tDesk("premium_gold"), tDesk("premium_gold_set01"), tSub("premium_gold_desk")]
    : [tDesk("crypto"), tDesk("premium_btc"), tDesk("premium_set01"), tSub("premium_crypto_desk")];
  const totalN = totalUnique(totalDesks);
  // a desk's name there opens its own tab (a sub-account desk: its view)
  const openDesk = (k: string) => {
    const x = SUB_DESKS.find((y) => y.key === k);
    if (x) { chooseView(x.view); return; }
    chooseTab(k === "premium_gold" || k === "premium_btc" ? "premium"
      : k === "premium_set01" || k === "premium_gold_set01" ? "set01" : "all");
  };

  // every real-money book on the account: the two desks and, from 24 Nov, the Premium Gold book (once the server has it)
  const both = BOOKS.map((d) => st[d.key]).filter((x): x is LiveStatus => !!x);
  const wallet = both.filter((s) => s.wallet).sort((a, b) => (b.wallet_at ?? 0) - (a.wallet_at ?? 0))[0];
  // each book's OWN figures added up (6 Dec 2026): a strategy in several sets counts once here
  const today = both.reduce((a, s) => a + s.today.live, 0);
  const allPnl = both.reduce((a, s) => a + s.totals.live.pnl_usd, 0);
  const closed = both.reduce((a, s) => a + s.totals.live.trades, 0);
  const wins = both.reduce((a, s) => a + s.totals.live.wins, 0);
  const open = both.reduce((a, s) => a + s.open.length, 0);
  const openPnl = both.reduce((a, s) => a + s.open.reduce((b, t) => b + (t.unrealised_usd ?? 0), 0), 0);
  const view: BookKey = tab === "set01" ? (desk === "gold" ? "premium_gold_set01" : "premium_set01")
    : tab === "premium" ? (desk === "gold" ? "premium_gold" : "premium_btc") : desk;
  const cur = BOOKS.find((d) => d.key === view)!;
  // one of a desk's four views (the gold desk's 29 Nov, the bitcoin desk's 29 Nov night)
  const scope: ScopeKey | null = isScope(tab) && SCOPES[tab].desk === desk ? tab : null;
  const pg = st.premium_gold;
  const pgState = pg ? (pg.mode === "live" ? "LIVE" : pg.mode === "shadow" ? "SHADOW" : "OFF") : null;
  const pgWhy = err.premium_gold === "Not Found" ? "not on the server yet" : err.premium_gold ? "could not be read" : "loading…";
  // the account against every desk's trades: the newest report any desk's status carried (they share one read)
  const books = BOOKS.map((d) => (st[d.key] as (LiveStatus & { books?: AccountBooks | null }) | null)?.books)
    .filter((b): b is AccountBooks => !!b && Array.isArray(b.rows)).sort((a, b) => b.at - a.at)[0];
  const caution = (books?.rows ?? []).filter((r) => r.show);
  const canFix = !!books?.actions;                     // a server that books and closes from here (3 Dec 2026)
  const canMatch = canFix && !!books?.match;           // ... and matches the account with one order (4 Dec 2026)
  const fixes = books?.fixes ?? [];
  // 5 Dec 2026 (the owner): Delta's own figure under "Open now", split the way Delta books it (deltaSplit.ts); it adds
  // up every desk's open trades against the account, so only with every desk read and a fresh account read
  const allRead = BOOKS.every((d) => !!st[d.key] || (d.key === "premium_set01" && ps1Missing)
    || (d.key === "premium_gold_set01" && pgs1Missing));
  const cvOf = (p: string) => both.map((s) => Number((s.products?.[p] as { contract_value?: number } | undefined)?.contract_value))
    .find((v) => v > 0);
  const split = allRead && books && !books.why ? deltaSplit(both.flatMap((s) => s.open), books.account, cvOf) : null;
  const deskLabel = (k?: string) => BOOKS.find((b) => b.key === k)?.label ?? k ?? "—";
  // 6 Dec 2026 (the owner's screenshot of the Live Trading page's Equity chart, then the owner's design): the equity
  // panels (EquityCurve.tsx). All desks: each book's OWN days added up, so each real trade counts once, as the boxes
  // above; its picker offers each book. The shown desk or set: its days at the strategy level, as its boxes count
  // (levelOf); its picker offers each of its strategies. One of a desk's views: its strategies' own days added up. Each
  // strategy's days come from the desk's /days, the read the strategies table below makes with the same stamp (one read).
  type EqPick = LiveStatus["picks"][number];
  const keyOf = (p: { acct: string; mkt: string }) => `${p.acct}|${p.mkt}`;
  const openSum = (xs: LiveStatus["open"]) => xs.reduce((a, t) => a + (t.unrealised_usd ?? 0), 0);
  const daysOf = (s: LiveStatus | null): EqDay[] => (s?.results?.by_day ?? []).map((d) => (
    { date: d.day, pnl: d.pnl_usd, trades: d.trades, wins: d.wins }));
  const statsOf = (r: EqPick["results"] | LiveStatus["results"]): EqStats | null => (r
    ? { net: r.net_usd, trades: r.trades, wins: r.wins, maxDd: r.max_dd_usd, returnPct: r.return_pct, basisUsd: r.peak_margin_usd || null }
    : null);
  const bookName = (k: BookKey) => (k === "premium_set01" ? `Bitcoin desk · ${PS1.label}`
    : k === "premium_gold_set01" ? `Gold desk · ${PGS1.label}` : BOOKS.find((b) => b.key === k)?.label ?? k);
  // "From the start" (the owner, 6 Dec 2026): the earliest first real trade (the server's first_at, epoch seconds)
  const firstOf = (xs: (number | null | undefined)[]) => {
    const ok = xs.filter((x): x is number => typeof x === "number" && x > 0);
    return ok.length ? Math.min(...ok) : null;
  };
  const allSeries: EqSeries[] = [
    { key: "all", label: "All desks", days: addDays(...both.map(daysOf)), openUsd: openPnl, openN: open,
      stats: { net: allPnl, trades: closed, wins }, startedAt: firstOf(both.map((s) => s.results?.first_at)) },
    ...BOOKS.filter((b) => !!st[b.key]).map((b) => {
      const s = st[b.key]!;
      return { key: b.key, label: bookName(b.key), days: daysOf(s), stats: statsOf(s.results), openUsd: openSum(s.open),
        openN: s.open.length, startedAt: s.results?.first_at ?? null };
    }),
  ];
  const eqView = levelOf(st[view]);
  const eqDesk = levelOf(st[desk]);
  const eqPicks: EqPick[] = scope ? (st[desk] ? scopePicks(st[desk]!.picks, scope) : []) : st[view]?.picks ?? [];
  const eqRows = useDeskDayRows(scope ? desk : view, String(eqPicks.reduce((a, p) => a + (p.results?.trades ?? 0), 0)));
  const eqKeys = new Set(eqPicks.map(keyOf));
  const eqOpen = scope ? (eqDesk?.open ?? []).filter((t) => eqKeys.has(keyOf(t))) : eqView?.open ?? [];
  const eqStrats: EqSeries[] = !eqRows.rows ? [] : eqPicks
    .filter((p) => (p.results?.trades ?? 0) > 0 || eqOpen.some((t) => keyOf(t) === keyOf(p)))
    .map((p) => {
      const k = keyOf(p);
      const o = eqOpen.filter((t) => keyOf(t) === k);
      return { key: k, label: `${p.acct} · ${p.product}`, days: eqRows.rows?.[k] ?? [], stats: statsOf(p.results),
        openUsd: openSum(o), openN: o.length, startedAt: p.results?.first_at ?? null };
    })
    .sort((a, b) => a.label.localeCompare(b.label));
  const viewSeries: EqSeries[] = [
    scope
      ? { key: "all", label: "All Strategies", days: addDays(...eqPicks.map((p) => eqRows.rows?.[keyOf(p)])),
        openUsd: openSum(eqOpen), openN: eqOpen.length, startedAt: firstOf(eqPicks.map((p) => p.results?.first_at)) }
      : { key: "all", label: "All Strategies", days: daysOf(eqView), stats: statsOf(eqView?.results),
        openUsd: openSum(eqOpen), openN: eqOpen.length, startedAt: eqView?.results?.first_at ?? null },
    ...eqStrats,
  ];
  const eqTitle = scope ? `Equity · ${deskLabel(desk)} · ${SCOPES[scope].label}`
    : view === desk ? `Equity · ${cur.label}` : `Equity · ${deskLabel(desk)} · ${cur.label}`;
  const eqWhy = scope
    ? eqRows.state === "missing" ? "this server has no daily records yet" : eqRows.state === "error" && !eqRows.rows ? "the server did not answer" : null
    : !eqView && err[view] ? err[view] : null;
  // the PIN only when a server requires one (none since the owner's choice of 15 Nov); null = the owner cancelled
  const pinFor = (what: string): string | null => {
    if (!BOOKS.some((d) => st[d.key]?.pin_required === true)) return "";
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
      await load();
    }
  };
  const bookOne = (r: BooksRow, x: BookTrade) => {
    if (fixBusy || !window.confirm(bookConfirmText(x, r, deskLabel(x.desk)))) return;
    const pin = pinFor(`book ${x.acct} closed`);
    if (pin === null) return;
    send(x.id, `/api/premium-paper/live/desk/${x.desk}/book-closed`, { id: x.id, confirm: "REAL MONEY", pin },
      (res) => bookedText(res as Parameters<typeof bookedText>[0]), `${x.acct} ${r.product}`);
  };
  const bookAll = (r: BooksRow) => {
    const n = r.book?.length ?? 0;
    const o = r.outside;
    if (fixBusy || !window.confirm(`Delta holds no ${r.product}. Book all ${n} open ${r.product} trades of this module `
      + `(${(r.book ?? []).map((x) => `${x.acct} ${sideWord(x.side)} ${x.contracts}, ${deskLabel(x.desk)}`).join("; ")}) closed `
      + `here, with NO order sent? Each one's own stop and target on Delta are cancelled first, and all are booked at one `
      + `price: ${o ? `${px(o.avg_price)}, the ${o.side} of ${o.filled} on Delta at ${ist(o.at)} that this app did not send` : "the market's mid price now (no order that closed them was found)"}. `
      + "The server reads the account again first and stops if Delta holds any.")) return;
    const pin = pinFor(`book the ${r.product} trades closed`);
    if (pin === null) return;
    send(`all:${r.product}`, "/api/premium-paper/live/books/book-all", { product: r.product, confirm: "REAL MONEY", pin },
      (res) => `${plural(Number(res.n) || 0, `${r.product} trade`)} booked closed here: ${usd(Number(res.pnl_usd) || 0, true)} in all `
        + `after Delta's fees. No order was sent.${res.stopped ? ` Stopped: ${res.stopped}.` : ""}`, r.product);
  };
  const closeOnDelta = (r: BooksRow) => {
    const c = r.close;
    if (!c || fixBusy) return;
    if (!window.confirm(`Close ${c.size} ${r.product} on Delta now, with real money? Delta holds ${signed(r.account)} `
      + `${r.product} and this module's open trades come to ${signed(r.trades)}, so ${plural(c.size, "contract")} on Delta `
      + `${c.size === 1 ? "is" : "are"} owned by no trade here. One reduce-only market ${c.side} of ${c.size} is sent: it can `
      + "only reduce the position, never open one, and no trade, switch or P&L of this module changes. The server reads "
      + "the account again first and refuses if the number has changed.")) return;
    const pin = pinFor(`close ${c.size} ${r.product} on Delta`);
    if (pin === null) return;
    send(`close:${r.product}`, "/api/premium-paper/live/books/close", { product: r.product, size: c.size, confirm: "REAL MONEY", pin },
      (res) => `${res.side === "sell" ? "Sold" : "Bought"} ${res.filled} ${r.product} on Delta at ${px(Number(res.avg_price) || null)}, `
        + `reduce-only: the account now holds ${signed(Number(res.account_after) || 0)} ${r.product}.`, r.product);
  };
  // 4 Dec 2026: the one order that makes Delta hold what the trades hold
  const matchOnDelta = (r: BooksRow) => {
    const m = r.match;
    if (!m || fixBusy) return;
    if (!window.confirm(`${matchLabel(m, r.product)} now, with real money? Delta holds ${signed(r.account)} ${r.product} and `
      + `this module's open trades come to ${signed(r.trades)}. One market ${m.side} of ${m.size} is sent`
      + (m.reduce_only ? ", reduce-only (it can only reduce the position)" : " (not reduce-only)")
      + `, so that Delta then holds ${signed(r.trades)}, exactly what the trades hold. No trade, switch or P&L of this `
      + "module changes. The server reads the account again first and refuses if the numbers have changed.")) return;
    const pin = pinFor(`${m.side} ${m.size} ${r.product} on Delta`);
    if (pin === null) return;
    send(`match:${r.product}`, "/api/premium-paper/live/books/match",
      { product: r.product, side: m.side, size: m.size, confirm: "REAL MONEY", pin },
      (res) => {
        const after = Number(res.account_after) || 0;
        return `${res.side === "sell" ? "Sold" : "Bought"} ${res.filled} ${r.product} on Delta at ${px(Number(res.avg_price) || null)}`
          + `${res.reduce_only ? ", reduce-only" : ""}: the account now holds ${signed(after)} ${r.product}`
          + `${after === Number(res.trades) ? ", the same as this module's trades" : ""}.`;
      }, r.product);
  };
  // the trades that may be booked closed, with a button each (3 Dec 2026)
  const bookTable = (r: BooksRow, rows: BookTrade[]) => (
    <div className="dlx-fix-scroll">
      <table className="dlx-fix-t">
        <thead>
          <tr><th className="l">Strategy</th><th className="l"><span className="dlx-sr">Action</span></th>
            <th className="l">Desk</th><th className="l">Side</th><th>Contracts</th>
            <th>Filled</th><th className="l">Opened (IST)</th><th>Orders on Delta</th></tr>
        </thead>
        <tbody>
          {rows.map((x) => (
            <tr key={`${x.desk}|${x.id}`} className={x.bookable ? "" : "dim"}>
              <td className="l"><b>{x.acct}</b></td>
              <td className="l">
                {x.bookable ? (
                  <button type="button" className="dlx-fix-btn" disabled={!!fixBusy}
                    aria-label={`Book ${x.acct} ${r.product} (${deskLabel(x.desk)}) closed here, no order`}
                    onClick={() => bookOne(r, x)}>
                    {fixBusy === x.id ? "Booking…" : "Book closed here"}
                  </button>
                ) : (
                  <span className="dlx-fix-no" title={x.status !== "open" ? `It is ${x.status} on Delta right now.`
                    : "Booking this one would pass what Delta holds: Delta may still hold it."}>
                    {x.status !== "open" ? x.status : "Delta may hold it"}
                  </span>
                )}
              </td>
              <td className="l">{deskLabel(x.desk)}</td>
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

  return (
    <div className="dlx">
      <PageHeader
        crumb="Delta Exchange Live Trading"
        title="Delta Exchange Live Trading"
        subtitle="Real money on Delta Exchange India for the bitcoin, ether and gold strategies you picked, traded on Delta's live BTCUSD, ETHUSD and XAUTUSD data."
        actions={
          // the research child module (28 Nov 2026): its own route, so its page never shows this desk's switch
          <Link href="/world-market-info" prefetch={false} style={{ fontSize: 12.5, fontWeight: 700, color: "var(--brand)",
            textDecoration: "none", padding: "6px 10px", border: "1px solid var(--panel-border)", borderRadius: 8,
            background: "var(--panel)", whiteSpace: "nowrap" }}>World Market Info: BTC research ›</Link>
        }
      />

      {caution.length ? (
        <section className="dlx-caution" role="alert" aria-label="Caution: the Delta account does not match the desks' trades">
          <div className="dlx-caution-h">
            <span aria-hidden="true">⚠</span> Caution: the Delta account does not match this module&apos;s trades
          </div>
          {fixMsg ? <div className="dlx-fix-msg" role="status">{fixMsg}</div> : null}
          <ul>
            {caution.map((r) => {
              const unheld = r.unheld ?? 0;
              const unmanaged = r.unmanaged ?? 0;
              const list = canFix ? (r.book ?? []) : [];
              const sure = unheld > 0;                    // some of the trades' net is certainly not on Delta; else `maybe`
              const bkSide = sideWord(r.trades - r.account);   // the side whose trades may be booked
              const nBook = list.filter((x) => x.bookable).length;
              const o = r.outside;
              const m = canMatch ? r.match ?? null : null;   // the one order that makes them match (4 Dec 2026)
              // short of the trades by the nets alone, yet Delta's order history (read) shows no order from outside this
              // app that closed any of them: contracts no trade owns netted into the position - match, do not book
              const offset = sure && !o && r.history_read === true && !!m;
              const shown = r.account === 0 ? list : list.filter((x) => x.bookable);   // every trade only for Book all
              const loose = r.left;                        // what Delta holds beyond the trades (signed)
              const mSign = m ? (m.side === "buy" ? 1 : -1) : 0;
              const grows = r.account === 0 || Math.sign(r.account) === mSign;
              return (
                <li key={r.product}>
                  <b>{r.product}</b>: Delta holds <b>{signed(r.account)}</b> contracts, the desks&apos; open trades{" "}
                  <b>{signed(r.trades)}</b>
                  {r.desks.length
                    ? ` (${r.desks.map((x) => `${BOOKS.find((b) => b.key === x.desk)?.label ?? x.title} ${signed(x.net)} in ${x.trades} trade${x.trades === 1 ? "" : "s"}`).join(", ")})`
                    : " (no open trade)"}
                  {`, since ${ago(r.since, now)}.`}
                  {!canFix ? (
                    <>
                      {" "}<b>To make them match: {r.fix}.</b> Left as it is, once these trades have
                      closed the account keeps <b>{signed(r.left)} {r.product}</b> that no desk manages.
                    </>
                  ) : null}
                  {canFix && offset && m ? (
                    <div className="dlx-fix" aria-label={`${r.product}: match Delta to the trades`}>
                      <div className="dlx-fix-h">
                        {`Delta holds ${plural(Math.abs(loose), `${sideWord(Math.sign(loose))} contract`)} that no trade here owns: ${m.side} ${m.size} ${r.product} on Delta to match the trades`}
                      </div>
                      <p className="dlx-fix-p">
                        {`No trade here was closed on Delta: Delta's order history shows no order from outside this app that closed any of them. Delta nets ${r.product} into one position, so those ${Math.abs(loose)} hide inside it (the trades' ${signed(r.trades)} and ${signed(loose)} that no trade owns make the ${signed(r.account)} Delta holds). `}
                        {`One market ${m.side} of ${m.size} makes Delta hold ${signed(r.trades)}, exactly what the trades hold. `}
                        {m.reduce_only ? "It is reduce-only: it can only reduce the position. "
                          : grows ? `It is not reduce-only, since it ${r.account === 0 ? "opens" : "adds to"} the ${sideWord(mSign)} on Delta: the ${sideWord(mSign)} these trades already hold. `
                            : `It is not reduce-only, since it closes the ${sideWord(Math.sign(r.account))} on Delta and opens the ${sideWord(mSign)} these trades hold. `}
                        {`No trade, switch or P&L of this module changes. Left as it is, the gap never closes by itself: once every trade here has closed, Delta keeps ${signed(loose)} ${r.product} that no desk manages.`}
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
                          {`Left as it is, each is closed with a market order when its strategy exits, which opens a position on Delta that no trade owns (${signed(r.left)} ${r.product} in all).`}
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
                    <div className="dlx-fix" aria-label={`${r.product}: contracts open on Delta that no trade owns`}>
                      <div className="dlx-fix-h">
                        {`Open on Delta, owned by no trade here: ${unmanaged} ${sideWord(r.unmanaged_side)} ${r.product}`}
                      </div>
                      <p className="dlx-fix-p">
                        {`Delta holds ${plural(unmanaged, "contract")} beyond every desk's open trades: closed in this app or placed by hand, but still open on Delta. Close them on Delta: one reduce-only market ${r.close.side} of ${r.close.size}, which can only reduce the position, never open one; no trade, switch or P&L of this module changes. Left as it is, the account keeps them after every trade here has closed.`}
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
              ? "The desks keep trading (your choice, 1 Dec). Nothing here changes Delta until you press a button; each one reads the account again first."
              : "The desks keep trading (your choice, 1 Dec); this check only reads Delta and never changes anything there."}
            {` Checked ${ago(books?.at, now)}.`}
          </div>
        </section>
      ) : null}

      {fixMsg && !caution.length ? <div className="dlx-fix-msg" role="status">{fixMsg}</div> : null}
      {canFix && fixes.length ? (
        <details className="dlx-fixes" open={!!caution.length || now - (fixes[0]?.at ?? 0) < 3600}>
          <summary>
            Matched with Delta from this page <span className="dlx-book-n">{fixes.length}</span>
            <span className="dlx-fixes-sub"> last 7 days, newest first</span>
          </summary>
          <div className="dlx-fix-scroll">
            <table className="dlx-fix-t">
              <thead>
                <tr><th className="l">When (IST)</th><th className="l">What</th><th className="l">Desk</th><th className="l">Strategy</th>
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
                      <td className="l">{bookedRow ? deskLabel(f.desk) : "—"}</td>
                      <td className="l">{bookedRow ? <b>{f.acct}</b> : "no trade"}</td>
                      <td className="l">{f.product}</td>
                      <td className="l">{bookedRow ? sideWord(Number(f.side)) : String(f.side ?? "—")}</td>
                      <td>{bookedRow ? f.contracts : filledRow ? f.filled : f.size}</td>
                      <td>{px(bookedRow ? f.exit_price : f.avg_price)}</td>
                      <td className={bookedRow ? tone(f.pnl_usd) : ""}>{bookedRow ? usd(f.pnl_usd, true) : "—"}</td>
                      <td className="l dlx-fix-how">{bookedRow ? f.basis : f.kind === "closed_on_delta" ? "a reduce-only market order on Delta"
                        : f.kind === "matched_on_delta" ? `one market order on Delta for the difference${f.reduce_only ? ", reduce-only" : ""}: Delta held ${signed(Number(f.account))}, the trades ${signed(Number(f.trades))}`
                          : f.error}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </details>
      ) : null}

      {/* 5 Dec 2026: the two views. The caution above and the fixes stay where they are in both. */}
      <div className="dlx-views" role="tablist" aria-label="Page view">
        <button type="button" role="tab" aria-selected={pageView === "desks"} className={pageView === "desks" ? "on" : ""}
          onClick={() => chooseView("desks")}>Main Desk</button>
        <button type="button" role="tab" aria-selected={pageView === "tracker"} className={pageView === "tracker" ? "on" : ""}
          onClick={() => chooseView("tracker")}>P&amp;L &amp; Activity Tracker <span className="dlx-views-ro">read only</span></button>
        <button type="button" role="tab" aria-selected={pageView === "conversion"} className={pageView === "conversion" ? "on" : ""}
          onClick={() => chooseView("conversion")}>Conversion</button>
        {SUB_DESKS.filter((x) => subHas(x.key)).map((x) => {
          // 8 Dec 2026: the desks on Delta sub-accounts of their own, each with its state
          const ss = subs.st[x.key];
          return (
            <button key={x.key} type="button" role="tab" aria-selected={pageView === x.view} className={pageView === x.view ? "on" : ""}
              onClick={() => chooseView(x.view)}>
              {x.label}
              {ss ? <span className={`dlx-views-mode ${(MODE[ss.mode] ?? MODE.off).cls}`}>{ss.mode === "live" ? "LIVE" : ss.mode === "shadow" ? "SHADOW" : "OFF"}</span> : null}
            </button>
          );
        })}
      </div>

      {pageView === "tracker" ? <PnlTracker /> : pageView === "conversion" ? <Conversion books={BOOKS.map((d) => st[d.key])} now={now} />
        : subDef ? <SubDesk key={subDef.key} d={subDef} s={subs.st[subDef.key]} err={subs.err[subDef.key]} now={subs.now}
          reload={() => subs.load(subDef.key)} /> : (<>
      <section className="dlx-account" aria-label="Delta account">
        <div className="dlx-stat">
          <span className="dlx-k">Delta wallet</span>
          <span className="dlx-v">{wallet?.wallet ? usd(wallet.wallet.balance) : "—"}</span>
          <span className="dlx-s">{wallet?.wallet ? `${usd(wallet.wallet.available)} free · ${usd(wallet.wallet.blocked)} in use · read ${ago(wallet.wallet_at, now)}` : "read when a desk is live"}</span>
        </div>
        <div className="dlx-stat">
          <span className="dlx-k">Today, all desks (IST)</span>
          <span className={`dlx-v ${tone(today)}`}>{both.length ? usd(today, true) : "—"}</span>
          <span className="dlx-s">real money, closed and open trades of the day, each trade once</span>
        </div>
        <div className="dlx-stat">
          <span className="dlx-k">All real trades</span>
          <span className={`dlx-v ${tone(allPnl)}`}>{both.length ? usd(allPnl, true) : "—"}</span>
          <span className="dlx-s">{`${closed} closed · ${closed ? Math.round((100 * wins) / closed) : 0}% won · each trade once`}</span>
        </div>
        <div className="dlx-stat">
          <span className="dlx-k">Open now</span>
          <span className={`dlx-v ${open ? tone(openPnl) : ""}`}>{open ? usd(openPnl, true) : "0"}</span>
          <span className="dlx-s">{`${open} position${open === 1 ? "" : "s"} across all desks`}</span>
        </div>
        {/* 5 Dec 2026 (the owner): Delta's own figure in a box of its own, as Delta's Positions page shows it */}
        <div className="dlx-stat dlx-stat-delta" title={SPLIT_TIP}>
          <span className="dlx-k">On Delta, unrealized</span>
          <span className={`dlx-v ${split && open ? tone(split.unrealised) : ""}`}>{!open ? "0" : split ? usd(split.unrealised, true) : "—"}</span>
          <span className="dlx-s">{!open ? "nothing open on Delta" : split
            ? `${usd(split.realised, true)} already realized · ${usd(-split.fees, true)} fees`
            : "shown while Delta matches the desks' trades"}</span>
        </div>
      </section>

      {/* 6 Dec 2026 (the owner): the equity curve of every desk together - each book's own trades, each trade once */}
      <EquityCurve title="Equity · All Desks" pickLabel="Desk" series={allSeries} wait={!both.length}
        plotNote="Cumulative P&L of every desk (USD)"
        basis="every desk's closed real trades (each book's own, so each trade counts once, as All real trades above)" />

      <div className="dlx-desks" role="tablist" aria-label="Desks">
        {DESKS.map((d) => {
          const s = levelOf(st[d.key]);      // 6 Dec 2026: the desk's own card at the strategy level
          const m = s ? MODE[s.mode] ?? MODE.off : null;
          const on = desk === d.key;
          return (
            <button key={d.key} type="button" role="tab" aria-selected={on} aria-controls="dlx-panel" id={`dlx-tab-${d.key}`}
              className={`dlx-desk${on ? " on" : ""}`} onClick={() => choose(d.key)}>
              <span className="dlx-desk-top">
                <span className="dlx-desk-name">{d.label} <span className="dlx-prod">{d.product}</span></span>
                {m ? <span className={`dlx-pill ${m.cls}`}>{s!.mode === "live" ? "LIVE" : s!.mode === "shadow" ? "SHADOW" : "OFF"}</span>
                  : <span className="dlx-pill off">{err[d.key] ? "unreadable" : "…"}</span>}
              </span>
              {s ? (
                <>
                  <span className="dlx-picks" title={s.picks.map((p) => p.acct).join(" · ")}>
                    {`${s.picks.length} strategies`}
                    {s.picks.some((p) => p.paper) ? <span className="dlx-on">{` · ${s.picks.filter((p) => p.paper && p.paper.open.length).length} in a paper trade`}</span> : null}
                  </span>
                  <span className="dlx-desk-nums">
                    <span>Today <b className={tone(s.today.live)}>{usd(s.today.live, true)}</b></span>
                    <span>All <b className={tone(s.totals.live.pnl_usd)}>{usd(s.totals.live.pnl_usd, true)}</b></span>
                    {(() => {
                      // 5 Dec 2026 (the owner): the desk's own Open now - the open P&L of its open real trades
                      const o = s.open.reduce((a, t) => a + (t.unrealised_usd ?? 0), 0);
                      return <span>Open now <b className={s.open.length ? tone(o) : ""}>{s.open.length ? usd(o, true) : "0"}</b></span>;
                    })()}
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
                  {/* 3 Dec 2026 (the owner): the desk's daily performance, from its own record (every real trade of the desk,
                      by the IST day it closed: the same days as its Trading days) */}
                  {s.results?.by_day?.length ? (() => {
                    const byDay = s.results.by_day.map((x) => ({ date: x.day, pnl: x.pnl_usd, trades: x.trades }));
                    const cap = s.results.peak_margin_usd || undefined;
                    return (
                      <span className="dlx-desk-days">
                        <DayBlock days={byDay} capital={cap} money={dollars} />
                        {/* 3 Dec 2026 (the owner): the calendar heatmap, its latest two months here; every month on the tab */}
                        <span className="dlx-desk-cal">
                          <DayCalendar days={byDay} capital={cap} money={dollars} months={2}
                            basis={`the desk's peak margin (${usd(s.results.peak_margin_usd)}, its Total return basis)`} />
                        </span>
                      </span>
                    );
                  })() : null}
                  <span className="dlx-desk-foot">
                    {s.switched_off ? <span className="loss">Switched off: {s.switched_off}</span>
                      : `checked ${ago(s.last_cycle_at, now)}${s.errors_in_row ? ` · ${s.errors_in_row} venue error${s.errors_in_row === 1 ? "" : "s"} in a row` : ""}`}
                  </span>
                </>
              ) : (
                <span className="dlx-desk-foot">{err[d.key] ? `could not be read: ${err[d.key]}` : "loading…"}</span>
              )}
              {d.key === "gold" && (
                <span className="dlx-desk-book">
                  <span className="dlx-desk-book-k">Second tab</span>
                  <span>{`Premium Gold Strategies · ${pg ? `${pg.picks.length} strategies · ${pgState} · ${openN(pg)} open` : pgWhy}`}</span>
                </span>
              )}
              {d.key === "gold" && !pgs1Missing && (
                <span className="dlx-desk-book">
                  <span className="dlx-desk-book-k">Third tab</span>
                  <span>{`${PGS1.label} · ${st.premium_gold_set01 ? `${st.premium_gold_set01.picks.length} strategies · ${st.premium_gold_set01.mode.toUpperCase()} · ${openN(st.premium_gold_set01)} open` : err.premium_gold_set01 ? "could not be read" : "loading"}`}</span>
                </span>
              )}
              {d.key === "crypto" && (
                <span className="dlx-desk-book">
                  <span className="dlx-desk-book-k">Second tab</span>
                  <span>{`${PB.label} · ${st.premium_btc ? `${st.premium_btc.picks.length} strategies · ${st.premium_btc.mode.toUpperCase()} · ${openN(st.premium_btc)} open` : err.premium_btc ? "could not be read" : "loading"}`}</span>
                </span>
              )}
              {d.key === "crypto" && !ps1Missing && (
                <span className="dlx-desk-book">
                  <span className="dlx-desk-book-k">Third tab</span>
                  <span>{`${PS1.label} · ${st.premium_set01 ? `${st.premium_set01.picks.length} strategies · ${st.premium_set01.mode.toUpperCase()} · ${openN(st.premium_set01)} open` : err.premium_set01 ? "could not be read" : "loading"}`}</span>
                </span>
              )}
            </button>
          );
        })}
      </div>

      <div id="dlx-panel" role="tabpanel" aria-labelledby={`dlx-tab-${desk}`}>
        {desk === "crypto" && (
          <div className="dlx-books" role="tablist" aria-label="Bitcoin desk tabs">
            <button type="button" role="tab" id="dlx-btc-all" aria-selected={tab === "all"} aria-controls="dlx-book-panel"
              className={`dlx-book${tab === "all" ? " on" : ""}`} onClick={() => chooseTab("all")}>
              Bitcoin desk strategies <span className="dlx-book-n">{st.crypto?.picks.length ?? "."}</span>
            </button>
            <button type="button" role="tab" id="dlx-btc-premium" aria-selected={tab === "premium"} aria-controls="dlx-book-panel"
              className={`dlx-book${tab === "premium" ? " on" : ""}`} onClick={() => chooseTab("premium")}>
              {PB.label} <span className="dlx-book-n">{st.premium_btc?.picks.length ?? "."}</span>
              {st.premium_btc && <span className={`dlx-pill ${(MODE[st.premium_btc.mode] ?? MODE.off).cls}`}>{st.premium_btc.mode.toUpperCase()}</span>}
            </button>
            {!ps1Missing && (
              // 5 Dec 2026: the bitcoin desk's third tab, a real-money book of its own (premium_set01)
              <button type="button" role="tab" id="dlx-btc-set01" aria-selected={tab === "set01"} aria-controls="dlx-book-panel"
                className={`dlx-book${tab === "set01" ? " on" : ""}`} onClick={() => chooseTab("set01")}>
                {PS1.label} <span className="dlx-book-n">{st.premium_set01?.picks.length ?? "."}</span>
                {st.premium_set01 && <span className={`dlx-pill ${(MODE[st.premium_set01.mode] ?? MODE.off).cls}`}>{st.premium_set01.mode.toUpperCase()}</span>}
              </button>
            )}
            {DESK_SCOPES.crypto.map((k) => (
              // the bitcoin desk's four views (29 Nov, night): the same desk, for those strategies only
              <button key={k} type="button" role="tab" id={`dlx-btc-${k}`} aria-selected={tab === k} aria-controls="dlx-book-panel"
                className={`dlx-book${tab === k ? " on" : ""}`} onClick={() => chooseTab(k)}>
                {SCOPES[k].label} <span className="dlx-book-n">{st.crypto ? scopePicks(st.crypto.picks, k).length : "…"}</span>
              </button>
            ))}
            {/* 10 Dec 2026 (the owner): every crypto strategy on every desk that trades crypto, read only */}
            <button type="button" role="tab" id="dlx-btc-total" aria-selected={tab === "total"} aria-controls="dlx-book-panel"
              className={`dlx-book${tab === "total" ? " on" : ""}`} onClick={() => chooseTab("total")}
              title="Every crypto strategy on every desk that trades crypto, each row naming its desk, with the live trades">
              Total strategies <span className="dlx-book-n">{totalN ?? "…"}</span>
            </button>
          </div>
        )}
        {desk === "gold" && (
          <div className="dlx-books" role="tablist" aria-label="Gold desk tabs">
            <button type="button" role="tab" id="dlx-book-all" aria-selected={tab === "all"} aria-controls="dlx-book-panel"
              className={`dlx-book${tab === "all" ? " on" : ""}`} onClick={() => chooseTab("all")}>
              Gold desk strategies <span className="dlx-book-n">{st.gold ? st.gold.picks.length : "…"}</span>
            </button>
            <button type="button" role="tab" id="dlx-book-premium" aria-selected={tab === "premium"} aria-controls="dlx-book-panel"
              className={`dlx-book${tab === "premium" ? " on" : ""}`} onClick={() => chooseTab("premium")}>
              {PG.label} <span className="dlx-book-n">{pg ? pg.picks.length : "…"}</span>
              {pg ? <span className={`dlx-pill ${(MODE[pg.mode] ?? MODE.off).cls}`}>{pgState}</span> : null}
            </button>
            {!pgs1Missing && (
              // 5 Dec 2026 (night): the gold desk's third tab, a real-money book of its own (premium_gold_set01)
              <button type="button" role="tab" id="dlx-book-set01" aria-selected={tab === "set01"} aria-controls="dlx-book-panel"
                className={`dlx-book${tab === "set01" ? " on" : ""}`} onClick={() => chooseTab("set01")}>
                {PGS1.label} <span className="dlx-book-n">{st.premium_gold_set01?.picks.length ?? "."}</span>
                {st.premium_gold_set01 && <span className={`dlx-pill ${(MODE[st.premium_gold_set01.mode] ?? MODE.off).cls}`}>{st.premium_gold_set01.mode.toUpperCase()}</span>}
              </button>
            )}
            {DESK_SCOPES.gold.map((k) => (
              // the gold desk's four views (29 Nov, evening): the same desk, for those strategies only
              <button key={k} type="button" role="tab" id={`dlx-book-${k}`} aria-selected={tab === k} aria-controls="dlx-book-panel"
                className={`dlx-book${tab === k ? " on" : ""}`} onClick={() => chooseTab(k)}>
                {SCOPES[k].label} <span className="dlx-book-n">{st.gold ? scopePicks(st.gold.picks, k).length : "…"}</span>
              </button>
            ))}
            {/* 10 Dec 2026 (the owner): every gold strategy on every desk that trades gold, read only */}
            <button type="button" role="tab" id="dlx-book-total" aria-selected={tab === "total"} aria-controls="dlx-book-panel"
              className={`dlx-book${tab === "total" ? " on" : ""}`} onClick={() => chooseTab("total")}
              title="Every gold strategy on every desk that trades gold, each row naming its desk, with the live trades">
              Total strategies <span className="dlx-book-n">{totalN ?? "…"}</span>
            </button>
          </div>
        )}
        <div id="dlx-book-panel" role="tabpanel"
          aria-labelledby={desk === "gold" ? `dlx-book-${tab}` : `dlx-btc-${tab}`}>
          {tab === "total" ? (
            // 10 Dec 2026 (the owner): its own boxes, equity curve and tables, over every desk of the market
            <TotalStrategies key={desk} market={desk} desks={totalDesks} now={now} addTo={addTo} onOpen={openDesk} />
          ) : (<>
          {/* 6 Dec 2026 (the owner): this tab's equity curve - the desk or set at the strategy level, or a view's strategies */}
          <div className="dlx-eq">
            <EquityCurve key={`${desk}:${tab}`} title={eqTitle} series={viewSeries} why={eqWhy}
              wait={scope ? !st[desk] || eqRows.state === "loading" : !eqView}
              basis={scope ? `the closed real trades of this view's ${eqPicks.length} strategies, on every book that lists them`
                : eqView?.strategy_level ? "its strategies' closed real trades on every book that lists them, as its boxes count"
                  : "its closed real trades"} />
          </div>
          {scope ? (
            <LiveDelta key={`${desk}:${scope}`} desk={desk} scope={scope} intro={<>{SCOPE_INTRO[scope]}</>}
              onMain={() => chooseTab("all")} cols="delta" alsoOn={alsoOn} addTo={addTo} />
          ) : (
            <LiveDelta key={view} desk={view} intro={<>{cur.intro}</>} cols="delta" alsoOn={alsoOn} addTo={addTo} />
          )}
          </>)}
        </div>
      </div>

      <details className="dlx-how">
        <summary>How these desks trade</summary>
        <p>
          Each strategy runs on the Premium paper desk on Delta&apos;s live one-minute candles (BTCUSD for bitcoin,
          ETHUSD for ether, XAUTUSD for gold). When one of them enters, its desk sends the same trade to your Delta account as a real
          order: a market entry of 1 contract, the smallest order Delta allows (or sized to a risk of $1 to $5 if you
          pick one), with that strategy&apos;s own stop and target placed on Delta. When the strategy exits, the real
          trade is closed. A desk never adds trades of its own, and every strategy can be in a trade at the same time:
          each is its own order with its own stop and target, and Delta shows their sum as one position per product.
        </p>
        <p>
          Each desk has its own <b>Live trading</b> switch; since 19 Nov neither has a daily loss stop (every signal is
          taken at one contract). <b>ON</b> starts real orders
          after one confirmation; <b>OFF</b> stops new trades at once, and a position already open still closes at its
          stop, its target or its strategy&apos;s exit. <b>Test without orders</b> logs every decision without sending
          anything. The two desks share one Delta account and its keys.
        </p>
        <p>
          Each desk lists its strategies&apos; own <b>paper</b> trades beside the <b>real</b> ones: whether each is in a
          paper trade now (and its R so far), its paper record since it started, and, for each of the latest paper
          trades, what the desk did with it: copied (with the real result), skipped and why, or not copied because the
          desk was off or the trade came before the desk was switched on. Every signal is read from Delta&apos;s own
          live one-minute candles; the Gold Desk H1 templates come from the Gold Desk, which trades Delta&apos;s
          XAUTUSD too.
        </p>
        <p>
          The gold desk&apos;s second tab, <b>Premium Gold Strategies</b>, is a separate real-money book of six Gold Desk H1
          templates (EMA Ribbon Compression, Pivot R1/S1 Break, Donchian Breakout fast and slow, Round Number Break and
          Keltner Breakout, all on 4-hour bars). The gold desk trades these six too, at its own lots; this book opens its own
          position beside that one, at the lots set on its tab, so each of their signals then holds both. It has its own
          switch (it starts OFF), lots, trades and results, and its tab shows what any number of lots is worth in dollars
          and rupees. Every desk&apos;s strategies table shows the same under each strategy&apos;s lots. All of them share
          the one Delta account and its wallet.
        </p>
        <p>
          {"The bitcoin desk's third tab, "}<b>Premium Strategies Set 01</b>{" (5 Dec), is a separate real-money book of "
            + "the four strategies you picked that day from the Premium Strategies Crypto tab that were not already here: "
            + "TD-11 and CP-14 on bitcoin, and the ether books of SA-02 and DD-01. The other eight you sent (DT-05, RU-06, "
            + "TH-05, SC-02, TH-06, DT-02, SB-04 and DT-01) trade on the bitcoin desk, at its switches and lots. The book "
            + "has its own switch (it starts OFF), lots, trades and results, on the same Delta account and wallet."}
        </p>
        <p>
          {"The gold desk's third tab, "}<b>Premium Strategies Set 01</b>{" (5 Dec, night), is a separate real-money book "
            + "of twenty gold strategies you picked from the Premium Strategies board. Nineteen of them also trade on the "
            + "gold desk; this tab shows their real trades there as their history, read only, and its own results stay "
            + "its own. With both books on, each of their signals opens a copy in each book, at each book's lots; switch a "
            + "strategy off in one book to trade it in the other only. TNU-02 is on no other book. It starts OFF."}
        </p>
        <p>
          {"Since 5 Dec a strategy has one lot size on every book that lists it: change it on one, it changes on "
            + "all of them (each book keeps its own ON/OFF switch). Each book's trade history also shows its "
            + "strategies' real trades on the other books, each row naming its book. A signal opens ONE real "
            + "trade only: on the first live book with the strategy ON (the gold desk, then the bitcoin desk, "
            + "Premium Gold, Premium 7 and the Set 01 books); the other books show it as on another book. To "
            + "trade a strategy in a later book, switch it off in the earlier one."}
        </p>
        <p>
          {"Open now and Delta's Positions page: Delta adds up each coin's trades into one position, at one average "
            + "entry. When one strategy buys while others are short (or the other way round), Delta books that part as "
            + "realized at once and shows only the rest as unrealized; the app keeps each strategy's trade open at its "
            + "own price until that strategy exits. The On Delta box beside Open now shows it the same way: Delta's "
            + "unrealized, as its Positions page shows it, and under it what Delta has already realized from these same "
            + "trades and their entry fees. The three add up to Open now."}
        </p>
      </details>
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
        .dlx-views-ro { font-size: 10px; font-weight: 800; text-transform: uppercase; letter-spacing: 0.05em; color: var(--text-faint); }
        .dlx-views-mode { font-size: 10px; font-weight: 800; letter-spacing: 0.04em; padding: 1px 7px; border-radius: 999px;
          background: var(--canvas-soft); color: var(--text-muted); border: 1px solid var(--panel-border); }
        .dlx-views-mode.live { background: var(--loss); color: #fff; border-color: var(--loss); }
        .dlx-views-mode.shadow { background: var(--brand-dim); color: var(--brand); border-color: var(--brand-dim); }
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
        .dlx-books { display: flex; flex-wrap: wrap; gap: 8px; margin: 0 0 14px; }
        .dlx-book { display: inline-flex; align-items: center; gap: 8px; padding: 8px 14px; border-radius: 999px; font: inherit;
          font-size: 13px; font-weight: 800; color: var(--text-secondary); background: var(--panel);
          border: 1px solid var(--panel-border); cursor: pointer; transition: border-color 0.15s, box-shadow 0.15s; }
        .dlx-book:hover { border-color: var(--panel-border-hover); }
        .dlx-book.on { color: var(--brand); border-color: var(--brand); box-shadow: 0 0 0 1px var(--brand) inset; }
        .dlx-book:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
        .dlx-book-n { font-family: var(--font-data); font-size: 11.5px; font-weight: 700; padding: 1px 7px; border-radius: 999px;
          background: var(--canvas-soft); border: 1px solid var(--panel-border); color: var(--text-muted); }
        @media (max-width: 640px) {
          .dlx-v { font-size: 20px; }
          .dlx-account { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; } .dlx-stat { padding: 12px; }
          .dlx-stat-delta { grid-column: 1 / -1; }
        }
      `}</style>
    </div>
  );
}
