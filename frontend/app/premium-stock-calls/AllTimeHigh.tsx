"use client";

// Premium stock trade calls, second tab: "All time high stocks trading" (27 Dec 2026, the owner's ask). Two parts:
//   Stocks at all-time high    every share of NSE's main board at its all-time high, with its stock, fundamental and momentum rating
//   Swing trading signals      paper signals of five all-time-high strategies with entry, stop loss and targets, made by the server every evening
// Data: lib/athStocks.ts. No order is ever sent. Everything that is chosen stands in the address, as in the first tab.

import { useCallback, useEffect, useMemo, useRef, useState, type MouseEvent, type ReactNode } from "react";
import PageHeader from "../../components/PageHeader";
import GlassPanel from "../../components/GlassPanel";
import ErrorBanner from "../../components/ErrorBanner";
import { refreshing } from "../../lib/api";
import { PLAN_KEYS, forget, loadAth, quotesOf, type Ath, type Plan } from "../../lib/athStocks";
import { Locked, day, lock, num, running, weekday } from "../../lib/stockCalls";
import AthShare from "./AthShare";
import AthSignalView from "./AthSignalView";
import AthSignals from "./AthSignals";
import AthStocks, { SORT_KEYS, type Sort } from "./AthStocks";
import AthStyles from "./athStyles";
import Gate from "./Gate";
import Styles from "./styles";

export interface Address {
  sub: "stocks" | "signals"; near: "at" | "new" | "five"; fund: string; mom: string; withsig: string; young: string; calm: string; sec: string; q: string; sort: Sort; layout: "" | "cards" | "list"; share: string;
  view: "open" | "done" | "void" | "results"; plan: Plan | "all"; firm: string; find: string; order: "new" | "best" | "worst"; page: number; sig: string;
}
const START: Address = { sub: "stocks", near: "at", fund: "", mom: "", withsig: "", young: "", calm: "", sec: "", q: "", sort: "stock", layout: "", share: "", view: "open", plan: "all", firm: "", find: "", order: "new", page: 1, sig: "" };
const KEYS = Object.keys(START) as (keyof Address)[], YES = ["1"];
const ONLY: Partial<Record<keyof Address, readonly string[]>> = {
  sub: ["stocks", "signals"], near: ["at", "new", "five"], fund: YES, mom: YES, withsig: YES, young: YES, calm: YES, firm: YES, sort: SORT_KEYS, layout: ["cards", "list"], view: ["open", "done", "void", "results"], plan: ["all", ...PLAN_KEYS], order: ["new", "best", "worst"],
};
function readAddress(): Address {
  const s = new URLSearchParams(window.location.search), out: Record<string, unknown> = { ...START };
  for (const k of KEYS) {
    const v = s.get(k);
    if (v == null) continue;
    if (k === "page") out[k] = Math.max(1, Math.floor(Number(v)) || 1);
    else if (ONLY[k] ? ONLY[k]!.includes(v) : v.length < 60) out[k] = v;
  }
  return out as unknown as Address;
}
function writeAddress(a: Address): string {
  const s = new URLSearchParams({ tab: "ath" });
  for (const k of KEYS) if (a[k] !== START[k]) s.set(k, String(a[k]));
  return `${window.location.pathname}?${s}`;
}
export type Go = (change: Partial<Address>, push?: boolean) => void;
export type Link = (to: Partial<Address>) => { href: string; onClick: (e: MouseEvent) => void };
/** how many views were opened from here: 0 = the first one of this visit, so "back" has nowhere to go */
const depth = () => Number((window.history.state as { ath?: number } | null)?.ath) || 0;

