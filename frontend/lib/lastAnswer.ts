"use client";

// A slow read's last answer, shown at once on the next visit with its time, until the server's new one is here (1 Jan 2027, the owner: the
// module listings take too long to load). Some reads take seconds whatever the page does: 500 live quotes, a record of 4,500 accounts.
//
// Kept in this browser only; the sign-in form deletes it, as it does the boards (premium-strategies/boardPack.ts), so nothing is left on a
// device that was logged out. Not for a page with real orders or positions: there an old number could be acted on.
//
//   const [get, asOf] = useLastFirst();
//   await get("screen", `bullish|${index}`, () => fetchBullishStocks(index), setData);      // setData is called once or twice
//   <AsOfNote at={asOf} />                                                                  // says from when it is, while it is the old one
import { useCallback, useMemo, useRef, useState } from "react";

const DB = "last-answers", OLDEST = 4 * 86400_000;
type Kept = { at: number; data: unknown };

function store<T>(mode: IDBTransactionMode, ask: (s: IDBObjectStore) => IDBRequest<T>): Promise<T | undefined> {
  return new Promise((done) => {
    try {
      const o = indexedDB.open(DB, 1);
      o.onupgradeneeded = () => { o.result.createObjectStore("answers"); };
      o.onerror = () => done(undefined);
      o.onsuccess = () => {
        try {
          const q = ask(o.result.transaction("answers", mode).objectStore("answers"));
          q.onsuccess = () => { done(q.result); o.result.close(); };
          q.onerror = () => { done(undefined); o.result.close(); };
        } catch { done(undefined); o.result.close(); }
      };
    } catch { done(undefined); }
  });
}

/** Nothing of it stays in this browser: the sign-in form calls it, which every log-out and every ended sign-in lead to. */
export function forgetAnswers() {
  try { indexedDB.deleteDatabase(DB); } catch { /* no storage: nothing was kept */ }
}

const istDay = (ms: number) => new Date(ms + 19800_000).toISOString().slice(0, 10);

/** [read one answer, when the oldest one on screen was read (null: all are the server's own)]. `slot`: the page's list that the answer fills;
 *  `key`: which answer it is (another index, another day); `show`: called with the kept answer and its time, then with the server's and null.
 *  A later read of the same key (a page refreshes itself) goes straight to the server; an answer for a key that was left meanwhile is
 *  dropped. `early`: the time of an answer that the server marks as its last one (`?ready=1`), null for a new one: shown
 *  the same way and asked for again. Fails as `read` does, and the kept answer stays on screen with its time. */
export function useLastFirst() {
  const want = useRef(new Map<string, string>()), have = useRef(new Map<string, string>());
  const [ats, setAts] = useState<Record<string, number | null>>({});
  const get = useCallback(async <T,>(slot: string, key: string, read: () => Promise<T>, show: (data: T, at: number | null) => void, o: { today?: boolean; early?: (data: T) => number | null } = {}): Promise<void> => {
    want.current.set(slot, key);
    const put = (data: T, at: number | null) => {
      if (want.current.get(slot) !== key) return;
      have.current.set(slot, key);
      show(data, at);
      setAts((x) => ((x[slot] ?? null) === at ? x : { ...x, [slot]: at }));
    };
    let here = false, shown = 0;
    const first = have.current.get(slot) !== key;
    if (first) {
      store<Kept>("readonly", (s) => s.get(key)).then((k) => {
        if (k && !here && k.at > shown && Date.now() - k.at < OLDEST && (!o.today || istDay(k.at) === istDay(Date.now()))) { shown = k.at; put(k.data as T, k.at); }
      });
    }
    let data = await read();
    for (let n = 0; o.early; n += 1) {                                     // the server's own last answer, its new one is being read behind it
      const at = o.early(data);
      if (at === null) break;
      if (first && at > shown) { shown = at; put(data, at); }
      if (n === 15) return;
      await new Promise((go) => setTimeout(go, 2000));
      if (want.current.get(slot) !== key) return;
      data = await read();
    }
    here = true;
    put(data, null);
    store("readwrite", (s) => s.put({ at: Date.now(), data }, key));
  }, []);
  const asOf = useMemo(() => Object.values(ats).reduce<number | null>((m, x) => (x === null ? m : m === null ? x : Math.min(m, x)), null), [ats]);
  return [get, asOf] as const;
}
