"use client";

// Which Delta Exchange Live Trading desks a strategy trades on, set from its own row (10 Dec 2026, the owner's asks):
//   - on the Premium Strategies Crypto and Gold leaderboards, and on the Delta page's Main Desk (every strategies table
//     and the Total strategies tabs);
//   - a checkbox a desk, ticked and unticked at any time (the owner, later that evening: "if gold strategy is there, I
//     can add it to only the main gold desk, or only to the premium gold desk, or I can add it to both; same for crypto
//     BTC strategies"): gold on the Main Gold Desk (the gold desk), the Premium Gold Desk or both; bitcoin and ether on
//     the Main BTC Desk (the bitcoin desk), the Premium Crypto Desk or both.
// A box is ticked when the desk lists the strategy and it is ON there. Save does what the boxes ask, the unticked first:
//   ticked   - not listed there: added to the desk (premium_live.add_pick) at the lots given (empty: its size on the
//              account's other desks, else 1); listed and OFF: switched ON (set_pick). Both need REAL MONEY (and the PIN
//              when the server asks for one): from the desk's next pass every signal of it is a real Delta order there.
//   unticked - one added from a row: taken off the desk (remove_pick), or, while a trade of it is open there, switched
//              OFF (that trade is still managed to its close; Remove takes it off once it has); one of the desk's own
//              list: switched OFF.
// Ticked on both desks of a market it trades on both Delta accounts: a real trade on each a signal, each desk's own lots.
// GET /api/premium-paper/live/page-picks says what each desk lists, read once for every row of the page (shared, read
// again every minute and after each change). A desk the server does not offer has no box; a server without the route
// (404) shows nothing extra.
// 13 Dec 2026 (the owner: "configuration for the strategies to add this options desk from the premium strategies, as it
// is for the futures desks"): the two desks of Delta Options Trading - bitcoin option books (BTC_OPT) on the Delta
// Options Crypto Desk, gold option books (XAUT_OPT) on the Delta Options Gold Desk, both on the Main Desk's account -
// read from /api/premium-paper/live/options/page-picks and merged in; their changes go to live/options/desk/...
// 1 Jan 2027 (the owner: "when I can add the strategies to the Indian Market Option Live Trading module for the live
// trading, same like crypto and gold", "use same configuration UI"): one more desk, `option_live`, on the owner's Angel
// One account: the Options & F&O rows of the Premium Strategies page's Indian Market boards. It has routes of its own
// (/api/option-live/page-picks, backend option_live_engine.py), read only where those rows are shown, and askDesk gives
// its answers the Delta desks' shape. A row that desk cannot trade (sold options, trades held for days, a spread) says so
// in place of the control; an opened one also shows what a trade costs and Angel's free cash.
import { useEffect, useState } from "react";
import { apiFetch } from "../lib/api";

export type PageDeskKey = "gold" | "crypto" | "premium_gold_desk" | "premium_crypto_desk" | "opt_crypto" | "opt_gold"
  | "option_live";
export type PageDeskPick = { contracts: number; on: boolean; added_at: string | null; src?: string | null };
export type PageDesk = {
  title: string; account: string; mode: string | null; switched_off: string | null; products: string[];
  picks: Record<string, PageDeskPick>;
};
export type PagePicks = {
  ok: boolean; desks: Partial<Record<PageDeskKey, PageDesk>>; markets: Record<string, string>;
  lots_max: Record<string, number>; lots_default: number; pin_required: boolean; confirm: string;
  not_added?: Record<string, string>;         // Angel One's desk: why it cannot trade a paper market,
  not_added_books?: Record<string, string>;   // or one strategy of a market it does trade
};

export const PAGE_DESK_INFO: Record<PageDeskKey, { name: string; where: string; href: string }> = {
  gold: { name: "Main Gold Desk", where: "the main Delta account", href: "/delta-live?desk=gold" },
  crypto: { name: "Main BTC Desk", where: "the main Delta account", href: "/delta-live?desk=crypto" },
  premium_gold_desk: { name: "Premium Gold Desk", where: "its own gold sub-account", href: "/delta-live?view=premium-gold" },
  premium_crypto_desk: { name: "Premium Crypto Desk", where: "its own crypto sub-account", href: "/delta-live?view=premium-crypto" },
  opt_crypto: { name: "Delta Options · Crypto Desk", where: "the main Delta account", href: "/delta-options?desk=crypto" },
  opt_gold: { name: "Delta Options · Gold Desk", where: "the main Delta account", href: "/delta-options?desk=gold" },
  option_live: { name: "Indian Market Option Live Trading", where: "your Angel One account", href: "/option-live-trading" },
};

