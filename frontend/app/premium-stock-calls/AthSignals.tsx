"use client";

// Second sub-tab: the paper swing signals of five all-time-high strategies. One signal alone: AthSignalView.tsx.

import { useMemo, useRef, type ReactNode } from "react";
import GlassPanel from "../../components/GlassPanel";
import { GOOD, PLANS, PLAN_KEYS, entry, strong, ways, type Ath, type Plan, type Signal } from "../../lib/athStocks";
import { STAKE, bought, cls, day, num, pc, priceOf, resultOf, rs, running, sp, srs, stats, weekday, type Call, type Quotes, type Stats } from "../../lib/stockCalls";
import { Icon, Mark, Move, NoSort, Seg, Track } from "./parts";
import { Levels, LineChart, PlanChip, Ratings, SignalChip } from "./athParts";
import { Layout, save } from "./AthStocks";
import type { Address, Go, Link } from "./AllTimeHigh";
import LongBody from "../../components/leaderboard/LongBody";

type Row = { s: Signal; c: Call };
const newest = (x: Row, y: Row) => y.s.made.localeCompare(x.s.made) || PLAN_KEYS.indexOf(x.s.k) - PLAN_KEYS.indexOf(y.s.k) || x.s.id.localeCompare(y.s.id);
const firm = (s: Signal) => strong(s.rate?.[1], s.rate?.[2]);
const VOID: Record<string, string> = { "not bought in time": "The price did not come into the buy range in time", "opened below the stop loss": "It opened below the stop loss", "fell to the stop loss before it was bought": "It fell to the stop loss before it was bought" };
export const notBought = (s: Signal) => VOID[s.end?.[2] ?? ""] ?? "Not bought";

// ---------------------------------------------------------------- the top
function Top({ a, rows, quotes }: { a: Ath; rows: Row[]; quotes: Quotes }) {
  const calls = rows.map((r) => r.c), s = stats(calls, quotes), wait = calls.filter((c) => c.st === "wait").length;
  return (
    <section className="psc-hero">
      <div className="psc-hero-l">
        <p className="psc-eyebrow">Swing signals, up to 3 months · paper money</p>
        <h2>Entry, stop loss and three targets for shares at their all-time high.</h2>
        <p className="psc-lead">Every evening after the close the server looks at every share of NSE with five fixed all-time-high strategies. Whatever fits becomes a signal, with all levels fixed from the start. A signal is never changed or taken away.</p>
        <p className="psc-when"><Icon><rect x="4" y="5" width="16" height="15" rx="2" /><path d="M4 10h16M8 3v4M16 3v4" /></Icon><span>Next signals: <b>{weekday(a.next)}</b>, from about 18:30</span></p>
      </div>
      <div className="psc-score">
        <div className="psc-score-head"><h3>Results so far</h3><span className="psc-fine">{num(rows.length)} {rows.length === 1 ? "signal" : "signals"} since {day(rows[0]?.s.made ?? a.day)}</span></div>
        {s.bought === 0 ? <>
          <p className="psc-none"><b>{num(wait)}</b> {wait === 1 ? "signal is" : "signals are"} made, none is bought yet. The paper account buys from <b>{weekday(a.next)}</b> on, {rs(STAKE)} in each.</p>
          <div className="psc-kpis three">
            <div><span>To buy now</span><b>{num(wait)}</b><small>{wait === 1 ? "signal" : "signals"}</small></div>
            <div><span>Strong companies</span><b>{num(rows.filter((r) => firm(r.s)).length)}</b><small>both ratings {GOOD} or more</small></div>
            {a.list.wide && <div><span>The market</span><b>{pc(a.list.wide[0] / a.list.wide[1])}</b><small>of the shares are above their 200-day average</small></div>}
          </div>
        </> : <>
          <p className="psc-total"><b className={s.sum >= 0 ? "up" : "down"}>{srs(s.sum * STAKE)}</b><span>{num(s.bought)} signals together, {rs(STAKE)} in each</span></p>
          <div className="psc-kpis">
            <div><span>In profit</span><b>{pc(s.won / s.bought)}</b><small>{num(s.won)} of {num(s.bought)} signals</small></div>
            <div><span>Average a signal</span><b className={s.avg >= 0 ? "up" : "down"}>{sp(s.avg, 2)}</b><small>{srs(s.avg * STAKE)}, after costs</small></div>
            <div><span>Average time</span><b>{s.done ? `${num(s.held)} days` : "—"}</b><small>{num(s.done)} finished signals</small></div>
            <div><span>Open now</span><b>{num(s.open)}</b><small>{s.open ? `${srs(s.openSum * STAKE)} together` : "none"}</small></div>
          </div>
          <p className="psc-fine">Open signals count at their price now, also when they are in loss.</p>
        </>}
      </div>
    </section>
  );
}

