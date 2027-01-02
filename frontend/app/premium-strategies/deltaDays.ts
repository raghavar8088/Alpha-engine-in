"use client";

// The Delta Exchange Live Trading module's daily records (2 Dec 2026, the owner's ask: the Premium Strategies
// leaderboard's daily boxes, win/loss days and "View all details" on its strategies tables, bitcoin and gold desks).
// Read only, from GET /api/premium-paper/live/desk/{desk}/days: each strategy's real-money P&L by IST day - the day a
// real trade CLOSED, as the desk counts its Trading days, so a strategy's days add up to its Net P&L - and, with
// ?key=acct|mkt, that strategy's every real trade. A server without the route answers "Not Found": the page then shows
// the tables as before.
import { useEffect, useRef, useState } from "react";
import { apiFetch } from "../../lib/api";
import type { DbdTrade } from "./dailyPnl";
import type { StripDay } from "./dailyStrip";
import { plusTrade, type Extra } from "./factorMath";

/** One real trade as the server keeps it: `pnl_usd` is after Delta's fees, `fees` those fees, `book` the desk it was on. */
export type RealTrade = { id: string; acct: string; mkt: string; product?: string; side?: number; contracts?: number | null;
  fill?: number | null; exit_price?: number | null; mark?: number | null; status: string; pnl_usd?: number | null;
  unrealised_usd?: number | null; close_reason?: string | null; opened_at?: number | null; closed_at?: number | null;
  created_at?: number | null; day_closed?: string | null; book?: string | null; fees?: number | null };
type DaysResp = { configured_db?: boolean; days?: Record<string, [string, number, number, number][]>; trades?: RealTrade[] };
export type DeskDays = { days: Record<string, StripDay[]> | null; state: "loading" | "ok" | "missing" | "error" };

const url = (desk: string, key?: string) =>
  `/api/premium-paper/live/desk/${encodeURIComponent(desk)}/days${key ? `?key=${encodeURIComponent(key)}` : ""}`;
const missing = (e: unknown) => e instanceof Error && /not found/i.test(e.message);

// one read per desk and stamp, shared by every view (tab) of that desk
const cache = new Map<string, { stamp: string; p: Promise<DaysResp> }>();
function read(desk: string, stamp: string): Promise<DaysResp> {
  const hit = cache.get(desk);
  if (hit && hit.stamp === stamp) return hit.p;
  const p = apiFetch(url(desk)) as Promise<DaysResp>;
  cache.set(desk, { stamp, p });
  p.catch(() => { if (cache.get(desk)?.p === p) cache.delete(desk); });
  return p;
}

/** Every strategy's days on a desk, keyed "acct|mkt", oldest first; read again when `stamp` changes (the shown
 *  strategies' closed real trades). `desk` undefined: nothing is read (the Premium Strategies page's copy). */
export function useDeskDays(desk: string | undefined, stamp: string): DeskDays {
  const [st, setSt] = useState<DeskDays>({ days: null, state: "loading" });
  useEffect(() => {
    if (!desk) return;
    let live = true;
    read(desk, stamp).then((r) => {
      if (!live) return;
      if (!r?.days) { setSt((x) => ({ days: x.days, state: "error" })); return; }
      setSt({ state: "ok", days: Object.fromEntries(Object.entries(r.days).map(([k, xs]) =>
        [k, xs.map(([date, trades, wins, pnl]) => ({ date, pnl, trades, wins }))])) });
    }).catch((e) => { if (live) setSt((x) => ({ days: x.days, state: missing(e) ? "missing" : "error" })); });
    return () => { live = false; };
  }, [desk, stamp]);
  return st;
}

/** Several desks' days at once, by desk, each as useDeskDays reads it - the same read and cache, so a desk's own tab and
 *  these share one read when they give the same stamp (13 Dec 2026: the Delta page's Total strategies tabs). A desk not
 *  answered yet is absent. */
export function useDesksDays(list: { desk: string; stamp: string }[]): Record<string, DeskDays> {
  const sig = JSON.stringify(list.map((x) => [x.desk, x.stamp]));
  const [st, setSt] = useState<Record<string, DeskDays>>({});
  useEffect(() => {
    let live = true;
    for (const [desk, stamp] of JSON.parse(sig) as [string, string][]) {
      read(desk, stamp).then((r) => {
        if (!live) return;
        setSt((x) => ({ ...x, [desk]: !r?.days ? { days: x[desk]?.days ?? null, state: "error" } : { state: "ok",
          days: Object.fromEntries(Object.entries(r.days).map(([k, xs]) => [k, xs.map(([date, trades, wins, pnl]) => ({ date, pnl, trades, wins }))])) } }));
      }).catch((e) => {
        if (live) setSt((x) => ({ ...x, [desk]: { days: x[desk]?.days ?? null, state: missing(e) ? "missing" : "error" } }));
      });
    }
    return () => { live = false; };
  }, [sig]);
  return st;
}

/** One strategy day with its winning trades kept: the same read as useDeskDays. */
export type DayRow = { date: string; trades: number; wins: number; pnl: number };

