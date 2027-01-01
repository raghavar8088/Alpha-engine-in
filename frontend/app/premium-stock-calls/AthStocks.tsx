"use client";

// First sub-tab: every share of NSE at its all-time high, with its ratings. One share alone: AthShare.tsx.

import { useMemo, useState, type ReactNode } from "react";
import GlassPanel from "../../components/GlassPanel";
import { GOOD, atHigh, below, inFive, strong, when, type Ath, type Share } from "../../lib/athStocks";
import { cls, day, num, rs, sp, weekday } from "../../lib/stockCalls";
import { Icon, Mark, Move, Seg } from "./parts";
import { HighsADay, Rating, Ratings, Spark } from "./athParts";
import type { Address, Go, Link } from "./AllTimeHigh";
import LongBody from "../../components/leaderboard/LongBody";

export const pct = (v: number | null | undefined, dp = 0) => (v == null ? <span className="psc-dim">—</span> : <span className={cls(v)}>{sp(v / 100, dp)}</span>);
export const crore = (v: number | null | undefined, dp = 0) => (v == null ? "—" : `₹${num(v, dp)} crore`);
export const dayMove = (s: Share) => (s.prev ? (100 * s.price) / s.prev - 100 : null);

const SORTS = {
  stock: ["Stock rating", (s: Share) => s.stock], fund: ["Fundamental rating", (s: Share) => s.fund], mom: ["Momentum rating", (s: Share) => s.mom], near: ["Nearest to its high", (s: Share) => (s.new ? 1 : 0) - below(s)],
  day: ["Best day", (s: Share) => dayMove(s)], month: ["Best month", (s: Share) => s.ret[1]], year: ["Best year", (s: Share) => s.ret[4]], vol: ["Busiest trading", (s: Share) => s.vol], cap: ["Biggest company", (s: Share) => s.cap],
} as const;
export type Sort = keyof typeof SORTS;
export const SORT_KEYS = Object.keys(SORTS) as Sort[];

/** How the share stands to its all-time high, in words. */
export function Stand({ s, long }: { s: Share; long?: string }) {
  if (s.new) return <span className="ath-new"><Icon tone="buy" />New{long ?? ""}</span>;
  const b = below(s);
  return <span className="psc-dim">{b < 0.0005 ? "at it" : `${num(100 * b, 1)}% below`}</span>;
}
export function Notes({ s }: { s: Share }) {
  if (!s.flag && !s.since) return null;
  return (
    <span className="ath-notes">
      {s.since && <span title={`On NSE since ${day(s.since[0])}${s.since[1] === 1 ? "; it was traded on BSE or on the SME market before, and that time is counted" : ""}`}>{s.since[1] === 0 ? "New listing" : "New on NSE"}</span>}
      {s.flag && <span className="warn" title={`NSE watches this share closely: ${s.flag}`}>{s.flag}</span>}
    </span>
  );
}

