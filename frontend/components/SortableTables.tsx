"use client";

import { useEffect } from "react";
import { needRows, rowsMissing } from "./leaderboard/lbRows";

/**
 * Makes every table in the app sortable, without touching any of them.
 *
 * There are 93 tables here. Converting each to a shared <SortableTable> would mean
 * rewriting 93 blocks of JSX and their data flow — a very large mechanical change with a
 * real chance of breaking pages that currently work. This mounts once in the root layout
 * and upgrades tables in place: it adds the sort affordance to each header and reorders
 * the existing rows on click. A table added later is picked up automatically, so this
 * cannot fall out of date the way an enumerated list would.
 *
 * WHY REORDERING DOM ROWS IS SAFE HERE. React identifies rows by key, not by DOM position,
 * and updates cell text in place. Moving a <tr> does not confuse that. What DOES undo the
 * order is React replacing the row set on a data refresh — which is what the
 * MutationObserver is for: after any change to a tbody, the active sort is re-applied.
 *
 * VALUE PARSING IS THE WHOLE PROBLEM. These tables are full of "₹1,04,305", "+2.4%",
 * "−₹738", "2026-08-20" and "—". Sorting those as strings puts ₹9 above ₹1,00,000 and
 * scatters negatives. So each cell is parsed to a number where it plausibly is one —
 * stripping the rupee sign, Indian digit grouping, percent signs and the U+2212 minus this
 * app renders — and blanks always sink to the bottom regardless of direction, because an
 * empty cell is not "smallest", it is "unknown".
 */

const NUM_RE = /^[+\-−(]?\s*[₹$]?\s*[\d,]*\.?\d+\s*%?\)?$/;

function parseCell(raw: string): number | string | null {
  const t = raw.trim();
  if (!t || t === "—" || t === "-" || t === "–" || t === "n/a" || t === "N/A") return null;

  // ISO dates sort correctly as strings and must not be mistaken for numbers.
  if (/^\d{4}-\d{2}-\d{2}/.test(t)) return t;

  if (NUM_RE.test(t)) {
    const neg = t.startsWith("-") || t.startsWith("−") || t.startsWith("(");
    const cleaned = t.replace(/[₹$,%()\s+\-−]/g, "");
    if (cleaned === "") return null;
    const n = Number(cleaned);
    if (Number.isFinite(n)) return neg ? -n : n;
  }
  return t.toLowerCase();
}

function compare(a: number | string | null, b: number | string | null, dir: 1 | -1): number {
  // Unknowns sink, always — flipping direction should not promote missing data to the top.
  if (a === null && b === null) return 0;
  if (a === null) return 1;
  if (b === null) return -1;
  if (typeof a === "number" && typeof b === "number") return (a - b) * dir;
  return String(a).localeCompare(String(b)) * dir;
}

// The sorted column is remembered by its header CELL, not its position: a column that appears once its data loads
// (the Rank, a leaderboard's Daily performance) shifts the positions of the ones after it (6 Dec 2026).
type State = { th: HTMLTableCellElement; dir: 1 | -1 };
const active = new WeakMap<HTMLTableElement, State>();
const wired = new WeakSet<HTMLTableElement>();

function columnOf(table: HTMLTableElement, th: HTMLTableCellElement): number {
  const head = table.tHead?.rows[0];
  return head ? Array.from(head.cells).indexOf(th) : -1;
}

