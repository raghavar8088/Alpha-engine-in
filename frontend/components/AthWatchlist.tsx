"use client";

/**
 * Hand-built watchlist for the All Time High desk.
 *
 * Paste → map → curate → submit, in that order, because a pasted list is always partly
 * wrong. Somebody's list will contain a renamed scrip, a BSE-only name or a typo, and the
 * mapping step is what surfaces that BEFORE the list is committed rather than as a silent
 * absence at scan time.
 *
 * Rows that cannot be traded are shown, not filtered away, with the specific reason. "Not
 * found" and "no all-time high yet" look identical in a list that just omits them, and they
 * call for opposite responses: one is a typo to fix, the other fixes itself once the seeder
 * reaches that symbol.
 */

import { useCallback, useEffect, useMemo, useState } from "react";
import GlassPanel from "./GlassPanel";
import EmptyState from "./EmptyState";
import {
  mapAthSymbols, fetchAthWatchlist, saveAthWatchlist, enterAllAthWatchlist,
  AthMappedSymbol, AthWatchlist as AthWatchlistDoc,
} from "../lib/api";
import LongBody from "./leaderboard/LongBody";

type Row = AthMappedSymbol & { selected: boolean };

const STATUS_LABEL: Record<string, string> = {
  ok: "tradable",
  not_found: "not found",
  not_quotable: "no live quote",
  no_high: "no all-time high yet",
  too_new: "too newly listed",
  no_market_cap: "no market cap",
  below_cap: "below the floor",
};
const STATUS_TONE: Record<string, string> = {
  ok: "ok", not_found: "bad", not_quotable: "bad",
  no_high: "warn", too_new: "warn", no_market_cap: "warn", below_cap: "warn",
};

const MODES: { key: string; label: string; hint: string }[] = [
  { key: "auto", label: "Screen only", hint: "Every NSE stock above the market-cap floor. Your list is ignored." },
  { key: "manual", label: "My list only", hint: "Trade only the symbols below. The screen is switched off. This is the default once you submit a list." },
  { key: "both", label: "Screen + my list", hint: "The screen, plus anything you have added by hand." },
];

const cr = (v: number | null | undefined) =>
  v === null || v === undefined ? "—" : `₹${v.toLocaleString("en-IN")}cr`;

