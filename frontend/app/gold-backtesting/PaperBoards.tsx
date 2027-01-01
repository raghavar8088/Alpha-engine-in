"use client";

// Gold BACKTESTING -> Paper trading (25 Dec 2026, the owner: "add this top 20 of top 20 versions for the paper trading in this module"): the
// Premium paper desk's own live boards (../premium-strategies/Segments.tsx) for this session's gold accounts, each with the write-up Premium
// Strategies shows under it, and for the 400 versions their backtest beside what paper has done so far. The same accounts as on Premium
// Strategies -> Gold: read only, paper money, and the boards' real-money controls (deltaLive) are left off.
// 30 Dec 2026, the owner: "add all the paper trading strategies here to the Premium Strategies module also, do not remove from here": the same boards are that
// module's tab Gold > Gold BACKTESTING (`Boards`, which takes the accounts the page has already read).
import dynamic from "next/dynamic";
import Link from "next/link";
import { useMemo, useState, type ReactNode } from "react";
import GlassPanel from "../../components/GlassPanel";
import { inr, istTime, tone } from "../premium-strategies/format";
import { usePaperSummary, type Account, type Summary } from "../premium-strategies/PaperDesk";
import Segments, { PremiumBoardLayout } from "../premium-strategies/Segments";
import { startOf, type StartStatus } from "../premium-strategies/tradingDays";
import { CCI2_START, CCI_START } from "../premium-strategies/cciGoldStart";
import { G56_START } from "../premium-strategies/gold56Start";
import { GT10_START, GT_START } from "../premium-strategies/goldTunedStart";
import { count, FileState, istFull, MoneyTd, nameOf, NameTds, NameThs, pc, shortName, useGbFile, useRows } from "./GbShell";
import { CAPITAL, FIRST_DAY, LAST_DAY, type BtRow, type GbFile, type GbIndex } from "./gbData";
import LongBody from "../../components/leaderboard/LongBody";

const Loading = ({ what }: { what: string }) => <p className="ps-foot">{`Loading ${what}…`}</p>;
const GoldTuned10 = dynamic(() => import("../premium-strategies/GoldTuned10"), { ssr: false, loading: () => <Loading what="the backtest at 10x" /> });
const Gold56 = dynamic(() => import("../premium-strategies/Gold56"), { ssr: false, loading: () => <Loading what="the gold studies' backtests" /> });
const CciGold = dynamic(() => import("../premium-strategies/CciGold"), { ssr: false, loading: () => <Loading what="the SF0451 versions' backtests" /> });

export type PaperStudy = "gold_tuned_versions" | "gold_tuned_10x" | "gold56_versions" | "sf0451_versions";
const BOARDS: { study: PaperStudy; label: string; since: () => string }[] = [
  { study: "gold_tuned_versions", label: "Top 20 versions of the 20 strategies, 1x", since: () => `since ${istFull(GT_START)}` },
  { study: "gold_tuned_10x", label: "The best 50 at 10x", since: () => `since ${istFull(GT10_START)}` },
  { study: "gold56_versions", label: "Gold studies: originals, versions, groups", since: () => `since ${istFull(G56_START)}` },
  { study: "sf0451_versions", label: "SF0451 versions", since: () => `since ${istFull(CCI_START)} (the eight added later: since ${istFull(CCI2_START)})` },
];

/** One strategy's book on one market, as the desk's status writes it (the part this page reads). */
type Book = { market: string; segment: string; state: string; closed: number; wins: number; pnl: number; open: number; unrealised: number };
const booksOf = (summary: Summary | null) => (summary?.status as { books?: Record<string, Book[]> } | undefined)?.books ?? {};

const STATE: Record<string, [string, string]> = {
  "in trade": ["In a trade", "trade"], live: ["Live", "live"], running: ["Running", "live"], armed: ["Armed", ""], waiting: ["Waiting", ""],
  closed: ["Market closed", ""], stale: ["Stale data", "bad"], "no data": ["No data", "bad"], error: ["Error", "bad"],
};
const TEST_DAYS = (Date.parse(LAST_DAY) - Date.parse(FIRST_DAY)) / 86_400_000 + 1;

type Line = { row: BtRow; orig: boolean; acct: Account | null; id: string; book: Book | null; since: number | null };      // since: epoch ms

