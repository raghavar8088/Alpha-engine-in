"use client";

// The P&L & Activity Tracker's small parts (5 Dec 2026): a section with its last update time and its loading, empty,
// error and stale states; status lights (always a light AND a word, never colour alone); an info button for every
// metric; stat tiles; money in the chosen currency; the confirmed / app-calculated / estimated badge; and the tab's
// navigation (drill-down, Trace Trade, a strategy's detail), shared through a context.
import { createContext, useContext, useId, useState, type ReactNode } from "react";
import { ago, useMoney, type Poll } from "./trackerData";

export type Drill = { tab: TabKey; from?: string; to?: string; product?: string; desk?: string; strategy?: string;
  kind?: string; q?: string };
export type TabKey = "overview" | "positions" | "orders" | "trades" | "analytics" | "timeline" | "recon" | "strategies"
  | "ledger" | "health" | "alerts";
/** The filters a drill-down hands the tab it opens (each tab starts its own filters from them). */
export type Filters = { product: string; desk: string; strategy: string; kind: string; q: string };
export type Nav = { drill: (d: Drill) => void; trace: (desk: string, id: string) => void;
  strategy: (desk: string, acct: string, mkt: string) => void; deskTitle: (k: string | null | undefined) => string;
  desks: [string, string][] };
export const NavCtx = createContext<Nav>({ drill: () => {}, trace: () => {}, strategy: () => {}, deskTitle: (k) => k ?? "—",
  desks: [] });
export const useNav = () => useContext(NavCtx);

/** A section of a tab: its title, when it was last updated and how often, and its states. The last good answer stays
 *  on screen through a failed refresh (marked), so a brief outage never blanks the page. */
export function Section({ title, sub, poll, every, right, children, staleAfter, id }: {
  title: string; sub?: ReactNode; poll?: Poll<unknown>; every?: string; right?: ReactNode; children: ReactNode;
  staleAfter?: number; id?: string }) {
  const now = Date.now() / 1000;
  const stale = !!(poll?.at && staleAfter && now - poll.at > staleAfter);
  return (
    <section className="dtk-sec" id={id} aria-label={title}>
      <header className="dtk-sec-h">
        <h3>{title}</h3>
        <span className="dtk-sec-meta">
          {poll ? (
            poll.loading && !poll.data ? <span className="dtk-upd">loading…</span>
              : <span className={`dtk-upd${stale || poll.err ? " stale" : ""}`}>
                {poll.at ? `updated ${ago(poll.at, now)}` : "not read yet"}{every ? ` · refreshes ${every}` : ""}
                {stale ? " · stale" : ""}
              </span>
          ) : null}
          {right}
        </span>
      </header>
      {sub ? <div className="dtk-sec-sub">{sub}</div> : null}
      {poll?.err ? (
        <div className="dtk-err" role="alert">
          {poll.missing ? "This part of the tracker is not on the server yet." : `Could not refresh: ${poll.err}`}
          {poll.data ? " Showing the last answer read." : ""}
        </div>
      ) : null}
      {poll && poll.loading && !poll.data ? <Skeleton /> : (
        <div className={poll?.changing ? "dtk-dim" : undefined}>{children}</div>
      )}
    </section>
  );
}

export const Skeleton = () => (
  <div className="dtk-skel" aria-hidden="true"><i /><i /><i /></div>
);

export function Light({ s, map, title }: { s: string | null | undefined; map: Record<string, { dot: string; word: string; cls: string }>;
  title?: string }) {
  const m = (s && map[s]) || { dot: "⚪", word: s ? String(s) : "Unknown", cls: "unk" };
  return <span className={`dtk-light ${m.cls}`} title={title}><span aria-hidden="true">{m.dot}</span> {m.word}</span>;
}

