"use client";

// "Ready to live strategies" on NIFTY 50 Option Scalping (29 Nov 2026): one paper account of the fifteen strategies the
// owner picked off this page's accounts, each trading Rs 50,000 of its own - Rs 7,50,000 in all. Backend:
// app.services.top10_books, fifteen one-strategy books (ready1_50k ... ready15_50k, group "ready-live");
// GET /api/top10-books/nifty-scalp/accounts?group=ready-live for the fifteen, /accounts/positions for their
// positions together. A click on a strategy opens its own Rs 50,000 in full (Top10Book).

import { useCallback, useEffect, useMemo, useState } from "react";
import GlassPanel from "../../components/GlassPanel";
import ErrorBanner from "../../components/ErrorBanner";
import Top10Book from "../../components/Top10Book";
import {
  PickedAccounts as Accounts,
  ReadyBookKey,
  Top10Position,
  Top10Summary,
  fetchGroupPositions,
  fetchPickedAccounts,
} from "../../lib/top10Books";

const REFRESH_MS = 30000;

const inr = (v: number | null | undefined) =>
  v == null || Number.isNaN(v) ? "—" : `₹${Math.round(v).toLocaleString("en-IN")}`;
const signed = (v: number | null | undefined) =>
  v == null || Number.isNaN(v) ? "—" : `${v >= 0 ? "+" : "−"}₹${Math.abs(Math.round(v)).toLocaleString("en-IN")}`;
const pct = (v: number | null | undefined) =>
  v == null || Number.isNaN(v) ? "—" : `${v >= 0 ? "+" : "−"}${Math.abs(v).toFixed(2)}%`;
const tone = (v: number | null | undefined) => (v == null || Math.abs(v) < 0.005 ? "" : v > 0 ? "gain" : "loss");
const px = (v: number | null | undefined) =>
  v == null ? "—" : v.toLocaleString("en-IN", { maximumFractionDigits: 2 });
