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
import { useEffect, useState } from "react";
import { apiFetch } from "../lib/api";

export type PageDeskKey = "gold" | "crypto" | "premium_gold_desk" | "premium_crypto_desk" | "opt_crypto" | "opt_gold";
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
  gold: { name: "Main Gold Desk", where: "the main Delta account", href: "/delta-live?desk=gold" },
  crypto: { name: "Main BTC Desk", where: "the main Delta account", href: "/delta-live?desk=crypto" },
  premium_gold_desk: { name: "Premium Gold Desk", where: "its own gold sub-account", href: "/delta-live?view=premium-gold" },
  premium_crypto_desk: { name: "Premium Crypto Desk", where: "its own crypto sub-account", href: "/delta-live?view=premium-crypto" },
  opt_crypto: { name: "Delta Options · Crypto Desk", where: "the main Delta account", href: "/delta-options?desk=crypto" },
  opt_gold: { name: "Delta Options · Gold Desk", where: "the main Delta account", href: "/delta-options?desk=gold" },
};

/** The option desks (Delta Options Trading): their own routes, and every position copied leg by leg. */
export const OPTION_DESKS: PageDeskKey[] = ["opt_crypto", "opt_gold"];
const isOpt = (t: PageDeskKey) => OPTION_DESKS.includes(t);

const TTL_MS = 60_000;
let store: { at: number; data: PagePicks | null; loading: Promise<void> | null } = { at: 0, data: null, loading: null };
let seq = 0;                                  // the latest read wins: one started before a change never overwrites it
const subs = new Set<() => void>();
const emit = () => subs.forEach((f) => f());

/** Read what the desks list again (every row of the page shows the new answer). `fresh`: past every cache, and never
 *  the answer of a read already under way (after a change). */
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

const sides: { fut: PagePicks | null; opt: PagePicks | null } = { fut: null, opt: null };

export function reloadPagePicks(fresh = false): Promise<void> {
  if (store.loading && !fresh) return store.loading;
  const my = ++seq;
  const q = fresh ? "?fresh=true" : "";
  const p = Promise.all([readSide(`/api/premium-paper/live/page-picks${q}`),
    readSide(`/api/premium-paper/live/options/page-picks${q}`)])
    .then(([fut, opt]) => {
      // a server without a route: nothing from it; a blip: that side's last answer stays until the next read
      if (my !== seq) return;
      if (fut !== undefined) sides.fut = fut;
      if (opt !== undefined) sides.opt = opt;
      store = { at: Date.now(), data: merge(sides.fut, sides.opt), loading: null };
    })
    .finally(emit);
  store = { ...store, loading: p };
  return p;
}

/** What the desks list, or null while loading, off, or on a server without the route. */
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
const lotsText = (n: number) => `${n} lot${n === 1 ? "" : "s"}`;
type Note = { ok: boolean; text: string };

function post(path: string, body: Record<string, unknown>) {
  return apiFetch(`/api/premium-paper/live/${path}`, { method: "POST", body: JSON.stringify(body) });
}
/** A desk's own route: the option desks' under live/options. */
const deskPath = (t: PageDeskKey, what: string) => `${isOpt(t) ? "options/" : ""}desk/${t}/${what}`;

/** The row's control: "+ Add to Delta Live" (or "Delta Live · <desk>", "Delta Live · both desks"), opening a checkbox
 *  for each desk this place offers that trades the row's market, and Save. Nothing when there is no such desk. */
