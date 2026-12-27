"use client";

// Telegram signals (27 Dec 2026, the owner's ask: a new module below Premium stock trade calls with three tabs, Indian market, Gold and Crypto):
// the trading calls of public Telegram channels with entry, targets, stop loss and the channel's name. Data: lib/telegramSignals.ts.
// Each signal has its last price, its status and a paper trade of Rs 10 lakh (28 Dec 2026). Nothing here can place an order.

import { useCallback, useEffect, useMemo, useState } from "react";
import PageHeader from "../../components/PageHeader";
import GlassPanel from "../../components/GlassPanel";
import ErrorBanner from "../../components/ErrorBanner";
import { MARKETS, STATES, account, dateBack, invested, ltpOf, money, statusOf, day, entryOf, kindWord, loadSignals, minutesSince, postLink, stopOf, targetsOf, weekday, type Market, type Signal, type Signals } from "../../lib/telegramSignals";
import Styles from "./styles";

type Kind = "all" | "stock" | "option" | "watch";
const KINDS: [Kind, string][] = [["all", "All"], ["stock", "Shares"], ["option", "Options"], ["watch", "Watch only"]];
const spans = (m: Market): [number, string][] => (m === "in" ? [[1, "Today"], [7, "7 days"], [30, "30 days"]] : [[1, "Today"], [3, "3 days"], [7, "7 days"]]);
const full = (m: Market) => (m === "in" ? 30 : 7);
const sign = (v: number) => (v > 0 ? "up" : v < 0 ? "down" : "");

function Row({ s, name }: { s: Signal; name: string }) {
  const e = entryOf(s), t = targetsOf(s), sl = stopOf(s), w = kindWord(s), p = ltpOf(s), st = statusOf(s), pl = s.x?.pl != null ? money(s.x.pl) : null, title = s.kind === "stock" && s.s ? s.s : s.n;
  return (
    <tr className={s.watch ? "watch" : ""}>
      <td className="when" data-h="Time">{s.t.slice(11)}</td>
      <td className="what"><b>{title}</b>{title !== s.n && <small>{s.n}</small>}
        <span className="tags">{w && <i>{w}</i>}{s.hz && <i>{s.hz}</i>}{s.pic && <i title="Read from the picture of the post by the computer: check it in the post">from the picture</i>}</span>
        <span className="chan"><span className="clock">{s.t.slice(11)} </span><span>{name}</span> <a href={postLink(s)} target="_blank" rel="noopener noreferrer" aria-label={`Open the post of ${name} about ${title} in Telegram`}>Open post</a></span></td>
      <td className="side">{s.watch ? <span className="tgs-side none">Watch</span> : <span className={`tgs-side ${s.side}`}><span aria-hidden="true">{s.side === "buy" ? "▲" : "▼"}</span> {s.side === "buy" ? "Buy" : "Sell"}</span>}</td>
      <td className="num" data-h="Entry"><span className={s.e ? "strong" : "dim"}>{e.text}</span>{e.small && <small>{e.small}</small>}</td>
      <td className="num" data-h="Target">{t.length ? <span className="goals">{t.map((x, i) => <span key={i}>{x}</span>)}</span> : <span className="dim">Not given</span>}</td>
      <td className="num" data-h="Stop loss">{sl ? <span className={s.nosl && s.sl == null ? "dim" : "stop"}>{sl}</span> : <span className="dim">Not given</span>}</td>
      <td className="num" data-h="Last price">{p ? <><span className="strong">{p.text}</span>{p.small && <small>{p.small}</small>}</> : <span className="dim">Not found</span>}</td>
      <td className="stat" data-h="Status"><span className={`tgs-stat ${st.tone}`}>{st.text}</span>{st.lines.map((x) => <small key={x}>{x}</small>)}</td>
      <td className="num pl" data-h="Paper trade">{pl ? <><span className={`strong ${sign(s.x!.pl!)}`}>{pl.rs}</span><small>{pl.pct}{s.x!.s === "open" ? " so far" : ""}</small></> : <span className="dim">No trade</span>}</td>
    </tr>
  );
}

function Account({ list }: { list: Signal[] }) {
  const a = account(list), m = money(a.avg);
  const total = money(a.sum).rs;
  return (
    <dl className="tgs-acc" aria-label="Paper account of these signals">
      <div className="main"><dt>Paper profit or loss</dt><dd className={sign(a.sum)}>{a.entered ? total : "No trade yet"}</dd><dd className="sub">{a.entered ? `${m.pct} on ${invested(a.entered)}, ₹10 lakh in each signal` : "₹10 lakh in each signal"}</dd></div>
      <div><dt>Entered</dt><dd>{a.entered}</dd><dd className="sub">of {a.signals} signals</dd></div>
      <div><dt>Open now</dt><dd>{a.open}</dd><dd className="sub">not finished</dd></div>
      <div><dt>Closed in profit</dt><dd>{a.rate == null ? "None yet" : `${Math.round(a.rate)}%`}</dd><dd className="sub">{a.won} of {a.closed} closed</dd></div>
    </dl>
  );
}