const when = (v: string | null | undefined) =>
  v ? new Date(v).toLocaleString("en-IN", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" }) : "—";
const skippedOf = (s: Top10Summary) => Object.values(s.skipped ?? {}).reduce((a, b) => a + b, 0);
// ready7_50k -> 7: its place among the fifteen, in the order of the owner's screenshots
const placeOf = (book: string | undefined) => Number(book?.match(/^ready(\d+)_/)?.[1] ?? 0);

// `initial` lets a render test show a loaded account; the page never passes it.
export default function ReadyLive({ initial }: { initial?: Accounts | null }) {
  const [data, setData] = useState<Accounts | null | undefined>(initial);   // undefined = loading, null = not on the server
  const [posTab, setPosTab] = useState<"OPEN" | "CLOSED">("OPEN");
  const [positions, setPositions] = useState<Top10Position[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [sel, setSel] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [a, p] = await Promise.all([
        fetchPickedAccounts("nifty-scalp", "ready-live"),
        fetchGroupPositions("nifty-scalp", "ready-live", posTab),
      ]);
      setData(a);
      setPositions(p);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load the Ready to live strategies account");
    }
  }, [posTab]);

  useEffect(() => {
    load();
    const id = setInterval(load, REFRESH_MS);
    return () => clearInterval(id);
  }, [load]);

  const rows = useMemo(() => [...(data?.accounts ?? [])].sort((a, b) => placeOf(a.book) - placeOf(b.book)), [data]);

  const t = useMemo(() => {
    const sum = (f: (s: Top10Summary) => number) => rows.reduce((a, s) => a + (f(s) || 0), 0);
    const capital = sum((s) => s.desk_capital);
    const equity = sum((s) => s.equity);
    const closed = sum((s) => s.closed_positions);
    const wins = sum((s) => s.wins);
    const net = equity - capital;
    return {
      n: rows.length, capital, equity, net, roi: capital ? (net / capital) * 100 : 0,
      realized: sum((s) => s.realized_pnl), unrealized: sum((s) => s.unrealized_pnl), gross: sum((s) => s.gross_pnl),
      fees: sum((s) => s.fees), deployed: sum((s) => s.deployed), open: sum((s) => s.open_positions),
      closed, wins, winRate: closed ? (wins / closed) * 100 : null, skipped: sum(skippedOf),
      up: rows.filter((s) => s.equity - s.desk_capital > 0.005).length,
      down: rows.filter((s) => s.equity - s.desk_capital < -0.005).length,
    };
  }, [rows]);

  const loaded = rows.length > 0;
  const each = rows[0]?.desk_capital ?? 50000;
  const count = rows.length || 15;
  const nameOf = useMemo(() => {
    const m = new Map<string, string>();
    for (const s of rows) m.set(s.book, s.pick_names?.[0] ?? s.label);
    return m;
  }, [rows]);

  if (data === null) {
    return (
      <GlassPanel title="Ready to live strategies">
        <div className="rl-wait">
          This account is set up, but the server has not been updated with it yet. Its fifteen strategies start trading
          their ₹50,000 each on the first cycle after the backend is deployed; nothing is backfilled. Until then this
          tab shows nothing, so no other account’s numbers can appear under this name.
        </div>
        <style jsx>{`
          .rl-wait { padding: 18px 20px; font-size: 12.5px; line-height: 1.55; color: var(--text-muted); }
        `}</style>
      </GlassPanel>
    );
  }

  const pick = (book: string) => setSel(sel === book ? null : book);
  const since = rows.map((s) => s.copying_since).filter(Boolean).sort()[0] ?? null;

  return (
    <>
      {error && <ErrorBanner message={error} onRetry={load} />}

      <GlassPanel
        title={`Ready to live strategies · ${count} strategies × ${inr(each)}`}
        note={since ? `paper · trading since ${when(since)}` : "paper · starts on its first cycle"}
      >
        <div className="rl-intro">
          One paper account for the {count} strategies you picked from this page’s accounts on 29 Nov 2026, with{" "}
          {inr(each)} of paper money for each — {inr(t.capital || each * count)} in all. Each strategy trades only its
          own {inr(each)}, the way this desk trades it: the desk’s own signals, entries and exits on live Angel One
          prices, buying the near-expiry NIFTY option nearest the money — a call when bullish, a put when bearish. One
          position at a time, up to {inr(each)}{" "}a trade in whole lots, with Angel One’s F&amp;O charges on its own
          quantity. A strategy’s profit is kept, not staked again; after a loss it trades the cash it has left. One
          strategy’s losses never touch another’s money.
        </div>

        {/* the fifteen accounts added up; each strategy's own figures are in the table below */}
        <div className="rl-tiles">
          <Tile label="Account" value={inr(t.capital || each * count)} sub={`${count} strategies × ${inr(each)}`} />
          <Tile label="Equity" value={loaded ? inr(t.equity) : "—"} sub="cash + open positions at their last price" />
          <Tile label="Net P&L" value={loaded ? signed(t.net) : "—"} tone={tone(t.net)}
                sub={loaded ? `${pct(t.roi)} on the account` : "loading"} />
          <Tile label="Realised (after costs)" value={loaded ? signed(t.realized) : "—"} tone={tone(t.realized)}
                sub={loaded ? `gross ${signed(t.gross)} · ${t.closed} closed` : "loading"} />
          <Tile label="Angel One charges" value={loaded ? inr(t.fees) : "—"} tone={t.fees > 0 ? "loss" : ""}
                sub="on each strategy’s own quantity" />
          <Tile label="Open" value={loaded ? `${t.open}` : "—"}
                sub={loaded ? `${signed(t.unrealized)} unrealised · ${inr(t.deployed)} deployed` : "loading"} />
          <Tile label="Win rate" value={t.winRate == null ? "—" : `${t.winRate.toFixed(1)}%`}
                sub={!loaded ? "loading" : t.closed ? `${t.wins} of ${t.closed} closed trades` : "no closed trades yet"} />
          <Tile label="Strategies" value={loaded ? `${t.up} up · ${t.down} down` : "—"}
                sub={loaded ? `${t.n - t.up - t.down} still at ${inr(each)}${t.skipped ? ` · ${t.skipped} signal${t.skipped === 1 ? "" : "s"} skipped` : ""}` : "loading"} />
        </div>

        {data === undefined ? (
          <div className="rl-load">Loading the account…</div>
        ) : (
          <div className="rl-scroll">
            <table className="rl-table">
              <thead>
                <tr>
                  <th>#</th>
                  <th className="l">Strategy</th>
                  <th title="Its own ₹50,000 now: cash + its open position at the last price">Equity</th>
                  <th title="Net P&L on its own ₹50,000">Return</th>
                  <th>Net P&amp;L</th>
                  <th>Closed</th>
                  <th>Win %</th>
                  <th>Charges</th>
                  <th>Open</th>
                  <th title="Signals it could not take, by reason: open the strategy for the breakdown">Skipped</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((s) => {
                  const net = s.equity - s.desk_capital;
                  const sk = skippedOf(s);
                  return (
                    <tr key={s.book} className={sel === s.book ? "on" : ""}>
                      <td className="rk">{placeOf(s.book)}</td>
                      <td className="l nm" title={s.pick_rule ?? ""}>
                        <button className="nm-btn" onClick={() => pick(s.book)}>{s.pick_names?.[0] ?? s.label}</button>
                        {s.picked_from && <span className="sub">from {s.picked_from}</span>}
                      </td>
                      <td className="eq">{inr(s.equity)}</td>
                      <td className={tone(s.roi_pct)}>{pct(s.roi_pct)}</td>
                      <td className={tone(net)}>{signed(net)}</td>
                      <td>{s.closed_positions}</td>
                      <td>{s.closed_positions ? `${((s.wins / s.closed_positions) * 100).toFixed(1)}%` : "—"}</td>
                      <td className={s.fees > 0 ? "loss" : ""}>{s.fees > 0 ? `−₹${Math.round(s.fees).toLocaleString("en-IN")}` : "—"}</td>
                      <td>{s.open_positions || "—"}</td>
                      <td className="dim">{sk || "—"}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        <div className="rl-foot">
          Click a strategy for its own trades, charges and skips; hover it for where it stood on the desk when you picked
          it. Picked after the fact: each was making money in an account here that had traded since 20 Nov, with 3–17
          trades a strategy — few enough for luck to explain. This account is the out-of-sample test before real money.
          Paper fills at the desk’s prices, not broker executions.
        </div>
      </GlassPanel>

      <GlassPanel title="Positions · whole account">
        <div className="rl-controls">
          {(["OPEN", "CLOSED"] as const).map((k) => (
            <button key={k} className={posTab === k ? "toggle on" : "toggle"} onClick={() => setPosTab(k)}>
              {k === "OPEN" ? `Open (${t.open})` : `Closed (${t.closed})`}
            </button>
          ))}
        </div>
        {!positions.length ? (
          <div className="rl-empty">
            {posTab === "OPEN"
              ? "Nothing open. A strategy takes a position when the desk opens one for it — entries run in market hours up to 15:05 IST."
              : "No closed trades yet. The account started empty and copies only trades from its start."}
          </div>
        ) : (
          <div className="rl-scroll">
            <table className="rl-table">
              <thead>
                <tr>
                  <th className="l">Strategy</th>
                  <th className="l">Contract</th>
                  <th>Lots</th>
                  <th>Entry</th>
                  <th>{posTab === "OPEN" ? "LTP" : "Exit"}</th>
                  <th>Deployed</th>
                  {posTab === "CLOSED" && <th>Charges</th>}
                  <th>{posTab === "OPEN" ? "Unrealised" : "Net P&L"}</th>
                  <th>Opened</th>
                  {posTab === "CLOSED" && <th>Closed</th>}
                </tr>
              </thead>
              <tbody>
                {positions.map((p) => {
                  const v = posTab === "OPEN" ? p.unrealized_pnl : p.realized_pnl;
                  return (
                    <tr key={p.position_id}>
                      <td className="l">{(p.book && nameOf.get(p.book)) || p.strategy_name}</td>
                      <td className="l dim">{p.label || p.symbol}</td>
                      <td title={`${p.units} units`}>{p.lots}</td>
                      <td>{px(p.entry_px)}</td>
                      <td>{px(posTab === "OPEN" ? p.ltp : p.exit_px)}</td>
                      <td>{inr(p.capital_deployed)}</td>
                      {posTab === "CLOSED" && <td className="loss">{p.fees ? `−₹${Math.round(p.fees).toLocaleString("en-IN")}` : "—"}</td>}
                      <td className={tone(v)}>{signed(v)}</td>
                      <td className="dim">{when(p.opened_at)}</td>
                      {posTab === "CLOSED" && <td className="dim" title={p.exit_reason ?? ""}>{when(p.closed_at)}</td>}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </GlassPanel>

      {sel && <Top10Book key={sel} desk="nifty-scalp" book={sel as ReadyBookKey} />}

      <style jsx>{`
        .rl-intro { padding: 14px 20px 0; font-size: 12.5px; line-height: 1.6; color: var(--text-muted); }
        .rl-tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(125px, 1fr)); gap: 10px; padding: 14px 20px 0; }
        .rl-load { padding: 18px 20px; font-size: 12px; color: var(--text-faint); }
        .rl-scroll { overflow-x: auto; padding: 12px 20px 4px; }
        .rl-table { width: 100%; border-collapse: collapse; font-size: 12px; font-variant-numeric: tabular-nums; min-width: 720px; }
        .rl-table th { padding: 8px 10px; font-size: 10px; font-weight: 700; letter-spacing: .04em; text-transform: uppercase;
                       color: var(--text-muted); border-bottom: 1px solid var(--panel-border); text-align: center; white-space: nowrap; }
        .rl-table td { padding: 7px 10px; border-bottom: 1px solid var(--canvas-soft); text-align: center; vertical-align: middle; }
        .rl-table .l { text-align: left; }
        .rl-table tr.on td { background: var(--brand-dim); }
        .rk { font-weight: 700; color: var(--text-muted); }
        .nm { min-width: 220px; }
        .nm-btn { background: none; border: 0; padding: 0; font: inherit; font-weight: 700; color: var(--text); cursor: pointer;
                  text-align: left; }
        .nm-btn:hover { color: var(--brand); text-decoration: underline; }
        .nm .sub { display: block; margin-top: 1px; font-size: 10.5px; color: var(--text-faint); line-height: 1.4; }
        .eq { font-weight: 700; font-family: var(--font-data, ui-monospace), monospace; }
        .dim { color: var(--text-faint); }
        .gain { color: var(--gain); }
        .loss { color: var(--loss); }
        .rl-foot { padding: 10px 20px 16px; font-size: 11px; line-height: 1.5; color: var(--text-faint); }
        .rl-controls { display: flex; gap: 10px; align-items: center; padding: 4px 20px 0; flex-wrap: wrap; }
        .toggle { background: var(--canvas-soft); border: 1px solid var(--panel-border); color: var(--text-muted); padding: 8px 13px;
                  border-radius: 9px; font-size: 12px; font-weight: 700; cursor: pointer; }
        .toggle.on { background: var(--brand-dim); border-color: rgba(var(--brand-rgb), 0.35); color: var(--brand); }
        .rl-empty { padding: 18px 20px; font-size: 12.5px; color: var(--text-faint); line-height: 1.5; }
      `}</style>
    </>
  );
}

function Tile({ label, value, sub, tone }: { label: string; value: string; sub?: string; tone?: string }) {
  return (
    <div className="tile">
      <div className="t-label">{label}</div>
      <div className={`t-value ${tone ?? ""}`}>{value}</div>
      {sub && <div className="t-sub">{sub}</div>}
      <style jsx>{`
        .tile { background: var(--panel); border: 1px solid var(--panel-border); border-radius: 10px; padding: 10px 14px; }
        .t-label { font-size: 10px; font-weight: 700; letter-spacing: 0.05em; text-transform: uppercase; color: var(--text-muted); }
        .t-value { font-family: var(--font-data, ui-monospace), monospace; font-weight: 700; font-size: 17px; margin-top: 5px;
                   color: var(--text); }
        .t-value.gain { color: var(--gain); }
        .t-value.loss { color: var(--loss); }
        .t-sub { font-size: 10.5px; color: var(--text-faint); margin-top: 3px; line-height: 1.4; }
      `}</style>
    </div>
  );
}
