"use client";

// 25 Dec 2026, night (the owner: "I want to select the strategies in the table ... overall, all strategies combined, a few
// days are in loss and a few in profit; when I select a few strategies I want to see the trades data, combined view, and the
// equity curve only for the selected strategies, so I can check which strategies are making most of the money in combined;
// do this for the Delta Exchange Live Trading module"). Every strategies table of the module gets a tick box as its first
// column (SelHead, SelBox), a line above the table that ticks a group in one click (ComboTools), and, while something is
// ticked, a bar that stays on screen with the ticked ones' total, small equity curve and win and loss days (ComboBar).
// "See them together" opens the combined view over the page: their equity curve, which of them makes the money (untick one
// there and everything follows), the same figures beside every strategy of the tab, the daily boxes and the calendar, the
// days, and every real trade of theirs in one list. READ ONLY: nothing here can switch, size, close or delete anything (the
// red "Select several to delete" of the same tables is apart, and only one of the two shows its boxes at a time).
// The figures are combine.ts's; the only new reads are the ticked strategies' trades (the route View all details uses).
// 1 Jan 2027: Delta Live Telegram Trading's two desks have the same view; there the rows are Telegram channels (`tg`).
import { memo, useCallback, useDeferredValue, useEffect, useLayoutEffect, useMemo, useReducer, useRef, useState, useSyncExternalStore,
  type RefObject } from "react";
import { createPortal } from "react-dom";
import { bookLabel, isTg, ist, spct, tone, usd } from "../premium-strategies/LiveDelta";
import { DayBlock, DayCalendar } from "../premium-strategies/dailyStrip";
import { EquitySpark } from "../premium-strategies/EquitySpark";
import { loadRealRows, type RealTrade } from "../premium-strategies/deltaDays";
import { REASON_LABEL } from "../premium-strategies/dailyPnl";
import { day, dollars, price } from "../premium-strategies/format";
import EquityCurve, { DELTA_KIND, type EqKind, type EqSeries } from "./EquityCurve";
import { byNet, dayRows, sumOf, timedOf, tradesOf, type ComboItem, type ComboSum, type ComboTrade, type Prods } from "./combine";

// ── what is ticked ─────────────────────────────────────────────────────────────────────────────────────────────────────
// Kept outside React's tree, one set for each table: a tick redraws its own box and the bar, never the table (385 rows on
// the gold desk). It stays when the tab is left, and in this browser for the next visit.
export type SelStore = { get: () => ReadonlySet<string>; set: (ids: Iterable<string>) => void; flip: (id: string, on: boolean) => void;
  sub: (cb: () => void) => () => void };
const NONE: ReadonlySet<string> = new Set();
const none = () => NONE;
const KEPT = "delta-live:selected:";
const stores = new Map<string, SelStore>();
export function selStore(name: string): SelStore {
  const had = stores.get(name);
  if (had) return had;
  let cur = NONE, read = false;
  const subs = new Set<() => void>();
  const get = () => {
    if (!read && typeof window !== "undefined") {
      read = true;
      try {
        const xs: unknown = JSON.parse(window.localStorage.getItem(KEPT + name) ?? "[]");
        if (Array.isArray(xs) && xs.length) cur = new Set(xs.filter((x): x is string => typeof x === "string"));
      } catch { /* nothing kept, or no storage */ }
    }
    return cur;
  };
  const set = (ids: Iterable<string>) => {
    get();
    cur = new Set(ids);
    try {
      if (cur.size) window.localStorage.setItem(KEPT + name, JSON.stringify([...cur]));
      else window.localStorage.removeItem(KEPT + name);
    } catch { /* no storage: kept until the page is closed */ }
    subs.forEach((f) => f());
  };
  const store: SelStore = { get, set,
    flip: (id, on) => { const n = new Set(get()); if (on) n.add(id); else n.delete(id); set(n); },
    sub: (cb) => { subs.add(cb); return () => { subs.delete(cb); }; } };
  stores.set(name, store);
  return store;
}
const useSel = (store: SelStore) => useSyncExternalStore(store.sub, store.get, none);

/** The ids of the rows the reader sees: the filters over a table and on its columns (LeaderboardTools) hide rows in the page
 *  only, by this mark. The mark is read, not where the row is on screen: that would lay out the whole table again. */
const shownIds = (table: HTMLTableElement | null) => [...new Set(Array.from(
  table?.querySelectorAll<HTMLElement>("tr[data-sel]:not([data-lbf-hide])") ?? [], (tr) => tr.dataset.sel ?? ""))].filter(Boolean);

/** A row's tick box. It marks its own row while ticked (data-sel-on, for the row's tint): the table need not draw again, and
 *  a rule on that mark costs nothing on 385 rows, where one on the box inside (:has) is worked out at every change. */
export const SelBox = memo(function SelBox({ store, id, label }: { store: SelStore; id: string; label: string }) {
  const on = useSyncExternalStore(store.sub, () => store.get().has(id), () => false);
  const box = useRef<HTMLLabelElement>(null);
  useLayoutEffect(() => {
    const row = on ? box.current?.closest("tr") : null;
    row?.setAttribute("data-sel-on", "");
    return () => row?.removeAttribute("data-sel-on");
  }, [on]);
  return (
    <label className="cmb-box" ref={box} title="Tick to see it together with the others you tick">
      <input type="checkbox" checked={on} aria-label={`Select ${label} for the combined view`} onChange={(e) => store.flip(id, e.target.checked)} />
    </label>
  );
});

/** The column's head: ticks (or unticks) every row the table shows, and shows whether all of those are ticked. The filters
 *  hide rows in the page only, so the rows shown are read from it: after a tick, and when a filter hides or brings back
 *  rows. Its mark tells the app-wide sorter that this column does not sort (a click there would sort by nothing), and the
 *  filter bar passes over a head without a name. */
