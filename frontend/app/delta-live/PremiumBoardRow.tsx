"use client";

// What fills a strategy's Premium Strategies View (PremiumUnder.tsx): the Premium Strategies board's own head and cells
// (Segments.tsx BoardHead, BoardCells), from the same ready-made file (boardPack.ts) and ranked among the same strategies
// (RiskRank.tsx), so every figure is the one that page shows at that minute.
import { useCallback, useEffect, useMemo, useState, useSyncExternalStore } from "react";
import { createPortal } from "react-dom";
import DayByDay, { type DbdTarget } from "../premium-strategies/DayByDay";
import PsBoardStyles from "../premium-strategies/PsBoardStyles";
import { usePaperSummary, type Account, type Summary } from "../premium-strategies/PaperDesk";
import { RiskRankStyles, useRiskBoard, type RiskSpec } from "../premium-strategies/RiskRank";
import { BoardCells, BoardHead, LEV, SEG_PLACE, SegStyles, segRows, segSpecs, type SegId, type SegStatus } from "../premium-strategies/Segments";
import { packedDays, type BoardTab } from "../premium-strategies/boardPack";
import type { RiskBoard } from "../premium-strategies/rankEngine";
import { istTime } from "../premium-strategies/format";
import { useRowSeen } from "../premium-strategies/rowSeen";

// One read for a whole table: the feed puts it here, the rows take it from here
type Data = { summary: Summary | null; byId: Record<string, Account>; error: string | null; keptAt?: number; ranks: Partial<Record<SegId, RiskBoard | null>> };
const NOTHING: Data = { summary: null, byId: {}, error: null, ranks: {} };
let data = NOTHING;
const readers = new Set<() => void>();
const put = (d: Partial<Data>) => { data = { ...data, ...d }; readers.forEach((f) => f()); };
const subscribe = (f: () => void) => { readers.add(f); return () => { readers.delete(f); }; };

const isGold = (m: string) => m.startsWith("XA");
const isCrypto = (m: string) => m.startsWith("BTC") || m.startsWith("ETH");

export function PremiumBoardFeed({ mkts }: { mkts: string }) {
  const ms = mkts.split(",");
  const tab: BoardTab = ms.every(isGold) ? "gold" : ms.every(isCrypto) ? "crypto" : "all";
  const { summary, error, keptAt } = usePaperSummary(tab);
  const byId = useMemo(() => Object.fromEntries((summary?.accounts ?? []).map((a) => [a.id, a])), [summary]);
  useEffect(() => { put({ summary, byId, error, keptAt }); }, [summary, byId, error, keptAt]);
  useEffect(() => () => { data = NOTHING; }, []);
  const segs: SegId[] = [...(ms.some(isGold) ? ["gold" as const] : []), ...(ms.some(isCrypto) ? ["crypto" as const] : [])];
  return (<>
    {summary && segs.map((g) => <SegRank key={g} seg={g} status={summary.status as SegStatus} byId={byId} />)}
    <PsBoardStyles /><SegStyles /><RiskRankStyles />
    <style jsx global>{`
      /* the board's cells inside another table: that table's own rules for its cells are undone here (.pvw repeated: above them) */
      .pvw.pvw.pvw.pvw .pvw-t { width: auto; min-width: 0; table-layout: auto; border-collapse: collapse; font-size: 12.5px; background: var(--panel);
        border: 1px solid var(--panel-border); }
      .pvw.pvw.pvw.pvw .pvw-t th { position: static; text-align: right; vertical-align: middle; white-space: nowrap; padding: 8px 10px; max-width: none; min-width: 0;
        line-height: normal; font-size: 10.5px; color: var(--text-muted); background: var(--panel); border-bottom: 1px solid var(--panel-border); }
      .pvw.pvw.pvw.pvw .pvw-t td { text-align: right; vertical-align: top; white-space: nowrap; padding: 8px 10px; max-width: none; min-width: 0; overflow: visible;
        color: var(--text); background: var(--panel); border-bottom: 0; }
      .pvw.pvw.pvw.pvw .pvw-t :is(th, td):first-child, .pvw.pvw.pvw.pvw .pvw-t th:is(:nth-child(2), :nth-child(3)) { text-align: left; }
      .pvw.pvw.pvw.pvw .pvw-t td:nth-child(2) { min-width: 250px; }
      .pvw.pvw.pvw.pvw .pvw-t td.pd-mkts { max-width: 170px; }
      .pvw.pvw.pvw.pvw .pvw-t td.sg-status { min-width: 240px; max-width: 420px; }
      .pvw.pvw.pvw.pvw .pvw-t td.mec-mon { min-width: 318px; }
      .pvw.pvw.pvw.pvw .pvw-t td.mec-eq { min-width: 150px; }
      .pvw-say { position: sticky; left: 10px; display: inline-block; padding: 8px 0 6px; font-size: 12px; color: var(--text-muted); }
      .pvw-say b { color: var(--purple); }
    `}</style>
  </>);
}

