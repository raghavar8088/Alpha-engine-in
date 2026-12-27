"use client";

// Telegram signals (27 Dec 2026, the owner's ask: a new module below Premium stock trade calls with three tabs, Indian market, Gold and Crypto):
// the trading calls of public Telegram channels with entry, targets, stop loss and the channel's name. Data: lib/telegramSignals.ts.
// It only shows what the channels write. Nothing here can place an order.

import { useCallback, useEffect, useMemo, useState } from "react";
import PageHeader from "../../components/PageHeader";
import GlassPanel from "../../components/GlassPanel";
import ErrorBanner from "../../components/ErrorBanner";
import { MARKETS, dateBack, day, entryOf, kindWord, loadSignals, minutesSince, postLink, stopOf, targetsOf, weekday, type Market, type Signal, type Signals } from "../../lib/telegramSignals";
import Styles from "./styles";

type Kind = "all" | "stock" | "option" | "watch";
const KINDS: [Kind, string][] = [["all", "All"], ["stock", "Shares"], ["option", "Options"], ["watch", "Watch only"]];
const SPANS: [number, string][] = [[1, "Today"], [7, "7 days"], [30, "30 days"]];

function Row({ s, name }: { s: Signal; name: string }) {
  const e = entryOf(s), t = targetsOf(s), sl = stopOf(s), w = kindWord(s), title = s.kind === "stock" && s.s ? s.s : s.n;
  return (
    <tr className={s.watch ? "watch" : ""}>
      <td className="when" data-h="Time">{s.t.slice(11)}</td>
      <td className="what"><b>{title}</b>{title !== s.n && <small>{s.n}</small>}
        <span className="tags">{w && <i>{w}</i>}{s.hz && <i>{s.hz}</i>}{s.pic && <i title="Read from the picture of the post by the computer: check it in the post">from the picture</i>}</span></td>
      <td className="side">{s.watch ? <span className="tgs-side none">Watch</span> : <span className={`tgs-side ${s.side}`}><span aria-hidden="true">{s.side === "buy" ? "▲" : "▼"}</span> {s.side === "buy" ? "Buy" : "Sell"}</span>}</td>
      <td className="num" data-h="Entry"><span className={s.e ? "strong" : "dim"}>{e.text}</span>{e.small && <small>{e.small}</small>}</td>
      <td className="num" data-h="Target">{t.length ? <span className="goals">{t.map((x, i) => <span key={i}>{x}</span>)}</span> : <span className="dim">Not given</span>}</td>
      <td className="num" data-h="Stop loss">{sl ? <span className={s.nosl && s.sl == null ? "dim" : "stop"}>{sl}</span> : <span className="dim">Not given</span>}</td>
      <td className="chan" data-h="Channel"><span>{name}</span><a href={postLink(s)} target="_blank" rel="noopener noreferrer" aria-label={`Open the post of ${name} about ${title} in Telegram`}>Open post</a></td>
    </tr>
  );
}