export function SelHead({ store, table, tg = false }: { store: SelStore; table: RefObject<HTMLTableElement | null>; tg?: boolean }) {
  const sel = useSel(store);
  const box = useRef<HTMLInputElement>(null);
  const [mark, setMark] = useState<"none" | "some" | "all">("none");
  useEffect(() => {
    const look = () => {
      const shown = shownIds(table.current), cur = store.get(), n = shown.filter((x) => cur.has(x)).length;
      setMark(!n ? "none" : n === shown.length ? "all" : "some");
    };
    look();
    if (!table.current) return;
    let frame = 0;
    const watch = new MutationObserver(() => { if (!frame) frame = requestAnimationFrame(() => { frame = 0; look(); }); });
    watch.observe(table.current, { subtree: true, childList: true, attributes: true, attributeFilter: ["data-lbf-hide"] });
    return () => { watch.disconnect(); cancelAnimationFrame(frame); };
  }, [sel, store, table]);
  useEffect(() => { if (box.current) box.current.indeterminate = mark === "some"; }, [mark]);
  const flip = () => {
    const shown = shownIds(table.current);
    const cur = store.get();
    if (shown.length && shown.every((x) => cur.has(x))) { const off = new Set(shown); store.set([...cur].filter((x) => !off.has(x))); }
    else store.set([...cur, ...shown]);
  };
  return (
    <>
      <span className="cmb-nosort" data-sort-mark="" aria-hidden="true" />
      <label className="cmb-box" title={`Tick every ${tg ? "channel" : "strategy"} the table shows now, with its filters`}>
        <input ref={box} type="checkbox" checked={mark === "all"} aria-label={`Select every ${tg ? "channel" : "strategy"} shown for the combined view`} onChange={flip} />
      </label>
    </>
  );
}

const plural = (n: number, w: string, ws = `${w}s`) => `${n.toLocaleString("en-US")} ${n === 1 ? w : ws}`;
const strategies = (n: number, tg = false) => (tg ? plural(n, "channel") : plural(n, "strategy", "strategies"));
const rate = (w: number, n: number) => (n ? `${((100 * w) / n).toFixed(1)}%` : "—");

/** The line above the table: what ticking does, and a group ticked in one click, of the rows the table shows now. */
export function ComboTools({ store, table, items, tg = false }: { store: SelStore; table: RefObject<HTMLTableElement | null>; items: ComboItem[]; tg?: boolean }) {
  const all = tg ? "channels" : "strategies";
  const [empty, setEmpty] = useState(false);
  const pick = (of: (xs: ComboItem[]) => ComboItem[]) => {
    const shown = new Set(shownIds(table.current));
    const ids = of(items.filter((x) => shown.has(x.id))).map((x) => x.id);
    setEmpty(!ids.length);
    if (ids.length) store.set(ids);             // nothing fits: what is ticked stays as it is, and the line says so
  };
  const top = (n: number) => () => pick((xs) => xs.filter((x) => x.res?.trades).sort(byNet).slice(0, n));
  return (
    <div className="cmb-tools">
      <span className="cmb-tools-t"><b>{`See ${all} together`}</b>
        <span role="status">{empty ? ` None of the ${all} shown fits that.` : " Tick them in the first column: their days, equity curve and trades are added up, only theirs."}</span></span>
      <span className="cmb-quick" role="group" aria-label={`Tick a group of the ${all} shown`}>
        <button type="button" className="cmb-chip" onClick={top(5)} title="The 5 with the most net profit so far, of the rows the table shows now">Top 5 by profit</button>
        <button type="button" className="cmb-chip" onClick={top(10)} title="The 10 with the most net profit so far, of the rows the table shows now">Top 10 by profit</button>
        <button type="button" className="cmb-chip" onClick={() => pick((xs) => xs.filter((x) => (x.res?.trades ?? 0) > 0 && (x.res?.net_usd ?? 0) > 0))}
          title="Every one with a net profit so far, of the rows the table shows now">All in profit</button>
        <button type="button" className="cmb-chip" onClick={() => pick((xs) => xs.filter((x) => x.on))}
          title="Every one switched ON, of the rows the table shows now">All switched ON</button>
      </span>
    </div>
  );
}

/** The bar under the table, on screen while something is ticked, and the combined view it opens. */
export function ComboBar({ store, table, items, prods, tab, wait = false, hidden = false, tg = false }: {
  /** the rows are Telegram channels (1 Jan 2027) */
  tg?: boolean;
  store: SelStore;
  table: RefObject<HTMLTableElement | null>;
  /** every strategy of the table, each once */
  items: ComboItem[];
  prods: Prods;
  /** the table's name, for the view's heading */
  tab: string;
  /** the strategies' days are still being read */
  wait?: boolean;
  /** the table's red "select to delete" boxes are out: one kind of tick at a time */
  hidden?: boolean;
}) {
  const sel = useSel(store);
  const [open, setOpen] = useState(false);
  const opener = useRef<HTMLButtonElement>(null);
  const close = useCallback(() => { setOpen(false); opener.current?.focus({ preventScroll: true }); }, []);
  const show = useCallback(() => setOpen(true), []);
  const picked = useMemo(() => items.filter((x) => sel.has(x.id)).sort(byNet), [items, sel]);
  const sum = useMemo(() => sumOf(picked), [picked]);
  const n = picked.length;
  return (
    <>
      <ComboStyles />
      {n > 0 && !hidden ? (
        <div className="cmb-bar" role="region" aria-label={`The selected ${tg ? "channels" : "strategies"} together`}>
          <div className="cmb-bar-t">
            <b role="status">{`${strategies(n, tg)} selected`}</b>
            <span>{picked.map((x) => x.acct).join(", ")}</span>
          </div>
          <div className="cmb-bar-f">
            {sum.trades ? (
              <>
                {sum.days.length ? (
                  <EquitySpark id="selection" label={`${strategies(n, tg)} together`} days={sum.days} money={dollars} onOpen={show}
                    start={sum.startedAt ? new Date((sum.startedAt + 19800) * 1000).toISOString().slice(0, 10) : null} />
                ) : null}
                <span className="cmb-bar-n">
                  <span><b>{sum.trades.toLocaleString("en-US")}</b>{` closed real trade${sum.trades === 1 ? "" : "s"}, ${rate(sum.wins, sum.trades)} won`}</span>
                  <span>{wait ? "reading their days…" : (
                    <><b className="gain">{sum.up}</b>{` win day${sum.up === 1 ? "" : "s"} · `}<b className="loss">{sum.down}</b>{` loss day${sum.down === 1 ? "" : "s"}`}</>
                  )}</span>
                </span>
              </>
            ) : <span className="cmb-dim">No closed real trade yet.</span>}
          </div>
          <div className="cmb-bar-b">
            <button type="button" className="cmb-chip cmb-bar-all" onClick={() => store.set([...store.get(), ...shownIds(table.current)])}
              title={`Every ${tg ? "channel" : "strategy"} the table shows now, with its filters`}>Select all shown</button>
            <button type="button" className="cmb-chip" onClick={() => store.set([])}>Clear</button>
            <button type="button" ref={opener} className="cmb-go" onClick={show}>See them together</button>
          </div>
        </div>
      ) : null}
      {open && typeof document !== "undefined"
        ? createPortal(<ComboView store={store} items={items} prods={prods} tab={tab} wait={wait} tg={tg} onClose={close} />, document.body) : null}
    </>
  );
}

