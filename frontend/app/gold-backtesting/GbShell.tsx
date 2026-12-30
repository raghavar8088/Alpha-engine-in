"use client";

// Gold BACKTESTING (25 Dec 2026, the owner: "create a module below the Gold Desk, name it as the Gold BACKTESTING, add this session's backtest
// data there"): what its two pages share - the child page's header, the banner, the file reader, the 1x / 10x switch, the number formats and
// the styles. The look is the Premium Strategies page's own (ps-*, PsBoardStyles.tsx). Nothing here can place an order.
import Link from "next/link";
import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import GlassPanel from "../../components/GlassPanel";
import PsBoardStyles from "../premium-strategies/PsBoardStyles";
import { inr, tone } from "../premium-strategies/format";
import { loadGb, openRow, type BtRow, type GbFile, type GbIndex } from "./gbData";

/* ---- words and numbers ------------------------------------------------------------------------------------------------------------- */

/** "+25.0%", "−4.8%", "+642%": one decimal, none from 100% up; a small figure that would read 0.0% keeps two decimals. */
export function pc(x: number | null | undefined): string {
  if (x == null) return "—";
  const a = Math.abs(x);
  const s = a >= 99.95 ? Math.round(a).toLocaleString("en-US") : a.toFixed(a >= 0.005 && a < 0.05 ? 2 : 1);
  return Number(s.replace(/,/g, "")) === 0 ? "0.0%" : `${x > 0 ? "+" : "−"}${s}%`;
}
/** A count: "26,198", the way the studies' own texts write them. */
export const count = (n: number) => Math.round(n).toLocaleString("en-US");
/** "4 October 2026" -> "4 Oct 2026, 10:05 PM IST": a start time in full, in Indian time whatever the viewer's clock says. */
export function istFull(iso: string): string {
  const d = new Date(Date.parse(iso) + 19_800_000);
  const mon = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][d.getUTCMonth()];
  const h = d.getUTCHours();
  return `${d.getUTCDate()} ${mon} ${d.getUTCFullYear()}, ${h % 12 || 12}:${String(d.getUTCMinutes()).padStart(2, "0")} ${h < 12 ? "AM" : "PM"} IST`;
}

/** A result in both units: the % and the rupees it made on Rs 10 lakh (`rs`: the exact rupees when known). */
export function MoneyTd({ x, rs, strong, title }: { x: number | null; rs: number | null; strong?: boolean; title?: string }) {
  return (
    <td className={tone(x)} data-sort={x ?? ""} title={title}>
      {strong ? <b>{pc(x)}</b> : pc(x)}
      {rs != null && <span className="gb-rs">{inr(rs)}</span>}
    </td>
  );
}

/* ---- the files --------------------------------------------------------------------------------------------------------------------- */

/** One of the module's files under /gbt/: its content once read, or why it could not be. `path` null: nothing to read. */
export function useGbFile<T>(path: string | null): { data: T | null; error: string | null; retry: () => void } {
  const [got, setGot] = useState<{ path: string; data: T | null; error: string | null } | null>(null);
  const [tries, setTries] = useState(0);
  useEffect(() => {
    if (!path) return;
    let live = true;
    loadGb<T>(path).then((data) => { if (live) setGot({ path, data, error: null }); })
      .catch((e) => { if (live) setGot({ path, data: null, error: e instanceof Error ? e.message : "Could not read the backtest file." }); });
    return () => { live = false; };
  }, [path, tries]);
  const retry = useCallback(() => { setGot(null); setTries((n) => n + 1); }, []);
  const mine = got && got.path === path ? got : null;       // another file's content never shows under this one's name
  return { data: mine?.data ?? null, error: mine?.error ?? null, retry };
}

/** A strategy's name from the index, "Breakout + Volume + HTF Trend · 30m"; some are a whole sentence of rules. */
export const nameOf = (index: GbIndex, sid: string): string => index.rules[sid]?.name ?? sid;
/** Its first part when it is long: "Gold London breakout: 00:00-06:00 UTC box under $45, ..." reads "Gold London breakout" in a table. */
export function shortName(name: string): string {
  if (name.length <= 40) return name;
  const cut = [": ", ", ", "; ", " ("].map((x) => name.indexOf(x, 8)).filter((i) => i > 0);
  return cut.length ? name.slice(0, Math.min(...cut)) : name;
}
/** The two cells every table here starts with, and their heads: the strategy and the version. */
export function NameTds({ sid, name, version }: { sid: string; name: string; version: string }) {
  return (
    <>
      <td className="l gb-stick" title={name}><span className="gb-sid">{sid}</span><span className="gb-nm">{shortName(name)}</span></td>
      <td className="l gb-stick2"><span className="gb-ver">{version}</span></td>
    </>
  );
}
export const NameThs = () => (<><th scope="col" className="l gb-stick">Strategy</th><th scope="col" className="l gb-stick2">Version</th></>);

