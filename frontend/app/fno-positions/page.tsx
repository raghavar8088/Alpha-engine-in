"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import AsOfNote from "@/components/AsOfNote";
import { useMarks } from "@/lib/marks";
import GlassPanel from "../../components/GlassPanel";
import DeskHistory from "../../components/DeskHistory";
import PageHeader from "../../components/PageHeader";
import ErrorBanner from "../../components/ErrorBanner";
import FnoAutoRoll from "../../components/FnoAutoRoll";
import PerformanceWindow from "../../components/PerformanceWindow";
import {
  refreshing,
  FnoAccount,
  FnoBasketLeg,
  FnoBasketMargin,
  FnoInstrumentKind,
  FnoOrder,
  FnoPosition,
  FnoPositionsSummary,
  FnoProductType,
  FnoUnderlying,
  OptionChainResponse,
  OptionLeg,
  TopMover,
  createFnoAccount,
  editFnoAccount,
  fetchFnoPerformance,
  type CmpPerformance,
  estimateFnoBasketMargin,
  executeFnoBasket,
  exitFnoPosition,
  fetchFnoAccounts,
  fetchFnoFutureExpiries,
  fetchFnoOptionChain,
  fetchFnoOptionExpiries,
  fetchFnoOrders,
  fetchFnoPositions,
  fetchFnoTopMovers,
  fetchFnoUnderlyings,
  placeFnoOrder,
  deleteFnoAccount,
  reopenFnoAtm,
  resetFnoPositions,
} from "../../lib/api";

type BasketItem = {
  id: string;
  symbol: string;
  expiry: string;
  strike: number;
  option_type: "CE" | "PE";
  transaction_type: "BUY" | "SELL";
  lots: number;
  ltp: number;
};

const SELECTED_ACCOUNT_KEY = "tradingai:fno-positions:selected-account";

const PRODUCT_TYPES: { id: FnoProductType; label: string }[] = [
  { id: "INTRADAY", label: "Intraday" },
  { id: "MARGIN", label: "Margin" },
];

const inr = (v: number | null | undefined) =>
  v === null || v === undefined ? "-" : v.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

type Tab = "chain" | "futures" | "movers" | "positions" | "orders";

type OrderDraft = {
  instrument_kind: FnoInstrumentKind;
  symbol: string;
  expiry: string;
  strike?: number;
  option_type?: "CE" | "PE";
  transaction_type: "BUY" | "SELL";
  ltp: number;
  lot_size: number;
};

