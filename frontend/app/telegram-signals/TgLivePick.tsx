"use client";

// Telegram signals, Gold and Crypto tabs: a channel's own control for real-money trading (1 Jan 2027, the owner: "give configuration
// in the Telegram signals module at each channel level, where I can add the channel's signals for the live trading"). Gold channels go
// to the Gold desk of Delta Live Telegram Trading (/delta-telegram), crypto channels to its Crypto desk. Built like the Premium
// boards' "Add to Delta Live" (components/DeltaAddPick.tsx): a button under the channel's name opens its settings.
//   add     POST /api/premium-paper/live/desk/tg_gold|tg_crypto/add-pick, with the words REAL MONEY (and the PIN when the server asks
//           for one): the channel is ON, and each signal it posts from then on is a real Delta order while the desk is live
//   change  .../pick: ON or OFF, and the lots
//   remove  .../remove-pick: refused while a trade of the channel is open there
// GET /api/premium-paper/live/telegram says what the two desks list: read once for the whole table, again every minute and after
// each change. Nothing is shown on a server that does not have the desks yet.
import { useEffect, useState } from "react";
import { apiFetch } from "../../lib/api";

export type LiveMarket = "crypto" | "gold";
type DeskKey = "tg_crypto" | "tg_gold";
type Listed = { contracts: number; on: boolean; added_at: string | null };
type Desk = { title: string; market: string; mode: string | null; switched_off: string | null; lots_max: number; picks: Record<string, Listed> };
export type TgDesks = { ok: boolean; desks: Partial<Record<DeskKey, Desk>>; lots_default: number; pin_required: boolean; confirm: string };

const AT: Record<LiveMarket, { desk: DeskKey; mkt: string; name: string; href: string; lot: string; what: string }> = {
  crypto: { desk: "tg_crypto", mkt: "CRYPTO", name: "Telegram Crypto Desk", href: "/delta-telegram",
    lot: "1 lot is about the money of one bitcoin contract (0.001 BTC), at least one contract of the coin.", what: "a coin that Delta has" },
  gold: { desk: "tg_gold", mkt: "GOLD", name: "Telegram Gold Desk", href: "/delta-telegram?desk=gold",
    lot: "1 lot is one XAUTUSD contract (0.001 ounce of gold).", what: "gold (XAUTUSD on Delta)" },
};
export const liveMarket = (b: string): LiveMarket | null => (b === "crypto" || b === "gold" ? b : null);
const keyOf = (ch: string, m: LiveMarket) => `${ch}|${AT[m].mkt}`;
const lotsText = (n: number) => `${n} lot${n === 1 ? "" : "s"}`;

// ── one shared answer for every row ──
const TTL_MS = 60_000;
let store: { at: number; data: TgDesks | null; loading: Promise<void> | null } = { at: 0, data: null, loading: null };
let seq = 0;                                       // the latest read wins: one started before a change never overwrites it
const subs = new Set<() => void>();
function take(d: unknown): boolean {
  const ok = !!(d as TgDesks | null)?.ok;
  if (ok) store = { ...store, at: Date.now(), data: d as TgDesks };
  return ok;
}
function reload(fresh = false): Promise<void> {
  if (store.loading && !fresh) return store.loading;
  const my = ++seq;
  const p = apiFetch("/api/premium-paper/live/telegram")
    .then((d) => { if (my === seq && !take(d)) store = { ...store, at: Date.now(), data: null }; })
    // a server without the desks: nothing is shown; a blip: the last answer stays until the next read
    .catch((e) => { if (my === seq) store = { ...store, at: Date.now(), data: /not found|404/i.test(String((e as Error)?.message ?? "")) ? null : store.data }; })
    .finally(() => { if (my === seq) { store = { ...store, loading: null }; subs.forEach((f) => f()); } });
  store = { ...store, loading: p };
  return p;
}

/** What the two desks list, or null while loading, off, or on a server without them. */
export function useTgDesks(enabled: boolean): TgDesks | null {
  const [, setN] = useState(0);
  useEffect(() => {
    if (!enabled) return;
    const f = () => setN((n) => n + 1);
    subs.add(f);
    const stale = () => !store.loading && Date.now() - store.at > TTL_MS;
    if (stale()) void reload(); else f();
    const t = setInterval(() => { if (stale()) void reload(); }, TTL_MS);
    return () => { subs.delete(f); clearInterval(t); };
  }, [enabled]);
  return enabled ? store.data : null;
}
/** Is this channel on its desk (ON or OFF)? */
export const onDesk = (d: TgDesks | null, m: LiveMarket | null, ch: string) => !!(d && m && d.desks[AT[m].desk]?.picks[keyOf(ch, m)]);

