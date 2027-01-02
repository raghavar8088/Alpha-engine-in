"use client";

// The Premium Strategies paper desk: one Rs 10 lakh account per strategy. The desk runs in its own container
// (premium-paper-service) and this page only reads its records from /api/premium-paper.
import { startTransition, useCallback, useEffect, useMemo, useRef, useState } from "react";
import GlassPanel from "../../components/GlassPanel";
import { ScrollBox } from "../../components/TopScrollbar";
import { apiFetch } from "../../lib/api";
import { asShown, setAsOption } from "./asOption";
import { PACK_TABS, loadPack, packAhead, packGood, packKept, packLate, packNow, packShown, packedDays, type BoardTab, type Pack } from "./boardPack";
import { ago, day, inr, istTime, pct, price, rupees, tone } from "./format";
import { RiskRankNote, RiskRankTd, RiskRankTh, sortByRisk, useRiskBoard, type RiskSpec } from "./RiskRank";
import GroupDays, { type GroupMember } from "./GroupDays";
import { FUT_SETS } from "./btcFuturesSets";
import { PAPER_SETS } from "./paperSets";
import { FACTOR_NOTE, FactorThs, PaperFactorTds } from "./factors";
import type { FactorCol } from "./factorMath";
import { DAYS_NOTE, startOf, type StartStatus } from "./tradingDays";
import { AVG_RET_TITLE, AVG_RS_TITLE, TRADED_TITLE, TradedDayTds } from "./tradedDays";
import MarginTiles from "../intraday-stocks/MarginTiles";
import DayByDay, { type DbdTarget } from "./DayByDay";
import { DayCells, DayLegend } from "./dailyStrip";
import { EQ_HEAD_TITLE, MONTH_HEAD_TITLE, MonthEquityTds } from "./EquitySpark";
import { DeltaSubDeskTags, useSubDeskTags } from "../../components/DeltaSubDeskTag";
import { useDrawnRows } from "../../components/leaderboard/lbRows";
import { GR246, GR246_NAME } from "./goldOptionR246Start";
import { GR266, GR266_NAME } from "./goldOptionR266Start";
import { GR70, GR70_NAME } from "./goldOptionR70Start";
import { GOB20, GOB20_NAME } from "./goldOptionTop50Start";
import { NS_ROUNDS } from "./nsRounds";

export type MarketPnl = { market: string; trades: number; pnl: number };
export type Account = {
  id: string; source: string; name: string; channel: string; markets: string[]; variants: string[]; capital: number; equity: number;
  realised: number; unrealised: number; return_pct: number; closed: number; open: number; wins: number; win_rate: number | null;
  profit_factor: number | null; max_dd_pct: number; today_pnl: number; skipped: Record<string, number>; by_market: MarketPnl[];
  last_trade_t: number | null; updated_at: string;
  // The margin account (16 Nov 2026): every account reports what its open positions block and are worth; an account with
  // an Indian equity intraday book also carries its 5x leverage and buying power.
  margin_used?: number; exposure?: number; available_margin?: number;
  leverage?: number; margin_rate?: number; buying_power?: number; available_buying_power?: number; equity_intraday_markets?: string[];
};
type Position = { sym: string; mkt: string; side: number; qty: number; entry: number; stop: number | null; target: number | null;
  last: number | null; pnl: number; entry_t: number; setup: string; value?: number; margin?: number };
type Detail = Account & { positions: Position[]; curve: [string, number][] };
type Trade = { id: string; sym: string; mkt: string; side: number; setup: string; date: string; entry_t: number; exit_t: number | null;
  entry: number; exit: number | null; reason: string; open: boolean; last: number | null; qty?: number; pnl?: number; skip?: string | null; sealed: boolean };
type GroupStatus = { at: string; ok: boolean; seconds: number; error: string | null };
export type Summary = { accounts: Account[]; status: { paper_start?: string; btc_start?: string; capital?: number; groups?: Record<string, GroupStatus> }; configured: boolean };

const POLL_MS = 60000;
const REASON: Record<string, string> = { stop: "Stop", stop_gap: "Stop (gap)", be_stop: "Breakeven stop", target: "Target", time: "Session end",
  exit_signal: "Exit signal", vwap_trail: "VWAP trail", open: "Open", trail_stop: "Trailing stop", flip: "Trend flip",
  tp_close: "Take-profit close", next_open: "Next open" };
