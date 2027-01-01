"use client";

// The prices of a paper desk's open positions (1 Jan 2027, the owner: the pages take too long to load). The server answers at once with the
// last prices it has and reads the new ones behind it; the page asks again until they are in, and says from when the old ones are.
import { useCallback, useEffect, useRef, useState } from "react";

const AGAIN = 2000, OLD = 60_000;

/** [time of the prices on screen when they are old and the new ones are on their way, call it with each answer]. */
export function useMarks(read: () => void) {
  const [at, setAt] = useState<number | null>(null), timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const stop = () => { if (timer.current) clearTimeout(timer.current); timer.current = null; };
  const again = useRef(read);
  useEffect(() => { again.current = read; return stop; }, [read]);          // another account or filter: its own read is under way
  const got = useCallback((d: { refreshing?: boolean; marks_at?: string | null }) => {
    const t = d.refreshing && d.marks_at ? Date.parse(d.marks_at) : NaN;
    setAt(Date.now() - t > OLD ? t : null);
    stop();
    if (d.refreshing) timer.current = setTimeout(() => again.current(), AGAIN);
  }, []);
  return [at, got] as const;
}
