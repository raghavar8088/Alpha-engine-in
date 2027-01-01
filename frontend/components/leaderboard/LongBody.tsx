"use client";

// A long table's rows, the ones near the screen first (1 Jan 2027, the owner: "fix this issue across the application, every module listing").
// A table of 500 strategies was 57,000 page elements, all made before anything could be read or clicked. This stands in the place of a
// table's <tbody>{rows.map((r) => <tr>...</tr>)}</tbody>:
//
//   <LongBody rows={rows} of={view}>{(r) => <tr key={r.id}>...</tr>}</LongBody>
//
// `of` names the list: another one starts with its first rows again. Sorting, the filter bar, the tick boxes and the export ask for every
// row by themselves (lbRows.ts). A list of up to 60 is drawn whole, as it always was.
import { useCallback, useLayoutEffect, useRef, type ReactNode } from "react";
import { useDrawnRows } from "./lbRows";

const WHOLE = 60;

export default function LongBody<T>({ rows, of = "", after, children }: { rows: readonly T[]; of?: string; children: (row: T, i: number) => ReactNode;
  /** a row of the page's own after them, as "nothing here yet" */
  after?: ReactNode }) {
  const draw = useDrawnRows(rows.length, of, WHOLE);
  const table = useRef<HTMLTableElement | null>(null);
  const { ref } = draw.table, marks: Record<string, unknown> = draw.table, total = marks["data-lb-total"], windowed = "data-lb-window" in marks;
  const body = useCallback((b: HTMLTableSectionElement | null) => {
    const t = b?.closest("table") ?? null;
    if (t) table.current = t;
    ref(t);
    // a page's own <style jsx> reaches only the elements that carry its class, and this one is not made by the page
    if (b && t) for (const c of Array.from(t.classList)) if (c.startsWith("jsx-")) b.classList.add(c);
  }, [ref]);
  useLayoutEffect(() => {
    const t = table.current;
    if (!t) return;
    if (total) t.setAttribute("data-lb-total", String(total)); else t.removeAttribute("data-lb-total");
    t.toggleAttribute("data-lb-window", windowed);
  }, [total, windowed]);
  useLayoutEffect(() => () => { table.current?.removeAttribute("data-lb-total"); table.current?.removeAttribute("data-lb-window"); }, []);
  return (
    <>
      <tbody ref={body}>{(draw.n < rows.length ? rows.slice(0, draw.n) : rows).map(children)}{after}</tbody>
      {draw.more && (
        // no wider than the table it ends: the line runs out of its cell to the right
        <tfoot ref={draw.end}>
          <tr>
            <td style={{ maxWidth: 0, padding: "10px 12px", overflow: "visible", whiteSpace: "nowrap", textAlign: "left", fontSize: 12, fontWeight: 400, color: "var(--text-muted)", border: 0 }}>
              {draw.all ? "More rows follow as you scroll. " : `${draw.n} of ${rows.length} rows drawn; the next ones follow as you scroll. `}
              <button type="button" onClick={draw.showAll} style={{ marginLeft: 6, padding: "4px 11px", borderRadius: 999, border: "1px solid var(--panel-border)", background: "var(--canvas-soft)",
                color: "var(--text-muted)", fontSize: 12, fontWeight: 600, cursor: "pointer" }}>Show all</button>
            </td>
          </tr>
        </tfoot>
      )}
    </>
  );
}