// ── their trades ───────────────────────────────────────────────────────────────────────────────────────────────────────
// One strategy's trades a request, as View all details asks for them. The server answers with its trades on every book of
// the asked book's Delta account that lists it, and adds up the asked book's whole record each time (8,000 trades on the gold
// desk), on the loop that also runs the desks: so the smallest main-account book is asked, two requests at a time, and a
// big selection is read only when the owner asks for it. A strategy is read again once it has closed a trade since.
const SUB_ACCOUNTS = new Set(["premium_crypto_desk", "premium_gold_desk"]);
const SMALL_BOOK = "premium_set01";
const own = (k: string) => SUB_ACCOUNTS.has(k) || isTg(k);    // a desk whose trades are asked from itself
const askOf = (x: ComboItem) => (own(x.desk) ? x.desk : SMALL_BOOK);
const PARALLEL = 2;
const AUTO = 40;               // up to this many ticked strategies' trades are read at once; more, with the button
const read = new Map<string, { n: number; rows: RealTrade[] }>();
const cacheKey = (x: ComboItem) => `${own(x.desk) ? x.desk : "main"}|${x.key}`;

async function rowsOf(ask: string, desk: string, key: string): Promise<RealTrade[]> {
  try { return await loadRealRows(ask, key); } catch { /* a dropped connection, a busy server, a book that is gone */ }
  await new Promise((r) => window.setTimeout(r, 2000));
  return loadRealRows(desk, key);                       // once more, of the strategy's own desk; then "Try again" is shown
}

/** The strategies' real trades. `rows` holds what is read; `left` how many are still to read; `failed` how many the server
 *  did not answer for. Nothing is asked while `go` is false. */
function useTrades(items: ComboItem[], go: boolean): { rows: ReadonlyMap<string, RealTrade[]>; left: number; failed: number;
  again: () => void } {
  const [turn, bump] = useReducer((x: number) => x + 1, 0);
  const [tryN, again] = useReducer((x: number) => x + 1, 0);
  const [failed, setFailed] = useState(0);
  const want = items.filter((x) => (x.res?.trades ?? 0) > 0);
  const sig = JSON.stringify(want.map((x) => [cacheKey(x), x.res?.trades ?? 0, askOf(x), x.desk, x.key]));
  useEffect(() => {
    if (!go) return;
    let live = true, bad = 0, timer = 0;
    const todo = (JSON.parse(sig) as [string, number, string, string, string][]).filter(([c, n]) => read.get(c)?.n !== n);
    setFailed(0);
    if (!todo.length) return;
    const soon = () => { if (!timer) timer = window.setTimeout(() => { timer = 0; if (live) bump(); }, 250); };
    let at = 0, done = 0;
    const work = async () => {
      while (live && at < todo.length) {
        const [c, n, ask, desk, key] = todo[at];
        at += 1;
        try { read.set(c, { n, rows: await rowsOf(ask, desk, key) }); } catch { bad += 1; }
        done += 1;
        if (!live) return;
        if (done === todo.length) { setFailed(bad); bump(); } else soon();
      }
    };
    for (let i = 0; i < PARALLEL; i += 1) void work();
    return () => { live = false; if (timer) window.clearTimeout(timer); };
  }, [sig, go, tryN]);
  return useMemo(() => {
    const rows = new Map<string, RealTrade[]>();
    let left = 0;
    for (const x of want) { const hit = read.get(cacheKey(x)); if (hit) rows.set(x.id, hit.rows); else left += 1; }
    return { rows, left, failed, again };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `sig` names what `want` holds, `turn` that more was read
  }, [sig, turn, failed]);
}

// ── the combined view ──────────────────────────────────────────────────────────────────────────────────────────────────
/** Why a trade closed, in a word or two; the desk's own words are in the cell's tooltip. */
function whyOf(r: string | null): string {
  if (!r) return "—";
  if (/^venue stop|^stop reached/.test(r)) return "Stop";
  if (/^venue target|^target reached/.test(r)) return "Target";
  if (/^the price jumped past its stop/.test(r)) return "Stop (price jumped past it)";
  const m = /^paper exit: (\w+)/.exec(r);
  if (m) return REASON_LABEL[m[1]] ?? (m[1] === "max_hold" ? "Longest hold reached" : m[1].replace(/_/g, " "));
  if (/^flattened by the owner|^closed by the owner/.test(r)) return "Closed by you";
  if (/^closed on Delta outside/.test(r)) return "Closed on Delta itself";
  if (/^stop or target refused/.test(r)) return "Stop or target refused";
  if (/^its stop was cancelled/.test(r)) return "Its stop was cancelled on Delta";
  return r.length > 40 ? `${r.slice(0, 38).trimEnd()}…` : r;
}

/** A strategy's net P&L as a bar from the zero line, all on one scale. */
function NetBar({ v, lo, hi }: { v: number; lo: number; hi: number }) {
  const span = hi - lo || 1, zero = (100 * -lo) / span, w = (100 * Math.abs(v)) / span;
  return (
    <span className="cmb-track" aria-hidden="true">
      {v ? <i className={`cmb-fill ${v > 0 ? "up" : "down"}`} style={v > 0 ? { left: `${zero}%`, width: `${w}%` } : { right: `${100 - zero}%`, width: `${w}%` }} /> : null}
      <i className="cmb-zero" style={{ left: `${zero}%` }} />
    </span>
  );
}

const shortHash = (xs: string[]) => {
  let h = 0;
  for (const x of xs) for (let i = 0; i <= x.length; i += 1) h = (h * 31 + (x.charCodeAt(i) || 7)) | 0;
  return (h >>> 0).toString(36);
};