/** The option desks (Delta Options Trading): their own routes, and every position copied leg by leg. */
export const OPTION_DESKS: PageDeskKey[] = ["opt_crypto", "opt_gold"];
const isOpt = (t: PageDeskKey) => OPTION_DESKS.includes(t);

/** Whose desks a row's control offers: Delta Exchange's, or the one on Angel One. Each broker's list is read apart, and
 *  only on a page that shows such rows. */
export type Broker = "delta" | "angel";
const PATHS: Record<Broker, string[]> = {
  delta: ["/api/premium-paper/live/page-picks", "/api/premium-paper/live/options/page-picks"],
  angel: ["/api/option-live/page-picks"],
};

const TTL_MS = 60_000;
type Store = {
  at: number; data: PagePicks | null; loading: Promise<void> | null;
  seq: number;                                // the latest read wins: one started before a change never overwrites it
  sides: (PagePicks | null)[];                // the last answer of each of its PATHS
  subs: Set<() => void>;
};
const newStore = (): Store => ({ at: 0, data: null, loading: null, seq: 0, sides: [], subs: new Set() });
const stores: Record<Broker, Store> = { delta: newStore(), angel: newStore() };

const missing = (e: unknown) => /not found|404/i.test(String((e as Error)?.message ?? ""));
/** One side's answer: its desks, null when the server has no such route, undefined on a blip (keep what is shown). */
const readSide = (path: string) => apiFetch(path)
  .then((d) => (d?.ok ? (d as PagePicks) : null))
  .catch((e) => (missing(e) ? null : undefined));

function merge(a: PagePicks | null, b: PagePicks | null): PagePicks | null {
  if (!a) return b;
  if (!b) return a;
  return { ...a, desks: { ...a.desks, ...b.desks }, markets: { ...a.markets, ...b.markets },
    lots_max: { ...a.lots_max, ...b.lots_max }, pin_required: a.pin_required || b.pin_required };
}

/** Read what a broker's desks list again (every row of the page shows the new answer). `fresh`: past every cache, and
 *  never the answer of a read already under way (after a change). */
export function reloadPagePicks(fresh = false, broker: Broker = "delta"): Promise<void> {
  const s = stores[broker];
  if (s.loading && !fresh) return s.loading;
  const my = ++s.seq;
  const q = fresh ? "?fresh=true" : "";
  const p = Promise.all(PATHS[broker].map((path) => readSide(`${path}${q}`)))
    .then((got) => {
      // a server without a route: nothing from it; a blip: that side's last answer stays until the next read
      if (my !== s.seq) return;
      got.forEach((g, i) => { if (g !== undefined) s.sides[i] = g; });
      s.data = s.sides.reduce<PagePicks | null>((all, side) => merge(all, side), null);
      s.at = Date.now();
      s.loading = null;
    })
    .finally(() => s.subs.forEach((f) => f()));
  s.loading = p;
  return p;
}

/** What a broker's desks list, or null while loading, off, or on a server without the route. */
export function usePagePicks(enabled = true, broker: Broker = "delta"): PagePicks | null {
  const [, setN] = useState(0);
  useEffect(() => {
    if (!enabled) return;
    const s = stores[broker];
    const f = () => setN((n) => n + 1);
    s.subs.add(f);
    const stale = () => !s.loading && Date.now() - s.at > TTL_MS;
    if (stale()) void reloadPagePicks(false, broker);
    const t = setInterval(() => { if (stale()) void reloadPagePicks(false, broker); }, TTL_MS);
    return () => { s.subs.delete(f); clearInterval(t); };
  }, [enabled, broker]);
  return enabled ? stores[broker].data : null;
}

const stop = (e: React.SyntheticEvent) => e.stopPropagation();
const lotsText = (n: number) => `${n} lot${n === 1 ? "" : "s"}`;
const rs = (v: number) => `₹${Math.round(v).toLocaleString("en-IN")}`;
type Note = { ok: boolean; text: string };