export default function FnoPositionsPage() {
  const [accounts, setAccounts] = useState<FnoAccount[]>([]);
  const [accountId, setAccountId] = useState<string | null>(null);
  const [accountsLoading, setAccountsLoading] = useState(true);
  const [createAccountOpen, setCreateAccountOpen] = useState(false);
  const [editAccountOpen, setEditAccountOpen] = useState(false);
  // Open on the book. What you are holding and what it is worth is the first thing you
  // want on arriving; the chain is where you go to add to it.
  const [tab, setTab] = useState<Tab>("positions");
  const [underlyings, setUnderlyings] = useState<FnoUnderlying[]>([]);
  const [symbol, setSymbol] = useState<string>("NIFTY");
  const [expiry, setExpiry] = useState<string>("");
  const [expiries, setExpiries] = useState<string[]>([]);
  const [chain, setChain] = useState<OptionChainResponse | null>(null);
  const [chainLoading, setChainLoading] = useState(false);
  const [futSymbol, setFutSymbol] = useState<string>("NIFTY");
  const [futExpiry, setFutExpiry] = useState<string>("");
  const [futExpiries, setFutExpiries] = useState<string[]>([]);
  const [movers, setMovers] = useState<{ top_calls: TopMover[]; top_puts: TopMover[] } | null>(null);
  const [positions, setPositions] = useState<FnoPosition[]>([]);
  const [summary, setSummary] = useState<FnoPositionsSummary | null>(null);
  // The performance window. `since` is what the calendar shows; `perf` is what the server
  // computed for it. Kept apart so dragging the date previews without saving.
  const [since, setSince] = useState<string>("");
  const [perf, setPerf] = useState<CmpPerformance | null>(null);
  const [perfBusy, setPerfBusy] = useState(false);
  const [perfSaved, setPerfSaved] = useState(false);
  const [orders, setOrders] = useState<FnoOrder[]>([]);
  const [positionsFilter, setPositionsFilter] = useState<"OPEN" | "all">("OPEN");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [resetting, setResetting] = useState(false);
  const [draft, setDraft] = useState<OrderDraft | null>(null);
  const [basket, setBasket] = useState<BasketItem[]>([]);
  const [basketProduct, setBasketProduct] = useState<FnoProductType>("MARGIN");
  const [basketMargin, setBasketMargin] = useState<FnoBasketMargin | null>(null);
  const [basketBusy, setBasketBusy] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [rolling, setRolling] = useState(false);
  // Which legs the roll applies to. Empty means the whole book.
  const [picked, setPicked] = useState<Set<string>>(new Set());

  useEffect(() => {
    fetchFnoUnderlyings()
      .then((u) => setUnderlyings(u.length ? u : [{ symbol: "NIFTY", name: "Nifty 50", kind: "INDEX" }]))
      .catch(() => setUnderlyings([{ symbol: "NIFTY", name: "Nifty 50", kind: "INDEX" }]));
  }, []);

  const loadAccounts = useCallback(async () => {
    setAccountsLoading(true);
    try {
      const data = await fetchFnoAccounts();
      setAccounts(data);
      setAccountId((current) => {
        if (current && data.some((a) => a.account_id === current)) return current;
        const saved = typeof window !== "undefined" ? window.localStorage.getItem(SELECTED_ACCOUNT_KEY) : null;
        if (saved && data.some((a) => a.account_id === saved)) return saved;
        return data[0]?.account_id ?? null;
      });
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load accounts");
    } finally {
      setAccountsLoading(false);
    }
  }, []);

  const [isRefreshing, setIsRefreshing] = useState(false);
  const handleRefresh = useCallback(async () => {
    setIsRefreshing(true);
    try {
      await refreshing(() => loadAccounts());
    } finally {
      setIsRefreshing(false);
    }
  }, [loadAccounts]);

  useEffect(() => {
    loadAccounts();
  }, [loadAccounts]);

  const selectAccount = useCallback((id: string) => {
    setAccountId(id);
    if (typeof window !== "undefined") window.localStorage.setItem(SELECTED_ACCOUNT_KEY, id);
  }, []);

  const activeAccount = accounts.find((a) => a.account_id === accountId) ?? null;

  const marks = useRef<(d: { refreshing?: boolean; marks_at?: string | null }) => void>(() => {});
  const loadPositions = useCallback(async () => {
    if (!accountId) return;
    setError(null);
    try {
      const data = await fetchFnoPositions(accountId, positionsFilter === "all" ? undefined : positionsFilter);
      setPositions(data.positions);
      setSummary(data.summary);
      marks.current(data);
      // The server already computed the window for the stored start date, so it fills on
      // the same round trip; the calendar only calls out again when it MOVES.
      if (data.summary?.performance) {
        setPerf(data.summary.performance);
        setSince((prev) => prev || data.summary.performance!.start_date);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load positions");
    }
  }, [accountId, positionsFilter]);
  const [pricesAt, gotMarks] = useMarks(loadPositions);
  marks.current = gotMarks;

  useEffect(() => {
    loadPositions();
    const t = setInterval(loadPositions, 20_000);
    return () => clearInterval(t);
  }, [loadPositions]);

  useEffect(() => {
    if (tab === "orders" && accountId) fetchFnoOrders(accountId).then((d) => setOrders(d.orders)).catch(() => {});
  }, [tab, accountId]);

  useEffect(() => {
    if (tab !== "chain" || !symbol) return;
    setError(null);
    fetchFnoOptionExpiries(symbol)
      .then((exps) => {
        setExpiries(exps);
        setExpiry(exps[0] ?? "");
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load expiries"));
  }, [tab, symbol]);

  useEffect(() => {
    if (tab !== "chain" || !symbol || !expiry) return;
    setChainLoading(true);
    setError(null);
    fetchFnoOptionChain(symbol, expiry)
      .then(setChain)
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load option chain"))
      .finally(() => setChainLoading(false));
  }, [tab, symbol, expiry]);

  useEffect(() => {
    if (tab !== "futures" || !futSymbol) return;
    fetchFnoFutureExpiries(futSymbol)
      .then((exps) => {
        setFutExpiries(exps);
        setFutExpiry(exps[0] ?? "");
      })
      .catch(() => setFutExpiries([]));
  }, [tab, futSymbol]);

  useEffect(() => {
    if (tab !== "movers") return;
    fetchFnoTopMovers(10).then(setMovers).catch(() => setMovers(null));
  }, [tab]);

  const atmStrike = useMemo(() => {
    if (!chain || !chain.strikes.length) return null;
    return chain.strikes.reduce((best, s) => (Math.abs(s.strike - chain.spot) < Math.abs(best.strike - chain.spot) ? s : best)).strike;
  }, [chain]);

  // Dhan returns the entire listed ladder (224 strikes on a NIFTY weekly), and most
  // of it is far-OTM contracts that have never traded — every field zero. Show only
  // strikes that are actually live. A deep-ITM leg can quote a real LTP while its OI
  // and volume sit at zero, so any one of the three fields keeps the row.
  const liveStrikes = useMemo(() => {
    if (!chain) return [];
    const traded = (leg: OptionLeg | undefined) =>
      !!leg && ((leg.last_price ?? 0) > 0 || (leg.oi ?? 0) > 0 || (leg.volume ?? 0) > 0);
    return chain.strikes.filter((row) => traded(row.ce) || traded(row.pe));
  }, [chain]);

  const openLegs = useMemo(
    () => positions.filter((p) => p.status === "OPEN" && !!p.instrument?.option_type),
    [positions]);

  // A roll replaces position ids and a row can be closed from another tab, so a stale tick
  // would ask the server to roll legs that no longer exist. Read the selection back through
  // the live book rather than trusting what was ticked.
  const selected = useMemo(
    () => openLegs.filter((p) => picked.has(p.position_id)).map((p) => p.position_id),
    [openLegs, picked]);

  const deleteAccount = useCallback(async () => {
    if (!accountId) return;
    if (!window.confirm(
      `Delete "${activeAccount?.name ?? "this account"}" and its whole history?\n\n`
      + "Closed positions and orders go with it. This cannot be undone — Reset empties "
      + "the book but keeps it.")) return;
    setDeleting(true);
    try {
      const r = await deleteFnoAccount(accountId);
      // Point at another book BEFORE anything reloads, or the page keeps an id that no
      // longer resolves and every panel below renders an error.
      const rest = accounts.filter((a) => a.account_id !== accountId);
      setAccountId(rest[0]?.account_id ?? null);
      setPicked(new Set());
      setNotice(`Deleted "${r.deleted}" — ${r.closed_positions_removed} closed position(s) `
        + `and ${r.orders_removed} order(s) went with it.`);
      await loadAccounts();
    } catch (e) {
      setNotice(`Delete failed: ${e instanceof Error ? e.message : "unknown error"}`);
    } finally {
      setDeleting(false);
    }
  }, [accountId, accounts, activeAccount, loadAccounts]);

  // Roll legs back to the money: close each at the live price and put the SAME contract
  // straight back on at the strike nearest its own spot — same side, same lots. Done per
  // (underlying, expiry) group on the server, because rolling a straddle one leg at a time
  // leaves a naked leg in between that costs more margin than the pair did.
  const rollToAtm = useCallback(async (ids?: string[]) => {
    if (!accountId) return;
    const n = ids?.length ?? openLegs.length;
    if (!n) return;
    if (!window.confirm(
      `Roll ${ids ? `the ${n} selected` : `all ${n}`} option leg${n > 1 ? "s" : ""} to the money?\n\n`
      + "Each is closed at the live price, realising its P&L, and re-opened at the strike "
      + "nearest its own spot — same side, same lots. Futures are left alone.\n\n"
      + (ids && ids.length < openLegs.length
        ? "Note: rolling only part of a pair leaves the other leg where it is, which can "
          + "cost more margin than the pair did.\n\n" : "")
      + "Nothing is closed unless the whole thing fits your margin.")) return;
    setRolling(true);
    try {
      const r = await reopenFnoAtm(accountId, ids);
      setNotice(`${r.note} Realised ${inr(r.realized)}, margin ${inr(r.margin_delta)}.`);
      setPicked(new Set());
      await loadPositions();
    } catch (e) {
      setNotice(`Roll failed: ${e instanceof Error ? e.message : "unknown error"}`);
    } finally {
      setRolling(false);
    }
  }, [accountId, openLegs, loadPositions]);

  const exit = useCallback(
    async (p: FnoPosition) => {
      if (!accountId) return;
      if (!window.confirm(`Exit ${p.lots} lot(s) of ${p.display_name} @ market?`)) return;
      try {
        const result = await exitFnoPosition(accountId, p.position_id);
        setNotice(`Exited ${p.display_name} at ${inr(result.fill_price)} (realized P&L ${inr(result.position.realized_pnl)})`);
        await loadPositions();
      } catch (e) {
        setNotice(`Exit failed: ${e instanceof Error ? e.message : "unknown error"}`);
      }
    },
    [accountId, loadPositions],
  );

  const reset = useCallback(async () => {
    if (!accountId) return;
    if (!window.confirm(
      `Reset "${activeAccount?.name ?? "this"}" account? This permanently deletes every position and order in it and restores ${inr(activeAccount?.initial_capital ?? 10000000)} initial capital. Other accounts are untouched. This cannot be undone.`,
    )) return;
    setResetting(true);
    try {
      const result = await resetFnoPositions(accountId);
      setNotice(`Reset complete — ${result.positions_deleted} position(s) and ${result.orders_deleted} order(s) cleared, capital restored to ${inr(result.initial_capital)}`);
      await loadPositions();
    } catch (e) {
      setNotice(`Reset failed: ${e instanceof Error ? e.message : "unknown error"}`);
    } finally {
      setResetting(false);
    }
  }, [accountId, activeAccount, loadPositions]);

  const createAccount = useCallback(
    async (name: string, initialCapital?: number) => {
      try {
        const account = await createFnoAccount(name, initialCapital);
        setCreateAccountOpen(false);
        await loadAccounts();
        selectAccount(account.account_id);
        setNotice(`Created account "${account.name}" with ${inr(account.initial_capital)} paper capital`);
      } catch (e) {
        setNotice(`Could not create account: ${e instanceof Error ? e.message : "unknown error"}`);
      }
    },
    [loadAccounts, selectAccount],
  );

  const saveAccountEdit = useCallback(
    async (changes: { name?: string; initialCapital?: number }) => {
      if (!accountId) return;
      try {
        const account = await editFnoAccount(accountId, changes);
        setEditAccountOpen(false);
        await loadAccounts();
        await loadPositions();
        setNotice(`Updated account — now "${account.name}" with ${inr(account.initial_capital)} base capital`);
      } catch (e) {
        setNotice(`Could not update account: ${e instanceof Error ? e.message : "unknown error"}`);
      }
    },
    [accountId, loadAccounts, loadPositions],
  );

  // ---- Basket (Groww-style multi-leg) --------------------------------------
  const addToBasket = useCallback(
    (leg: { symbol: string; expiry: string; strike: number; option_type: "CE" | "PE"; transaction_type: "BUY" | "SELL"; ltp: number }) => {
      setBasket((prev) => {
        const i = prev.findIndex(
          (b) => b.symbol === leg.symbol && b.expiry === leg.expiry && b.strike === leg.strike
            && b.option_type === leg.option_type && b.transaction_type === leg.transaction_type,
        );
        if (i >= 0) {
          const next = [...prev];
          next[i] = { ...next[i], lots: next[i].lots + 1, ltp: leg.ltp };
          return next;
        }
        return [...prev, { ...leg, id: `${leg.strike}-${leg.option_type}-${leg.transaction_type}-${Date.now()}`, lots: 1 }];
      });
    },
    [],
  );
  const setLegLots = useCallback((id: string, lots: number) => {
    setBasket((prev) => prev.map((b) => (b.id === id ? { ...b, lots: Math.max(1, lots) } : b)));
  }, []);
  const removeLeg = useCallback((id: string) => setBasket((prev) => prev.filter((b) => b.id !== id)), []);
  const clearBasket = useCallback(() => { setBasket([]); setBasketMargin(null); }, []);

  const basketLegs = useMemo<FnoBasketLeg[]>(
    () => basket.map((b) => ({ instrument_kind: "OPTION", symbol: b.symbol, expiry: b.expiry, transaction_type: b.transaction_type, lots: b.lots, strike: b.strike, option_type: b.option_type })),
    [basket],
  );

  useEffect(() => {
    if (!accountId || basket.length === 0) { setBasketMargin(null); return; }
    const h = setTimeout(() => {
      estimateFnoBasketMargin(accountId, basketProduct, basketLegs).then(setBasketMargin).catch(() => setBasketMargin(null));
    }, 400);
    return () => clearTimeout(h);
  }, [accountId, basketLegs, basketProduct, basket.length]);

  const executeBasketNow = useCallback(async () => {
    if (!accountId || basket.length === 0) return;
    setBasketBusy(true);
    try {
      const r = await executeFnoBasket(accountId, basketProduct, basketLegs);
      setBasket([]);
      setBasketMargin(null);
      setNotice(`Basket placed — ${r.filled} leg(s), margin blocked ₹${inr(r.margin_added)}, net premium ₹${inr(Math.abs(r.net_premium))} ${r.net_premium >= 0 ? "credit" : "debit"}`);
      await loadPositions();
    } catch (e) {
      setNotice(`Basket failed: ${e instanceof Error ? e.message : "unknown error"}`);
    } finally {
      setBasketBusy(false);
    }
  }, [accountId, basket.length, basketProduct, basketLegs, loadPositions]);

  /** Preview a start date without committing it. */
  const previewSince = useCallback(async (d: string) => {
    setSince(d); setPerfSaved(false);
    if (!accountId || !d) return;
    setPerfBusy(true);
    try { setPerf(await fetchFnoPerformance(accountId, d)); }
    catch (e) { setNotice(e instanceof Error ? e.message : "Bad start date"); }
    finally { setPerfBusy(false); }
  }, [accountId]);

  /** Commit it, so it survives a reload and applies on every future visit. */
  const saveSince = useCallback(async () => {
    if (!accountId || !since) return;
    setPerfBusy(true);
    try {
      await editFnoAccount(accountId, { roiStartDate: since });
      setPerf(await fetchFnoPerformance(accountId, since));
      setPerfSaved(true);
      await loadAccounts();
    } catch (e) {
      setNotice(e instanceof Error ? e.message : "Could not save the start date");
    } finally { setPerfBusy(false); }
  }, [accountId, since, loadAccounts]);

  // A different account has a different start date; carrying the previous one over would
  // report one account's window against another's book.
  useEffect(() => { setSince(""); setPerf(null); setPerfSaved(false); }, [accountId]);

  const win = summary?.win_rate;

  return (
    <div className="page">
      <PageHeader
        onRefresh={handleRefresh}
        refreshing={isRefreshing}
        crumb="F&O Positions"
        title="F&O Positions"
        subtitle="Live index/stock option chains and futures off your Dhan account — buy or sell CE/PE and futures with real premiums and hedge-aware SPAN-style portfolio margin (a bought option that caps a sold option's risk lowers the margin blocked, like a real broker), across multiple paper accounts each with its own editable balance (default ₹1 crore). Not investment advice."
        actions={
          <div className="account-bar">
            {accounts.length > 0 && (
              <select
                className="account-select"
                value={accountId ?? ""}
                onChange={(e) => selectAccount(e.target.value)}
              >
                {accounts.map((a) => (
                  <option key={a.account_id} value={a.account_id}>{a.name}</option>
                ))}
              </select>
            )}
            <button className="ghost-btn" onClick={() => setCreateAccountOpen(true)}>+ New Account</button>
            <button className="ghost-btn" onClick={() => setEditAccountOpen(true)} disabled={!activeAccount}>Edit</button>
            <button className="reset-cta" onClick={reset} disabled={resetting || !accountId}>
              {resetting ? "Resetting…" : "Reset"}
            </button>
            <button
              className="ghost-btn danger"
              onClick={deleteAccount}
              disabled={deleting || !accountId}
              title="Delete this paper account. Refused while it still holds open positions."
            >
              {deleting ? "Deleting…" : "Delete"}
            </button>
          </div>
        }
      />

      {!accountsLoading && accounts.length === 0 && (
        <div className="notice">No F&amp;O accounts yet — hit <b>+ New Account</b> to create your first paper account.</div>
      )}

      {summary && (
        <div className="capital-tiles">
          <div className="tile"><span className="label">Initial capital</span><span className="value">{inr(summary.initial_capital)}</span></div>
          <div className="tile"><span className="label">Equity</span><span className={`value ${summary.equity >= summary.initial_capital ? "gain" : "loss"}`}>{inr(summary.equity)}</span></div>
          <div className="tile"><span className="label">Total P&amp;L</span><span className={`value ${summary.total_pnl >= 0 ? "gain" : "loss"}`}>{inr(summary.total_pnl)}</span></div>
          <div className="tile"><span className="label">ROI</span><span className={`value ${summary.roi_pct >= 0 ? "gain" : "loss"}`}>{summary.roi_pct >= 0 ? "+" : ""}{summary.roi_pct.toFixed(2)}%</span></div>
          <div className="tile"><span className="label">Win %</span><span className="value">{win === null || win === undefined ? "-" : `${win.toFixed(1)}%`}</span></div>
          <div className="tile"><span className="label">Margin deployed (netted)</span><span className="value">{inr(summary.deployed_margin)}</span></div>
          {(summary.margin_benefit ?? 0) > 0 && (
            <div className="tile"><span className="label">Hedge benefit</span><span className="value gain">−{inr(summary.margin_benefit)}</span></div>
          )}
          <div className="tile"><span className="label">Available cash</span><span className="value">{inr(summary.available_cash)}</span></div>
        </div>
      )}

      <div className="tabs">
        {(["chain", "futures", "movers", "positions", "orders"] as Tab[]).map((t) => (
          <button key={t} className={tab === t ? "tab active" : "tab"} onClick={() => setTab(t)}>
            {t === "chain" ? "Option Chain" : t === "futures" ? "Futures" : t === "movers" ? "Top Movers" : t === "positions" ? "Positions" : "Orders"}
            {t === "positions" && <span className="count">{summary?.open_positions ?? 0}</span>}
          </button>
        ))}
      </div>

      {error && <ErrorBanner message={error} />}
      <AsOfNote at={pricesAt} prices />
      {notice && <div className="notice">{notice}</div>}

      {/* Renders only on the one account the 3 PM roller owns, so the other paper
          books here never look like they are being auto-traded. */}
      {accountId && (
        <GlassPanel title="Performance since a date"
          note={perf ? `${perf.days} day${perf.days === 1 ? "" : "s"}` : undefined}>
          <PerformanceWindow
            perf={perf} since={since} busy={perfBusy} saved={perfSaved}
            onPreview={previewSince} onSave={saveSince}
            compact={(v) => inr(v)} signed={(v) => (v != null && v > 0 ? "+" : "") + inr(v)} />
        </GlassPanel>
      )}

      <FnoAutoRoll accountName={activeAccount?.name ?? null} />

      {basket.length > 0 && (
        <GlassPanel title={`Order Basket · ${basket.length} leg${basket.length > 1 ? "s" : ""}`} note="Combined hedge-aware margin — placed as one order">
          <div className="basket">
            <div className="basket-legs">
              {basket.map((b) => (
                <div key={b.id} className="basket-leg">
                  <span className={b.transaction_type === "SELL" ? "chip short" : "chip long"}>{b.transaction_type}</span>
                  <span className="basket-name">{b.symbol} {b.strike.toLocaleString("en-IN")}{b.option_type}</span>
                  <span className="basket-exp">{b.expiry}</span>
                  <span className="basket-ltp">₹{inr(b.ltp)}</span>
                  <div className="lot-stepper">
                    <button onClick={() => setLegLots(b.id, b.lots - 1)} aria-label="fewer lots">−</button>
                    <span>{b.lots} lot{b.lots > 1 ? "s" : ""}</span>
                    <button onClick={() => setLegLots(b.id, b.lots + 1)} aria-label="more lots">+</button>
                  </div>
                  <button className="leg-remove" onClick={() => removeLeg(b.id)} aria-label="remove leg">×</button>
                </div>
              ))}
            </div>
            <div className="basket-footer">
              <div className="product-row">
                {PRODUCT_TYPES.map((pt) => (
                  <button key={pt.id} className={basketProduct === pt.id ? "product-btn active" : "product-btn"} onClick={() => setBasketProduct(pt.id)}>{pt.label}</button>
                ))}
              </div>
              <div className="basket-metrics">
                <div className="metric"><span className="mlabel">Margin required</span><span className="mval">{basketMargin ? `₹${inr(basketMargin.margin_required)}` : "…"}</span></div>
                <div className="metric"><span className="mlabel">Net premium</span><span className={`mval ${basketMargin ? (basketMargin.net_premium >= 0 ? "gain" : "loss") : ""}`}>{basketMargin ? `₹${inr(Math.abs(basketMargin.net_premium))} ${basketMargin.net_premium >= 0 ? "credit" : "debit"}` : "…"}</span></div>
              </div>
              <div className="basket-actions">
                <button className="ghost-btn" onClick={clearBasket}>Clear</button>
                <button className="basket-place" onClick={executeBasketNow} disabled={basketBusy || (basketMargin ? !basketMargin.affordable : false)}>
                  {basketBusy ? "Placing…" : `Place basket (${basket.length})`}
                </button>
              </div>
            </div>
            {basketMargin && !basketMargin.affordable && (
              <div className="basket-warn">This basket needs ₹{inr(basketMargin.margin_required)} margin but only ₹{inr(basketMargin.available_cash)} is available in this account. Reduce lots, add a hedge, or top up the balance.</div>
            )}
          </div>
        </GlassPanel>
      )}

      {tab === "chain" && (
        <GlassPanel title="Option Chain" note={chain ? `Spot ${inr(chain.spot)} · PCR(OI) ${chain.pcr_oi ?? "-"} · Max pain ${chain.max_pain ?? "-"} · Tap Buy/Sell to add legs to your basket` : "Tap Buy/Sell to add legs to your basket"}>
          <div className="chain-controls">
            <select value={symbol} onChange={(e) => setSymbol(e.target.value)}>
              {underlyings.map((u) => (
                <option key={u.symbol} value={u.symbol}>{u.symbol} ({u.kind})</option>
              ))}
            </select>
            <select value={expiry} onChange={(e) => setExpiry(e.target.value)} disabled={!expiries.length}>
              {expiries.map((e) => (
                <option key={e} value={e}>{e}</option>
              ))}
            </select>
          </div>
          {chainLoading ? (
            <div className="empty">Loading chain…</div>
          ) : !chain || chain.strikes.length === 0 ? (
            <div className="empty">No chain data — connect your Dhan account under Broker Settings.</div>
          ) : liveStrikes.length === 0 ? (
            <div className="empty">No strikes are trading yet for this expiry — premiums appear once the market is open.</div>
          ) : (
            <div className="table-scroll">
              <table className="data-table chain-table">
                <thead>
                  <tr>
                    <th colSpan={4}>CALLS</th>
                    <th>Strike</th>
                    <th colSpan={4}>PUTS</th>
                  </tr>
                  <tr>
                    <th>OI</th><th>Vol</th><th>LTP</th><th></th>
                    <th></th>
                    <th></th><th>LTP</th><th>Vol</th><th>OI</th>
                  </tr>
                </thead>
                <tbody>
                  {liveStrikes.map((row) => (
                    <tr key={row.strike} className={row.strike === atmStrike ? "atm" : ""}>
                      <td>{(row.ce.oi ?? 0).toLocaleString("en-IN")}</td>
                      <td>{(row.ce.volume ?? 0).toLocaleString("en-IN")}</td>
                      <td className="ltp">{inr(row.ce.last_price)}</td>
                      <td>
                        <div className="chip-pair">
                          <button
                            className="buy-chip"
                            onClick={() =>
                              addToBasket({ symbol, expiry, strike: row.strike, option_type: "CE", transaction_type: "BUY", ltp: row.ce.last_price ?? 0 })
                            }
                          >
                            Buy CE
                          </button>
                          <button
                            className="sell-chip"
                            onClick={() =>
                              addToBasket({ symbol, expiry, strike: row.strike, option_type: "CE", transaction_type: "SELL", ltp: row.ce.last_price ?? 0 })
                            }
                          >
                            Sell CE
                          </button>
                        </div>
                      </td>
                      <td className="strike">{row.strike.toLocaleString("en-IN")}</td>
                      <td>
                        <div className="chip-pair">
                          <button
                            className="buy-chip pe"
                            onClick={() =>
                              addToBasket({ symbol, expiry, strike: row.strike, option_type: "PE", transaction_type: "BUY", ltp: row.pe.last_price ?? 0 })
                            }
                          >
                            Buy PE
                          </button>
                          <button
                            className="sell-chip pe"
                            onClick={() =>
                              addToBasket({ symbol, expiry, strike: row.strike, option_type: "PE", transaction_type: "SELL", ltp: row.pe.last_price ?? 0 })
                            }
                          >
                            Sell PE
                          </button>
                        </div>
                      </td>
                      <td className="ltp">{inr(row.pe.last_price)}</td>
                      <td>{(row.pe.volume ?? 0).toLocaleString("en-IN")}</td>
                      <td>{(row.pe.oi ?? 0).toLocaleString("en-IN")}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </GlassPanel>
      )}

      {tab === "futures" && (
        <GlassPanel title="Futures">
          <div className="chain-controls">
            <select value={futSymbol} onChange={(e) => setFutSymbol(e.target.value)}>
              {underlyings.map((u) => (
                <option key={u.symbol} value={u.symbol}>{u.symbol} ({u.kind})</option>
              ))}
            </select>
            <select value={futExpiry} onChange={(e) => setFutExpiry(e.target.value)} disabled={!futExpiries.length}>
              {futExpiries.map((e) => (
                <option key={e} value={e}>{e}</option>
              ))}
            </select>
          </div>
          {!futExpiries.length ? (
            <div className="empty">No futures contract on file for {futSymbol} — try another underlying.</div>
          ) : (
            <div className="fut-buy-row">
              <button
                className="buy-chip"
                onClick={() => setDraft({ instrument_kind: "FUTURE", symbol: futSymbol, expiry: futExpiry, transaction_type: "BUY", ltp: 0, lot_size: 1 })}
              >
                Buy {futSymbol} FUT ({futExpiry})
              </button>
              <span className="fut-hint">Exit an open futures position from the Positions tab.</span>
            </div>
          )}
        </GlassPanel>
      )}

      {tab === "movers" && (
        <GlassPanel title="Today's Top Performing Options" note="Nearest expiry, whitelisted indices only">
          <div className="movers-grid">
            <div>
              <div className="movers-head">Top Calls (CE)</div>
              {(movers?.top_calls ?? []).map((m) => (
                <div key={`${m.symbol}-${m.strike}-CE`} className="mover-row">
                  <span>{m.symbol} {m.strike.toLocaleString("en-IN")}CE</span>
                  <span className="gain">+{m.change_pct.toFixed(2)}%</span>
                  <span>{inr(m.ltp)}</span>
                  <button className="buy-chip" onClick={() => setDraft({ instrument_kind: "OPTION", symbol: m.symbol, expiry: m.expiry, strike: m.strike, option_type: "CE", transaction_type: "BUY", ltp: m.ltp, lot_size: 1 })}>Buy</button>
                </div>
              ))}
              {!movers?.top_calls.length && <div className="empty">No data</div>}
            </div>
            <div>
              <div className="movers-head">Top Puts (PE)</div>
              {(movers?.top_puts ?? []).map((m) => (
                <div key={`${m.symbol}-${m.strike}-PE`} className="mover-row">
                  <span>{m.symbol} {m.strike.toLocaleString("en-IN")}PE</span>
                  <span className="gain">+{m.change_pct.toFixed(2)}%</span>
                  <span>{inr(m.ltp)}</span>
                  <button className="buy-chip pe" onClick={() => setDraft({ instrument_kind: "OPTION", symbol: m.symbol, expiry: m.expiry, strike: m.strike, option_type: "PE", transaction_type: "BUY", ltp: m.ltp, lot_size: 1 })}>Buy</button>
                </div>
              ))}
              {!movers?.top_puts.length && <div className="empty">No data</div>}
            </div>
          </div>
        </GlassPanel>
      )}

      {tab === "positions" && (
        <GlassPanel title="Positions">
          <div className="tabs-row">
            <select value={positionsFilter} onChange={(e) => setPositionsFilter(e.target.value as "OPEN" | "all")}>
              <option value="OPEN">Open</option>
              <option value="all">All (incl. closed)</option>
            </select>
          </div>
          {!!openLegs.length && (
            <div className="rollbar">
              <div className="rollbar-say">
                {selected.length ? (
                  <>
                    <b>{selected.length} of {openLegs.length} legs selected.</b> Each is
                    closed at the live price and re-opened at the strike nearest its own
                    spot — same side, same lots. Rolling part of a pair leaves the other leg
                    where it is, so the margin check runs on that end state first.
                    <button className="linkish" type="button"
                            onClick={() => setPicked(new Set())}>clear selection</button>
                  </>
                ) : (
                  <>
                    <b>Roll the book to the money.</b> Every option leg closed at the live
                    price and re-opened at the strike nearest its own spot — same side, same
                    lots. Checked against your margin before anything is closed, and done
                    per expiry group so a straddle never sits half-rolled. Tick rows to roll
                    only some of them.
                  </>
                )}
              </div>
              <button className="ghost-btn roll" disabled={rolling}
                      onClick={() => rollToAtm(selected.length ? selected : undefined)}>
                {rolling ? "Rolling…"
                  : selected.length
                    ? `Re-add ATM · ${selected.length} selected`
                    : `Re-add ATM · all ${openLegs.length} leg${openLegs.length > 1 ? "s" : ""}`}
              </button>
            </div>
          )}
          {positions.length === 0 ? (
            <div className="empty">No F&O positions yet — buy a CE/PE from the Option Chain tab or a future from the Futures tab.</div>
          ) : (
            <div className="table-scroll">
              <table className="data-table">
                <thead>
                  <tr>
                    <th className="pickcell">
                      <input type="checkbox" aria-label="Select every open option leg"
                             checked={!!openLegs.length && selected.length === openLegs.length}
                             ref={(el) => {
                               if (el) el.indeterminate = selected.length > 0
                                 && selected.length < openLegs.length;
                             }}
                             onChange={() => setPicked(
                               selected.length === openLegs.length
                                 ? new Set()
                                 : new Set(openLegs.map((p) => p.position_id)))} />
                    </th>
                    <th style={{ textAlign: "left" }}>Contract</th>
                    <th>Product</th>
                    <th>Lots</th>
                    <th>Avg price</th>
                    <th>LTP</th>
                    <th>Margin (standalone)</th>
                    <th>P&amp;L</th>
                    <th>Re-add ATM</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {positions.map((p) => {
                    const pnl = p.status === "OPEN" ? p.unrealized_pnl : p.realized_pnl;
                    return (
                      <tr key={p.position_id}
                          className={picked.has(p.position_id) ? "picked" : ""}>
                        <td className="pickcell">
                          {p.status === "OPEN" && p.instrument?.option_type ? (
                            <input type="checkbox" aria-label={`Select ${p.display_name}`}
                                   checked={picked.has(p.position_id)}
                                   onChange={() => {
                                     const next = new Set(picked);
                                     if (next.has(p.position_id)) next.delete(p.position_id);
                                     else next.add(p.position_id);
                                     setPicked(next);
                                   }} />
                          ) : null}
                        </td>
                        <td style={{ textAlign: "left" }}>
                          <div className="name-cell">
                            <span className="name">{p.display_name}</span>
                            <span className={p.side === "SELL" ? "chip short" : "chip long"}>
                              {p.side === "SELL" ? "SHORT" : "LONG"}
                            </span>
                            {p.status === "CLOSED" && <span className="chip muted">CLOSED</span>}
                          </div>
                        </td>
                        <td>{p.product_type}</td>
                        <td>{p.lots}</td>
                        <td>{inr(p.avg_price)}</td>
                        <td>{inr(p.ltp)}</td>
                        <td>{inr(p.margin_used)}</td>
                        <td className={pnl >= 0 ? "gain" : "loss"}>
                          {inr(pnl)}
                          {p.status === "OPEN" && <span className="pct"> ({p.pnl_pct >= 0 ? "+" : ""}{p.pnl_pct.toFixed(2)}%)</span>}
                        </td>
                        <td>
                          {p.status === "OPEN" && (p.instrument?.option_type
                            ? <button className="roll-btn" disabled={rolling}
                                      onClick={() => rollToAtm([p.position_id])}
                                      title="Close this leg and re-open the same option at today's at-the-money strike">
                                Re-add ATM
                              </button>
                            : <span className="muted-cell">futures</span>)}
                        </td>
                        <td>{p.status === "OPEN" && <button className="exit-btn" onClick={() => exit(p)}>Exit</button>}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </GlassPanel>
      )}

      {tab === "orders" && (
        <GlassPanel title="Orders">
          {orders.length === 0 ? (
            <div className="empty">No orders yet.</div>
          ) : (
            <div className="table-scroll">
              <table className="data-table">
                <thead>
                  <tr>
                    <th style={{ textAlign: "left" }}>Contract</th>
                    <th>Side</th>
                    <th>Lots</th>
                    <th>Type</th>
                    <th>Product</th>
                    <th>Price</th>
                    <th>Status</th>
                    <th>Time</th>
                  </tr>
                </thead>
                <tbody>
                  {orders.map((o) => (
                    <tr key={o.order_id}>
                      <td style={{ textAlign: "left" }}>{o.display_name}</td>
                      <td className={o.transaction_type === "BUY" ? "gain" : "loss"}>{o.transaction_type}</td>
                      <td>{o.lots}</td>
                      <td>{o.order_type}{o.order_type === "LIMIT" ? ` @ ${inr(o.limit_price)}` : ""}</td>
                      <td>{o.product_type}</td>
                      <td>{inr(o.fill_price ?? o.limit_price)}</td>
                      <td><span className={`status ${o.status === "FILLED" ? "gain" : "muted"}`}>{o.status}</span></td>
                      <td>{new Date(o.filled_at ?? o.placed_at).toLocaleString("en-IN")}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </GlassPanel>
      )}

      {draft && (
        <OrderModal
          draft={draft}
          accountId={accountId}
          onClose={() => setDraft(null)}
          onDone={(msg) => {
            setDraft(null);
            setNotice(msg);
            loadPositions();
          }}
        />
      )}

      {createAccountOpen && (
        <AccountModal
          mode="create"
          onClose={() => setCreateAccountOpen(false)}
          onSubmit={({ name, initialCapital }) => createAccount(name!, initialCapital)}
        />
      )}

      {editAccountOpen && activeAccount && (
        <AccountModal
          mode="edit"
          initialName={activeAccount.name}
          initialCapital={activeAccount.initial_capital}
          onClose={() => setEditAccountOpen(false)}
          onSubmit={saveAccountEdit}
        />
      )}

      <DeskHistory deskKey={"fno"} scope={accountId} />

      <style jsx>{`
        .page { display: flex; flex-direction: column; gap: 18px; }
        .reset-cta { background: var(--loss-dim); color: var(--loss); border: 1px solid rgba(217, 45, 63, 0.26); font-weight: 700; font-size: 13px; border-radius: 10px; padding: 10px 18px; cursor: pointer; }
        .reset-cta:disabled { opacity: 0.55; cursor: default; }
        .account-bar { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
        .account-select { background: var(--canvas-soft); border: 1px solid var(--panel-border); border-radius: 10px; padding: 10px 14px; font-size: 13px; font-weight: 700; min-width: 150px; }
        .ghost-btn { background: var(--canvas-soft); border: 1px solid var(--panel-border); color: var(--text-muted); font-weight: 600; font-size: 13px; border-radius: 10px; padding: 10px 16px; cursor: pointer; }
        .ghost-btn:disabled { opacity: 0.5; cursor: default; }
        .capital-tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 10px; }
        .capital-tiles .tile { display: flex; flex-direction: column; gap: 4px; background: var(--canvas-soft); border: 1px solid var(--panel-border); border-radius: 10px; padding: 12px 14px; }
        .capital-tiles .label { font-size: 10.5px; font-weight: 700; letter-spacing: 0.04em; text-transform: uppercase; color: var(--text-muted); }
        .capital-tiles .value { font-size: 15px; font-weight: 700; font-variant-numeric: tabular-nums; }
        .capital-tiles .value.gain { color: var(--gain); }
        .capital-tiles .value.loss { color: var(--loss); }
        .tabs { display: flex; gap: 8px; flex-wrap: wrap; }
        .tabs-row { display: flex; justify-content: flex-end; margin-bottom: 10px; }
        .tab { display: flex; align-items: center; gap: 7px; background: var(--canvas-soft); border: 1px solid var(--panel-border); color: var(--text-muted); padding: 9px 16px; border-radius: 9px; font-size: 12.5px; font-weight: 600; cursor: pointer; }
        .tab.active { background: var(--purple-dim); border-color: rgba(var(--brand-rgb), 0.3); color: var(--purple); }
        .count { background: var(--panel); border: 1px solid var(--panel-border); border-radius: 20px; padding: 1px 8px; font-size: 10.5px; }
        .tab.active .count { background: var(--purple); color: #fff; border-color: transparent; }
        select { background: var(--canvas-soft); border: 1px solid var(--panel-border); border-radius: 9px; padding: 9px 12px; font-size: 13px; }
        .notice { padding: 10px 14px; border-radius: 9px; background: var(--canvas-soft); border: 1px solid var(--panel-border); font-size: 12.5px; }
        .empty { padding: 28px 20px; font-size: 13px; color: var(--text-muted); }
        .chain-controls { display: flex; gap: 10px; padding: 14px 20px; border-bottom: 1px solid var(--panel-border); }
        .table-scroll { overflow-x: auto; }
        .data-table { width: 100%; border-collapse: collapse; font-size: 12.5px; font-variant-numeric: tabular-nums; }
        .data-table th { text-align: center; padding: 9px 12px; font-size: 10px; font-weight: 700; letter-spacing: 0.04em; text-transform: uppercase; color: var(--text-muted); border-bottom: 1px solid var(--panel-border); background: var(--panel); position: sticky; top: 0; }
        .data-table td { padding: 12px; text-align: center; border-bottom: 1px solid var(--canvas-soft); }
        .chain-table tr.atm { background: var(--purple-dim); }
        .chain-table td.strike { font-weight: 800; }
        .chain-table td.ltp { font-weight: 700; }
        .name-cell { display: flex; align-items: center; gap: 6px; }
        .name { font-weight: 700; font-size: 13px; }
        .chip { background: var(--canvas-soft); border: 1px solid var(--panel-border); border-radius: 6px; padding: 2px 7px; font-size: 10px; font-weight: 700; color: var(--text-muted); }
        .chip.muted { color: var(--text-faint); }
        .chip.long { background: var(--gain-dim); border-color: rgba(14, 159, 110, 0.26); color: var(--gain); }
        .chip.short { background: var(--loss-dim); border-color: rgba(217, 45, 63, 0.26); color: var(--loss); }
        .gain { color: var(--gain); }
        .loss { color: var(--loss); }
        .pct { font-size: 11px; }
        .status.gain { color: var(--gain); }
        .status.muted { color: var(--text-faint); }
        .exit-btn { background: var(--loss-dim); color: var(--loss); border: 1px solid rgba(217, 45, 63, 0.26); border-radius: 8px; padding: 6px 14px; font-size: 11.5px; font-weight: 700; cursor: pointer; }
        .ghost-btn.danger { color: var(--loss); border-color: rgba(217, 45, 63, 0.26);
                            background: var(--loss-dim); }
        .ghost-btn.danger:hover:not(:disabled) { border-color: var(--loss); }
        .ghost-btn.roll { flex: none; color: var(--purple); background: var(--purple-dim);
                          border-color: rgba(var(--brand-rgb), 0.28); }
        .ghost-btn.roll:hover:not(:disabled) { border-color: var(--purple); }

        .rollbar { display: flex; align-items: center; gap: 16px; flex-wrap: wrap;
                   padding: 12px 16px; margin-bottom: 2px;
                   border-bottom: 1px solid var(--panel-border);
                   background: var(--panel-tint); }
        .rollbar-say { flex: 1 1 320px; min-width: 0; font-size: 12px; line-height: 1.55;
                       color: var(--text-muted); }
        .rollbar-say b { color: var(--text); font-weight: 650; }
        .linkish { background: none; border: 0; padding: 0 0 0 6px; cursor: pointer;
                   color: var(--purple); font: inherit; font-size: 11.5px;
                   text-decoration: underline; text-underline-offset: 2px; }
        .linkish:hover { opacity: 0.78; }

        .pickcell { width: 34px; text-align: center; padding-left: 4px; padding-right: 4px; }
        .pickcell input { width: 15px; height: 15px; accent-color: var(--purple);
                          cursor: pointer; vertical-align: middle; }
        tr.picked { background: var(--purple-dim); }
        .roll-btn { background: var(--purple-dim); color: var(--purple);
                    border: 1px solid rgba(var(--brand-rgb), 0.26); border-radius: 100px;
                    padding: 6px 12px; font-size: 11px; font-weight: 700;
                    white-space: nowrap; cursor: pointer; }
        .roll-btn:hover:not(:disabled) { border-color: var(--purple); }
        .roll-btn:disabled { opacity: 0.45; cursor: default; }
        .muted-cell { font-size: 11px; color: var(--text-faint); }
        .buy-chip { background: linear-gradient(145deg, var(--accent), var(--accent-hover)); color: #241404; font-weight: 700; font-size: 11px; border: none; border-radius: 7px; padding: 6px 10px; cursor: pointer; }
        .buy-chip.pe { background: linear-gradient(145deg, #003b75, #002142); color: #fff; }
        .chip-pair { display: flex; align-items: center; gap: 6px; justify-content: center; }
        .sell-chip { background: var(--loss-dim); color: var(--loss); border: 1px solid rgba(217, 45, 63, 0.3); font-weight: 700; font-size: 11px; border-radius: 7px; padding: 5px 10px; cursor: pointer; }
        .sell-chip:hover { background: rgba(217, 45, 63, 0.18); }
        .fut-buy-row { display: flex; align-items: center; gap: 14px; padding: 20px; }
        .fut-hint { font-size: 12px; color: var(--text-faint); }
        .movers-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 20px; padding: 16px 20px; }
        .movers-head { font-weight: 700; font-size: 12.5px; text-transform: uppercase; letter-spacing: 0.03em; color: var(--text-muted); margin-bottom: 8px; }
        .mover-row { display: grid; grid-template-columns: 1fr auto auto auto; gap: 10px; align-items: center; padding: 8px 0; border-bottom: 1px solid var(--canvas-soft); font-size: 12.5px; }
        .basket { display: flex; flex-direction: column; gap: 14px; padding: 6px 4px 10px; }
        .basket-legs { display: flex; flex-direction: column; gap: 8px; }
        .basket-leg { display: grid; grid-template-columns: auto 1fr auto auto auto auto; align-items: center; gap: 12px; padding: 9px 12px; background: var(--canvas-soft); border: 1px solid var(--panel-border); border-radius: 10px; font-size: 12.5px; }
        .basket-name { font-weight: 700; }
        .basket-exp { color: var(--text-faint); font-size: 11.5px; }
        .basket-ltp { font-variant-numeric: tabular-nums; }
        .lot-stepper { display: flex; align-items: center; gap: 8px; }
        .lot-stepper button { width: 26px; height: 26px; border-radius: 7px; border: 1px solid var(--panel-border); background: var(--panel); font-size: 16px; cursor: pointer; line-height: 1; }
        .lot-stepper span { min-width: 54px; text-align: center; font-weight: 600; }
        .leg-remove { background: none; border: none; color: var(--text-muted); font-size: 20px; line-height: 1; cursor: pointer; padding: 0 4px; }
        .basket-footer { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 14px; padding-top: 8px; border-top: 1px solid var(--panel-border); }
        .product-row { display: flex; gap: 6px; }
        .product-btn { background: var(--canvas-soft); border: 1px solid var(--panel-border); border-radius: 8px; padding: 8px 12px; font-size: 11.5px; font-weight: 600; color: var(--text-muted); cursor: pointer; }
        .product-btn.active { background: var(--purple-dim); border-color: rgba(var(--brand-rgb), 0.3); color: var(--purple); }
        .basket-metrics { display: flex; gap: 22px; }
        .metric { display: flex; flex-direction: column; gap: 2px; }
        .mlabel { font-size: 10px; text-transform: uppercase; letter-spacing: 0.04em; color: var(--text-muted); font-weight: 700; }
        .mval { font-size: 14px; font-weight: 700; font-variant-numeric: tabular-nums; }
        .basket-actions { display: flex; gap: 8px; }
        .basket-place { background: linear-gradient(145deg, var(--accent), var(--accent-hover)); color: #241404; font-weight: 700; font-size: 13px; border: none; border-radius: 10px; padding: 10px 18px; cursor: pointer; }
        .basket-place:disabled { opacity: 0.5; cursor: default; }
        .basket-warn { background: var(--loss-dim); border: 1px solid rgba(217, 45, 63, 0.26); border-radius: 8px; padding: 9px 11px; font-size: 11.5px; color: var(--loss); }
        @media (max-width: 720px) { .movers-grid { grid-template-columns: 1fr; } }
        @media (max-width: 640px) { .basket-leg { grid-template-columns: auto 1fr; row-gap: 8px; } .basket-footer { flex-direction: column; align-items: stretch; } .basket-metrics { justify-content: space-between; } }
      `}</style>
    </div>
  );
}

function OrderModal({ draft, accountId, onClose, onDone }: { draft: OrderDraft; accountId: string | null; onClose: () => void; onDone: (msg: string) => void }) {
  const [lotsInput, setLotsInput] = useState("1");
  const lots = Math.max(1, parseInt(lotsInput, 10) || 0);
  const [orderType, setOrderType] = useState<"MARKET" | "LIMIT">("MARKET");
  const [limitPrice, setLimitPrice] = useState<number>(draft.ltp || 0);
  const [productType, setProductType] = useState<FnoProductType>("INTRADAY");
  const [submitting, setSubmitting] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const label =
    draft.instrument_kind === "OPTION"
      ? `${draft.symbol} ${draft.expiry} ${draft.strike?.toLocaleString("en-IN")}${draft.option_type}`
      : `${draft.symbol} ${draft.expiry} FUT`;

  const submit = useCallback(async () => {
    if (!accountId) {
      setErr("Select or create an account first");
      return;
    }
    if (orderType === "LIMIT" && limitPrice <= 0) {
      setErr("Enter a limit price");
      return;
    }
    setSubmitting(true);
    setErr(null);
    try {
      const result = await placeFnoOrder({
        account_id: accountId,
        instrument_kind: draft.instrument_kind, symbol: draft.symbol, expiry: draft.expiry,
        strike: draft.strike, option_type: draft.option_type, transaction_type: draft.transaction_type,
        lots, order_type: orderType, product_type: productType, limit_price: orderType === "LIMIT" ? limitPrice : 0,
      });
      if (result.status === "PENDING") {
        onDone(`Limit order placed for ${lots} lot(s) of ${label} @ ${limitPrice} — will fill when price is hit`);
      } else {
        onDone(`${draft.transaction_type === "BUY" ? "Bought" : "Sold"} ${lots} lot(s) of ${label} @ ${inr(result.fill_price)} (${productType})`);
      }
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Order failed");
    } finally {
      setSubmitting(false);
    }
  }, [accountId, draft, lots, orderType, limitPrice, productType, label, onDone]);

  return (
    <div className="modal-scrim" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <div className="modal-head">
          <div className="modal-title">{draft.transaction_type === "BUY" ? "Buy" : "Sell"} {label}</div>
          <button className="modal-close" onClick={onClose}>&times;</button>
        </div>

        {draft.ltp > 0 && <div className="ltp-line">Live LTP (at click): <b>{inr(draft.ltp)}</b></div>}

        {draft.transaction_type === "SELL" && (
          <div className="sell-warn">
            Selling collects the premium but blocks <b>margin</b> — typically many times the premium, not the
            premium itself. If this opens a new short rather than closing a long, the downside is unlimited.
            Buying a further-OTM option of the same type as a hedge sharply lowers the margin blocked. Exiting a
            short buys it back.
          </div>
        )}

        <div className="field-row">
          <div className="field">
            <label>Lots</label>
            <input type="number" min={1} inputMode="numeric" value={lotsInput} onChange={(e) => setLotsInput(e.target.value)} onBlur={() => setLotsInput(String(lots))} />
          </div>
          <div className="field">
            <label>Order type</label>
            <select value={orderType} onChange={(e) => setOrderType(e.target.value as "MARKET" | "LIMIT")}>
              <option value="MARKET">Market</option>
              <option value="LIMIT">Limit</option>
            </select>
          </div>
        </div>

        {orderType === "LIMIT" && (
          <div className="field">
            <label>Limit price (₹)</label>
            <input type="number" min={0} step="0.05" value={limitPrice || ""} onChange={(e) => setLimitPrice(parseFloat(e.target.value) || 0)} />
          </div>
        )}

        <div className="field">
          <label>Product type</label>
          <div className="product-row">
            {PRODUCT_TYPES.map((pt) => (
              <button key={pt.id} className={productType === pt.id ? "product-btn active" : "product-btn"} onClick={() => setProductType(pt.id)}>
                {pt.label}
              </button>
            ))}
          </div>
        </div>

        {err && <div className="err">{err}</div>}

        <button className="submit-btn" onClick={submit} disabled={submitting}>
          {submitting ? "Placing order…" : `${draft.transaction_type === "BUY" ? "Buy" : "Sell"} ${lots} lot(s)`}
        </button>
      </div>

      <style jsx>{`
        .modal-scrim { position: fixed; inset: 0; background: rgba(0, 0, 0, 0.5); display: flex; align-items: flex-start; justify-content: center; z-index: 50; padding: 5vh 16px 16px; overflow-y: auto; }
        .modal { background: var(--panel); border: 1px solid var(--panel-border); border-radius: 16px; padding: 20px; width: 100%; max-width: 440px; display: flex; flex-direction: column; gap: 14px; }
        .modal-head { display: flex; justify-content: space-between; align-items: center; }
        .modal-title { font-family: var(--font-display); font-weight: 800; font-size: 16px; }
        .modal-close { background: none; border: none; font-size: 26px; line-height: 1; color: var(--text-muted); cursor: pointer; padding: 0 4px; }
        .field { display: flex; flex-direction: column; gap: 6px; }
        .field label { font-size: 11px; font-weight: 700; color: var(--text-muted); text-transform: uppercase; letter-spacing: 0.03em; }
        .field input, .field select { background: var(--canvas-soft); border: 1px solid var(--panel-border); border-radius: 9px; padding: 11px 12px; font-size: 16px; width: 100%; }
        .field-row { display: flex; gap: 12px; }
        .field-row .field { flex: 1; min-width: 0; }
        .product-row { display: flex; flex-wrap: wrap; gap: 6px; }
        .product-btn { background: var(--canvas-soft); border: 1px solid var(--panel-border); border-radius: 8px; padding: 8px 10px; font-size: 11.5px; font-weight: 600; color: var(--text-muted); cursor: pointer; }
        .product-btn.active { background: var(--purple-dim); border-color: rgba(var(--brand-rgb), 0.3); color: var(--purple); }
        .ltp-line { font-size: 12.5px; color: var(--text-muted); }
        .sell-warn { background: var(--loss-dim); border: 1px solid rgba(217, 45, 63, 0.26); border-radius: 8px; padding: 9px 11px; font-size: 11.5px; line-height: 1.5; color: var(--loss); }
        .err { color: var(--loss); font-size: 12px; }
        .submit-btn { background: linear-gradient(145deg, var(--accent), var(--accent-hover)); color: #241404; font-weight: 700; font-size: 13.5px; border: none; border-radius: 10px; padding: 12px; cursor: pointer; }
        .submit-btn:disabled { opacity: 0.55; cursor: default; }
      `}</style>
    </div>
  );
}

const QUICK_BALANCES: { label: string; value: number }[] = [
  { label: "₹10 L", value: 1000000 },
  { label: "₹50 L", value: 5000000 },
  { label: "₹1 Cr", value: 10000000 },
  { label: "₹5 Cr", value: 50000000 },
];

function AccountModal({
  mode, initialName, initialCapital, onClose, onSubmit,
}: {
  mode: "create" | "edit";
  initialName?: string;
  initialCapital?: number;
  onClose: () => void;
  onSubmit: (changes: { name?: string; initialCapital?: number }) => Promise<void> | void;
}) {
  const [name, setName] = useState(initialName ?? "");
  const [balanceInput, setBalanceInput] = useState(String(initialCapital ?? 10000000));
  const [submitting, setSubmitting] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const balance = Math.round(parseFloat(balanceInput) || 0);
  const isEdit = mode === "edit";

  const submit = useCallback(async () => {
    if (!name.trim()) {
      setErr("Enter an account name");
      return;
    }
    if (balance <= 0) {
      setErr("Balance must be a positive amount");
      return;
    }
    setSubmitting(true);
    setErr(null);
    try {
      await onSubmit({ name: name.trim(), initialCapital: balance });
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed");
      setSubmitting(false);
    }
  }, [name, balance, onSubmit]);

  return (
    <div className="modal-scrim" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <div className="modal-head">
          <div className="modal-title">{isEdit ? "Edit account" : "New account"}</div>
          <button className="modal-close" onClick={onClose}>&times;</button>
        </div>

        <div className="field">
          <label>Account name</label>
          <input value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Swing Trading" autoFocus />
        </div>

        <div className="field">
          <label>{isEdit ? "Account balance (₹)" : "Starting balance (₹)"}</label>
          <input type="number" min={0} step="1" inputMode="numeric" value={balanceInput} onChange={(e) => setBalanceInput(e.target.value)} />
          <div className="balance-line">= <b>{balance.toLocaleString("en-IN")}</b> {isEdit ? "base capital" : "paper capital"}</div>
          <div className="quick-row">
            {QUICK_BALANCES.map((q) => (
              <button key={q.value} className={balance === q.value ? "quick-btn active" : "quick-btn"} onClick={() => setBalanceInput(String(q.value))}>
                {q.label}
              </button>
            ))}
          </div>
          {isEdit && (
            <div className="edit-note">
              Changing the balance only moves the base capital pool. Your open positions and realized/unrealized
              P&amp;L are untouched — available cash simply re-derives from the new base.
            </div>
          )}
        </div>

        {err && <div className="err">{err}</div>}

        <button className="submit-btn" onClick={submit} disabled={submitting}>
          {submitting ? "Saving…" : isEdit ? "Save changes" : "Create account"}
        </button>
      </div>

      <style jsx>{`
        .modal-scrim { position: fixed; inset: 0; background: rgba(0, 0, 0, 0.5); display: flex; align-items: flex-start; justify-content: center; z-index: 50; padding: 8vh 16px 16px; overflow-y: auto; }
        .modal { background: var(--panel); border: 1px solid var(--panel-border); border-radius: 16px; padding: 20px; width: 100%; max-width: 420px; display: flex; flex-direction: column; gap: 14px; }
        .modal-head { display: flex; justify-content: space-between; align-items: center; }
        .modal-title { font-family: var(--font-display); font-weight: 800; font-size: 16px; }
        .modal-close { background: none; border: none; font-size: 26px; line-height: 1; color: var(--text-muted); cursor: pointer; padding: 0 4px; }
        .field { display: flex; flex-direction: column; gap: 6px; }
        .field label { font-size: 11px; font-weight: 700; color: var(--text-muted); text-transform: uppercase; letter-spacing: 0.03em; }
        .field input { background: var(--canvas-soft); border: 1px solid var(--panel-border); border-radius: 9px; padding: 11px 12px; font-size: 16px; width: 100%; }
        .balance-line { font-size: 12.5px; color: var(--text-muted); font-variant-numeric: tabular-nums; }
        .quick-row { display: flex; flex-wrap: wrap; gap: 6px; }
        .quick-btn { background: var(--canvas-soft); border: 1px solid var(--panel-border); border-radius: 8px; padding: 7px 12px; font-size: 12px; font-weight: 600; color: var(--text-muted); cursor: pointer; }
        .quick-btn.active { background: var(--purple-dim); border-color: rgba(var(--brand-rgb), 0.3); color: var(--purple); }
        .edit-note { font-size: 11.5px; line-height: 1.5; color: var(--text-faint); background: var(--canvas-soft); border: 1px solid var(--panel-border); border-radius: 8px; padding: 9px 11px; }
        .err { color: var(--loss); font-size: 12px; }
        .submit-btn { background: linear-gradient(145deg, var(--accent), var(--accent-hover)); color: #241404; font-weight: 700; font-size: 13.5px; border: none; border-radius: 10px; padding: 12px; cursor: pointer; }
        .submit-btn:disabled { opacity: 0.55; cursor: default; }
      `}</style>
    </div>
  );
}