// ---------------------------------------------------------------- one signal as a card
function Card({ s, c, quotes, link }: Row & { quotes: Quotes; link: Link }) {
  const p = priceOf(c, quotes), r = resultOf(c, p?.price), done = s.st === "done", all = ways(s, entry(s));
  const box = done ? { name: "Result", big: sp(r), small: srs((r ?? 0) * STAKE), tone: (r ?? 0) > 0 ? "up" : "down" } : s.st === "void" ? { name: "Result", big: "—", small: "not bought", tone: "" }
    : s.buy ? { name: "So far", big: sp(r), small: srs((r ?? 0) * STAKE), tone: (r ?? 0) >= 0 ? "up" : "down" } : { name: "All 3 targets", big: sp(all[3].v), small: "after costs", tone: "up" };
  return (
    <a className={`psc-card ath-sig ${s.st}`} {...link({ sig: s.id })}>
      <div className="psc-chips"><SignalChip s={s} c={c} /><PlanChip s={s} /></div>
      <div className="psc-card-mid">
        <div className="psc-card-who">
          <h3>{s.sym}</h3>
          <p className="name" title={s.name}>{s.name}</p>
          <p className="price"><b>{rs(p?.price ?? s.c)}</b> {p ? <Move pct={p.pct} /> : <span className="psc-dim">price at the signal</span>}</p>
        </div>
        <div className={`psc-box ${box.tone}`}><small>{box.name}</small><b>{box.big}</b><span>{box.small}</span></div>
      </div>
      <Levels s={s} />
      <Track c={c} price={done ? s.end?.[1] ?? null : p?.price ?? null} />
      <Ratings stock={s.rate?.[0]} fund={s.rate?.[1]} mom={s.rate?.[2]} />
      <div className="psc-card-end"><span>{s.end ? `Ended ${day(s.end[0])}` : `Made ${day(s.made)}`}</span>{firm(s) && <span className="ath-firm-s" title={`Fundamental and momentum rating were both ${GOOD} or more on that evening`}><Icon tone="win" />Strong company</span>}</div>
    </a>
  );
}
function Table({ rows, view, quotes, link }: { rows: Row[]; view: Address["view"]; quotes: Quotes; link: Link }) {
  return (
    <table className="psc-t ath-t">
      <thead><tr><th>Share</th><th>Signal</th>{view !== "void" && <th className="r">Result</th>}<th className="r">Price</th><th className="r">Entry</th><th className="r">Stop loss</th><th className="r">Target 1</th><th className="r">Target 2</th><th className="r">Target 3</th><th className="r">Ratings</th></tr></thead>
      <LongBody rows={rows}>{({ s, c }) => {
        const p = priceOf(c, quotes), r = resultOf(c, p?.price), at = entry(s);
        return (
          <tr key={s.id}>
            <td className="psc-td-who" data-sort={s.sym}><a {...link({ sig: s.id })}><Mark sym={s.sym} /><span><b>{s.sym}</b><small title={s.name}>{s.name}</small></span></a></td>
            <td className="n" data-sort={s.made}><SignalChip s={s} c={c} /><small className="ath-why one">{PLANS[s.k].name}, {day(s.made).slice(0, -5)}</small>{s.st === "void" && <small className="ath-why">{notBought(s)}</small>}</td>
            {view !== "void" && <td className={`r ${cls(r)}`} data-sort={r ?? ""}>{r == null ? <span className="psc-dim">not bought yet</span> : <><b>{sp(r)}</b><small className={cls(r)}>{srs(r * STAKE)}</small></>}</td>}
            <td className="r" data-sort={p?.price ?? s.end?.[1] ?? s.c}>{rs(p?.price ?? s.end?.[1] ?? s.c)}<small>{p ? <Move pct={p.pct} /> : s.end ? day(s.end[0]) : ""}</small></td>
            <td className="r" data-sort={s.lo}>{rs(s.lo)}<small>to {rs(s.hi)}</small></td><td className="r" data-sort={s.sl}>{rs(s.sl)}<small className="psc-down">{sp(s.sl0 / at - 1)}</small></td>
            {s.t.map((t, i) => <td key={i} className="r" data-sort={t}>{rs(t)}{(s.hit ?? 0) > i ? <small className="psc-up">reached ✓</small> : <small className="psc-up">{sp(t / at - 1)}</small>}</td>)}
            <td className="r" title="Stock, fundamental, momentum rating" data-sort={s.rate?.[0] ?? ""}>{s.rate ? s.rate.map((x) => (x == null ? "—" : num(x, 1))).join(" · ") : "—"}</td>
          </tr>
        );
      }}</LongBody>
    </table>
  );
}
function download(rows: Row[], quotes: Quotes) {
  const head = ["Signal", "Strategy", "Share", "Company", "Sector", "Made on", "State", "Buy from (Rs)", "Buy to (Rs)", "Can be bought until", "Stop loss at the signal (Rs)", "Stop loss now (Rs)", "Target 1 (Rs)", "Target 2 (Rs)", "Target 3 (Rs)", "Stock rating (0-10)", "Fundamental rating (0-10)", "Momentum rating (0-10)", "Bought on", "Bought at (Rs)", "Shares still held (%)", "Price now (Rs)", "Ended on", "Last sale at (Rs)", "Result after costs (%)", `Result on Rs ${num(STAKE)} (Rs)`];
  save("all-time-high-signals.csv", [head, ...rows.map(({ s, c }) => {
    const p = priceOf(c, quotes), r = resultOf(c, p?.price);
    return [s.id, PLANS[s.k].name, s.sym, s.name, s.sec, s.made, s.st === "wait" ? "to buy" : s.st === "void" ? notBought(s) : s.st === "done" ? "finished" : "bought", s.lo, s.hi, s.st === "wait" ? s.until ?? "" : "", s.sl0, s.sl, ...s.t, ...(s.rate ?? ["", "", ""]).map((x) => x ?? ""), s.buy?.[0] ?? "", s.buy?.[2] ?? "", s.buy ? Math.round(100 * (s.left ?? 0)) : "", p?.price ?? "", s.end?.[0] ?? "", s.end?.[1] ?? "", r == null ? "" : (100 * r).toFixed(2), r == null ? "" : Math.round(r * STAKE)];
  })]);
}

