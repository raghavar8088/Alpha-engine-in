// The risk-adjusted rank of the 17,460 versions' paper accounts, worked out beside the page so it never waits (27 Dec 2026). The rules are rankEngine's.
import { rankBoard, type RiskBoard, type RiskInput, type RiskRow, type Tier } from "./rankEngine";

export type RankAsk = { inputs: RiskInput[] } | { row: string };
export type RankAnswer = { ids: string[]; rank: number[]; tier: Tier[]; score: (number | null)[]; dd: (number | null)[]; counts: RiskBoard["counts"]; bench: number | null; trials: number } | { row: string; risk: RiskRow | null };

let board: RiskBoard | null = null;
const w = self as unknown as { onmessage: (e: MessageEvent<RankAsk>) => void; postMessage: (m: RankAnswer) => void };
w.onmessage = (e) => {
  if ("row" in e.data) { w.postMessage({ row: e.data.row, risk: board?.rows[e.data.row] ?? null }); return; }
  board = rankBoard(e.data.inputs);
  const b = board, ids = e.data.inputs.map((x) => x.id), of = ids.map((i) => b.rows[i]);
  w.postMessage({ ids, rank: of.map((r) => r.rank ?? 0), tier: of.map((r) => r.tier), score: of.map((r) => r.score), dd: of.map((r) => r.maxDd), counts: b.counts, bench: b.srBenchmark, trials: b.trials });
};
