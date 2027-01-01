"use client";

// "See strategies together", on every strategy leaderboard (26 Dec 2026, the owner: "add this feature in all the modules in
// this application which have the strategy leaderboard tables", of the Delta Exchange Live Trading page's tick boxes and
// combined view, delta-live/Combined.tsx, which keeps its own). A table takes part when its rows hand over their record
// (RowPick in lbRegistry.ts). LeaderboardTools mounts <TickTogether> above each such table and one <TogetherBar>:
//
//   * a tick box in the first cell of every row, and one in the first column's head for all the rows shown. They are plain
//     DOM, like that file's filter buttons: the page's own table is not drawn again by a tick, and no column is added, so
//     sorting, filters, sticky columns and wide detail rows stay as they are;
//   * a line above the table that ticks a group in one click (the 5 or 10 with the most profit, all in profit);
//   * while something is ticked, a bar at the bottom of the screen with the ticked ones' total, small equity curve and win
//     and loss days, and "See them together": the combined view (TogetherView.tsx).
//
// READ ONLY: it reads trades and nothing else. What is ticked is kept in this browser, one set for each page and board.
import dynamic from "next/dynamic";
import { useCallback, useEffect, useMemo, useReducer, useRef, useState, useSyncExternalStore } from "react";
import { createPortal } from "react-dom";
import { EquitySpark } from "../../app/premium-strategies/EquitySpark";
import type { DbdTrade } from "../../app/premium-strategies/dailyPnl";
import { dollars, inr, rupees } from "../../app/premium-strategies/format";
import { PAPER, needDays, onRowPicks, rowPickOf, type RowPick } from "./lbRegistry";
import { needRows, rowsMissing, whenDrawn } from "./lbRows";
import { byNet, capitalOf, codeOf, figOf, netOf, sumOf, type Fig } from "./togetherFigures";

const TogetherView = dynamic(() => import("./TogetherView"), { ssr: false });

// ── what is ticked, and what the page's tables hold ──────────────────────────────────────────────────────────────────
const KEPT = "lb:together:";
const NONE: ReadonlySet<string> = new Set();
export type Board = {
  key: string;
  /** every strategy its tables have shown, each once: one hidden since by the page's own filter keeps its last record */
  items: Map<string, RowPick>;
  sel: ReadonlySet<string>;
  tables: Set<HTMLTableElement>;
  name: string;
  /** when it was last ticked: the bar shows the board in use */
  used: number;
};
const boards = new Map<string, Board>();
let version = 0;
const subs = new Set<() => void>();
const changed = () => { version += 1; subs.forEach((f) => f()); };
const sub = (f: () => void) => { subs.add(f); return () => { subs.delete(f); }; };
export const useBoards = () => useSyncExternalStore(sub, () => version, () => 0);

function boardOf(name: string): Board {
  const key = `${window.location.pathname}|${name}`;
  let b = boards.get(key);
  if (!b) {
    let sel = NONE;
    try {
      const xs: unknown = JSON.parse(window.localStorage.getItem(KEPT + key) ?? "[]");
      if (Array.isArray(xs)) sel = new Set(xs.filter((x): x is string => typeof x === "string"));
    } catch { /* nothing kept, or no storage */ }
    b = { key, items: new Map(), sel, tables: new Set(), name: "", used: 0 };
    boards.set(key, b);
  }
  return b;
}
export function setTicked(b: Board, ids: Iterable<string>) {
  b.sel = new Set(ids);
  b.used = Date.now();
  try {
    if (b.sel.size) window.localStorage.setItem(KEPT + b.key, JSON.stringify([...b.sel]));
    else window.localStorage.removeItem(KEPT + b.key);
  } catch { /* no storage: kept until the page is closed */ }
  changed();
}
export function flip(b: Board, id: string, on: boolean) {
  const n = new Set(b.sel);
  if (on) n.add(id); else n.delete(id);
  setTicked(b, n);
}

