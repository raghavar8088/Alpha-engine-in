"use client";
// News-Based Intraday Trading -> System Health: is the news arriving, is the market data fresh, is the engine alive,
// and did anything fail. It keeps "the feed is working and nothing qualified" apart from "the feed is not working".
import {
  type Any, type Overview, MODULE_STATE_WORD, ago, catWord, getHealth, hmIST, num, secondsAgo, tIST, usePoll,
} from "../../lib/newsIntraday";
import { Empty, ErrorLine, Pill, Stat, Th } from "./NitBits";
import { type Health, engineHealth, feedHealth, marketHours, streamHealth } from "./nitHealthWords";

const pillCls = (h: Health) => (h.cls === "ok" ? "on" : h.cls === "bad" ? "bad" : h.cls === "warn" ? "warn" : "st-mute");
const SCHEDULE_WORD: Record<string, string> = {
  overnight_collect: "Overnight news set frozen for the open", universe: "Stock universe read", premarket: "Pre-market figures for overnight news",
  monitor: "Monitoring starts", first_scans: "First 5-minute scans", or_complete: "Opening range complete", reassess: "Overnight news reassessed",
  ranking: "Ranking", entry_cutoff: "No new entries after", squareoff_start: "Square-off of every open position",
  squareoff_deadline: "Square-off deadline (later = failed exit)", monitor_end: "Monitoring ends (market close)", report: "Daily report",
};

function HealthCard({ title, h }: { title: string; h: Health }) {
  return (
    <div className="stat">
      <span className="stat-label">{title}</span>
      <strong className="stat-value"><Pill cls={pillCls(h)}>{h.word}</Pill></strong>
      <small>{h.detail}</small>
    </div>
  );
}

