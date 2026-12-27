"use client";

// Hands a table row's record to "See strategies together" (Together.tsx): see RowPick in lbRegistry.ts.
import { useLayoutEffect, useRef, type RefObject } from "react";
import { setRowPick, type RowPick } from "./lbRegistry";

/** On an element the row already draws, which must also carry data-lb-pick="". */
export function useRowPick(ref: RefObject<Element | null>, pick: RowPick | null) {
  useLayoutEffect(() => { setRowPick(ref.current, pick); });
}

/** A hidden mark, inside any cell of the row. */
export function RowPickMark({ pick }: { pick: RowPick | null }) {
  const ref = useRef<HTMLSpanElement>(null);
  useRowPick(ref, pick);
  return pick ? <span ref={ref} data-lb-pick="" hidden /> : null;
}
