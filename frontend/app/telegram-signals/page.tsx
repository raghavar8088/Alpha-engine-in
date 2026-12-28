"use client";

// Telegram signals (27 Dec 2026, the owner's ask: a new module below Premium stock trade calls with three tabs, Indian market, Gold and Crypto):
// the trading calls of public Telegram channels with entry, targets, stop loss and the channel's name. Data: lib/telegramSignals.ts.
// Each signal has its last price, its status and a paper trade of Rs 10 lakh (28 Dec 2026). Nothing here can place an order.
// 29 Dec 2026, the owner's ask: 100 channels in each list, and the Indian market in two: shares, and option buying (NIFTY 50, BANK NIFTY, SENSEX, stocks).

import { useCallback, useEffect, useMemo, useState } from "react";
import PageHeader from "../../components/PageHeader";
import GlassPanel from "../../components/GlassPanel";
import ErrorBanner from "../../components/ErrorBanner";
import { MARKETS, STATES, account, clock, dateBack, expiryOf, invested, ltpOf, money, statusOf, day, entryOf, kindWord, loadHead, loadSignals, minutesSince, postLink, stopOf, targetsOf, underOf, weekday, type Board, type Head, type Market, type Signal, type Signals } from "../../lib/telegramSignals";
import ChannelBoard from "./ChannelBoard";
import Foot from "./Foot";
import Styles from "./styles";

const KINDS: Partial<Record<Board, [string, string, (s: Signal) => boolean][]>> = {
  in: [["stock", "Shares", (s) => s.kind === "stock" && !s.watch], ["index", "Index and option selling", (s) => s.kind !== "stock"], ["watch", "Watch only", (s) => !!s.watch]],
  opt: [["n", "NIFTY 50", (s) => underOf(s) === "NIFTY"], ["b", "BANK NIFTY", (s) => underOf(s) === "BANKNIFTY"], ["x", "SENSEX", (s) => underOf(s) === "SENSEX"], ["s", "Stocks", (s) => underOf(s) === "stock"]],
};
const SPANS: [number, string][] = [[1, "Today"], [7, "7 days"], [30, "30 days"]];
const FULL = 30;
const NAME: Record<Board, [string, string, string]> = { in: ["share", "Share", "Find a share"], opt: ["option", "Option", "Find an option"], gold: ["gold", "Market", "Find a signal"], crypto: ["crypto", "Coin", "Find a coin"] };
const LINK: Record<Board, string> = { in: "", opt: "?tab=options", gold: "?tab=gold", crypto: "?tab=crypto" };
const sign = (v: number) => (v > 0 ? "up" : v < 0 ? "down" : "");