// ---------------------------------------------------------------- results
function Results({ a, rows, quotes }: { a: Ath; rows: Row[]; quotes: Quotes }) {
  const of = (list: Row[]) => stats(list.map((r) => r.c), quotes), all = of(rows);
  if (!all.bought) return <GlassPanel title="Results"><p className="psc-empty">No signal is bought yet. The results appear here after the first purchase.</p></GlassPanel>;
  const line = ([name, x, sum]: [ReactNode, Stats, boolean?], i: number) => (
    <tr key={i} className={sum ? "sum" : ""}><td><b>{name}</b></td><td className="r">{num(x.bought)}</td><td className="r">{x.bought ? `${pc(x.won / x.bought)} (${num(x.won)})` : "—"}</td><td className={`r ${cls(x.avg)}`}>{x.bought ? sp(x.avg, 2) : "—"}</td><td className={`r ${cls(x.sum)}`}>{x.bought ? srs(x.sum * STAKE) : "—"}</td><td className="r psc-up">{x.best > 0 ? sp(x.best) : "—"}</td><td className="r psc-down">{x.worst < 0 ? sp(x.worst) : "—"}</td><td className="r">{x.held ? `${num(x.held)} days` : "—"}</td></tr>);
  const head = (first: string) => <thead><tr><th>{first}</th><th className="r">Bought</th><th className="r">In profit</th><th className="r">Average a signal</th><th className="r">Together</th><th className="r">Biggest profit</th><th className="r">Biggest loss</th><th className="r">Held</th></tr></thead>;
  const value = a.value.filter((v, i) => i === a.value.length - 1 || v[1] !== 0 || a.value[i + 1][1] !== 0).map(([d, v]) => ({ day: d, v }));
  const ends = [["All three targets reached", (c: Call) => c.end?.[2] === "T3"], ["A target reached, the rest at the raised stop loss", (c: Call) => c.end?.[2] === "stop" && (c.hit ?? 0) > 0], ["Stop loss before any target", (c: Call) => c.end?.[2] === "stop" && !(c.hit ?? 0)], ["63 trading days were over", (c: Call) => c.end?.[2] === "time"], ["No longer traded", (c: Call) => c.end?.[2] === "no trading"], ["Still open", (c: Call) => c.st !== "done"]] as [string, (c: Call) => boolean][];
  return (
    <>
      {value.length > 2 && <GlassPanel title="All signals together" note={`${rs(STAKE)} in each, after costs`}><div className="psc-pad"><LineChart p={value} name="Profit or loss of all signals together" write={(v) => (v === 0 ? "₹0" : srs(v))} money /></div></GlassPanel>}
      <GlassPanel title="Strategy by strategy" note="after costs, open signals included"><div className="psc-scroll"><table className="psc-t">{head("Strategy")}<tbody>{[...PLAN_KEYS.map((k) => [PLANS[k].name, of(rows.filter((r) => r.s.k === k))] as [ReactNode, Stats]), ["All signals", all, true] as [ReactNode, Stats, boolean]].map(line)}</tbody></table></div></GlassPanel>
      <GlassPanel title="Do the ratings help?" note="the rules do not use them"><div className="psc-scroll"><table className="psc-t">{head("Company on the evening of the signal")}<tbody>{([[`Strong: fundamental and momentum rating both ${GOOD} or more`, of(rows.filter((r) => firm(r.s)))], ["All others", of(rows.filter((r) => !firm(r.s)))]] as [ReactNode, Stats][]).map(line)}</tbody></table></div></GlassPanel>
      <GlassPanel title="How they ended"><div className="psc-scroll"><table className="psc-t">{head("End")}<tbody>{ends.map(([name, f]) => [name, of(rows.filter((r) => bought(r.c) && f(r.c)))] as [ReactNode, Stats]).filter((x) => x[1].bought).map(line)}</tbody></table></div></GlassPanel>
    </>
  );
}

