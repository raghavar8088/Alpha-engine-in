// Fundamentally Strong Bull-Run Stocks (Dec 2026): a child of Fundamental Rating in the sidebar. The route is
// /bull-run-stocks, NOT under /fundamentals: the page header shows the switch of the module that owns the path, and
// this submodule has its own Main Control switch ("bull_run"). Backend /api/fundamentals/bull-run.
import BullRun from "./BullRun";

export default function BullRunStocksPage() {
  return <BullRun />;
}
