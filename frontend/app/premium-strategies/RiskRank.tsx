"use client";

// The risk-adjusted rank on the Premium Strategies leaderboards (1 Dec 2026): the Rank column, the note above each
// board, and the full breakdown in View all details. The engine is rankEngine.ts; this file feeds it each strategy's
// day-by-day record (read through dailyStrip.tsx's shared, rate-limited loader) and draws the result. It replaces, on
// these boards only, the four-factor client rank (rank.ts / components/StrategyRank), which other modules keep.
import { useEffect, useMemo, useState, type ReactNode } from "react";
import type { Account, Summary } from "./PaperDesk";
import type { DbdTrade } from "./dailyPnl";
import { loadTrades } from "./dailyStrip";
import { FACTORS, QUAL, TIERS, factorText, rankBoard, type RiskBoard, type RiskInput, type RiskRow, type Tier } from "./rankEngine";
import { sessionDates } from "./tradingDays";
import { packedDays } from "./boardPack";

/** One row of a board, as the page knows it: whose account, which market (null = the whole account's record). */
export type RiskSpec = {
  key: string;                  // the row's id on its board (account id, or "account|market")
  acct: Account | undefined;
  id: string;                   // the account
  mkt: string | null;           // this market's trades only; null = all of the account's trades
  book?: { pnl: number; unrealised: number };   // a market row's own figures
  markets: { start: string | null; market: string }[];
  feeds: string[];
};

const REREAD_MS = 15 * 60_000;     // the whole board is read again at most this often

function inputOf(s: RiskSpec, data: DbdTrade[] | undefined, status: Summary["status"] | undefined): RiskInput | null {
  const a = s.acct;
  const ready = packedDays(s.id, s.mkt);
  if (!a || (!data && !ready)) return null;
  const capital = a.capital || 1_000_000;
  const overLimit = Object.values((a as Account & { over_limit?: Record<string, number> }).over_limit ?? {}).reduce((x, n) => x + (n || 0), 0);
  const feeds = (status as { feeds?: Record<string, { state?: string }> } | undefined)?.feeds ?? {};
  const feedStale = s.feeds.some((f) => feeds[f]?.state === "stale");
  const equityOk = Math.abs(a.equity - (a.capital + a.realised + a.unrealised)) <= 1;
  const sessions = sessionDates(s.markets);
  if (ready) {
    // the same sums, already made by day (boardPack.ts)
    let n = 0, win = 0, gw = 0, gl = 0, realised = 0;
    for (const d of ready) { n += d.trades; win += d.wins; gw += d.won; gl += d.lost; realised += d.pnl; }
    const unrealised = s.mkt ? s.book?.unrealised ?? 0 : a.unrealised, net = s.mkt ? s.book?.pnl ?? realised + unrealised : a.equity - a.capital;
    return { id: s.key, capital, net, realised, unrealised, closed: n, wins: win, pf: gl > 0 ? gw / gl : gw > 0 ? Infinity : null,
      days: ready.map((d) => ({ date: d.date, pnl: d.pnl })), sessions, overLimit,
      reconciled: Math.abs(realised - (s.mkt ? net - unrealised : a.realised)) <= 1, equityOk, feedStale };
  }
  // every row from its trades (this market's, or all of the account's), each counted on its own session date
  {
    const ts = (data ?? []).filter((t) => !t.skip && (!s.mkt || t.mkt === s.mkt));
    const closedT = ts.filter((t) => !t.open);
    const byDate = new Map<string, number>();
    let win = 0, gw = 0, gl = 0, realised = 0;
    for (const t of closedT) {
      const p = t.pnl ?? 0;
      realised += p;
      if (p > 0) { win += 1; gw += p; } else if (p < 0) gl -= p;
      byDate.set(t.date, (byDate.get(t.date) ?? 0) + p);
    }
    const unrealised = s.mkt ? s.book?.unrealised ?? 0 : a.unrealised;
    const net = s.mkt ? s.book?.pnl ?? realised + unrealised : a.equity - a.capital;
    return {
      id: s.key, capital, net, realised, unrealised, closed: closedT.length, wins: win,
      pf: gl > 0 ? gw / gl : gw > 0 ? Infinity : null,
      days: [...byDate].map(([date, pnl]) => ({ date, pnl })), sessions, overLimit,
      // its closed trades add up to the realised P&L the desk reports for it (the account's, or this market's share)
      reconciled: Math.abs(realised - (s.mkt ? net - unrealised : a.realised)) <= 1, equityOk, feedStale,
    };
  }
}

