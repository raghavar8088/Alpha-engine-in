// The Bitcoin option-buying versions' paper trades worked out again for a Rs 50,000 account at 10x (24 Dec 2026, the owner's own
// table: "50k each strategy with 10x leverage"). Every trade controls Rs 5,00,000 of bitcoin (whole contracts of 0.001 BTC), its
// premium and fee are paid in full from the account (Delta gives option buyers no margin), and a trade the account cannot pay for
// is cut to the contracts it can. The size is fixed: nothing is reinvested. Same trades, same prices, same fees as the paper
// account; only the number of contracts differs.
import type { DbdTrade } from "./dailyPnl";

export type BovTrade = DbdTrade & { setup?: string | null; r_net?: number | null };
export type TenX = { trades: number; won: number; pnl: number; balance: number; open: number; missed: number };

export const TENX_CAPITAL = 50_000;
const LEVERAGE = 10;
const CV = 0.001;                                            // BTC in one contract
const BTC = /BTC ([\d,]+)$/;                                 // the desk ends each trade's setup with bitcoin's price at entry
const FX = 92.9;                                             // rupees a dollar until a trade tells the desk's own rate

export function tenX(trades: BovTrade[]): TenX {
  const out: TenX = { trades: 0, won: 0, pnl: 0, balance: TENX_CAPITAL, open: 0, missed: 0 };
  let fx = FX;
  const rows = trades
    .filter((t) => t.entry_t != null && (t.entry ?? 0) > 0 && (t.qty ?? 0) > 0 && t.pnl != null && BTC.test(t.setup ?? ""))
    .sort((a, b) => (a.entry_t ?? 0) - (b.entry_t ?? 0));
  for (const t of rows) {
    const qty = t.qty as number, px = t.entry as number, pnl = t.pnl as number, r = t.r_net ?? 0;
    const btc = Number((BTC.exec(t.setup as string) as RegExpExecArray)[1].replace(/,/g, ""));
    // the rate the desk used for this trade: its rupees over its dollars (left alone when the result is too small to tell)
    const own = Math.abs(r) > 0.002 ? pnl / (qty * r * px * CV) : fx;
    if (own > 50 && own < 200) fx = own;
    const cost = px * CV * fx;
    const fee = 1.18 * Math.min(0.0001 * btc * CV, 0.035 * px * CV) * fx;
    const want = Math.floor((TENX_CAPITAL * LEVERAGE) / (btc * CV * fx));
    const n = Math.min(want, Math.floor(out.balance / (cost + fee)));
    if (n <= 0) {
      out.missed += 1;
      continue;
    }
    const made = (n * pnl) / qty;
    out.trades += 1;
    out.balance += made;
    if (t.open) out.open += 1;
    else if (made > 0) out.won += 1;
  }
  out.pnl = out.balance - TENX_CAPITAL;
  return out;
}
