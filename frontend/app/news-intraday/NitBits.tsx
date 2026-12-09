"use client";
// News-Based Intraday Trading: small shared pieces of the page. Every header cell carries a hidden [data-sort-mark] so
// the app-wide SortableTables leaves these React tables alone - they sort themselves (useSort) and re-render on every
// refresh.
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import type { Cell } from "./nitExport";

export type SortState = { key: string; desc: boolean };

/** Sort rows by a column. `get` reads the sort value of a row for a key; nulls always go last. */
export function useSort<T>(rows: T[], get: (r: T, key: string) => unknown, initial: SortState | null) {
  const [sort, setSort] = useState<SortState | null>(initial);
  const sorted = useMemo(() => {
    if (!sort) return rows;
    const out = [...rows];
    out.sort((a, b) => {
      const va = get(a, sort.key);
      const vb = get(b, sort.key);
      const na = va === null || va === undefined || va === "" || (typeof va === "number" && !Number.isFinite(va));
      const nb = vb === null || vb === undefined || vb === "" || (typeof vb === "number" && !Number.isFinite(vb));
      if (na && nb) return 0;
      if (na) return 1;
      if (nb) return -1;
      const c = typeof va === "number" && typeof vb === "number" ? va - vb : String(va).localeCompare(String(vb));
      return sort.desc ? -c : c;
    });
    return out;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rows, sort]);
  const click = (key: string) => setSort((s) => (s && s.key === key ? { key, desc: !s.desc } : { key, desc: true }));
  return { sorted, sort, click };
}

/** A header cell. With `k` and `sort` it sorts its table; it always opts out of the app-wide DOM sort. */
export function Th({ children, k, sort, onSort, title, className }: {
  children?: ReactNode; k?: string; sort?: SortState | null; onSort?: (k: string) => void; title?: string; className?: string;
}) {
  const active = !!k && sort?.key === k;
  return (
    <th title={title} className={`${className ?? ""}${k && onSort ? " sortable" : ""}${active ? " sorted" : ""}`}
      aria-sort={active ? (sort?.desc ? "descending" : "ascending") : undefined}
      onClick={k && onSort ? () => onSort(k) : undefined}>
      <span data-sort-mark="" hidden />
      {children}{active ? <span className="arrow" aria-hidden="true">{sort?.desc ? " ▼" : " ▲"}</span> : null}
    </th>
  );
}

export function Pill({ cls, children, title }: { cls: string; children: ReactNode; title?: string }) {
  return <span className={`pill ${cls}`} title={title}>{children}</span>;
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="empty">{children}</div>;
}

export function ErrorLine({ error, onRetry }: { error: string | null; onRetry?: () => void }) {
  if (!error) return null;
  return (
    <div className="err" role="alert">
      {error} The last good data stays on screen.
      {onRetry && <button type="button" onClick={onRetry}>Retry</button>}
    </div>
  );
}

export function Stat({ label, value, sub, cls }: { label: string; value: ReactNode; sub?: ReactNode; cls?: string }) {
  return (
    <div className={`stat ${cls ?? ""}`}>
      <span className="stat-label">{label}</span>
      <strong className="stat-value">{value}</strong>
      {sub !== undefined && <small>{sub}</small>}
    </div>
  );
}

/** CSV and Excel buttons for one table. `make` builds the rows when clicked (never on render). */
export function ExportButtons({ label, make }: {
  label: string; make: (fmt: "csv" | "xlsx") => void;
}) {
  return (
    <span className="exports" role="group" aria-label={`Export ${label}`}>
      <span className="exports-label">Export {label}</span>
      <button type="button" onClick={() => make("csv")}>CSV</button>
      <button type="button" onClick={() => make("xlsx")}>Excel</button>
    </span>
  );
}

/** A panel that slides over the page from the right. Escape or the backdrop closes it. */
export function Drawer({ title, sub, onClose, children, wide }: {
  title: ReactNode; sub?: ReactNode; onClose: () => void; children: ReactNode; wide?: boolean;
}) {
  useEffect(() => {
    const k = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", k);
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => { window.removeEventListener("keydown", k); document.body.style.overflow = prev; };
  }, [onClose]);
  if (typeof document === "undefined") return null;
  return createPortal(
    <div className="nit nit-drawer-wrap" role="dialog" aria-modal="true" aria-label={typeof title === "string" ? title : "Details"}>
      <div className="nit-backdrop" onClick={onClose} />
      <aside className={`nit-drawer${wide ? " wide" : ""}`}>
        <header>
          <div><h3>{title}</h3>{sub && <p>{sub}</p>}</div>
          <button type="button" className="x" onClick={onClose} aria-label="Close">×</button>
        </header>
        <div className="nit-drawer-body">{children}</div>
      </aside>
    </div>,
    document.body,
  );
}

const MARK: Record<string, string> = { pass: "✓", fail: "✗", wait: "…", na: "–" };
const MARK_WORD: Record<string, string> = { pass: "passed", fail: "failed", wait: "not yet", na: "no data" };

/** Conditions with their result: ✓ passed, ✗ failed, … not yet, – no data (never counted as a pass). */
export function Checks({ checks }: { checks: { name: string; status: string; value?: unknown; need?: string; points?: number; max?: number; group?: string }[] }) {
  if (!checks?.length) return <Empty>No conditions recorded.</Empty>;
  return (
    <table className="checks">
      <thead><tr><Th>Result</Th><Th>Condition</Th><Th>Value</Th><Th>Needs</Th>{checks.some((c) => c.max !== undefined) && <Th>Points</Th>}</tr></thead>
      <tbody>{checks.map((c, i) => (
        <tr key={`${c.name}-${i}`} className={`ck-${c.status}`}>
          <td><span className={`ck ck-${c.status}`} title={MARK_WORD[c.status] ?? c.status}>{MARK[c.status] ?? "?"}</span>{" "}<span className="ck-word">{MARK_WORD[c.status] ?? c.status}</span></td>
          <td>{c.group ? <small className="muted">{c.group.replaceAll("_", " ")} · </small> : null}{c.name}</td>
          <td className="mono">{showValue(c.value)}</td>
          <td className="muted">{c.need || "—"}</td>
          {checks.some((x) => x.max !== undefined) && <td className="mono">{c.max !== undefined ? `${c.points ?? 0} / ${c.max}` : ""}</td>}
        </tr>
      ))}</tbody>
    </table>
  );
}

export function showValue(v: unknown): string {
  if (v === null || v === undefined) return "—";
  if (typeof v === "number") return Number.isFinite(v) ? v.toLocaleString("en-IN", { maximumFractionDigits: 4 }) : "—";
  if (Array.isArray(v)) return v.map(showValue).join(" / ");
  if (typeof v === "object") return JSON.stringify(v);
  return String(v);
}

/** The rows of a table, for its export, as plain cells. */
export const cells = (xs: unknown[]): Cell[] => xs.map((x) =>
  x === null || x === undefined ? "" : typeof x === "number" || typeof x === "string" || typeof x === "boolean" ? x : JSON.stringify(x));
