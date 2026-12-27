"use client";

// One share at its all-time high: price and high, the three ratings with their six parts, the year as a line, what the company earned, and its signals.

import { useEffect, useState } from "react";
import GlassPanel from "../../components/GlassPanel";
import { GRADE_COLOR } from "../../lib/api";
import { PARTS, PLANS, below, grade, loadFacts, nextResults, when, type Ath, type Facts, type Share } from "../../lib/athStocks";
import { cls, day, daysBetween, num, priceOf, resultOf, rs, sp, weekday } from "../../lib/stockCalls";
import { tvSymbol } from "../fundamentals/tradingview";
import { Icon, Mark, Move } from "./parts";
import { Back, Columns, Ratings, SignalChip, YearChart } from "./athParts";
import { Notes, Stand, crore, dayMove, pct } from "./AthStocks";
import type { Link } from "./AllTimeHigh";

export const TradingView = ({ sym }: { sym: string }) => (
  <a className="psc-btn ath-out" href={`https://www.tradingview.com/chart/?symbol=${encodeURIComponent(tvSymbol(sym))}`} target="_blank" rel="noopener noreferrer">Chart on TradingView<Icon><path d="M9 5h10v10M19 5L7 17" /></Icon></a>
);
export function useFacts(sym: string): Facts | null | undefined {
  const [f, setF] = useState<Facts | null | undefined>(undefined);
  useEffect(() => {
    let on = true;
    loadFacts(sym).then((x) => { if (on) setF(x?.row ? x : null); }).catch(() => { if (on) setF(null); });
    return () => { on = false; };
  }, [sym]);
  return f;
}

/** The six parts of the stock rating, and what is good, weak and risky about the company. */
export function RatingParts({ parts, facts }: { parts: (number | null)[] | null; facts: Facts | null | undefined }) {
  const e = facts?.row.explain, lists: [string, string, string[] | undefined][] = [["good", "Strong", e?.strengths], ["weak", "Weak", e?.weaknesses], ["risk", "Risks", e?.risks]];
  return (
    <>
      {parts && (
        <div className="ath-parts">
          {PARTS.map(([k, name], i) => { const v = parts[i], g = grade(v); return (
            <div key={k} title={v == null ? `${name}: no rating` : `${name}: ${num(v, 1)} of 10, ${g.name}`}><span>{name}</span><span className="ath-meter" aria-hidden="true">{v != null && <span style={{ width: `${10 * v}%`, background: GRADE_COLOR[g.key] }} />}</span><b>{v == null ? "—" : num(v, 1)}</b></div>); })}
        </div>
      )}
      {lists.some((l) => l[2]?.length) && <div className="ath-say">{lists.map(([c, name, x]) => x?.length ? <div key={c} className={c}><h3>{name}</h3><ul>{x.map((t) => <li key={t}>{t.charAt(0).toUpperCase() + t.slice(1)}</li>)}</ul></div> : null)}</div>}
    </>
  );
}

