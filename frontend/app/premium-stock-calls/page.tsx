"use client";

// Premium stock trade calls (27 Dec 2026, the owner's ask: a new module below Indian Market Option Live Trading, working like a wealth
// advisory's "all recommendations" page: open calls, part profit booked, closed; long term, short term, swing; a page for every call).
// The calls are the app's own: its server makes them every evening by fixed rules from NSE's closing prices, on PAPER. No order is ever sent.
// The calls of 1 January to 24 December 2026 were worked out afterwards, once, with the same rules, and say so everywhere.
// Data: lib/stockCalls.ts. Everything that is chosen on the page stands in its address, so a view can be kept or sent.

import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent, type MouseEvent, type ReactNode } from "react";
import PageHeader from "../../components/PageHeader";
import GlassPanel from "../../components/GlassPanel";
import ErrorBanner from "../../components/ErrorBanner";
import { refreshing } from "../../lib/api";
import {
  HORIZONS, H_KEYS, LIVE_FROM, Locked, STAKE, lock, unlock, action, bookedOf, bought, begun, cls, day, heldDays, loadFixed, loadLive, loadQuotes, marketOpen, merge, num, ofKind, partSales, partWord, pc, priceOf, resultOf, rs, running, sp, srs, stats, history, weekday,
  type Call, type Fixed, type Horizon, type Kind, type Live, type PartSale, type Quotes,
} from "../../lib/stockCalls";
import CallView from "./CallView";
import Results from "./Results";
import { ActionChip, HorizonChip, Icon, Mark, Move, NoSort, Track } from "./parts";
import Styles from "./styles";

type View = "open" | "part" | "closed" | "results";
type Sub = "done" | "sales" | "void";
interface Address { view: View; h: Horizon | "all"; act: "all" | "buy" | "hold"; sub: Sub; made: Kind; from: string; to: string; q: string; sort: "new" | "best" | "worst"; layout: "cards" | "list"; page: number; call: string }
const START: Address = { view: "open", h: "all", act: "all", sub: "done", made: "all", from: "", to: "", q: "", sort: "new", layout: "cards", page: 1, call: "" };
const ONLY: Partial<Record<keyof Address, readonly string[]>> = {
  view: ["open", "part", "closed", "results"], h: ["all", ...H_KEYS], act: ["all", "buy", "hold"], sub: ["done", "sales", "void"], made: ["all", "live", "back"], sort: ["new", "best", "worst"], layout: ["cards", "list"],
};
function readAddress(): Address {
  const s = new URLSearchParams(window.location.search), out: Record<string, unknown> = { ...START };
  for (const k of Object.keys(START) as (keyof Address)[]) {
    const v = s.get(k);
    if (v == null) continue;
    if (k === "page") out[k] = Math.max(1, Math.floor(Number(v)) || 1);
    else if (ONLY[k] ? ONLY[k]!.includes(v) : k === "from" || k === "to" ? /^\d{4}-\d{2}-\d{2}$/.test(v) : v.length < 60) out[k] = v;
  }
  return out as unknown as Address;
}
function writeAddress(a: Address): string {
  const s = new URLSearchParams();
  for (const k of Object.keys(START) as (keyof Address)[]) if (a[k] !== START[k]) s.set(k, String(a[k]));
  const t = s.toString();
  return window.location.pathname + (t ? `?${t}` : "");
}
type Link = (id: string) => { href: string; onClick: (e: MouseEvent) => void };

const KINDS: [Kind, string][] = [["all", "All"], ["live", "Made live"], ["back", "2026, worked out"]];
function Seg<T extends string>({ value, list, on, label, className = "" }: { value: T; list: [T, ReactNode][]; on: (v: T) => void; label: string; className?: string }) {
  return <div className={`psc-seg ${className}`} role="group" aria-label={label}>{list.map(([k, t]) => <button type="button" key={k} aria-pressed={value === k} onClick={() => on(k)}>{t}</button>)}</div>;
}

// ---------------------------------------------------------------- the top of the page
function Find({ calls, link }: { calls: Call[]; link: Link }) {
  const [t, setT] = useState("");
  const q = t.trim().toLowerCase();
  const hits = useMemo(() => (q ? calls.filter((c) => c.sym.toLowerCase().includes(q) || c.name.toLowerCase().includes(q)).sort((a, b) => Number(running(b)) - Number(running(a)) || b.made.localeCompare(a.made)).slice(0, 8) : []), [calls, q]);
  return (
    <div className="psc-find">
      <Icon><circle cx="11" cy="11" r="6.5" /><path d="M16 16l4.5 4.5" /></Icon>
      <input type="search" value={t} onChange={(e) => setT(e.target.value)} placeholder="Find a call: share or company" aria-label="Find a call by share or company" />
      {q && (
        <div className="psc-hits">
          {hits.length === 0 ? <p>No call in “{t.trim()}”.</p> : hits.map((c) => (
            <a key={c.id} {...link(c.id)}><Mark sym={c.sym} /><span><b>{c.sym}</b><small>{HORIZONS[c.h].name}, made {day(c.made)}</small></span><ActionChip c={c} /></a>
          ))}
        </div>
      )}
    </div>
  );
}