/** The paper account of a version, GLD-SF0466-V285, or of an original: GLD-SF0466, or its older plain id (CP-22). */
function lineOf(row: BtRow, byId: Map<string, Account>, books: Record<string, Book[]>, status: StartStatus | undefined): Line {
  const orig = row.v === "original";
  const ids = orig ? [`GLD-${row.s}`, row.s] : [`GLD-${row.s}-${row.v}`];
  const id = ids.find((x) => byId.has(x)) ?? ids[orig && !row.s.startsWith("SF") ? 1 : 0];
  const acct = byId.get(id) ?? null;
  const book = (books[id] ?? []).find((b) => b.segment === "gold") ?? null;       // its gold trades only: some originals trade other markets too
  const from = acct ? startOf(acct.source, id, book?.market ?? "gold", status) : null;      // a bare date is that Indian day's midnight
  return { row, orig, acct, id, book, since: from ? Date.parse(from.length === 10 ? `${from}T00:00:00+05:30` : from) : null };
}

/** The 400 versions, and each strategy's original above its own, with their backtest beside what their paper accounts have done so far. */
function Compare({ summary, index }: { summary: Summary; index: GbIndex }) {
  const file = useGbFile<GbFile>("top20");
  const rows = useRows(file.data, index);
  const [sid, setSid] = useState("all");
  const [traded, setTraded] = useState(false);
  const [now] = useState(() => Date.now());
  const lines = useMemo(() => {
    if (!rows) return null;
    const byId = new Map(summary.accounts.map((a) => [a.id, a] as const));
    return rows.map((r) => lineOf(r, byId, booksOf(summary), summary.status));
  }, [rows, summary]);
  if (!lines) return <FileState what="Backtest against paper so far" error={file.error} retry={file.retry} />;

  const sids = [...new Set(lines.map((x) => x.row.s))];
  const mine = lines.filter((x) => !x.orig);
  const found = mine.filter((x) => x.acct);
  const busy = found.filter((x) => (x.book?.closed ?? 0) + (x.book?.open ?? 0) > 0);
  const sum = found.reduce((a, x) => a + (x.book ? x.book.pnl + x.book.unrealised : 0), 0);
  const closed = found.reduce((a, x) => a + (x.book?.closed ?? 0), 0);
  const shown = lines.filter((x) => (sid === "all" || x.row.s === sid) && (!traded || (x.book?.closed ?? 0) + (x.book?.open ?? 0) > 0));
  return (
    // the board's own note links here ("the 20 backtest tables are below the board"): these are those tables' rows, one after another
    <div id="gold-tuned-tables">
      <GlassPanel title="Backtest against paper so far" note={`${count(lines.length)} rows · Rs 10 lakh each · 1x`}>
        <p className="gb-p">
          <b>{`${count(found.length)} of ${count(mine.length)} versions have their paper account.`}</b>{" "}
          {busy.length ? `${count(busy.length)} of them have traded: ${count(closed)} trades closed, ` : "None of them has traded yet: "}
          <b className={tone(sum)}>{sum ? inr(sum) : "₹0"}</b>{" so far, all together."}
        </p>
        <ul className="gb-ul">
          <li>The backtest is 1 June to 18 December 2026. A few days of paper trades cannot confirm or break it; the column &quot;Backtest&apos;s pace&quot; says what the backtest made, on average, in as many days as the paper account has run.</li>
          <li>The grey rows are the originals. Their paper accounts started earlier, so do not compare them with their versions.</li>
        </ul>
        <div className="gb-filters">
          <label>Strategy{" "}
            <select value={sid} onChange={(e) => setSid(e.target.value)}>
              <option value="all">{`All ${sids.length}`}</option>
              {sids.map((x) => <option key={x} value={x}>{`${x} · ${shortName(nameOf(index, x))}`}</option>)}
            </select>
          </label>
          <label><input type="checkbox" checked={traded} onChange={(e) => setTraded(e.target.checked)} />With a paper trade only</label>
        </div>
        <div className="gb-box">
          <table className="gb-tbl">
            <thead>
              <tr>
                <NameThs />
                <th scope="col">Paper so far</th>
                <th scope="col">Backtest&apos;s pace, same days</th>
                <th scope="col">Backtest, 1 Jun – 18 Dec</th>
                <th scope="col">Paper trades closed</th>
                <th scope="col">Open now</th>
                <th scope="col">Paper trades won</th>
                <th scope="col">Backtest trades</th>
                <th scope="col">Paper since</th>
                <th scope="col" className="l">State now</th>
                <th scope="col" className="l">Paper account</th>
              </tr>
            </thead>
            <LongBody rows={shown}>
              {(x) => {
                const run = x.row.at(1);
                const pnl = x.book ? x.book.pnl + x.book.unrealised : null;
                const days = x.since ? Math.max(0, (now - x.since) / 86_400_000) : null;
                const pace = days == null ? null : (run.pct * days) / TEST_DAYS;
                const [state, cls] = x.book ? STATE[x.book.state] ?? [x.book.state, ""] : x.acct ? ["No status yet", "bad"] : ["No account", "bad"];
                return (
                  <tr key={x.row.id} className={x.orig ? "gb-orig" : undefined}>
                    <NameTds sid={x.row.s} name={nameOf(index, x.row.s)} version={x.orig ? "Original" : x.row.v} />
                    {pnl == null ? <td data-sort=""><span className="gb-dim">no account</span></td> : pnl === 0 && !x.book?.closed && !x.book?.open ? <td data-sort={0}><span className="gb-dim">no trade yet</span></td>
                      : <MoneyTd x={(100 * pnl) / CAPITAL} rs={pnl} strong />}
                    <td className={tone(pace)} data-sort={pace ?? ""}>{pc(pace)}{days != null && <span className="gb-rs">{`${days < 10 ? days.toFixed(1) : Math.round(days)} days`}</span>}</td>
                    <MoneyTd x={run.pct} rs={run.end - CAPITAL} strong />
                    <td>{x.book ? count(x.book.closed) : "—"}</td>
                    <td>{x.book ? count(x.book.open) : "—"}</td>
                    <td data-sort={x.book?.closed ? x.book.wins / x.book.closed : ""}>{x.book?.closed ? `${count(x.book.wins)} of ${count(x.book.closed)}` : "—"}</td>
                    <td>{count(x.row.trades.length)}</td>
                    <td data-sort={x.since ?? ""}>
                      {x.since ? istTime(x.since / 1000) : "—"}
                      {x.orig && x.since && <span className="gb-rs">started earlier</span>}
                    </td>
                    <td className="l"><span className={`gb-state ${cls}`}>{state}</span></td>
                    <td className="l">{x.acct ? x.id : <span className="gb-dim">none</span>}</td>
                  </tr>
                );
              }}
            </LongBody>
          </table>
        </div>
        {!shown.length && <p className="ps-foot">{traded ? "No paper trade yet." : "Nothing to show."}</p>}
        <p className="ps-foot">
          &quot;Paper so far&quot; counts closed trades and the open ones at the last price, after costs. A strategy that also trades other markets shows its gold trades only.
        </p>
      </GlassPanel>
    </div>
  );
}