// ── words ────────────────────────────────────────────────────────────────────────────────────────────────────────────
export type Money = (n: number, signed?: boolean) => string;
export const moneyOf = (usd?: boolean): Money => (n, signed) => (usd ? dollars(n, !!signed) : signed ? inr(n) : rupees(n));
export const plural = (n: number, w: string, ws = `${w}s`) => `${n.toLocaleString("en-US")} ${n === 1 ? w : ws}`;
export const strategies = (n: number) => plural(n, "strategy", "strategies");
export const rate = (w: number | null, n: number | null) => (n && w !== null ? `${((100 * w) / n).toFixed(1)}%` : "—");

// ── their trades ─────────────────────────────────────────────────────────────────────────────────────────────────────
// Read only for ticked strategies, two at a time (the server also runs the live desks); a big selection only when the
// owner asks. One is read again once it has closed a trade since, or when the view is opened later than FRESH_MS after.
const PARALLEL = 2;
export const AUTO = 40;
const FRESH_MS = 120000;
type Read = { stamp: string; at: number; trades: DbdTrade[] };
const read = new Map<string, Read>();
const cacheKey = (b: Board, p: RowPick) => `${b.key}|${p.id}`;
function stampOf(p: RowPick): string {
  if (p.stamp) return p.stamp;
  if (p.days) return `${p.days.length}|${p.days.reduce((s, d) => s + (d.trades ?? 0), 0)}|${p.days.reduce((s, d) => s + d.pnl, 0).toFixed(2)}`;
  return `${p.trades ?? ""}|${p.net == null ? "" : p.net.toFixed(2)}`;
}
export const tradesRead = (b: Board, p: RowPick) => read.get(cacheKey(b, p))?.trades ?? null;

async function loadTwice(p: RowPick): Promise<DbdTrade[]> {
  try { return await p.load(); } catch { /* a dropped connection, a busy server */ }
  await new Promise((r) => window.setTimeout(r, 2000));
  return p.load();                        // once more by itself; then "Try again" is shown
}

/** Reads the strategies' trades. `left`: how many are not read yet; `failed`: how many the server did not answer for. */
export function useTrades(b: Board, items: RowPick[], go: boolean, fresh = false): { turn: number; left: number; failed: number; again: () => void } {
  const [turn, bump] = useReducer((x: number) => x + 1, 0);
  const [tryN, again] = useReducer((x: number) => x + 1, 0);
  const [failed, setFailed] = useState(0);
  const now = useRef(items);
  now.current = items;
  const sig = items.map((p) => `${p.id}\u0001${stampOf(p)}`).join("\u0002");
  useEffect(() => {
    if (!go) return;
    let live = true, bad = 0, at = 0, done = 0, timer = 0;
    const todo = now.current.filter((p) => {
      const h = read.get(cacheKey(b, p));
      return !h || h.stamp !== stampOf(p) || (fresh && Date.now() - h.at > FRESH_MS);
    });
    setFailed(0);
    if (!todo.length) return;
    const soon = () => { if (!timer) timer = window.setTimeout(() => { timer = 0; if (live) bump(); }, 250); };
    const work = async () => {
      while (live && at < todo.length) {
        const p = todo[at];
        at += 1;
        try {
          const trades = await loadTwice(p);
          read.set(cacheKey(b, p), { stamp: stampOf(p), at: Date.now(), trades });
        } catch { bad += 1; }
        done += 1;
        if (!live) return;
        if (done === todo.length) { setFailed(bad); bump(); } else soon();
      }
    };
    for (let i = 0; i < PARALLEL; i += 1) void work();
    return () => { live = false; if (timer) window.clearTimeout(timer); };
  }, [b, sig, go, tryN, fresh]);
  const left = items.filter((p) => !read.has(cacheKey(b, p))).length;
  return { turn, left, failed, again };
}

// ── the tick boxes ───────────────────────────────────────────────────────────────────────────────────────────────────
type PickRow = { tr: HTMLTableRowElement; pick: RowPick };

/** Whether a table's rows can be ticked: they hand over their record, and it is not one inside a panel, nor one of the
 *  Delta Exchange Live Trading page's own (tr[data-sel]). */