// ---------------------------------------------------------------- the rules, in short
function Rules() {
  return (
    <GlassPanel title="How the signals are made" note="the same rules every evening, fixed on 27 Dec 2026">
      <div className="psc-scroll">
        <table className="psc-t psc-rules">
          <thead><tr><th>Strategy<NoSort /></th><th>What must happen<NoSort /></th><th>Entry<NoSort /></th></tr></thead>
          <tbody>{PLAN_KEYS.map((k) => <tr key={k}><th scope="row">{PLANS[k].name}</th><td>{PLANS[k].what}</td><td>{k === "above" ? "From just above the old high up to 2% higher" : "Closing price, 1% less to 1% more"}, for {PLANS[k].days} trading days</td></tr>)}</tbody>
        </table>
      </div>
      <ul className="psc-why">
        <li><b>Which shares:</b> on NSE for a year or longer, price at least ₹20, at least ₹2 crore traded a day, above the 200-day average, not too jumpy (usually up to 5% a day), and not up more than 10% that day.</li>
        <li><b>Stop loss:</b> three times what the share usually moves in a day, but at least 6% and at most 12%. After target 1 it moves up to the buying price, after target 2 to target 1. It is never moved down.</li>
        <li><b>Targets:</b> 1.5, 2.5 and 4 times as far away as the stop loss. A third of the shares is sold at each. After {63} trading days the rest is sold.</li>
        <li><b>Paper trade:</b> {rs(STAKE)} in every signal. Costs of 0.25% for buying and 0.25% for selling are taken off, dividends are added. If stop loss and target are reached on the same day, the stop loss counts.</li>
        <li><b>The ratings</b> are shown and kept with every signal, but the rules do not use them. &ldquo;Strong company&rdquo; means that the fundamental and the momentum rating were both {GOOD} or more that evening.</li>
        <li><b>Not tested, not proven.</b> The first signals were made from the closing prices of 24 Dec 2026. The first fair judgement is on 31 Dec 2027.</li>
      </ul>
    </GlassPanel>
  );
}