export default function TelegramSignals() {
  const [data, setData] = useState<Signals | null | undefined>(undefined), [error, setError] = useState<string | null>(null), [busy, setBusy] = useState(false);
  const [tab, setTab] = useState<Market>("in"), [chan, setChan] = useState(""), [kind, setKind] = useState<Kind>("all"), [days, setDays] = useState(30), [q, setQ] = useState(""), [more, setMore] = useState(60);
  const load = useCallback(async () => {
    setBusy(true);
    try { setData(await loadSignals()); setError(null); } catch (e) { setError(e instanceof Error ? e.message : "The signals could not be read."); setData((d) => d ?? null); }
    setBusy(false);
  }, []);
  useEffect(() => {
    const t = new URLSearchParams(window.location.search).get("tab");
    if (t === "gold" || t === "crypto") setTab(t);
    load();
    const n = window.setInterval(() => { if (!document.hidden) load(); }, 300_000);
    return () => window.clearInterval(n);
  }, [load]);
  useEffect(() => setMore(60), [tab, chan, kind, days, q]);
  const pick = (m: Market) => { setTab(m); setChan(""); setKind("all"); window.history.replaceState(null, "", m === "in" ? window.location.pathname : `?tab=${m}`); };

  const names = useMemo(() => new Map((data?.channels ?? []).map((c) => [c.u, c.n])), [data]);
  const mine = useMemo(() => (data?.calls ?? []).filter((s) => s.m === tab), [data, tab]);
  const rows = useMemo(() => {
    const from = dateBack(days - 1), w = q.trim().toLowerCase();
    return mine.filter((s) => s.t.slice(0, 10) >= from && (!chan || s.c === chan) && (kind === "all" || (kind === "watch" ? !!s.watch : !s.watch && (kind === "option" ? s.kind === "option" : s.kind !== "option")))
      && (!w || s.n.toLowerCase().includes(w) || (s.s ?? "").toLowerCase().includes(w)));
  }, [mine, chan, kind, days, q]);
  const groups = useMemo(() => {
    const g: [string, Signal[]][] = [];
    for (const s of rows.slice(0, more)) { const d = s.t.slice(0, 10); if (g.length && g[g.length - 1][0] === d) g[g.length - 1][1].push(s); else g.push([d, [s]]); }
    return g;
  }, [rows, more]);
  const here = useMemo(() => { const n = new Map<string, number>(); for (const s of mine) n.set(s.c, (n.get(s.c) ?? 0) + 1); return n; }, [mine]);
  const late = data ? minutesSince(data.at) > 30 : false, filtered = !!(chan || q || kind !== "all" || days !== 30), today = dateBack(0), yesterday = dateBack(1);
  const clear = () => { setChan(""); setQ(""); setKind("all"); setDays(30); };

  return (
    <div className="tgs">
      <PageHeader crumb="Telegram signals" title="Telegram signals" onRefresh={load} refreshing={busy}
        subtitle="Trading calls from Telegram channels: entry, target, stop loss and the channel that gave them. They are the channels' calls, not checked and not advice." />
      {error && <ErrorBanner message={error} onRetry={load} />}
      <div className="tgs-tabs" role="tablist" aria-label="Market">
        {MARKETS.map(([m, t]) => <button type="button" role="tab" key={m} aria-selected={tab === m} onClick={() => pick(m)}>{t}{data && <i>{data.calls.filter((s) => s.m === m).length}</i>}</button>)}
      </div>
      {data === undefined ? <div className="tgs-loading" aria-busy="true"><span /><span /><span /></div>
        : data === null ? !error && <GlassPanel><p className="tgs-empty">The first signals are on their way. The server reads the channels every 5 minutes.</p></GlassPanel> : <>
          <p className={`tgs-state${late ? " late" : ""}`}>{late ? `The channels were last read on ${day(data.at)} at ${data.at.slice(11)}. Newer posts are missing.` : `Channels read at ${data.at.slice(11)}, every 5 minutes. Times are Indian time.`}</p>
          <div className="tgs-filter">
            <input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder={tab === "in" ? "Find a share" : "Find a signal"} aria-label="Find a signal by name" />
            <select value={chan} onChange={(e) => setChan(e.target.value)} aria-label="Channel"><option value="">All channels</option>{data.channels.filter((c) => here.get(c.u)).map((c) => <option key={c.u} value={c.u}>{c.n} ({here.get(c.u)})</option>)}</select>
            {tab === "in" && <div className="tgs-seg" role="group" aria-label="Kind of signal">{KINDS.map(([k, t]) => <button type="button" key={k} aria-pressed={kind === k} onClick={() => setKind(k)}>{t}</button>)}</div>}
            <div className="tgs-seg" role="group" aria-label="Period">{SPANS.map(([n, t]) => <button type="button" key={n} aria-pressed={days === n} onClick={() => setDays(n)}>{t}</button>)}</div>
            <span className="tgs-count">{rows.length} {rows.length === 1 ? "signal" : "signals"}</span>
          </div>
          {rows.length === 0 ? (
            <GlassPanel><p className="tgs-empty">{mine.length ? "No signal fits these filters." : `No ${tab === "in" ? "Indian market" : tab} signal in the last ${data.days} days.`}{mine.length > 0 && filtered && <button type="button" className="tgs-btn" onClick={clear}>Clear filters</button>}</p></GlassPanel>
          ) : groups.map(([d, list]) => (
            <section className="tgs-day" key={d}>
              <h2>{d === today ? "Today" : d === yesterday ? "Yesterday" : weekday(d)}{(d === today || d === yesterday) && <small>{weekday(d)}</small>}</h2>
              <div className="tgs-scroll">
                <table>
                  <colgroup><col className="c1" /><col className="c2" /><col className="c3" /><col className="c4" /><col className="c5" /><col className="c6" /><col className="c7" /></colgroup>
                  <thead><tr>{["Time", tab === "in" ? "Share or option" : "Market", "Call", "Entry", "Target", "Stop loss", "Channel"].map((h) => <th key={h} scope="col">{h}<span data-sort-mark="" hidden /></th>)}</tr></thead>
                  <tbody>{list.map((s) => <Row key={s.k} s={s} name={names.get(s.c) ?? s.c} />)}</tbody>
                </table>
              </div>
            </section>
          ))}
          {rows.length > more && <button type="button" className="tgs-btn wide" onClick={() => setMore(more + 100)}>Show more ({rows.length - more} left)</button>}
          <section className="tgs-chans">
            <h2>Channels</h2>
            <ul>{data.channels.map((c) => (
              <li key={c.u}><a href={`https://t.me/${c.u}`} target="_blank" rel="noopener noreferrer">{c.n}</a>
                <span>{c.err ? "could not be read just now" : `${c.calls} ${c.calls === 1 ? "signal" : "signals"} in ${c.posts} posts`}</span>
                <span className="dim">{c.last ? `last post ${day(c.last)}, ${c.last.slice(11)}` : "no post"}</span></li>
            ))}</ul>
            <p className="tgs-foot">The posts are read by fixed rules. A price that a post does not give is shown as “Not given”. Results, adverts and news are left out, and so are calls whose prices contradict each other.</p>
          </section>
        </>}
      <Styles />
    </div>
  );
}