function ComboView({ store, items, prods, tab, wait, tg, onClose }: { store: SelStore; items: ComboItem[]; prods: Prods; tab: string;
  wait: boolean; tg: boolean; onClose: () => void }) {
  const one = tg ? "channel" : "strategy", many = tg ? "channels" : "strategies";
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const k = (e: globalThis.KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", k);
    box.current?.focus({ preventScroll: true });
    return () => window.removeEventListener("keydown", k);
  }, [onClose]);
  // what was ticked when the view opened stays listed, so one unticked here can be ticked again
  const [opened] = useState(() => store.get());
  const ticks = useSel(store);
  const sel = useDeferredValue(ticks);                    // a tick answers at once; the figures follow
  const listed = useMemo(() => items.filter((x) => opened.has(x.id)).sort(byNet), [items, opened]);
  const picked = useMemo(() => listed.filter((x) => sel.has(x.id)), [listed, sel]);
  const sum = useMemo(() => sumOf(picked), [picked]);
  const all = useMemo(() => sumOf(items), [items]);
  const [big, setBig] = useState(false);                  // a big selection's trades, once the owner asks
  const trades = useTrades(listed, listed.length <= AUTO || big);
  const ready = trades.left === 0;
  const list = useMemo(() => (ready ? tradesOf(picked, trades.rows, prods) : []), [ready, picked, trades.rows, prods]);
  const timed = useMemo(() => (ready && sum.trades ? timedOf(list, sum.net, Date.now() / 1000) : null), [ready, list, sum]);
  const n = picked.length;
  const them = n === 1 ? `this ${one}` : `these ${n} ${many}`;
  const cap = timed && timed.peak > 0 ? timed.peak : undefined;
  const capText = `the most margin ${them} held at one time${n === 1 ? "" : " together"} (${usd(cap ?? null)})`;
  const kind = useMemo<EqKind>(() => ({ ...DELTA_KIND, returnTip: (b) => (b
    ? `Net P&L ÷ ${usd(b)}, the most margin held at one time.` : "Worked out from their trades, once those are read.") }), []);
  const series = useMemo<EqSeries[]>(() => [
    { key: `sel:${shortHash(picked.map((x) => x.id))}`, label: n === 1 ? `${picked[0].acct} · ${picked[0].product}` : `All ${n} selected`, days: sum.days,
      openUsd: sum.openUsd, openN: sum.openN, startedAt: sum.startedAt, stats: sum.trades ? { net: sum.net, trades: sum.trades, wins: sum.wins,
        maxDd: timed?.maxDd ?? null, returnPct: timed?.returnPct ?? null, basisUsd: cap ?? null } : null },
    ...(n > 1 ? [...picked].sort((a, b) => a.acct.localeCompare(b.acct, "en", { numeric: true })).map((x): EqSeries => ({
      key: x.id, label: `${x.acct} · ${x.product}${x.where ? ` · ${x.where}` : ""}`, days: x.days, openUsd: x.open.reduce((a, t) => a + (t.unrealised_usd ?? 0), 0), openN: x.open.length,
      startedAt: x.res?.first_at ?? null, stats: x.res ? { net: x.res.net_usd, trades: x.res.trades, wins: x.res.wins, maxDd: x.res.max_dd_usd,
        returnPct: x.res.return_pct, basisUsd: x.res.peak_margin_usd || null } : null })) : []),
  ], [picked, n, sum, timed, cap]);
  const rows = useMemo(() => dayRows(picked, sum.days).reverse(), [picked, sum]);
  const best = picked.find((x) => (x.res?.trades ?? 0) > 0 && (x.res?.net_usd ?? 0) > 0) ?? null;
  const worst = [...picked].reverse().find((x) => (x.res?.trades ?? 0) > 0 && (x.res?.net_usd ?? 0) < 0) ?? null;

  return (
    <div className="cmb-back" data-lbf-off="" onClick={onClose} role="presentation">
      <div className="cmb-view" ref={box} tabIndex={-1} role="dialog" aria-modal="true" aria-label={`${strategies(n, tg)} together`}
        onClick={(e) => e.stopPropagation()}>
        <header className="cmb-head">
          <h3>{n ? `${strategies(n, tg)} together` : `No ${one} ticked`}</h3>
          <button type="button" className="cmb-chip" onClick={onClose}>Close</button>
        </header>
        <p className="cmb-sub">{`${tab} · real money on Delta Exchange, after Delta's fees · only the ${many} you ticked`}</p>

        {n && sum.trades ? (
          <p className="cmb-lead">
            {n === 1 ? "It made " : "Together they made "}<b className={tone(sum.net)}>{usd(sum.net, true)}</b>
            {` from ${plural(sum.trades, "closed real trade")}, with `}
            <b className="gain">{plural(sum.up, "win day")}</b>{" and "}<b className="loss">{plural(sum.down, "loss day")}</b>
            {sum.flat ? ` (${sum.flat} flat).` : "."}
            {n > 1 && best ? <>{" The most came from "}<b>{best.acct}</b>{" ("}<b className="gain">{usd(best.res!.net_usd, true)}</b>{")"}</> : null}
            {n > 1 && best && worst ? <>{"; "}<b>{worst.acct}</b>{" lost the most ("}<b className="loss">{usd(worst.res!.net_usd, true)}</b>{")."}</>
              : n > 1 && best ? "; none of them lost money."
                : n > 1 && worst ? <>{" None of them made money; "}<b>{worst.acct}</b>{" lost the most ("}<b className="loss">{usd(worst.res!.net_usd, true)}</b>{")."}</> : null}
          </p>
        ) : null}

        <div className="cmb-two">
          <div className="cmb-curve">
            {n ? (
              <EquityCurve title={`Equity · ${n === 1 ? picked[0].acct : `${n} ${many} together`}`} series={series} kind={kind} wait={wait}
                plotNote={`Cumulative net P&L of ${them} only (USD)`} basis={`the closed real trades of ${them} only`} />
            ) : <p className="cmb-none">{`Tick at least one ${one} in the list to see its curve, days and trades.`}</p>}
          </div>
          <div className="cmb-side"><WhoPays listed={listed} ticks={ticks} net={sum.net} store={store} /></div>
        </div>

        {n ? (
          <>
            {n < all.n ? <Beside sum={sum} all={all} head={tg ? "Channels" : "Strategies"} /> : null}
            {sum.days.length ? (
              <div className="cmb-two cmb-days">
                <section className="cmb-card">
                  <DayBlock days={sum.days} capital={cap} money={dollars}
                    note={`${n === 1 ? `this ${one}` : `the ${n} ${many} together`}: one box per IST day a real trade closed, net of Delta's fees; hover a box for its day`} />
                  <div className="cmb-cal"><DayCalendar days={sum.days} capital={cap} money={dollars} basis={capText} /></div>
                </section>
                <DayTable rows={rows} cap={cap} many={n > 1} />
              </div>
            ) : wait ? <p className="cmb-none">Reading their days…</p> : null}
            {ready ? <TradeList trades={list} tg={tg} />
              : (
                <section className="cmb-card cmb-wait" role="status">
                  <h4>Their real trades in one list</h4>
                  {listed.length > AUTO && !big ? (
                    <>
                      <p>{`${plural(sum.trades, "closed trade")} of ${strategies(n, tg)}. So many are read only when you ask, to keep the trading server free. The return and the drawdown trade by trade come with them.`}</p>
                      <button type="button" className="cmb-go" onClick={() => setBig(true)}>Read their trades</button>
                    </>
                  ) : trades.failed ? (
                    <>
                      <p>{`The trades of ${strategies(trades.failed, tg)} could not be read just now.`}</p>
                      <button type="button" className="cmb-chip" onClick={trades.again}>Try again</button>
                    </>
                  ) : <p>{`Reading their trades: ${strategies(trades.left, tg)} to go…`}</p>}
                </section>
              )}
            <p className="cmb-foot">
              {"Every figure is counted as the desk's own boxes count it: closed real trades, after Delta's fees, on the IST day they closed. "
                + (tg ? "" : "A strategy on two books of the main account is counted once. ") + `Return % is the net P&L ÷ the most margin the ticked ${many} held at one time. `
                + "These are past results: picking the past winners always looks better than what follows."}
            </p>
          </>
        ) : null}
      </div>
    </div>
  );
}