/** 6 Dec 2026 (the Delta Exchange Live Trading module's equity panel): the desk's /days with each day's wins, keyed
 *  "acct|mkt", from the same read (and cache) as useDeskDays, so the strategies table and the panel share one read when
 *  they give the same stamp. Rows of another desk are never returned while this one loads. */
export function useDeskDayRows(desk: string | undefined, stamp: string): { rows: Record<string, DayRow[]> | null;
  state: DeskDays["state"] } {
  const [st, setSt] = useState<{ desk?: string; rows: Record<string, DayRow[]> | null; state: DeskDays["state"] }>(
    { rows: null, state: "loading" });
  useEffect(() => {
    if (!desk) return;
    let live = true;
    read(desk, stamp).then((r) => {
      if (!live) return;
      if (!r?.days) { setSt((x) => ({ desk, rows: x.desk === desk ? x.rows : null, state: "error" })); return; }
      setSt({ desk, state: "ok", rows: Object.fromEntries(Object.entries(r.days).map(([k, xs]) =>
        [k, xs.map(([date, trades, wins, pnl]) => ({ date, trades, wins, pnl }))])) });
    }).catch((e) => {
      if (live) setSt((x) => ({ desk, rows: x.desk === desk ? x.rows : null, state: missing(e) ? "missing" : "error" }));
    });
    return () => { live = false; };
  }, [desk, stamp]);
  return st.desk === desk ? { rows: st.rows, state: st.state } : { rows: null, state: "loading" };
}

/** "2026-12-02" of an epoch second, in India time. */
const istDay = (t: number | null | undefined) => (t ? new Date((t + 19800) * 1000).toISOString().slice(0, 10) : "");

/** A strategy's every real trade, closed and open, newest first, as the server keeps them (25 Dec 2026: the ticked
 *  strategies' combined view adds several strategies' up): its trades on every book of `desk`'s Delta account that lists
 *  it. An answer without them is an error, never "no trade". */
export async function loadRealRows(desk: string, key: string): Promise<RealTrade[]> {
  const r = (await apiFetch(url(desk, key))) as DaysResp;
  if (!Array.isArray(r?.trades)) throw new Error("the server sent no trades");
  return r.trades;
}

/** What the closed real trades of several strategies say one by one (the column "Profit without top 5 trades", factors.tsx), by key: three strategies at a
 *  time, only those with more than five trades, and again only when its number of closed trades has changed. Shown some at a time: each change draws the table. */
export function useRealExtras(desk: string | undefined, picks: [key: string, closed: number][]): Record<string, { n: number; x: Extra }> {
  const sig = desk ? JSON.stringify([desk, picks.filter(([, n]) => n > 5)]) : "";
  const [st, setSt] = useState<Record<string, { n: number; x: Extra }>>({});
  const had = useRef(st);
  useEffect(() => { had.current = st; }, [st]);
  useEffect(() => {
    if (!sig) return;
    let live = true, got: Record<string, { n: number; x: Extra }> = {};
    const [of, all] = JSON.parse(sig) as [string, [string, number][]], list = all.filter(([key, n]) => had.current[key]?.n !== n);
    const show = () => { const now = got; got = {}; if (live && Object.keys(now).length) setSt((o) => ({ ...o, ...now })); };
    const some = async () => {
      for (let p = list.shift(); p && live; p = list.shift()) {
        try {
          const done = (await loadRealRows(of, p[0])).filter((t) => t.status === "closed");
          got[p[0]] = { n: done.length, x: done.reduce((s, t) => plusTrade(s, t.pnl_usd ?? 0), { sq: 0, top: [] } as Extra) };
          if (Object.keys(got).length >= 20) show();
        } catch { /* its cell keeps waiting; the next closed trade asks again */ }
      }
    };
    Promise.all([some(), some(), some()]).then(show);
    return () => { live = false; };
  }, [sig]);
  return st;
}

/** A strategy's every real trade on a desk, newest first, as View all details reads trades: a closed one on the IST day
 *  it closed with its net P&L after Delta's fees, an open one with its P&L now (it counts in no day). Since 5 Dec 2026
 *  the server sends its trades on every book that lists it: `label` names another book's after the symbol. */
export async function loadRealTrades(desk: string, key: string, label?: (book: string) => string): Promise<DbdTrade[]> {
  const r = (await apiFetch(url(desk, key))) as DaysResp;
  return (r?.trades ?? []).map((t) => {
    const open = t.status !== "closed";
    return {
      id: t.id, date: t.day_closed || istDay(t.closed_at), open, mkt: t.mkt,
      sym: `${t.product ?? t.mkt}${t.book && t.book !== desk ? ` · ${label ? label(t.book) : t.book}` : ""}`,
      pnl: open ? (t.unrealised_usd ?? 0) : (t.pnl_usd ?? 0),
      side: t.side, qty: t.contracts ?? null, entry: t.fill ?? null, exit: t.exit_price ?? null, last: t.mark ?? null,
      entry_t: t.opened_at ?? t.created_at ?? null, exit_t: t.closed_at ?? null,
      reason: open ? null : (t.close_reason ?? null),
    };
  });
}