const stop = (e: React.SyntheticEvent) => e.stopPropagation();
const post = (m: LiveMarket, what: string, body: Record<string, unknown>) =>
  apiFetch(`/api/premium-paper/live/desk/${AT[m].desk}/${what}`, { method: "POST", body: JSON.stringify(body) });

/** The channel's control, under its name. Nothing when the server has no such desk. */
export function TgLivePick({ ch, name, market, desks }: { ch: string; name: string; market: LiveMarket; desks: TgDesks | null }) {
  const [open, setOpen] = useState(false);
  const [lots, setLots] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [note, setNote] = useState<{ ok: boolean; text: string } | null>(null);
  const at = AT[market], d = desks?.desks[at.desk];
  if (!desks || !d) return null;
  const key = keyOf(ch, market), p = d.picks[key] ?? null, hi = d.lots_max;
  const live = d.mode === "live";
  const idle = live ? "" : `\n\nThe ${at.name} itself is ${d.mode === "shadow" ? "in SHADOW" : "OFF"} now: no order is sent until you switch its Live trading ON on its page.`;

  const size = (): number | null => {
    const raw = lots.trim(), n = raw === "" ? p?.contracts ?? desks.lots_default : Number(raw);
    if (Number.isInteger(n) && n >= 1 && n <= hi) return n;
    setNote({ ok: false, text: `The lots must be a whole number from 1 to ${hi}.` });
    return null;
  };
  const pin = (): string | null | undefined => {
    if (!desks.pin_required) return null;
    const x = window.prompt("This server asks for the live-trading PIN:");
    return x === null ? undefined : x;
  };
  const send = async (label: string, what: string, body: Record<string, unknown>, done: (r: { contracts?: number }) => string) => {
    setBusy(label);
    setNote(null);
    try {
      const r = await post(market, what, { key, ...body });
      setNote(r?.ok ? { ok: true, text: done(r) } : { ok: false, text: r?.why ?? "The server refused it." });
      if (r?.ok) setLots("");
    } catch (e) {
      setNote({ ok: false, text: e instanceof Error ? e.message : "The request failed." });
    } finally {
      await reload(true);                            // every row shows the desk as it is now
      setBusy(null);
      window.dispatchEvent(new Event("delta-picks-changed"));
    }
  };
  const real = { confirm: desks.confirm || "REAL MONEY" };

  const add = () => {
    const n = size();
    if (n === null) return;
    if (!window.confirm(`Add ${name} (t.me/${ch}) to the ${at.name} at ${lotsText(n)}?\n\n`
      + `REAL MONEY: every signal this channel posts from now on for ${at.what} becomes a real order on Delta, at 10x leverage. ${at.lot}\n\n`
      + `It was never tested on past years.${idle}`)) return;
    const x = pin();
    if (x === undefined) return;
    void send("Adding…", "add-pick", { ...real, contracts: n, name, ...(x ? { pin: x } : {}) },
      (r) => `Added at ${lotsText(r.contracts ?? n)}, ON.${live ? " Its next signal is traded." : ""}`);
  };
  const turn = (to: boolean) => {
    if (!p) return;
    if (!window.confirm(to
      ? `Switch ${name} ON at ${lotsText(p.contracts)}?\n\nREAL MONEY: every signal it posts from now on becomes a real order on Delta.${idle}`
      : `Switch ${name} OFF?\n\nIts new signals are not traded. A trade already open keeps its stop loss and targets until it closes.`)) return;
    const x = to ? pin() : null;
    if (x === undefined) return;
    void send(to ? "Switching ON…" : "Switching OFF…", "pick", { on: to, ...(to ? real : {}), ...(x ? { pin: x } : {}) },
      () => (to ? "Switched ON." : "Switched OFF: its new signals are not traded."));
  };
  const resize = () => {
    const n = size();
    if (n === null || !p) return;
    if (n === p.contracts) { setNote({ ok: true, text: `It is at ${lotsText(n)} already.` }); return; }
    if (!window.confirm(`${name}: ${lotsText(p.contracts)} to ${lotsText(n)} a signal?\n\nREAL MONEY: for its next signals. Trades already open keep their size.`)) return;
    const x = pin();
    if (x === undefined) return;
    void send("Saving…", "pick", { contracts: n, ...real, ...(x ? { pin: x } : {}) }, (r) => `Saved: ${lotsText(r.contracts ?? n)} a signal.`);
  };
  const remove = () => {
    if (!window.confirm(`Take ${name} off the ${at.name}?\n\nIts new signals are not traded. Its closed trades stay in the desk's totals. `
      + "(Refused while a trade of it is still open.)")) return;
    void send("Removing…", "remove-pick", {}, () => "Taken off the desk.");
  };

  const chip: React.CSSProperties = { display: "inline-flex", alignItems: "center", gap: 5, padding: "2px 10px", borderRadius: 999,
    fontSize: 12, fontWeight: 700, cursor: "pointer", whiteSpace: "nowrap", border: `1px solid ${p?.on ? "var(--gain)" : "var(--accent-border)"}`,
    background: open || p?.on ? (p?.on ? "var(--gain-dim)" : "var(--accent-dim)") : "transparent", color: p?.on ? "var(--gain)" : "var(--accent)" };
  const btn: React.CSSProperties = { padding: "3px 12px", borderRadius: 6, fontSize: 12, fontWeight: 700, cursor: "pointer",
    border: "1px solid var(--accent-border)", background: "var(--accent)", color: "var(--on-accent)" };
  const plain: React.CSSProperties = { ...btn, background: "transparent", color: "var(--text)", borderColor: "var(--panel-border)" };
  const quiet: React.CSSProperties = { ...plain, color: "var(--loss)", borderColor: "var(--loss)" };
  const row: React.CSSProperties = { display: "flex", flexWrap: "wrap", alignItems: "center", gap: "6px 10px", fontSize: 12.5 };

  return (
    <div data-delta-add="" onClick={stop} style={{ marginTop: 6 }}>
      <button type="button" style={chip} aria-expanded={open} onClick={(e) => { stop(e); setOpen(!open); setLots(""); setNote(null); }}
        title="Trade this channel's signals with real money on Delta Live Telegram Trading">
        {p ? `Live trading · ${p.on ? "ON" : "OFF"} · ${lotsText(p.contracts)}` : "+ Add to live trading"}
        <span aria-hidden="true" style={{ fontSize: 9 }}>{open ? "▲" : "▼"}</span>
      </button>
      {open && (
        <div role="group" aria-label={`Live trading of ${name}`} style={{ marginTop: 6, padding: "10px 12px", borderRadius: 8,
          border: "1px solid var(--panel-border)", background: "var(--panel-tint)", display: "grid", gap: 8, maxWidth: 420, whiteSpace: "normal", textAlign: "left" }}>
          <div style={row}>
            <a href={at.href} onClick={stop} style={{ fontWeight: 800, color: "var(--text)" }}>{at.name} ↗</a>
            <span style={{ fontWeight: 700, color: live ? "var(--gain)" : "var(--text-muted)" }}>{live ? "desk LIVE" : d.mode === "shadow" ? "desk in SHADOW" : "desk OFF: no order is sent"}</span>
          </div>
          <div style={row}>
            {p ? (
              <button type="button" role="switch" aria-checked={p.on} aria-label={`Live trading of ${name}`} disabled={busy !== null}
                style={p.on ? { ...btn, background: "var(--gain)", borderColor: "var(--gain)", color: "#fff" } : plain} onClick={() => turn(!p.on)}>{p.on ? "ON" : "OFF"}</button>
            ) : null}
            <label style={{ display: "inline-flex", alignItems: "center", gap: 6, color: "var(--text-muted)" }}>
              Lots a signal
              <input type="number" min={1} max={hi} step={1} inputMode="numeric" placeholder={String(p?.contracts ?? desks.lots_default)} value={lots} disabled={busy !== null}
                onClick={stop} onChange={(e) => { setLots(e.target.value); setNote(null); }} aria-label={`Lots a signal for ${name}`}
                style={{ width: 70, padding: "2px 6px", borderRadius: 6, border: "1px solid var(--panel-border)", background: "var(--panel)", color: "var(--text)", fontSize: 12.5 }} />
            </label>
            {p ? <button type="button" style={plain} disabled={busy !== null || lots.trim() === ""} onClick={resize}>Save lots</button>
              : <button type="button" style={btn} disabled={busy !== null} onClick={add}>Add, real money</button>}
            {p ? <button type="button" style={quiet} disabled={busy !== null} onClick={remove}>Remove</button> : null}
          </div>
          {busy || note ? <div role="status" style={{ fontSize: 12, fontWeight: 700, color: busy ? "var(--text-muted)" : note!.ok ? "var(--gain)" : "var(--loss)" }}>{busy ?? note!.text}</div> : null}
          <div style={{ fontSize: 11.5, lineHeight: 1.5, color: "var(--text-muted)" }}>
            {`Real money on Delta, 10x leverage. ${at.lot} Only signals posted after you add it are traded.`}
          </div>
          <div style={{ fontSize: 11.5, lineHeight: 1.5, color: "var(--warn)" }}>
            Not tested on past years. Many channels delete calls that lost, so the results in this table can look better than they were.
          </div>
        </div>
      )}
    </div>
  );
}