export default function AthWatchlist({ onSaved }: { onSaved?: () => void }) {
  const [rows, setRows] = useState<Row[]>([]);
  const [paste, setPaste] = useState("");
  const [mode, setMode] = useState("manual");
  const [enforceCap, setEnforceCap] = useState(false);
  const [enforceHistory, setEnforceHistory] = useState(true);
  const [outcome, setOutcome] = useState<{
    symbol: string; status?: string; why: string;
  }[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState<string | null>(null);
  const [loaded, setLoaded] = useState(false);

  const applyDoc = useCallback((d: AthWatchlistDoc) => {
    setMode(d.mode ?? "manual");
    setEnforceCap(d.enforce_market_cap ?? false);
    setEnforceHistory(d.enforce_history ?? true);
    // Everything already saved comes back selected — it IS the committed list.
    setRows((d.rows ?? []).map((r) => ({ ...r, selected: true })));
  }, []);

  useEffect(() => {
    fetchAthWatchlist()
      .then(applyDoc)
      .catch((e) => setError(e.message))
      .finally(() => setLoaded(true));
  }, [applyDoc]);

  const addPasted = async () => {
    if (!paste.trim()) return;
    setBusy(true); setError(null); setSaved(null);
    try {
      const res = await mapAthSymbols(paste);
      setRows((prev) => {
        const have = new Set(prev.map((r) => r.symbol));
        // New rows arrive selected when tradable and unselected when not — the common case
        // is "add these and keep the good ones", and pre-ticking a row that cannot trade
        // would put it in the committed list by default.
        const added = res.rows
          .filter((r) => !have.has(r.symbol))
          .map((r) => ({ ...r, selected: r.tradable }));
        return [...prev, ...added];
      });
      setPaste("");
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally { setBusy(false); }
  };

  const toggle = (sym: string) =>
    setRows((rs) => rs.map((r) => (r.symbol === sym ? { ...r, selected: !r.selected } : r)));
  const remove = (sym: string) => setRows((rs) => rs.filter((r) => r.symbol !== sym));

  const selected = useMemo(() => rows.filter((r) => r.selected), [rows]);
  const tradableSelected = useMemo(() => selected.filter((r) => r.tradable).length, [selected]);

  const submit = async () => {
    setBusy(true); setError(null); setSaved(null);
    try {
      const res = await saveAthWatchlist(
        selected.map((r) => r.symbol), mode, enforceCap, enforceHistory);
      applyDoc(res);
      setSaved(
        `Saved ${res.count} symbol${res.count === 1 ? "" : "s"} — ${res.tradable} tradable now` +
        (res.mode === "manual" ? ", and the desk is now trading this list."
         : res.mode === "both" ? ", trading alongside the screen."
         : ". Mode is Screen only, so the desk is NOT using this list."));
      onSaved?.();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally { setBusy(false); }
  };

  return (
    <div className="wl">
      <GlassPanel title="Add stocks by hand">
        <div className="pastebox">
          <textarea
            value={paste}
            onChange={(e) => setPaste(e.target.value)}
            placeholder={"Paste NSE symbols — commas, spaces or one per line.\n\nRELIANCE, TCS, INFY\nNSE:HDFCBANK\nSIEMENS"}
            rows={5}
            onKeyDown={(e) => {
              if ((e.metaKey || e.ctrlKey) && e.key === "Enter") addPasted();
            }}
          />
          <div className="pasteside">
            <button className="map" disabled={busy || !paste.trim()} onClick={addPasted}>
              {busy ? "Mapping…" : "Map symbols"}
            </button>
            <div className="hint">
              TradingView&rsquo;s <code>NSE:</code> prefix, a trailing <code>-EQ</code>,
              quotes and mixed case are all handled. Duplicates collapse.
              <br />⌘/Ctrl + ⏎ to map.
            </div>
          </div>
        </div>
      </GlassPanel>

      <GlassPanel title="Your list"
        note={rows.length ? `${selected.length} selected · ${tradableSelected} tradable` : undefined}>
        {error && <div className="err">{error}</div>}
        {saved && <div className="ok">{saved}</div>}

        {!loaded ? <EmptyState title="Loading…" /> :
         rows.length === 0 ? (
          <EmptyState title="Nothing added yet"
            note="Paste some NSE symbols above and map them. Anything that cannot be traded will say why." />
        ) : (
          <>
            <div className="bulk">
              <button onClick={() => setRows((rs) => rs.map((r) => ({ ...r, selected: r.tradable })))}>
                Select all tradable
              </button>
              <button onClick={() => setRows((rs) => rs.map((r) => ({ ...r, selected: false })))}>
                Deselect all
              </button>
              <button onClick={() => setRows((rs) => rs.filter((r) => r.tradable))}>
                Remove untradable
              </button>
            </div>

            <div className="tw">
              <table>
                <thead><tr>
                  <th className="c"></th><th className="l">Symbol</th><th className="l">Name</th>
                  <th>Market cap</th><th>All-time high</th><th>Status</th>
                  <th className="l">Why</th><th></th>
                </tr></thead>
                <LongBody rows={rows}>
                  {(r) => (
                    <tr key={r.symbol} className={r.selected ? "on" : "off"}>
                      <td className="c">
                        <input type="checkbox" checked={r.selected}
                          onChange={() => toggle(r.symbol)}
                          aria-label={`Include ${r.symbol}`} />
                      </td>
                      <td className="l"><b>{r.symbol}</b></td>
                      <td className="l dim">{r.name}</td>
                      <td className="dim">{cr(r.market_cap_cr)}</td>
                      <td className="dim">
                        {r.all_time_high
                          ? r.all_time_high.toLocaleString("en-IN", { maximumFractionDigits: 2 })
                          : "—"}
                      </td>
                      <td>
                        <span className={`st ${STATUS_TONE[r.status] ?? "warn"}`}>
                          {STATUS_LABEL[r.status] ?? r.status}
                        </span>
                      </td>
                      <td className="l sub wide">{r.note}</td>
                      <td>
                        <button className="rm" onClick={() => remove(r.symbol)}
                          title="Remove from the list">✕</button>
                      </td>
                    </tr>
                  )}
                </LongBody>
              </table>
            </div>
          </>
        )}
      </GlassPanel>

      <GlassPanel title="How the desk should use this">
        <div className="modes">
          {MODES.map((m) => (
            <button key={m.key} className={mode === m.key ? "md on" : "md"}
              onClick={() => setMode(m.key)}>
              <span className="mlabel">{m.label}</span>
              <span className="mhint">{m.hint}</span>
            </button>
          ))}
        </div>

        <label className="capline">
          <input type="checkbox" checked={enforceCap}
            onChange={(e) => setEnforceCap(e.target.checked)} />
          <span>
            <b>Also apply the ₹1,000 crore floor to my hand-picked names</b>
            <small>
              OFF by default. If you have typed a symbol in, you have already decided you
              want it — re-screening your own choice on size just hides it behind a filter
              you did not ask for. The floor still governs the automatic screen. Tick this
              only if you want your list screened on size as well.
            </small>
          </span>
        </label>
        <label className="capline">
          <input type="checkbox" checked={enforceHistory}
            onChange={(e) => setEnforceHistory(e.target.checked)} />
          <span>
            <b>Require at least a year of price history</b>
            <small>
              ON by default. A stock listed four months ago is at its all-time high by
              definition, and there is no information in that — which is why the automatic
              screen always applies it. Untick it only for names you have chosen yourself
              and want traded anyway; they will be bought at the current price like any
              other manual entry.
            </small>
          </span>
        </label>
        <div className="stillapplies">
          <b>What is never waived:</b> a symbol still needs to be quotable on Angel and to
          have a stored all-time high. Without a stored high there is no level to measure
          the ±20% from, so there is nothing to trade.
        </div>

        <button className="submit" disabled={busy} onClick={submit}>
          {busy ? "Saving…" : `Submit final list (${selected.length})`}
        </button>

        <div className="enternow">
          <div className="entertext">
            <b>Buy the whole list now</b>
            <small>
              Opens a ₹1,00,000 position in every tradable symbol at the current price,
              without waiting for each to print a fresh all-time high. Stop and target are
              still ±20%, measured from what is actually paid. These are tagged as manual
              entries so the desk&rsquo;s own signalled trades stay separable — otherwise the
              equity curve stops answering whether buying all-time highs works.
            </small>
          </div>
          <button className="enterbtn" disabled={busy} onClick={async () => {
            const n = selected.filter((r) => r.tradable).length;
            if (!window.confirm(
              `Open a position in ${n} stock(s) at the current price?

` +
              `That is up to ₹${(n * 100000).toLocaleString("en-IN")} committed, ` +
              `bypassing the all-time-high rule. Already-held names are skipped.`)) return;
            setBusy(true); setError(null); setSaved(null); setOutcome(null);
            try {
              const r = await enterAllAthWatchlist();
              setSaved(
                `Opened ${r.opened} position(s)` +
                (r.already_held ? `, ${r.already_held} already held` : "") +
                (r.skipped?.length ? `, ${r.skipped.length} skipped` : "") +
                (r.not_eligible?.length ? `, ${r.not_eligible.length} not eligible` : "") +
                "." + (r.reason ? ` ${r.reason}` : ""));
              // Every name that did NOT get bought, with its reason. Without this the
              // screen just says "opened 0" and the cause is invisible.
              setOutcome([...(r.skipped ?? []), ...(r.not_eligible ?? [])]);
              onSaved?.();
            } catch (e) {
              setError(e instanceof Error ? e.message : String(e));
            } finally { setBusy(false); }
          }}>
            {busy ? "Working…" : "Buy all now"}
          </button>
        </div>

        {outcome && outcome.length > 0 && (
          <div className="outcome">
            <div className="ohead">
              {outcome.length} symbol{outcome.length === 1 ? " was" : "s were"} not bought —
              here is why each one:
            </div>
            <div className="tw">
              <table>
                <LongBody rows={outcome}>
                  {(x) => (
                    <tr key={x.symbol}>
                      <td className="osym">{x.symbol}</td>
                      <td className="ostatus">{(x.status ?? "").replace(/_/g, " ")}</td>
                      <td className="owhy">{x.why}</td>
                    </tr>
                  )}
                </LongBody>
              </table>
            </div>
            <div className="ofoot">
              The size floor and the history rule are both toggles above. Untick the one
              that is blocking a name, submit the list again, then buy.
            </div>
          </div>
        )}
      </GlassPanel>

      <style jsx>{`
        .wl { display: flex; flex-direction: column; gap: 14px; }
        .outcome { margin-top: 14px; border: 1px solid var(--panel-border); border-radius: 11px; padding: 12px 14px; background: var(--canvas-soft); }
        .ohead { font-size: 12.5px; font-weight: 650; color: var(--text); margin-bottom: 9px; }
        .outcome .tw { overflow-x: auto; max-height: 340px; overflow-y: auto; }
        .outcome table { width: 100%; border-collapse: collapse; font-size: 11.5px; }
        .outcome td { padding: 5px 8px; border-bottom: 1px solid var(--panel-border); vertical-align: top; }
        .osym { font-weight: 700; white-space: nowrap; color: var(--text); }
        .ostatus { white-space: nowrap; color: #b45309; font-size: 10.5px; text-transform: uppercase; letter-spacing: 0.03em; }
        .owhy { color: var(--text-faint); line-height: 1.5; }
        .ofoot { font-size: 11px; color: var(--text-faint); margin-top: 9px; line-height: 1.55; }
        .pastebox { display: grid; grid-template-columns: minmax(0, 1fr) 220px; gap: 12px; }
        @media (max-width: 800px) { .pastebox { grid-template-columns: 1fr; } }
        textarea { width: 100%; padding: 10px 12px; border-radius: 10px; border: 1px solid var(--panel-border); background: var(--panel); color: var(--text); font-size: 13px; font-family: var(--font-data), monospace; resize: vertical; line-height: 1.6; }
        .pasteside { display: flex; flex-direction: column; gap: 8px; }
        .map { padding: 10px; border: 0; border-radius: 9px; background: var(--purple); color: #fff; font-weight: 700; font-size: 13px; cursor: pointer; }
        .map:disabled { opacity: .5; cursor: default; }
        .hint { font-size: 10.5px; color: var(--text-faint); line-height: 1.5; }
        code { background: var(--canvas-soft); padding: 1px 4px; border-radius: 3px; font-size: 10px; }

        .err { font-size: 12px; color: var(--loss); background: var(--loss-dim); border: 1px solid var(--loss); border-radius: 8px; padding: 8px 11px; margin-bottom: 10px; }
        .ok { font-size: 12px; color: var(--gain); background: var(--gain-dim); border: 1px solid var(--gain); border-radius: 8px; padding: 8px 11px; margin-bottom: 10px; }

        .bulk { display: flex; gap: 6px; margin-bottom: 10px; flex-wrap: wrap; }
        .bulk button { border: 1px solid var(--panel-border); background: var(--panel); border-radius: 7px; padding: 5px 11px; font-size: 11.5px; color: var(--text-muted); cursor: pointer; }
        .bulk button:hover { border-color: var(--purple); color: var(--purple); }

        .tw { overflow-x: auto; max-height: 460px; overflow-y: auto; }
        table { width: 100%; border-collapse: collapse; font-size: 12.5px; }
        th, td { padding: 7px 9px; text-align: right; white-space: nowrap; border-bottom: 1px solid var(--panel-border); font-variant-numeric: tabular-nums; }
        th { font-size: 10px; font-weight: 600; color: var(--text-muted); text-transform: uppercase; letter-spacing: .04em; position: sticky; top: 0; background: var(--panel); }
        th.l, td.l { text-align: left; }
        th.c, td.c { text-align: center; width: 34px; }
        td.dim { color: var(--text-muted); }
        .sub { font-size: 10.5px; color: var(--text-faint); white-space: normal; }
        td.wide { max-width: 320px; white-space: normal; }
        tr.off td { opacity: .45; }
        .st { font-size: 9.5px; font-weight: 700; padding: 2px 7px; border-radius: 4px; white-space: nowrap; }
        .st.ok { background: var(--gain-dim); color: var(--gain); }
        .st.warn { background: var(--warn-dim); color: var(--warn); }
        .st.bad { background: var(--loss-dim); color: var(--loss); }
        .rm { border: 0; background: transparent; color: var(--text-faint); cursor: pointer; font-size: 12px; }
        .rm:hover { color: var(--loss); }

        .modes { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 8px; }
        .md { display: flex; flex-direction: column; gap: 3px; align-items: flex-start; text-align: left; border: 1px solid var(--panel-border); background: var(--panel); border-radius: 10px; padding: 10px 12px; cursor: pointer; }
        .md.on { border-color: var(--purple); background: var(--purple-dim); }
        .mlabel { font-size: 13px; font-weight: 700; color: var(--text); }
        .mhint { font-size: 10.5px; color: var(--text-muted); line-height: 1.45; }

        .capline { display: flex; gap: 9px; align-items: flex-start; margin: 14px 0; cursor: pointer; }
        .capline b { font-size: 12.5px; display: block; }
        .capline small { font-size: 10.5px; color: var(--text-muted); line-height: 1.5; display: block; margin-top: 3px; }
        .stillapplies { font-size: 10.5px; color: var(--text-muted); line-height: 1.55; background: var(--canvas-soft); border-radius: 8px; padding: 9px 12px; margin-bottom: 12px; }

        .submit { width: 100%; padding: 12px; border: 0; border-radius: 10px; background: var(--purple); color: #fff; font-weight: 700; font-size: 13.5px; cursor: pointer; }
        .submit:disabled { opacity: .5; cursor: default; }
        .enternow { display: flex; gap: 14px; align-items: center; margin-top: 14px; padding-top: 14px; border-top: 1px solid var(--panel-border); }
        .entertext { flex: 1; }
        .entertext b { font-size: 12.5px; display: block; }
        .entertext small { font-size: 10.5px; color: var(--text-muted); line-height: 1.5; display: block; margin-top: 3px; }
        .enterbtn { flex-shrink: 0; padding: 11px 18px; border: 1px solid var(--gain); border-radius: 10px; background: var(--gain-dim); color: var(--gain); font-weight: 700; font-size: 13px; cursor: pointer; }
        .enterbtn:disabled { opacity: .5; cursor: default; }
      `}</style>
    </div>
  );
}