/** A file's rows, each ready for a board (its trades and accounts are worked out when first shown). An original carries its whole name, a
 *  version the short one: what it changes stands beside it. */
export function useRows(file: GbFile | null, index: GbIndex): BtRow[] | null {
  return useMemo(() => file && file.rows.map((r) => openRow(file, r, r.v === "original" ? nameOf(index, r.s) : shortName(nameOf(index, r.s)))), [file, index]);
}

/** What stands in a view's place while its file is on its way, or when it cannot be read. */
export function FileState({ what, error, retry }: { what: string; error: string | null; retry: () => void }) {
  return (
    <GlassPanel title={what}>
      {error ? (
        <p className="ps-foot ps-neg">{error}{" "}<button type="button" className="ps-chip" onClick={retry}>Try again</button></p>
      ) : <p className="ps-foot" role="status">Loading the backtest file…</p>}
    </GlassPanel>
  );
}

/* ---- the address ------------------------------------------------------------------------------------------------------------------- */

/** The address says which view is open ("?study=own&s=SF0466"), so a view can be linked to and a reload keeps it. */
export function setQuery(q: Record<string, string | undefined>): void {
  const p = new URLSearchParams();
  Object.entries(q).forEach(([k, v]) => { if (v) p.set(k, v); });
  const s = p.toString();
  window.history.replaceState(null, "", `${window.location.pathname}${s ? `?${s}` : ""}`);
}

/* ---- parts of the page ------------------------------------------------------------------------------------------------------------- */

/** The child page's header: PageHeader's look with a way back in the breadcrumb (PageHeader's own crumb is one plain word). */
export function ChildHeader({ parent, title, subtitle }: { parent: { href: string; label: string }; title: string; subtitle: ReactNode }) {
  return (
    <div className="gb-head">
      <nav className="gb-crumbs" aria-label="Breadcrumb">
        <Link href="/dashboard">Home</Link>
        <span aria-hidden="true">›</span>
        <Link href={parent.href} prefetch={false}>{parent.label}</Link>
        <span aria-hidden="true">›</span>
        <span className="gb-here">{title}</span>
      </nav>
      <h1>{title}</h1>
      <p className="gb-sub">{subtitle}</p>
    </div>
  );
}

/** The banner: what these numbers are worth, in one breath. The paper view's own says it is paper money on live prices. */
export function GbBanner({ paper }: { paper?: boolean }) {
  return (
    <div className="ps-banner" role="note">
      <span className="ps-pill ps-pill-warn">{paper ? "Paper only" : "Backtest only"}</span>
      <span>
        <b>None of these strategies is proven.</b>{" "}
        {paper ? "These accounts trade paper money on live prices, and only their trades from now on are fair evidence."
          : "The numbers are the best of many tries on the same months, so good ones were bound to turn up."}{" "}
        Nothing here can place an order.
      </span>
    </div>
  );
}

/** Which account a table shows. */
export function LevSwitch({ lev, setLev }: { lev: 1 | 10; setLev: (x: 1 | 10) => void }) {
  return (
    <div className="ps-chips gb-lev" role="group" aria-label="Leverage">
      {([1, 10] as const).map((x) => (
        <button key={x} type="button" aria-pressed={lev === x} className={`ps-chip${lev === x ? " on" : ""}`} onClick={() => setLev(x)}>
          {x === 1 ? "1x (no leverage)" : "10x leverage"}
        </button>
      ))}
    </div>
  );
}

