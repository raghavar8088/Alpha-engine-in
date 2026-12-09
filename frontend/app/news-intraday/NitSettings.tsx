"use client";
// News-Based Intraday Trading -> Strategy Settings: each strategy's paper risk limits, entry gates and rule parameters.
// A save writes a NEW version (the old ones are kept, with who and when); it applies to entries decided after it, and an
// open position keeps the stop, target and size it opened with. The server validates every value and refuses anything
// that would widen a mandatory limit (leverage above 5x, an entry after 14:30, no side left to trade...).
import { useMemo, useState } from "react";
import { type Any, catWord, getSettings, getSettingsHistory, inr, saveSettings, setPauseEntries, tIST, usePoll } from "../../lib/newsIntraday";
import { Empty, ErrorLine, Pill, Th } from "./NitBits";

type Section = "params" | "risk" | "gates";
type Draft = { enabled: boolean; params: Record<string, Any>; risk: Record<string, Any>; gates: Record<string, Any> };

const WORD: Record<string, string> = {
  // risk
  risk_per_trade_pct: "Risk per trade (% of equity)", daily_loss_pct: "Daily loss limit (% of the day’s opening equity)",
  max_open: "Maximum open positions", max_trades_day: "Maximum trades a day", max_position_pct: "Maximum position value (% of equity)",
  max_open_risk_pct: "Maximum combined open risk (% of equity)", loss_streak: "Losses in a row before a cooldown",
  cooldown_min: "Cooldown after the losing streak (minutes)", min_rr: "Minimum reward-to-risk after costs",
  leverage: "Leverage (above 1x only when Angel’s margin calculator confirms it for the stock)",
  liquidity_pct: "Largest order as % of the stock’s average 5-minute volume", max_entries_per_event: "Entries per news event",
  breakeven_r: "Stop to break-even once the trade has run (R; 0 = off)", trail_r: "Trailing stop starts at (R; 0 = off)",
  trail_atr: "Trailing distance (ATR of 5-minute bars)",
  // gates
  min_news_score: "Minimum news impact score", min_tech_score: "Minimum technical confirmation score",
  min_turnover_cr: "Minimum average traded value (Rs crore a day)", max_spread_bp: "Maximum spread at the fill (basis points)",
  circuit_buffer_pct: "Keep this far from the price band (%)", overnight_entry_until: "Overnight news: last entry time",
  intraday_window_min: "News validity for in-session news (minutes)", max_move_from_open_pct: "Over-extended beyond this move from the open (%)",
  stop_buffer_atr: "Stop buffer beyond the structure (ATR)", target_r: "Target (R)",
  entry_start: "Entry window opens", entry_end: "Entry window closes", allow_long: "Long trades allowed", allow_short: "Short trades allowed",
  allowed_categories: "News categories this strategy trades",
  // strategy parameters
  min_news: "Minimum news score for this setup", rsi_min: "RSI at least", rsi_max: "RSI at most", rvol_min: "Minimum relative volume",
  max_ext_atr: "Maximum distance past the level (ATR)", max_age_min: "News validity period (minutes)", body_min: "Minimum candle body (share of its range)",
  impulse_atr: "Impulse candle at least (ATR)", impulse_rvol: "Impulse relative volume at least", touch_atr: "Pullback touch zone (ATR)",
  pullback_vol_ratio: "Pullback volume at most (× impulse)", max_bars_after_impulse: "Pullback within (bars)",
  min_order_pct_revenue: "Order size at least (% of yearly revenue)", consol_bars: "Consolidation length (bars)",
  consol_max_atr: "Consolidation range at most (ATR)", top_n: "Stocks taken from the ranking", gap_min_pct: "Gap at least (%)",
  gap_max_pct: "Gap at most (%)",
};
const SECTION_WORD: Record<Section, string> = { risk: "Risk limits", gates: "Entry gates", params: "Setup rules" };