// ---------------------------------------------------------------- the sub-tab
export default function AthSignals({ a, u, quotes, go, link, wide }: { a: Ath; u: Address; quotes: Quotes; go: Go; link: Link; wide: boolean }) {
  const list = useRef<HTMLDivElement>(null), rows = useMemo<Row[]>(() => a.signals.map((s, i) => ({ s, c: a.calls[i] })), [a]);
  const fresh = rows.filter((r) => r.s.st === "wait").sort(newest);
  const q = u.find.trim().toLowerCase(), of = (v: Address["view"]) => rows.filter(({ s, c }) => (v === "open" ? running(c) : v === "results" ? true : s.st === v));
  const base = of(u.view).filter(({ s }) => (!u.firm || firm(s)) && (!q || s.sym.toLowerCase().includes(q) || s.name.toLowerCase().includes(q) || s.sec.toLowerCase().includes(q)));
  const shown = base.filter(({ s }) => u.plan === "all" || s.k === u.plan), val = ({ c }: Row) => resultOf(c, priceOf(c, quotes)?.price) ?? 0, date = ({ s }: Row) => (u.view === "done" || u.view === "void" ? s.end?.[0] ?? s.made : s.made);
  shown.sort((x, y) => (u.order === "best" ? val(y) - val(x) : u.order === "worst" ? val(x) - val(y) : date(y).localeCompare(date(x)) || newest(x, y)));
  const layout = u.layout || (wide ? "list" : "cards"), per = layout === "cards" ? 15 : 50, pages = Math.max(1, Math.ceil(shown.length / per)), page = Math.min(u.page, pages), from = (page - 1) * per, part = shown.slice(from, from + per);
  const turn = (n: number) => { go({ page: n }); list.current?.scrollIntoView({ block: "start" }); }, filtered = !!(u.firm || u.find || u.plan !== "all"), clear = () => go({ firm: "", find: "", plan: "all" });
  return (
    <>
      <Top a={a} rows={rows} quotes={quotes} />
      <section className="psc-new" aria-labelledby="ath-new-h">
        <div className="psc-h"><h2 id="ath-new-h">To buy now</h2><p>{fresh.length ? `${num(fresh.length)} ${fresh.length === 1 ? "signal" : "signals"}. The paper account buys as soon as the price is in the buy range.` : `No signal is waiting. The next ones come on ${weekday(a.next)}, after the close.`}</p></div>
        {fresh.length > 0 && <div className="psc-cards">{fresh.map((r) => <Card key={r.s.id} {...r} quotes={quotes} link={link} />)}</div>}
      </section>
      <section className="psc-all" aria-labelledby="ath-sig-h" ref={list}>
        <div className="psc-h"><h2 id="ath-sig-h">All signals</h2><p>{num(rows.length)} {rows.length === 1 ? "signal" : "signals"} since {day(rows[0]?.s.made ?? a.day)}</p></div>
        <div className="psc-filter">
          <div className="psc-filter-1">
            <Seg className="main ath-four" value={u.view} label="Which signals" on={(view) => go({ view })} list={[["open", <>Open <i>{num(of("open").length)}</i></>], ["done", <>Closed <i>{num(of("done").length)}</i></>], ["void", <>Not bought <i>{num(of("void").length)}</i></>], ["results", "Results"]]} />
            <button type="button" className="ath-flip" aria-pressed={!!u.firm} onClick={() => go({ firm: u.firm ? "" : "1" })}>{u.firm && <Icon tone="win" />}Strong companies</button>
          </div>
          {u.view !== "results" && (
            <div className="psc-filter-2">
              <label className="psc-search"><Icon><circle cx="11" cy="11" r="6.5" /><path d="M16 16l4.5 4.5" /></Icon><input type="search" value={u.find} onChange={(e) => go({ find: e.target.value })} placeholder="Share, company or sector" aria-label="Filter by share, company or sector" /></label>
              <label className="psc-date">Strategy<select value={u.plan} onChange={(e) => go({ plan: e.target.value as Plan | "all" })}><option value="all">all five</option>{PLAN_KEYS.map((k) => <option key={k} value={k}>{PLANS[k].name} ({num(base.filter((r) => r.s.k === k).length)})</option>)}</select></label>
              <label className="psc-date">Sort<select value={u.order} onChange={(e) => go({ order: e.target.value as Address["order"] })}><option value="new">newest first</option><option value="best">best result first</option><option value="worst">worst result first</option></select></label>
              {filtered && <button type="button" className="psc-btn" onClick={clear}>Clear filters</button>}
              <span className="psc-count">{num(shown.length)} {shown.length === 1 ? "signal" : "signals"}</span>
              <button type="button" className="psc-btn" disabled={!shown.length} onClick={() => download(shown, quotes)} title="The signals of this view as a file for Excel"><Icon><path d="M12 4v11M7 11l5 5 5-5M5 20h14" /></Icon>Excel file</button>
              <Layout value={layout} on={(v) => go({ layout: v })} />
            </div>
          )}
        </div>
        {u.view === "results" ? <Results a={a} rows={u.firm ? rows.filter((r) => firm(r.s)) : rows} quotes={quotes} /> : shown.length === 0
          ? <GlassPanel><p className="psc-empty">{filtered ? "No signal fits these filters. " : u.view === "done" ? "No signal has ended yet." : u.view === "void" ? "Every signal so far is waiting or was bought." : "No open signal."}{filtered && <button type="button" className="psc-btn" onClick={clear}>Clear filters</button>}</p></GlassPanel>
          : layout === "cards" ? <div className="psc-cards">{part.map((r) => <Card key={r.s.id} {...r} quotes={quotes} link={link} />)}</div>
            : <GlassPanel><div className="psc-scroll"><Table rows={part} view={u.view} quotes={quotes} link={link} /></div></GlassPanel>}
        {u.view !== "results" && pages > 1 && (
          <nav className="psc-pages" aria-label="Pages">
            <button type="button" className="psc-btn" disabled={page === 1} onClick={() => turn(page - 1)}>Previous</button>
            <span>Page {page} of {pages}, {num(from + 1)} to {num(Math.min(from + per, shown.length))} of {num(shown.length)}</span>
            <button type="button" className="psc-btn" disabled={page === pages} onClick={() => turn(page + 1)}>Next</button>
          </nav>
        )}
      </section>
      <Rules />
    </>
  );
}