const NOTHING = new Map<string, DbdTrade[]>();
/** Rank one board. Reads every row's record (cached; the rows on screen share it), shows progress, then ranks. */
export function useRiskBoard(specs: RiskSpec[], status: Summary["status"] | undefined) {
  const [data, setData] = useState<Map<string, DbdTrade[]> | null>(null);
  const [loaded, setLoaded] = useState(0);
  const [failed, setFailed] = useState(0);
  const [tick, setTick] = useState(0);
  const members = useMemo(() => specs.map((s) => s.key).join("|"), [specs]);
  // every row's days came with the tab's file: nothing to read, the rank is there with the table
  const packed = useMemo(() => specs.some((s) => s.acct) && specs.every((s) => !s.acct || packedDays(s.id, s.mkt)), [specs]);
  useEffect(() => {
    const t = setInterval(() => setTick((x) => x + 1), REREAD_MS);
    return () => clearInterval(t);
  }, []);
  useEffect(() => {
    if (packed) return;
    let live = true, done = 0, timer = 0;
    // the count is shown once a second: each change of it draws the whole board again, and 850 of them, one per strategy
    // read, kept the page too busy for a click (26 Dec 2026)
    const count = () => { if (!timer) timer = window.setTimeout(() => { timer = 0; if (live) setLoaded(done); }, 1000); };
    setLoaded(0);
    setFailed(0);
    const list = specs.filter((s) => s.acct);
    (async () => {
      const out = new Map<string, DbdTrade[]>();
      let bad = 0;
      await Promise.all(list.map(async (s) => {
        try {
          const stamp = s.acct?.updated_at ?? "";
          // an account the desk shows without a single trade has nothing to read (24 Dec 2026: 400 new gold books)
          const none = s.acct && !s.acct.closed && !s.acct.open && !Object.keys(s.acct.skipped ?? {}).length;
          out.set(s.key, none ? [] : await loadTrades(s.id, stamp, REREAD_MS));
        } catch {
          bad += 1;
        }
        done += 1;
        count();
      }));
      if (live) { setLoaded(done); setData(out); setFailed(bad); }
    })();
    return () => { live = false; window.clearTimeout(timer); };
    // members / tick decide when to read again; the figures inside specs are re-ranked below without a re-read
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [members, tick, packed]);
  const board = useMemo(() => {
    if (!data && !packed) return null;
    const inputs = specs.map((s) => inputOf(s, data?.get(s.key), status)).filter((x): x is RiskInput => x !== null);
    return inputs.length ? rankBoard(inputs) : null;
  }, [data, packed, specs, status]);
  // data: every account's trades as read, by spec key - the board's own daily performance adds them up (GroupDays.tsx)
  const total = specs.filter((s) => s.acct).length;
  return { board, data: packed ? data ?? NOTHING : data, loaded: packed ? total : loaded, total, failed: packed ? 0 : failed };
}

/** Rows in risk-rank order; before the board is ready (or for a row it lacks) the given order is kept. */
export function sortByRisk<T>(rows: T[], board: RiskBoard | null, idOf: (r: T) => string): T[] {
  if (!board) return rows;
  const big = Number.MAX_SAFE_INTEGER;
  return [...rows].sort((a, b) => (board.rows[idOf(a)]?.rank ?? big) - (board.rows[idOf(b)]?.rank ?? big));
}

export function RiskRankTh() {
  return <th title="Risk-adjusted rank: the tier first (the rules), then the score out of 100 (profitability, risk, daily consistency, statistical reliability, recent sessions), pulled toward 50 until its record is long enough">Rank</th>;
}

const tierLine = (r: RiskRow) =>
  `Tier ${r.tier} · ${TIERS[r.tier].name}: ${r.why}.` + (r.score == null ? "" :
    ` Score ${r.score.toFixed(1)} (factor score ${r.factorScore!.toFixed(1)}, evidence ${r.evidence.level.toLowerCase()}: moves ${Math.round(100 * r.evidence.weight)}% of the way from 50).`);

/** The cell's TEXT is only the rank number (SortableTables sorts on it); the tier and score are drawn by CSS. */
export function RiskRankTd({ board, id }: { board: RiskBoard | null; id: string }) {
  const r = board?.rows[id];
  if (!r) return <td className="rrk-cell rrk-wait" title="Ranking: reading every strategy's day-by-day record">…</td>;
  return (
    // its reason is written when the mouse comes over it: a board has 2,281 of them
    <td className="rrk-cell" data-tier={r.tier} data-score={r.score == null ? "" : r.score.toFixed(1)} onMouseEnter={(e) => { e.currentTarget.title = tierLine(r); }}>
      {r.rank}
    </td>
  );
}

const TIER_KEYS: Tier[] = ["S", "A", "B", "C", "D", "F", "U"];

/** Above a board: progress while it reads, then the tier counts and how the rank works. */
export function RiskRankNote({ board, loaded, total, failed, scope, ids, foot }: {
  board: RiskBoard | null; loaded: number; total: number; failed: number; scope: string;
  ids?: string[];   // the rows shown, when a study filter shows only some: the tier counts are theirs
  foot?: ReactNode; // another board's own last paragraph of "How the rank works" (its start, its sessions); default Premium's
}) {
  const counts = useMemo(() => {
    if (!board || !ids) return board?.counts ?? null;
    const c = { S: 0, A: 0, B: 0, C: 0, D: 0, F: 0, U: 0 } as Record<Tier, number>;
    for (const id of ids) { const r = board.rows[id]; if (r) c[r.tier] += 1; }
    return c;
  }, [board, ids]);
  return (
    <div className="rrk-note">
      {!board ? (
        <div className="rrk-progress">
          <span>Ranking: reading every strategy&apos;s day-by-day record · {loaded} of {total}</span>
          <span className="rrk-bar"><i style={{ width: `${total ? (100 * loaded) / total : 0}%` }} /></span>
        </div>
      ) : (
        <div className="rrk-counts">
          <b>Risk-adjusted rank</b>
          <span className="rrk-faint">· {ids ? `the ${ids.length} shown here, of ${board.n} strategies` : `${board.n} strategies`}, scored {scope}</span>
          {TIER_KEYS.map((t) => (
            <span key={t} className="rrk-count" title={`${TIERS[t].name}: ${TIERS[t].rule}`}>
              <span className="rrk-badge" data-tier={t}>{t}</span> {counts?.[t] ?? 0}
            </span>
          ))}
          {failed > 0 && <span className="rrk-faint">· {failed} could not be read and are not ranked</span>}
        </div>
      )}
      <details className="rrk-how">
        <summary>How the rank works</summary>
        <ol className="rrk-stages">
          <li><b>Data validation.</b> Each strategy&apos;s closed trades must add up to its realised P&amp;L, its equity to capital + realised + open, and
            costs are in every trade (brokerage, exchange fees, taxes, slippage). A stale market feed is flagged.</li>
          <li><b>Qualification.</b> Positive net P&amp;L and expectancy, profit factor at least {QUAL.pf.toFixed(2)}, at least {QUAL.trades} closed trades
            and {QUAL.sessions} market sessions, drawdown no more than {QUAL.maxDd}% (₹1 lakh from a ₹10 lakh high), no trade taken past its
            sizing limits, and the out-of-sample check. The top tiers, S and A, also need the selection-luck check (Deflated Sharpe
            Ratio at least {QUAL.dsr.toFixed(2)}: its record must beat what the best of all these strategies would show by luck); a
            qualified strategy that does not yet is held at B. These are configurable starting points.</li>
          <li><b>Score out of 100.</b> Each factor below is scored 0-100 by its percentile among the strategies on this board, then weighted.
            The score is then pulled toward 50 by the evidence: by trades (1-29 very limited, 30-49 preliminary, 50-99 developing, 100-199
            moderate, 200-499 large, 500+ extensive) and by sessions, whichever is weaker - so a few lucky trades cannot outrank a long record.</li>
          <li><b>Forward validation.</b> Once a strategy has {QUAL.sessions} sessions, the last third of them must be net positive on their own.</li>
        </ol>
        <table className="ps-table rrk-table">
          <thead><tr><th>Category</th><th>Factor</th><th>Weight</th><th>How</th></tr></thead>
          <tbody>
            {FACTORS.map((f) => <tr key={f.key}><td>{f.group}</td><td>{f.label}</td><td>{f.weight}%</td><td>{f.how}{f.higher ? "" : " (lower is better)"}</td></tr>)}
          </tbody>
        </table>
        <p className="ps-foot">
          <b>Tiers</b> come from the rules first, the score second: {TIER_KEYS.map((t) => `${t} ${TIERS[t].name} (${TIERS[t].rule})`).join("; ")}.
          The board is ordered S, A, B, C, then U, D and F, by score within each.
        </p>
        {foot ?? <p className="ps-foot">
          The daily series has one value per market session since the strategy started (zero on a session with no closed trade), and
          today&apos;s carries its open positions at the last price. Earlier days are realised P&amp;L: the desk does not record a marked-to-market
          equity for each day, so a position held over several days counts on its trade&apos;s date. Recording one is a change on the server.
          The desk started on 9 Nov 2026, so the {QUAL.sessions}-session rule cannot be met before early January 2027 for crypto (which
          trades every day) or February 2027 for the NSE strategies: until then every strategy is U, D or F, and the score ranks the
          research board.
        </p>}
      </details>
      <RiskRankStyles />
    </div>
  );
}

export function RiskRankStyles() {
  return (
    <style jsx global>{`
      .rrk-note { margin: 4px 0 10px; font-size: 12.5px; color: var(--text-muted); }
      /* the leaderboards keep the Strategy column readable; the table scrolls sideways instead of squeezing it (here,
         above both boards, so it holds from the first paint, not only once a row's day boxes have loaded) */
      .pd-table td:nth-child(2), .sg-table td:nth-child(2) { min-width: 250px; }
      .rrk-progress { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 14px; }
      .rrk-bar { display: inline-block; width: 220px; height: 6px; border-radius: 99px; background: var(--canvas-soft); overflow: hidden; }
      .rrk-bar i { display: block; height: 100%; background: var(--brand); }
      .rrk-counts { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 12px; }
      .rrk-count { display: inline-flex; align-items: center; gap: 4px; font-weight: 700; color: var(--text); }
      .rrk-faint { color: var(--text-faint); }
      .rrk-how { margin-top: 6px; }
      .rrk-how summary { cursor: pointer; font-weight: 700; color: var(--brand); }
      .rrk-stages { margin: 8px 0; padding-left: 20px; line-height: 1.6; }
      .rrk-table { max-width: 900px; margin-top: 6px; }
      .rrk-table td, .rrk-table th { padding: 5px 8px; text-align: left; border-bottom: 1px solid var(--canvas-soft); }
      .rrk-badge, .rrk-cell::before { display: inline-block; min-width: 20px; padding: 1px 5px; border-radius: 5px; font-size: 10.5px;
        font-weight: 800; text-align: center; line-height: 1.5; background: var(--canvas-soft); color: var(--text-muted); }
      .rrk-cell { white-space: nowrap; font-weight: 800; }
      .rrk-cell::before { content: attr(data-tier); margin-right: 6px; }
      .rrk-cell::after { content: " · " attr(data-score); font-weight: 500; font-size: 11px; color: var(--text-faint); }
      .rrk-cell[data-score=""]::after { content: ""; }
      .rrk-wait::before, .rrk-wait::after { content: none; }
      [data-tier="S"].rrk-badge, .rrk-cell[data-tier="S"]::before { background: var(--gain); color: var(--panel); }
      [data-tier="A"].rrk-badge, .rrk-cell[data-tier="A"]::before { background: var(--gain-dim); color: var(--gain); }
      [data-tier="B"].rrk-badge, .rrk-cell[data-tier="B"]::before { background: var(--brand-dim); color: var(--brand); }
      [data-tier="C"].rrk-badge, .rrk-cell[data-tier="C"]::before { background: var(--canvas-soft); color: var(--text); }
      [data-tier="D"].rrk-badge, .rrk-cell[data-tier="D"]::before { background: var(--loss-dim); color: var(--loss); }
      [data-tier="F"].rrk-badge, .rrk-cell[data-tier="F"]::before { background: var(--loss); color: var(--panel); }
      [data-tier="U"].rrk-badge, .rrk-cell[data-tier="U"]::before { background: var(--canvas-soft); color: var(--text-faint); }
    `}</style>
  );
}

const statusMark = { pass: "✓", fail: "✗", pending: "…" } as const;

/** View all details: why this strategy has its rank - tier, score, every factor, the rules and the checks - and a
 *  simulator to see how the score would move with different factor scores. */
export function RiskBreakdown({ row, n }: { row: RiskRow; n: number }) {
  const init = useMemo(() => Object.fromEntries(row.factors.map((f) => [f.key, Math.round(f.pct ?? 0)])), [row]);
  const [sim, setSim] = useState<Record<string, number>>(init);
  useEffect(() => setSim(init), [init]);
  const simFactor = FACTORS.reduce((s, f) => s + ((sim[f.key] ?? 0) * f.weight) / 100, 0);
  const simScore = 50 + (simFactor - 50) * row.evidence.weight;
  const band = (s: number) => (s >= 90 ? "S" : s >= 80 ? "A" : s >= 70 ? "B" : s >= 50 ? "C" : "D");
  return (
    <div className="rrb">
      <div className="rrb-head">
        <span className="rrk-badge rrb-tier" data-tier={row.tier}>{row.tier}</span>
        <div>
          <div className="rrb-title">{TIERS[row.tier].name} · rank {row.rank} of {n}</div>
          <div className="rrb-why">{row.why}</div>
        </div>
        <div className="rrb-score">
          <span className="rrb-big">{row.score == null ? "—" : row.score.toFixed(1)}</span>
          <span className="rrb-small">score / 100</span>
        </div>
      </div>
      {row.score != null && (
        <p className="ps-foot rrb-tight">
          Factor score {row.factorScore!.toFixed(1)}, pulled toward 50 by its evidence: {row.evidence.level.toLowerCase()} ({row.sessions} sessions, {row.activeDays} with a
          closed trade) lets it move {Math.round(100 * row.evidence.weight)}% of the way.
        </p>
      )}
      <div className="ps-scroll">
        <table className="ps-table dbd-table">
          <thead><tr><th>Category</th><th>Factor</th><th>This strategy</th><th>Score 0-100</th><th>Weight</th><th>Points</th></tr></thead>
          <tbody>
            {row.factors.map((f) => (
              <tr key={f.key} title={f.how}>
                <td>{f.group}</td><td>{f.label}</td><td>{factorText(f.key, f.raw)}</td>
                <td>{f.pct == null ? "—" : f.pct.toFixed(0)}</td><td>{f.weight}%</td><td>{f.points == null ? "—" : f.points.toFixed(2)}</td>
              </tr>
            ))}
          </tbody>
          <tfoot><tr><td>Total</td><td /><td /><td /><td>100%</td><td>{row.factorScore == null ? "—" : row.factorScore.toFixed(2)}</td></tr></tfoot>
        </table>
      </div>
      <div className="rrb-grid">
        <div>
          <h5>Qualification</h5>
          <ul className="rrb-list">
            {row.checks.map((c) => (
              <li key={c.key} className={`rrb-${c.status}`}>
                <span className="rrb-mark">{statusMark[c.status]}</span> <b>{c.label}</b> — needs {c.need}; this strategy: {c.value}
              </li>
            ))}
          </ul>
        </div>
        <div>
          <h5>Data validation</h5>
          <ul className="rrb-list">
            {row.validation.map((v) => (
              <li key={v.label} className={v.ok === false ? "rrb-fail" : v.ok === null ? "rrb-pending" : "rrb-pass"}>
                <span className="rrb-mark">{v.ok === false ? "✗" : v.ok === null ? "!" : "✓"}</span> <b>{v.label}</b> — {v.note}
              </li>
            ))}
          </ul>
          <h5>Statistics</h5>
          <ul className="rrb-list">
            <li>Daily Sharpe ratio: {row.sharpe == null ? "—" : row.sharpe.toFixed(3)} over {row.sessions} sessions</li>
            <li>Chance its true Sharpe is above zero (PSR): {row.psr == null ? "—" : `${(100 * row.psr).toFixed(1)}%`}</li>
            <li>After allowing for picking the best of {n} strategies (DSR): {row.dsr == null ? "—" : `${(100 * row.dsr).toFixed(1)}%`}{row.sessions < QUAL.sessions ? " (counts from 60 sessions)" : ""}</li>
          </ul>
        </div>
      </div>
      <details className="rrb-sim">
        <summary>Ranking simulator</summary>
        <p className="ps-foot rrb-tight">Move a factor&apos;s score to see how the final score would change (this strategy&apos;s evidence weight stays applied).</p>
        <div className="rrb-sliders">
          {FACTORS.map((f) => (
            <label key={f.key} className="rrb-slider">
              <span>{f.label} ({f.weight}%)</span>
              <input type="range" min={0} max={100} value={sim[f.key] ?? 0} onChange={(e) => setSim((x) => ({ ...x, [f.key]: Number(e.target.value) }))} />
              <b>{sim[f.key] ?? 0}</b>
            </label>
          ))}
        </div>
        <div className="rrb-simout">
          Factor score <b>{simFactor.toFixed(2)}</b> · final score <b>{simScore.toFixed(2)}</b> / 100 · score band <b>{band(simScore)}</b>
          {row.qualified ? "" : " · qualification pending"}
          <button className="ps-chip" onClick={() => setSim(init)}>Reset</button>
        </div>
      </details>
      <style jsx global>{`
        .rrb { display: flex; flex-direction: column; gap: 10px; }
        .rrb-head { display: flex; align-items: center; gap: 14px; flex-wrap: wrap; }
        .rrb-tier { font-size: 20px !important; min-width: 40px !important; padding: 6px 10px !important; border-radius: 9px !important; }
        .rrb-title { font-size: 15px; font-weight: 800; }
        .rrb-why { font-size: 12.5px; color: var(--text-muted); max-width: 560px; }
        .rrb-score { margin-left: auto; display: flex; flex-direction: column; align-items: flex-end; }
        .rrb-big { font-size: 26px; font-weight: 800; font-variant-numeric: tabular-nums; }
        .rrb-small { font-size: 11px; color: var(--text-faint); }
        .rrb-tight { margin-top: 0; }
        .rrb-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 12px 24px; }
        .rrb h5 { margin: 6px 0 4px; font-size: 13px; }
        .rrb-list { margin: 0; padding: 0; list-style: none; font-size: 12.5px; line-height: 1.6; }
        .rrb-mark { display: inline-block; width: 16px; font-weight: 800; }
        .rrb-pass .rrb-mark { color: var(--gain); }
        .rrb-fail .rrb-mark { color: var(--loss); }
        .rrb-pending .rrb-mark { color: var(--text-faint); }
        .rrb-sim summary { cursor: pointer; font-weight: 700; color: var(--brand); }
        .rrb-sliders { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 6px 22px; margin-top: 6px; }
        .rrb-slider { display: grid; grid-template-columns: 1fr 110px 30px; align-items: center; gap: 8px; font-size: 12px; }
        .rrb-simout { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 12px; margin-top: 10px; font-size: 13px; }
      `}</style>
    </div>
  );
}
