// The owner, 5 Dec 2026: show Delta's own figure under the page's "Open now", so the two line up at a glance.
//
// Delta adds up every coin's trades into ONE position. When one strategy buys while others are short (or sells while
// others are long), Delta treats that as closing part of the position: it books that part as REALIZED at once (the
// money has already moved in the wallet) and shows only what is left as unrealized. The app keeps every strategy's
// trade open at its own fill until that strategy exits. So, while Delta holds exactly what the trades hold:
//
//   Open now (the app) = Delta's unrealized + what Delta already realized from these same trades - their entry fees
//
// The realized part is, per coin, contract value x (Delta's size x Delta's average entry - the sum over the open trades
// of signed contracts x fill). It does not depend on the price: it changes only when a trade opens or closes. Delta's
// unrealized is the rest, so the three always add up to Open now. It is shown only when every desk was read and
// Delta holds exactly what the trades hold on every coin (otherwise the caution at the top of the page says what differs).

export type SplitTrade = {
  product: string; side: number; contracts?: number; fill?: number | null; status?: string; mode?: string;
  entry_fee?: number | null; unrealised_usd?: number | null;
};
export type DeltaAccount = Record<string, { size: number; entry: number | null }>;
export type DeltaSplit = { unrealised: number; realised: number; fees: number };

export function deltaSplit(trades: SplitTrade[], account: DeltaAccount | null | undefined,
  cvOf: (product: string) => number | null | undefined): DeltaSplit | null {
  if (!account) return null;
  const per: Record<string, { net: number; sum: number }> = {};
  let open = 0;
  let fees = 0;
  for (const t of trades) {
    if (t.mode && t.mode !== "live") return null;          // a shadow trade is not on Delta
    open += Number(t.unrealised_usd ?? 0);
    fees += Number(t.entry_fee ?? 0);
    if (t.status === "entering") continue;                // not on the account yet
    const n = Number(t.side) * Number(t.contracts);
    const fill = Number(t.fill);
    if (!Number.isFinite(n) || !(fill > 0)) return null;
    const p = per[t.product] ?? (per[t.product] = { net: 0, sum: 0 });
    p.net += n;
    p.sum += n * fill;
  }
  let realised = 0;
  for (const sym of Array.from(new Set([...Object.keys(per), ...Object.keys(account)]))) {
    const a = account[sym] ?? { size: 0, entry: null };
    const p = per[sym] ?? { net: 0, sum: 0 };
    const size = Number(a.size);
    if (size !== p.net) return null;                      // Delta does not hold what the trades hold
    if (size && !(Number(a.entry) > 0)) return null;
    if (!p.net && !p.sum) continue;
    const cv = Number(cvOf(sym));
    if (!(cv > 0)) return null;
    realised += cv * (size * Number(a.entry ?? 0) - p.sum);
  }
  if (![open, fees, realised].every(Number.isFinite)) return null;
  return { unrealised: open + fees - realised, realised, fees };
}
