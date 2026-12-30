// The Top 20 BTC Futures sets with twenty accounts of their own: the search's table after more rounds, each time the owner asked for it on paper. The
// newest is first. Each has a package, a job and a start of its own on the paper desk (premium-paper-service/btc_fut25 and later). A new set is one line
// here plus its data and start files; the first table (2,000 rounds, half of it BTC Top Grades accounts) is not one of them: btcFutures20Start.ts.
import type { Fut20Row } from "./btcFutures20Data";
import { FUT25, FUT25_AFTER, FUT25_BTC, FUT25_TRIED } from "./btcFutures25Data";
import { BT25, BT25_START } from "./btcFutures25Start";
import { FUT27, FUT27_AFTER, FUT27_BTC, FUT27_TRIED } from "./btcFutures27Data";
import { BT27, BT27_START } from "./btcFutures27Start";
import { FUT30, FUT30_AFTER, FUT30_BTC, FUT30_TRIED } from "./btcFutures30Data";
import { BT30, BT30_START } from "./btcFutures30Start";
import { FUT305, FUT305_AFTER, FUT305_BTC, FUT305_TRIED } from "./btcFutures305Data";
import { BT305, BT305_START } from "./btcFutures305Start";
import { FUT40, FUT40_AFTER, FUT40_BTC, FUT40_TRIED } from "./btcFutures40Data";
import { BT40, BT40_START } from "./btcFutures40Start";
import { FUT425, FUT425_AFTER, FUT425_BTC, FUT425_TRIED } from "./btcFutures425Data";
import { BT425, BT425_START } from "./btcFutures425Start";

export type FutSet = {
  source: string; start: string; rounds: string; ids: string; rows: Fut20Row[]; tried: number;
  coin: number;                                                   // bitcoin itself in the two years, %
  after: { all: number; up: number; bitcoin: number };            // the first five days after them, 25 to 29 Dec 2026
  note?: string;
};
export const FUT_SETS: FutSet[] = [
  { source: BT425, start: BT425_START, rounds: "4,250", ids: "BT425-01 to BT425-20", rows: FUT425, tried: FUT425_TRIED, coin: FUT425_BTC, after: FUT425_AFTER,
    note: "The search keeps its full list of 20 every 10 rounds. This is the last list before round 4,254, where #1 had the same number of trades and the same result." },
  { source: BT40, start: BT40_START, rounds: "4,000", ids: "BT40-01 to BT40-20", rows: FUT40, tried: FUT40_TRIED, coin: FUT40_BTC, after: FUT40_AFTER },
  { source: BT305, start: BT305_START, rounds: "3,050", ids: "BT305-01 to BT305-20", rows: FUT305, tried: FUT305_TRIED, coin: FUT305_BTC, after: FUT305_AFTER,
    note: "The search keeps its full list of 20 every 10 rounds. This is the last list before round 3,052, where #1 had the same number of trades and the same result." },
  { source: BT30, start: BT30_START, rounds: "3,000", ids: "BT30-01 to BT30-20", rows: FUT30, tried: FUT30_TRIED, coin: FUT30_BTC, after: FUT30_AFTER },
  { source: BT27, start: BT27_START, rounds: "2,750", ids: "BT27-01 to BT27-20", rows: FUT27, tried: FUT27_TRIED, coin: FUT27_BTC, after: FUT27_AFTER,
    note: "The search keeps its full list of 20 every 10 rounds. This is the last list before round 2,757, where #1 had the same trades and the same result." },
  { source: BT25, start: BT25_START, rounds: "2,500", ids: "BT25-01 to BT25-20", rows: FUT25, tried: FUT25_TRIED, coin: FUT25_BTC, after: FUT25_AFTER },
];
export const futSet = (source: string | null | undefined) => FUT_SETS.find((s) => s.source === source);
/** "lost 3.1%", "made 0.4%" */
export const wentBy = (x: number) => `${x < 0 ? "lost" : "made"} ${Math.abs(x).toFixed(1)}%`;
