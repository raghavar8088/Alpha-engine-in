"use client";

// "Part of Delta Live" (7 Dec 2026, the owner's ask): on the Premium Strategies Crypto and Gold leaderboards, a green
// line under a strategy's name when the Delta Exchange Live Trading module lists it on one of its desks (a pick is the
// paper book `${acct}|${mkt}`, the same key as the leaderboard's row). Read only: GET /api/premium-paper/live/desk/{desk}
// for that market's desks, shared for two minutes; a desk that cannot be read is left out, and a board with none shows
// nothing extra.
import { useEffect, useState } from "react";
import { apiFetch } from "../../lib/api";

export type DeltaDesk = "crypto" | "premium_btc" | "premium_set01" | "gold" | "premium_gold" | "premium_gold_set01";
export type DeltaListing = { desk: DeltaDesk; on: boolean };
export type DeltaPicks = Map<string, DeltaListing[]>;

const DESKS_OF: Record<string, DeltaDesk[]> = {
  crypto: ["crypto", "premium_btc", "premium_set01"],
  gold: ["gold", "premium_gold", "premium_gold_set01"],
};
const DESK_NAME: Record<DeltaDesk, string> = {
  crypto: "Bitcoin desk", premium_btc: "Premium 7", premium_set01: "Set 01 (bitcoin)",
  gold: "Gold desk", premium_gold: "Premium Gold", premium_gold_set01: "Set 01 (gold)",
};
const TTL_MS = 120_000;
const cache: Record<string, { at: number; p: Promise<DeltaPicks> }> = {};

type DeskPick = { acct?: string; mkt?: string; src?: string | null; cfg?: { on?: boolean } | null };

async function load(market: string): Promise<DeltaPicks> {
  const desks = DESKS_OF[market] ?? [];
  const out: DeltaPicks = new Map();
  const got = await Promise.allSettled(desks.map((d) => apiFetch(`/api/premium-paper/live/desk/${d}`)));
  got.forEach((r, i) => {
    if (r.status !== "fulfilled") return;
    for (const p of ((r.value?.picks ?? []) as DeskPick[])) {
      // the Gold Desk's own H1 templates and Strategy Factory strategies are not Premium paper books
      if (!p.acct || !p.mkt || p.src === "gold_h1" || p.src === "gold_sf") continue;
      const k = `${p.acct}|${p.mkt}`;
      const l = out.get(k) ?? [];
      if (!l.some((x) => x.desk === desks[i])) l.push({ desk: desks[i], on: p.cfg?.on !== false });
      out.set(k, l);
    }
  });
  return out;
}

/** The market's Delta desk picks (crypto or gold), or null while loading, off, or for another market. */
export function useDeltaPicks(market: string, enabled: boolean): DeltaPicks | null {
  const [picks, setPicks] = useState<DeltaPicks | null>(null);
  useEffect(() => {
    if (!enabled || !DESKS_OF[market]) { setPicks(null); return; }
    let live = true;
    let seq = 0;   // only the latest read's answer is shown
    const read = () => {
      const n = ++seq;
      const hit = cache[market];
      if (!hit || Date.now() - hit.at > TTL_MS) cache[market] = { at: Date.now(), p: load(market) };
      cache[market].p.then((m) => { if (live && n === seq) setPicks(m); }).catch(() => { if (live && n === seq) setPicks(null); });
    };
    read();
    // a strategy added to or removed from a desk on this page (DeltaAddPick.tsx, 10 Dec 2026): read the desks again now
    const changed = () => { delete cache[market]; read(); };
    window.addEventListener("delta-picks-changed", changed);
    return () => { live = false; window.removeEventListener("delta-picks-changed", changed); };
  }, [market, enabled]);
  return picks;
}

/** The green line under the strategy's name: the desks that list it, and which have its switch off. */
export function DeltaLiveTag({ listings }: { listings?: DeltaListing[] | null }) {
  if (!listings?.length) return null;
  const desks = listings.map((l) => `${DESK_NAME[l.desk]}${l.on ? "" : " (off)"}`).join(" · ");
  return (
    <div style={{ marginTop: 3, lineHeight: 1.35 }}>
      <a href={`/delta-live?desk=${listings[0].desk}`} onClick={(e) => e.stopPropagation()}
        title={`Listed on Delta Exchange Live Trading: ${desks}. Real money on Delta; this leaderboard row is its paper book.`}
        style={{ display: "inline-flex", alignItems: "center", gap: 5, padding: "1px 8px", borderRadius: 999, fontSize: 12,
          fontWeight: 700, color: "var(--gain)", background: "var(--gain-dim)", textDecoration: "none", whiteSpace: "nowrap" }}>
        <span aria-hidden="true" style={{ fontSize: 8 }}>●</span>Part of Delta Live
      </a>
      <span style={{ marginLeft: 6, fontSize: 11.5, color: "var(--gain)" }}>{desks}</span>
    </div>
  );
}