function applySort(table: HTMLTableElement) {
  const st = active.get(table);
  const tbody = table.tBodies[0];
  if (!st || !tbody) return;
  const index = columnOf(table, st.th);
  if (index < 0) return;
  const all = Array.from(tbody.rows);
  // a row that belongs under another one (data-under = that row's data-fold; 1 Jan 2027: the Delta tables' Premium
  // Strategies View) is not sorted: it stays right under it
  const under = all.filter((r) => r.dataset.under !== undefined);
  const rows = under.length ? all.filter((r) => r.dataset.under === undefined) : all;
  if (rows.length < 2 && !under.length) return;

  // a cell may name its own sort value in data-sort (13 Dec 2026: a chart cell, whose text is not its value); "" = none
  const keyed = rows.map((row) => ({
    row,
    key: parseCell(row.cells[index]?.dataset.sort ?? row.cells[index]?.textContent ?? ""),
  }));
  // Stable: equal keys keep the order the page produced them in.
  keyed.sort((x, y) => compare(x.key, y.key, st.dir));
  // Already in this order: leave the rows alone. Moving them would wake the observer below, which sorts again, without end (25 Dec 2026).
  let order = keyed.map((k) => k.row);
  if (under.length) {
    const of = new Map(under.map((r) => [r.dataset.under, r]));
    order = order.flatMap((r) => { const u = r.dataset.fold === undefined ? undefined : of.get(r.dataset.fold); return u ? [r, u] : [r]; });
    if (order.length !== all.length) return;      // a row between two draws: the next change sorts again
  }
  if (order.every((r, i) => r === all[i])) return;
  const frag = document.createDocumentFragment();
  for (const r of order) frag.appendChild(r);
  tbody.appendChild(frag);
}

function paintHeaders(table: HTMLTableElement) {
  const st = active.get(table);
  const head = table.tHead?.rows[0];
  if (!head) return;
  Array.from(head.cells).forEach((th) => {
    const mark = th.querySelector<HTMLElement>("[data-sort-mark]");
    if (!mark) return;
    if (st && st.th === th) {
      mark.textContent = st.dir === 1 ? "▲" : "▼";
      mark.style.opacity = "1";
    } else {
      mark.textContent = "▲▼";
      mark.style.opacity = "0.28";
    }
  });
}

function wireHeader(table: HTMLTableElement, th: HTMLTableCellElement) {
  if (th.querySelector("[data-sort-mark]")) return;
  th.style.cursor = "pointer";
  th.style.userSelect = "none";
  th.title = "Sort by this column";
  const mark = document.createElement("span");
  mark.setAttribute("data-sort-mark", "");
  mark.textContent = "▲▼";
  mark.style.cssText = "margin-left:5px;font-size:8.5px;letter-spacing:-1px;opacity:.28;";
  th.appendChild(mark);

  th.addEventListener("click", () => {
    const cur = active.get(table);
    // Same column toggles direction; a new column starts ascending.
    const next: State = cur && cur.th === th ? { th, dir: cur.dir === 1 ? -1 : 1 } : { th, dir: 1 };
    active.set(table, next);
    needRows(table);                  // a long board draws only its first rows: it is sorted when the others are there (the observer below)
    if (!rowsMissing(table)) applySort(table);
    paintHeaders(table);
  });
}

function wire(table: HTMLTableElement) {
  if (table.hasAttribute("data-no-sort")) return;      // a table of one row
  const head = table.tHead?.rows[0];
  if (wired.has(table)) {
    // a header cell that appeared after the table was wired (a column shown once its data loads) gets its mark too -
    // unless the table opted out (a hidden [data-sort-mark] in its header cells: it sorts itself)
    if (head && !head.querySelector("[data-sort-mark][hidden]")) {
      Array.from(head.cells).forEach((th) => wireHeader(table, th));
    }
    return;
  }
  const tbody = table.tBodies[0];
  if (!head || !tbody || tbody.rows.length === 0) return;   // wait for real content
  wired.add(table);

  Array.from(head.cells).forEach((th) => wireHeader(table, th));

  // React swaps row contents on every refresh; re-apply whatever the user chose.
  const obs = new MutationObserver(() => {
    if (!active.get(table)) return;
    if (rowsMissing(table)) { needRows(table); return; }      // the first twelve by rank are not the first twelve of a sort
    window.requestAnimationFrame(() => applySort(table));
  });
  obs.observe(tbody, { childList: true });
}

export default function SortableTables() {
  useEffect(() => {
    const scan = () => document.querySelectorAll<HTMLTableElement>("table").forEach(wire);
    scan();
    // Tables mount late (tab switches, async loads), so keep watching the tree.
    const obs = new MutationObserver(() => window.requestAnimationFrame(scan));
    obs.observe(document.body, { childList: true, subtree: true });
    return () => obs.disconnect();
  }, []);
  return null;
}