function Hero({ calls, fixed, live, quotes, kind, onKind, link }: { calls: Call[]; fixed: Fixed; live: Live | null; quotes: Quotes; kind: Kind; onKind: (k: Kind) => void; link: Link }) {
  const mine = useMemo(() => calls.filter((c) => ofKind(c, kind)), [calls, kind]);
  const s = useMemo(() => stats(mine, quotes), [mine, quotes]);
  const h = useMemo(() => history(fixed, live, kind), [fixed, live, kind]);
  const ix = h.length > 1 ? h[h.length - 1].ix / h[0].ix - 1 : null, total = s.sum * STAKE;
  const back = mine.filter((c) => bought(c) && c.back).length;
  return (
    <section className="psc-hero">
      <div className="psc-hero-l">
        <p className="psc-eyebrow">Shares on NSE · our own calls · paper money</p>
        <h2>When to buy, where to sell, and what came of it.</h2>
        <p className="psc-lead">Every evening after the close the server looks at the 500 most traded shares and makes new calls by fixed rules: a buy range, targets and a stop loss. Part profits and stop losses are booked by themselves.</p>
        <Find calls={calls} link={link} />
        <p className="psc-when"><Icon><rect x="4" y="5" width="16" height="15" rx="2" /><path d="M4 10h16M8 3v4M16 3v4" /></Icon><span>Next calls: <b>{weekday(live?.next ?? LIVE_FROM)}</b>, from about 18:00</span></p>
      </div>
      <div className="psc-score">
        <div className="psc-score-head"><h3>Results so far</h3><Seg value={kind} list={KINDS} on={onKind} label="Which calls are counted" /></div>
        {s.bought === 0 ? <p className="psc-none">{mine.length ? <><b>{num(mine.length)}</b> live {mine.length === 1 ? "call is" : "calls are"} made, none is bought yet. The paper account buys from the next trading day on.</> : <>The first live calls are made on <b>{weekday(LIVE_FROM)}</b>, after the close.</>}</p> : <>
          <p className="psc-total"><b className={total >= 0 ? "up" : "down"}>{srs(total)}</b><span>{s.bought} calls together, {rs(STAKE)} in each</span></p>
          <p className="psc-vs">{sp(total / fixed.pot)} of {rs(fixed.pot)}, the money for all places{ix != null && <> · NIFTY 500 in that time {sp(ix)}</>}</p>
          <div className="psc-kpis">
            <div><span>In profit</span><b>{pc(s.won / s.bought)}</b><small>{num(s.won)} of {num(s.bought)} calls</small></div>
            <div><span>Average a call</span><b className={s.avg >= 0 ? "up" : "down"}>{sp(s.avg, 2)}</b><small>{srs(s.avg * STAKE)}, after costs</small></div>
            <div><span>Average time</span><b>{s.done ? `${num(s.held)} days` : "—"}</b><small>{num(s.done)} finished calls</small></div>
            <div><span>Open now</span><b>{num(s.open)}</b><small>{s.open ? `${srs(s.openSum * STAKE)} together` : "no open call"}</small></div>
          </div>
          <p className="psc-fine">Open calls count at their price now, also when they are in loss.{back > 0 && ` ${back === s.bought ? "All of these" : `${num(back)} of these`} calls were worked out afterwards.`}</p>
        </>}
      </div>
    </section>
  );
}

/** The newest sales, wins and losses alike, moving slowly; it stands still under the mouse, and for whoever wants less motion. */
function Latest({ calls, link }: { calls: Call[]; link: Link }) {
  const list = useMemo(() => {
    const out: { c: Call; d: string; text: string; how: string; v: number }[] = [];
    for (const p of partSales(calls)) if (!(p.c.st === "done" && p.c.end?.[2] === `T${p.n}`)) out.push({ c: p.c, d: p.day, text: `Target ${p.n} reached`, how: `${partWord(p.part)} sold ${sp(p.gain)}`, v: p.gain });
    for (const c of calls) if (c.st === "done" && c.end) out.push({ c, d: c.end[0], text: action(c).text, how: `${sp(c.res)} in ${heldDays(c)} days`, v: c.res ?? 0 });
    return out.sort((a, b) => b.d.localeCompare(a.d)).slice(0, 16);
  }, [calls]);
  if (!list.length) return null;
  const row = (hidden: boolean) => (
    <div className="psc-latest-row" aria-hidden={hidden || undefined}>
      {list.map((e, i) => <a key={i} {...link(e.c.id)} tabIndex={hidden ? -1 : undefined}><span className={`psc-tag ${e.v > 0 ? "win" : "loss"}`}>{e.text}</span><b>{e.c.sym}</b><span>{e.how}</span><span>{day(e.d)}</span></a>)}
    </div>
  );
  return <section className="psc-latest" aria-label="Newest results"><div className="psc-latest-in">{row(false)}{row(true)}</div></section>;
}