/** Sales and net profit of the last quarters, in Rs crore. */
export function Business({ facts, next, today }: { facts: Facts | null | undefined; next: string | null; today: string }) {
  if (facts === undefined) return <GlassPanel title="Sales and profit"><p className="psc-empty">Loading…</p></GlassPanel>;
  const q = facts?.statements?.quarters, when_ = facts?.statements?.quarters_periods ?? [], sales = q?.Sales ?? q?.Revenue, profit = q?.["Net Profit"], r = facts?.row, n = nextResults(next);
  const rows = (v: (number | null)[]) => when_.map((d, i) => ({ key: `${d}${i}`, head: `Quarter to ${d}`, axis: (when_.length - 1 - i) % 4 === 0 ? d.replace(" 20", " ’") : undefined, v: v[i] ?? null }));
  const money = (v: number) => `${v < 0 ? "−" : ""}₹${num(Math.abs(v))}`;
  const facts_: [string, string, string?][] = [
    ["Sales against last year", r?.rev_yoy == null ? "—" : sp(r.rev_yoy / 100), r?.qlabel ? `${r.qlabel} against ${r.qyoy_label ?? "the year before"}` : ""], ["Net profit against last year", r?.np_yoy == null ? "—" : sp(r.np_yoy / 100), r?.qlabel ? `${r.qlabel} against ${r.qyoy_label ?? "the year before"}` : ""],
    ["Price against earnings (P/E)", r?.pe == null ? "—" : num(r.pe, 1)], ["Return on capital (ROCE)", r?.roce == null ? "—" : `${num(r.roce, 1)}%`], ["Debt against own money", r?.de == null ? "—" : `${num(r.de, 2)} ×`], ["Promoters hold", r?.promoter == null ? "—" : `${num(r.promoter, 1)}%`],
  ];
  return (
    <GlassPanel title="Sales and profit" note="₹ crore a quarter">
      {when_.length > 1 && (sales || profit) ? (
        <div className="ath-pair">
          {sales && <div><h3>Sales</h3><Columns rows={rows(sales)} what="Sales, ₹ crore" write={money} /></div>}
          {profit && <div><h3>Net profit</h3><Columns rows={rows(profit)} what="Net profit, ₹ crore" write={money} /></div>}
        </div>
      ) : <p className="psc-empty">{facts ? "No quarterly numbers for this company yet." : "The company’s numbers could not be read now."}</p>}
      {facts && <dl className="psc-facts">{facts_.map(([k, v, s]) => <div key={k}><dt>{k}</dt><dd>{v}{s && <small>{s}</small>}</dd></div>)}</dl>}
      {n && <p className="psc-foot ath-next"><b>Next results:</b> {n.fixed ? `board meeting on ${weekday(n.day)}` : `${day(n.day)} at the latest`}.{daysBetween(today, n.day) <= 14 && daysBetween(today, n.day) >= 0 && " That is near: on such a day the price can jump, also past a stop loss."}</p>}
      {r?.source_url && <p className="psc-foot">Numbers from <a className="psc-link" href={r.source_url} target="_blank" rel="noopener noreferrer">screener.in</a>{r.fetched_at ? `, read on ${day(r.fetched_at)}` : ""}.</p>}
    </GlassPanel>
  );
}

