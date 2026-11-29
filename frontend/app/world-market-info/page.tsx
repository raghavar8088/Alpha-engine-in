// World Market Info (28 Nov 2026): a BTC research and knowledge platform, a child of Delta Exchange Live Trading in
// the sidebar. Its route is /world-market-info, NOT under /delta-live: the page header shows the switch of whichever
// module owns the path's prefix, and /delta-live belongs to the REAL-MONEY desk - a research page must never carry
// that switch. Backend /api/wmi (app/services/world_market); research only - nothing on the page trades.
import WorldMarketInfo from "./WorldMarketInfo";

export default function WorldMarketInfoPage() {
  return <WorldMarketInfo />;
}