// ---------------------------------------------------------------- one call as a card
function Card({ c, quotes, link, wide }: { c: Call; quotes: Quotes; link: Link; wide?: boolean }) {
  const p = priceOf(c, quotes), r = resultOf(c, p?.price), next = c.t[c.hit ?? 0], booked = bookedOf(c);
  const box = c.st === "done" ? { name: "Result", big: sp(r), small: srs((r ?? 0) * STAKE), tone: (r ?? 0) > 0 ? "up" : "down" }
    : c.st === "void" ? { name: "Result", big: "—", small: "not bought", tone: "" }
      : { name: `Target ${(c.hit ?? 0) + 1}`, big: sp(next / (c.st === "wait" ? c.hi : p?.price ?? c.hi) - 1), small: rs(next), tone: "up" };
  const facts: [string, ReactNode][] = wide ? [["Buy until", day(c.until ?? "")], ["At or below", rs(c.hi)], ["Strength", `place ${c.why.place}`]] : c.st === "part" ? [["Part profit booked", <span key="b" className={cls(booked)}>{sp(booked)}</span>], ["Shares held", pc(c.left ?? 0)], ["Stop loss now", rs(c.sl)]]
    : c.st === "done" ? [["Bought at", rs(c.buy?.[2])], ["Last sale at", rs(c.end?.[1])], ["Held", `${heldDays(c)} days`]]
      : [["Buy range", `${rs(c.lo)}–${num(c.hi, c.hi % 1 ? 2 : 0)}`], ["Stop loss", rs(c.sl)], c.t.length > 2 ? ["Last target", rs(c.t[2])] : ["Target 2", rs(c.t[1])]];
  return (
    <a className={`psc-card ${c.st}${wide ? " wide" : ""}`} {...link(c.id)}>
      <div className="psc-chips"><ActionChip c={c} /><HorizonChip h={c.h} /></div>
      <div className="psc-card-mid">
        <div className="psc-card-who">
          <h3>{c.sym}</h3>
          <p className="name" title={c.name}>{c.name}</p>
          {p ? <p className="price"><b>{rs(p.price)}</b> <Move pct={p.pct} />{quotes.fresh && !p.now && <span className="psc-dim"> close {day(p.day).slice(0, -5)}</span>}</p> : <p className="price"><span className="psc-dim">Call price</span> <b>{rs(c.c)}</b></p>}
        </div>
        <div className={`psc-box ${box.tone}`}><small>{box.name}</small><b>{box.big}</b><span>{box.small}</span></div>
      </div>
      <Track c={c} price={c.st === "done" ? c.end?.[1] ?? null : p?.price ?? null} big={wide} />
      <dl className={wide || c.st === "part" || c.st === "done" ? "even" : ""}>{facts.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
      <div className="psc-card-end">
        <span>{c.end ? `Ended ${day(c.end[0])}` : `Made ${day(c.made)}`}{c.back ? " · worked out afterwards" : ""}</span>
        {running(c) && r != null && <b className={cls(r)}>{sp(r)} so far</b>}
      </div>
    </a>
  );
}
function SaleCard({ s, link }: { s: PartSale; link: Link }) {
  const last = s.n === s.c.t.length;
  return (
    <a className="psc-card sale" {...link(s.c.id)}>
      <div className="psc-chips"><span className="psc-act psc-act-win"><Icon tone="win" />Target {s.n} reached</span><HorizonChip h={s.c.h} /></div>
      <div className="psc-card-mid">
        <div className="psc-card-who"><h3>{s.c.sym}</h3><p className="name" title={s.c.name}>{s.c.name}</p></div>
        <div className="psc-box up"><small>Sold at</small><b>{sp(s.gain)}</b><span>{rs(s.price)}</span></div>
      </div>
      <dl><div><dt>Part sold</dt><dd>{last ? "the rest" : partWord(s.part)}</dd></div><div><dt>Whole call</dt><dd>{s.c.st === "done" ? <span className={cls(s.c.res)}>{sp(s.c.res)}</span> : "still open"}</dd></div></dl>
      <div className="psc-card-end"><span>Sold {day(s.day)}{s.c.back ? " · worked out afterwards" : ""}</span></div>
    </a>
  );
}

// ---------------------------------------------------------------- the same as a table
function List({ view, sub, rows, sales, quotes, link }: { view: View; sub: Sub; rows: Call[]; sales: PartSale[]; quotes: Quotes; link: Link }) {
  const who = (c: Call) => <td className="psc-td-who" data-sort={c.sym}><a {...link(c.id)}><Mark sym={c.sym} /><span><b>{c.sym}</b><small>{c.name}</small></span></a></td>;
  if (view === "closed" && sub === "sales") {
    return (
      <table className="psc-t">
        <thead><tr><th>Share</th><th>Target</th><th>Kind</th><th className="r">Above the buying price</th><th className="r">Sold at</th><th className="r">Part sold</th><th className="r">Sold on</th><th className="r">Whole call</th></tr></thead>
        <tbody>{sales.map((s) => <tr key={`${s.c.id}${s.n}`}>{who(s.c)}<td className="n">Target {s.n}</td><td className="n">{HORIZONS[s.c.h].name}</td><td className="r psc-up"><b>{sp(s.gain)}</b></td><td className="r">{rs(s.price)}</td><td className="r">{pc(s.part)}</td><td className="r" data-sort={s.day}>{day(s.day)}</td><td className={`r ${cls(s.c.res)}`}>{s.c.st === "done" ? sp(s.c.res) : "still open"}</td></tr>)}</tbody>
      </table>
    );
  }
  if (view === "closed") {
    return sub === "void" ? (
      <table className="psc-t">
        <thead><tr><th>Share</th><th>Kind</th><th className="r">Buy range</th><th>Made on</th><th>Why it was not bought</th></tr></thead>
        <tbody>{rows.map((c) => <tr key={c.id}>{who(c)}<td className="n">{HORIZONS[c.h].name}</td><td className="r">{rs(c.lo)} to {rs(c.hi)}</td><td className="n" data-sort={c.made}>{day(c.made)}</td><td>{c.end?.[2] === "opened below the stop loss" ? "It opened below the stop loss" : "Not in the buy range within 3 trading days"}</td></tr>)}</tbody>
      </table>
    ) : (
      <table className="psc-t">
        <thead><tr><th>Share</th><th className="r">Result</th><th className="r">Rupees</th><th>End</th><th>Kind</th><th className="r">Bought</th><th className="r">Last sale</th><th className="r">Held</th></tr></thead>
        <tbody>{rows.map((c) => <tr key={c.id}>{who(c)}<td className={`r ${cls(c.res)}`}><b>{sp(c.res)}</b></td><td className={`r ${cls(c.res)}`}>{srs((c.res ?? 0) * STAKE)}</td><td className="n"><ActionChip c={c} /></td><td className="n">{HORIZONS[c.h].name}</td>
          <td className="r" data-sort={c.buy?.[0]}>{rs(c.buy?.[2])}<small>{day(c.buy?.[0] ?? "")}</small></td><td className="r" data-sort={c.end?.[0]}>{rs(c.end?.[1])}<small>{day(c.end?.[0] ?? "")}</small></td><td className="r" data-sort={heldDays(c)}>{heldDays(c)} days</td></tr>)}</tbody>
      </table>
    );
  }
  return (
    <table className="psc-t">
      <thead><tr><th>Share</th><th className="r">Result so far</th><th className="r">Rupees</th><th>Now</th><th>Kind</th><th className="r">Price</th>{view === "part" && <><th className="r">Part profit booked</th><th className="r">Shares held</th></>}<th className="r">Next target</th><th className="r">Stop loss</th><th className="r">Buy range</th><th className="r">Made on</th></tr></thead>
      <tbody>{rows.map((c) => {
        const p = priceOf(c, quotes), r = resultOf(c, p?.price), next = c.t[c.hit ?? 0], b = bookedOf(c), way = next / (c.st === "wait" ? c.hi : p?.price ?? c.hi) - 1;
        return (
          <tr key={c.id}>{who(c)}<td className={`r ${cls(r)}`} data-sort={r ?? ""}>{r == null ? <span className="psc-dim">not bought yet</span> : <b>{sp(r)}</b>}</td><td className={`r ${cls(r)}`}>{r == null ? "—" : srs(r * STAKE)}</td><td className="n"><ActionChip c={c} /></td><td className="n">{HORIZONS[c.h].name}</td><td className="r" data-sort={p?.price}>{rs(p?.price)}<small><Move pct={p?.pct ?? null} /></small></td>
            {view === "part" && <><td className={`r ${cls(b)}`}>{sp(b)}</td><td className="r">{pc(c.left ?? 0)}</td></>}<td className="r" data-sort={way}>{rs(next)}<small>{sp(way)}</small></td><td className="r">{rs(c.sl)}</td><td className="r" data-sort={c.lo}>{rs(c.lo)} to {rs(c.hi)}</td><td className="r" data-sort={c.made}>{day(c.made)}</td></tr>
        );
      })}</tbody>
    </table>
  );
}

/** The calls on the screen as a file for Excel: every column says its unit. */
function download(rows: Call[], quotes: Quotes) {
  const head = ["Call", "Kind", "Share", "Company", "Sector", "Made on", "Worked out afterwards", "State", "Buy from (Rs)", "Buy to (Rs)", "Stop loss at the call (Rs)", "Stop loss now (Rs)", "Target 1 (Rs)", "Target 2 (Rs)", "Target 3 (Rs)", "Bought on", "Bought at (Rs)", "Shares still held (%)", "Price now (Rs)", "Ended on", "Last sale at (Rs)", "Result after costs (%)", `Result on Rs ${num(STAKE)} (Rs)`];
  const body = rows.map((c) => {
    const p = priceOf(c, quotes), r = resultOf(c, p?.price);
    return [c.id, HORIZONS[c.h].name, c.sym, c.name, c.sec, c.made, c.back ? "yes" : "no", action(c).text, c.lo, c.hi, c.sl0, c.sl, c.t[0], c.t[1], c.t[2] ?? "", c.buy?.[0] ?? "", c.buy?.[2] ?? "", c.buy ? Math.round(100 * (c.left ?? 0)) : "", p?.price ?? "", c.end?.[0] ?? "", c.end?.[1] ?? "", r == null ? "" : (100 * r).toFixed(2), r == null ? "" : Math.round(r * STAKE)];
  });
  const text = "\ufeff" + [head, ...body].map((l) => l.map((x) => (/[",\n]/.test(String(x)) ? `"${String(x).replace(/"/g, '""')}"` : x)).join(",")).join("\r\n");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([text], { type: "text/csv;charset=utf-8" }));
  a.download = "premium-stock-trade-calls.csv";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}

// ---------------------------------------------------------------- the rules, in short
function Rules() {
  return (
    <GlassPanel title="How the calls are made" note="the same rules every evening, fixed on 27 Dec 2026">
      <div className="psc-scroll">
        <table className="psc-t psc-rules">
          <thead><tr><th><NoSort /></th>{H_KEYS.map((h) => <th key={h}>{HORIZONS[h].name}<NoSort /></th>)}</tr></thead>
          <tbody>
            <tr><th scope="row">Time</th>{H_KEYS.map((h) => <td key={h}>{HORIZONS[h].time}, at most {HORIZONS[h].days} trading days</td>)}</tr>
            <tr><th scope="row">Which share</th><td>one of the 50 strongest, above its 50-day average</td><td>one of the 100 strongest, back at its rising 20-day average, and up that day</td><td>one of the 100 strongest, at its highest close in 20 days</td></tr>
            <tr><th scope="row">Stop loss</th>{H_KEYS.map((h) => <td key={h} className="psc-down">−{HORIZONS[h].stop}%</td>)}</tr>
            <tr><th scope="row">Targets</th>{H_KEYS.map((h) => <td key={h}>{HORIZONS[h].goals.map((g, i) => <div key={g}><b className="psc-up">+{g}%</b> {i === HORIZONS[h].goals.length - 1 ? "the rest" : partWord(HORIZONS[h].parts[i])} is sold</div>)}</td>)}</tr>
            <tr><th scope="row">Open at once</th>{H_KEYS.map((h) => <td key={h}>at most {HORIZONS[h].open} calls</td>)}</tr>
          </tbody>
        </table>
      </div>
      <ul className="psc-why">
        <li><b>Strongest</b> means: the largest rise in the eight months that ended a month ago, among the 500 most traded shares of NSE, and only shares above their 200-day average.</li>
        <li><b>Stop loss:</b> after target 1 it moves up to the buying price, after target 2 of a short-term call to target 1. It is never moved down.</li>
        <li><b>Paper trade:</b> {rs(STAKE)} a call, bought when the price comes into the buy range within 3 trading days. Costs of 0.25% for buying and 0.25% for selling are taken off, dividends are added. If stop loss and target are reached on the same day, the stop loss counts.</li>
        <li><b>2026:</b> these calls were not made at that time. They were worked out once, on 27 Dec 2026, with the prices each evening knew, and nothing was changed afterwards.</li>
        <li><b>Since {day(LIVE_FROM)}</b> the server makes the calls. A call that was made is never changed or removed. One year is too short to prove anything: the first fair judgement is on 31 Dec 2027.</li>
      </ul>
    </GlassPanel>
  );
}

// ---------------------------------------------------------------- the lock
function Gate({ onOpen }: { onOpen: () => void }) {
  const [text, setText] = useState(""), [state, setState] = useState<"" | "busy" | "wrong" | "failed">("");
  const send = async (e: FormEvent) => {
    e.preventDefault();
    setState("busy");
    try { if (await unlock(text)) onOpen(); else setState("wrong"); } catch { setState("failed"); }
  };
  return (
    <form className="psc-gate" onSubmit={send}>
      <Icon><rect x="5" y="11" width="14" height="9" rx="2" /><path d="M8 11V8a4 4 0 0 1 8 0v3" /></Icon>
      <h2>These calls are locked</h2>
      <p>Type the password once. This browser keeps it until you lock the page again.</p>
      <label htmlFor="psc-pw">Password</label>
      <input id="psc-pw" type="password" autoComplete="current-password" autoCapitalize="none" spellCheck={false} autoFocus value={text} onChange={(e) => { setText(e.target.value); setState(""); }} aria-invalid={state === "wrong"} aria-describedby="psc-pw-say" />
      <button type="submit" className="psc-btn" disabled={!text.trim() || state === "busy"}>{state === "busy" ? "Opening…" : "Open the calls"}</button>
      <p id="psc-pw-say" role="status" className="psc-down">{state === "wrong" ? "This password is not right." : state === "failed" ? "The calls could not be read. Try again." : ""}</p>
    </form>
  );
}

// ---------------------------------------------------------------- the page
export default function PremiumStockCallsPage() {
  const [u, setU] = useState<Address | null>(null);                        // null until the address has been read in the browser
  const [fixed, setFixed] = useState<Fixed | null>(null);
  const [live, setLive] = useState<Live | null | undefined>(undefined);     // undefined: not read yet
  const [map, setMap] = useState<Map<string, number>>(() => new Map());
  const [now, setNow] = useState(0);                                       // the clock of the browser; 0 while the page is made ahead of time
  const [error, setError] = useState<string | null>(null);
  const [shut, setShut] = useState(false);                                 // no password on this browser yet
  const [busy, setBusy] = useState(false);
  const here = useRef<Address>(START), scroll = useRef<number | null>(null), alive = useRef(true), next = useRef(LIVE_FROM), list = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const read = () => { here.current = readAddress(); setU(here.current); };
    read();
    window.addEventListener("popstate", read);
    return () => window.removeEventListener("popstate", read);
  }, []);

  const load = useCallback(async () => {
    try {
      const f = await loadFixed();
      if (alive.current) { setFixed(f); setShut(false); }
    } catch (e) {
      if (e instanceof Locked) { if (alive.current) { setShut(true); setFixed(null); setLive(undefined); setError(null); } return; }
      if (alive.current) setError(e instanceof Error ? e.message : String(e));
    }
    try {
      const l = await loadLive();
      if (l) next.current = l.next;
      if (alive.current) { setLive(l); setError(null); }
    } catch (e) { if (alive.current) { setLive((x) => x ?? null); setError(e instanceof Locked ? "The newest calls are locked with another password." : e instanceof Error ? e.message : String(e)); } }
  }, []);
  const prices = useCallback(async () => {
    if (!begun(next.current, Date.now())) return;                          // evenings, weekends: the closing prices are the newest there are
    try { const q = await loadQuotes(); if (alive.current && q.size) setMap(q); } catch { /* the last closing prices stay */ }
  }, []);
  useEffect(() => {
    alive.current = true;
    load().then(prices);
    setNow(Date.now());
    const a = setInterval(() => { if (!document.hidden) load(); }, 10 * 60_000), b = setInterval(() => { setNow(Date.now()); if (!document.hidden && marketOpen(Date.now())) prices(); }, 2 * 60_000);
    return () => { alive.current = false; clearInterval(a); clearInterval(b); };
  }, [load, prices]);
  const refresh = useCallback(async () => {
    setBusy(true);
    try { await refreshing(load); await prices(); setNow(Date.now()); } finally { setBusy(false); }
  }, [load, prices]);

  const go = useCallback((change: Partial<Address>, push = false) => {
    const next = { ...here.current, ...change };
    if (change.page == null && change.call == null) next.page = 1;
    here.current = next;
    setU(next);
    window.history[push ? "pushState" : "replaceState"](null, "", writeAddress(next));
  }, []);
  const link: Link = useCallback((id: string) => ({
    href: `?call=${id}`,
    onClick: (e: MouseEvent) => {
      if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return;
      e.preventDefault();
      if (!u?.call) scroll.current = window.scrollY;
      go({ call: id }, true);
      window.scrollTo({ top: 0 });
    },
  }), [go, u?.call]);
  const back = useCallback(() => { if (scroll.current != null) window.history.back(); else go({ call: "" }, true); }, [go]);
  const open = u?.call ?? "";
  useEffect(() => {                                                        // back from a call: to where the list was
    if (!open && scroll.current != null) { const y = scroll.current; scroll.current = null; requestAnimationFrame(() => window.scrollTo({ top: y })); }
  }, [open]);

  const quotes = useMemo<Quotes>(() => ({ map, fresh: now > 0 && map.size > 0 && begun(live?.next ?? LIVE_FROM, now) }), [map, now, live]);
  const calls = useMemo(() => (fixed ? merge(fixed, live ?? null) : []), [fixed, live]);
  const chosen = useMemo(() => {
    if (!u) return { rows: [] as Call[], sales: [] as PartSale[], n: { all: 0, long: 0, short: 0, swing: 0 } };
    const q = u.q.trim().toLowerCase(), closed = u.view === "closed";
    const fits = (c: Call, d: string) => ofKind(c, u.made) && (!q || c.sym.toLowerCase().includes(q) || c.name.toLowerCase().includes(q) || c.sec.toLowerCase().includes(q)) && (!u.from || d >= u.from) && (!u.to || d <= u.to);
    const n = { all: 0, long: 0, short: 0, swing: 0 };
    const count = (c: Call) => { n.all++; n[c.h]++; return u.h === "all" || c.h === u.h; };
    if (closed && u.sub === "sales") {
      const sales = partSales(calls).filter((s) => fits(s.c, s.day)).filter((s) => count(s.c));
      if (u.sort !== "new") sales.sort((a, b) => (u.sort === "best" ? b.gain - a.gain : a.gain - b.gain));
      return { rows: sales.map((s) => s.c), sales, n };
    }
    const state = (c: Call) => (u.view === "part" ? c.st === "part" : closed ? c.st === u.sub : (c.st === "wait" && u.act !== "hold") || (c.st === "open" && u.act !== "buy"));
    const when = (c: Call) => (closed ? c.end?.[0] ?? c.made : u.view === "part" ? c.ev[c.ev.length - 1]?.[0] ?? c.made : c.made);
    const rows = calls.filter((c) => state(c) && fits(c, closed ? when(c) : c.made)).filter(count), val = (c: Call) => resultOf(c, priceOf(c, quotes)?.price) ?? 0;
    rows.sort((a, b) => (u.sort === "best" ? val(b) - val(a) : u.sort === "worst" ? val(a) - val(b) : when(b).localeCompare(when(a)) || b.id.localeCompare(a.id)));
    return { rows, sales: [] as PartSale[], n };
  }, [calls, u, quotes]);

  const header = (
    <PageHeader onRefresh={refresh} refreshing={busy} crumb="Premium stock trade calls" title="Premium stock trade calls"
      subtitle="Calls for NSE shares with buy range, targets and stop loss: long term, short term and swing. Paper money, no real order is ever sent." />
  );
  if (shut) return <div className="psc">{header}<Gate onOpen={() => { load().then(prices); }} /><Styles /></div>;
  if (!u || !fixed) {
    return <div className="psc">{header}{error ? <ErrorBanner message={error} onRetry={() => { setError(null); load(); }} /> : <div className="psc-loading" aria-busy="true"><span /><span /><span /></div>}<Styles /></div>;
  }
  if (open) {
    const c = calls.find((x) => x.id === open);
    return (
      <div className="psc">
        {header}
        {c ? <CallView key={c.id} c={c} live={live ?? null} quotes={quotes} others={calls.filter((x) => x.sym === c.sym && x.id !== c.id).sort((a, b) => b.made.localeCompare(a.made))} onBack={back} link={link} />
          : live === undefined ? <div className="psc-loading" aria-busy="true"><span /><span /><span /></div>
            : <GlassPanel><p className="psc-empty">There is no call “{open}”. <button type="button" className="psc-btn" onClick={() => go({ call: "" }, true)}>All calls</button></p></GlassPanel>}
        <Styles />
      </div>
    );
  }
  const fresh = calls.filter((c) => c.st === "wait").sort((a, b) => b.made.localeCompare(a.made));
  const nOpen = calls.filter((c) => ofKind(c, u.made) && (c.st === "wait" || c.st === "open")).length, nPart = calls.filter((c) => ofKind(c, u.made) && c.st === "part").length, nDone = calls.filter((c) => ofKind(c, u.made) && c.st === "done").length;
  const sales = u.view === "closed" && u.sub === "sales", all = sales ? chosen.sales.length : chosen.rows.length, per = u.layout === "cards" ? 15 : 50, pages = Math.max(1, Math.ceil(all / per)), page = Math.min(u.page, pages), a = (page - 1) * per;
  const turn = (n: number) => { go({ page: n }); list.current?.scrollIntoView({ block: "start" }); };
  const filtered = !!(u.q || u.from || u.to || u.act !== "all" || u.made !== "all" || u.h !== "all");
  return (
    <div className="psc">
      {header}
      {error && <ErrorBanner message={`${error} The calls stand as of ${day(live?.day ?? fixed.to)}.`} onRetry={refresh} />}
      {live?.problem && <p className="psc-note">{live.problem}</p>}
      <p className="psc-notice"><b>PAPER MONEY</b><span>Not proven, and no promise of a profit.</span><span>Prices of {weekday(live?.day ?? fixed.to)}{quotes.fresh ? "; Nifty 500 shares: prices of today" : ""}</span>{live?.checked && <span>Looked for new prices: {day(live.checked)}, {live.checked.slice(11)}</span>}</p>

      <Hero calls={calls} fixed={fixed} live={live ?? null} quotes={quotes} kind={u.made} onKind={(made) => go({ made })} link={link} />
      <Latest calls={calls} link={link} />

      <section className="psc-new" aria-labelledby="psc-new-h">
        <div className="psc-h"><h2 id="psc-new-h">To buy now</h2><p>{fresh.length ? "New calls. The paper account buys them as soon as the price is in the buy range, for 3 trading days." : `No new call is waiting. The next ones come on ${weekday(live?.next ?? LIVE_FROM)}, after the close.`}</p></div>
        {fresh.length > 0 && <div className="psc-cards fit">{fresh.map((c) => <Card key={c.id} c={c} quotes={quotes} link={link} wide />)}</div>}
      </section>

      <section className="psc-all" aria-labelledby="psc-all-h" ref={list}>
        <div className="psc-h"><h2 id="psc-all-h">All calls</h2><p>{num(calls.length)} calls since {day(fixed.from)}</p></div>
        <div className="psc-filter">
          <div className="psc-filter-1">
            <Seg className="main" value={u.view} label="Which calls" on={(view) => go({ view, act: "all" })} list={[["open", <>Open <i>{nOpen}</i></>], ["part", <>Partial profit booked <i>{nPart}</i></>], ["closed", <>Closed <i>{nDone}</i></>], ["results", "Results"]]} />
            {u.view === "open" && <Seg value={u.act} label="Buy or hold" on={(act) => go({ act })} list={[["all", "Buy and hold"], ["buy", "Buy"], ["hold", "Hold"]]} />}
            {u.view === "closed" && <Seg value={u.sub} label="Which closed calls" on={(sub) => go({ sub })} list={[["done", "Finished"], ["sales", "Part sales"], ["void", "Not bought"]]} />}
            <Seg value={u.made} label="Made live or worked out afterwards" on={(made) => go({ made })} list={KINDS} />
          </div>
          {u.view !== "results" && (
            <div className="psc-filter-2">
              <label className="psc-search"><Icon><circle cx="11" cy="11" r="6.5" /><path d="M16 16l4.5 4.5" /></Icon><input type="search" value={u.q} onChange={(e) => go({ q: e.target.value })} placeholder="Share, company or sector" aria-label="Filter by share, company or sector" /></label>
              <label className="psc-date">{u.view === "closed" ? "Ended from" : "Made from"}<input type="date" value={u.from} max={u.to || undefined} onChange={(e) => go({ from: e.target.value })} /></label>
              <label className="psc-date">to<input type="date" value={u.to} min={u.from || undefined} onChange={(e) => go({ to: e.target.value })} /></label>
              <label className="psc-date">Sort<select value={u.sort} onChange={(e) => go({ sort: e.target.value as Address["sort"] })}><option value="new">newest first</option><option value="best">best result first</option><option value="worst">worst result first</option></select></label>
              {filtered && <button type="button" className="psc-btn" onClick={() => go({ q: "", from: "", to: "", act: "all", made: "all", h: "all" })}>Clear filters</button>}
              <span className="psc-count">{num(all)} {sales ? (all === 1 ? "sale" : "sales") : all === 1 ? "call" : "calls"}</span>
              <button type="button" className="psc-btn" onClick={() => download(sales ? [...new Set(chosen.rows)] : chosen.rows, quotes)} disabled={!all} title="The calls of this view as a file for Excel"><Icon><path d="M12 4v11M7 11l5 5 5-5M5 20h14" /></Icon>Excel file</button>
              <Seg className="icons" value={u.layout} label="Cards or list" on={(layout) => go({ layout })} list={[["cards", <Icon key="c"><rect x="4" y="4" width="6.5" height="6.5" rx="1" /><rect x="13.5" y="4" width="6.5" height="6.5" rx="1" /><rect x="4" y="13.5" width="6.5" height="6.5" rx="1" /><rect x="13.5" y="13.5" width="6.5" height="6.5" rx="1" /><title>Cards</title></Icon>], ["list", <Icon key="l"><path d="M4 6h16M4 12h16M4 18h16" /><title>List</title></Icon>]]} />
            </div>
          )}
        </div>
        {u.view === "results" ? <Results calls={calls} fixed={fixed} live={live ?? null} quotes={quotes} kind={u.made} /> : <>
          <div className="psc-tabs" role="group" aria-label="Kind of call">
            {(["all", ...H_KEYS] as const).map((h) => <button type="button" key={h} aria-pressed={u.h === h} onClick={() => go({ h })}>{h === "all" ? "All kinds" : HORIZONS[h].name}<i>{chosen.n[h]}</i></button>)}
          </div>
          {all === 0 ? <GlassPanel><p className="psc-empty">{filtered ? "No call fits these filters." : u.view === "part" ? "No open call has reached its first target yet." : "No call here yet."}{filtered && <> <button type="button" className="psc-btn" onClick={() => go({ q: "", from: "", to: "", act: "all", made: "all", h: "all" })}>Clear filters</button></>}</p></GlassPanel>
            : u.layout === "cards" ? <div className="psc-cards">{sales ? chosen.sales.slice(a, a + per).map((s) => <SaleCard key={`${s.c.id}${s.n}`} s={s} link={link} />) : chosen.rows.slice(a, a + per).map((c) => <Card key={c.id} c={c} quotes={quotes} link={link} />)}</div>
              : <GlassPanel><div className="psc-scroll"><List view={u.view} sub={u.sub} rows={chosen.rows.slice(a, a + per)} sales={chosen.sales.slice(a, a + per)} quotes={quotes} link={link} /></div></GlassPanel>}
          {pages > 1 && (
            <nav className="psc-pages" aria-label="Pages">
              <button type="button" className="psc-btn" disabled={page === 1} onClick={() => turn(page - 1)}>Previous</button>
              <span>Page {page} of {pages}, {num(a + 1)} to {num(Math.min(a + per, all))} of {num(all)}</span>
              <button type="button" className="psc-btn" disabled={page === pages} onClick={() => turn(page + 1)}>Next</button>
            </nav>
          )}
        </>}
      </section>

      <Rules />
      <p className="psc-foot psc-end"><button type="button" className="psc-btn" onClick={() => { lock(); setFixed(null); setLive(undefined); setShut(true); }}>Lock this page</button></p>
      <p className="psc-foot psc-end">Paper money. No order is sent anywhere, and nothing here is investment advice.</p>
      <Styles />
    </div>
  );
}
