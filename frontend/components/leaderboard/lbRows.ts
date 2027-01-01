"use client";

// A long leaderboard draws only the rows near the screen (30 Dec 2026, the owner: "load the data in less time"): 2,281 strategies were
// 106,000 page elements, drawn before anything could be read or clicked. The first rows show at once, the next ones as the reader scrolls.
//
// The filter bar, a sort, the tick boxes and the export work from a table's rows, so they ask for all of them first: needRows(table),
// and whenDrawn(table, then). The other rows are then made in the background, without holding up the reader, each one without its boxes
// and its curve (dailyStrip.tsx DayCells draws those near the screen), and only the first ones that the filters leave are displayed:
// they carry data-lb-on, the others take no place (the rule is with the filter bar's styles, LeaderboardTools.tsx).
// A table that draws all its rows, as every other one here, is untouched by all of this.
import { startTransition, useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";

const FIRST = 12, STEP = 40, NEED = "lb:need-rows", WINDOW = "data-lb-window", ON = "data-lb-on", HIDE = "data-lbf-hide";

/** How many strategies the board has while some of its rows are not made yet (0: they all are). */
export const rowsTotal = (t: HTMLTableElement) => Number(t.dataset.lbTotal) || 0;
export const rowsMissing = (t: HTMLTableElement) => rowsTotal(t) > (t.tBodies[0]?.rows.length ?? 0);
export function needRows(t: HTMLTableElement | null) {
  if (t && rowsMissing(t)) t.dispatchEvent(new Event(NEED));
}
/** Runs `then` with every row on the page: now, or once the missing ones are made. */
export function whenDrawn(t: HTMLTableElement, then: () => void) {
  if (!rowsMissing(t)) { then(); return; }
  const mo = new MutationObserver(() => { if (!rowsMissing(t)) { mo.disconnect(); then(); } });
  mo.observe(t, { childList: true, subtree: true, attributes: true, attributeFilter: ["data-lb-total"] });
  needRows(t);
}

/** Displays the first `n` of the rows the filters leave, in the table's own order; returns how many they leave. */
function showFirst(t: HTMLTableElement, n: number): number {
  let left = 0;
  for (const r of Array.from(t.tBodies[0]?.rows ?? [])) {
    const on = !r.hasAttribute(HIDE) && left++ < n;
    if (r.hasAttribute(ON) !== on) r.toggleAttribute(ON, on);
  }
  return left;
}

/** How many of `total` rows to draw; `of`: which list it is (another one starts with its first rows again); `whole`: a list of
 *  up to that many is drawn whole, and what was drawn stays when it grows past that.
 *  `table` goes on the table; `end` on a line under it, shown while `more`; `showAll` displays every row. */
export function useDrawnRows(total: number, of: string, whole = 0) {
  const [at, setAt] = useState<{ of: string; n: number; all: boolean }>({ of, n: FIRST, all: false });
  let cur = at.of === of ? at : { of, n: FIRST, all: false };
  if (total <= whole && cur.n < total) cur = { ...cur, n: total };
  if (cur !== at) setAt(cur);
  const all = cur.all, drawn = cur.n, n = all ? total : Math.min(total, drawn);
  const el = useRef<HTMLTableElement | null>(null), line = useRef<HTMLElement | null>(null), seen = useRef<IntersectionObserver | null>(null);
  const view = useRef({ n: FIRST, asked: false });      // how many are displayed once all are made; whether they were asked for
  useLayoutEffect(() => { view.current = { n: FIRST, asked: false }; }, [of]);

  const place = useCallback(() => {
    if (!el.current) return;
    const left = showFirst(el.current, view.current.n);
    if (line.current) line.current.hidden = left <= view.current.n;
  }, []);
  const every = useCallback(() => {
    if (view.current.asked) return;
    view.current.asked = true;
    startTransition(() => setAt((x) => (x.of === of ? { ...x, all: true } : x)));
  }, [of]);
  const showAll = useCallback(() => {
    view.current.n = Infinity;
    if (el.current?.hasAttribute(WINDOW)) place(); else every();
  }, [place, every]);
  // all rows are made: the filters, a sort and a refresh change which ones come first
  useLayoutEffect(() => {
    const body = el.current?.tBodies[0];
    if (!all || !body) return;
    view.current.n = Math.max(view.current.n, drawn);
    place();
    const rows = new MutationObserver(place), hidden = new MutationObserver(place);
    rows.observe(body, { childList: true });
    hidden.observe(body, { attributes: true, subtree: true, attributeFilter: [HIDE] });
    return () => { rows.disconnect(); hidden.disconnect(); if (line.current) line.current.hidden = false; };
  }, [all, of, drawn, place]);

  const more = useCallback(() => {
    if (!el.current?.hasAttribute(WINDOW)) {
      // once all are asked for, they are on their way: a filter that has just emptied the table brings this line up, and that is no scroll
      if (!view.current.asked) setAt((x) => ({ ...x, n: x.n + STEP }));
      return;
    }
    view.current.n += STEP;
    place();
    // looks again at once: a fast scroll never waits for the next move
    if (seen.current && line.current) { seen.current.unobserve(line.current); seen.current.observe(line.current); }
  }, [place]);
  // the line under the table: once it is within about two screens, the next rows are drawn
  const end = useCallback((p: HTMLElement | null) => {
    seen.current?.disconnect();
    line.current = p;
    if (!p) return;
    if (typeof IntersectionObserver === "undefined") { showAll(); return; }
    // scrollMargin: the same inside a table that scrolls in a box of its own
    seen.current = new IntersectionObserver((es) => { if (es.some((e) => e.isIntersecting)) more(); },
      { rootMargin: "1600px 0px", scrollMargin: "1600px 0px" } as IntersectionObserverInit);
    seen.current.observe(p);
  // a new observer after each step, for the same reason
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [n, more, showAll]);
  const ref = useCallback((t: HTMLTableElement | null) => {
    el.current?.removeEventListener(NEED, every);
    el.current = t;
    t?.addEventListener(NEED, every);
  }, [every]);
  useEffect(() => () => seen.current?.disconnect(), []);
  const mark: Record<string, string | number> = all ? { [WINDOW]: "" } : n < total ? { "data-lb-total": total } : {};
  return { n, more: all || n < total, all, end, showAll, table: { ref, ...mark } };
}
