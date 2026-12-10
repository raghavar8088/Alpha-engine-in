"use client";

// "Also on Premium Crypto Desk / Premium Gold Desk" (9 Dec 2026, the owner's ask). The Delta Exchange Live Trading
// module's Main Desk labels a strategy that is also on one of its two desks with a Delta sub-account of their own; the
// owner asked for the same label where the strategy lives and paper trades:
//   - Premium Strategies: the Crypto and Gold boards (its paper book there, `${id}|${mkt}`) and All accounts (its own
//     paper account, every market of it);
//   - the Gold Desk: the Strategy Factory tab and Factory Top 1-25 (a Strategy Factory strategy, by its SF id).
// Read only: GET /api/premium-paper/live/desk/{premium_crypto_desk | premium_gold_desk}, shared for two minutes and read
// again every two minutes; a desk that cannot be read (404 on a server without it) is left out, and a page with neither
// shows nothing extra. The desks' names and tabs are those of delta-live/SubDesk.tsx (kept apart so these pages do not
// load the Delta page's code).
import { useEffect, useState } from "react";
import { apiFetch } from "../lib/api";

export type SubDeskListing = { label: string; view: string; mode: string; on: boolean; lots: number | null };
export type SubDeskTags = {
  book: Map<string, SubDeskListing[]>;     // a Premium paper book, `${acct}|${mkt}`
  acct: Map<string, SubDeskListing[]>;     // a Premium paper account, every market of it
  sf: Map<string, SubDeskListing[]>;       // a Gold Desk Strategy Factory strategy, by its SF id
};

const SUB_DESKS = [
  { key: "premium_crypto_desk", view: "premium-crypto", label: "Premium Crypto Desk" },
  { key: "premium_gold_desk", view: "premium-gold", label: "Premium Gold Desk" },
] as const;
const TTL_MS = 120_000;
let cache: { at: number; p: Promise<SubDeskTags> } | null = null;

type DeskPick = { acct?: string; mkt?: string; src?: string | null; cfg?: { on?: boolean; contracts?: number | null } | null };
type DeskStatus = { mode?: string; picks?: DeskPick[] };

function add(m: Map<string, SubDeskListing[]>, k: string, x: SubDeskListing) {
  const l = m.get(k) ?? [];
  if (!l.some((y) => y.view === x.view)) l.push(x);
  m.set(k, l);
}

async function load(): Promise<SubDeskTags> {
  const out: SubDeskTags = { book: new Map(), acct: new Map(), sf: new Map() };
  const got = await Promise.allSettled(SUB_DESKS.map((d) => apiFetch(`/api/premium-paper/live/desk/${d.key}`)));
  got.forEach((r, i) => {
    if (r.status !== "fulfilled") return;
    const s = (r.value ?? {}) as DeskStatus;
    const d = SUB_DESKS[i];
    for (const p of s.picks ?? []) {
      if (!p.acct || !p.mkt || p.src === "gold_h1") continue;   // the Gold Desk's H1 templates: no page here lists them
      const x = { label: d.label, view: d.view, mode: s.mode ?? "off", on: p.cfg?.on !== false, lots: p.cfg?.contracts ?? null };
      if (p.src === "gold_sf") { add(out.sf, p.acct, x); continue; }
      add(out.book, `${p.acct}|${p.mkt}`, x);
      add(out.acct, p.acct, x);
    }
  });
  return out;
}

/** Both sub-account desks' strategies, or null while loading or when not enabled. */
export function useSubDeskTags(enabled = true): SubDeskTags | null {
  const [tags, setTags] = useState<SubDeskTags | null>(null);
  useEffect(() => {
    if (!enabled) { setTags(null); return; }
    let live = true;
    let seq = 0;   // only the latest read's answer is shown
    const read = () => {
      const n = ++seq;
      if (!cache || Date.now() - cache.at > TTL_MS) cache = { at: Date.now(), p: load() };
      cache.p.then((m) => { if (live && n === seq) setTags(m); }).catch(() => { if (live && n === seq) setTags(null); });
    };
    read();
    const t = setInterval(read, TTL_MS);
    // a strategy added to or removed from a desk (DeltaAddPick.tsx, 10 Dec 2026): read both desks again now
    const changed = () => { cache = null; read(); };
    window.addEventListener("delta-picks-changed", changed);
    return () => { live = false; clearInterval(t); window.removeEventListener("delta-picks-changed", changed); };
  }, [enabled]);
  return tags;
}

const stateOf = (a: SubDeskListing) =>
  a.mode === "shadow" ? "shadow" : a.mode !== "live" ? "desk off" : !a.on ? "switched off there"
    : `live · ${a.lots ?? 1} lot${(a.lots ?? 1) === 1 ? "" : "s"}`;

/** The green label under the strategy's name, the Main Desk's own: "● Also on Premium Gold Desk  live · 50 lots",
 *  linking to that desk's tab. */
export function DeltaSubDeskTags({ list }: { list?: SubDeskListing[] | null }) {
  if (!list?.length) return null;
  return (
    <div data-subdesk-tags="" style={{ display: "flex", flexWrap: "wrap", gap: 4, marginTop: 4 }}>
      {list.map((a) => (
        <a key={a.view} href={`/delta-live?view=${a.view}`} onClick={(e) => e.stopPropagation()}
          title={`Also on the ${a.label} (Delta Exchange Live Trading): it trades real money there too, on that desk's own Delta sub-account, at that desk's own switch and lots. This row is its paper record. Open the desk's tab.`}
          style={{ display: "inline-flex", alignItems: "center", gap: 5, padding: "1px 8px", borderRadius: 999, fontSize: 11.5,
            fontWeight: 700, color: "var(--gain)", background: "var(--gain-dim)", textDecoration: "none", whiteSpace: "nowrap" }}>
          <span aria-hidden="true" style={{ fontSize: 8 }}>●</span>{`Also on ${a.label}`}
          <span style={{ fontWeight: 600, opacity: 0.85 }}>{stateOf(a)}</span>
        </a>
      ))}
    </div>
  );
}
