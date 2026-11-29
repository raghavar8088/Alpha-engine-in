"use client";

// World Market Info: the research tabs - YouTube, web sources, Delta market data with its quality, events, case
// studies and strategy research cards. Read-only; every number shows where it came from and when.
import { useMemo, useState } from "react";
import { type Any, assetPath, wmiGet, ist, ago, num, usd, mmss, ytAt, safeUrl, CARD_RULES, CARD_STATE_LABEL,
  TRANSCRIPT_LABEL, ACCESS_TONE, CATEGORY_LABEL, BASE, ASSET } from "./wmi";
import { useLoad, Status, Badge, ClassBadge, RuleBadge, Card, Tile, Drawer, SourceRef, Quote, List, Chips, KV, Seg, Ext } from "./WmiParts";

// ================================================================================================= E. YouTube
export function YoutubeTab() {
  const [lang, setLang] = useState<"all" | "en" | "hi">("all");
  const { data, error, loading } = useLoad(() => wmiGet(assetPath("/videos?limit=500")));
  const [open, setOpen] = useState<string | null>(null);
  const items: Any[] = useMemo(() => ((data?.items || []) as Any[]).filter((v) => lang === "all" || v.language === lang), [data, lang]);
  return (
    <>
      <Card title="What was and was not accessed" foot="Transcripts were read in full on the owner's PC (YouTube captions or auto-captions, through the Trading Video Lab; one by local speech-to-text); no video or audio was stored and no frames were inspected. The server keeps only cited moments and the researcher's notes. A video imported by URL here gets metadata only.">
        <div className="wmi-pad wmi-row">
          <Seg value={lang} onChange={setLang} options={[["all", "All languages"], ["en", "English"], ["hi", "Hindi"]]} />
          <span className="wmi-muted">{items.length} videos</span>
        </div>
      </Card>
      {open && <Video id={open} onClose={() => setOpen(null)} />}
      <Card title="Videos analysed">
        <Status loading={loading} error={error} empty={!items.length && "No video stored."}>
          <div className="wmi-scroll">
            <table className="wmi-table">
              <thead><tr><th className="l">Video</th><th className="l">Channel</th><th className="l">Language</th><th className="l">Transcript</th><th className="l">Extraction</th><th className="l">Published</th></tr></thead>
              <tbody>
                {items.map((v) => (
                  <tr key={v._id}>
                    <td className="l wmi-note"><button className="wmi-link" onClick={() => setOpen(v._id)}>{v.title}</button></td>
                    <td className="l">{v.channel}</td>
                    <td className="l">{v.language === "hi" ? "Hindi" : v.language === "en" ? "English" : v.language || "—"}</td>
                    <td className="l"><Badge tone={v.access?.transcript === "none" ? "muted" : "soft"}>{TRANSCRIPT_LABEL[v.access?.transcript] ?? v.access?.transcript}</Badge></td>
                    <td className="l">{v.extraction?.status}</td>
                    <td className="l">{v.published || "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Status>
      </Card>
    </>
  );
}

function Video({ id, onClose }: { id: string; onClose: () => void }) {
  const { data, error, loading } = useLoad(() => wmiGet(assetPath(`/videos/${encodeURIComponent(id)}`)), [id]);
  const v = data || {};
  return (
    <Drawer title={v.title || id} onClose={onClose}>
      <Status loading={loading} error={error}>
        <div className="wmi-row">
          <Ext href={v.url}>Open on YouTube</Ext>
          <span className="wmi-muted">{v.channel} · {v.published} · {v.duration_s ? `${Math.round(v.duration_s / 60)} min` : ""}</span>
          <Badge tone="soft">{TRANSCRIPT_LABEL[v.access?.transcript] ?? v.access?.transcript}</Badge>
          <Badge tone="muted">frames: {v.access?.frames}</Badge>
          {v.chart_dependent && <Badge tone="warn" title="the method relies on chart visuals that were not inspected">chart-dependent: incomplete</Badge>}
        </div>
        {v.summary && <p className="wmi-lead">{v.summary}</p>}
        {v.relevance && <p className="wmi-p"><b>Why it is here.</b> {v.relevance}</p>}
        {v.sponsorship && <p className="wmi-p"><b>Sponsorship / affiliation.</b> {v.sponsorship}</p>}
        {v.translation_note && <p className="wmi-p"><b>Language.</b> {v.translation_note}</p>}
        <h4>Rules as the creator states them</h4>
        {(v.rules || []).length ? (
          <ul className="wmi-list">
            {v.rules.map((r: Any, i: number) => (
              <li key={i}><RuleBadge label={r.label} /> {r.text}{" "}
                {r.at_s != null && <a href={ytAt(v.url, r.at_s) ?? undefined} target="_blank" rel="noopener noreferrer nofollow">@{mmss(r.at_s)}</a>}</li>
            ))}
          </ul>
        ) : <p className="wmi-muted">No rules extracted (an explainer, or no transcript).</p>}
        {v.missing?.length ? <><h4>Missing from the source</h4><List items={v.missing} /></> : null}
        {v.contradictions?.length ? <><h4>Contradictions and errors noticed</h4><List items={v.contradictions} /></> : null}
        <h4>Cited moments (verbatim, with time)</h4>
        {(v.segments || []).map((s: Any) => (
          <div key={s._id}>
            <a className="wmi-loc" href={safeUrl(s.url) ?? undefined} target="_blank" rel="noopener noreferrer nofollow">{mmss(s.start_s)}</a>
            {s.origin === "user" && <Badge tone="warn">user-supplied, unverified</Badge>}
            <Quote text={s.text} translation={s.translation} lang={s.lang} />
          </div>
        ))}
        <h4>Concepts and techniques discussed</h4>
        <Chips items={[...(v.concepts || []), ...(v.techniques || [])]} />
        {v.cited_by?.length ? <><h4>Claims citing this video</h4><ul className="wmi-list">{v.cited_by.map((c: Any) => <li key={c._id}><ClassBadge cls={c.class} /> {c.text}</li>)}</ul></> : null}
        {v.cards?.length ? <><h4>Strategy cards from this video</h4><Chips items={v.cards.map((c: Any) => c.name)} /></> : null}
        <p className="wmi-muted">Discovered by: {v.discovery?.query || "—"} ({v.discovery?.via}) · extraction {v.extraction?.version} by {v.extraction?.by} on {v.extraction?.at}</p>
      </Status>
    </Drawer>
  );
}

// ================================================================================================== F. Web
export function WebTab() {
  const [access, setAccess] = useState<string>("all");
  const { data, error, loading } = useLoad(() => wmiGet(assetPath("/sources?limit=500")));
  const [open, setOpen] = useState<string | null>(null);
  const items: Any[] = useMemo(() => ((data?.items || []) as Any[]).filter((s) => access === "all" || s.access_status === access), [data, access]);
  const states = useMemo(() => Array.from(new Set(((data?.items || []) as Any[]).map((s) => s.access_status))).sort(), [data]);
  return (
    <>
      <Card title="Web sources" right={
        <select className="wmi-select" value={access} onChange={(e) => setAccess(e.target.value)} aria-label="access status">
          <option value="all">Any access status</option>
          {states.map((s) => <option key={s} value={s}>{s}</option>)}
        </select>}
        foot="Authority (who the source is), extraction (how faithfully a claim was taken) and evidence strength are three separate judgements. 'blocked' or 'unchecked' sources were seen only through a search result: their claims are marked needs-check.">
        <Status loading={loading} error={error} empty={!items.length && "No source with this status."}>
          <div className="wmi-scroll">
            <table className="wmi-table">
              <thead><tr><th className="l">Source</th><th className="l">Kind</th><th className="l">Authority</th><th className="l">Access</th><th className="l">Published</th><th className="l">Retrieved</th><th className="l">Review</th></tr></thead>
              <tbody>
                {items.map((s) => (
                  <tr key={s._id}>
                    <td className="l wmi-note"><button className="wmi-link" onClick={() => setOpen(s._id)}>{s.title}</button><div className="wmi-s">{s.publisher}</div></td>
                    <td className="l">{s.kind}</td>
                    <td className="l"><Badge tone={s.authority === "primary" ? "soft" : s.authority === "promotional" ? "warn" : ""}>{s.authority}</Badge></td>
                    <td className="l"><Badge tone={ACCESS_TONE[s.access_status] ?? ""}>{s.access_status}</Badge></td>
                    <td className="l">{s.published || "—"}</td>
                    <td className="l">{s.retrieved_at || "—"}</td>
                    <td className="l"><Badge tone={s.review?.status === "reviewed" ? "on" : "warn"}>{s.review?.status}</Badge></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Status>
      </Card>
      {open && <Source id={open} onClose={() => setOpen(null)} />}
    </>
  );
}

function Source({ id, onClose }: { id: string; onClose: () => void }) {
  const { data, error, loading } = useLoad(() => wmiGet(assetPath(`/sources/${encodeURIComponent(id)}`)), [id]);
  const s = data || {};
  return (
    <Drawer title={s.title || id} onClose={onClose}>
      <Status loading={loading} error={error}>
        <div className="wmi-row">
          {safeUrl(s.url) ? <Ext href={s.url}>Open the source</Ext> : <span className="wmi-code">{s.url}</span>}
          <Badge>{s.kind}</Badge><Badge tone="soft">{s.authority}</Badge><Badge tone={ACCESS_TONE[s.access_status] ?? ""}>{s.access_status}</Badge>
          <Badge tone="muted">storage: {s.storage}</Badge>
        </div>
        <p className="wmi-lead">{s.summary}</p>
        <p className="wmi-p"><b>Used for.</b> {s.intended_use}</p>
        {s.authority_note && <p className="wmi-p"><b>Authority.</b> {s.authority_note}</p>}
        <p className="wmi-muted">{s.publisher}{s.author ? ` · ${s.author}` : ""} · published {s.published || "—"} · retrieved {s.retrieved_at}
          {s.categories?.length ? ` · ${s.categories.map((c: string) => CATEGORY_LABEL[c] ?? c).join(", ")}` : ""}</p>
        <h4>Excerpts (with locations)</h4>
        {(s.excerpts || []).length ? s.excerpts.map((e: Any, i: number) => (
          <div key={i}><span className="wmi-loc">{e.loc}</span><Quote text={e.text} /></div>
        )) : <p className="wmi-muted">No excerpt stored.</p>}
        {s.limitations?.length ? <><h4>Limitations</h4><List items={s.limitations} /></> : null}
        {s.versions?.length ? <><h4>Stored versions</h4><KV data={s.versions.map((v: Any) => ({ version: v.version, fetched: ist(v.fetched_at), status: v.status, bytes: v.bytes, changed_from: v.changed_from }))} /></> : null}
        {s.refresh && <><h4>Last change check</h4><KV data={s.refresh} /></>}
        {s.cited_by?.length ? <><h4>Claims citing it</h4><ul className="wmi-list">{s.cited_by.map((c: Any) => <li key={c._id}><ClassBadge cls={c.class} /> {c.text}</li>)}</ul></> : null}
      </Status>
    </Drawer>
  );
}

// ======================================================================================= G. Derivatives & data
const SERIES: [string, string][] = [
  ["delta_india:BTCUSD:1h", "BTCUSD last (1h)"], ["delta_india:MARK:BTCUSD:1h", "Mark price (1h)"],
  ["delta_india:FUNDING:BTCUSD:1h", "Funding, % per 8 h (1h)"], ["delta_india:OI:BTCUSD:1h", "Open interest, BTC (1h)"],
  ["delta_india:XAUTUSD:1h", "XAUTUSD reference (1h)"],
];

export function DataTab() {
  const mk = useLoad(() => wmiGet(assetPath("/market")));
  const [ds, setDs] = useState(SERIES[0][0]);
  const [days, setDays] = useState<"30" | "180" | "all">("30");
  const t0 = days === "all" ? undefined : Math.floor(Date.now() / 1000) - Number(days) * 86400;
  const bars = useLoad(() => wmiGet(assetPath(`/datasets/${encodeURIComponent(ds)}/bars?limit=1500${t0 ? `&t0=${t0}` : ""}`)), [ds, days]);
  const m = mk.data || {};
  const s = m.latest;
  return (
    <>
      <Card title="Latest Delta India BTCUSD snapshot" right={s ? <Badge tone={s.stale ? "warn" : "on"}>{s.stale ? "stale" : "fresh"} · {ago(s.age_s)}</Badge> : null}
        foot={s ? `GET /v2/tickers/BTCUSD at ${ist(s.observed_at)}. Funding is a percent per 8-hour interval; open interest is in BTC.` : undefined}>
        <Status loading={mk.loading} error={mk.error} empty={!s && "No snapshot yet."}>
          {s && (
            <div className="wmi-tiles wmi-pad">
              <Tile k="Mark" v={num(s.mark, 1)} /><Tile k="Index" v={num(s.index, 1)} /><Tile k="Last" v={num(s.last, 1)} />
              <Tile k="Best bid / ask" v={`${num(s.bid, 1)} / ${num(s.ask, 1)}`} s={`sizes ${num(s.bid_size, 0)} / ${num(s.ask_size, 0)} contracts`} />
              <Tile k="Spread" v={`${num(s.spread_bp, 2)} bp`} />
              <Tile k="Open interest" v={`${num(s.oi_btc, 1)} BTC`} s={s.oi_usd != null ? usd(s.oi_usd) : undefined} />
              <Tile k="Funding" v={s.funding_rate_pct != null ? `${num(s.funding_rate_pct, 5)}%` : "—"} s="per 8 h; settles 00:00/08:00/16:00 UTC" />
              <Tile k="Mark basis" v={s.mark_basis != null ? num(s.mark_basis, 4) : "—"} />
            </div>
          )}
        </Status>
      </Card>
      <Card title="Stored series" right={<>
        <select className="wmi-select" value={ds} onChange={(e) => setDs(e.target.value)} aria-label="series">
          {SERIES.map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <Seg value={days} onChange={setDays} options={[["30", "30 days"], ["180", "180 days"], ["all", "All"]]} />
      </>} foot={bars.data ? `${num(bars.data.n, 0)} bars in the window${bars.data.note ? `, ${bars.data.note}` : ""}. Units: ${bars.data.meta?.units}. Source: Delta Exchange India /v2/history/candles. Other venues are never mixed in.` : undefined}>
        <Status loading={bars.loading} error={bars.error} empty={!bars.data?.rows?.length && "No bars stored for this series yet."}>
          <div className="wmi-pad"><Line rows={bars.data?.rows || []} /></div>
        </Status>
      </Card>
      <Card title="Dataset quality" foot="Single-price bars (high = low) and near-zero volume mark the weeks after the listing when Delta's book was nearly empty; analyses start at the liquidity start.">
        <Status loading={mk.loading} error={mk.error}>
          <div className="wmi-scroll">
            <table className="wmi-table">
              <thead><tr><th className="l">Dataset</th><th>Rows</th><th className="l">From</th><th className="l">To</th><th>Missing</th><th>Single-price</th><th className="l">Liquid from</th><th className="l">Last bar</th></tr></thead>
              <tbody>
                {(m.datasets || []).map((d: Any) => (
                  <tr key={d._id}>
                    <td className="l">{d._id}{d.reference ? <Badge tone="muted">reference</Badge> : null}</td>
                    <td>{num(d.rows, 0)}</td><td className="l">{ist(d.start, false)}</td><td className="l">{ist(d.end)}</td>
                    <td>{num(d.missing_bars, 0)}</td><td>{d.flat_bars != null ? num(d.flat_bars, 0) : "—"}</td>
                    <td className="l">{d.liquid_from ? ist(d.liquid_from, false) : "—"}</td>
                    <td className="l">{ago(d.age_s)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Status>
      </Card>
      <Card title="Not available here (shown as unavailable, never estimated)">
        <div className="wmi-pad"><ul className="wmi-list">{(m.unavailable || []).map((u: Any) => <li key={u.what}><b>{u.what}:</b> {u.why}</li>)}</ul></div>
      </Card>
    </>
  );
}

function Line({ rows }: { rows: Any[] }) {
  const pts = rows.filter((r) => typeof r.c === "number");
  if (pts.length < 2) return <p className="wmi-muted">Not enough points to draw.</p>;
  const W = 900, H = 180, P = 34;
  const xs = pts.map((r) => r.t), ys = pts.map((r) => r.c);
  const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
  const sx = (t: number) => P + ((t - x0) / Math.max(1, x1 - x0)) * (W - P - 8);
  const sy = (v: number) => H - 18 - ((v - y0) / Math.max(1e-12, y1 - y0)) * (H - 30);
  const d = pts.map((r, i) => `${i ? "L" : "M"}${sx(r.t).toFixed(1)},${sy(r.c).toFixed(1)}`).join("");
  return (
    <svg className="wmi-chart" viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" role="img" aria-label="series chart">
      <line className="ax" x1={P} y1={H - 18} x2={W - 8} y2={H - 18} />
      <path className="ln" d={d} />
      <text x={2} y={sy(y1) + 4}>{num(y1, 4)}</text>
      <text x={2} y={sy(y0)}>{num(y0, 4)}</text>
      <text x={P} y={H - 4}>{ist(x0, false)}</text>
      <text x={W - 120} y={H - 4}>{ist(x1, false)}</text>
    </svg>
  );
}

// ================================================================================================= H. Events
export function EventsTab() {
  const ev = useLoad(() => wmiGet(assetPath("/events?limit=300")));
  const ex = useLoad(() => wmiGet(assetPath("/experiments?limit=50")));
  const gold = ((ex.data?.items || []) as Any[]).find((e) => e.analysis === "cross_market_gold");
  return (
    <>
      <Card title="Dated events" foot="Scheduled releases carry only their date (and time zone): an event study may condition on the date, never on the release's content. FOMC dates stay tentative until confirmed at the meeting before.">
        <Status loading={ev.loading} error={ev.error} empty={!ev.data?.items?.length && "No event stored."}>
          <div className="wmi-scroll">
            <table className="wmi-table">
              <thead><tr><th className="l">Date</th><th className="l">Kind</th><th className="l">Event</th><th className="l">Status</th><th className="l">Notes</th><th className="l">Sources</th></tr></thead>
              <tbody>
                {(ev.data?.items || []).map((e: Any) => (
                  <tr key={e._id}>
                    <td className="l">{e.at}{e.time_local ? <div className="wmi-s">{e.time_local}</div> : null}</td>
                    <td className="l"><Badge>{e.kind}</Badge></td>
                    <td className="l wmi-note">{e.title}</td>
                    <td className="l"><Badge tone={e.status === "scheduled" ? "warn" : "muted"}>{e.status}</Badge></td>
                    <td className="l wmi-note">{e.notes || "—"}</td>
                    <td className="l wmi-code">{(e.source_ids || []).join(", ")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Status>
      </Card>
      <Card title="Cross-market reference on the same venue" foot="Delta's XAUTUSD is tokenised gold traded as a perpetual on Delta, not COMEX gold; no dollar, yields or equity series is configured.">
        <div className="wmi-pad">{gold ? <><p className="wmi-p">{gold.summary}</p><p className="wmi-muted">{gold.oos_status}</p></> : <p className="wmi-muted">Not computed yet.</p>}</div>
      </Card>
    </>
  );
}

// ================================================================================================== I. Cases
export function CasesTab() {
  const { data, error, loading } = useLoad(() => wmiGet(assetPath("/cases?limit=100")));
  const [open, setOpen] = useState<string | null>(null);
  return (
    <>
      {open && <Case id={open} onClose={() => setOpen(null)} />}
      <Card title="Historical case studies" foot="Each case separates what was knowable at the time from what was learned afterwards. Numbers on Delta come from the venue's own candles; events before Delta's liquid period carry no Delta measurement.">
        <Status loading={loading} error={error} empty={!data?.items?.length && "No case stored."}>
          <div className="wmi-cards">
            {(data?.items || []).map((c: Any) => (
              <button key={c._id} className="wmi-item" onClick={() => setOpen(c._id)}>
                <span className="wmi-item-k">{c.start}{c.end ? ` → ${c.end}` : ""}</span>
                <b>{c.title}</b>
                <span className="wmi-s">{c.summary}</span>
                <span className="wmi-s">{c.delta_window?.available ? `Delta data: ${c.delta_window.series}` : "No Delta data for this window"}</span>
              </button>
            ))}
          </div>
        </Status>
      </Card>
    </>
  );
}

function Case({ id, onClose }: { id: string; onClose: () => void }) {
  const { data, error, loading } = useLoad(() => wmiGet(assetPath(`/cases/${encodeURIComponent(id)}`)), [id]);
  const c = data || {};
  const by: Record<string, Any> = {};
  for (const s of c.sources || []) by[s._id] = s;
  return (
    <Drawer title={c.title || id} onClose={onClose}>
      <Status loading={loading} error={error}>
        <p className="wmi-lead">{c.summary}</p>
        <h4>Timeline</h4>
        <ul className="wmi-list">
          {(c.timeline || []).map((t: Any, i: number) => (
            <li key={i}><b>{t.at}</b> {t.what} <span className="wmi-muted">({(t.source_ids || []).map((s: string) => by[s]?.title || s).join("; ")})</span></li>
          ))}
        </ul>
        <div className="wmi-grid2">
          <div><h4>Knowable at the time</h4><List items={c.knowable_then} /></div>
          <div><h4>Learned only afterwards</h4><List items={c.learned_after} /></div>
          <div><h4>Lessons</h4><List items={c.lessons} /></div>
          <div><h4>Limits of this case</h4><List items={c.limits} /></div>
        </div>
        <p className="wmi-muted">Delta window: {c.delta_window?.available ? `${c.delta_window.series} - ${c.delta_window.note}` : c.delta_window?.note}</p>
        <h4>Sources</h4>
        <ul className="wmi-list">{(c.sources || []).map((s: Any) => <li key={s._id}><SourceRef s={s} /></li>)}</ul>
      </Status>
    </Drawer>
  );
}

// =================================================================================================== J. Cards
export function CardsTab() {
  const [state, setState] = useState<string>("all");
  const { data, error, loading } = useLoad(() => wmiGet(assetPath("/cards?limit=200")));
  const [open, setOpen] = useState<string | null>(null);
  const items: Any[] = useMemo(() => ((data?.items || []) as Any[]).filter((c) => state === "all" || c.lifecycle === state), [data, state]);
  return (
    <>
      <Card title="Strategy research cards" right={<>
        <select className="wmi-select" value={state} onChange={(e) => setState(e.target.value)} aria-label="lifecycle">
          <option value="all">Any lifecycle</option>
          {Object.entries(CARD_STATE_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <a className="wmi-btn" href={`${BASE}/${ASSET}/export/cards.json`} target="_blank" rel="noopener noreferrer">Export JSON</a>
        <a className="wmi-btn" href={`${BASE}/${ASSET}/export/cards.md`} target="_blank" rel="noopener noreferrer">Export Markdown</a>
      </>} foot="Each rule is labelled: explicitly stated by the source (with its timestamp), inferred, proposed by the researcher (only in researcher variants), or unspecified. No card has been evaluated. Cards are research records: live activation is outside this module's authority.">
        <Status loading={loading} error={error} empty={!items.length && "No card in this state."}>
          <div className="wmi-scroll">
            <table className="wmi-table">
              <thead><tr><th className="l">Card</th><th className="l">Family</th><th className="l">Lifecycle</th><th className="l">Direction</th><th className="l">Timeframes</th><th className="l">Venue</th></tr></thead>
              <tbody>
                {items.map((c) => (
                  <tr key={c._id}>
                    <td className="l wmi-note"><button className="wmi-link" onClick={() => setOpen(c._id)}>{c.name}</button>
                      {c.is_variant && <Badge tone="warn" title="a researcher variant: its changed rules are proposals">researcher variant</Badge>}</td>
                    <td className="l">{c.family}</td>
                    <td className="l"><Badge tone={c.lifecycle === "rejected" ? "loss" : c.lifecycle === "backtest_ready" ? "on" : "soft"}>{CARD_STATE_LABEL[c.lifecycle] ?? c.lifecycle}</Badge></td>
                    <td className="l">{c.direction}</td>
                    <td className="l">{(c.timeframes || []).join(", ")}</td>
                    <td className="l">{c.venue}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Status>
      </Card>
      {open && <StrategyCard id={open} onClose={() => setOpen(null)} open={setOpen} />}
    </>
  );
}

function StrategyCard({ id, onClose, open }: { id: string; onClose: () => void; open: (id: string) => void }) {
  const { data, error, loading } = useLoad(() => wmiGet(assetPath(`/cards/${encodeURIComponent(id)}`)), [id]);
  const c = data || {};
  const by: Record<string, Any> = {};
  for (const s of c.resolved_sources || []) by[s._id] = s;
  const Rule = ({ k, label }: { k: string; label: string }) => {
    const r = c[k] || {};
    const ref = r.source_ref;
    return (
      <div className="wmi-rule">
        <span className="wmi-rule-k">{label}</span>
        <span>
          <RuleBadge label={r.label} /> {r.value ? <span>{r.value}</span> : <span className="wmi-muted">—</span>}
          {ref && <> <SourceRef s={by[ref.source_id] ?? { _id: ref.source_id }} locator={ref.locator} atS={ref.at_s} /></>}
          {r.note && <div className="wmi-s">{r.note}</div>}
        </span>
      </div>
    );
  };
  return (
    <Drawer title={c.name || id} onClose={onClose}>
      <Status loading={loading} error={error}>
        <div className="wmi-row">
          <Badge tone="soft">{CARD_STATE_LABEL[c.lifecycle] ?? c.lifecycle}</Badge>
          <Badge>{c.family}</Badge><Badge tone="muted">version {c.card_version}</Badge>
          {c.chart_dependent && <Badge tone="warn">chart-dependent: incomplete</Badge>}
          {c.is_variant && <button className="wmi-link" onClick={() => open(c.parent)}>parent: {c.parent}</button>}
        </div>
        <p className="wmi-muted">{c.instrument} · {c.venue} · {c.direction} · {(c.timeframes || []).join(", ")}</p>
        {c.lifecycle_note && <p className="wmi-p"><b>Lifecycle.</b> {c.lifecycle_note}</p>}
        <p className="wmi-p"><b>Testability.</b> {c.testability}</p>
        <h4>Rules</h4>
        <div>{CARD_RULES.map(([k, label]) => <Rule key={k} k={k} label={label} />)}</div>
        {c.indicators?.length ? <><h4>Indicators</h4><ul className="wmi-list">{c.indicators.map((x: Any, i: number) => <li key={i}><RuleBadge label={x.label} /> <b>{x.name}</b> {x.value || ""}{x.note ? <span className="wmi-muted"> - {x.note}</span> : null}</li>)}</ul></> : null}
        {c.original_wording?.length ? <><h4>Original wording (verbatim, with time)</h4>{c.original_wording.map((w: Any, i: number) => (
          <div key={i}><SourceRef s={by[w.source_id] ?? { _id: w.source_id }} locator={w.locator} atS={w.at_s} /><Quote text={w.text} translation={w.translation} note={w.note} /></div>))}</> : null}
        {c.creator_results && <><h4>The creator&apos;s reported result (a creator claim, not reproduced)</h4><p className="wmi-p">{c.creator_results.text}</p></>}
        <div className="wmi-grid2">
          <div><h4>Missing from the source</h4><List items={c.missing} /></div>
          <div><h4>Ambiguities</h4><List items={c.ambiguities} /></div>
          <div><h4>Risks</h4><List items={c.risks} /></div>
          <div><h4>Fit to Delta India</h4><KV data={c.delta_fit} /></div>
        </div>
        <h4>Normalised form (for a later test)</h4>
        <KV data={c.normalized} />
        <p className="wmi-muted">Validation: {c.validation?.status} ({(c.validation?.experiments || []).length} experiments)
          {c.variants?.length ? ` · variants: ${c.variants.map((v: Any) => v.name).join("; ")}` : ""}</p>
      </Status>
    </Drawer>
  );
}