export function canTick(t: HTMLTableElement): boolean {
  return !!t.querySelector("[data-lb-pick]") && !t.closest(".dbd-back, .sxp-back, [data-lbf-off]") && !t.querySelector("tr[data-sel]");
}

function pickRows(t: HTMLTableElement): PickRow[] {
  const out: PickRow[] = [], seen = new Set<Element>();
  t.querySelectorAll("[data-lb-pick]").forEach((el) => {
    const pick = rowPickOf(el), tr = el.closest("tr");
    if (!pick || !tr || seen.has(tr) || tr.closest("table") !== t || !tr.cells.length) return;
    seen.add(tr);
    out.push({ tr, pick });
  });
  return out;
}

const boxIn = (c: Element | null | undefined) => c?.querySelector<HTMLLabelElement>(":scope > .lbp-box") ?? null;
/** The first column's head: the top row's, or the bottom one's where the top one's first cell spans several columns. */
function headCell(t: HTMLTableElement): HTMLTableCellElement | null {
  const rows = t.tHead?.rows;
  if (!rows?.length) return null;
  const a = rows[0].cells[0];
  return a && (a.colSpan || 1) > 1 && rows.length > 1 ? rows[rows.length - 1].cells[0] ?? a : a ?? null;
}

function addBox(cell: HTMLTableCellElement, head: boolean, onFlip: (on: boolean, box: HTMLInputElement) => void) {
  const label = document.createElement("label"), box = document.createElement("input");
  label.className = "lbp-box";
  label.title = head ? "Tick every strategy the table shows now, with its filters" : "Tick to see it together with the others you tick";
  box.type = "checkbox";
  label.appendChild(box);
  // a click or the space bar here never opens the row or sorts the column under it
  for (const ev of ["click", "keydown", "mousedown", "pointerdown"]) label.addEventListener(ev, (e) => e.stopPropagation());
  box.addEventListener("change", () => onFlip(box.checked, box));
  cell.setAttribute("data-lbp-c", "");
  cell.appendChild(label);
}