/** The info button beside a metric: its definition, on click or keyboard focus (and on hover). */
export function Info({ text, label = "What this is" }: { text: string | undefined | null; label?: string }) {
  const [open, setOpen] = useState(false);
  const id = useId();
  if (!text) return null;
  return (
    <span className="dtk-info">
      <button type="button" aria-label={label} aria-describedby={open ? id : undefined} aria-expanded={open}
        onClick={(e) => { e.stopPropagation(); setOpen((o) => !o); }} onBlur={() => setOpen(false)}
        onMouseEnter={() => setOpen(true)} onMouseLeave={() => setOpen(false)}>i</button>
      {open ? <span role="tooltip" id={id} className="dtk-info-pop">{text}</span> : null}
    </span>
  );
}

export function Stat({ k, v, sub, cls, info, big }: { k: string; v: ReactNode; sub?: ReactNode; cls?: string;
  info?: string | null; big?: boolean }) {
  return (
    <div className={`dtk-stat${big ? " big" : ""}`}>
      <span className="dtk-stat-k">{k}<Info text={info} label={`What "${k}" is`} /></span>
      <span className={`dtk-stat-v ${cls ?? ""}`}>{v}</span>
      {sub ? <span className="dtk-stat-s">{sub}</span> : null}
    </div>
  );
}

/** Money in the chosen currency, green or red by its sign (and signed, so colour never carries the sign alone). */
export function M({ v, signed = true, dp, plain }: { v: number | null | undefined; signed?: boolean; dp?: number; plain?: boolean }) {
  const m = useMoney();
  const cls = plain || v === null || v === undefined || !v ? "" : v > 0 ? "up" : "down";
  return <span className={`dtk-m ${cls}`}>{m.fmt(v, { signed, dp })}</span>;
}

export function Basis({ b }: { b: string | null | undefined }) {
  if (!b) return null;
  const t = b === "confirmed" ? ["Exchange-confirmed", "ok", "From Delta's own fills (prices, sizes, fees) and ledger."]
    : b === "open" ? ["Open", "info", "Still open: its P&L is unrealised."]
      : b.startsWith("app") ? ["App-calculated", "att", "Delta's fills for it were not all found; the app's own record is shown."]
        : ["Estimated", "unk", "Estimated: not every part is in Delta's records."];
  return <span className={`dtk-badge ${t[1]}`} title={t[2]}>{t[0]}</span>;
}

export const Pill = ({ children, cls = "" }: { children: ReactNode; cls?: string }) => <span className={`dtk-pill ${cls}`}>{children}</span>;

export function Empty({ children }: { children: ReactNode }) {
  return <div className="dtk-empty">{children}</div>;
}

/** A side panel (Trace Trade, a strategy's detail): Esc or the close button closes it. */
export function Drawer({ title, onClose, children, wide }: { title: ReactNode; onClose: () => void; children: ReactNode; wide?: boolean }) {
  return (
    <div className="dtk-drawer-bg" onClick={onClose} role="presentation">
      <aside className={`dtk-drawer${wide ? " wide" : ""}`} role="dialog" aria-modal="true" aria-label={typeof title === "string" ? title : "Details"}
        onClick={(e) => e.stopPropagation()} onKeyDown={(e) => { if (e.key === "Escape") onClose(); }}>
        <header className="dtk-drawer-h">
          <h3>{title}</h3>
          <button type="button" className="dtk-btn" onClick={onClose} autoFocus>Close</button>
        </header>
        <div className="dtk-drawer-b">{children}</div>
      </aside>
    </div>
  );
}

/** Options for a filter select from the values in the rows. */
export function Select({ label, value, set, options, all = "All" }: { label: string; value: string; set: (v: string) => void;
  options: (string | [string, string])[]; all?: string }) {
  return (
    <label className="dtk-sel">
      <span>{label}</span>
      <select value={value} onChange={(e) => set(e.target.value)}>
        <option value="">{all}</option>
        {options.map((o) => {
          const [v, t] = Array.isArray(o) ? o : [o, o];
          return <option key={v} value={v}>{t}</option>;
        })}
      </select>
    </label>
  );
}
export const uniq = (xs: (string | null | undefined)[]) => [...new Set(xs.filter((x): x is string => !!x))].sort();
