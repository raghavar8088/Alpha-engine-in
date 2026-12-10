"use client";

// Add a strategy to a Delta Exchange Live Trading desk from its own row (10 Dec 2026, the owner's asks):
//   - Premium Strategies, the Crypto and Gold leaderboards: a gold strategy to the Main Desk (the gold desk) or the
//     Premium Gold Desk, a crypto one to the Premium Crypto Desk;
//   - the Delta page's Main Desk, every strategies table: a gold strategy to the Premium Gold Desk, a crypto one to the
//     Premium Crypto Desk.
// REAL MONEY: from the desk's next pass every signal of the strategy is a real Delta order there, at the lots picked here
// (an open paper trade of it is copied at once, as those desks copy every signal). The server keeps it in the desk's own
// list (premium_live.add_pick); a strategy added here can be removed here while it holds no open trade on that desk, and
// its lots and switch are then the desk table's. GET /api/premium-paper/live/page-picks says what each desk lists, read
// once for every row of the page (shared, read again every minute and after each change); a server without the route
// (404) shows nothing extra.
import { useEffect, useState } from "react";
import { apiFetch } from "../lib/api";

export type PageDeskKey = "gold" | "premium_gold_desk" | "premium_crypto_desk";
export type PageDeskPick = { contracts: number; on: boolean; added_at: string | null; src?: string | null };
export type PageDesk = {
  title: string; account: string; mode: string | null; switched_off: string | null; products: string[];
  picks: Record<string, PageDeskPick>;
};
export type PagePicks = {
  ok: boolean; desks: Partial<Record<PageDeskKey, PageDesk>>; markets: Record<string, string>;
  lots_max: Record<string, number>; lots_default: number; pin_required: boolean; confirm: string;
};

export const PAGE_DESK_INFO: Record<PageDeskKey, { name: string; where: string; href: string }> = {
  gold: { name: "Main Desk · Gold desk", where: "the main Delta account", href: "/delta-live?desk=gold" },
  premium_gold_desk: { name: "Premium Gold Desk", where: "its own gold sub-account", href: "/delta-live?view=premium-gold" },
  premium_crypto_desk: { name: "Premium Crypto Desk", where: "its own crypto sub-account", href: "/delta-live?view=premium-crypto" },
};

const TTL_MS = 60_000;
let store: { at: number; data: PagePicks | null; loading: Promise<void> | null } = { at: 0, data: null, loading: null };
const subs = new Set<() => void>();
const emit = () => subs.forEach((f) => f());

/** Read what the desks list again (every row of the page shows the new answer). */
export function reloadPagePicks(): Promise<void> {
  if (store.loading) return store.loading;
  const p = apiFetch("/api/premium-paper/live/page-picks")
    .then((d) => { store = { at: Date.now(), data: d?.ok ? (d as PagePicks) : null, loading: null }; })
    .catch(() => { store = { at: Date.now(), data: null, loading: null }; })
    .finally(emit);
  store = { ...store, loading: p };
  return p;
}

function took(page: unknown) {
  // a change's own answer carries the desks' lists as they now are
  const d = page as PagePicks | null;
  if (d?.ok) store = { at: Date.now(), data: d, loading: null };
  emit();
  if (typeof window !== "undefined") window.dispatchEvent(new Event("delta-picks-changed"));
}

/** What the three desks list, or null while loading, off, or on a server without the route. */
export function usePagePicks(enabled = true): PagePicks | null {
  const [, setN] = useState(0);
  useEffect(() => {
    if (!enabled) return;
    const f = () => setN((n) => n + 1);
    subs.add(f);
    const stale = () => !store.loading && Date.now() - store.at > TTL_MS;
    if (stale()) void reloadPagePicks();
    const t = setInterval(() => { if (stale()) void reloadPagePicks(); }, TTL_MS);
    return () => { subs.delete(f); clearInterval(t); };
  }, [enabled]);
  return enabled ? store.data : null;
}

const stop = (e: React.SyntheticEvent) => e.stopPropagation();

/** The row's control: "+ Add to Delta Live" (or "Delta Live: on N desks"), opening each offered desk's line - on it
 *  already (its lots and switch; Remove when this page added it), or Lots + Add. Nothing when no offered desk trades
 *  the row's market. */