/** The line above a table and the boxes in its rows. */
export function TickTogether({ table, nameOf }: { table: HTMLTableElement; nameOf: (t: HTMLTableElement) => string }) {
  useBoards();
  const [board, setBoard] = useState<Board | null>(null);
  const [word, setWord] = useState("");
  const waiting = useRef<((rows: PickRow[]) => boolean) | null>(null);

  useEffect(() => {
    let raf = 0, slow = 0, b: Board | null = null, styled = false;
    const sync = () => {
      const cur = b;
      if (!cur) return;
      let shown = 0, on = 0;
      for (const { tr, pick } of pickRows(table)) {
        const box = boxIn(tr.cells[0])?.firstElementChild as HTMLInputElement | null | undefined;
        const yes = cur.sel.has(pick.id);
        if (box && box.checked !== yes) box.checked = yes;
        if (tr.hasAttribute("data-lbp-on") !== yes) tr.toggleAttribute("data-lbp-on", yes);
        if (!tr.hasAttribute("data-lbf-hide")) { shown += 1; if (yes) on += 1; }
      }
      const h = boxIn(headCell(table))?.firstElementChild as HTMLInputElement | null | undefined;
      if (h) { h.checked = shown > 0 && on === shown; h.indeterminate = on > 0 && on < shown; }
    };
    const run = () => {
      raf = 0;
      const rows = pickRows(table);
      if (!rows.length) return;
      const next = boardOf(rows[0].pick.board);
      let news = false;
      if (next !== b) {
        b?.tables.delete(table);
        b = next;
        b.tables.add(table);
        setBoard(b);
        news = true;
      }
      const nm = nameOf(table);
      if (b.name !== nm && b.tables.values().next().value === table) { b.name = nm; news = true; }
      for (const { pick } of rows) if (b.items.get(pick.id) !== pick) { b.items.set(pick.id, pick); news = true; }
      // one ticked on an earlier visit may stand far below the rows drawn so far
      if (rowsMissing(table)) { const known = b.items; if ([...b.sel].some((id) => !known.has(id))) needRows(table); }
      // a column that arrives later (the Rank) becomes the first: the boxes move over to it
      const headNow = headCell(table);
      table.querySelectorAll<HTMLTableCellElement>("[data-lbp-c]").forEach((c) => {
        if (c.closest("thead") ? c === headNow : c.cellIndex === 0) return;
        boxIn(c)?.remove();
        c.removeAttribute("data-lbp-c");
        styled = false;
      });
      if (!styled && rows[0].tr.cells[0] && !rows[0].tr.cells[0].hasAttribute("data-lbp-c")) {
        // the cell's own space on the left is kept, and the box gets its strip beside it
        styled = true;
        const cs = getComputedStyle(rows[0].tr.cells[0]), h = headCell(table);
        table.style.setProperty("--lbp-pad", cs.paddingLeft);
        table.style.setProperty("--lbp-top", cs.paddingTop);
        if (h) table.style.setProperty("--lbp-padh", getComputedStyle(h).paddingLeft);
        table.setAttribute("data-lbp", cs.verticalAlign === "middle" ? "mid" : "top");
      }
      for (const { tr, pick } of rows) {
        const cell = tr.cells[0];
        let label = boxIn(cell);
        if (!label) {
          addBox(cell, false, (on) => {
            const p = pickRows(table).find((x) => x.tr === tr)?.pick;
            if (p && b) flip(b, p.id, on);
          });
          label = boxIn(cell);
        }
        const say = `Select ${codeOf(pick)} to see it together with others`;
        const box = label?.firstElementChild;
        if (box && box.getAttribute("aria-label") !== say) box.setAttribute("aria-label", say);
      }
      const h = headCell(table);
      if (h && !boxIn(h)) {
        addBox(h, true, () => whenDrawn(table, () => {
          if (!b) return;
          const ids = shownOf(table).map((p) => p.id);
          if (ids.length && ids.every((x) => b!.sel.has(x))) { const off = new Set(ids); setTicked(b, [...b.sel].filter((x) => !off.has(x))); }
          else setTicked(b, [...b.sel, ...ids]);
        }));
        boxIn(h)?.firstElementChild?.setAttribute("aria-label", "Select every strategy shown");
      }
      sync();
      if (waiting.current?.(rows)) waiting.current = null;
      if (news) changed();
    };
    const sched = () => { if (!raf) raf = window.requestAnimationFrame(run); };
    run();
    const mo = new MutationObserver(sched);
    mo.observe(table, { childList: true, subtree: true, attributes: true, attributeFilter: ["data-lbf-hide"] });
    // a big board's days arrive one row after another for a while: those are taken in together, a few times a second
    const offPicks = onRowPicks((el) => { if (!raf && !slow && table.contains(el)) slow = window.setTimeout(() => { slow = 0; sched(); }, 300); });
    const offSel = sub(sync);
    return () => {
      mo.disconnect(); offPicks(); offSel();
      if (raf) window.cancelAnimationFrame(raf);
      window.clearTimeout(slow);
      b?.tables.delete(table);
      table.querySelectorAll(".lbp-box").forEach((x) => x.remove());
      table.querySelectorAll("[data-lbp-c]").forEach((x) => x.removeAttribute("data-lbp-c"));
      table.querySelectorAll("[data-lbp-on]").forEach((x) => x.removeAttribute("data-lbp-on"));
      table.removeAttribute("data-lbp");
      for (const v of ["--lbp-pad", "--lbp-padh", "--lbp-top"]) table.style.removeProperty(v);
      changed();
    };
  }, [table, nameOf]);

  if (!board) return null;
  /** Ticks a group of the rows shown, by their net P&L; rows whose days are read only when on screen are asked for first. */
  const pick = (of: (xs: { p: RowPick; net: number }[]) => { p: RowPick; net: number }[]) => () => whenDrawn(table, () => {
    const go = (rows: PickRow[]): boolean => {
      const seen = new Map<string, RowPick>();
      for (const r of rows) if (!r.tr.hasAttribute("data-lbf-hide")) seen.set(r.pick.id, r.pick);
      const xs = [...seen.values()].map((p) => ({ p, n: netOf(p, p.days ? null : tradesRead(board, p) ?? p.seen?.()) }));
      const miss = xs.filter((x) => !x.n && x.p.days === null).length;
      if (miss) { setWord(` Reading the days of ${strategies(miss)} first…`); return false; }
      const got = of(xs.filter((x) => x.n?.traded).map((x) => ({ p: x.p, net: x.n!.net })));
      setWord(got.length ? "" : " None of the strategies shown fits that.");
      if (got.length) setTicked(board, got.map((x) => x.p.id));       // nothing fits: what is ticked stays as it is
      return true;
    };
    waiting.current = null;
    if (!go(pickRows(table))) { waiting.current = go; needDays(); }
  });
  const top = (n: number) => pick((xs) => [...xs].sort((a, b) => b.net - a.net).slice(0, n));
  return (
    <div className="lbp-tools">
      <span className="lbp-tools-t"><b>See strategies together</b>
        <span role="status">{word || " Tick them in the first column: their days, equity curve and trades are added up, only theirs."}</span></span>
      <span className="lbp-quick" role="group" aria-label="Tick a group of the strategies shown">
        <button type="button" className="lbp-chip" onClick={top(5)} title="The 5 with the most net profit so far, of the rows the table shows now">Top 5 by profit</button>
        <button type="button" className="lbp-chip" onClick={top(10)} title="The 10 with the most net profit so far, of the rows the table shows now">Top 10 by profit</button>
        <button type="button" className="lbp-chip" onClick={pick((xs) => xs.filter((x) => x.net > 0))}
          title="Every one with a net profit so far, of the rows the table shows now">All in profit</button>
      </span>
    </div>
  );
}

