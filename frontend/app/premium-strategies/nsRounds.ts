// The rounds of the NIFTY scalp search for +10% on every trading day (rounds 246 on) whose best versions trade on paper, newest first. The tabs, the boards, their labels and the
// trading-day counter are all made from this list; it is a small file of its own, so none of them has to load a backtest. A later round is one line here, its numbers in
// niftyScalps<round>Data.ts and their line in NiftyScalpsRounds.tsx. The accounts: premium-paper-service/nifty_scalps_rounds.py (round 270: nifty_scalps270.py).
export type NsRound = { round: number; source: string; start: string };
export const NS_ROUNDS: readonly NsRound[] = [
  { round: 290, source: "nifty_scalps290", start: "2026-12-31T03:45:00Z" },
  { round: 270, source: "nifty_scalps270", start: "2026-12-31T03:45:00Z" },
];
export type NsView = `nsr${number}`;
export const nsRound = (source: string | undefined) => NS_ROUNDS.find((r) => r.source === source);

/** Averages of a round's twenty: rupees, per cent a day, days at +10% and days in profit in per cent, average winning and losing day in rupees, how many ended in profit. */
export type NsMean = { net: number; day: number; ten: number; won: number; win: number; loss: number; up: number };
/** One account. s: the days it was chosen on, a: the days kept apart (every third week, never used to choose), each [rupees, per cent a day, days that reached +10%, days in profit,
 *  average winning day, average losing day]. entry: what the search changed in the taught rule. trade: how the trade is run. same: an older account that plays the same version. */
export type NsRow = { id: string; of: string; name: string; by: string; video: string; s: number[]; a: number[]; entry: string; trade: string; same?: string };
/** What the page shows below a round's board. versions: how many versions of the sixty the search had tried by then. money: share of the money in a trade. older: the round before it on
 *  this page, per cent a day on the two kinds of days. */
export type NsData = { days: { s: number; a: number }; avg: { s: NsMean; a: NsMean }; versions: number; money: string; older?: { round: number; s: number; a: number }; list: NsRow[] };
