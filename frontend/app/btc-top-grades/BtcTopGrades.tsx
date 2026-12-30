"use client";

// BTC Top Grades Strategies (26 Dec 2026), directly below Gold BACKTESTING, as the owner asked: "create a module below Gold Backtesting module, name
// it BTC Top Grades strategies, add these 10 strategies for paper trading, add two sets: 1 is normal, no leverage, and 2nd is 10x leverage; add all
// the strategy table features we have in the Premium Strategies module, and this module should look like it; allocate 10 lakh per strategy".
// The ten best accounts of round 2,200 of the bitcoin futures swing search, as twenty paper accounts on the Premium paper desk (source btc_top_grades,
// premium-paper-service/btc_top_grades.py). The boards are the Premium Strategies page's own (../premium-strategies/Segments.tsx), one a set, with
// everything their tables have there. The backtests and the rules load when their tab is opened. This page itself sends nothing.
// 30 Dec 2026, the owner: "add all the paper trading strategies here to the Premium Strategies module also, do not remove from here": the same content is
// that module's tab Crypto > BTC Top Grades Strategies (`inside`: no page title, and the tab is not written into the address).
import dynamic from "next/dynamic";
import { useEffect, useMemo, useState } from "react";
import PageHeader from "../../components/PageHeader";
import { BTG, BTG_NORMAL, BTG_START, BTG_TEN } from "../premium-strategies/btcTopGradesStart";
import { inr, istTime, pct, rupees, tone } from "../premium-strategies/format";
import type { Account, Summary } from "../premium-strategies/PaperDesk";
import PsBoardStyles from "../premium-strategies/PsBoardStyles";
import Segments, { PremiumBoardLayout } from "../premium-strategies/Segments";

const Loading = ({ what }: { what: string }) => <p className="ps-foot">{`Loading ${what}…`}</p>;
const Backtest = dynamic(() => import("./Backtest"), { ssr: false, loading: () => <Loading what="the backtests" /> });
const Teams = dynamic(() => import("./Teams"), { ssr: false, loading: () => <Loading what="the strategies" /> });

type Tab = "normal" | "ten" | "backtest" | "inside";
const TABS: { id: Tab; label: string }[] = [
  { id: "normal", label: "Normal, no leverage" },
  { id: "ten", label: "10x leverage" },
  { id: "backtest", label: "Backtest results" },
  { id: "inside", label: "What is inside" },
];

/** One set's ten accounts added up. */
function SetCard({ title, sub, rows, on, open }: { title: string; sub: string; rows: Account[]; on: boolean; open: () => void }) {
  const capital = rows.reduce((a, r) => a + r.capital, 0), pnl = rows.reduce((a, r) => a + r.equity - r.capital, 0);
  const sum = (k: "closed" | "open") => rows.reduce((a, r) => a + r[k], 0);
  const up = rows.filter((r) => r.equity > r.capital).length, down = rows.filter((r) => r.equity < r.capital).length;
  return (
    <button type="button" className={`btg-set${on ? " on" : ""}`} aria-pressed={on} onClick={open}>
      <span className="btg-set-top"><b>{title}</b><span>{sub}</span></span>
      {rows.length && !sum("closed") && !sum("open") ? (<>
        <span className="btg-set-val">{rupees(capital)}</span>
        <span className="btg-set-sub">{`${rows.length} accounts, no trade yet`}</span>
      </>) : rows.length ? (<>
        <span className={`btg-set-val ${tone(pnl)}`}>{pnl ? `${inr(pnl)} (${pct((100 * pnl) / capital)})` : "₹0"}</span>
        <span className="btg-set-sub">{`${rupees(capital)} is now ${rupees(capital + pnl)} · ${up} in profit, ${down} in loss`}</span>
        <span className="btg-set-sub">{`${sum("closed")} trades closed · ${sum("open")} open now`}</span>
      </>) : <span className="btg-set-sub">Loading the accounts…</span>}
    </button>
  );
}

