"use client";

// The prices of a paper desk's open positions (1 Jan 2027, the owner: the pages take too long to load). The server answers at once with the
// last prices it has and reads the new ones behind it; the page asks again until they are in, and says from when the old ones are.
import { useCallback, useEffect, useRef, useState } from "react";

const AGAIN = 2000, OLD = 60_000, MOST = 60;

/** [time of the prices on screen when they are old and the new ones are on their way, call it with each answer]. */
export function useMarks(read: () => void) {
  const [at, setAt] = useState<number | null>(null), timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const stop = () => { if (timer.current) clearTimeout(timer.current); timer.current = null; };
  const again = useRef(read), asked = useRef(0);
  useEffect(() => { again.current = read; asked.current = 0; return stop; }, [read]);          // another account or filter: its own read is under way
  const got = useCallback((d: { refreshing?: boolean; marks_at?: string | null }) => {
    const t = d.refreshing && d.marks_at ? Date.parse(d.marks_at) : NaN;
    const old = Date.now() - t > OLD;
    setAt(old ? t : null);
    stop();
    // Only old prices are asked for again, and once more when the new ones came during the read. Not "until refreshing ends": a slow refresh
    // (20 seconds and more at night) is followed by the next one at once, and the page would ask every 2 seconds for as long as it is open.
    if (old ? asked.current < MOST : d.refreshing && asked.current > 0) timer.current = setTimeout(() => again.current(), AGAIN);
    asked.current = old ? asked.current + 1 : 0;
  }, []);
  return [at, got] as const;
}