/** The strategies whose rows the reader sees (the filters over a table hide rows by a mark), each once. */
function shownOf(t: HTMLTableElement): RowPick[] {
  const by = new Map<string, RowPick>();
  for (const r of pickRows(t)) if (!r.tr.hasAttribute("data-lbf-hide")) by.set(r.pick.id, r.pick);
  return [...by.values()];
}

// ── the bar ──────────────────────────────────────────────────────────────────────────────────────────────────────────
/** The board the bar speaks for: of those on this page with a tick, one whose table is on screen, the last used first. */
function activeBoard(): Board | null {
  const xs = [...boards.values()].filter((b) => b.tables.size && [...b.sel].some((id) => b.items.has(id))).sort((a, b) => b.used - a.used);
  if (xs.length < 2) return xs[0] ?? null;
  const seen = (b: Board) => [...b.tables].some((t) => { const r = t.getBoundingClientRect(); return r.height > 0 && r.bottom > 0 && r.top < window.innerHeight; });
  return xs.find(seen) ?? xs[0];
}

export function TogetherBar() {
  const v = useBoards();
  const [host, setHost] = useState<HTMLElement | null>(null);
  const [open, setOpen] = useState<Board | null>(null);
  const [scrolled, look] = useReducer((x: number) => x + 1, 0);
  const opener = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    let timer = 0;
    const on = () => { if (!timer) timer = window.setTimeout(() => { timer = 0; look(); }, 200); };
    window.addEventListener("scroll", on, true);
    return () => { window.removeEventListener("scroll", on, true); window.clearTimeout(timer); };
  }, []);
  // eslint-disable-next-line react-hooks/exhaustive-deps -- `v` and `scrolled` say when to look again
  const b = useMemo(() => activeBoard(), [v, scrolled]);
  const has = !!b;
  useEffect(() => {
    if (!has) return;
    // at the end of the page's column: it sticks to the bottom of the screen, and past the last line it has its own place
    const col = document.querySelector(".app-main")?.parentElement ?? document.body;
    const el = document.createElement("div");
    el.className = "lbp-dock";
    col.appendChild(el);
    setHost(el);
    return () => { el.remove(); setHost(null); };
  }, [has]);
  const close = useCallback(() => { setOpen(null); opener.current?.focus({ preventScroll: true }); }, []);
  return (
    <>
      <TogetherStyles />
      {b && host ? createPortal(<Bar b={b} v={v} opener={opener} onOpen={() => setOpen(b)} />, host) : null}
      {open ? createPortal(<TogetherView board={open} onClose={close} />, document.body) : null}
    </>
  );
}