const GROUP_LABEL: Record<string, string> = { index: "Nifty and Bank Nifty", stocks: "NSE stocks", global: "Bitcoin and gold (Delta), forex, Nasdaq, Apple", daily: "Daily markets" };
export const SOURCE_LABEL: Record<string, string> = { vwap: "VWAP study", booming_bulls: "Booming Bulls", youtube_top20: "YouTube top 20", crypto_playlist: "Crypto playlist", liquidity_sweep: "Liquidity sweep", sniper_headshot: "Sniper headshot" };
SOURCE_LABEL.youtube_channels11 = "11 YouTube channels";
SOURCE_LABEL.youtube_channels20 = "20 YouTube channels";
SOURCE_LABEL.youtube_shortlist = "Channel shortlist";
SOURCE_LABEL.youtube_traderoom = "The Trade Room";
SOURCE_LABEL.youtube_gold = "Gold channels 21-40";
SOURCE_LABEL.youtube_gold_v2 = "Gold Version 2 (100 channels)";
SOURCE_LABEL.youtube_gold_50 = "YouTube 50 (gold)";
SOURCE_LABEL.youtube_gold_100 = "YouTube 100 (gold)";
SOURCE_LABEL.youtube_gold_scalp = "Gold scalping list (V2)";
SOURCE_LABEL.youtube_delta_options = "YouTube options on Delta";
SOURCE_LABEL.hist_top10 = "History test top 10 (BTC versions)";
SOURCE_LABEL.bx02_top5 = "BX-02 top 5 versions (BTC)";
SOURCE_LABEL.th04_low = "TH-04 in low volatility (BTC)";
SOURCE_LABEL.th04_top20 = "TH-04 low volatility: top 20 (BTC)";
SOURCE_LABEL.sf0451_versions = "SF0451 versions (gold CCI breakout)";
SOURCE_LABEL.gold56_versions = "Gold studies: originals, versions and groups";
SOURCE_LABEL.gold_tuned_versions = "20 best gold strategies: 400 versions";
SOURCE_LABEL.gold_tuned_10x = "Top 50 gold versions at 10x";
SOURCE_LABEL.gold_futures_10x = "Gold futures strategies at 10x (YouTube)";
SOURCE_LABEL.gold_winners_10x = "Gold Winners";
SOURCE_LABEL.high_grade_gold = "High Grade Gold Strategies";
SOURCE_LABEL.gold_option_top50 = "Top 50 gold option buyers (Delta)";      // GOB: goldOptionTop50Start.ts
SOURCE_LABEL[GOB20] = GOB20_NAME;      // a board of GOB-01 to GOB-20, no accounts of its own
SOURCE_LABEL[GR70] = GR70_NAME;
SOURCE_LABEL[GR246] = GR246_NAME;
SOURCE_LABEL[GR266] = GR266_NAME;
SOURCE_LABEL.pr12_trend = "PR-12 with the daily trend (gold)";
SOURCE_LABEL.j08_versions = "J08 best 10 versions";
SOURCE_LABEL.nd186_versions = "ND-186 + 27 versions (NIFTY options)";
SOURCE_LABEL.dw_scalps = "Daily win (NIFTY option scalps)";
SOURCE_LABEL.btc_option_versions = "Best 6 Bitcoin option buyers (Delta)";
SOURCE_LABEL.btc_option_web = "12 more Bitcoin option buyers (Delta)";
SOURCE_LABEL.btc_option_top_performers = "Top Performers BTC Options Backtesting";
SOURCE_LABEL.btc_option_top50 = "Top 50 BTC Options, 50 Rounds";      // TBO: top50Start.ts
SOURCE_LABEL.btc_option_r117 = "Top 20 BTC Options, Round 117";       // BO117: round117Start.ts
SOURCE_LABEL.btc_option_r123 = "Top 20 BTC Options, Round 123";       // BO123: round123Start.ts
SOURCE_LABEL.nifty_videos = "NIFTY option videos";
SOURCE_LABEL.yt592_videos = "592 NIFTY videos";
SOURCE_LABEL.trade_room_hourly_sell = "TRL-10: hourly sell from The Trade Room (BTC)";
SOURCE_LABEL.nifty_scalps10 = "NIFTY scalps from YouTube";
SOURCE_LABEL.top_graded_scalps = "Top Graded Strategies: NIFTY Scalping Round 50";      // TGS: topGradedScalpsStart.ts
for (const r of NS_ROUNDS) SOURCE_LABEL[r.source] = `NIFTY Scalps Round ${r.round}`;      // nsRounds.ts
SOURCE_LABEL.nifty_scalps100 = "NIFTY Scalps Round 100";      // NS100: niftyScalps100Start.ts
SOURCE_LABEL.top_grade_2500 = "Top Grade 20 Strategies of 2,500 Rounds: NIFTY 50 Option Buying";      // R25: topGrade2500Start.ts
SOURCE_LABEL.top_grade_2750 = "Top Grade 20 Strategies of 2,750 Rounds: NIFTY 50 Option Buying";      // R27: topGrade2750Start.ts
SOURCE_LABEL.top_grade_2850 = "Top Grade 20 Strategies of 2,850 Rounds: NIFTY 50 Option Buying";      // R28: topGrade2850Start.ts
SOURCE_LABEL.top_grade_3000 = "Top Grade 20 Strategies of 3,000 Rounds: NIFTY 50 Option Buying";      // R30: topGrade3000Start.ts
SOURCE_LABEL.top_grade_4000 = "Top Grade 20 Strategies of 4,000 Rounds: NIFTY 50 Option Buying";      // R40: topGrade4000Start.ts
SOURCE_LABEL.top_grade_4161 = "Top Grade 20 Strategies of 4,161 Rounds: NIFTY 50 Option Buying";      // R41: topGrade4161Start.ts
SOURCE_LABEL.nifty_scalps50 = "NIFTY Scalps Round 50";
SOURCE_LABEL.nifty_round1000 = "NIFTY Round 1000 Top 20";
SOURCE_LABEL.nifty_round1900 = "NIFTY Round 1900 Top 20";
SOURCE_LABEL.yt200_videos = "NIFTY option buying, new videos";
SOURCE_LABEL.nifty_top_grade = "Top Grade NIFTY options";
SOURCE_LABEL.nifty_steady = "Steady NIFTY strategies";
SOURCE_LABEL.nifty_top10 = "Top 10 NIFTY strategies (2,000-round search)";
SOURCE_LABEL.gold_month_top20_10x = "Top 20 gold strategies of the month at 10x";
SOURCE_LABEL.triple_t = "Triple T, held longer (BTC and ETH)";
SOURCE_LABEL.btc_youtube = "Bitcoin from YouTube: best 60 (BTC)";
SOURCE_LABEL.btc_youtube_200 = "Bitcoin from YouTube: 200 more (BTC)";
SOURCE_LABEL.high_grade = "High Grade Strategies";
SOURCE_LABEL.stocks_intraday_top10 = "Stocks Intraday Top 10";
SOURCE_LABEL.cupid_share = "Cupid stocks day trading";
SOURCE_LABEL.strongest_shares = "20 strongest shares";
SOURCE_LABEL.momentum_nifty500 = "Momentum NIFTY 500: 5 strategies";
SOURCE_LABEL.btc_top_grades = "BTC Top Grades (BTC)";
SOURCE_LABEL.btc_top_grades_1x = "BTC Top Grades, normal";
SOURCE_LABEL.btc_top_grades_10x = "BTC Top Grades at 10x";
SOURCE_LABEL.btc_futures_top20 = "Top 20 BTC Futures, #11 to #20";      // BTF: btcFutures20Start.ts
SOURCE_LABEL.btc_futures_top20_all = "Top 20 BTC Futures, 2,000 rounds";      // BTF20: all twenty on one board
for (const s of FUT_SETS) SOURCE_LABEL[s.source] = `Top 20 BTC Futures, ${s.rounds} rounds`;      // btcFuturesSets.ts
for (const s of PAPER_SETS) SOURCE_LABEL[s.source] = s.label;      // paperSets.ts

