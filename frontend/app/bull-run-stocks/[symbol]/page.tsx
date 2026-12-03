"use client";

// One stock in the Bull-Run module: /bull-run-stocks/<NSE symbol>.
import { useParams } from "next/navigation";
import StockPage from "./StockPage";

export default function BullRunStockRoute() {
  const p = useParams<{ symbol: string }>();
  return <StockPage symbol={decodeURIComponent(String(p?.symbol ?? "")).toUpperCase()} />;
}