export function DeltaAddPick({ strategyKey, mkt, name, targets, pagePicks, label }: {
  strategyKey: string;          // "acct|mkt": the row's paper book (a desk table's strategy key)
  mkt: string;                  // its paper market, which decides the Delta product
  name?: string | null;         // for the confirmation (and the server, when it knows no name)
  targets: PageDeskKey[];       // the desks this place offers
  pagePicks: PagePicks | null;
  label?: string;               // the button's words, "Add to Delta Live" by default
}) {
  const [open, setOpen] = useState(false);
  const [lots, setLots] = useState<Partial<Record<PageDeskKey, string>>>({});
  const [busy, setBusy] = useState<PageDeskKey | null>(null);
  const [note, setNote] = useState<{ ok: boolean; text: string } | null>(null);
  if (!pagePicks) return null;
  const product = pagePicks.markets?.[mkt];
  const offered = targets.filter((t) => !!product && !!pagePicks.desks[t]?.products.includes(product));
  if (!offered.length || !product) return null;
  const hi = pagePicks.lots_max?.[product] ?? 1;
  const listed = offered.filter((t) => !!pagePicks.desks[t]?.picks[strategyKey]);
  const id = strategyKey.split("|")[0];

  const add = async (t: PageDeskKey) => {
    const d = pagePicks.desks[t];
    if (!d) return;
    const raw = (lots[t] ?? "").trim();
    const n = raw === "" ? null : Number(raw);
    if (n !== null && !(Number.isInteger(n) && n >= 1 && n <= hi)) {
      setNote({ ok: false, text: `Lots must be a whole number from 1 to ${hi} for ${product}.` });
      return;
    }
    const size = n === null ? "the strategy's lot size on the account's other desks, else 1 lot" : `${n} lot${n === 1 ? "" : "s"}`;
    if (!window.confirm(`Add ${id}${name ? ` (${name})` : ""} to the ${PAGE_DESK_INFO[t].name}, on ${PAGE_DESK_INFO[t].where}?\n\n`
      + `REAL MONEY: from the desk's next pass (about 20 seconds) every signal of this strategy becomes a real order on Delta `
      + `Exchange at ${size}, with its stop and target. A paper trade of it open now is copied at once.\n\n`
      + `The desk is ${d.mode === "live" ? "LIVE" : `${d.mode ?? "off"} (nothing is sent while it is not live)`}. `
      + "Its lots and ON/OFF are then in the desk's own table.")) return;
    let pin: string | null = null;
    if (pagePicks.pin_required) {
      pin = window.prompt("This server asks for the live-trading PIN:");
      if (pin === null) return;
    }
    setBusy(t);
    setNote(null);
    try {
      const r = await apiFetch(`/api/premium-paper/live/desk/${t}/add-pick`, { method: "POST", body: JSON.stringify({
        key: strategyKey, confirm: pagePicks.confirm || "REAL MONEY", ...(n === null ? {} : { contracts: n }),
        ...(pin ? { pin } : {}), ...(name ? { name } : {}) }) });
      took(r?.page);
      setNote(r?.ok
        ? { ok: true, text: `Added to the ${PAGE_DESK_INFO[t].name} at ${r.contracts} lot${r.contracts === 1 ? "" : "s"}, ON.${r?.lots && !r.lots.ok ? ` The lot size could not be set: ${r.lots.why}` : ""}` }
        : { ok: false, text: r?.why ?? "The server refused it." });
    } catch (e) {
      setNote({ ok: false, text: e instanceof Error ? e.message : "The request failed." });
    } finally {
      setBusy(null);
    }
  };

  const remove = async (t: PageDeskKey) => {
    if (!window.confirm(`Remove ${id} from the ${PAGE_DESK_INFO[t].name}? It takes no new real trade there from now. `
      + "(The server refuses while a trade of it is open there: switch it OFF in the desk's table and let the trade close first.)")) return;
    setBusy(t);
    setNote(null);
    try {
      const r = await apiFetch(`/api/premium-paper/live/desk/${t}/remove-pick`, { method: "POST", body: JSON.stringify({ key: strategyKey }) });
      took(r?.page);
      setNote(r?.ok ? { ok: true, text: `Removed from the ${PAGE_DESK_INFO[t].name}.` } : { ok: false, text: r?.why ?? "The server refused it." });
    } catch (e) {
      setNote({ ok: false, text: e instanceof Error ? e.message : "The request failed." });
    } finally {
      setBusy(null);
    }
  };

  const chip: React.CSSProperties = { display: "inline-flex", alignItems: "center", gap: 5, padding: "2px 10px", borderRadius: 999,
    fontSize: 12, fontWeight: 700, cursor: "pointer", whiteSpace: "nowrap", border: "1px solid var(--accent-border)",
    background: open ? "var(--accent-dim)" : "transparent", color: "var(--accent)" };
  const btn: React.CSSProperties = { padding: "2px 10px", borderRadius: 6, fontSize: 12, fontWeight: 700, cursor: "pointer",
    border: "1px solid var(--accent-border)", background: "var(--accent)", color: "var(--on-accent)" };
  const quiet: React.CSSProperties = { ...btn, background: "transparent", color: "var(--loss)", borderColor: "var(--loss)" };

  return (
    <div data-delta-add="" onClick={stop} style={{ marginTop: 4 }}>
      <button type="button" style={chip} aria-expanded={open} onClick={(e) => { stop(e); setOpen(!open); setNote(null); }}
        title="Add this strategy to a real-money desk of the Delta Exchange Live Trading module, or see where it is">
        {listed.length === offered.length ? `Delta Live · on ${listed.length === 1 ? PAGE_DESK_INFO[listed[0]].name : `${listed.length} desks`}`
          : `+ ${label ?? "Add to Delta Live"}`}
        <span aria-hidden="true" style={{ fontSize: 9 }}>{open ? "▲" : "▼"}</span>
      </button>
      {open && (
        <div style={{ marginTop: 6, padding: "8px 10px", borderRadius: 8, border: "1px solid var(--panel-border)",
          background: "var(--panel-tint)", display: "grid", gap: 6, maxWidth: 460, whiteSpace: "normal" }}>
          {offered.map((t) => {
            const d = pagePicks.desks[t]!;
            const p = d.picks[strategyKey];
            return (
              <div key={t} style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "4px 10px", fontSize: 12.5 }}>
                <a href={PAGE_DESK_INFO[t].href} onClick={stop} style={{ fontWeight: 800, color: "var(--text)" }}>{PAGE_DESK_INFO[t].name}</a>
                <span style={{ color: "var(--text-muted)" }}>{d.mode === "live" ? "live" : d.mode ?? "off"}</span>
                {p ? (
                  <>
                    <span style={{ color: "var(--gain)", fontWeight: 700 }}>
                      {`✓ on it · ${p.on ? "ON" : "OFF"} · ${p.contracts} lot${p.contracts === 1 ? "" : "s"}`}
                    </span>
                    {p.added_at ? (
                      <button type="button" style={quiet} disabled={busy !== null} onClick={(e) => { stop(e); void remove(t); }}>
                        {busy === t ? "Removing…" : "Remove"}
                      </button>
                    ) : (
                      <span style={{ color: "var(--text-faint)" }}>(the desk&apos;s own list)</span>
                    )}
                  </>
                ) : (
                  <>
                    <label style={{ display: "inline-flex", alignItems: "center", gap: 4, color: "var(--text-muted)" }}>
                      Lots
                      <input type="number" min={1} max={hi} step={1} inputMode="numeric" placeholder="1" value={lots[t] ?? ""}
                        onClick={stop} onChange={(e) => setLots({ ...lots, [t]: e.target.value })}
                        style={{ width: 64, padding: "1px 6px", borderRadius: 6, border: "1px solid var(--border)",
                          background: "var(--panel)", color: "var(--text)", fontSize: 12.5 }} />
                    </label>
                    <button type="button" style={btn} disabled={busy !== null} onClick={(e) => { stop(e); void add(t); }}>
                      {busy === t ? "Adding…" : "Add"}
                    </button>
                  </>
                )}
              </div>
            );
          })}
          <div style={{ fontSize: 11.5, lineHeight: 1.45, color: "var(--text-muted)" }}>
            Real money: once added, every signal of this strategy becomes a real Delta order on that desk from its next
            pass, at the lots set here (empty: its lot size on the account&apos;s other desks, else 1); a paper trade of it
            open now is copied at once. Its lots and ON/OFF are then in the desk&apos;s own table.
          </div>
          {note && <div style={{ fontSize: 12, fontWeight: 700, color: note.ok ? "var(--gain)" : "var(--loss)" }}>{note.text}</div>}
        </div>
      )}
    </div>
  );
}
