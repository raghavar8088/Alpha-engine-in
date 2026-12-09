"use client";
// News-Based Intraday Trading -> Live News Feed: NSE exchange filings collected automatically, classified and scored,
// with what the scanner and the paper accounts did with each. The manually entered News & Events module is a separate,
// manual record and is NOT part of this feed. Filing text is shown as plain text only (it is untrusted input).
import { useMemo, useState } from "react";
import {
  type Any, catWord, getNews, getNewsItem, hmIST, inrSigned, minutes, num, pct, price, sentiment, tIST, todayIST, usePoll,
} from "../../lib/newsIntraday";
import { Checks, Drawer, Empty, ErrorLine, ExportButtons, Pill, Th, cells, showValue, useSort } from "./NitBits";
import { exportTable } from "./nitExport";

export const EVENT_STATUS: Record<string, { word: string; cls: string }> = {
  candidate: { word: "Candidate", cls: "brand" }, ignored: { word: "Below the bar", cls: "st-mute" },
  expired: { word: "Expired", cls: "st-mute" }, unclassified: { word: "Unclassified", cls: "st-mute" },
  unclear: { word: "Direction unclear", cls: "s-unc" }, awaiting_figures: { word: "Waiting for figures", cls: "st-wait" },
  duplicate: { word: "Repeat", cls: "st-mute" },
};

function tradeStatus(e: Any): { word: string; cls: string } {
  const s = e.scan ?? {};
  if (s.traded?.length) {
    return { word: `Traded: ${s.traded.map((t: Any) => `${t.strategy_id}${t.status === "OPEN" ? " (open)" : t.status === "EXIT_FAILED" ? " (exit failed)" : ""}`).join(", ")}`, cls: "st-go" };
  }
  if (s.confirmed?.length) return { word: `Confirmed: ${s.confirmed.join(", ")}`, cls: "st-go" };
  if (s.candidate) return { word: s.status === "expired" ? "Watched, expired" : "Watching for confirmation", cls: "st-wait" };
  return EVENT_STATUS[e.status] ?? { word: e.status ?? "—", cls: "st-mute" };
}

const pct100 = (v: unknown) => (typeof v === "number" ? `${Math.round(v * 100)}%` : "—");