/** The accounts, kept fresh for the whole page. An empty desk and an unreachable desk must not look the same. */
/** `tab`: the market whose accounts the page shows, read from its one ready-made file (boardPack.ts); "all": every market's, from the four
 *  files; nothing: the desk's whole answer. `ahead`: the other markets' files too, a moment later (a page with a tab for each). */
export function usePaperSummary(tab?: BoardTab, ahead = false): { summary: Summary | null; error: string | null; keptAt?: number } {
  const [summary, setSummary] = useState<Summary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [board, setBoard] = useState<{ tab: BoardTab; pack: Pack; late: boolean } | null>(null);
  const [direct, setDirect] = useState(false);       // there is no file, or its job has stopped: the desk itself is read, as before
  const useFile = !!tab && !direct;
  useEffect(() => {
    if (!tab) return;
    let live = true, newest = false, asked = 0, later = 0, on = false;
    const show = (pack: Pack) => {
      if (!live) return;
      setAsOption(pack.summary.status);
      const put = () => setBoard((b) => (b?.tab === tab && b.pack.at === pack.at && !b.late ? b : { tab, pack, late: packLate(pack) }));
      if (on) startTransition(put); else put();      // a refresh is worked out beside what the reader does
      on = true;
    };
    const have = packNow(tab);
    if (have) show(have); else void packKept(tab).then((p) => { if (p && !newest) show(p); });
    const read = async () => {
      asked = Date.now();
      try {
        const p = await loadPack(tab);
        newest = true;
        show(p);
        if (live) setDirect(false);
      } catch {
        if (live && !packGood(tab)) setDirect(true);
      }
    };
    void read().then(() => {      // the other tabs open at once too: their files are read ahead when this one is on the screen
      if (ahead && live && packNow(tab)) later = window.setTimeout(() => { for (const t of PACK_TABS) if (t !== tab) void packAhead(t).catch(() => undefined); }, 2500);
    });
    const again = () => { if (!document.hidden && Date.now() - asked > POLL_MS - 5000) void read(); };
    const t = setInterval(again, POLL_MS);
    document.addEventListener("visibilitychange", again);
    return () => { live = false; clearInterval(t); window.clearTimeout(later); document.removeEventListener("visibilitychange", again); };
  }, [tab, ahead]);
  const load = useCallback(async () => {
    try {
      const s = (await apiFetch("/api/premium-paper/summary")) as Summary;
      setAsOption(s?.status);
      setSummary(s);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not read the paper desk.");
    }
  }, []);
  useEffect(() => {
    if (useFile) return;
    load();
    const t = setInterval(load, POLL_MS);
    return () => clearInterval(t);
  }, [load, useFile]);
  // the file's figures, or the desk's once those are here; the rows below take their days from the same place
  const pack = tab && board?.tab === tab && !(direct && summary) ? board : null;
  if (tab !== undefined) packShown(pack?.pack ?? null);
  const filed = tab !== undefined;
  useEffect(() => (filed ? () => packShown(null) : undefined), [filed]);      // another module's boards, opened from here, read their own days
  if (pack) return { summary: pack.pack.summary, error: null, keptAt: pack.late || direct ? pack.pack.at : undefined };
  return useFile ? { summary: null, error: null } : { summary, error };
}