/** Which of them makes the money: each one's net P&L as a bar from the same zero line, the most first, with a tick to leave
 *  it out or bring it back. */
function WhoPays({ listed, ticks, net, store }: { listed: ComboItem[]; ticks: ReadonlySet<string>; net: number; store: SelStore }) {
  const nets = listed.map((x) => x.res?.net_usd ?? 0);
  const lo = Math.min(0, ...nets), hi = Math.max(0, ...nets);
  const inList = new Set(listed.map((x) => x.id));
  // the ticks of strategies this view does not list (none today) are never touched
  const keep = (ids: string[]) => store.set([...[...store.get()].filter((x) => !inList.has(x)), ...ids]);
  return (
    <section className="cmb-card cmb-who">
      <div className="cmb-who-h">
        <h4>Which ones make the money</h4>
        <span className="cmb-quick">
          <button type="button" className="cmb-chip" onClick={() => keep(listed.map((x) => x.id))}>{`All ${listed.length}`}</button>
          <button type="button" className="cmb-chip" onClick={() => keep(listed.filter((x) => (x.res?.net_usd ?? 0) > 0).map((x) => x.id))}>Only in profit</button>
        </span>
      </div>
      <p className="cmb-dim">Untick one to leave it out: everything here follows.</p>
      <ul>
        {listed.map((x) => {
          const r = x.res, on = ticks.has(x.id), up = x.days.filter((d) => d.pnl > 0).length, down = x.days.filter((d) => d.pnl < 0).length;
          const other = on ? net - (r?.net_usd ?? 0) : net + (r?.net_usd ?? 0);
          return (
            <li key={x.id} className={on ? "" : "off"}>
              <label>
                <input type="checkbox" checked={on} onChange={(e) => store.flip(x.id, e.target.checked)} />
                <span className="cmb-who-n" title={x.name}><b>{x.acct}</b> <i>{x.product}</i>{x.where ? <i>{` · ${x.where}`}</i> : null}</span>
                <b className={`cmb-who-v ${r?.trades ? tone(r.net_usd) : ""}`}>{r?.trades ? usd(r.net_usd, true) : "—"}</b>
                <NetBar v={r?.trades ? r.net_usd : 0} lo={lo} hi={hi} />
                {r?.trades ? (
                  <span className="cmb-who-s">
                    <span>{`${plural(r.trades, "trade")}, ${rate(r.wins, r.trades)} won`}</span>
                    <span>{`${plural(up, "win day")}, ${plural(down, "loss day")}`}</span>
                    {listed.length > 1 ? <span>{`Total ${on ? "without" : "with"} it: ${usd(other, true)}`}</span> : null}
                  </span>
                ) : <span className="cmb-who-s">No closed real trade yet</span>}
              </label>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

/** The ticked ones' figures beside those of every strategy of the tab. */
function Beside({ sum, all, head }: { sum: ComboSum; all: ComboSum; head: string }) {
  const line = (k: string, s: ComboSum, cls: string) => {
    const d = s.days.length;
    return (
      <tr className={cls}>
        <th scope="row">{k}</th>
        <td className={tone(s.net)}>{s.trades ? usd(s.net, true) : "—"}</td>
        <td>{s.trades.toLocaleString("en-US")}</td>
        <td>{rate(s.wins, s.trades)}</td>
        <td className="gain">{s.up}</td>
        <td className="loss">{s.down}</td>
        <td>{d ? `${((100 * s.up) / d).toFixed(0)}%` : "—"}</td>
        <td className={d ? tone(s.net) : ""}>{d ? usd(s.net / d, true) : "—"}</td>
        <td className={tone(s.best?.pnl)}>{s.best ? usd(s.best.pnl, true) : "—"}</td>
        <td className={tone(s.worst?.pnl)}>{s.worst ? usd(s.worst.pnl, true) : "—"}</td>
        <td className={tone(s.fall)}>{d ? usd(s.fall, true) : "—"}</td>
      </tr>
    );
  };
  return (
    <section className="cmb-card">
      <h4>{`The ${sum.n} ticked, beside all ${all.n} of this tab`}</h4>
      <div className="cmb-x">
        <table className="cmb-t cmb-t-two">
          <thead><tr>{[head, "Net P&L", "Trades", "Trades won", "Win days", "Loss days", "Days won", "A trading day", "Best day", "Worst day", "Deepest fall"].map((k) => (
            <th key={k} title={k === "Deepest fall" ? "The deepest fall of the running total from its peak, at day ends" : k === "A trading day" ? "Net P&L ÷ the days a trade closed" : undefined}>
              {k}<span data-sort-mark="" hidden /></th>))}</tr></thead>
          <tbody>
            {line(`${sum.n} ticked`, sum, "on")}
            {line(`All ${all.n}`, all, "")}
          </tbody>
        </table>
      </div>
    </section>
  );
}

type DayRow = ReturnType<typeof dayRows>[number];
/** Their days, the latest first, each with the strategy that made the most and the one that lost the most that day. */
function DayTable({ rows, cap, many }: { rows: DayRow[]; cap?: number; many: boolean }) {
  return (
    <section className="cmb-card cmb-dt">
      <h4>{`Day by day (${plural(rows.length, "IST day")})`}</h4>
      <div className="cmb-x cmb-tall">
        <table className="cmb-t">
          <thead><tr><th className="l">Day</th><th>Trades</th><th>Won</th><th>{"Net P&L"}</th>{cap ? <th>Return</th> : null}<th>Running total</th>
            {many ? <><th className="l">Made the most</th><th className="l">Lost the most</th></> : null}</tr></thead>
          <tbody>
            {rows.map((d) => (
              <tr key={d.date}>
                <td className="l" data-sort={d.date}>{day(d.date)}</td>
                <td>{d.trades}</td>
                <td>{d.wins}</td>
                <td className={tone(d.pnl)}>{usd(d.pnl, true)}</td>
                {cap ? <td className={tone(d.pnl)}>{spct((100 * d.pnl) / cap)}</td> : null}
                <td className={tone(d.run)}>{usd(d.run, true)}</td>
                {many ? (
                  <>
                    <td className="l" data-sort={d.up?.pnl ?? ""}>{d.up ? <>{`${d.up.acct} `}<span className="gain">{usd(d.up.pnl, true)}</span></> : "—"}</td>
                    <td className="l" data-sort={d.down?.pnl ?? ""}>{d.down ? <>{`${d.down.acct} `}<span className="loss">{usd(d.down.pnl, true)}</span></> : "—"}</td>
                  </>
                ) : null}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

type Col = { k: string; label: string; l?: boolean; tip?: string; v: (t: ComboTrade) => number | string | null };
type Show = "all" | "won" | "lost" | "open";
const PAGE = 100;
/** Every real trade of theirs in one list, the latest first. It sorts itself (a head's hidden mark tells the app-wide sorter
 *  so): that one orders the rows on the page, and here only a page of them is drawn. */
function TradeList({ trades, tg }: { trades: ComboTrade[]; tg: boolean }) {
  const [show, setShow] = useState<Show>("all");
  const [sort, setSort] = useState<{ k: string; dir: 1 | -1 }>({ k: "closed", dir: -1 });
  const [n, setN] = useState(PAGE);
  const count: Record<Show, number> = { all: trades.length, won: trades.filter((t) => !t.open && t.pnl > 0).length,
    lost: trades.filter((t) => !t.open && t.pnl <= 0).length, open: trades.filter((t) => t.open).length };
  const books = new Set(trades.map((t) => t.book)).size > 1;
  const cols: Col[] = [
    { k: "closed", label: "Closed (IST)", l: true, v: (t) => (t.open ? Infinity : t.closed) },
    { k: "opened", label: "Opened (IST)", l: true, v: (t) => t.opened },
    { k: "acct", label: tg ? "Channel" : "Strategy", l: true, v: (t) => t.acct },
    ...(books ? [{ k: "book", label: "Desk", l: true, v: (t: ComboTrade) => bookLabel(t.book) }] : []),
    { k: "side", label: "Side", l: true, v: (t) => t.side },
    { k: "contracts", label: "Contracts", v: (t) => t.contracts },
    { k: "entry", label: "Entry ($)", v: (t) => t.entry },
    { k: "exit", label: "Exit / now ($)", tip: "A closed trade's exit price, an open one's price now", v: (t) => t.exit },
    { k: "pnl", label: "Net P&L", tip: "After Delta's fees; an open trade's is its P&L now", v: (t) => t.pnl },
    { k: "fees", label: "Fees", tip: "Delta's fees, already in the net P&L", v: (t) => t.fees },
    { k: "run", label: "Running total", tip: `The ticked ${tg ? "channels" : "strategies"}' net P&L from the start through this trade`, v: (t) => t.run },
    { k: "why", label: "Why it closed", l: true, v: (t) => (t.open ? "Open" : whyOf(t.reason)) },
  ];
  const col = cols.find((c) => c.k === sort.k) ?? cols[0];
  const rows = trades.map((t, i) => ({ t, i, v: col.v(t) }))
    .filter(({ t }) => show === "all" || (show === "open" ? t.open : !t.open && (show === "won") === (t.pnl > 0)))
    .sort((a, b) => (a.v === null || b.v === null ? (a.v === null ? 1 : 0) - (b.v === null ? 1 : 0)
      : (typeof a.v === "number" && typeof b.v === "number" ? (a.v === b.v ? 0 : a.v < b.v ? -1 : 1)
        : String(a.v).localeCompare(String(b.v), "en", { numeric: true })) * sort.dir) || b.i - a.i);
  const by = (k: string, l?: boolean) => { setSort((s) => (s.k === k ? { k, dir: s.dir === 1 ? -1 : 1 } : { k, dir: l && k !== "closed" && k !== "opened" ? 1 : -1 })); setN(PAGE); };
  const names: [Show, string][] = [["all", "All"], ["won", "Won"], ["lost", "Lost or flat"], ["open", "Open now"]];
  return (
    <section className="cmb-card">
      <div className="cmb-who-h">
        <h4>{`Their real trades in one list (${trades.length.toLocaleString("en-US")})`}</h4>
        <span className="cmb-quick" role="group" aria-label="Show the trades">
          {names.map(([k, label]) => (
            <button key={k} type="button" className={`cmb-chip${show === k ? " on" : ""}`} aria-pressed={show === k}
              onClick={() => { setShow(k); setN(PAGE); }}>{label} <span>{count[k].toLocaleString("en-US")}</span></button>
          ))}
        </span>
      </div>
      {rows.length ? (
        <div className="cmb-x cmb-tall">
          <table className="cmb-t">
            <thead><tr>
              {cols.map((c) => (
                <th key={c.k} className={c.l ? "l" : undefined} title={c.tip} aria-sort={sort.k === c.k ? (sort.dir === 1 ? "ascending" : "descending") : undefined}>
                  <button type="button" onClick={() => by(c.k, c.l)}>{c.label}<i aria-hidden="true">{sort.k === c.k ? (sort.dir === 1 ? " ▲" : " ▼") : ""}</i></button>
                  <span data-sort-mark="" hidden />
                </th>
              ))}
            </tr></thead>
            <tbody>
              {rows.slice(0, n).map(({ t }) => (
                <tr key={t.uid} className={t.open ? "open" : undefined}>
                  <td className="l">{t.open ? "Open now" : ist(t.closed)}</td>
                  <td className="l">{ist(t.opened)}</td>
                  <td className="l"><b>{t.acct}</b> <span className="cmb-dim">{t.product}</span></td>
                  {books ? <td className="l">{bookLabel(t.book)}</td> : null}
                  <td className={`l ${t.side > 0 ? "gain" : "loss"}`}>{t.side > 0 ? "Long" : "Short"}</td>
                  <td>{t.contracts ?? "—"}</td>
                  <td>{price(t.entry)}</td>
                  <td>{price(t.exit)}</td>
                  <td className={tone(t.pnl)}><b>{usd(t.pnl, true)}</b></td>
                  <td>{usd(t.fees)}</td>
                  <td className={tone(t.run)}>{t.run === null ? "—" : usd(t.run, true)}</td>
                  <td className="l" title={t.reason ?? undefined}>{t.open ? "Still open" : whyOf(t.reason)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : <p className="cmb-none">{show === "open" ? "None of them has a trade open now." : "No trade to show."}</p>}
      {rows.length > n ? (
        <div className="cmb-more">
          <span className="cmb-dim">{`${n.toLocaleString("en-US")} of ${rows.length.toLocaleString("en-US")} shown`}</span>
          <button type="button" className="cmb-chip" onClick={() => setN(n + PAGE)}>{`Show ${Math.min(PAGE, rows.length - n)} more`}</button>
          {rows.length - n > PAGE ? <button type="button" className="cmb-chip" onClick={() => setN(rows.length)}>Show all</button> : null}
        </div>
      ) : null}
    </section>
  );
}

/** Every rule names a .cmb- class, so nothing else on the page is touched. */
function ComboStyles() {
  return (
    <style jsx global>{`
      .cmb-nosort { display: none; }
      .cmb-off .cmb-box { visibility: hidden; }          /* the table's red "select to delete" boxes are out */
      /* a ticked row: the row holds the tint, so it is even behind a switched-off strategy's dimmed cells, and its cells let it
         through whatever they are painted for (an open trade, the pointer over the row) */
      table:not(.cmb-off) tr[data-sel][data-sel-on] { background: color-mix(in srgb, var(--chart-s1) 13%, var(--panel)); }
      table:not(.cmb-off) tr[data-sel][data-sel-on] td { background: transparent !important; }
      table:not(.cmb-off) tr[data-sel][data-sel-on] td.cmb-c { box-shadow: inset 4px 0 0 var(--chart-s1); }
      .cmb-box { display: flex; align-items: center; justify-content: center; min-width: 34px; min-height: 30px; cursor: pointer; }
      .cmb-box input, .cmb-who input { width: 18px; height: 18px; margin: 0; accent-color: var(--chart-s1); cursor: pointer; }
      .cmb-box input:focus-visible, .cmb-who input:focus-visible { outline: 2px solid var(--chart-s1); outline-offset: 2px; }
      .cmb-tools { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px 16px; margin: 0 0 10px;
        padding: 10px 14px; border: 1px solid var(--brand-border); border-radius: 12px; background: var(--brand-dim); font-size: 12.5px; line-height: 1.45;
        color: var(--text-secondary); }
      .cmb-tools-t { flex: 1 1 320px; min-width: 0; }
      .cmb-tools-t b { color: var(--text); }
      .cmb-quick { display: inline-flex; flex-wrap: wrap; gap: 6px; }
      .cmb-chip { padding: 5px 12px; border: 1px solid var(--panel-border); border-radius: 999px; background: var(--panel); color: var(--text);
        font: inherit; font-size: 12px; font-weight: 700; line-height: 1.3; cursor: pointer; white-space: nowrap; }
      .cmb-chip:hover { border-color: var(--chart-s1); }
      .cmb-chip.on { border-color: var(--chart-s1); background: var(--brand-dim); color: var(--brand); }
      .cmb-chip span { font-weight: 600; color: var(--text-muted); }
      .cmb-go { padding: 9px 18px; border: 0; border-radius: 10px; background: var(--brand-solid); color: var(--on-brand); font: inherit; font-size: 13px;
        font-weight: 800; cursor: pointer; white-space: nowrap; }
      .cmb-go:hover { filter: brightness(1.15); }
      .cmb-chip:focus-visible, .cmb-go:focus-visible, .cmb-t th button:focus-visible { outline: 2px solid var(--chart-s1); outline-offset: 2px; }
      .cmb-dim { color: var(--text-muted); }
      .cmb-bar .gain, .cmb-view .gain { color: var(--gain); }
      .cmb-bar .loss, .cmb-view .loss { color: var(--loss); }
      .cmb-bar { position: sticky; bottom: 12px; z-index: 30; display: flex; flex-wrap: wrap; align-items: center; gap: 10px 22px; padding: 12px 16px;
        border: 1px solid var(--chart-s1); border-radius: 14px; background: var(--panel); box-shadow: var(--shadow-md); font-size: 12.5px; color: var(--text); }
      .cmb-bar-t { flex: 1 1 220px; min-width: 0; display: flex; flex-direction: column; gap: 3px; }
      .cmb-bar-t b { font-size: 14px; font-weight: 800; }
      .cmb-bar-t span { max-height: 2.8em; overflow-y: auto; line-height: 1.4; color: var(--text-muted); overflow-wrap: anywhere; }
      .cmb-bar-f { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 18px; }
      .cmb-bar-n { display: flex; flex-direction: column; gap: 3px; color: var(--text-muted); }
      .cmb-bar-n b { color: var(--text); font-variant-numeric: tabular-nums; }
      .cmb-bar-n b.gain { color: var(--gain); }
      .cmb-bar-n b.loss { color: var(--loss); }
      .cmb-bar-b { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
      .cmb-back { position: fixed; inset: 0; z-index: 1000; display: flex; justify-content: center; align-items: flex-start; overflow-y: auto;
        overscroll-behavior: contain; padding: 24px 16px; background: rgba(8, 14, 30, 0.55); }
      .cmb-view { display: flex; flex-direction: column; gap: 14px; width: 100%; max-width: 1360px; padding: 20px; border: 1px solid var(--panel-border);
        border-radius: 18px; background: var(--canvas); color: var(--text); outline: none; box-shadow: 0 18px 50px rgba(0, 0, 0, 0.25); font-size: 13px; }
      /* its name and Close stay on screen while the view is scrolled (the offset is the backdrop's own padding) */
      .cmb-head { position: sticky; top: -24px; z-index: 5; display: flex; justify-content: space-between; align-items: center; gap: 12px; margin: -20px -20px 0;
        padding: 14px 20px 8px; border-radius: 18px 18px 0 0; background: var(--canvas); }
      .cmb-head h3 { margin: 0; font-family: var(--font-display); font-size: 22px; font-weight: 800; line-height: 1.2; }
      .cmb-sub { margin: -14px 0 0; color: var(--text-muted); }
      .cmb-lead { margin: 0; font-size: 15px; line-height: 1.55; }
      .cmb-lead b { white-space: nowrap; }
      .cmb-two { display: grid; grid-template-columns: minmax(0, 1fr) 390px; gap: 14px; align-items: stretch; }
      .cmb-two.cmb-days { grid-template-columns: minmax(0, 5fr) minmax(0, 7fr); }
      .cmb-curve { min-width: 0; }
      .cmb-view .cmb-curve .eqc.eqc-l .eqc-kpis { grid-template-columns: repeat(3, minmax(0, 1fr)); }
      .cmb-card { min-width: 0; display: flex; flex-direction: column; gap: 10px; padding: 16px 18px; border: 1px solid var(--panel-border); border-radius: 18px;
        background: var(--panel); box-shadow: var(--shadow-sm); }
      .cmb-card h4 { margin: 0; font-size: 15px; font-weight: 800; color: var(--text); }
      .cmb-card p { margin: 0; line-height: 1.5; }
      .cmb-wait { align-items: flex-start; color: var(--text-secondary); }
      .cmb-none { margin: 0; padding: 28px 12px; text-align: center; color: var(--text-muted); }
      .cmb-cal { margin-top: 8px; }
      .cmb-who-h { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px 12px; }
      /* the list is at most as tall as the curve beside it, whatever its length, and scrolls inside */
      .cmb-side { position: relative; min-width: 0; }
      .cmb-side > .cmb-who { position: absolute; top: 0; left: 0; right: 0; max-height: 100%; overflow: hidden; }
      .cmb-who ul { flex: 1 1 auto; min-height: 0; overflow-y: auto; margin: 0 -8px; padding: 0; list-style: none; }
      .cmb-who li + li { border-top: 1px solid var(--panel-border); }
      .cmb-who label { display: grid; grid-template-columns: 18px minmax(0, 1fr) auto; align-items: center; gap: 5px 10px; padding: 9px 8px; cursor: pointer; }
      .cmb-who label:hover { background: var(--canvas-soft); }
      .cmb-who-n { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
      .cmb-who-n b { font-size: 13.5px; }
      .cmb-who-n i { font-style: normal; font-size: 11.5px; color: var(--text-muted); }
      .cmb-who-v { font-family: var(--font-data); font-size: 14.5px; font-variant-numeric: tabular-nums; }
      .cmb-track { grid-column: 2 / 4; position: relative; height: 10px; }
      .cmb-fill { position: absolute; top: 0; bottom: 0; min-width: 2px; }
      .cmb-fill.up { background: var(--gain-solid); border-radius: 0 4px 4px 0; }
      .cmb-fill.down { background: var(--loss-solid); border-radius: 4px 0 0 4px; }
      .cmb-zero { position: absolute; top: -2px; bottom: -2px; width: 1px; background: var(--text-faint); }
      .cmb-who-s { grid-column: 2 / 4; display: flex; flex-wrap: wrap; gap: 0 14px; font-size: 11.5px; line-height: 1.5; color: var(--text-muted); }
      .cmb-who li.off .cmb-who-n, .cmb-who li.off .cmb-who-v, .cmb-who li.off .cmb-track { opacity: 0.45; }
      .cmb-x { overflow-x: auto; border: 1px solid var(--panel-border); border-radius: 12px; }
      .cmb-tall { max-height: 620px; overflow-y: auto; }
      .cmb-dt .cmb-tall { flex: 1 1 0; min-height: 320px; max-height: none; }
      .cmb-t { width: 100%; border-collapse: collapse; font-size: 12.5px; font-variant-numeric: tabular-nums; }
      .cmb-t th, .cmb-t td { padding: 7px 10px; border-bottom: 1px solid var(--panel-border); text-align: right; white-space: nowrap; }
      .cmb-t .l, .cmb-t-two th:first-child { text-align: left; }
      .cmb-t thead th { position: sticky; top: 0; z-index: 1; background: var(--panel-tint, var(--canvas-soft)); font-size: 11.5px; font-weight: 700; color: var(--text-muted); }
      .cmb-t th button { padding: 0; border: 0; background: none; font: inherit; color: inherit; cursor: pointer; }
      .cmb-t th button i { font-style: normal; font-size: 9px; }
      .cmb-t tbody tr:last-child th, .cmb-t tbody tr:last-child td { border-bottom: 0; }
      .cmb-t tbody tr:hover td { background: var(--canvas-soft); }
      .cmb-t tr.open td { background: var(--brand-dim); }
      .cmb-t-two tbody th { font-weight: 700; color: var(--text); }
      .cmb-t-two tr.on th, .cmb-t-two tr.on td { background: var(--brand-dim); font-weight: 800; }
      .cmb-more { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
      .cmb-foot { margin: 0; font-size: 12px; line-height: 1.55; color: var(--text-muted); }
      @media (max-width: 1100px) {
        .cmb-two, .cmb-two.cmb-days { grid-template-columns: minmax(0, 1fr); }
        .cmb-side > .cmb-who { position: static; max-height: 520px; }
        .cmb-dt .cmb-tall { flex: none; max-height: 460px; }
      }
      @media (max-width: 640px) {
        .cmb-back { padding: 8px 6px; }
        .cmb-view { padding: 12px 10px; border-radius: 14px; }
        .cmb-head { top: -8px; margin: -12px -10px 0; padding: 10px 10px 8px; border-radius: 14px 14px 0 0; }
        .cmb-head h3 { font-size: 19px; }
        .cmb-card { padding: 12px; }
        .cmb-lead { font-size: 14px; }
        .cmb-cal .dcal-grid { gap: 3px; }                 /* each day's return in full in a narrow box */
        .cmb-cal .dcal-day { padding: 4px 0; }
        .cmb-cal .dcal-v { font-size: 9px; letter-spacing: -0.02em; }
        .cmb-bar { gap: 6px 14px; padding: 9px 12px; }
        .cmb-bar-t { flex: 1 1 100%; }
        .cmb-bar-t span, .cmb-bar-all { display: none; }
        .cmb-bar-f { width: 100%; flex-wrap: nowrap; }
        .cmb-bar-n { min-width: 0; }
        .cmb-bar-b { width: 100%; }
        .cmb-go { flex: 1 1 auto; }
      }
    `}</style>
  );
}