/** Every rule the module's pages need: the Premium boards' own, then this module's (gb-*). */
export function GbStyles() {
  return (
    <>
      <PsBoardStyles />
      <style jsx global>{`
        .gb a.ps-tab { text-decoration: none; }
        .gb-head { margin-bottom: 8px; }
        .gb-crumbs { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; font-size: 12.5px; color: var(--text-faint); margin-bottom: 10px; }
        .gb-crumbs a { color: var(--text-faint); text-decoration: none; }
        .gb-crumbs a:hover { color: var(--purple); }
        .gb-here { color: var(--text-muted); font-weight: 600; }
        .gb-head h1 { font-family: var(--font-display); font-weight: 800; font-size: 28px; letter-spacing: -0.2px; margin: 0 0 4px; text-wrap: balance; }
        .gb-sub { color: var(--text-muted); font-size: 13.5px; margin: 0; max-width: 720px; }
        .gb-p { font-size: 13px; line-height: 1.6; color: var(--text-muted); margin: 0 0 8px; }
        .gb-p b { color: var(--text); }
        .gb-ul { margin: 0 0 10px; padding: 0 0 0 16px; font-size: 13px; line-height: 1.6; color: var(--text-muted); }
        .gb-ul b { color: var(--text); }
        .gb-ul li + li { margin-top: 3px; }
        .gb .gb-lev { margin-bottom: 10px; }
        .gb-rs { display: block; font-size: 11px; font-weight: 500; opacity: 0.8; }
        .gb-dim { color: var(--text-faint); }
        .gb-nm { display: block; font-size: 11px; font-weight: 500; color: var(--text-faint); white-space: normal; }
        /* a wide table: both scrolls inside the box, the heads and the names stay in sight */
        .gb-box { overflow: auto; max-height: min(78vh, 900px); border: 1px solid var(--panel-border); border-radius: 10px; }
        .gb-tbl { width: 100%; border-collapse: separate; border-spacing: 0; font-size: 12.5px; font-variant-numeric: tabular-nums; }
        .gb-tbl th, .gb-tbl td { text-align: right; padding: 7px 10px; border-bottom: 1px solid var(--panel-border); white-space: nowrap; color: var(--text); }
        .gb-tbl thead th { position: sticky; top: 0; z-index: 2; background: var(--panel); font-size: 10.5px; font-weight: 800; letter-spacing: 0.04em;
                           text-transform: uppercase; color: var(--text-muted); vertical-align: bottom; }
        .gb-tbl .l { text-align: left; }
        .gb-tbl .w { text-align: left; white-space: normal; min-width: 260px; max-width: 420px; color: var(--text-muted); line-height: 1.45; }
        .gb-tbl tbody tr:hover td { background: var(--canvas-soft); }
        .gb-tbl tbody tr.gb-orig td { background: var(--canvas-soft); }
        .gb-tbl .gb-sid { font-weight: 800; color: var(--purple); }
        .gb-tbl .gb-ver { font-weight: 800; }
        .gb-tbl .gb-stick { position: sticky; left: 0; z-index: 1; background: var(--panel); min-width: 190px; max-width: 190px; }
        .gb-tbl .gb-stick2 { position: sticky; left: 190px; z-index: 1; background: var(--panel); box-shadow: 1px 0 0 var(--panel-border); }
        .gb-tbl thead .gb-stick, .gb-tbl thead .gb-stick2 { z-index: 3; }
        .gb-sortable { cursor: pointer; user-select: none; }
        .gb-sortable button { all: unset; cursor: pointer; }
        .gb-sortable button:focus-visible { outline: 2px solid var(--purple); outline-offset: 2px; border-radius: 3px; }
        .gb-arrow { margin-left: 4px; font-size: 9px; opacity: 0.35; }
        .gb-arrow.on { opacity: 1; color: var(--purple); }
        .gb-btn { background: var(--canvas-soft); border: 1px solid var(--panel-border); color: var(--text-muted); padding: 5px 10px; border-radius: 8px;
                  font-size: 11.5px; font-weight: 700; cursor: pointer; white-space: nowrap; }
        .gb-btn:hover:not(:disabled) { color: var(--purple); border-color: var(--purple); }
        .gb-btn:disabled { opacity: 0.5; cursor: default; }
        .gb-filters { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 12px; margin-bottom: 12px; font-size: 12.5px; color: var(--text-muted); }
        .gb-filters label { display: inline-flex; align-items: center; gap: 6px; font-weight: 700; }
        .gb-filters select, .gb-filters input[type="search"] { background: var(--panel); color: var(--text); border: 1px solid var(--panel-border); border-radius: 8px;
                                                                padding: 6px 10px; font: inherit; font-weight: 500; max-width: 100%; }
        .gb-filters select { max-width: 260px; }
        .gb-filters input[type="search"] { width: 240px; }
        .gb-pager { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-top: 10px; font-size: 12.5px; color: var(--text-muted); }
        .gb-pager .gb-far { margin-left: auto; }
        .gb-h { font-size: 13.5px; font-weight: 800; color: var(--text); margin: 16px 0 6px; }
        .gb-day { text-align: center !important; }
        .gb-day.up { background: var(--gain-dim); color: var(--gain); }
        .gb-day.dn { background: var(--loss-dim); color: var(--loss); }
        .gb-state { display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 11px; font-weight: 800; background: var(--canvas-soft);
                    color: var(--text-muted); border: 1px solid var(--panel-border); }
        .gb-state.live { background: var(--gain-dim); color: var(--gain); border-color: transparent; }
        .gb-state.trade { background: var(--purple-dim); color: var(--purple); border-color: transparent; }
        .gb-state.bad { background: var(--loss-dim); color: var(--loss); border-color: transparent; }
        @media (max-width: 720px) {
          /* a panel's note goes under its title instead of running off the screen */
          .ps-page.gb .panel-head, .ps-page .gb .panel-head { flex-wrap: wrap; gap: 4px 12px; }
          .ps-page.gb .panel-note, .ps-page .gb .panel-note { white-space: normal; }
          .gb .gb-many { max-height: 176px; overflow-y: auto; }
          .gb-tbl .gb-stick { min-width: 74px; max-width: 74px; }
          .gb-tbl .gb-stick .gb-nm { display: none; }
          .gb-tbl .gb-stick2 { left: 74px; }
          .gb-filters input[type="search"] { width: 100%; }
        }
      `}</style>
    </>
  );
}