export default function NitSettings({ onChanged }: { onChanged: () => void }) {
  const st = usePoll(() => getSettings(), 0, []);
  const strategies = (st.data?.strategies ?? []) as Any[];
  const [sid, setSid] = useState<string>("");
  const cur: Any = strategies.find((s) => s.strategy_id === sid) ?? strategies[0];

  return (
    <>
      <section className="panel">
        <div className="head">
          <div>
            <h2>Strategy settings <span className="tag">versioned · applied to new entries only</span></h2>
            <p>
              Each strategy has its own fixed Rs 10,00,000 paper account. A save writes a new version; entries decided after it use the
              new values, and a position already open keeps the stop, target and size it opened with. The server checks every value and
              refuses one that would loosen a mandatory limit.
            </p>
          </div>
          {st.data && <ModulePause paused={!!st.data.module?.pause_entries} version={st.data.module?.version} onDone={() => { void st.reload(); onChanged(); }} />}
        </div>
        <ErrorLine error={st.error} onRetry={st.reload} />
        {!st.data ? <Empty>{st.error ? "Could not load the settings." : "Loading…"}</Empty> : <>
          <div className="filters" role="tablist" aria-label="Strategy">
            {strategies.map((s) => (
              <button key={s.strategy_id} type="button" role="tab" aria-selected={cur?.strategy_id === s.strategy_id}
                className={`btn${cur?.strategy_id === s.strategy_id ? " primary" : ""}`} onClick={() => setSid(s.strategy_id)}>
                {s.strategy_id}{s.enabled ? "" : " (OFF)"}
              </button>
            ))}
          </div>
          {cur && <StrategyForm key={`${cur.strategy_id}:${cur.version}`} s={cur} meta={st.data} onSaved={() => { void st.reload(); onChanged(); }} />}
          <ul className="note" style={{ margin: 0, paddingLeft: 32 }}>{((st.data.notes ?? []) as string[]).map((n, i) => <li key={i}>{n}</li>)}</ul>
        </>}
      </section>
      {cur && <History sid={cur.strategy_id} version={cur.version} />}
    </>
  );
}