function Bar({ b, v, opener, onOpen }: { b: Board; v: number; opener: React.RefObject<HTMLButtonElement | null>; onOpen: () => void }) {
  // eslint-disable-next-line react-hooks/exhaustive-deps -- `v` changes with the ticks and the rows
  const picked = useMemo(() => [...b.sel].map((id) => b.items.get(id)).filter((p): p is RowPick => !!p), [b, v]);
  // a table without days, or a row far below whose days are not read yet: they come from its trades
  const bare = useMemo(() => picked.filter((p) => !p.days), [picked]);
  const got = useTrades(b, bare, bare.length > 0 && bare.length <= AUTO);
  // eslint-disable-next-line react-hooks/exhaustive-deps -- `got.turn` says that more was read
  const figs: Fig[] = useMemo(() => picked.map((p) => figOf(p, tradesRead(b, p))).sort(byNet), [picked, b, got.turn]);
  const sum = useMemo(() => sumOf(figs), [figs]);
  const cap = useMemo(() => capitalOf(figs).cap, [figs]);
  const n = picked.length, usd = !!picked[0]?.usd, words = picked[0]?.words ?? PAPER, m = moneyOf(usd);
  if (!n) return null;
  return (
    <div className="lbp-bar" role="region" aria-label="The selected strategies together">
      <div className="lbp-bar-t">
        <b role="status">{`${strategies(n)} selected`}</b>
        <span>{figs.map((f) => codeOf(f.pick)).join(", ")}</span>
      </div>
      <div className="lbp-bar-f">
        {sum.known < n ? (
          <span className="lbp-dim">{bare.length > AUTO ? "Open them together to read their trades." : got.failed ? "Some of their trades could not be read." : `Reading their days: ${sum.known} of ${n}…`}</span>
        ) : sum.days.length ? (
          <>
            <EquitySpark id="selection" label={`${strategies(n)} together`} days={sum.days} money={m} capital={cap ?? undefined} onOpen={onOpen} />
            <span className="lbp-bar-n">
              {sum.trades !== null ? <span><b>{sum.trades.toLocaleString("en-US")}</b>{` closed ${words.trade}${sum.trades === 1 ? "" : "s"}, ${rate(sum.wins, sum.trades)} won`}</span> : null}
              <span><b className="gain">{sum.up}</b>{` win day${sum.up === 1 ? "" : "s"} · `}<b className="loss">{sum.down}</b>{` loss day${sum.down === 1 ? "" : "s"}`}</span>
            </span>
          </>
        ) : <span className="lbp-dim">{`No closed ${words.trade} yet.`}</span>}
      </div>
      <div className="lbp-bar-b">
        <button type="button" className="lbp-chip lbp-bar-all" onClick={() => [...b.tables].forEach((t) => whenDrawn(t, () => setTicked(b, [...b.sel, ...shownOf(t).map((p) => p.id)])))}
          title="Every strategy the table shows now, with its filters">Select all shown</button>
        <button type="button" className="lbp-chip" onClick={() => setTicked(b, [])}>Clear</button>
        <button type="button" ref={opener} className="lbp-go" onClick={onOpen}>See them together</button>
      </div>
    </div>
  );
}