function download(rows: Share[], a: Ath) {
  const head = ["Share", "Company", "Sector", `Price on ${a.list.day} (Rs)`, "Day (%)", "All-time high (Rs)", "Day of the all-time high", "New all-time high that day", "Below the all-time high (%)", "Stock rating (0-10)", "Fundamental rating (0-10)", "Momentum rating (0-10)", "1 week (%)", "1 month (%)", "3 months (%)", "6 months (%)", "1 year (%)", "Trading against a usual day (times)", "Traded value (Rs crore)", "Market value (Rs crore)", "NSE surveillance", "On NSE since (under a year)", "Open signal"];
  const body = rows.map((s) => [s.sym, s.name, s.sec, s.price, dayMove(s)?.toFixed(2) ?? "", s.high, s.highday, s.new ? "yes" : "no", (100 * below(s)).toFixed(2), s.stock ?? "", s.fund ?? "", s.mom ?? "", ...s.ret.map((x) => x ?? ""), s.vol ?? "", s.value, s.cap ?? "", s.flag, s.since?.[0] ?? "", s.sig]);
  save("shares-at-all-time-high.csv", [head, ...body]);
}
export function save(name: string, lines: (string | number)[][]) {
  const text = "\ufeff" + lines.map((l) => l.map((x) => (/[",\n]/.test(String(x)) ? `"${String(x).replace(/"/g, '""')}"` : x)).join(",")).join("\r\n");
  const el = document.createElement("a");
  el.href = URL.createObjectURL(new Blob([text], { type: "text/csv;charset=utf-8" }));
  el.download = name;
  el.click();
  setTimeout(() => URL.revokeObjectURL(el.href), 5000);
}

// ---------------------------------------------------------------- the top: how many, and since when
function Top({ a, link }: { a: Ath; link: Link }) {
  const L = a.list, at = L.shares.filter(atHigh), both = at.filter((s) => strong(s.fund, s.mom)).length, young = at.filter((s) => s.since).length;
  const [t, setT] = useState("");
  const q = t.trim().toLowerCase(), hits = q ? L.shares.filter((s) => s.sym.toLowerCase().includes(q) || s.name.toLowerCase().includes(q)).slice(0, 8) : [];
  return (
    <section className="psc-hero ath-hero">
      <div className="psc-hero-l">
        <p className="psc-eyebrow">Shares on NSE{L.live ? `, prices of ${L.at.slice(11)} today` : `, closing prices of ${weekday(L.day)}`}</p>
        <h2>{num(L.n.near)} shares stand at their all-time high.</h2>
        <p className="psc-lead">{num(L.n.new)} of them made a new one {L.live ? "today" : "that day"}, the others are at most 2% below it. All {num(L.n.all)} companies of NSE&rsquo;s main board are looked at.</p>
        <div className="psc-find">
          <Icon><circle cx="11" cy="11" r="6.5" /><path d="M16 16l4.5 4.5" /></Icon>
          <input type="search" value={t} onChange={(e) => setT(e.target.value)} placeholder="Find a share near its high" aria-label="Find a share near its all-time high" />
          {q && <div className="psc-hits">{hits.length === 0 ? <p>“{t.trim()}” is not within 5% of its all-time high.</p> : hits.map((s) => <a key={s.sym} {...link({ share: s.sym })}><Mark sym={s.sym} /><span><b>{s.sym}</b><small>{s.name}</small></span><Stand s={s} /></a>)}</div>}
        </div>
      </div>
      <div className="psc-score">
        <div className="psc-score-head"><h3>New all-time highs a day</h3><span className="psc-fine">last {L.hist.length} trading days</span></div>
        <HighsADay hist={L.hist} />
        <div className="psc-kpis three">
          <div><span>New {L.live ? "today" : `on ${day(L.day).slice(0, -5)}`}</span><b>{num(L.n.new)}</b><small>all-time highs</small></div>
          <div><span>Strong companies</span><b>{num(both)}</b><small>both ratings {GOOD} or more</small></div>
          <div><span>Young shares</span><b>{num(young)}</b><small>under a year on NSE</small></div>
        </div>
      </div>
    </section>
  );
}

/** The sectors as bars, and the six best rated shares at their high. */
function Look({ rows, u, go, link }: { rows: Share[]; u: Address; go: Go; link: Link }) {
  const secs = useMemo(() => { const m = new Map<string, number>(); for (const s of rows) if (s.sec) m.set(s.sec, (m.get(s.sec) ?? 0) + 1); return [...m].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])); }, [rows]);
  const best = useMemo(() => rows.filter((s) => s.stock != null).sort((a, b) => b.stock! - a.stock! || (b.mom ?? 0) - (a.mom ?? 0)).slice(0, 6), [rows]);
  const [more, setMore] = useState(false), show = more ? secs : secs.slice(0, 8), top = secs[0]?.[1] ?? 1, none = rows.filter((s) => !s.sec).length;
  return (
    <div className="psc-two ath-look">
      <GlassPanel title="Best rated of these" note="stock rating, 0 to 10">
        {best.length === 0 ? <p className="psc-empty">None of these shares has a stock rating yet.</p> : (
          <ol className="ath-best">
            {best.map((s) => <li key={s.sym}><a {...link({ share: s.sym })}><Mark sym={s.sym} /><span className="who"><b>{s.sym}</b><small>{s.name}</small></span><Rating v={s.stock} label="Stock" /><Rating v={s.fund} label="Fundamental" /><Rating v={s.mom} label="Momentum" /></a></li>)}
          </ol>
        )}
      </GlassPanel>
      <GlassPanel title="Which sectors" note={none ? `${none} more ${none === 1 ? "has" : "have"} no sector yet` : "shares of this list"}>
        <div className="ath-secs" role="group" aria-label="Sectors: click to filter">
          {show.map(([sec, n]) => (
            <button type="button" key={sec} aria-pressed={u.sec === sec} onClick={() => go({ sec: u.sec === sec ? "" : sec })}>
              <span className="name">{sec}</span><span className="bar" aria-hidden="true"><span style={{ width: `${(100 * n) / top}%` }} /></span><b>{num(n)}</b>
            </button>
          ))}
          {secs.length > 8 && <button type="button" className="more" onClick={() => setMore(!more)}>{more ? "Fewer sectors" : `All ${secs.length} sectors`}</button>}
        </div>
      </GlassPanel>
    </div>
  );
}

// ---------------------------------------------------------------- the list
function Card({ s, a, link }: { s: Share; a: Ath; link: Link }) {
  return (
    <a className="psc-card ath-card" {...link({ share: s.sym })}>
      <div className="psc-card-mid">
        <div className="psc-card-who">
          <h3>{s.sym}</h3>
          <p className="name" title={s.name}>{s.name}</p>
          <p className="price"><b>{rs(s.price)}</b> <Move pct={dayMove(s)} /></p>
        </div>
        <div className={`psc-box ${s.new ? "up" : ""}`}><small>All-time high</small><b>{rs(s.high >= 1000 ? Math.round(s.high) : s.high)}</b><span>{s.new ? "new" : <Stand s={s} />}</span></div>
      </div>
      <Ratings stock={s.stock} fund={s.fund} mom={s.mom} />
      <Spark s={s} list={a.list} w={300} h={44} />
      <dl className="even"><div><dt>1 month</dt><dd>{pct(s.ret[1])}</dd></div><div><dt>1 year</dt><dd>{pct(s.ret[4])}</dd></div><div><dt>Trading</dt><dd>{s.vol == null ? "—" : `${num(s.vol, 1)} × usual`}</dd></div></dl>
      <div className="psc-card-end"><span>{s.sec || "—"}</span><Notes s={s} />{s.sig && <b className="psc-up">Signal</b>}</div>
    </a>
  );
}
function Table({ rows, a, link }: { rows: Share[]; a: Ath; link: Link }) {
  return (
    <table className="psc-t ath-t">
      <thead><tr><th>Share</th><th className="r">Price</th><th className="r">All-time high</th><th>Stock rating</th><th>Fundamental</th><th>Momentum</th><th className="r">1 month</th><th className="r">Market value</th><th>One year</th></tr></thead>
      <LongBody rows={rows}>{(s) => (
        <tr key={s.sym}>
          <td className="psc-td-who" data-sort={s.sym}><a {...link({ share: s.sym })}><Mark sym={s.sym} /><span><b>{s.sym}</b><small title={s.name}>{s.name}</small><Notes s={s} /></span></a>{s.sig && <a className="psc-act psc-act-buy ath-has" {...link({ sub: "signals", sig: s.sig, share: "" })}><Icon tone="buy" />Signal</a>}</td>
          <td className="r" data-sort={s.price}>{rs(s.price)}<small><Move pct={dayMove(s)} /></small></td>
          <td className="r" data-sort={s.new ? 1 : -100 * below(s)}>{rs(s.high)}<small>{s.new ? <Stand s={s} /> : <><Stand s={s} />, {when(s.highday)}</>}</small></td>
          <td data-sort={s.stock ?? ""}><Rating v={s.stock} /></td><td data-sort={s.fund ?? ""}><Rating v={s.fund} /></td><td data-sort={s.mom ?? ""}><Rating v={s.mom} /></td>
          <td className="r" data-sort={s.ret[1] ?? ""}>{pct(s.ret[1], 1)}</td>
          <td className="r" data-sort={s.cap ?? ""}>{crore(s.cap)}{s.vol != null && <small title={`Shares worth ${crore(s.value, s.value < 10 ? 1 : 0)} were traded`}>trading {num(s.vol, 1)} × usual</small>}</td>
          <td data-sort={s.ret[4] ?? ""}><Spark s={s} list={a.list} w={104} />{s.ret[4] != null && <small className="ath-1y">{pct(s.ret[4])}</small>}</td>
        </tr>)}</LongBody>
    </table>
  );
}

export default function AthStocks({ a, u, go, link, wide }: { a: Ath; u: Address; go: Go; link: Link; wide: boolean }) {
  const L = a.list, near = u.near === "new" ? (s: Share) => s.new : u.near === "five" ? inFive : atHigh;
  const base = useMemo(() => L.shares.filter(near).filter((s) => (!u.young || !s.since) && (!u.calm || !s.flag)), [L, u.near, u.young, u.calm]); // eslint-disable-line react-hooks/exhaustive-deps
  const rows = useMemo(() => {
    const q = u.q.trim().toLowerCase(), by = SORTS[u.sort][1];
    return base.filter((s) => (!u.fund || (s.fund ?? 0) >= GOOD) && (!u.mom || (s.mom ?? 0) >= GOOD) && (!u.withsig || s.sig) && (!u.sec || s.sec === u.sec) && (!q || s.sym.toLowerCase().includes(q) || s.name.toLowerCase().includes(q) || s.sec.toLowerCase().includes(q)))
      .sort((x, y) => (by(y) ?? -1e9) - (by(x) ?? -1e9) || (y.stock ?? -1) - (x.stock ?? -1) || x.sym.localeCompare(y.sym));
  }, [base, u]);
  const secs = useMemo(() => [...new Set(base.map((s) => s.sec).filter(Boolean))].sort(), [base]);
  const filtered = !!(u.fund || u.mom || u.withsig || u.sec || u.q || u.young || u.calm), clear = () => go({ fund: "", mom: "", withsig: "", sec: "", q: "", young: "", calm: "" });
  const layout = u.layout || (wide ? "list" : "cards");
  const Flip = ({ k, children }: { k: "fund" | "mom" | "withsig" | "young" | "calm"; children: ReactNode }) => <button type="button" className="ath-flip" aria-pressed={!!u[k]} onClick={() => go({ [k]: u[k] ? "" : "1" })}>{u[k] && <Icon tone="win" />}{children}</button>;
  return (
    <>
      <Top a={a} link={link} />
      <section className="psc-all" aria-labelledby="ath-all-h">
        <div className="psc-h"><h2 id="ath-all-h">All shares at their all-time high</h2><p>The highest price ever traded since the share was listed, corrected for splits and bonus issues.</p></div>
        <div className="psc-filter">
          <div className="psc-filter-1">
            <Seg className="main ath-three" value={u.near} label="How near to the all-time high" on={(v) => go({ near: v })} list={[["at", <>At the high <i>{num(L.n.near)}</i></>], ["new", <>New {L.live ? "today" : "that day"} <i>{num(L.n.new)}</i></>], ["five", <>Up to 5% below <i>{num(L.n.five)}</i></>]]} />
            <div className="ath-flips" role="group" aria-label="More filters"><Flip k="fund">Fundamental {GOOD}+</Flip><Flip k="mom">Momentum {GOOD}+</Flip><Flip k="withsig">With a signal</Flip><Flip k="young">No new listings</Flip><Flip k="calm">No NSE watch list</Flip></div>
          </div>
          <div className="psc-filter-2">
            <label className="psc-search"><Icon><circle cx="11" cy="11" r="6.5" /><path d="M16 16l4.5 4.5" /></Icon><input type="search" value={u.q} onChange={(e) => go({ q: e.target.value })} placeholder="Share, company or sector" aria-label="Filter by share, company or sector" /></label>
            <label className="psc-date">Sector<select value={u.sec} onChange={(e) => go({ sec: e.target.value })}><option value="">all</option>{secs.map((x) => <option key={x} value={x}>{x}</option>)}</select></label>
            <label className="psc-date">Sort<select value={u.sort} onChange={(e) => go({ sort: e.target.value as Sort })}>{SORT_KEYS.map((k) => <option key={k} value={k}>{SORTS[k][0]}</option>)}</select></label>
            {filtered && <button type="button" className="psc-btn" onClick={clear}>Clear filters</button>}
            <span className="psc-count">{num(rows.length)} {rows.length === 1 ? "share" : "shares"}</span>
            <button type="button" className="psc-btn" disabled={!rows.length} onClick={() => download(rows, a)} title="The shares of this view as a file for Excel"><Icon><path d="M12 4v11M7 11l5 5 5-5M5 20h14" /></Icon>Excel file</button>
            <Layout value={layout} on={(v) => go({ layout: v })} />
          </div>
        </div>
        {rows.length > 0 && <Look rows={rows} u={u} go={go} link={link} />}
        {rows.length === 0 ? <GlassPanel><p className="psc-empty">No share fits these filters. {filtered && <button type="button" className="psc-btn" onClick={clear}>Clear filters</button>}</p></GlassPanel>
          : layout === "cards" ? <div className="psc-cards">{rows.map((s) => <Card key={s.sym} s={s} a={a} link={link} />)}</div>
            : <GlassPanel><div className="psc-scroll"><Table rows={rows} a={a} link={link} /></div></GlassPanel>}
      </section>
      <GlassPanel title="What the numbers mean">
        <ul className="psc-why">
          <li><b>Stock, fundamental and momentum rating</b> (0 to 10) come from this app&rsquo;s Fundamental Rating page, as of {day(L.rates)}. The stock rating puts six parts together: quality, growth, last quarter, price against earnings, financial strength and price momentum. New listings have no stock and no momentum rating yet.</li>
          <li><b>A high rating is no forecast.</b> When the app tested the fundamental rating on past years, it did not reliably pick the shares that rose most in the next 12 months.</li>
          <li><b>All-time high:</b> the highest price ever traded, not only the closing price. &ldquo;At the high&rdquo; is a new one that day or a price at most 2% below it. SME shares and funds are left out.</li>
          <li><b>NSE watch list</b> (ASM, GSM, ESM): NSE has put the share under surveillance. Buying can need the full amount at once, and the daily price limit is often small.</li>
        </ul>
      </GlassPanel>
    </>
  );
}
export const Layout = ({ value, on }: { value: "cards" | "list"; on: (v: "cards" | "list") => void }) => (
  <Seg className="icons" value={value} label="Cards or list" on={on} list={[["cards", <Icon key="c"><rect x="4" y="4" width="6.5" height="6.5" rx="1" /><rect x="13.5" y="4" width="6.5" height="6.5" rx="1" /><rect x="4" y="13.5" width="6.5" height="6.5" rx="1" /><rect x="13.5" y="13.5" width="6.5" height="6.5" rx="1" /><title>Cards</title></Icon>], ["list", <Icon key="l"><path d="M4 6h16M4 12h16M4 18h16" /><title>List</title></Icon>]]} />
);