function ModulePause({ paused, version, onDone }: { paused: boolean; version?: number; onDone: () => void }) {
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const flip = async () => {
    if (!paused && !window.confirm("Pause NEW entries for all eight strategies? Open positions keep their stops, targets and the 15:05 square-off.")) return;
    setBusy(true);
    setMsg(null);
    try {
      await setPauseEntries(!paused);
      onDone();
    } catch (e) {
      setMsg(e instanceof Error ? e.message : "error");
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="ctrl">
      <Pill cls={paused ? "warn" : "on"}>{paused ? "NEW ENTRIES PAUSED" : "NEW ENTRIES ALLOWED"}</Pill>
      <button type="button" className="btn" disabled={busy} onClick={() => { void flip(); }}>{paused ? "Allow new entries" : "Pause new entries"}</button>
      <small className="muted">{`module settings version ${version ?? "—"}`}</small>
      {msg && <span className="down" style={{ fontSize: 12 }}>{msg}</span>}
    </div>
  );
}

function StrategyForm({ s, meta, onSaved }: { s: Any; meta: Any; onSaved: () => void }) {
  const base: Draft = useMemo(() => ({ enabled: !!s.enabled, params: { ...(s.params ?? {}) }, risk: { ...(s.risk ?? {}) }, gates: { ...(s.gates ?? {}) } }), [s]);
  const [draft, setDraft] = useState<Draft>(base);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const ranges = (meta.ranges ?? {}) as Record<string, [number, number]>;
  const timeKeys = (meta.time_keys ?? {}) as Record<string, [string, string]>;
  const boolKeys = new Set((meta.bool_keys ?? []) as string[]);
  const listKeys = new Set((meta.list_keys ?? []) as string[]);
  const categories = (meta.categories ?? []) as string[];
  const defaults = s.defaults ?? {};

  const changes = useMemo(() => {
    const out: Record<string, Any> = {};
    if (draft.enabled !== base.enabled) out.enabled = draft.enabled;
    (["params", "risk", "gates"] as Section[]).forEach((sec) => {
      const diff: Record<string, Any> = {};
      Object.keys(draft[sec]).forEach((k) => {
        const a = draft[sec][k];
        const b = base[sec][k];
        if (JSON.stringify(a) !== JSON.stringify(b)) diff[k] = a;
      });
      if (Object.keys(diff).length) out[sec] = diff;
    });
    return out;
  }, [draft, base]);
  const dirty = Object.keys(changes).length > 0;
  const nChanges = (changes.enabled !== undefined ? 1 : 0)
    + (["params", "risk", "gates"] as Section[]).reduce((n, sec) => n + Object.keys(changes[sec] ?? {}).length, 0);

  const setVal = (sec: Section, k: string, v: Any) => setDraft((d) => ({ ...d, [sec]: { ...d[sec], [k]: v } }));
  const save = async () => {
    if (changes.enabled === false && !window.confirm(`Switch ${s.strategy_id} OFF? It stops taking new paper entries; open positions are still managed.`)) return;
    setBusy(true);
    setMsg(null);
    try {
      const r = await saveSettings(s.strategy_id, changes, note.trim());
      setMsg({ ok: true, text: `Saved as version ${r.version}. It applies to entries decided from now on.` });
      setNote("");
      onSaved();
    } catch (e) {
      setMsg({ ok: false, text: `Not saved: ${e instanceof Error ? e.message : "error"}` });
    } finally {
      setBusy(false);
    }
  };

  const field = (sec: Section, k: string) => {
    const v = draft[sec][k];
    const dv = (defaults[sec] ?? {})[k];
    const changed = JSON.stringify(v) !== JSON.stringify(base[sec][k]);
    const label = WORD[k] ?? k.replaceAll("_", " ");
    if (listKeys.has(k)) {
      const all = v === null || v === undefined;
      const set = new Set<string>(all ? categories : (v as string[]));
      const toggle = (c: string) => {
        const next = new Set(set);
        if (next.has(c)) next.delete(c); else next.add(c);
        if (next.size === 0) return;          // at least one category: "none" would be the strategy switched off
        setVal(sec, k, next.size === categories.length ? null : [...next].sort());
      };
      return (
        <div key={k} className={`field wide${changed ? " changed" : ""}`}>
          <span className="flabel">{label}</span>
          <label className="inline"><input type="checkbox" checked={all} disabled={all} onChange={() => setVal(sec, k, null)} /> All categories (untick single categories below to narrow)</label>
          <div className="cats">{categories.map((c) => (
            <label key={c} className="inline"><input type="checkbox" checked={set.has(c)} onChange={() => toggle(c)} /> {catWord(c)}</label>
          ))}</div>
          <small>{all ? "Trades every category its rules accept." : `${set.size} of ${categories.length} categories; the rest show as NOT APPLICABLE.`}</small>
        </div>
      );
    }
    if (boolKeys.has(k)) {
      const allowed = k === "allow_long" ? (s.sides ?? []).includes("LONG") : k === "allow_short" ? (s.sides ?? []).includes("SHORT") : true;
      return (
        <div key={k} className={`field${changed ? " changed" : ""}`}>
          <span className="flabel">{label}</span>
          <label className="inline"><input type="checkbox" checked={!!v} disabled={!allowed} onChange={(e) => setVal(sec, k, e.target.checked)} /> {allowed ? (v ? "yes" : "no") : "this strategy never trades this side"}</label>
        </div>
      );
    }
    if (timeKeys[k]) {
      const [lo, hi] = timeKeys[k];
      return (
        <label key={k} className={`field${changed ? " changed" : ""}`}>
          <span className="flabel">{label}</span>
          <input type="time" min={lo} max={hi} step={300} value={String(v ?? "")} onChange={(e) => setVal(sec, k, e.target.value)} />
          <small>{`${lo}-${hi} IST · default ${dv ?? "—"}`}</small>
        </label>
      );
    }
    const r = ranges[k];
    return (
      <label key={k} className={`field${changed ? " changed" : ""}`}>
        <span className="flabel">{label}</span>
        <input type="number" value={v ?? ""} min={r?.[0]} max={r?.[1]} step="any"
          onChange={(e) => setVal(sec, k, e.target.value === "" ? "" : Number(e.target.value))} />
        <small>{r ? `${r[0]} to ${r[1]}` : ""}{dv !== undefined ? ` · default ${dv}` : ""}</small>
      </label>
    );
  };

  return (
    <div className="body">
      <div className="grid2" style={{ marginBottom: 6 }}>
        <dl className="kv">
          <dt>Strategy</dt><dd><strong>{s.strategy_id}</strong> {s.name}</dd>
          <dt>Rules</dt><dd>{s.summary}</dd>
          <dt>Trades</dt><dd>{(s.sides ?? []).join(" and ")}{(s.sides ?? []).includes("SHORT") ? " (shorts only in stocks that allow intraday short selling)" : ""}</dd>
          <dt>Rule version</dt><dd>{s.rule_version} · the stop-loss method, target method and timeframe are part of the rules; a change to them is a new rule version</dd>
        </dl>
        <dl className="kv">
          <dt>Paper capital</dt><dd>{inr(1000000)} (fixed, its own account)</dd>
          <dt>Settings version</dt><dd>{`${s.version ?? "—"} · ${tIST(s.created_at)} IST · ${s.created_by ?? "—"}`}</dd>
          {s.note && <><dt>Note</dt><dd>{s.note}</dd></>}
          <dt>Status</dt><dd>
            <label className="inline"><input type="checkbox" checked={draft.enabled} onChange={(e) => setDraft((d) => ({ ...d, enabled: e.target.checked }))} /> {draft.enabled ? "ON - takes new paper entries" : "OFF - takes no new entries"}</label>
          </dd>
        </dl>
      </div>
      {(["risk", "gates", "params"] as Section[]).map((sec) => (
        <div key={sec}>
          <div className="section-title">{SECTION_WORD[sec]}</div>
          {Object.keys(draft[sec]).length === 0 ? <Empty>None.</Empty> : <div className="fields">{Object.keys(draft[sec]).map((k) => field(sec, k))}</div>}
        </div>
      ))}
      <div className="savebar">
        <label style={{ flex: "1 1 320px" }}>
          <span className="flabel">Note for this version (optional)</span>
          <input value={note} maxLength={300} onChange={(e) => setNote(e.target.value)} placeholder="Why the change" style={{ width: "100%" }} />
        </label>
        <button type="button" className="btn" disabled={!dirty || busy} onClick={() => { setDraft(base); setMsg(null); }}>Undo changes</button>
        <button type="button" className="btn primary" disabled={!dirty || busy} onClick={() => { void save(); }}>{busy ? "Saving…" : dirty ? `Save as a new version (${nChanges} change${nChanges === 1 ? "" : "s"})` : "No changes"}</button>
      </div>
      {msg && <p className={msg.ok ? "up" : "down"} style={{ fontSize: 12.5 }} role="status">{msg.text}</p>}
    </div>
  );
}

function History({ sid, version }: { sid: string; version?: number }) {
  const h = usePoll(() => getSettingsHistory(sid), 0, [sid, version]);
  const items = (h.data?.items ?? []) as Any[];
  const diff = (a: Any, b: Any) => {
    if (!b) return [a.version === 1 ? "first version (the defaults)" : "older versions are not listed"];
    const out: string[] = [];
    if (!!a.enabled !== !!b.enabled) out.push(a.enabled ? "switched ON" : "switched OFF");
    (["risk", "gates", "params"] as Section[]).forEach((sec) => {
      Object.keys({ ...(a[sec] ?? {}), ...(b[sec] ?? {}) }).forEach((k) => {
        const x = (a[sec] ?? {})[k];
        const y = (b[sec] ?? {})[k];
        if (JSON.stringify(x) !== JSON.stringify(y)) {
          const show = (v: Any) => (v === null || v === undefined ? "all" : Array.isArray(v) ? v.map(catWord).join(", ") : String(v));
          out.push(`${WORD[k] ?? k}: ${show(y)} → ${show(x)}`);
        }
      });
    });
    return out.length ? out : ["no value changed"];
  };
  return (
    <section className="panel">
      <div className="head"><div><h2>{`Version history · ${sid}`}</h2><p>Every saved version is kept. The newest is in force for new entries.</p></div></div>
      <ErrorLine error={h.error} onRetry={h.reload} />
      {!items.length ? <Empty>{h.data ? "No saved version yet." : "Loading…"}</Empty> : (
        <div className="scroll">
          <table>
            <thead><tr><Th>Version</Th><Th className="l">Saved (IST)</Th><Th className="l">By</Th><Th className="l">What changed</Th><Th className="l">Note</Th></tr></thead>
            <tbody>{items.map((v, i) => (
              <tr key={v._id}>
                <td className="mono">{v.version}{i === 0 && <small>in force</small>}</td>
                <td className="l mono">{tIST(v.created_at)}</td>
                <td className="l">{v.created_by ?? "—"}</td>
                <td className="l wrap">{diff(v, items[i + 1]).join(" · ")}</td>
                <td className="l wrap">{v.note || "—"}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      )}
    </section>
  );
}