export default function NitNews() {
  const [day, setDay] = useState(todayIST());
  const [direction, setDirection] = useState("");
  const [category, setCategory] = useState("");
  const [minScore, setMinScore] = useState("");
  const [symbol, setSymbol] = useState("");
  const [q, setQ] = useState("");
  const [tradeable, setTradeable] = useState(false);
  const [repeats, setRepeats] = useState(false);
  const [open, setOpen] = useState<string | null>(null);
  const live = day === todayIST();
  const feed = usePoll(() => getNews({
    day, direction: direction || undefined, category: category || undefined, min_score: minScore || undefined,
    symbol: symbol.trim().toUpperCase() || undefined, q: q.trim() || undefined, tradeable: tradeable || undefined,
    duplicates: repeats || undefined, limit: 1000,
  }), live ? 30000 : 0, [day, direction, category, minScore, symbol, q, tradeable, repeats, live]);
  const items = useMemo(() => (feed.data?.items ?? []) as Any[], [feed.data]);
  const cats = useMemo(() => Array.from(new Set(items.map((e) => e.classification?.category).filter(Boolean))).sort() as string[], [items]);
  const get = (e: Any, k: string): unknown => ({
    time: e.disseminated_at, age: e.age_min, symbol: e.symbol, sector: e.sector, category: e.classification?.category,
    sentiment: e.classification?.direction, score: e.score_at_receipt?.total, conf: e.classification?.clarity,
    det: e.price_at_detection, now: e.scan?.price_now, chg: e.scan?.change_since_detection_pct, rvol: e.scan?.rvol,
    tech: e.scan?.tech_score,
  } as Record<string, unknown>)[k];
  const { sorted, sort, click } = useSort(items, get, null);

  const doExport = (fmt: "csv" | "xlsx") => {
    const head = ["Disseminated (IST)", "Received by app (IST)", "News age (min)", "Symbol", "Company", "Sector", "Headline", "Category",
      "Source", "Sentiment", "Impact score", "Impact class", "Clarity (0-1)", "Classified by", "Price when detected", "Price now",
      "Change since detection %", "Relative volume", "Technical score", "Eligible strategies", "Trade status", "Status", "Source URL"];
    const rows = sorted.map((e) => cells([tIST(e.disseminated_at), tIST(e.first_received_at), e.age_min, e.symbol, e.company, e.sector,
      e.headline, e.classification?.category, e.source, sentiment(e.classification?.direction).word, e.score_at_receipt?.total,
      e.score_at_receipt?.class, e.classification?.clarity, e.classification?.method, e.price_at_detection, e.scan?.price_now,
      e.scan?.change_since_detection_pct, e.scan?.rvol, e.scan?.tech_score, (e.scan?.eligible ?? []).join(" "), tradeStatus(e).word,
      e.status, e.url]));
    exportTable(fmt, `news-feed-${day}`, "News feed", head, rows);
  };

  return (
    <section className="panel">
      <div className="head">
        <div><h2>Live News Feed</h2>
          <p>NSE exchange filings, read automatically and classified by fixed rules (an AI reading only assists when it is available and validated). Green positive, red negative, yellow uncertain, grey neutral. A news item never trades on its own: the chart must confirm it. The manually entered News &amp; Events module is a separate record and is not part of this feed.</p></div>
        <ExportButtons label="news feed" make={doExport} />
      </div>
      <div className="filters">
        <label>Day<input type="date" value={day} onChange={(e) => setDay(e.target.value || todayIST())} /></label>
        <label>Sentiment<select value={direction} onChange={(e) => setDirection(e.target.value)}>
          <option value="">All</option><option value="1">Positive</option><option value="-1">Negative</option>
          <option value="0">Neutral</option><option value="unclear">Uncertain</option></select></label>
        <label>Category<select value={category} onChange={(e) => setCategory(e.target.value)}>
          <option value="">All</option>{[...new Set([...cats, ...(category ? [category] : [])])].map((c) => <option key={c} value={c}>{catWord(c)}</option>)}</select></label>
        <label>Min impact score<input type="number" min={0} max={100} value={minScore} onChange={(e) => setMinScore(e.target.value)} /></label>
        <label>Stock<input value={symbol} placeholder="e.g. TATAPOWER" onChange={(e) => setSymbol(e.target.value)} /></label>
        <label>Headline contains<input value={q} onChange={(e) => setQ(e.target.value)} /></label>
        <label className="inline"><input type="checkbox" checked={tradeable} onChange={(e) => setTradeable(e.target.checked)} />Tradeable stocks only</label>
        <label className="inline"><input type="checkbox" checked={repeats} onChange={(e) => setRepeats(e.target.checked)} />Show repeats</label>
        <span className="muted" style={{ fontSize: 11.5, paddingBottom: 6 }}>{items.length} shown{live ? " · refreshes every 30 s" : ""}{feed.loading ? " · loading…" : ""}</span>
      </div>
      <ErrorLine error={feed.error} onRetry={feed.reload} />
      {feed.data && !items.length && <Empty>No announcement matches. {live ? "If the News feed card on the banner reads Live, this simply means there is no such news yet today." : ""}</Empty>}
      {items.length > 0 && <div className="scroll"><table>
        <thead><tr>
          <Th k="time" sort={sort} onSort={click} className="l">Time</Th><Th k="age" sort={sort} onSort={click}>Age</Th>
          <Th k="symbol" sort={sort} onSort={click} className="l">Stock</Th><Th className="l">Company</Th>
          <Th k="sector" sort={sort} onSort={click} className="l">Sector</Th><Th className="l">Headline</Th>
          <Th k="category" sort={sort} onSort={click} className="l">Category</Th><Th className="l">Source</Th>
          <Th k="sentiment" sort={sort} onSort={click} className="l">Sentiment</Th><Th k="score" sort={sort} onSort={click}>Impact</Th>
          <Th k="conf" sort={sort} onSort={click} title="How clear and specific the filing is (the rules' clarity, 0-100%)">Confidence</Th>
          <Th k="det" sort={sort} onSort={click}>Price at detection</Th><Th k="now" sort={sort} onSort={click} title="Last closed 5-minute bar the scanner read">Price now</Th>
          <Th k="chg" sort={sort} onSort={click}>Change since</Th><Th k="rvol" sort={sort} onSort={click}>Rel. volume</Th>
          <Th k="tech" sort={sort} onSort={click}>Tech score</Th><Th className="l">Eligible strategies</Th>
          <Th className="l">Trade status</Th><Th className="l">Details</Th>
        </tr></thead>
        <tbody>{sorted.map((e) => {
          const s = sentiment(e.classification?.direction);
          const ts = tradeStatus(e);
          return (
            <tr key={e._id} className="click" onClick={() => setOpen(e._id)}>
              <td className="l mono" title={`Disseminated ${tIST(e.disseminated_at)} IST, received ${tIST(e.first_received_at)} IST`}>{hmIST(e.disseminated_at)}</td>
              <td className="mono">{minutes(e.age_min)}</td>
              <td className="l"><strong>{e.symbol}</strong>{e.tier === "B" ? <span className="tag" title="Outside the streamed universe: read from Angel candles">B</span> : null}</td>
              <td className="l">{e.company ?? "—"}</td>
              <td className="l">{e.sector ?? "—"}</td>
              <td className="l wrap">{e.headline}{e.duplicate_of ? <small>repeat of an earlier filing</small> : null}</td>
              <td className="l">{catWord(e.classification?.category)}</td>
              <td className="l">{e.url ? <a href={e.url} target="_blank" rel="noopener noreferrer" onClick={(x) => x.stopPropagation()}>{e.source ?? "NSE"}</a> : e.source ?? "NSE"}</td>
              <td className="l"><Pill cls={s.cls}>{e.classification?.direction_label ?? s.word}</Pill></td>
              <td className="mono">{num(e.score_at_receipt?.total, 1)}<small>{e.score_at_receipt?.class ?? ""}</small></td>
              <td className="mono">{pct100(e.classification?.clarity)}<small>{e.classification?.method === "ai" ? "AI-assisted" : "rules"}</small></td>
              <td className="mono">{price(e.price_at_detection)}</td>
              <td className="mono">{price(e.scan?.price_now)}</td>
              <td className={`mono ${(e.scan?.change_since_detection_pct ?? 0) > 0 ? "up" : (e.scan?.change_since_detection_pct ?? 0) < 0 ? "down" : ""}`}>{pct(e.scan?.change_since_detection_pct)}</td>
              <td className="mono">{e.scan?.rvol !== undefined && e.scan?.rvol !== null ? `${num(e.scan.rvol, 2)}x` : "—"}</td>
              <td className="mono">{num(e.scan?.tech_score, 0)}</td>
              <td className="l">{(e.scan?.eligible ?? []).join(", ") || "—"}</td>
              <td className="l"><Pill cls={ts.cls}>{ts.word}</Pill></td>
              <td className="l"><button type="button" className="btn" onClick={(x) => { x.stopPropagation(); setOpen(e._id); }}>View</button></td>
            </tr>
          );
        })}</tbody>
      </table></div>}
      <p className="note">{feed.data?.note}</p>
      {open && <NewsDetail id={open} onClose={() => setOpen(null)} />}
    </section>
  );
}