const post = (path: string, body: Record<string, unknown>) => apiFetch(path, { method: "POST", body: JSON.stringify(body) });

/** A change on a desk, on its own route: the option desks' under live/options, Angel One's under /api/option-live (its
 *  refusals are errors or `why`, its lots a plain number: given here as the Delta desks give theirs). */
async function askDesk(t: PageDeskKey, what: "add-pick" | "pick" | "remove-pick", body: { key: string; contracts?: number;
  on?: boolean; name?: string; confirm?: string; pin?: string }) {
  if (t !== "option_live") return post(`/api/premium-paper/live/${isOpt(t) ? "options/" : ""}desk/${t}/${what}`, body);
  const { key, contracts, on, name, confirm } = body;
  if (what === "remove-pick") return post("/api/option-live/page-picks/remove", { key });
  const { lots, ...r } = await (what === "add-pick" ? post("/api/option-live/page-picks/add", { key, lots: contracts, name, confirm })
    : post("/api/option-live/strategy", { book: key, on, confirm }));
  return { ok: true, ...r, contracts: lots };
}

/** The product a desk trades for a paper market. Angel One's desk: some sets of Nifty option buyers have a market name of
 *  their own, NIFTY_S50 and the like (market_of in option_live_engine.py). */
const productOf = (picks: PagePicks, mkt: string): string | undefined => picks.markets?.[mkt]
  ?? (picks.desks.option_live && /^NIFTY_[A-Z0-9]+$/.test(mkt) ? "NIFTY" : undefined);

/** The desks of `targets` a strategy trades on now: listed there and ON, as its control says. None for one a desk cannot trade. */
export function liveDesks(picks: PagePicks | null | undefined, strategyKey: string, mkt: string, targets: PageDeskKey[] | undefined): PageDeskKey[] {
  if (!picks || !targets || picks.not_added?.[mkt] || picks.not_added_books?.[strategyKey]) return [];
  const product = productOf(picks, mkt);
  return !product ? [] : targets.filter((t) => !!picks.desks[t]?.products.includes(product) && !!picks.desks[t]?.picks[strategyKey]?.on);
}

/** What one trade of a strategy buys on Angel One's desk, and the free cash there: read when its row is opened. */
type Look = { ok: boolean; why: string | null; kind?: "index" | "contract"; parts?: number; lot_size?: number | null;
  per_lot?: number | null; available?: number | null };
function useLook(key: string, on: boolean): Look | null {
  const [seen, setSeen] = useState<Look | null>(null);
  useEffect(() => {
    if (!on) return;
    let alive = true;
    setSeen(null);
    apiFetch(`/api/option-live/page-picks/look?key=${encodeURIComponent(key)}`)
      .then((d) => { if (alive) setSeen(d); })
      .catch(() => { if (alive) setSeen({ ok: true, why: null }); });      // no numbers then; the server checks again on Save
    return () => { alive = false; };
  }, [key, on]);
  return on ? seen : null;
}

/** The row's control: "+ Add to Delta Live" (or "Delta Live · <desk>", "Delta Live · both desks"), opening a checkbox
 *  for each desk this place offers that trades the row's market, and Save. Nothing when there is no such desk. On an
 *  Options & F&O row: "+ Add to Option Live", or "Option Live · ON · 2 lots". */
