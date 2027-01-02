"use client";

// Eight more columns on every strategy leaderboard of the Premium Strategies module (2 Jan 2027, the owner's list of ten factors to judge a
// strategy by; net profit after costs and the number of trades were there already): Expectancy, Profit factor, T-stat, Out-of-sample result,
// Max drawdown, Return ÷ max drawdown, Consistency, Profit without top 5 trades. A table that has one of them under another name keeps
// its own and leaves it out here (`skip`).
//
// All of them come from closed trades after costs. The paper boards read them from the board's ready-made file (boardPack.ts: the days, and
// each book's sum of squared results with its five biggest winners), or from the trades themselves when there is no such file.
import { createContext, memo, useContext, useMemo, type ReactNode } from "react";
import { packedDays, packedExtra } from "./boardPack";
import { useTradesRead } from "./dailyStrip";
import { MIN_T, PARTS, countTrades, figuresOf, type Extra, type FactorCol, type Facts } from "./factorMath";
import { inr, pct, tone } from "./format";

/** On for the Premium Strategies page only: the same boards on other modules' pages stay as they are. */
export const PremiumFactors = createContext(false);
export const usePremiumFactors = () => useContext(PremiumFactors);

export const FACTOR_COLS: [FactorCol, string, string][] = [
  ["exp", "Expectancy", "Average net profit or loss of one closed trade, after costs"],
  ["pf", "Profit factor", "Money won by the winning trades ÷ money lost by the losing ones. Above 1 is a profit; 1.2 or more passes the rank's rule"],
  ["t", "T-stat", `How clearly the average trade differs from zero, for the number of trades and how much they vary. 2 or more hints at a real edge. None under ${MIN_T} trades`],
  ["oos", "Out-of-sample result", "Net P&L of the last third of its trading days. Paper trades were all taken live, after the rules were fixed. In a backtest the rules may have been chosen on these days too"],
  ["dd", "Max drawdown", "The deepest fall of the account from its highest value at the end of a day"],
  ["rdd", "Return ÷ max drawdown", "Total return ÷ max drawdown: how many times the profit covers its deepest fall. Higher is better"],
  ["cons", "Consistency", "Weeks in profit, of the weeks with a closed trade"],
  ["top5", "Profit without top 5 trades", "Net P&L of the closed trades without the five biggest winners. Still above zero: the profit does not hang on a few lucky trades"],
];
const NONE: FactorCol[] = [];

/** The head cells. The words are on a span: the tables' sorting puts its own title on the cell. */
export function FactorThs({ skip = NONE }: { skip?: FactorCol[] }) {
  return <>{FACTOR_COLS.filter(([k]) => !skip.includes(k)).map(([k, label, say]) => <th key={k} className="fct-h"><span title={say}>{label}</span></th>)}</>;
}

/** A value to sort by, in plain digits (the sorting reads no exponent and no ∞). */
const key = (v: number | null | undefined) => (v == null ? "" : v === Infinity ? "1000000000000" : v.toFixed(6));
const times = (v: number) => (v === Infinity ? "∞" : `${v < 0 ? "−" : ""}${Math.abs(v).toFixed(2)}`);