export default function AthShare({ s, a, onBack, link }: { s: Share; a: Ath; onBack: () => void; link: Link }) {
  const facts = useFacts(s.sym), L = a.list, mine = a.signals.filter((x) => x.sym === s.sym).reverse(), calls = new Map(a.calls.map((c) => [c.id, c])), b = below(s);
  const quotes = { map: new Map(Object.entries(L.px).map(([k, p]) => [k, p[0]])), fresh: L.live && L.day > a.day };
  const stood = s.beat ? (s.beat[2].length > 7 ? `${num(daysBetween(s.beat[2], s.beat[0]))} days` : "long") : "";
  return (
    <div className="psc-call">
      <div className="psc-callbar"><Back onBack={onBack}>Back to the list</Back><TradingView sym={s.sym} /></div>
      <section className="psc-top">
        <div className="psc-who">
          <Mark sym={s.sym} />
          <div>
            <h2>{s.sym}</h2>
            <p>{s.name}{s.sec ? ` · ${s.sec}` : ""} · NSE</p>
            <div className="psc-chips"><Stand s={s} long={L.live ? " all-time high today" : ` all-time high on ${day(L.day).slice(0, -5)}`} /><Notes s={s} />{s.sig && <a className="psc-act psc-act-buy" {...link({ sub: "signals", sig: s.sig, share: "" })}><Icon tone="buy" />Has a signal</a>}</div>
          </div>
        </div>
        <div className="psc-nums">
          <div><small>{L.live ? `Price, ${L.at.slice(11)}` : `Closing price, ${day(L.day)}`}</small><b>{rs(s.price)}</b><span><Move pct={dayMove(s)} /> {L.live ? "today" : "that day"}</span></div>
          <div><small>All-time high</small><b>{rs(s.high)}</b><span>{when(s.highday)}{b > 0.0005 ? `, price ${num(100 * b, 1)}% below` : ""}</span></div>
          <div><small>Market value</small><b>{s.cap == null ? "—" : `₹${num(s.cap)}`}</b><span>{s.cap == null ? "" : "crore"}</span></div>
        </div>
      </section>

      <GlassPanel title="Ratings" note={`0 to 10, as of ${day(L.rates)}`}>
        <div className="psc-pad"><Ratings stock={s.stock} fund={s.fund} mom={s.mom} big /></div>
        {s.stock == null && <p className="psc-foot">{s.since ? "The share is too new on NSE for a stock rating and a momentum rating: they need a longer price history." : "This share has no stock rating yet."}</p>}
        <RatingParts parts={s.parts} facts={facts} />
        {facts?.row.q_headline && <p className="psc-foot"><b>Last quarter:</b> {facts.row.q_headline}</p>}
      </GlassPanel>

      <GlassPanel title="One year" note="closing price, every third trading day">
        <div className="psc-pad">{s.line[2].length > 4 ? <YearChart s={s} list={L} /> : <p className="psc-empty">This share is too new for a chart.</p>}</div>
        <dl className="psc-facts">{["1 week", "1 month", "3 months", "6 months", "1 year"].map((k, i) => <div key={k}><dt>{k}</dt><dd>{pct(s.ret[i], 1)}</dd></div>)}<div><dt>Trading {L.live ? "today so far" : "that day"}</dt><dd>{s.vol == null ? "—" : `${num(s.vol, 1)} × usual`}<small>{crore(s.value, s.value < 10 ? 1 : 0)}</small></dd></div></dl>
      </GlassPanel>

      <GlassPanel title="The all-time high">
        <ul className="psc-why">
          <li>The highest price ever traded is <b>{rs(s.high)}</b>, on {s.highday.length > 7 ? weekday(s.highday) : when(s.highday)}.{b > 0.0005 && ` The price is ${num(100 * b, 1)}% below it.`}</li>
          {s.beat && <li>The last old record was beaten on {day(s.beat[0])}: {rs(s.beat[1])} of {when(s.beat[2])}. It had stood for {stood === "long" ? "a long time" : stood}.</li>}
          {s.since && <li>{s.since[1] === 0 ? `The share came to the market on ${day(s.since[0])}. Its all-time high is only as old as that.` : s.since[1] === 1 ? `It is on NSE since ${day(s.since[0])}. Its prices on BSE or on the SME market before that are counted.` : `It is on NSE since ${day(s.since[0])}. Its history before that is still being looked up.`}</li>}
          {s.flag && <li><b>NSE watches this share closely</b> ({s.flag}). Buying can need the full amount at once, and the daily price limit is often small.</li>}
        </ul>
      </GlassPanel>

      <Business facts={facts} next={s.next} today={L.day} />

      {mine.length > 0 && (
        <GlassPanel title={`Signals in ${s.sym}`} note={`${mine.length}`}>
          <div className="psc-scroll">
            <table className="psc-t">
              <thead><tr><th>Made on</th><th>Strategy</th><th>State</th><th className="r">Entry</th><th className="r">Stop loss</th><th className="r">Result</th><th /></tr></thead>
              <tbody>{mine.map((x) => { const c = calls.get(x.id)!, v = resultOf(c, priceOf(c, quotes)?.price); return (
                <tr key={x.id}><td className="n" data-sort={x.made}>{day(x.made)}</td><td className="n">{PLANS[x.k].name}</td><td className="n"><SignalChip s={x} c={c} /></td><td className="r">{rs(x.lo)} to {rs(x.hi)}</td><td className="r">{rs(x.sl)}</td><td className={`r ${cls(v)}`}>{v == null ? "not bought yet" : sp(v)}</td><td className="r"><a className="psc-link" {...link({ sub: "signals", sig: x.id, share: "" })}>Open</a></td></tr>); })}</tbody>
            </table>
          </div>
        </GlassPanel>
      )}
      <p className="psc-foot psc-end">Ratings and an all-time high do not say that the price will rise. Nothing here is investment advice.</p>
    </div>
  );
}