export function DeltaAddPick({ strategyKey, mkt, name, targets, pagePicks, label }: {
  strategyKey: string;          // "acct|mkt": the row's paper book (a desk table's strategy key)
  mkt: string;                  // its paper market, which decides the Delta product
  name?: string | null;         // for the confirmation (and the server, when it knows no name)
  targets: PageDeskKey[];       // the desks this place offers, in the order shown
  pagePicks: PagePicks | null;
  label?: string;               // the button's words while it is on no desk, "Add to Delta Live" (Option Live) by default
}) {
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState<Partial<Record<PageDeskKey, boolean>>>({});   // only the boxes changed here
  const [lots, setLots] = useState<Partial<Record<PageDeskKey, string>>>({});
  const [busy, setBusy] = useState<PageDeskKey | null>(null);
  const [notes, setNotes] = useState<Note[]>([]);
  const angel = targets[0] === "option_live";
  const seen = useLook(strategyKey, angel && open);
  if (!pagePicks) return null;
  const barred = pagePicks.not_added?.[mkt] ?? pagePicks.not_added_books?.[strategyKey];
  if (barred) {
    return <div data-delta-add="" style={{ marginTop: 4, fontSize: 11.5, color: "var(--text-muted)" }}>Not for Option Live: {barred}</div>;
  }
  const product = productOf(pagePicks, mkt);
  const offered = targets.filter((t) => !!product && !!pagePicks.desks[t]?.products.includes(product));
  if (!offered.length || !product) return null;
  const hi = pagePicks.lots_max?.[product] ?? 1;
  const optRow = offered.some(isOpt);
  const id = strategyKey.split("|")[0];
  const nm = (t: PageDeskKey) => PAGE_DESK_INFO[t].name;
  const pickOf = (t: PageDeskKey) => pagePicks.desks[t]?.picks[strategyKey] ?? null;
  const isOn = (t: PageDeskKey) => !!pickOf(t)?.on;
  const ticked = (t: PageDeskKey) => draft[t] ?? isOn(t);
  const changes = offered.filter((t) => draft[t] !== undefined && draft[t] !== isOn(t));
  const onNow = liveDesks(pagePicks, strategyKey, mkt, targets);
  const parts = seen?.parts ?? 1;
  const tradeCost = (n: number) => (seen?.per_lot ? seen.per_lot * parts * n : null);

  const finish = async (out: Note[]) => {
    setNotes(out);
    setDraft({});
    setLots({});
    await reloadPagePicks(true, angel ? "angel" : "delta");      // every row shows the desks as they are now
    if (!angel && typeof window !== "undefined") window.dispatchEvent(new Event("delta-picks-changed"));
  };

  const save = async () => {
    if (!changes.length) { setNotes([{ ok: true, text: "Nothing to change: tick or untick a desk first." }]); return; }
    const sizes: Partial<Record<PageDeskKey, number | null>> = {};
    for (const t of changes) {
      if (!draft[t] || pickOf(t)) continue;
      const raw = (lots[t] ?? "").trim();
      const n = raw === "" ? null : Number(raw);
      if (n !== null && !(Number.isInteger(n) && n >= 1 && n <= hi)) {
        setNotes([{ ok: false, text: `${nm(t)}: lots must be a whole number from 1 to ${hi} for ${product}.` }]);
        return;
      }
      sizes[t] = n;
    }
    const offs = changes.filter((t) => !draft[t]);
    const ons = changes.filter((t) => draft[t]);
    const line = (t: PageDeskKey) => {
      const p = pickOf(t);
      const d = pagePicks.desks[t];
      const idle = d?.mode === "live" ? "" : ` (the desk is ${d?.mode ?? "off"}: nothing is sent while it is not live)`;
      if (!draft[t]) {
        return p?.added_at
          ? `- ${nm(t)}: take it off (switched OFF instead while a trade of it is open there)`
          : `- ${nm(t)}: switch it OFF (it stays in the desk's own list)`;
      }
      if (p) return `- ${nm(t)}, ${PAGE_DESK_INFO[t].where}: switch it ON at its ${lotsText(p.contracts)}${idle}`;
      const n = sizes[t];
      return `- ${nm(t)}, ${PAGE_DESK_INFO[t].where}: add it at `
        + `${n == null ? (isOpt(t) || angel ? "1 lot" : "its lot size on the account's other desks, else 1 lot") : lotsText(n)}${idle}`;
    };
    const both = offered.length > 1 && offered.every(ticked);
    const optOns = ons.some(isOpt);
    const cost = tradeCost(ons.length ? pickOf(ons[0])?.contracts ?? sizes[ons[0]] ?? 1 : 1);
    if (!window.confirm(`${id}${name ? ` (${name})` : ""} on ${angel ? "Angel One" : "Delta Exchange"} Live Trading:\n\n`
      + `${[...offs, ...ons].map(line).join("\n")}\n\n`
      + (ons.length && angel ? "REAL MONEY: from the desk's next pass (about 10 seconds) every new paper trade of this strategy is bought "
        + "as a real option on your Angel One account"
        + (cost ? `, about ${rs(cost)} a trade${parts > 1 ? ` (it buys in ${parts} parts, each at these lots)` : ""}` : "")
        + ", and sold when its paper trade closes, before the market closes the same day. The paper desk writes a trade 1 to 10 minutes after "
        + "its signal and the real order follows it; when the price has run too far by then, it is left out. A bought option can lose its "
        + "whole premium.\n\n" : "")
      + (ons.length && !angel && !optOns ? "REAL MONEY: from each desk's next pass (about 20 seconds) every signal of this strategy is a real order "
        + "on that desk's Delta account, with its stop and target; a paper trade of it open now is copied at once."
        + (both ? " On both desks it trades on both accounts: a real trade on each." : "") + "\n\n" : "")
      + (optOns ? "REAL MONEY: from the desk's next pass (about 20 seconds) every option position of this strategy is copied "
        + "leg by leg as real Delta option orders (1 lot = the paper's own contracts a leg, at 10x leverage), and each leg "
        + "follows the paper's exits; a paper position of it open now is copied at once, at today's prices. Sold options "
        + "can lose more than their premium.\n\n" : "")
      + "Switching it OFF or taking it off a desk opens no new trade there; a trade already open is managed to its close.")) return;
    let pin: string | null = null;
    if (ons.length && pagePicks.pin_required) {
      pin = window.prompt("This server asks for the live-trading PIN:");
      if (pin === null) return;
    }
    const words = pagePicks.confirm || "REAL MONEY";
    const out: Note[] = [];
    setNotes([]);
    try {
      for (const t of [...offs, ...ons]) {                 // the unticked first: risk taken away before any is added
        setBusy(t);
        const p = pickOf(t);
        const refused = (r: { why?: string } | null) => ({ ok: false, text: `${nm(t)}: ${r?.why ?? "the server refused it"}` });
        try {
          if (!draft[t]) {
            const rm = p?.added_at ? await askDesk(t, "remove-pick", { key: strategyKey }) : null;
            if (rm?.ok) { out.push({ ok: true, text: `${nm(t)}: taken off.` }); continue; }
            if (rm && !rm.open) { out.push(refused(rm)); continue; }
            const r = await askDesk(t, "pick", { key: strategyKey, on: false });
            out.push(r?.ok ? { ok: true, text: `${nm(t)}: switched OFF.${rm?.open ? " A trade of it is open there and is "
              + "managed to its close; Remove (here) takes it off the desk's list once that trade has closed." : ""}` } : refused(r));
          } else if (p) {
            const r = await askDesk(t, "pick", { key: strategyKey, on: true, confirm: words, ...(pin ? { pin } : {}) });
            out.push(r?.ok ? { ok: true, text: `${nm(t)}: switched ON at ${lotsText(r.contracts ?? p.contracts)}.` } : refused(r));
          } else {
            const n = sizes[t];
            const r = await askDesk(t, "add-pick", { key: strategyKey, confirm: words,
              ...(n == null ? {} : { contracts: n }), ...(pin ? { pin } : {}), ...(name ? { name } : {}) });
            out.push(r?.ok ? { ok: true, text: `${nm(t)}: added at ${lotsText(r.contracts)}, ON.`
              + `${r?.lots && !r.lots.ok ? ` Its lot size could not be set: ${r.lots.why}` : ""}` } : refused(r));
          }
        } catch (e) {
          out.push({ ok: false, text: `${nm(t)}: ${e instanceof Error ? e.message : "the request failed"}` });
        }
      }
    } finally {
      setBusy(null);
      await finish(out);
    }
  };

  const removeListed = async (t: PageDeskKey) => {
    if (!window.confirm(`Take ${id} off the ${nm(t)}'s list? It is OFF there now. `
      + "(The server refuses while a trade of it is still open there.)")) return;
    setBusy(t);
    setNotes([]);
    let out: Note[] = [];
    try {
      const r = await askDesk(t, "remove-pick", { key: strategyKey });
      out = [r?.ok ? { ok: true, text: `${nm(t)}: taken off.` } : { ok: false, text: `${nm(t)}: ${r?.why ?? "the server refused it"}` }];
    } catch (e) {
      out = [{ ok: false, text: `${nm(t)}: ${e instanceof Error ? e.message : "the request failed"}` }];
    } finally {
      setBusy(null);
      await finish(out);
    }
  };

  const chip: React.CSSProperties = { display: "inline-flex", alignItems: "center", gap: 5, padding: "2px 10px", borderRadius: 999,
    fontSize: 12, fontWeight: 700, cursor: "pointer", whiteSpace: "nowrap", border: "1px solid var(--accent-border)",
    background: open || onNow.length ? "var(--accent-dim)" : "transparent", color: "var(--accent)" };
  const btn: React.CSSProperties = { padding: "3px 12px", borderRadius: 6, fontSize: 12, fontWeight: 700, cursor: "pointer",
    border: "1px solid var(--accent-border)", background: "var(--accent)", color: "var(--on-accent)" };
  const plain: React.CSSProperties = { ...btn, background: "transparent", color: "var(--text-muted)", borderColor: "var(--border)" };
  const quiet: React.CSSProperties = { ...btn, padding: "1px 8px", background: "transparent", color: "var(--loss)", borderColor: "var(--loss)" };
  const chipText = !onNow.length ? `+ ${label ?? (angel ? "Add to Option Live" : "Add to Delta Live")}`
    : angel ? `Option Live · ON · ${lotsText(pickOf(onNow[0])!.contracts)}`
    : onNow.length === offered.length && offered.length > 1 ? "Delta Live · both desks"
    : `Delta Live · ${onNow.map(nm).join(" + ")}`;
  const reset = () => { setDraft({}); setLots({}); setNotes([]); };

  return (
    <div data-delta-add="" onClick={stop} style={{ marginTop: 4 }}>
      <button type="button" style={chip} aria-expanded={open} onClick={(e) => { stop(e); setOpen(!open); reset(); }}
        title={angel ? "Real money on Angel One: add this strategy to Indian Market Option Live Trading, or take it off"
          : "Choose the real-money desks of the Delta Exchange Live Trading module this strategy trades on"}>
        {chipText}
        <span aria-hidden="true" style={{ fontSize: 9 }}>{open ? "▲" : "▼"}</span>
      </button>
      {open && (
        <div role="group" aria-label={`${angel ? "Option" : "Delta"} Live desks for ${id}`} style={{ marginTop: 6, padding: "8px 10px", borderRadius: 8,
          border: "1px solid var(--panel-border)", background: "var(--panel-tint)", display: "grid", gap: 6, maxWidth: 480,
          whiteSpace: "normal", textAlign: "left" }}>
          <div style={{ fontSize: 11, fontWeight: 800, letterSpacing: 0.3, color: "var(--text-muted)", textTransform: "uppercase" }}>
            Select trading desks
          </div>
          {offered.map((t) => {
            const d = pagePicks.desks[t]!;
            const p = pickOf(t);
            const want = ticked(t);
            const changed = draft[t] !== undefined && draft[t] !== isOn(t);
            const status = p ? `on it · ${p.on ? "ON" : "OFF"} · ${lotsText(p.contracts)}${p.added_at ? "" : " · the desk's own list"}`
              : "not on it";
            const plan = !changed ? null : !want ? (p?.added_at ? "→ taken off on Save" : "→ switched OFF on Save")
              : p ? "→ switched ON on Save" : "→ added on Save";
            return (
              <div key={t} style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "4px 10px", fontSize: 12.5 }}>
                <label style={{ display: "inline-flex", alignItems: "center", gap: 6, cursor: busy ? "default" : "pointer",
                  fontWeight: 800, color: "var(--text)" }}>
                  <input type="checkbox" checked={want} disabled={busy !== null || (seen?.ok === false && !p)} onClick={stop}
                    onChange={(e) => { const v = e.target.checked; setNotes([]); setDraft((m) => ({ ...m, [t]: v })); }}
                    style={{ width: 15, height: 15, accentColor: "var(--accent)", cursor: "inherit", margin: 0 }} />
                  {nm(t)}
                </label>
                <a href={PAGE_DESK_INFO[t].href} onClick={stop} title={`Open the ${nm(t)} (${PAGE_DESK_INFO[t].where})`}
                  style={{ fontSize: 11.5, color: "var(--text-muted)" }}>{d.mode === "live" ? "desk live" : `desk ${d.mode ?? "off"}`} ↗</a>
                <span style={{ color: p?.on ? "var(--gain)" : "var(--text-muted)", fontWeight: p?.on ? 700 : 500 }}>{status}</span>
                {plan && <span style={{ color: want ? "var(--accent)" : "var(--loss)", fontWeight: 700 }}>{plan}</span>}
                {changed && want && !p && (
                  <label style={{ display: "inline-flex", alignItems: "center", gap: 4, color: "var(--text-muted)" }}>
                    Lots
                    <input type="number" min={1} max={hi} step={1} inputMode="numeric" placeholder="1" value={lots[t] ?? ""}
                      onClick={stop} onChange={(e) => setLots({ ...lots, [t]: e.target.value })} aria-label={`Lots on the ${nm(t)}`}
                      style={{ width: 64, padding: "1px 6px", borderRadius: 6, border: "1px solid var(--border)",
                        background: "var(--panel)", color: "var(--text)", fontSize: 12.5 }} />
                  </label>
                )}
                {!changed && p && !p.on && p.added_at && (
                  <button type="button" style={quiet} disabled={busy !== null} onClick={(e) => { stop(e); void removeListed(t); }}
                    title="Added from a row and OFF here: take it off this desk's list (refused while a trade of it is open there)">
                    {busy === t ? "Removing…" : "Remove"}
                  </button>
                )}
              </div>
            );
          })}
          {angel && <AngelCost seen={seen} lots={Number(lots.option_live) || pickOf("option_live")?.contracts || 1} cost={tradeCost} />}
          <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
            <button type="button" style={{ ...btn, opacity: changes.length ? 1 : 0.55 }} disabled={busy !== null}
              onClick={(e) => { stop(e); void save(); }}>
              {busy ? `Saving… ${nm(busy)}` : changes.length ? `Save ${changes.length} change${changes.length === 1 ? "" : "s"}` : "Save"}
            </button>
            {changes.length > 0 && !busy && (
              <button type="button" style={plain} onClick={(e) => { stop(e); reset(); }}>Undo</button>
            )}
          </div>
          {angel ? (
            <div style={{ fontSize: 11.5, lineHeight: 1.45, color: "var(--text-muted)" }}>
              Real money: ticked, every new paper trade of this strategy is bought as a real option on your Angel One account,
              at the lots given (else 1), once the paper desk has written it (1 to 10 minutes after the signal), and sold when
              the paper trade closes, the same day. Unticked: taken off the desk (one of the desk&apos;s own list is switched
              OFF). Its lots are changed on the desk&apos;s page.
            </div>
          ) : optRow ? (
            <div style={{ fontSize: 11.5, lineHeight: 1.45, color: "var(--text-muted)" }}>
              Real money: a ticked options desk copies every option position of this strategy, leg by leg, as real Delta
              option orders from its next pass, at the lots given (else 1 lot = the paper&apos;s own contracts a leg),
              leverage 10x. Unticked: taken off that desk (one of the desk&apos;s own list is switched OFF).
            </div>
          ) : (
            <div style={{ fontSize: 11.5, lineHeight: 1.45, color: "var(--text-muted)" }}>
              Real money: a ticked desk trades every signal of this strategy as a real Delta order from its next pass. A desk
              it is new to takes the lots given, else its size on the account&apos;s other desks, else 1. Both ticked: a real
              trade on each account. Unticked: taken off that desk (one of the desk&apos;s own list is switched OFF).
            </div>
          )}
          {notes.map((n, i) => (
            <div key={i} style={{ fontSize: 12, fontWeight: 700, color: n.ok ? "var(--gain)" : "var(--loss)" }}>{n.text}</div>
          ))}
        </div>
      )}
    </div>
  );
}

/** What one trade costs at these lots, and whether Angel's free cash pays for it. */
function AngelCost({ seen, lots, cost }: { seen: Look | null; lots: number; cost: (n: number) => number | null }) {
  const need = cost(lots);
  const short = need != null && seen?.available != null && seen.available < need;
  const text = !seen ? "Reading what one trade costs…" : !seen.ok ? `It cannot be added: ${seen.why ?? "the server refused it"}.`
    : need == null ? null
    : `About ${rs(need)} a trade at ${lotsText(lots)}${(seen.parts ?? 1) > 1 ? `, bought in ${seen.parts} parts` : ""}`
      + `${seen.available == null ? "" : ` · free cash at Angel ${rs(seen.available)}${short ? ": too little, its trades would be left out" : ""}`}`;
  if (!text) return null;
  return <div style={{ fontSize: 12, fontWeight: 600, color: short || seen?.ok === false ? "var(--loss)" : "var(--text)" }}>{text}</div>;
}