function Row({ s, name }: { s: Signal; name: string }) {
  const e = entryOf(s), t = targetsOf(s), sl = stopOf(s), w = kindWord(s), p = ltpOf(s), st = statusOf(s), ex = expiryOf(s), pl = s.x?.pl != null ? money(s.x.pl) : null, title = s.kind === "stock" && s.s ? s.s : s.n;
  return (
    <tr className={s.watch ? "watch" : ""}>
      <td className="when" data-h="Time">{clock(s.t)}</td>
      <td className="what"><b>{title}</b>{title !== s.n && <small>{s.n}</small>}{ex && <small>{ex}</small>}
        <span className="tags">{w && <i>{w}</i>}{s.hz && <i>{s.hz}</i>}{s.pic && <i title="Read from the picture of the post by the computer: check it in the post">from the picture</i>}</span>
        <span className="chan"><span className="clock">{clock(s.t)} </span><span>{name}</span> <a href={postLink(s)} target="_blank" rel="noopener noreferrer" aria-label={`Open the post of ${name} about ${title} in Telegram`}>Open post</a></span></td>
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
  const total = money(a.sum).rs, n = (v: number) => v.toLocaleString("en-IN");
  return (
    <dl className="tgs-acc" aria-label="Paper account of these signals">
      <div className="main"><dt>Paper profit or loss</dt><dd className={sign(a.sum)}>{a.entered ? total : "No trade yet"}</dd><dd className="sub">{a.entered ? `${m.pct} on ${invested(a.entered)}, ₹10 lakh in each signal` : "₹10 lakh in each signal"}</dd></div>
      <div><dt>Entered</dt><dd>{n(a.entered)}</dd><dd className="sub">of {n(a.signals)} signals</dd></div>
      <div><dt>Open now</dt><dd>{n(a.open)}</dd><dd className="sub">not finished</dd></div>
      <div><dt>Closed in profit</dt><dd>{a.rate == null ? "None yet" : `${Math.round(a.rate)}%`}</dd><dd className="sub">{n(a.won)} of {n(a.closed)} closed</dd></div>
    </dl>
  );
}

export default function TelegramSignals() {
  const [head, setHead] = useState<Head | null>(null), [all, setAll] = useState<Partial<Record<Board, Signals>>>({}), [error, setError] = useState<string | null>(null), [busy, setBusy] = useState(false);
  const [board, setBoard] = useState<Board | null>(null), [chan, setChan] = useState(""), [kind, setKind] = useState(""), [days, setDays] = useState(FULL), [state, setState] = useState(""), [q, setQ] = useState(""), [more, setMore] = useState(60);
  const load = useCallback(async (b: Board | null) => {
    if (!b) return;
    setBusy(true);
    try { const [h, d] = await Promise.all([loadHead(), loadSignals(b)]); setHead(h); setAll((a) => ({ ...a, [b]: d })); setError(null); } catch (e) { setError(e instanceof Error ? e.message : "The signals could not be read."); }
    setBusy(false);
  }, []);
  useEffect(() => {
    const t = new URLSearchParams(window.location.search).get("tab");
    setBoard(t === "gold" || t === "crypto" ? t : t === "options" ? "opt" : "in");
  }, []);
  useEffect(() => {
    load(board);
    const n = window.setInterval(() => { if (!document.hidden) load(board); }, 300_000);
    return () => window.clearInterval(n);
  }, [load, board]);
  useEffect(() => setMore(60), [board, chan, kind, days, state, q]);
  const pick = (b: Board) => { if (b === board) return; setBoard(b); setChan(""); setKind(""); setState(""); setQ(""); setDays(FULL); window.history.replaceState(null, "", LINK[b] || window.location.pathname); };

  const at = board ?? "in", tab: Market = at === "opt" ? "in" : at, data = all[at], kinds = KINDS[at], word = NAME[at];
  const names = useMemo(() => new Map((data?.channels ?? []).map((c) => [c.u, c.n])), [data]);
  const mine = useMemo(() => data?.calls ?? [], [data]);
  const rows = useMemo(() => {
    const from = days === FULL ? "" : dateBack(days - 1), w = q.trim().toLowerCase(), k = KINDS[at]?.find((x) => x[0] === kind)?.[2];
    return mine.filter((s) => s.t.slice(0, 10) >= from && (!chan || s.c === chan) && (!state || s.x?.s === state) && (!k || k(s)) && (!w || s.n.toLowerCase().includes(w) || (s.s ?? "").toLowerCase().includes(w)));
  }, [mine, at, chan, kind, days, state, q]);
  const groups = useMemo(() => {
    const g: [string, Signal[]][] = [];
    for (const s of rows.slice(0, more)) { const d = s.t.slice(0, 10); if (g.length && g[g.length - 1][0] === d) g[g.length - 1][1].push(s); else g.push([d, [s]]); }
    return g;
  }, [rows, more]);
  const here = useMemo(() => { const n = new Map<string, Signal[]>(); for (const s of mine) { const l = n.get(s.c); if (l) l.push(s); else n.set(s.c, [s]); } return n; }, [mine]);
  const table = useMemo(() => (data?.channels ?? []).map((c) => ({ c, list: here.get(c.u) ?? [] })), [data, here]);
  const byName = useMemo(() => (data?.channels ?? []).filter((c) => here.has(c.u)).sort((a, b) => a.n.localeCompare(b.n, "en", { sensitivity: "base" })), [data, here]);
  const late = data ? minutesSince(data.at) > 30 : false, filtered = !!(chan || q || kind || state || days !== FULL), today = dateBack(0), yesterday = dateBack(1);
  const clear = () => { setChan(""); setQ(""); setKind(""); setState(""); setDays(FULL); };
  const many = (b: Board) => head && <i>{head.n[b].toLocaleString("en-IN")}</i>;

  return (
    <div className="tgs">
      <PageHeader crumb="Telegram signals" title="Telegram signals" onRefresh={() => load(board)} refreshing={busy}
        subtitle="Trading calls from Telegram channels, each followed with a paper trade of ₹10 lakh. They are the channels' calls, not advice." />
      {error && <ErrorBanner message={error} onRetry={() => load(board)} />}
      <div className="tgs-tabs" role="tablist" aria-label="Market">
        {MARKETS.map(([m, t]) => <button type="button" role="tab" key={m} aria-selected={tab === m} onClick={() => tab !== m && pick(m)}>{t}{head && <i>{(m === "in" ? head.n.in + head.n.opt : head.n[m]).toLocaleString("en-IN")}</i>}</button>)}
      </div>
      {tab === "in" && <div className="tgs-sub" role="tablist" aria-label="Kind of call">
        <button type="button" role="tab" aria-selected={at === "in"} onClick={() => pick("in")}>Shares{many("in")}</button>
        <button type="button" role="tab" aria-selected={at === "opt"} onClick={() => pick("opt")}>Option buying{many("opt")}</button>
      </div>}
      {!data ? !error && <div className="tgs-loading" aria-busy="true"><span /><span /><span /></div> : <>
          <p className={`tgs-state${late ? " late" : ""}`}>{late ? `The channels were last read on ${day(data.at)} at ${clock(data.at)}. Newer posts are missing.` : `${data.channels.length} channels, read at ${clock(data.at)} and every 5 minutes. ${at === "in" ? "Status of shares every 15 minutes in market hours. " : ""}Times are Indian time.`}</p>
          <div className="tgs-filter">
            <input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder={word[2]} aria-label="Find a signal by name" />
            <select value={chan} onChange={(e) => setChan(e.target.value)} aria-label="Channel"><option value="">All channels</option>{byName.map((c) => <option key={c.u} value={c.u}>{c.n} ({here.get(c.u)!.length})</option>)}</select>
            <select value={state} onChange={(e) => setState(e.target.value)} aria-label="Status">{STATES.map(([k, t]) => <option key={k} value={k}>{t}</option>)}</select>
            {kinds && <div className="tgs-seg" role="group" aria-label={at === "opt" ? "What the option is on" : "Kind of signal"}>{[["", "All"], ...kinds].map(([k, t]) => <button type="button" key={k as string} aria-pressed={kind === k} onClick={() => setKind(k as string)}>{t as string}</button>)}</div>}
            <div className="tgs-seg" role="group" aria-label="Period">{SPANS.map(([n, t]) => <button type="button" key={n} aria-pressed={days === n} onClick={() => setDays(n)}>{t}</button>)}</div>
            <span className="tgs-count">{rows.length.toLocaleString("en-IN")} {rows.length === 1 ? "signal" : "signals"}</span>
          </div>
          {rows.length > 0 && <Account list={rows} />}
          {rows.length === 0 ? (
            <GlassPanel><p className="tgs-empty">{mine.length ? "No signal fits these filters." : `No ${word[0]} signal in the last ${data.days} days.`}{mine.length > 0 && filtered && <button type="button" className="tgs-btn" onClick={clear}>Clear filters</button>}</p></GlassPanel>
          ) : groups.map(([d, list]) => (
            <section className="tgs-day" key={d}>
              <h2>{d === today ? "Today" : d === yesterday ? "Yesterday" : weekday(d)}{(d === today || d === yesterday) && <small>{weekday(d)}</small>}</h2>
              <div className="tgs-scroll">
                <table>
                  <colgroup><col className="c1" /><col className="c2" /><col className="c3" /><col className="c4" /><col className="c5" /><col className="c6" /><col className="c7" /><col className="c8" /><col className="c9" /></colgroup>
                  <thead><tr>{["Time", word[1], "Call", "Entry", "Target", "Stop loss", "Last price (LTP)", "Status", "Paper trade"].map((h) => <th key={h} scope="col">{h}<span data-sort-mark="" hidden /></th>)}</tr></thead>
                  <tbody>{list.map((s) => <Row key={s.k} s={s} name={names.get(s.c) ?? s.c} />)}</tbody>
                </table>
              </div>
            </section>
          ))}
          {rows.length > more && <button type="button" className="tgs-btn wide" onClick={() => setMore(more + 100)}>Show more ({rows.length - more} left)</button>}
          <section className="tgs-chans">
            <h2>Channels, ranked<small>their signals of the last {FULL} days, ₹10 lakh in each</small></h2>
            <ChannelBoard key={at} board={at} rows={table} days={FULL} at={data.at} />
            <Foot board={at} />
          </section>
        </>}
      <Styles />
    </div>
  );
}
