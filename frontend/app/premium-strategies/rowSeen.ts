"use client";

// 13 Dec 2026 (the owner's Monthly performance and Equity curve columns on the Delta Exchange Live Trading module's
// strategies tables, which run to 344 rows on the gold desk): a cell's chart is drawn once its ROW comes within a
// screen or so of the view, and then stays. One IntersectionObserver serves every cell on the page. The row, not the
// cell, is watched: the table scrolls sideways inside its card, and a cell scrolled out of the card must still be ready
// when the owner scrolls to it. Where IntersectionObserver is missing, everything is drawn at once.
import { useEffect, useRef, useState, type RefObject } from "react";

const waiting = new Map<Element, Set<() => void>>();
let io: IntersectionObserver | null = null;

function watch(el: Element, cb: () => void): () => void {
  if (typeof IntersectionObserver === "undefined") { cb(); return () => {}; }
  if (!io) {
    io = new IntersectionObserver((entries) => {
      for (const e of entries) {
        if (!e.isIntersecting) continue;
        const cbs = waiting.get(e.target);
        waiting.delete(e.target);
        io?.unobserve(e.target);
        cbs?.forEach((f) => f());
      }
    }, { rootMargin: "800px 0px", scrollMargin: "800px 0px" } as IntersectionObserverInit); // scrollMargin: inside a table that scrolls in its own box
  }
  let cbs = waiting.get(el);
  if (!cbs) { cbs = new Set(); waiting.set(el, cbs); io.observe(el); }
  cbs.add(cb);
  return () => {
    const s = waiting.get(el);
    if (!s) return;
    s.delete(cb);
    if (!s.size) { waiting.delete(el); io?.unobserve(el); }
  };
}

/** [a ref for the cell's own element, whether its row has come near the view yet]; `now`: it need not wait for that. */
export function useRowSeen<T extends HTMLElement>(now = false): [RefObject<T | null>, boolean] {
  const ref = useRef<T | null>(null);
  const [seen, setSeen] = useState(false);
  useEffect(() => {
    if (now || seen || !ref.current) return;
    return watch(ref.current.closest("tr") ?? ref.current, () => setSeen(true));
  }, [now, seen]);
  return [ref, now || seen];
}