export default function PaperBoards({ index, start }: { index: GbIndex | null; start?: PaperStudy }) {
  const { summary, error } = usePaperSummary("gold");
  return <Boards index={index} start={start} summary={summary} error={error} home={<>the same accounts as on <Link href="/premium-strategies" prefetch={false}>Premium Strategies › Gold</Link></>} />;
}

/** The four boards; `home`: where else these accounts are shown. */
export function Boards({ index, start = "gold_tuned_versions", summary, error, home }: { index: GbIndex | null; start?: PaperStudy; summary: Summary | null; error: string | null; home: ReactNode }) {
  const [study, setStudy] = useState<PaperStudy>(start);
  const counts = useMemo(() => {
    const src = new Map((summary?.accounts ?? []).map((a) => [a.id, a.source] as const));
    const n: Record<string, number> = {};
    Object.entries(booksOf(summary)).forEach(([id, bs]) => { if (bs.some((b) => b.segment === "gold")) { const k = src.get(id) ?? "other"; n[k] = (n[k] ?? 0) + 1; } });
    return n;
  }, [summary]);
  const board = BOARDS.find((b) => b.study === study) ?? BOARDS[0];
  return (
    <PremiumBoardLayout.Provider value={true}>
      <div className="ps-chips" role="tablist" aria-label="Paper accounts">
        {BOARDS.map((b) => (
          <button key={b.study} type="button" role="tab" aria-selected={study === b.study} className={`ps-chip${study === b.study ? " on" : ""}`} onClick={() => setStudy(b.study)}>
            {`${b.label}${counts[b.study] ? ` · ${count(counts[b.study])}` : ""}`}
          </button>
        ))}
      </div>
      <p className="gb-p">
        <b>{`${counts[study] ? `${count(counts[study])} accounts` : "Accounts"}, paper money, Rs 10 lakh each.`}</b>{" "}
        {`They have traded forward on Delta's live gold price ${board.since()}. They are `}{home}.
      </p>
      {/* keyed: a board keeps nothing of the one before it */}
      <Segments key={study} market="gold" summary={summary} error={error} lockStudy={study} />
      {study === "gold_tuned_versions" && summary && index && <Compare summary={summary} index={index} />}
      {study === "gold_tuned_10x" && <GoldTuned10 />}
      {study === "gold56_versions" && <Gold56 />}
      {study === "sf0451_versions" && <CciGold />}
    </PremiumBoardLayout.Provider>
  );
}