/** Every rule names an .lbp- class or mark, so nothing else on a page is touched. */
function TogetherStyles() {
  return (
    <style jsx global>{`
      :where([data-lbp-c]) { position: relative; }
      td[data-lbp-c], tbody th[data-lbp-c] { padding-left: calc(var(--lbp-pad, 10px) + 28px) !important; }
      thead th[data-lbp-c], thead td[data-lbp-c] { padding-left: calc(var(--lbp-padh, 10px) + 28px) !important; }
      .lbp-box { position: absolute; top: 0; bottom: 0; left: 0; width: calc(var(--lbp-pad, 10px) + 26px); display: flex; align-items: center;
        justify-content: flex-end; padding-right: 4px; box-sizing: border-box; cursor: pointer; }
      table[data-lbp="top"] tbody .lbp-box { align-items: flex-start; padding-top: var(--lbp-top, 8px); }
      .lbp-box input { width: 18px; height: 18px; margin: 0; flex: none; accent-color: var(--chart-s1); cursor: pointer; }
      .lbp-box input:focus-visible { outline: 2px solid var(--chart-s1); outline-offset: 2px; }
      tr[data-lbp-on] > td, tr[data-lbp-on] > th { background-image: linear-gradient(color-mix(in srgb, var(--chart-s1) 13%, transparent),
        color-mix(in srgb, var(--chart-s1) 13%, transparent)) !important; }
      tr[data-lbp-on] .lbp-box { box-shadow: inset 4px 0 0 var(--chart-s1); }
      .lbp-tools { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px 16px; margin: 8px 0 0;
        padding: 9px 14px; border: 1px solid var(--brand-border); border-radius: 12px; background: var(--brand-dim); font-size: 12.5px; line-height: 1.45;
        color: var(--text-secondary); text-align: left; }
      .lbp-tools-t { flex: 1 1 320px; min-width: 0; }
      .lbp-tools-t b { color: var(--text); }
      .lbp-quick { display: inline-flex; flex-wrap: wrap; gap: 6px; }
      .lbp-chip { padding: 5px 12px; border: 1px solid var(--panel-border); border-radius: 999px; background: var(--panel); color: var(--text);
        font: inherit; font-size: 12px; font-weight: 700; line-height: 1.3; cursor: pointer; white-space: nowrap; }
      .lbp-chip:hover { border-color: var(--chart-s1); }
      .lbp-go { padding: 9px 18px; border: 0; border-radius: 10px; background: var(--brand-solid); color: var(--on-brand); font: inherit; font-size: 13px;
        font-weight: 800; cursor: pointer; white-space: nowrap; }
      .lbp-go:hover { filter: brightness(1.15); }
      .lbp-chip:focus-visible, .lbp-go:focus-visible { outline: 2px solid var(--chart-s1); outline-offset: 2px; }
      .lbp-dim { color: var(--text-muted); }
      .lbp-dock { position: sticky; bottom: 12px; z-index: 30; margin: 12px 16px; }
      .lbp-bar { display: flex; flex-wrap: wrap; align-items: center; gap: 10px 22px; padding: 12px 16px; border: 1px solid var(--chart-s1);
        border-radius: 14px; background: var(--panel); box-shadow: var(--shadow-md); font-size: 12.5px; color: var(--text); }
      .lbp-bar-t { flex: 1 1 220px; min-width: 0; display: flex; flex-direction: column; gap: 3px; }
      .lbp-bar-t b { font-size: 14px; font-weight: 800; }
      .lbp-bar-t span { max-height: 2.8em; overflow-y: auto; line-height: 1.4; color: var(--text-muted); overflow-wrap: anywhere; }
      .lbp-bar-f { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 18px; }
      .lbp-bar-n { display: flex; flex-direction: column; gap: 3px; color: var(--text-muted); }
      .lbp-bar-n b { color: var(--text); font-variant-numeric: tabular-nums; }
      .lbp-bar-n b.gain { color: var(--gain); }
      .lbp-bar-n b.loss { color: var(--loss); }
      .lbp-bar-b { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
      @media (max-width: 640px) {
        .lbp-dock { margin: 8px; bottom: 8px; }
        .lbp-bar { gap: 6px 14px; padding: 9px 12px; }
        .lbp-bar-t { flex: 1 1 100%; }
        .lbp-bar-t span, .lbp-bar-all { display: none; }
        .lbp-bar-f { width: 100%; flex-wrap: nowrap; }
        .lbp-bar-n { min-width: 0; }
        .lbp-bar-b { width: 100%; }
        .lbp-go { flex: 1 1 auto; }
      }
    `}</style>
  );
}