export function NewsDetail({ id, onClose }: { id: string; onClose: () => void }) {
  const d = usePoll(() => getNewsItem(id), 0, [id]);
  const ev: Any = d.data?.event;
  const cls: Any = ev?.classification ?? {};
  const sc: Any = ev?.score_at_receipt ?? {};
  const s = sentiment(cls.direction);
  return (
    <Drawer title={ev ? `${ev.symbol} · ${ev.headline}` : "Announcement"} sub={ev ? `${ev.company ?? ""} · ${ev.sector ?? ""}` : undefined} onClose={onClose}>
      <ErrorLine error={d.error} onRetry={d.reload} />
      {!ev ? <Empty>{d.error ? "Could not load it." : "Loading…"}</Empty> : <>
        <div className="ctrl" style={{ marginBottom: 10 }}>
          <Pill cls={s.cls}>{cls.direction_label ?? s.word}</Pill>
          <Pill cls="brand">{catWord(cls.category)}</Pill>
          <Pill cls={(EVENT_STATUS[ev.status] ?? { cls: "st-mute" }).cls}>{(EVENT_STATUS[ev.status] ?? { word: ev.status }).word}</Pill>
          {ev.url && <a className="btn" href={ev.url} target="_blank" rel="noopener noreferrer">Open the filing on NSE</a>}
        </div>
        <div className="section-title">When</div>
        <dl className="kv">
          <dt>Disseminated by NSE</dt><dd>{tIST(ev.disseminated_at)} IST</dd>
          <dt>Published (filing)</dt><dd>{tIST(ev.published_at)} IST</dd>
          <dt>First received by the app</dt><dd>{tIST(ev.first_received_at)} IST{ev.ingestion_latency_s !== undefined ? ` · ${num(ev.ingestion_latency_s, 1)} s after dissemination` : ""}</dd>
          <dt>Classified / processed</dt><dd>{tIST(ev.classified_at)} / {tIST(ev.processed_at)} IST{ev.processing_latency_s !== undefined ? ` · ${num(ev.processing_latency_s, 2)} s to process` : ""}</dd>
          <dt>Timing</dt><dd>{catWord(ev.timing)} · traded in the session of {ev.session_day}</dd>
          <dt>Price at detection</dt><dd>{price(ev.price_at_detection)} {ev.price_source ? `(${ev.price_source})` : "(no live price: not in the streamed universe)"}</dd>
          <dt>Received via</dt><dd>{ev.received_via ?? "NSE announcements"}</dd>
        </dl>
        <div className="section-title">Classification ({cls.method === "ai" ? "AI-assisted, validated against the text" : "deterministic rules"})</div>
        <dl className="kv">
          <dt>Category</dt><dd>{catWord(cls.category)}</dd>
          <dt>Direction</dt><dd>{cls.direction_label ?? s.word} (strength {cls.strength ?? 0} of 3)</dd>
          <dt>Materiality / clarity / unexpectedness / evidence</dt><dd>{pct100(cls.materiality)} / {pct100(cls.clarity)} / {pct100(cls.unexpected)} / {pct100(cls.evidence)}</dd>
          <dt>Scheduled / follow-up / correction</dt><dd>{cls.scheduled ? "scheduled" : "not scheduled"} · {cls.follow_up ? "follow-up" : "new"} · {cls.correction ?? "none"}</dd>
          {cls.figures && Object.keys(cls.figures).length > 0 && <><dt>Figures read from the filing</dt><dd>{Object.entries(cls.figures).map(([k, v]) => `${k.replaceAll("_", " ")}: ${showValue(v)}`).join(" · ")}</dd></>}
          {(cls.rules_hit ?? []).length > 0 && <><dt>Rules matched</dt><dd>{cls.rules_hit.join(", ")}</dd></>}
          {(cls.notes ?? []).length > 0 && <><dt>Notes</dt><dd>{cls.notes.join(" · ")}</dd></>}
        </dl>
        {(cls.quotes ?? []).length > 0 && <><div className="section-title">Evidence quoted from the filing</div>
          <ul style={{ margin: 0, paddingLeft: 18, fontSize: 12.5, lineHeight: 1.6 }}>{cls.quotes.map((x: string, i: number) => <li key={i}>{x}</li>)}</ul></>}
        <div className="section-title">News impact score: {num(sc.total, 1)} / 100 ({sc.class ?? "—"})</div>
        <Checks checks={Object.entries(sc.parts ?? {}).map(([k, v]) => ({
          name: k, status: Number(v) > 0 ? "pass" : "na", value: v, need: "", points: Number(v), max: Number((sc.max ?? {})[k] ?? 0),
        }))} />
        {(sc.notes ?? []).length > 0 && <p className="muted" style={{ fontSize: 12 }}>{sc.notes.join(" · ")}</p>}
        {ev.summary && <><div className="section-title">Filing text (as filed, first part)</div><div className="explain">{String(ev.summary).slice(0, 1200)}</div></>}
        <div className="section-title">Paper trades from this news</div>
        {(d.data?.positions ?? []).length ? <div className="scroll"><table>
          <thead><tr><Th className="l">Strategy</Th><Th className="l">Side</Th><Th>Qty</Th><Th>Entry</Th><Th>Exit</Th><Th>Net P&amp;L</Th><Th className="l">Exit reason</Th><Th className="l">Status</Th></tr></thead>
          <tbody>{d.data.positions.map((p: Any) => {
            const pnl = p.status === "CLOSED" ? p.realized_pnl : p.unrealized_pnl;
            return (<tr key={p._id}><td className="l">{p.strategy_id}</td><td className="l">{p.side === "BUY" ? "Long" : "Short"}</td>
              <td className="mono">{num(p.qty, 0)}</td><td className="mono">{price(p.entry_price)}</td><td className="mono">{price(p.exit_price)}</td>
              <td className={`mono ${(pnl ?? 0) > 0 ? "up" : (pnl ?? 0) < 0 ? "down" : ""}`}>{inrSigned(pnl, 2)}</td>
              <td className="l">{p.exit_reason ?? "—"}</td><td className="l">{p.status}</td></tr>);
          })}</tbody>
        </table></div> : <Empty>No paper trade came from it.</Empty>}
        {(d.data?.candidates ?? []).length > 0 && <p className="muted" style={{ fontSize: 12 }}>{`The Confirmation Scanner tab shows every strategy’s conditions for ${ev.symbol}.`}</p>}
        {(d.data?.group ?? []).length > 1 && <><div className="section-title">Same news, other filings (repeats and corrections)</div>
          <div className="scroll"><table><thead><tr><Th className="l">Time</Th><Th className="l">Headline</Th><Th className="l">Status</Th></tr></thead>
            <tbody>{d.data.group.map((g: Any) => <tr key={g._id}><td className="l mono">{tIST(g.disseminated_at)}</td><td className="l wrap">{g.headline}</td><td className="l">{(EVENT_STATUS[g.status] ?? { word: g.status }).word}</td></tr>)}</tbody>
          </table></div></>}
        <div className="section-title">Price reaction (research only)</div>
        {d.data?.reaction ? <>
          <dl className="kv">{(["m5", "m15", "m30", "m60", "eod"] as const).map((k) => <span key={k} style={{ display: "contents" }}>
            <dt>{k === "eod" ? "To the close" : `${k.slice(1)} minutes`}</dt><dd className="mono">{pct(d.data.reaction[k], 2)}</dd></span>)}</dl>
          <p className="muted" style={{ fontSize: 11.5 }}>Measured after the session, in the news direction, before costs. Never used by any live decision and never part of an account.</p>
        </> : <Empty>Measured after the session closes (15:45 IST report), for directional news only.</Empty>}
      </>}
    </Drawer>
  );
}