export function DeltaAddPick({ strategyKey, mkt, name, targets, pagePicks, label }: {
  strategyKey: string;          // "acct|mkt": the row's paper book (a desk table's strategy key)
  mkt: string;                  // its paper market, which decides the Delta product
  name?: string | null;         // for the confirmation (and the server, when it knows no name)
  targets: PageDeskKey[];       // the desks this place offers, in the order shown
  pagePicks: PagePicks | null;
  label?: string;               // the button's words while it is on no desk, "Add to Delta Live" by default
}) {
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState<Partial<Record<PageDeskKey, boolean>>>({});   // only the boxes changed here
  const [lots, setLots] = useState<Partial<Record<PageDeskKey, string>>>({});
  const [busy, setBusy] = useState<PageDeskKey | null>(null);
  const [notes, setNotes] = useState<Note[]>([]);
  if (!pagePicks) return null;
  const product = pagePicks.markets?.[mkt];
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
  const onNow = offered.filter(isOn);

  const finish = async (out: Note[]) => {
    setNotes(out);
    setDraft({});
    setLots({});
    await reloadPagePicks(true);                    // every row shows the desks as they are now
    if (typeof window !== "undefined") window.dispatchEvent(new Event("delta-picks-changed"));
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
        + `${n == null ? (isOpt(t) ? "1 lot" : "its lot size on the account's other desks, else 1 lot") : lotsText(n)}${idle}`;
    };
    const both = offered.length > 1 && offered.every(ticked);
    const optOns = ons.some(isOpt);
    if (!window.confirm(`${id}${name ? ` (${name})` : ""} on Delta Exchange Live Trading:\n\n`
      + `${[...offs, ...ons].map(line).join("\n")}\n\n`
      + (ons.length && !optOns ? "REAL MONEY: from each desk's next pass (about 20 seconds) every signal of this strategy is a real order "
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
            const rm = p?.added_at ? await post(deskPath(t, "remove-pick"), { key: strategyKey }) : null;
            if (rm?.ok) { out.push({ ok: true, text: `${nm(t)}: taken off.` }); continue; }
            if (rm && !rm.open) { out.push(refused(rm)); continue; }
            const r = await post(deskPath(t, "pick"), { key: strategyKey, on: false });
            out.push(r?.ok ? { ok: true, text: `${nm(t)}: switched OFF.${rm?.open ? " A trade of it is open there and is "
              + "managed to its close; Remove (here) takes it off the desk's list once that trade has closed." : ""}` } : refused(r));
          } else if (p) {
            const r = await post(deskPath(t, "pick"), { key: strategyKey, on: true, confirm: words, ...(pin ? { pin } : {}) });
            out.push(r?.ok ? { ok: true, text: `${nm(t)}: switched ON at ${lotsText(r.contracts ?? p.contracts)}.` } : refused(r));
          } else {
            const n = sizes[t];
            const r = await post(deskPath(t, "add-pick"), { key: strategyKey, confirm: words,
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
      const r = await post(deskPath(t, "remove-pick"), { key: strategyKey });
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
  const chipText = !onNow.length ? `+ ${label ?? "Add to Delta Live"}`
    : onNow.length === offered.length && offered.length > 1 ? "Delta Live · both desks"
    : `Delta Live · ${onNow.map(nm).join(" + ")}`;
  const reset = () => { setDraft({}); setLots({}); setNotes([]); };

  return (
    <div data-delta-add="" onClick={stop} style={{ marginTop: 4 }}>
      <button type="button" style={chip} aria-expanded={open} onClick={(e) => { stop(e); setOpen(!open); reset(); }}
        title="Choose the real-money desks of the Delta Exchange Live Trading module this strategy trades on">
        {chipText}
        <span aria-hidden="true" style={{ fontSize: 9 }}>{open ? "▲" : "▼"}</span>
      </button>
      {open && (
        <div role="group" aria-label={`Delta Live desks for ${id}`} style={{ marginTop: 6, padding: "8px 10px", borderRadius: 8,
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
                  <input type="checkbox" checked={want} disabled={busy !== null} onClick={stop}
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
          <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
            <button type="button" style={{ ...btn, opacity: changes.length ? 1 : 0.55 }} disabled={busy !== null}
              onClick={(e) => { stop(e); void save(); }}>
              {busy ? `Saving… ${nm(busy)}` : changes.length ? `Save ${changes.length} change${changes.length === 1 ? "" : "s"}` : "Save"}
            </button>
            {changes.length > 0 && !busy && (
              <button type="button" style={plain} onClick={(e) => { stop(e); reset(); }}>Undo</button>
            )}
          </div>
          {optRow ? (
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