export default function TelegramSignals() {
  const [data, setData] = useState<Signals | null | undefined>(undefined), [error, setError] = useState<string | null>(null), [busy, setBusy] = useState(false);
  const [tab, setTab] = useState<Market>("in"), [chan, setChan] = useState(""), [kind, setKind] = useState<Kind>("all"), [days, setDays] = useState(30), [state, setState] = useState(""), [q, setQ] = useState(""), [more, setMore] = useState(60);
  const load = useCallback(async () => {
    setBusy(true);
    try { setData(await loadSignals()); setError(null); } catch (e) { setError(e instanceof Error ? e.message : "The signals could not be read."); setData((d) => d ?? null); }
    setBusy(false);
  }, []);
  useEffect(() => {
    const t = new URLSearchParams(window.location.search).get("tab");
    if (t === "gold" || t === "crypto") { setTab(t); setDays(full(t)); }
    load();
    const n = window.setInterval(() => { if (!document.hidden) load(); }, 300_000);
    return () => window.clearInterval(n);
  }, [load]);
  useEffect(() => setMore(60), [tab, chan, kind, days, state, q]);
  const pick = (m: Market) => { setTab(m); setChan(""); setKind("all"); setState(""); setDays(full(m)); window.history.replaceState(null, "", m === "in" ? window.location.pathname : `?tab=${m}`); };

  const names = useMemo(() => new Map((data?.channels ?? []).map((c) => [c.u, c.n])), [data]);
  const mine = useMemo(() => (data?.calls ?? []).filter((s) => s.m === tab), [data, tab]);
  const rows = useMemo(() => {
    const from = dateBack(days - 1), w = q.trim().toLowerCase();
    return mine.filter((s) => s.t.slice(0, 10) >= from && (!chan || s.c === chan) && (!state || s.x?.s === state) && (kind === "all" || (kind === "watch" ? !!s.watch : !s.watch && (kind === "option" ? s.kind === "option" : s.kind !== "option")))
      && (!w || s.n.toLowerCase().includes(w) || (s.s ?? "").toLowerCase().includes(w)));
  }, [mine, chan, kind, days, state, q]);
  const groups = useMemo(() => {
    const g: [string, Signal[]][] = [];
    for (const s of rows.slice(0, more)) { const d = s.t.slice(0, 10); if (g.length && g[g.length - 1][0] === d) g[g.length - 1][1].push(s); else g.push([d, [s]]); }
    return g;
  }, [rows, more]);
  const here = useMemo(() => { const n = new Map<string, Signal[]>(); for (const s of mine) n.set(s.c, [...(n.get(s.c) ?? []), s]); return n; }, [mine]);
  const board = useMemo(() => (data?.channels ?? []).filter((c) => here.has(c.u) || (c.h ?? "in") === tab).map((c) => ({ c, a: account(here.get(c.u) ?? []) })).sort((x, y) => y.a.sum - x.a.sum || y.a.signals - x.a.signals), [data, here, tab]);
  const late = data ? minutesSince(data.at) > 30 : false, filtered = !!(chan || q || kind !== "all" || state || days !== full(tab)), today = dateBack(0), yesterday = dateBack(1);
  const clear = () => { setChan(""); setQ(""); setKind("all"); setState(""); setDays(full(tab)); };

  return (
    <div className="tgs">
      <PageHeader crumb="Telegram signals" title="Telegram signals" onRefresh={load} refreshing={busy}
        subtitle="Trading calls from Telegram channels, each followed with a paper trade of ₹10 lakh. They are the channels' calls, not advice." />
      {error && <ErrorBanner message={error} onRetry={load} />}
      <div className="tgs-tabs" role="tablist" aria-label="Market">
        {MARKETS.map(([m, t]) => <button type="button" role="tab" key={m} aria-selected={tab === m} onClick={() => pick(m)}>{t}{data && <i>{data.calls.filter((s) => s.m === m).length}</i>}</button>)}
      </div>
      {data === undefined ? <div className="tgs-loading" aria-busy="true"><span /><span /><span /></div>
        : data === null ? !error && <GlassPanel><p className="tgs-empty">The first signals are on their way. The server reads the channels every 5 minutes.</p></GlassPanel> : <>
          <p className={`tgs-state${late ? " late" : ""}`}>{late ? `The channels were last read on ${day(data.at)} at ${data.at.slice(11)}. Newer posts are missing.` : `Channels read at ${data.at.slice(11)}, every 5 minutes. Status of shares every 15 minutes in market hours. Times are Indian time.`}</p>
          <div className="tgs-filter">
            <input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder={tab === "in" ? "Find a share" : "Find a signal"} aria-label="Find a signal by name" />
            <select value={chan} onChange={(e) => setChan(e.target.value)} aria-label="Channel"><option value="">All channels</option>{data.channels.filter((c) => here.get(c.u)).map((c) => <option key={c.u} value={c.u}>{c.n} ({here.get(c.u)!.length})</option>)}</select>
            <select value={state} onChange={(e) => setState(e.target.value)} aria-label="Status">{STATES.map(([k, t]) => <option key={k} value={k}>{t}</option>)}</select>
            {tab === "in" && <div className="tgs-seg" role="group" aria-label="Kind of signal">{KINDS.map(([k, t]) => <button type="button" key={k} aria-pressed={kind === k} onClick={() => setKind(k)}>{t}</button>)}</div>}
            <div className="tgs-seg" role="group" aria-label="Period">{spans(tab).map(([n, t]) => <button type="button" key={n} aria-pressed={days === n} onClick={() => setDays(n)}>{t}</button>)}</div>
            <span className="tgs-count">{rows.length} {rows.length === 1 ? "signal" : "signals"}</span>
          </div>
          {rows.length > 0 && <Account list={rows} />}
          {rows.length === 0 ? (
            <GlassPanel><p className="tgs-empty">{mine.length ? "No signal fits these filters." : `No ${tab === "in" ? "Indian market" : tab} signal in the last ${tab === "in" ? data.days : data.daysH ?? 7} days.`}{mine.length > 0 && filtered && <button type="button" className="tgs-btn" onClick={clear}>Clear filters</button>}</p></GlassPanel>
          ) : groups.map(([d, list]) => (
            <section className="tgs-day" key={d}>
              <h2>{d === today ? "Today" : d === yesterday ? "Yesterday" : weekday(d)}{(d === today || d === yesterday) && <small>{weekday(d)}</small>}</h2>
              <div className="tgs-scroll">
                <table>
                  <colgroup><col className="c1" /><col className="c2" /><col className="c3" /><col className="c4" /><col className="c5" /><col className="c6" /><col className="c7" /><col className="c8" /><col className="c9" /></colgroup>
                  <thead><tr>{["Time", tab === "in" ? "Share or option" : "Market", "Call", "Entry", "Target", "Stop loss", "Last price (LTP)", "Status", "Paper trade, ₹10 lakh"].map((h) => <th key={h} scope="col">{h}<span data-sort-mark="" hidden /></th>)}</tr></thead>
                  <tbody>{list.map((s) => <Row key={s.k} s={s} name={names.get(s.c) ?? s.c} />)}</tbody>
                </table>
              </div>
            </section>
          ))}
          {rows.length > more && <button type="button" className="tgs-btn wide" onClick={() => setMore(more + 100)}>Show more ({rows.length - more} left)</button>}
          <section className="tgs-chans">
            <h2>Channels, by paper result<small>last {full(tab)} days</small></h2>
            <div className="tgs-scroll">
              <table className="ch">
                <thead><tr>{["Channel", "Signals", "Entered", "Open", "Closed in profit", "Paper profit or loss", "Last post"].map((h) => <th key={h} scope="col">{h}<span data-sort-mark="" hidden /></th>)}</tr></thead>
                <tbody>{board.map(({ c, a }) => (
                  <tr key={c.u}>
                    <td className="what"><a href={`https://t.me/${c.u}`} target="_blank" rel="noopener noreferrer">{c.n}</a>{c.err && <small>could not be read just now</small>}</td>
                    <td data-h="Signals">{a.signals}</td><td data-h="Entered">{a.entered}</td><td data-h="Open">{a.open}</td>
                    <td data-h="Closed in profit">{a.closed ? `${a.won} of ${a.closed}` : <span className="dim">None closed</span>}</td>
                    <td data-h="Paper profit or loss">{a.entered ? <><span className={`strong ${sign(a.sum)}`}>{money(a.sum).rs}</span><small>{money(a.avg).pct} on {invested(a.entered)}</small></> : <span className="dim">No trade</span>}</td>
                    <td data-h="Last post">{c.last ? `${day(c.last)}, ${c.last.slice(11)}` : <span className="dim">No post</span>}</td>
                  </tr>
                ))}</tbody>
              </table>
            </div>
            <div className="tgs-foot">
              <h3>How the paper trades work</h3>
              <ul>
                <li>Every signal gets its own ₹10 lakh, without leverage. The first price counted is the one after the post.</li>
                <li>The trade enters when the price reaches the given entry. “Buy now” or no entry price: it enters at the price of that moment.</li>
                <li>Equal parts are sold at each target. If target and stop loss fall in the same bar (1 minute for gold and crypto, 5 minutes for shares), the stop loss counts.</li>
                <li>An entry is waited for 8 days for shares, 2 days for gold and crypto, and the same day for intraday, BTST and option calls. Intraday closes at 15:20, BTST the next day, options at expiry, gold and crypto after 7 days, shares after 30 days.</li>
                <li>Costs are taken off: 0.25% for shares, 0.10% intraday, 1% options, 0.12% crypto, 0.06% gold.</li>
                <li>Options are followed only from 28 December 2026, with one price every 5 minutes. The gold price can differ from your broker’s by a dollar or two.</li>
                <li>The posts are read by fixed rules. Results, adverts and news are left out, and so are calls whose prices contradict each other. Several channels copy each other.</li>
              </ul>
            </div>
          </section>
        </>}
      <Styles />
    </div>
  );
}