export default function AllTimeHigh({ tabs }: { tabs: ReactNode }) {
  const [u, setU] = useState<Address | null>(null);                        // null until the address has been read in the browser
  const [a, setA] = useState<Ath | null | undefined>(undefined);           // undefined: not read yet, null: the server has not sent it yet
  const [error, setError] = useState<string | null>(null);
  const [shut, setShut] = useState(false);
  const [busy, setBusy] = useState(false);
  const [wide, setWide] = useState(true);
  const here = useRef<Address>(START), alive = useRef(true), scrolls = useRef<number[]>([]), to = useRef<number | null>(null);

  useEffect(() => {
    const read = () => { here.current = readAddress(); setU(here.current); };
    const back = () => { to.current = scrolls.current[depth()] ?? 0; read(); };
    const m = window.matchMedia("(min-width: 1000px)"), size = () => setWide(m.matches);
    read();
    size();
    window.addEventListener("popstate", back);
    m.addEventListener("change", size);
    return () => { window.removeEventListener("popstate", back); m.removeEventListener("change", size); };
  }, []);
  useEffect(() => {                                                        // back in a list: to where it was
    if (to.current != null) { const y = to.current; to.current = null; requestAnimationFrame(() => window.scrollTo({ top: y })); }
  }, [u]);

  const load = useCallback(async () => {
    try {
      const x = await loadAth();
      if (alive.current) { setA(x); setShut(false); setError(null); }
    } catch (e) {
      if (!alive.current) return;
      if (e instanceof Locked) { setShut(true); setA(undefined); setError(null); } else setError(e instanceof Error ? e.message : String(e));
    }
  }, []);
  useEffect(() => {
    alive.current = true;
    load();
    const t = setInterval(() => { if (!document.hidden) load(); }, 5 * 60_000);
    return () => { alive.current = false; clearInterval(t); };
  }, [load]);
  const refresh = useCallback(async () => { setBusy(true); try { await refreshing(load); } finally { setBusy(false); } }, [load]);

  const go: Go = useCallback((change, push = false) => {
    const next = { ...here.current, ...change };
    if (change.page == null && change.sig == null && change.share == null) next.page = 1;
    here.current = next;
    setU(next);
    if (push) { scrolls.current[depth()] = window.scrollY; window.history.pushState({ ath: depth() + 1 }, "", writeAddress(next)); } else window.history.replaceState({ ath: depth() }, "", writeAddress(next));
  }, []);
  const link: Link = useCallback((change) => ({
    href: u ? writeAddress({ ...u, ...change }) : "?tab=ath",
    onClick: (e) => {
      if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return;
      e.preventDefault();
      go(change, true);
      window.scrollTo({ top: 0 });
    },
  }), [go, u]);
  const back = useCallback(() => { if (depth() > 0) window.history.back(); else { go({ share: "", sig: "" }, true); window.scrollTo({ top: 0 }); } }, [go]);
  const quotes = useMemo(() => (a ? quotesOf(a) : { map: new Map<string, number>(), fresh: false }), [a]);

  const top = (
    <>
      <PageHeader onRefresh={refresh} refreshing={busy} crumb="Premium stock trade calls" title="Premium stock trade calls"
        subtitle="All shares of NSE at their all-time high with their ratings, and swing signals of all-time-high strategies. Paper money, no real order is ever sent." />
      {tabs}
    </>
  );
  const styles = <><Styles /><AthStyles /></>;
  if (shut) return <div className="psc">{top}<Gate onOpen={load} />{styles}</div>;
  if (!u || !a) {
    return (
      <div className="psc">
        {top}
        {error ? <ErrorBanner message={error} onRetry={() => { setError(null); load(); }} /> : a === null ? <GlassPanel><p className="psc-empty">The server has not sent this list yet. It is made every evening after the close.</p></GlassPanel> : <div className="psc-loading" aria-busy="true"><span /><span /><span /></div>}
        {styles}
      </div>
    );
  }
  const L = a.list, share = u.share ? L.shares.find((s) => s.sym === u.share) : null, signal = u.sig ? a.byId.get(u.sig) : null;
  if (u.share || u.sig) {
    return (
      <div className="psc">
        {top}
        {u.sig ? signal ? <AthSignalView key={signal.id} s={signal} a={a} quotes={quotes} onBack={back} link={link} /> : <Missing text={`There is no signal \u201c${u.sig}\u201d.`} go={go} />
          : share ? <AthShare key={share.sym} s={share} a={a} onBack={back} link={link} /> : <Missing text={`${u.share} is not within 5% of its all-time high now.`} go={go} />}
        {styles}
      </div>
    );
  }
  const live = a.calls.filter(running).length;
  return (
    <div className="psc">
      {top}
      {error && <ErrorBanner message={`${error} The list stands as of ${day(L.at)}, ${L.at.slice(11)}.`} onRetry={refresh} />}
      {a.problem && <p className="psc-note">{a.problem}</p>}
      <div className="psc-tabs ath-tabs" role="group" aria-label="All time high stocks trading">
        <button type="button" aria-pressed={u.sub === "stocks"} onClick={() => go({ sub: "stocks" }, true)}>Stocks at all-time high<i>{num(L.n.near)}</i></button>
        <button type="button" aria-pressed={u.sub === "signals"} onClick={() => go({ sub: "signals" }, true)}>Swing trading signals<i>{num(live)}</i></button>
      </div>
      <p className="psc-notice">
        {u.sub === "signals" ? <><b>PAPER MONEY</b><span>These strategies have not been tested on past years. They are not proven, and no profit is promised.</span></> : <b>{L.live ? "PRICES OF TODAY" : "CLOSING PRICES"}</b>}
        <span>{L.live ? `NSE, ${weekday(L.day)}, ${L.at.slice(11)}; new ones every 10 minutes` : `NSE, ${weekday(L.day)}`}</span>
        {a.checked && <span>Looked for new prices: {day(a.checked)}, {a.checked.slice(11)}</span>}
      </p>
      {u.sub === "stocks" ? <AthStocks a={a} u={u} go={go} link={link} wide={wide} /> : <AthSignals a={a} u={u} quotes={quotes} go={go} link={link} wide={wide} />}
      <p className="psc-foot psc-end"><button type="button" className="psc-btn" onClick={() => { lock(); forget(); setA(undefined); setShut(true); }}>Lock this page</button></p>
      <p className="psc-foot psc-end">Paper money. No order is sent anywhere, and nothing here is investment advice.</p>
      {styles}
    </div>
  );
}
const Missing = ({ text, go }: { text: string; go: Go }) => <GlassPanel><p className="psc-empty">{text} <button type="button" className="psc-btn" onClick={() => go({ share: "", sig: "" }, true)}>All of them</button></p></GlassPanel>;