function EquityCurve({ curve, capital }: { curve: [string, number][]; capital: number }) {
  const [hover, setHover] = useState<number | null>(null);
  const pts = curve;
  if (pts.length < 2) return <p className="ps-foot">The equity curve appears after trades have closed on at least two days.</p>;
  const W = 640, H = 170, L = 72, R = 12, T = 12, B = 22;
  const vals = pts.map((p) => p[1]);
  const lo = Math.min(capital, ...vals), hi = Math.max(capital, ...vals);
  const span = hi - lo || 1;
  const X = (i: number) => L + (i / (pts.length - 1)) * (W - L - R);
  const Y = (y: number) => T + (1 - (y - lo) / span) * (H - T - B);
  const path = pts.map((p, i) => `${i ? "L" : "M"}${X(i).toFixed(1)},${Y(p[1]).toFixed(1)}`).join("");
  const pick = (clientX: number, el: SVGSVGElement) => {
    const r = el.getBoundingClientRect();
    const px = ((clientX - r.left) / r.width) * W;
    setHover(Math.max(0, Math.min(pts.length - 1, Math.round(((px - L) / (W - L - R)) * (pts.length - 1)))));
  };
  const h = hover;
  return (
    <div>
      <svg viewBox={`0 0 ${W} ${H}`} className="ps-curve-svg" role="img"
        aria-label={`Equity from ${rupees(capital)} to ${rupees(vals[vals.length - 1])} between ${day(pts[0][0])} and ${day(pts[pts.length - 1][0])}`}
        onMouseMove={(e) => pick(e.clientX, e.currentTarget)} onMouseLeave={() => setHover(null)}>
        <line x1={L} x2={W - R} y1={Y(capital)} y2={Y(capital)} className="ps-zero" />
        <text x={L - 6} y={Y(hi) + 3} textAnchor="end" className="ps-tick">{rupees(hi)}</text>
        <text x={L - 6} y={Y(lo) + 3} textAnchor="end" className="ps-tick">{rupees(lo)}</text>
        <path d={path} className="ps-line" />
        {h != null && (
          <>
            <line x1={X(h)} x2={X(h)} y1={T} y2={H - B} className="ps-cross" />
            <circle cx={X(h)} cy={Y(pts[h][1])} r={4} className="ps-dot" />
          </>
        )}
        <text x={L} y={H - 6} className="ps-tick">{day(pts[0][0])}</text>
        <text x={W - R} y={H - 6} textAnchor="end" className="ps-tick">{day(pts[pts.length - 1][0])}</text>
      </svg>
      <div className="ps-curve-tip">
        {h != null ? (<><b>{day(pts[h][0])}</b>: {rupees(pts[h][1])}, {pct(100 * (pts[h][1] / capital - 1))} since the start</>) : <span className="ps-faint">Hover the line for any day</span>}
      </div>
    </div>
  );
}

