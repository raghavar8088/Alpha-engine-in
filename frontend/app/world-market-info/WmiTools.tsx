"use client";

// World Market Info: Ask BTC Research, coverage and data quality, and jobs & settings. Answers come only from stored
// evidence; an AI-worded answer (optional) needs the write key and stays inside the module's daily budget. Writes only
// record jobs and settings for the worker; none of them can reach an order or an account.
import { useMemo, useState } from "react";
import { type Any, assetPath, wmiGet, wmiPost, ist, ago, num, CLASS_LABEL, CATEGORY_LABEL, JOB_TONE, TRANSCRIPT_LABEL } from "./wmi";
import { useLoad, Status, Badge, ClassBadge, Card, Tile, SourceRef, Quote, List, KV, Seg } from "./WmiParts";

// =============================================================================================== K. Ask
const EXAMPLES = ["When is funding paid on Delta India?", "What does rising open interest mean?",
  "How far is liquidation at 10x leverage?", "Do opening-range breakouts work on crypto after costs?",
  "What is the realised price?", "What happened in the October 2025 crash?"];

export function AskTab({ writeKey }: { writeKey: string }) {
  const [q, setQ] = useState("");
  const [useAi, setUseAi] = useState(false);
  const [res, setRes] = useState<Any | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const ask = async (question: string) => {
    if (!question.trim()) return;
    setBusy(true);
    setErr(null);
    try {
      setRes(await wmiPost(assetPath("/ask"), { question: question.trim(), use_ai: useAi }, useAi ? writeKey : undefined));
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <>
      <Card title="Ask BTC Research" foot="Answers are built only from stored claims and the sources they cite, grouped by evidence class. Nothing is predicted and nothing is advice. AI wording is optional: it sees only the numbered evidence, cannot use tools, and citations outside that evidence are removed.">
        <div className="wmi-pad wmi-stack">
          <form className="wmi-row" onSubmit={(e) => { e.preventDefault(); ask(q); }}>
            <input className="wmi-input" value={q} onChange={(e) => setQ(e.target.value)} maxLength={600}
              placeholder="Ask about bitcoin, its markets, Delta India, a technique…" />
            <button className="wmi-btn on" type="submit" disabled={busy}>{busy ? "Looking…" : "Ask"}</button>
          </form>
          <label className="wmi-row wmi-muted">
            <input type="checkbox" checked={useAi} onChange={(e) => setUseAi(e.target.checked)} />
            Also word the answer with AI (needs the write key{writeKey ? "" : " - enter it in Jobs & Settings"}; daily budget applies)
          </label>
          <div className="wmi-row">{EXAMPLES.map((x) => <button key={x} className="wmi-seg-b" onClick={() => { setQ(x); ask(x); }}>{x}</button>)}</div>
          {err && <div className="wmi-err">{err}</div>}
        </div>
      </Card>
      {res && <Answer res={res} />}
    </>
  );
}

function Answer({ res }: { res: Any }) {
  const ai = res.ai;
  return (
    <>
      {ai && (
        <Card title="AI-worded answer" right={<Badge tone={ai.status === "ok" ? "soft" : "warn"}>{ai.status}</Badge>}
          foot={ai.status === "ok" ? `${ai.note}. Model ${ai.model}; cost $${num(ai.cost_usd, 6)}.${ai.dropped_citations?.length ? ` Removed citations outside the evidence: ${ai.dropped_citations.join(", ")}.` : ""}` : undefined}>
          <div className="wmi-pad wmi-stack">
            {ai.status === "ok" ? (
              <>
                <p className="wmi-p">{ai.text}</p>
                {ai.insufficient && <Badge tone="warn">the model says the evidence is not enough</Badge>}
                {ai.fact_vs_inference && <p className="wmi-muted">{ai.fact_vs_inference}</p>}
                <p className="wmi-muted">Cites items {(ai.citations || []).join(", ") || "none"}.</p>
              </>
            ) : <p className="wmi-muted">{ai.why}</p>}
          </div>
        </Card>
      )}
      {res.gaps?.length ? <Card title="Gaps in the evidence"><div className="wmi-pad"><List items={res.gaps} /></div></Card> : null}
      <Card title="What the stored evidence says" right={<span className="wmi-muted">{res.mode} · {res.search_mode}</span>}>
        <div className="wmi-pad wmi-stack">
          {Object.entries(res.groups || {}).map(([cls, items]) => (
            <div key={cls} className="wmi-stack">
              <h4>{CLASS_LABEL[cls] ?? cls}</h4>
              {(items as Any[]).map((it) => (
                <div key={it.id} className="wmi-claim">
                  <div className="wmi-row">
                    <b>[{it.n}]</b> <ClassBadge cls={it.class} /> <Badge tone="muted">{it.strength} evidence</Badge>
                    {it.contradicted && <Badge tone="loss">has contradicting evidence</Badge>}
                    {it.stale && <Badge tone="warn">verification is old</Badge>}
                    <span className="wmi-muted">{CATEGORY_LABEL[it.category] ?? it.category} · verified {it.verified_at || "—"}</span>
                  </div>
                  <p className="wmi-p"><b>{it.text}</b></p>
                  {it.explanation && <p className="wmi-p">{it.explanation}</p>}
                  {it.limitations?.length ? <List items={it.limitations} /> : null}
                  <ul className="wmi-ev">
                    {(it.citations || []).map((c: Any, i: number) => (
                      <li key={i}>
                        <div className="wmi-ev-head">
                          <Badge tone={c.stance === "contradicts" ? "loss" : c.stance === "context" ? "muted" : "soft"}>{c.stance}</Badge>
                          <SourceRef s={{ _id: c.source_id, title: c.title, publisher: c.publisher, url: c.url }} locator={c.locator} />
                        </div>
                        {c.excerpt && <Quote text={c.excerpt} />}
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>
          ))}
          {!Object.keys(res.groups || {}).length && <p className="wmi-muted">No stored claim matches.</p>}
        </div>
      </Card>
      <Card title="Related in the base">
        <div className="wmi-pad wmi-grid2">
          {Object.entries(res.related || {}).filter(([, v]) => (v as Any[]).length).map(([k, v]) => (
            <div key={k}><h4>{k}</h4>
              <ul className="wmi-list">{(v as Any[]).map((r) => <li key={r.id}>{r.title}<div className="wmi-s">{r.snippet}</div></li>)}</ul>
            </div>
          ))}
        </div>
      </Card>
    </>
  );
}

// ======================================================================================= L. Coverage & quality
export function CoverageTab() {
  const { data, error, loading } = useLoad(() => wmiGet(assetPath("/coverage")));
  const c = data || {};
  const v = c.videos || {};
  return (
    <Status loading={loading} error={error}>
      <div className="wmi-tiles">
        <Tile k="Topics covered" v={`${c.taxonomy?.topics_covered ?? "—"} / ${c.taxonomy?.topics_total ?? "—"}`} s="covered is not complete" />
        <Tile k="Claims with one source" v={num(c.claims_with_one_source, 0)} s="weaker: a single source" />
        <Tile k="Claims with contradicting evidence" v={num(c.claims_with_contradicting_evidence, 0)} />
        <Tile k="Unreviewed sources" v={num(c.unreviewed_sources, 0)} s="imported, not yet assessed" />
        <Tile k="Videos with a transcript" v={`${num(v.with_transcript, 0)} / ${num(v.total, 0)}`} s={`${num(v.channels, 0)} channels`} />
        <Tile k="Frames inspected" v={num(v.frames_inspected, 0)} s="chart-only content is marked incomplete" />
      </div>
      <div className="wmi-grid2">
        <Card title="Sources by kind"><div className="wmi-pad"><KV data={c.sources_by_kind} /></div></Card>
        <Card title="Sources by authority"><div className="wmi-pad"><KV data={c.sources_by_authority} /></div></Card>
        <Card title="Sources by access status" foot="blocked / unchecked: seen only through a search result (the page refused the automated reader); their claims are marked needs-check.">
          <div className="wmi-pad"><KV data={c.sources_by_access} /></div></Card>
        <Card title="Weekly change checks"><div className="wmi-pad"><KV data={c.sources_refresh} /></div></Card>
      </div>
      <Card title="Topic gaps" foot={c.independence_note}>
        <div className="wmi-pad">
          {(c.taxonomy?.categories || []).map((cat: Any) => {
            const gaps = (cat.topics || []).filter((t: Any) => !t.covered);
            return gaps.length ? <p key={cat.category} className="wmi-p"><b>{cat.label}:</b> {gaps.map((t: Any) => t.label).join("; ")}</p> : null;
          })}
        </div>
      </Card>
      <Card title="Videos">
        <div className="wmi-pad"><KV data={{ total: v.total, channels: v.channels, with_transcript: v.with_transcript, metadata_only: v.metadata_only,
          extracted: v.extracted, frames_inspected: v.frames_inspected }} /></div>
      </Card>
      <Card title="Market datasets" foot="Delta India only. 'Liquid from' is where analyses start (quality.py).">
        <div className="wmi-scroll">
          <table className="wmi-table">
            <thead><tr><th className="l">Dataset</th><th>Rows</th><th className="l">From</th><th className="l">To</th><th>Missing</th><th>Single-price</th><th>Zero volume</th><th className="l">Liquid from</th><th className="l">Units</th></tr></thead>
            <tbody>
              {(c.datasets || []).map((d: Any) => (
                <tr key={d._id}>
                  <td className="l">{d._id}</td><td>{num(d.rows, 0)}</td><td className="l">{ist(d.start, false)}</td><td className="l">{ist(d.end)}</td>
                  <td>{num(d.missing_bars, 0)}</td><td>{d.flat_bars != null ? num(d.flat_bars, 0) : "—"}</td>
                  <td>{d.zero_volume_bars != null ? num(d.zero_volume_bars, 0) : "—"}</td>
                  <td className="l">{d.liquid_from ? ist(d.liquid_from, false) : "—"}</td><td className="l wmi-note">{d.units}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </Status>
  );
}

// ======================================================================================= M. Jobs & settings
export function JobsTab({ writeKey, setKey }: { writeKey: string; setKey: (k: string, remember: boolean) => void }) {
  const [draft, setDraft] = useState("");
  const [remember, setRemember] = useState(false);
  const [state, setState] = useState<string>("");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const st = useLoad(() => wmiGet("/settings/view"));
  const jobs = useLoad(() => wmiGet(`/jobs/list?limit=150${state ? `&state=${state}` : ""}`), [state]);
  const audit = useLoad(() => wmiGet("/audit/recent?limit=60"));
  const write = async (fn: () => Promise<Any>, ok: string) => {
    setErr(null);
    setMsg(null);
    if (!writeKey) {
      setErr("Enter the module's write key first.");
      return;
    }
    try {
      const r = await fn();
      setMsg(r?.note || ok);
      jobs.reload();
      st.reload();
      audit.reload();
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    }
  };
  const s = st.data || {};
  return (
    <>
      <Card title="Write key" foot="Reads are open; every write needs the module's write key. It is kept in this tab's memory (or this browser session, if you tick the box) and is sent only as the X-WMI-Key header to this app's own backend. Too many wrong keys lock writes for 15 minutes.">
        <div className="wmi-pad wmi-row">
          <input className="wmi-input" type="password" autoComplete="off" value={draft} onChange={(e) => setDraft(e.target.value)} placeholder={writeKey ? "a key is entered" : "write key"} />
          <label className="wmi-row wmi-muted"><input type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} /> keep for this browser session</label>
          <button className="wmi-btn on" onClick={() => { setKey(draft.trim(), remember); setDraft(""); setMsg("Key entered for this tab."); }} disabled={!draft.trim()}>Use key</button>
          {writeKey && <button className="wmi-btn" onClick={() => { setKey("", false); setMsg("Key forgotten."); }}>Forget key</button>}
          <Badge tone={writeKey ? "on" : "muted"}>{writeKey ? "key entered" : "no key"}</Badge>
          <Badge tone={s.write_key_set ? "soft" : "loss"}>{s.write_key_set ? "server key set" : "server key not set up"}</Badge>
        </div>
      </Card>
      {(msg || err) && <div className={err ? "wmi-err" : "wmi-muted wmi-pad"}>{err || msg}</div>}
      <div className="wmi-grid2">
        <Card title="Collection" foot="OFF stops the worker's scheduled collection and its job runs within a minute; everything stored stays readable.">
          <div className="wmi-pad wmi-stack">
            <div>Collection is <Badge tone={s.collection_on ? "on" : "muted"}>{s.collection_on ? "ON" : "OFF"}</Badge></div>
            <div className="wmi-row">
              <button className="wmi-btn" onClick={() => write(() => wmiPost("/settings/collection", { on: !s.collection_on }, writeKey), "Collection switched.")}>
                Switch collection {s.collection_on ? "OFF" : "ON"}</button>
            </div>
            <div className="wmi-muted">Worker: {s.worker?.state || "not seen"} · {ago(s.worker?.age_s)} · {s.worker?.note}</div>
            <div className="wmi-muted">AI wording: {s.ai?.configured ? "configured" : "no key on the server"} · today ${num(s.ai?.spent_today_usd, 4)} of ${num(s.ai?.daily_budget_usd, 2)} · {s.ai?.model}</div>
            <div className="wmi-muted">{s.isolation}</div>
          </div>
        </Card>
        <Schedules s={s} save={(sch) => write(() => wmiPost("/settings/schedules", { schedules: sch }, writeKey), "Schedules saved.")} />
      </div>
      <Requests write={write} writeKey={writeKey} />
      <Card title="Jobs" right={<Seg value={state} onChange={setState} options={[["", "All"], ["queued", "Queued"], ["processing", "Running"], ["completed", "Done"], ["partial", "Partial"], ["blocked", "Blocked"], ["failed", "Failed"], ["paused", "Paused"]]} />}
        foot="Jobs survive restarts: a job whose worker stops is taken over from its checkpoint when its lease runs out. Scheduled jobs run once per time slot.">
        <Status loading={jobs.loading} error={jobs.error} empty={!jobs.data?.jobs?.length && "No job."}>
          <div className="wmi-scroll">
            <table className="wmi-table">
              <thead><tr><th className="l">Kind</th><th className="l">State</th><th className="l">Progress</th><th>Tries</th><th className="l">Created</th><th className="l">Outcome</th><th className="l">Actions</th></tr></thead>
              <tbody>
                {(jobs.data?.jobs || []).map((j: Any) => (
                  <tr key={j._id}>
                    <td className="l">{j.kind}<div className="wmi-s">{j.created_by}</div></td>
                    <td className="l"><Badge tone={JOB_TONE[j.state] ?? ""}>{j.state}</Badge></td>
                    <td className="l wmi-note">{j.progress?.done ?? 0}{j.progress?.total ? ` / ${j.progress.total}` : ""} {j.progress?.note}</td>
                    <td>{j.attempts}</td>
                    <td className="l">{ist(j.created_at)}</td>
                    <td className="l wmi-note">{j.blocked_reason || j.error || (j.result ? JSON.stringify(j.result).slice(0, 220) : "—")}</td>
                    <td className="l">
                      {["queued", "discovered"].includes(j.state) && <button className="wmi-btn" onClick={() => write(() => wmiPost(`/jobs/${j._id}/pause`, {}, writeKey), "Paused.")}>Pause</button>}
                      {j.state === "paused" && <button className="wmi-btn" onClick={() => write(() => wmiPost(`/jobs/${j._id}/resume`, {}, writeKey), "Resumed.")}>Resume</button>}
                      {["queued", "paused", "processing", "discovered"].includes(j.state) && <button className="wmi-btn danger" onClick={() => write(() => wmiPost(`/jobs/${j._id}/cancel`, {}, writeKey), "Cancel requested.")}>Cancel</button>}
                      {["failed", "blocked", "cancelled", "partial"].includes(j.state) && <button className="wmi-btn" onClick={() => write(() => wmiPost(`/jobs/${j._id}/retry`, {}, writeKey), "Queued again.")}>Retry</button>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Status>
      </Card>
      <Card title="Audit log (writes)">
        <Status loading={audit.loading} error={audit.error} empty={!audit.data?.audit?.length && "No write yet."}>
          <div className="wmi-scroll">
            <table className="wmi-table">
              <thead><tr><th className="l">When</th><th className="l">Who</th><th className="l">Action</th><th className="l">Target</th></tr></thead>
              <tbody>
                {(audit.data?.audit || []).map((a: Any, i: number) => (
                  <tr key={i}><td className="l">{ist(a.t)}</td><td className="l">{a.actor}</td><td className="l">{a.action}</td><td className="l wmi-code">{a.target}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        </Status>
      </Card>
    </>
  );
}

function Schedules({ s, save }: { s: Any; save: (sch: Record<string, number>) => void }) {
  const cur: Record<string, number> = s.schedules || {};
  const [edit, setEdit] = useState<Record<string, string>>({});
  const changed = useMemo(() => Object.fromEntries(Object.entries(edit).filter(([k, v]) => v !== "" && Number(v) !== cur[k])
    .map(([k, v]) => [k, Number(v)])), [edit, cur]);
  return (
    <Card title="Schedules (seconds between runs; 0 = off)">
      <div className="wmi-pad wmi-stack">
        {Object.entries(cur).map(([k, v]) => (
          <label key={k} className="wmi-row"><span className="wmi-rule-k" style={{ minWidth: 150 }}>{k}</span>
            <input className="wmi-input" style={{ flex: "0 1 140px" }} inputMode="numeric" value={edit[k] ?? String(v)}
              onChange={(e) => setEdit({ ...edit, [k]: e.target.value.replace(/[^0-9]/g, "") })} />
          </label>
        ))}
        <div className="wmi-row"><button className="wmi-btn" disabled={!Object.keys(changed).length} onClick={() => save(changed)}>Save schedules</button></div>
      </div>
    </Card>
  );
}

function Requests({ write, writeKey }: { write: (fn: () => Promise<Any>, ok: string) => void; writeKey: string }) {
  const [url, setUrl] = useState("");
  const [yt, setYt] = useState("");
  const [vid, setVid] = useState("");
  const [text, setText] = useState("");
  const [lang, setLang] = useState("en");
  return (
    <Card title="Request research" foot="A source URL is checked (public web only: no internal, private or metadata addresses) and fetched by the worker, with its versions kept. A YouTube URL stores metadata only: this server cannot download other people's captions, so a transcript is pasted here. Search queries need a YouTube Data API key, which is not configured.">
      <div className="wmi-pad wmi-stack">
        <form className="wmi-row" onSubmit={(e) => { e.preventDefault(); write(() => wmiPost("/jobs", { kind: "source_import", url: url.trim() }, writeKey), "Source import queued."); }}>
          <input className="wmi-input" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://… (a web page or PDF to import)" maxLength={2048} />
          <button className="wmi-btn" type="submit" disabled={!url.trim()}>Import source</button>
        </form>
        <form className="wmi-row" onSubmit={(e) => { e.preventDefault(); write(() => wmiPost("/jobs", { kind: "youtube_import", url: yt.trim() }, writeKey), "YouTube import queued."); }}>
          <input className="wmi-input" value={yt} onChange={(e) => setYt(e.target.value)} placeholder="https://www.youtube.com/watch?v=… (a video, playlist or /channel/UC… URL)" maxLength={500} />
          <button className="wmi-btn" type="submit" disabled={!yt.trim()}>Import video</button>
        </form>
        <div className="wmi-stack">
          <div className="wmi-row">
            <input className="wmi-input" value={vid} onChange={(e) => setVid(e.target.value)} placeholder="video id, e.g. yt.niZe_NiMkBQ" maxLength={40} />
            <select className="wmi-select" value={lang} onChange={(e) => setLang(e.target.value)} aria-label="transcript language">
              <option value="en">English</option><option value="hi">Hindi</option><option value="other">Other</option>
            </select>
          </div>
          <textarea className="wmi-textarea" value={text} onChange={(e) => setText(e.target.value)} maxLength={200000}
            placeholder={"Paste a transcript: WebVTT, SRT or [mm:ss] lines. It is stored as user-supplied and unverified."} />
          <div className="wmi-row">
            <button className="wmi-btn" disabled={!vid.trim() || !text.trim()} onClick={() => write(() => wmiPost("/jobs", { kind: "transcript_import", video_id: vid.trim(), text, lang, note: "pasted on the page" }, writeKey), "Transcript import queued.")}>Attach transcript</button>
          </div>
        </div>
        <div className="wmi-row">
          {(["analyses_run", "candles_update", "funding_update", "instrument_meta", "market_snapshot", "source_refresh"] as const).map((k) => (
            <button key={k} className="wmi-btn" onClick={() => write(() => wmiPost("/jobs", { kind: k }, writeKey), `${k} queued.`)}>Run {k.replace(/_/g, " ")}</button>
          ))}
        </div>
        <p className="wmi-muted">Transcript kinds shown on videos: {Object.values(TRANSCRIPT_LABEL).join(", ")}.</p>
      </div>
    </Card>
  );
}