export default function NitHealth({ ov }: { ov: Overview | null }) {
  const hp = usePoll(() => getHealth(), 20000, []);
  const h: Any = hp.data ?? {};
  const eng: Any = h.engine ?? {};
  const col: Any = eng.collector?.stats ?? ov?.collector ?? {};
  const nf: Any = eng.newsflow ?? {};
  const ai: Any = eng.ai ?? ov?.ai ?? {};
  const data: Any = eng.data ?? ov?.data ?? {};
  const fr: Any = h.freshness ?? {};
  const byStatus: Record<string, number> = h.events_by_status_today ?? {};
  const errors = ((eng.errors ?? []) as Any[]).slice().reverse();
  const lease: Any = h.lease ?? {};
  const barAge = typeof fr.last_bar_t === "number" ? (Date.now() / 1000 - fr.last_bar_t - 300) : null;  // seconds since the bar closed
  const markAge = secondsAgo(fr.last_mark_at);

  if (hp.data && !h.store) {
    return (
      <section className="panel"><div className="head"><div><h2>System health</h2></div></div>
        <Empty>{h.enabled === false ? "The module is switched off in this server’s configuration." : "The module’s database (FACTORY_MONGO_URL) is not configured on this server, so the engine does not run here."}</Empty>
      </section>
    );
  }
  return (
    <>
      <section className="panel">
        <div className="head">
          <div>
            <h2>System health <span className="tag">refreshed every 20 s</span></h2>
            <p>
              “No qualifying news” and “no news feed” are different things: the news feed card says which one it is. Every number here
              comes from this module’s own engine; the shared Angel stream and the NSE session are read, never changed.
            </p>
          </div>
          <Pill cls={h.module_state === "active" ? "on" : h.module_state === "stopping" ? "warn" : "st-mute"}>
            {`MODULE ${MODULE_STATE_WORD[h.module_state] ?? h.module_state ?? "—"}`}
          </Pill>
        </div>
        <ErrorLine error={hp.error} onRetry={hp.reload} />
        <div className="body">
          <div className="stats">
            <HealthCard title="Engine" h={engineHealth(ov)} />
            <HealthCard title="News feed (NSE announcements)" h={feedHealth(ov)} />
            <HealthCard title="Market data (shared Angel stream)" h={streamHealth(ov)} />
            <div className="stat">
              <span className="stat-label">Paper trading only</span>
              <strong className="stat-value"><Pill cls="brand">{h.paper_only === false ? "CHECK" : "NO BROKER ORDERS"}</Pill></strong>
              <small>The module has no order client: it never calls a broker order API.</small>
            </div>
          </div>
        </div>
      </section>

      <div className="grid2">
        <section className="panel">
          <div className="head"><div><h2>News collector</h2><p>The app’s shared NSE session, polled by this module’s engine.</p></div></div>
          <div className="body">
            <dl className="kv">
              <dt>Last good read</dt><dd>{col.last_ok_at ? `${tIST(col.last_ok_at)} IST (${ago(col.last_ok_at)})` : "never"}</dd>
              <dt>Last attempt</dt><dd>{col.last_poll_at ? `${tIST(col.last_poll_at)} IST` : "—"}</dd>
              <dt>Reads</dt><dd>{`${num(col.polls, 0)} · ${num(col.ok, 0)} good · ${num(col.failed, 0)} failed`}</dd>
              <dt>Interval</dt><dd>{`every ${num(col.interval_s, 0)} s${col.backoff_s ? ` · backing off ${num(col.backoff_s, 0)} s after errors` : ""}${typeof col.next_in_s === "number" ? ` · next in ${Math.max(0, Math.round(col.next_in_s))} s` : ""}`}</dd>
              <dt>New announcements</dt><dd>{`${num(col.new, 0)} since the engine started · ${num(col.items_last_poll, 0)} in the last read`}</dd>
              <dt>Also read (read-only)</dt><dd>{`${num(col.market_events_read, 0)} from the app’s event classifier store`}</dd>
              <dt>Last announcement</dt><dd>{h.last_announcement ? `${tIST(h.last_announcement.first_received_at)} IST · ${h.last_announcement.symbol} · ${String(h.last_announcement.headline ?? "").slice(0, 90)}` : "none stored yet"}</dd>
              <dt>Announcements</dt><dd>{`${num(h.counts?.announcements_today, 0)} today · ${num(h.counts?.announcements_24h, 0)} in 24 hours`}</dd>
              <dt>Last error</dt><dd className={col.last_error ? "down" : ""}>{col.last_error ? String(col.last_error).slice(0, 240) : "none"}</dd>
            </dl>
          </div>
        </section>

        <section className="panel">
          <div className="head"><div><h2>Classifier</h2><p>Deterministic rules first; the AI helper only reads a filing the rules cannot, and only its validated figures are kept.</p></div></div>
          <div className="body">
            <dl className="kv">
              <dt>Processed</dt><dd>{`${num(nf.processed, 0)} · classified ${num(nf.classified, 0)} · no rule matched ${num(nf.unclassified, 0)}`}</dd>
              <dt>Duplicates</dt><dd>{`${num(nf.duplicates, 0)} (repeats of an announcement already held: never corroboration)`}</dd>
              <dt>Candidates</dt><dd>{`${num(nf.candidates, 0)} since the engine started · ${num(h.counts?.candidates_today, 0)} today`}</dd>
              <dt>Corrections / withdrawals</dt><dd>{`${num(nf.corrections, 0)} / ${num(nf.withdrawals, 0)}`}</dd>
              <dt>Processing time</dt><dd>{nf.latency_median_s !== undefined ? `median ${num(nf.latency_median_s, 2)} s · 90th percentile ${num(nf.latency_p90_s, 2)} s` : "—"}</dd>
              <dt>Financial figures read</dt><dd>{`${num(nf.fund_fetches, 0)}${nf.fund_day ? ` (${nf.fund_day})` : ""}`}</dd>
              <dt>Classifier errors</dt><dd className={nf.errors ? "down" : ""}>{`${num(nf.errors ?? 0, 0)}${nf.last_error ? ` · last: ${String(nf.last_error).slice(0, 160)}` : ""}`}</dd>
              <dt>Today by status</dt><dd>{Object.keys(byStatus).length ? Object.entries(byStatus).sort((a, b) => b[1] - a[1]).map(([k, v]) => `${catWord(k)} ${v}`).join(" · ") : "no announcement today"}</dd>
              <dt>Backlog</dt><dd>{`${num(byStatus.awaiting_figures ?? 0, 0)} waiting for figures`}</dd>
              <dt>AI helper</dt><dd className={ai.auth_failed ? "down" : ""}>{ai.available ? `available · ${num(ai.used_today, 0)} of ${num(ai.daily_max, 0)} calls today (daily limit) · ${num(ai.accepted, 0)} accepted · ${num(ai.discarded, 0)} discarded` : `not in use: ${ai.why ?? "not configured"}`}{ai.auth_failed ? " · the key was refused (401); the rules carry on alone" : ""}</dd>
              {ai.last_error && <><dt>AI last error</dt><dd className="down">{String(ai.last_error).slice(0, 200)}</dd></>}
            </dl>
            <p className="muted" style={{ fontSize: 11.5 }}>The AI never places, approves or sizes a trade: every decision is made by the strategy rules.</p>
          </div>
        </section>

        <section className="panel">
          <div className="head"><div><h2>Market data</h2><p>Read-only: the shared Angel stream for the streamed universe, Angel candles and quotes for other stocks.</p></div></div>
          <div className="body">
            <dl className="kv">
              <dt>Stream</dt><dd>{eng.stream?.connected === true ? `connected · ${num(eng.stream.tokens, 0)} instruments` : eng.stream?.connected === false ? (marketHours() ? "NOT connected" : "resting outside market hours") : "not loaded in the engine’s process"}</dd>
              <dt>Latest closed bar scanned</dt><dd>{typeof fr.last_bar_t === "number" ? `${hmIST(fr.last_bar_t)}-${hmIST(fr.last_bar_t + 300)} IST bar of ${fr.last_bar_symbol ?? "—"}${barAge !== null && marketHours() ? ` · closed ${Math.max(0, Math.round(barAge / 60))} min ago` : ""}` : "no bar scanned today"}</dd>
              <dt>Latest scan</dt><dd>{fr.last_eval_at ? `${tIST(fr.last_eval_at)} IST` : "—"}</dd>
              <dt>Latest quote on a position</dt><dd className={markAge !== null && markAge > 120 && marketHours() ? "down" : ""}>{fr.last_mark_at ? `${tIST(fr.last_mark_at)} IST · ${fr.last_mark_symbol ?? ""} (${ago(fr.last_mark_at)})` : "no open position"}</dd>
              <dt>Candles</dt><dd className={data.candle_errors ? "down" : ""}>{`${num(data.candle_calls, 0)} requests · ${num(data.candle_errors, 0)} failed${data.last_candle_error ? ` · last: ${String(data.last_candle_error).slice(0, 140)}` : ""}`}</dd>
              <dt>Quotes</dt><dd className={data.quote_errors ? "down" : ""}>{`${num(data.quote_calls, 0)} requests · ${num(data.quote_errors, 0)} failed${data.last_quote_error ? ` · last: ${String(data.last_quote_error).slice(0, 140)}` : ""}`}</dd>
              <dt>Stocks read by candles</dt><dd>{`${(eng.tier_b_watched ?? []).length} of at most ${num(h.limits?.tier_b_max, 0)}${(eng.tier_b_watched ?? []).length ? `: ${(eng.tier_b_watched as string[]).join(", ")}` : ""}`}</dd>
              <dt>Quote freshness limit</dt><dd>{`a fill needs a quote at most ${num(h.limits?.quote_max_age_s, 0)} s old; otherwise no fill (never an invented price)`}</dd>
            </dl>
          </div>
        </section>

        <section className="panel">
          <div className="head"><div><h2>Engine and database</h2><p>One leader runs the engine (a lease in the module’s own database), so two workers can never fill the same signal.</p></div></div>
          <div className="body">
            <dl className="kv">
              <dt>Heartbeat</dt><dd>{eng.at ? `${tIST(eng.at)} IST (${ago(eng.at)})` : "none"}</dd>
              <dt>Leader</dt><dd>{lease.holder ? `${lease.holder} · lease until ${tIST(lease.until)} IST` : "no lease held"}</dd>
              <dt>Cycle</dt><dd>{`${num(eng.cycle_ms, 0)} ms · last scan ${num(eng.last_scan_ms, 0)} ms at ${eng.last_scan_at ? tIST(eng.last_scan_at) : "—"}`}</dd>
              <dt>Today</dt><dd>{`${num(eng.scans_today, 0)} scans · ${num(eng.entries_today, 0)} entries · ${num(eng.pending_entries, 0)} waiting for a fill`}</dd>
              <dt>Database</dt><dd>{h.store ? `connected · indexes ${h.indexes_ready ? "ready" : "NOT ready"}` : "not configured"}</dd>
              <dt>Positions</dt><dd>{`${num(h.counts?.positions_open, 0)} open · ${num(h.counts?.positions_total, 0)} in all`}</dd>
              <dt>Failed exits</dt><dd className={h.failed_exits ? "down" : ""}>{h.failed_exits ? `${h.failed_exits} waiting to be settled after the close (their accounts take no new entries until then)` : "none"}</dd>
              <dt>Daily report</dt><dd>{h.last_report?.at ? `${tIST(h.last_report.at)} IST${h.last_report.day ? ` for ${h.last_report.day}` : ""}` : "not written yet"}</dd>
              <dt>Module state</dt><dd>{`${MODULE_STATE_WORD[h.module_state] ?? h.module_state ?? "—"}${eng.draining ? " · managing open positions only" : ""}`}</dd>
            </dl>
          </div>
        </section>
      </div>

      <section className="panel">
        <div className="head"><div><h2>Execution and engine errors</h2><p>The latest 25, newest first. An error never closes a position at a guessed price: the position stays open and is retried.</p></div></div>
        {errors.length === 0 ? <Empty>No error since the engine started.</Empty> : (
          <div className="scroll"><table>
            <thead><tr><Th className="l">Time (IST)</Th><Th className="l">Where</Th><Th className="l">Error</Th></tr></thead>
            <tbody>{errors.map((e, i) => <tr key={i}><td className="l mono">{tIST(e.at)}</td><td className="l">{e.where}</td><td className="l wrap">{e.error}</td></tr>)}</tbody>
          </table></div>
        )}
      </section>

      <div className="grid2">
        <section className="panel">
          <div className="head"><div><h2>Sources</h2><p>Exchange filings first. A publisher is connected only through a licensed feed with credentials; pages are never scraped and paywalls are never bypassed.</p></div></div>
          <div className="scroll"><table>
            <thead><tr><Th className="l">Source</Th><Th className="l">Kind</Th><Th className="l">Status</Th><Th className="l">Detail</Th></tr></thead>
            <tbody>{((h.sources ?? []) as Any[]).map((s) => (
              <tr key={s.id}>
                <td className="l"><strong>{s.name}</strong></td>
                <td className="l">{s.kind}</td>
                <td className="l"><Pill cls={String(s.status).startsWith("connected") ? "on" : String(s.status).startsWith("needs") ? "warn" : "st-mute"}>{s.status}</Pill></td>
                <td className="l wrap">{s.detail}</td>
              </tr>
            ))}</tbody>
          </table></div>
        </section>
        <section className="panel">
          <div className="head"><div><h2>Schedule (IST, trading days)</h2></div></div>
          <div className="body">
            <dl className="kv">{Object.entries((h.schedule ?? ov?.schedule ?? {}) as Record<string, string | string[]>).map(([k, v]) => (
              <span key={k} style={{ display: "contents" }}><dt className="mono">{Array.isArray(v) ? v.join(", ") : v}</dt><dd>{SCHEDULE_WORD[k] ?? catWord(k)}</dd></span>
            ))}</dl>
            <div className="stats" style={{ marginTop: 14 }}>
              <Stat label="News polling" value={`${num(h.limits?.poll_session_s, 0)} s`} sub={`in market hours · ${num(h.limits?.poll_off_hours_s, 0)} s otherwise`} />
              <Stat label="AI calls a day" value={num(h.limits?.ai_daily_max, 0)} sub="hard daily limit" />
            </div>
          </div>
        </section>
      </div>
    </>
  );
}
