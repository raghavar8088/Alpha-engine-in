"use client";

// The P&L & Activity Tracker's table (5 Dec 2026): sticky header, sortable and resizable columns, expandable rows, a
// search box and the tab's own filters in one row above it, CSV and Excel export of every row that passes the filters
// (not only those shown), and full screen (Esc leaves it). Read only: it shows rows, it never acts on them.
import { Fragment, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { exportCsv, exportXlsx, type Cell } from "./trackerData";

export type Col<T> = {
  key: string;
  label: string;
  /** the value the column sorts, searches and exports by */
  value: (r: T) => Cell;
  /** what the cell shows (default: the value) */
  render?: (r: T) => ReactNode;
  /** the cell's title (hover) text (default: the value) */
  title?: (r: T) => string | undefined;
  align?: "l" | "r" | "c";
  w?: number;
  help?: string;
  sortable?: boolean;
  /** a column of buttons: nothing to export, no hover text */
  act?: boolean;
  cls?: (r: T) => string;
};

type Props<T> = {
  rows: T[];
  cols: Col<T>[];
  rowKey: (r: T) => string;
  name: string;                       // export file name
  expand?: (r: T) => ReactNode;
  under?: (r: T) => ReactNode;        // a whole row of its own right under a row, or null (1 Jan 2027)
  toolbar?: ReactNode;                // the tab's own filters, in the same row as the search box
  sort?: { key: string; dir: 1 | -1 };
  empty?: ReactNode;
  maxHeight?: number;
  page?: number;
  onRow?: (r: T) => void;
  rowCls?: (r: T) => string;
  caption?: string;
  dim?: boolean;
  note?: ReactNode;
};

const cmp = (a: Cell, b: Cell) => {
  const na = a === null || a === undefined || a === "";
  const nb = b === null || b === undefined || b === "";
  if (na || nb) return na && nb ? 0 : na ? 1 : -1;        // the unknown last, whichever way
  if (typeof a === "number" && typeof b === "number") return a - b;
  return String(a).localeCompare(String(b), "en", { numeric: true });
};

export function DataTable<T>({ rows, cols, rowKey, name, expand, under, toolbar, sort, empty, maxHeight = 560, page = 100,
  onRow, rowCls, caption, dim, note }: Props<T>) {
  const [sk, setSk] = useState<{ key: string; dir: 1 | -1 } | null>(sort ?? null);
  const [q, setQ] = useState("");
  const [open, setOpen] = useState<Set<string>>(() => new Set());
  const [w, setW] = useState<Record<string, number>>({});
  const [full, setFull] = useState(false);
  const [shown, setShown] = useState(page);
  const drag = useRef<{ key: string; x: number; w0: number } | null>(null);

  useEffect(() => setShown(page), [q, sk, page]);            // a poll's new rows keep what is shown
  useEffect(() => {
    if (!full) return;
    const k = (e: KeyboardEvent) => { if (e.key === "Escape") setFull(false); };
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [full]);

  const view = useMemo(() => {
    let out = rows;
    const ql = q.trim().toLowerCase();
    if (ql) {
      out = out.filter((r) => cols.some((c) => {
        const v = c.value(r);
        return v !== null && v !== undefined && String(v).toLowerCase().includes(ql);
      }));
    }
    if (sk) {
      const c = cols.find((x) => x.key === sk.key);
      if (c) out = [...out].sort((a, b) => {
        const va = c.value(a), vb = c.value(b);
        const na = va === null || va === undefined || va === "", nb = vb === null || vb === undefined || vb === "";
        if (na || nb) return cmp(va, vb);
        return sk.dir * cmp(va, vb);
      });
    }
    return out;
  }, [rows, cols, q, sk]);

  const width = (c: Col<T>) => w[c.key] ?? c.w ?? 110;
  const total = (expand ? 34 : 0) + cols.reduce((a, c) => a + width(c), 0);
  const onDown = (e: React.PointerEvent, c: Col<T>) => {
    e.preventDefault();
    e.stopPropagation();
    drag.current = { key: c.key, x: e.clientX, w0: width(c) };
    const move = (ev: PointerEvent) => {
      const d = drag.current;
      if (d) setW((x) => ({ ...x, [d.key]: Math.max(48, Math.round(d.w0 + ev.clientX - d.x)) }));
    };
    const up = () => {
      drag.current = null;
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  };
  const doSort = (c: Col<T>) => {
    if (c.sortable === false) return;
    setSk((s) => (s && s.key === c.key ? { key: c.key, dir: s.dir === 1 ? -1 : 1 } : { key: c.key, dir: -1 }));
  };
  const toggle = (k: string) => setOpen((s) => {
    const n = new Set(s);
    if (n.has(k)) n.delete(k); else n.add(k);
    return n;
  });
  const data = () => view.map((r) => cols.filter((c) => !c.act).map((c) => c.value(r)));
  const head = cols.filter((c) => !c.act).map((c) => c.label);
  const stamp = new Date().toISOString().slice(0, 16).replace(/[:T]/g, "-");

  return (
    <div className={`dtk-tbl${full ? " dtk-tbl-full" : ""}${dim ? " dtk-dim" : ""}`}>
      <div className="dtk-tbl-bar">
        <input className="dtk-search" type="search" value={q} onChange={(e) => setQ(e.target.value)}
          placeholder="Search these rows" aria-label={`Search ${caption ?? name}`} />
        {toolbar}
        <span className="dtk-tbl-n">{q ? `${view.length} of ${rows.length}` : `${rows.length} row${rows.length === 1 ? "" : "s"}`}</span>
        <span className="dtk-tbl-acts">
          <button type="button" className="dtk-btn" onClick={() => exportCsv(`${name}-${stamp}`, head, data())}
            disabled={!view.length} title="Every row that passes the search and filters, as CSV">CSV</button>
          <button type="button" className="dtk-btn" onClick={() => exportXlsx(`${name}-${stamp}`, name, head, data())}
            disabled={!view.length} title="Every row that passes the search and filters, as an Excel workbook">Excel</button>
          <button type="button" className="dtk-btn" onClick={() => setFull((f) => !f)} aria-pressed={full}
            title={full ? "Leave full screen (Esc)" : "Full screen"}>{full ? "Exit full screen" : "Full screen"}</button>
        </span>
      </div>
      {note ? <div className="dtk-tbl-note">{note}</div> : null}
      <div className="dtk-tbl-scroll" style={full ? undefined : { maxHeight }}>
        <table style={{ width: total, minWidth: "100%" }}>
          {caption ? <caption className="dtk-sr">{caption}</caption> : null}
          <colgroup>
            {expand ? <col style={{ width: 34 }} /> : null}
            {cols.map((c) => <col key={c.key} style={{ width: width(c) }} />)}
          </colgroup>
          <thead>
            <tr>
              {/* data-sort-mark: the app-wide table sorter (components/SortableTables) leaves a header that has one alone;
                  this table sorts its own rows (moving rows in the page would split an opened row from its details) */}
              {expand ? <th className="c" aria-label="Details"><span data-sort-mark="" hidden /></th> : null}
              {cols.map((c) => {
                const on = sk?.key === c.key;
                return (
                  <th key={c.key} className={c.align ?? "r"}
                    aria-sort={on ? (sk!.dir === 1 ? "ascending" : "descending") : c.sortable === false ? undefined : "none"}>
                    {c.sortable === false ? <span className="dtk-th">{c.label}</span> : (
                      <button type="button" className="dtk-th" onClick={() => doSort(c)} title={c.help ?? `Sort by ${c.label}`}>
                        {c.label}{on ? <span aria-hidden="true">{sk!.dir === 1 ? " ▲" : " ▼"}</span> : null}
                      </button>
                    )}
                    <span className="dtk-rsz" onPointerDown={(e) => onDown(e, c)} role="separator" aria-orientation="vertical"
                      aria-label={`Resize ${c.label}`} />
                    <span data-sort-mark="" hidden />
                  </th>
                );
              })}
            </tr>
          </thead>
          <tbody>
            {view.slice(0, shown).map((r) => {
              const k = rowKey(r);
              const isOpen = open.has(k);
              return (
                <Fragment key={k}>
                  <tr className={`${rowCls ? rowCls(r) : ""}${onRow ? " dtk-click" : ""}${isOpen ? " dtk-open" : ""}`}
                    onClick={onRow ? () => onRow(r) : undefined}>
                    {expand ? (
                      <td className="c">
                        <button type="button" className="dtk-exp-btn" aria-expanded={isOpen} aria-label={isOpen ? "Hide details" : "Show details"}
                          onClick={(e) => { e.stopPropagation(); toggle(k); }}>{isOpen ? "▾" : "▸"}</button>
                      </td>
                    ) : null}
                    {cols.map((c) => {
                      const v = c.value(r);
                      const t = c.act ? undefined : c.title ? c.title(r) : v === null || v === undefined ? undefined : String(v);
                      return (
                        <td key={c.key} className={`${c.align ?? "r"} ${c.cls ? c.cls(r) : ""}`} title={t}>
                          {c.render ? c.render(r) : v === null || v === undefined || v === "" ? "—" : String(v)}
                        </td>
                      );
                    })}
                  </tr>
                  {isOpen && expand ? (
                    <tr className="dtk-exp-row">
                      <td colSpan={cols.length + 1}><div className="dtk-exp">{expand(r)}</div></td>
                    </tr>
                  ) : null}
                  {under?.(r)}
                </Fragment>
              );
            })}
          </tbody>
        </table>
        {!view.length ? <div className="dtk-empty">{rows.length ? "No row matches the search." : empty ?? "Nothing here."}</div> : null}
      </div>
      {view.length > shown ? (
        <div className="dtk-more">
          <button type="button" className="dtk-btn" onClick={() => setShown((s) => s + page)}>
            {`Show ${Math.min(page, view.length - shown)} more`}
          </button>
          <span>{` ${shown} of ${view.length} shown`}</span>
        </div>
      ) : null}
    </div>
  );
}

/** A small key–value list (expanded rows, drawers). */
export function KV({ items }: { items: [string, ReactNode][] }) {
  return (
    <dl className="dtk-kv">
      {items.map(([k, v]) => (
        <Fragment key={k}>
          <dt>{k}</dt>
          <dd>{v === null || v === undefined || v === "" ? "—" : v}</dd>
        </Fragment>
      ))}
    </dl>
  );
}