const NO_SPECS: RiskSpec[] = [];
/** The Rank among all the strategies of that Premium board. Only with the board's file at hand: without it, each of the
 *  board's strategies would be read one by one for the few shown here. */
function SegRank({ seg, status, byId }: { seg: SegId; status: SegStatus; byId: Record<string, Account> }) {
  const specs = useMemo(() => {
    const rows = segRows(status.books, seg, byId);
    return rows.every((r) => !r.acct || packedDays(r.id, r.b.mkt)) ? segSpecs(rows, status) : NO_SPECS;
  }, [status, seg, byId]);
  const { board } = useRiskBoard(specs, status);
  useEffect(() => { put({ ranks: { ...data.ranks, [seg]: board } }); }, [seg, board]);
  return null;
}

export function PremiumBoardRow({ acct, mkt, src }: { acct: string; mkt: string; src?: string }) {
  const d = useSyncExternalStore(subscribe, () => data, () => NOTHING);
  const [box, near] = useRowSeen<HTMLDivElement>();      // 300 of them are drawn as they come near the screen
  const [dbd, setDbd] = useState<DbdTarget | null>(null);
  const close = useCallback(() => setDbd(null), []);
  const own = src === "gold_h1" || src === "gold_sf";    // the Gold Desk's own strategies: no Premium account, whatever their code
  const b = own ? undefined : (d.summary?.status as SegStatus | undefined)?.books?.[acct]?.find((x) => x.mkt === mkt);
  const seg = b?.segment as SegId | undefined;
  const say = own ? "This is a Gold Desk strategy. It is not on the Premium Strategies page, so there is no paper row to show."
    : d.error && !d.summary ? `The Premium Strategies figures could not be read: ${d.error}`
    : !d.summary ? "Loading the Premium Strategies view…"
    : !b || !seg ? "This strategy is not on the Premium Strategies page, so there is no paper row to show." : null;
  return (
    <div ref={box}>
      {say || !near || !b || !seg ? <span className="pvw-say">{say ?? "…"}</span> : (<>
        <span className="pvw-say"><b>Premium Strategies View</b>{` · paper trading, ${SEG_PLACE[seg].label}${d.keptAt ? ` · figures of ${istTime(d.keptAt)} IST` : ""}`}</span>
        <table className="ps-table sg-table pvw-t" data-no-sort="">
          <BoardHead lev={LEV[seg]} daysFirst />
          <tbody>
            <tr className="pd-row sg-still">
              <BoardCells seg={seg} acct={d.byId[acct]} id={acct} b={b} board={d.ranks[seg] ?? null} lev={LEV[seg]} daysFirst onDetails={setDbd} />
            </tr>
          </tbody>
        </table>
      </>)}
      {dbd && createPortal(<DayByDay target={dbd} onClose={close} />, document.body)}
    </div>
  );
}