export default function BtcTopGrades({ summary, error, inside = false }: { summary: Summary | null; error: string | null; inside?: boolean }) {
  const [tab, setTab] = useState<Tab>("normal");
  useEffect(() => {                      // ?tab=ten opens that tab; read once the page is on screen
    if (inside) return;
    const q = new URLSearchParams(window.location.search).get("tab");
    if (TABS.some((t) => t.id === q)) setTab(q as Tab);
  }, [inside]);
  const open = (t: Tab) => {
    setTab(t);
    if (!inside) window.history.replaceState(null, "", `${window.location.pathname}${t === "normal" ? "" : `?tab=${t}`}`);
  };
  const sets = useMemo(() => {
    const mine = (summary?.accounts ?? []).filter((a) => a.source === BTG);
    return { normal: mine.filter((a) => !a.id.endsWith("-10X")), ten: mine.filter((a) => a.id.endsWith("-10X")) };
  }, [summary]);
  const none = !!summary && !sets.normal.length && !sets.ten.length;

  // every board as on the Premium Strategies page: the day columns also right after Trades, trading days and win rate in Status
  return (
    <PremiumBoardLayout.Provider value={true}>
      <div className={inside ? "btg ps-gap" : "ps-page btg"}>
        {!inside && (
          <PageHeader
            crumb="BTC Top Grades Strategies"
            title="BTC Top Grades Strategies"
            subtitle="The ten best accounts of the bitcoin futures search (round 2,200), paper trading on Delta's live BTCUSD price in two sets: normal and 10x. ₹10,00,000 each."
          />
        )}
        <div className="ps-banner" role="note">
          <span className="ps-pill ps-pill-warn">Paper only</span>
          <span>
            <b>Not proven.</b>{" These ten were picked because they made the most from 25 December 2024 to 24 December 2026. On 2017 to 2024, which the search had not seen, "}
            {"the first one made +20% in eight years (bitcoin: +9,552%) and lost money in five of them. The trades from "}{istTime(Date.parse(BTG_START) / 1000)}{" IST on are the real test."}
          </span>
        </div>
        <div className="btg-sets">
          <SetCard title="Set 1: normal" sub="own money, no leverage" rows={sets.normal} on={tab === "normal"} open={() => open("normal")} />
          <SetCard title="Set 2: 10x leverage" sub="up to ten times the money in a trade" rows={sets.ten} on={tab === "ten"} open={() => open("ten")} />
        </div>
        <div className="ps-tabs" role="tablist" aria-label="BTC Top Grades Strategies">
          {TABS.map((t) => (
            <button key={t.id} type="button" role="tab" aria-selected={tab === t.id} className={`ps-tab${tab === t.id ? " on" : ""}`} onClick={() => open(t.id)}>{t.label}</button>
          ))}
        </div>
        {none && (tab === "normal" || tab === "ten") && <p className="ps-foot">The paper desk has not written these accounts yet. It does so within a few minutes of their start.</p>}
        {/* keyed: a board keeps nothing of the one before it */}
        {tab === "normal" && <Segments key={BTG_NORMAL} market="crypto" summary={summary} error={error} lockStudy={BTG_NORMAL} deltaLive />}
        {tab === "ten" && <Segments key={BTG_TEN} market="crypto" summary={summary} error={error} lockStudy={BTG_TEN} deltaLive />}
        {tab === "backtest" && <Backtest />}
        {tab === "inside" && <Teams />}
        {!inside && <PsBoardStyles />}
        <style jsx global>{`
          .btg-sets { display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 12px; }
          .btg-set { display: flex; flex-direction: column; gap: 5px; padding: 14px 16px; border-radius: 12px; background: var(--panel); border: 1px solid var(--panel-border);
                     font: inherit; color: var(--text); text-align: left; cursor: pointer; }
          .btg-set:hover { border-color: var(--panel-border-hover); }
          .btg-set.on { border-color: var(--purple); }
          .btg-set-top { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 2px 12px; font-size: 13px; }
          .btg-set-top > span { color: var(--text-muted); font-size: 12px; }
          .btg-set-val { font-size: 22px; font-weight: 800; font-variant-numeric: tabular-nums; }
          .btg-set-sub { font-size: 12px; color: var(--text-muted); font-variant-numeric: tabular-nums; }
          .btg-p { margin: 0 0 10px; font-size: 13px; line-height: 1.6; color: var(--text-muted); max-width: 980px; }
          .btg-p b, .btg-ul b { color: var(--text); }
          .btg-ul { margin: 0 0 10px; padding: 0 0 0 16px; font-size: 12.5px; line-height: 1.6; color: var(--text-muted); max-width: 980px; }
          .btg .ps-table tfoot td { font-weight: 800; background: var(--canvas-soft); color: var(--text); }
          .btg .ps-table td.btg-all { font-weight: 800; background: var(--canvas-soft); }
          .btg .ps-table .btg-l { text-align: left; }
          .btg .btg-tall { max-height: 560px; overflow: auto; }
          .btg .btg-tall thead th { position: sticky; top: 0; z-index: 1; background: var(--panel); }
          .btg-more { margin-top: 12px; }
          .btg-more > summary { cursor: pointer; font-size: 13px; font-weight: 700; color: var(--brand); padding: 6px 0; }
          .btg-rules td { white-space: normal; vertical-align: top; font-size: 12px; line-height: 1.45; text-align: left; }
          .btg-rules th { text-align: left; }
          .btg-rules .btg-how { min-width: 300px; }
          .btg-rules .btg-mid { min-width: 150px; }
          .btg-ideas { margin: 0; font-size: 12.5px; line-height: 1.55; }
          .btg-ideas > div { display: grid; grid-template-columns: 210px minmax(0, 1fr); gap: 12px; padding: 7px 0; border-bottom: 1px solid var(--panel-border); }
          .btg-ideas dt { font-weight: 700; }
          .btg-ideas dd { margin: 0; color: var(--text-muted); }
          .btg .btg-wide th, .btg .btg-wide td { padding-left: 7px; padding-right: 7px; }
          @media (max-width: 640px) {
            .btg-ideas > div { grid-template-columns: minmax(0, 1fr); gap: 2px; }
            .btg .panel .panel-head { flex-wrap: wrap; row-gap: 2px; }
            .btg .panel .panel-note { white-space: normal; }
          }
        `}</style>
      </div>
    </PremiumBoardLayout.Provider>
  );
}