function AccountDetail({ a }: { a: Account }) {
  const [detail, setDetail] = useState<Detail | null>(null);
  const [trades, setTrades] = useState<Trade[]>([]);
  const [total, setTotal] = useState(0);
  const [read, setRead] = useState(0);        // records read so far; the index records behind option trades are read but not listed
  const [error, setError] = useState<string | null>(null);
  const [more, setMore] = useState(false);
  const stamp = a.updated_at;
  useEffect(() => {
    let live = true;
    (async () => {
      try {
        const [d, t] = await Promise.all([
          apiFetch(`/api/premium-paper/accounts/${encodeURIComponent(a.id)}`),
          apiFetch(`/api/premium-paper/accounts/${encodeURIComponent(a.id)}/trades?limit=100`),
        ]);
        if (live) {
          setDetail(d);
          setTrades(asShown(t.trades as Trade[]));
          setRead(t.trades.length);
          setTotal(t.total);
          setError(null);
        }
      } catch (e) {
        if (live) setError(e instanceof Error ? e.message : "Could not read this account.");
      }
    })();
    return () => { live = false; };
  }, [a.id, stamp]);
  const loadMore = async () => {
    setMore(true);
    try {
      const t = await apiFetch(`/api/premium-paper/accounts/${encodeURIComponent(a.id)}/trades?limit=200&offset=${read}`);
      setTrades((x) => [...x, ...asShown(t.trades as Trade[])]);
      setRead(read + t.trades.length);
      setTotal(t.total);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not read more trades.");
    } finally {
      setMore(false);
    }
  };
  if (error) return <p className="ps-foot ps-neg">{error}</p>;
  if (!detail) return <p className="ps-foot">Loading this account…</p>;
  const skipped = Object.entries(a.skipped || {}), by = detail.by_market ?? [];
  return (
    <div className="pd-detail">
      {detail.leverage != null && (
        <>
          <MarginTiles
            m={{ ...detail, capital: detail.capital, open_positions: detail.positions.length }}
            eligibility={`${(detail.equity_intraday_markets ?? []).join(", ") || "NSE intraday"} (MIS) · 20% margin; futures and options keep their own`} />
          <p className="ps-foot">
            Buying power is {detail.leverage}× the account&apos;s realised money ({rupees(detail.capital + detail.realised)}), which the stock pools size on.
            Each trade is still sized by its strategy&apos;s risk rule, so leverage only lets a position grow to 5× its slot when that rule allows it.
          </p>
        </>
      )}
      <div className="pd-detail-grid">
        <div className="pd-detail-curve">
          <h4>Equity, after costs</h4>
          <EquityCurve curve={detail.curve} capital={a.capital} />
        </div>
        <div>
          <h4>P&amp;L by market</h4>
          <table className="ps-table">
            <thead><tr><th>Market</th><th>Trades</th><th>P&amp;L</th></tr></thead>
            <tbody>
              {by.length === 0 && <tr><td colSpan={3} className="ps-faint">No trades yet on {a.markets.join(", ")}.</td></tr>}
              {by.map((m) => (
                <tr key={m.market}><td className="ps-name">{m.market}</td><td>{m.trades}</td><td className={tone(m.pnl)}>{inr(m.pnl)}</td></tr>
              ))}
            </tbody>
          </table>
          {skipped.length > 0 && (
            <p className="ps-foot">Signals this account could not size: {skipped.map(([k, n]) => `${n} (${k})`).join(", ")}.</p>
          )}
        </div>
      </div>
      {detail.positions.length > 0 && (
        <>
          <h4>Open positions</h4>
          <div className="ps-scroll">
            <table className="ps-table">
              <thead><tr><th>Instrument</th><th>Market</th><th>Side</th><th>Qty</th><th>Entered</th><th>Entry</th><th>Stop</th><th>Target</th><th>Last</th><th title="What the position is worth, in rupees">Value</th><th title="The account's money it blocks">Margin</th><th>P&amp;L</th></tr></thead>
              <tbody>
                {detail.positions.map((p, i) => (
                  <tr key={`${p.sym}-${p.entry_t}-${i}`}>
                    <td className="ps-name">{p.sym}</td><td>{p.mkt}</td><td>{p.side > 0 ? "Long" : "Short"}</td><td>{p.qty}</td><td>{istTime(p.entry_t)}</td>
                    <td>{price(p.entry)}</td><td>{price(p.stop)}</td><td>{price(p.target)}</td><td>{price(p.last)}</td>
                    <td>{p.value == null ? "—" : rupees(p.value)}</td><td>{p.margin == null ? "—" : rupees(p.margin)}</td>
                    <td className={tone(p.pnl)}>{inr(p.pnl)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
      <h4>Trades ({read < total ? `latest ${trades.length}` : trades.length})</h4>
      {trades.length === 0 ? <p className="ps-foot">No trades yet.</p> : (
        <div className="ps-scroll ps-tall">
          <table className="ps-table">
            <thead><tr><th>Entered (IST)</th><th>Instrument</th><th>Side</th><th>Qty</th><th>Entry</th><th>Exit</th><th>Left (IST)</th><th>Net P&amp;L</th><th>Why</th></tr></thead>
            <tbody>
              {trades.map((t) => (
                <tr key={t.id} className={t.skip ? "pd-skip" : ""}>
                  <td>{istTime(t.entry_t)}</td><td className="ps-name">{t.sym}</td><td>{t.side > 0 ? "Long" : "Short"}</td>
                  <td>{t.skip ? "—" : t.qty}</td><td>{price(t.entry)}</td><td>{t.open ? price(t.last) : price(t.exit)}</td>
                  <td>{t.open ? "—" : istTime(t.exit_t)}</td>
                  <td className={t.skip ? "" : tone(t.pnl)}>{t.skip ? "—" : inr(t.pnl ?? 0)}</td>
                  <td>{t.skip ? `Skipped: ${t.skip}` : `${REASON[t.reason] ?? t.reason}${t.sealed || t.open ? "" : " (provisional)"}`}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {read < total && (
        <button className="ps-chip pd-more" onClick={loadMore} disabled={more}>{more ? "Loading…" : "Show more"}</button>
      )}
    </div>
  );
}

const HAS_DD: FactorCol[] = ["dd"];      // the table has its own Max drawdown column

export default function PaperDesk({ summary, error, noOpen }: {
  summary: Summary | null; error: string | null;
  // Premium Strategies (10 Dec 2026, the owner: "disable this feature, not required"): a click on a row or its name
  // opens nothing and the page stays where it is, as on its market boards (Segments.tsx); View all details stays
  noOpen?: boolean;
}) {
  const [source, setSource] = useState("all");
  const [openId, setOpenId] = useState<string | null>(null);
  // "View all details": one account's day-by-day P&L analysis, over the page (DayByDay.tsx)
  const [pnlOf, setPnlOf] = useState<DbdTarget | null>(null);
  const closePnl = useCallback(() => setPnlOf(null), []);
  // "Also on Premium Crypto / Premium Gold Desk" under an account whose book trades on one (9 Dec 2026, DeltaSubDeskTag.tsx)
  const subTags = useSubDeskTags();
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 30000);
    return () => clearInterval(t);
  }, []);

  const detailRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (openId) detailRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [openId]);

  const accounts = useMemo(() => summary?.accounts ?? [], [summary]);
  const selected = accounts.find((a) => a.id === openId) ?? null;
  const counts = useMemo(() => {
    const c: Record<string, number> = { all: accounts.length };
    accounts.forEach((a) => { c[a.source] = (c[a.source] ?? 0) + 1; });
    return c;
  }, [accounts]);
  const rows = useMemo(() => accounts.filter((a) => source === "all" || a.source === source)
    .sort((a, b) => b.return_pct - a.return_pct || a.id.localeCompare(b.id, "en", { numeric: true })), [accounts, source]);
  // Ranked among the accounts shown (the source chip picks the board), on the desk's account figures (rank.ts).
  // The risk-adjusted rank (RiskRank.tsx, rankEngine.ts), among the accounts shown (the source chip picks the board):
  // each account's whole day-by-day record, all its markets together.
  const specs = useMemo<RiskSpec[]>(() => rows.map((a) => ({
    key: a.id, acct: a, id: a.id, mkt: null,
    markets: a.markets.map((m) => ({ start: startOf(a.source, a.id, m, summary?.status as StartStatus), market: m, source: a.source, id: a.id })),
    feeds: ((summary?.status as { books?: Record<string, { feed?: string }[]> } | undefined)?.books?.[a.id] ?? [])
      .map((b) => b.feed ?? "").filter(Boolean),
  })), [rows, summary]);
  const risk = useRiskBoard(specs, summary?.status);
  const board = risk.board;
  const ranked = useMemo(() => sortByRisk(rows, board, (a) => a.id), [rows, board]);
  // The desk's daily performance (5 Dec 2026): every account shown (the source chip's), all its markets, added up
  const members = useMemo<GroupMember[]>(() => rows.map((a) => ({ trades: risk.data?.get(a.id), days: packedDays(a.id, null), mkt: null, capital: a.capital || 1000000 })),
    [rows, risk.data]);
  const draw = useDrawnRows(ranked.length, source);      // the first ones, the rest as you scroll (lbRows.ts)
  const start = summary?.status?.paper_start;
  const traded = accounts.filter((a) => a.closed + a.open > 0);
  const green = traded.filter((a) => a.equity > a.capital).length;
  const red = traded.filter((a) => a.equity < a.capital).length;
  const closed = accounts.reduce((s, a) => s + a.closed, 0);
  const openPos = accounts.reduce((s, a) => s + a.open, 0);
  const small = accounts.filter((a) => a.capital === 100000).length;          // the daily-win scalps start with Rs 1 lakh
  const today = new Date(now + 19800000).toISOString().slice(0, 10);
  const groups = summary?.status?.groups ?? {};

  if (error && !summary) {
    return <GlassPanel title="Paper trading"><p className="ps-foot ps-neg">Could not read the paper desk: {error}</p></GlassPanel>;
  }
  if (!summary) return <GlassPanel title="Paper trading"><p className="ps-foot">Loading the accounts…</p></GlassPanel>;
  if (!accounts.length) {
    return (
      <GlassPanel title="Paper trading">
        <p className="ps-foot">The paper desk has not written its accounts yet. It creates all of them, at ₹10,00,000 each, when its service starts.</p>
      </GlassPanel>
    );
  }
  return (
    <>
      {start && today < start && (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">Starts {day(start)}</span>
          <span>
            Forward paper trading begins on {day(start)} 2026
            {summary?.status?.btc_start ? `; the bitcoin strategies, which trade all week, started on ${istTime(Date.parse(summary.status.btc_start) / 1000)} IST` : ""}.
            {" "}Every other account holds its ₹10,00,000 until then; nothing is back-filled, so each result will come only from days no test has seen.
          </span>
        </div>
      )}
      <div className="pd-tiles">
        <div className="pd-tile"><span className="ps-stat-label">Accounts</span><span className="pd-tile-val">{accounts.length}</span><span className="pd-tile-sub">₹10,00,000 each{small ? ` (${small} with ₹1,00,000)` : ""}</span></div>
        <div className="pd-tile"><span className="ps-stat-label">In profit / in loss</span><span className="pd-tile-val">{green} / {red}</span><span className="pd-tile-sub">of {traded.length} that have traded</span></div>
        <div className="pd-tile"><span className="ps-stat-label">Trades closed</span><span className="pd-tile-val">{closed.toLocaleString("en-US")}</span><span className="pd-tile-sub">after all costs</span></div>
        <div className="pd-tile"><span className="ps-stat-label">Open positions</span><span className="pd-tile-val">{openPos}</span><span className="pd-tile-sub">marked to the last bar</span></div>
      </div>

      <GroupDays members={members} ready={!!risk.data} loaded={risk.loaded} total={risk.total} where="on every market they trade"
        what={source === "all" ? "every account on the desk together, all markets" : `the ${SOURCE_LABEL[source] ?? source} accounts together, all markets`} />

      {selected && (
        <div ref={detailRef} className="pd-selected">
          <GlassPanel title={`${selected.id} ${selected.name}`} note={selected.channel}>
            <button className="ps-chip pd-close" onClick={() => setOpenId(null)}>Close</button>
            <AccountDetail a={selected} />
          </GlassPanel>
        </div>
      )}

      <GlassPanel title="Every strategy's account" note={noOpen ? "ranked · click a heading to sort" : "ranked · click a row for its trades · click a heading to sort"}>
        <div className="ps-chips">
          {["all", "btc_top_grades", "youtube_gold_scalp", "youtube_gold_100", "youtube_gold_50", "youtube_gold_v2", "youtube_gold", "youtube_traderoom", "youtube_shortlist", "vwap", "booming_bulls", "youtube_top20", "crypto_playlist", "sniper_headshot", "youtube_channels11", "youtube_channels20", "liquidity_sweep"].map((k) => (
            <button key={k} className={`ps-chip${source === k ? " on" : ""}`} onClick={() => setSource(k)}>
              {k === "all" ? "All" : SOURCE_LABEL[k]} · {counts[k] ?? 0}
            </button>
          ))}
        </div>
        <RiskRankNote board={board} loaded={risk.loaded} total={risk.total} failed={risk.failed}
          scope={source === "all" ? "against every account on the desk (all markets together; each market tab ranks within one market)" : `against the other ${SOURCE_LABEL[source] ?? source} accounts`} />
        <ScrollBox className="ps-scroll">
          <table className="ps-table pd-table" {...draw.table}>
            <thead>
              <tr><RiskRankTh /><th>Strategy</th><th>Markets</th><th title="The strategy's own paper account">Capital</th><th>Equity</th><th>P&amp;L</th><th title="Net P&L after all costs, closed and open, as a share of the capital">Total return</th><th title={TRADED_TITLE}>Trading days</th><th title={AVG_RET_TITLE}>Avg daily return</th><th title={AVG_RS_TITLE}>Avg daily profit</th><FactorThs skip={HAS_DD} /><th title="One box per day this strategy closed a trade: the number is the day of the month, boxes read oldest to latest (left to right, then the next row) under each month, the latest day is outlined; the latest 12 show, +N more days shows the rest; green in profit, red in loss, grey flat">Daily performance</th><th title={MONTH_HEAD_TITLE}>Monthly performance</th><th title={EQ_HEAD_TITLE}>Equity curve</th><th title="Days in profit, of the days with a closed trade">Win days</th><th title="Days in loss, of the days with a closed trade">Loss days</th><th title="Days in profit as a share of the days with a closed trade; the bar shows profit, flat and loss days">Win/Loss %</th><th>Today</th><th>Trades</th><th>Win rate</th><th>Max drawdown</th><th>Open</th></tr>
            </thead>
            <tbody>
              {ranked.slice(0, draw.n).flatMap((a) => {
                const pnl = a.equity - a.capital;
                const isOpen = openId === a.id;
                return [
                  <tr key={a.id} className={`pd-row${isOpen ? " on" : ""}${noOpen ? " sg-still" : ""}`}
                    onClick={noOpen ? undefined : () => setOpenId(isOpen ? null : a.id)}>
                    <RiskRankTd board={board} id={a.id} />
                    <td>
                      {noOpen ? (
                        <span className="pd-name sg-still"><span className="pd-id">{a.id}</span> {a.name}</span>
                      ) : (
                        <button className="pd-name" aria-expanded={isOpen} onClick={(e) => { e.stopPropagation(); setOpenId(isOpen ? null : a.id); }}>
                          <span className="pd-id">{a.id}</span> {a.name}
                        </button>
                      )}
                      <div className="pd-sub">{a.channel}</div>
                      <DeltaSubDeskTags list={subTags?.acct.get(a.id)} />
                      <button className="ps-chip dbd-open" title="Day-by-day P&L, cumulative curve, win rates, drawdown and projection"
                        onClick={(e) => { e.stopPropagation(); setPnlOf({ id: a.id, name: a.name, capital: a.capital, channel: a.channel, stamp: a.updated_at,
                          risk: board?.rows[a.id] ? { row: board.rows[a.id], n: board.n } : undefined }); }}>
                        View all details
                      </button>
                    </td>
                    <td className="pd-mkts">{a.markets.join(", ")}</td>
                    <td>{a.capital ? rupees(a.capital) : "N/A"}</td>
                    <td>{rupees(a.equity)}</td>
                    <td className={tone(pnl)}>{inr(pnl)}</td>
                    <td className={`ps-strong ${tone(a.return_pct)}`}>{a.capital ? pct(a.return_pct) : "N/A"}</td>
                    {/* every market of the account together: a day on which it closed trades on two of them counts once */}
                    <TradedDayTds id={a.id} mkt={null} closed={a.closed} net={pnl} capital={a.capital} />
                    <PaperFactorTds id={a.id} mkt={null} closed={a.closed} net={pnl} capital={a.capital} ddPct={a.max_dd_pct} skip={HAS_DD} />
                    <DayCells id={a.id} stamp={a.updated_at} mkt={null} capital={a.capital || 1000000} pick={{ board: "premium|accounts", name: a.name, market: a.markets.join(", "), net: a.realised, trades: a.closed }}
                      extra={(ds, st, near) => <MonthEquityTds id={a.id} label={`${a.id} ${a.name ?? ""}`} days={ds} state={st} near={near}
                        capital={a.capital || 1000000} money={inr} />} />
                    <td className={tone(a.today_pnl)}>{a.today_pnl ? inr(a.today_pnl) : "—"}</td>
                    <td>{a.closed + a.open}</td>
                    <td>{a.win_rate == null ? "—" : `${a.win_rate.toFixed(1)}%`}</td>
                    <td>{a.closed ? `${a.max_dd_pct.toFixed(1)}%` : "—"}</td>
                    <td>{a.open || "—"}</td>
                  </tr>,
                ];
              })}
            </tbody>
          </table>
        </ScrollBox>
        {draw.more && <p className="ps-foot" ref={draw.end}>{draw.all ? "More accounts follow as you scroll. " : `${draw.n} of ${ranked.length} accounts drawn; the next ones follow as you scroll. `}<button className="ps-chip" onClick={draw.showAll}>Show all</button></p>}
        <p className="ps-foot"><DayLegend /></p>
        <p className="ps-foot">
          Today&apos;s figures are provisional until the session&apos;s bars are final; trades are then sealed and never rewritten. Dollar markets are converted to rupees at the entry date&apos;s rate.
        </p>
        <p className="ps-foot">{`${DAYS_NOTE} ${FACTOR_NOTE}`}</p>
      </GlassPanel>

      {pnlOf && <DayByDay target={pnlOf} onClose={closePnl} />}

      <GlassPanel title="Feed status">
        <div className="pd-feeds">
          {Object.entries(GROUP_LABEL).map(([k, label]) => {
            const g = groups[k];
            return (
              <div key={k} className="pd-feed">
                <span className="pd-feed-name">{label}</span>
                <span className={g && !g.ok ? "ps-neg" : "ps-faint"}>{!g ? "not run yet" : g.ok ? `checked ${ago(g.at, now)}` : `last check failed ${ago(g.at, now)}`}</span>
              </div>
            );
          })}
        </div>
      </GlassPanel>
    </>
  );
}