/** A row's cells, in the head's order. */
export const FactorTds = memo(function FactorTds({ f, skip = NONE }: { f: Facts; skip?: FactorCol[] }) {
  const v = useMemo(() => figuresOf(f), [f]), money = f.money ?? inr, where = f.where ?? (f.test ? "backtest" : "paper"), fall = f.ddPct === undefined ? f.ddMoney : null;
  const td = (k: FactorCol, x: number | null | undefined, text: (x: number) => string, colour: number | null, sub?: ReactNode, none?: string) => (
    skip.includes(k) ? null : (
      <td key={k} className={x == null ? "" : tone(colour)} data-sort={key(x)} title={x === null ? none : undefined}>
        {x === undefined ? "…" : x === null ? "—" : text(x)}{x != null && sub ? <div className="pd-sub">{sub}</div> : null}
      </td>
    ));
  const few = f.closed ? undefined : "No closed trade yet", w = v.cons, o = v.oos;
  const around = (x: number | null | undefined, mid: number) => (x == null ? null : x === Infinity ? 1 : x - mid);
  return (<>
    {td("exp", v.exp, money, v.exp, "a trade", few)}
    {td("pf", v.pf, times, around(v.pf, 1), v.pf === Infinity ? "no losing trade yet" : null, few)}
    {td("t", v.t, times, v.t ?? null, v.t != null && v.t >= 2 ? "2 or more" : null, few ?? (f.closed < MIN_T ? `No t-stat under ${MIN_T} trades` : "All its trades are alike"))}
    {td("oos", o === undefined ? undefined : o?.pnl ?? null, money, o?.pnl ?? null, o ? `${where}, last ${o.last} of ${o.of} days` : null, few ?? `Needs ${PARTS} trading days`)}
    {fall != null && f.closed ? td("dd", -fall, money, -fall) : td("dd", v.dd == null ? v.dd : -v.dd, (x) => (x < 0 ? pct(x) : "0.00%"), v.dd == null ? null : -v.dd, null, few)}
    {td("rdd", v.rdd, times, v.rdd ?? null, v.rdd === Infinity ? "no fall yet" : null, few ?? "No return and no fall")}
    {td("cons", w === undefined ? undefined : w ? (100 * w[0]) / w[1] : null, (x) => `${x.toFixed(0)}%`, w ? w[0] / w[1] - 0.5 : null, w ? `${w[0]} of ${w[1]} week${w[1] === 1 ? "" : "s"} in profit` : null, few)}
    {td("top5", v.top5, money, v.top5 ?? null, null, few ?? "Needs more than 5 closed trades")}
  </>);
});

/** A paper account's row (`mkt` null: all its markets together). */
export const PaperFactorTds = memo(function PaperFactorTds({ id, mkt, closed, net, capital, ddPct, skip }: {
  id: string; mkt: string | null; closed: number; net: number; capital: number | null; ddPct?: number | null; skip?: FactorCol[] }) {
  const ready = packedDays(id, mkt), x = packedExtra(id, mkt), ts = useTradesRead(id);
  const f = useMemo((): Facts => {
    const base = { net, capital, ddPct };
    if (ready && closed) {
      let n = 0, realised = 0, won = 0, lost = 0;
      for (const d of ready) { n += d.trades; realised += d.pnl; won += d.won; lost += d.lost; }
      return { ...base, closed: n, realised, won, lost, days: ready, x: (x ?? null) as Extra | null };
    }
    if (ts && closed) { const { n, ...c } = countTrades(ts, mkt); return { ...base, ...c, closed: n }; }
    return { ...base, closed, realised: 0, won: null, lost: null, days: null, x: null };
  }, [ready, x, ts, mkt, closed, net, capital, ddPct]);
  // its trades are still being read: nothing of them is known, not even their result
  const wait = closed > 0 && !f.days;
  return wait ? <>{FACTOR_COLS.filter(([k]) => !skip?.includes(k)).map(([k]) => <td key={k} data-sort="">…</td>)}</> : <FactorTds f={f} skip={skip} />;
});

export const FACTOR_NOTE = "Expectancy, Profit factor, T-stat, Out-of-sample result, Max drawdown, Return ÷ max drawdown, Consistency and Profit without top 5 trades are counted from closed trades after costs. Point at a column's name for its meaning.";

/** The same figures for a board's CSV file, in the head's order. */
export const factorCsvHeads = (skip: FactorCol[], money = "Rs") => FACTOR_COLS.filter(([k]) => !skip.includes(k)).map(([k, label]) => `${label}${({ exp: ` (${money} a trade)`, oos: ` (${money})`, dd: " (%)", cons: " (% of weeks in profit)", top5: ` (${money})` } as Partial<Record<FactorCol, string>>)[k] ?? ""}`);
export function factorCsv(f: Facts, skip: FactorCol[]): (number | null)[] {
  const v = figuresOf(f), fix = (x: number | null | undefined) => (x == null || !Number.isFinite(x) ? null : Number(x.toFixed(2)));
  const of: Record<FactorCol, number | null | undefined> = { exp: v.exp, pf: v.pf, t: v.t, oos: v.oos?.pnl, dd: v.dd, rdd: v.rdd, cons: v.cons ? (100 * v.cons[0]) / v.cons[1] : null, top5: v.top5 };
  return FACTOR_COLS.filter(([k]) => !skip.includes(k)).map(([k]) => fix(of[k]));
}
