"use client";
// Delta Exchange Live Trading > Conversion (7 Dec 2026, the owner). First a calculator (a84d90b8), then "Match a trade"
// (87e213d5). The owner then sent a mockup, "Trade Conversion", and said "develop like this, exactly". This is that
// design: your trade (market, lots, leverage) above the equivalent trade on another market, in whole lots rounded DOWN
// so the equivalent never exceeds your trade's value; the equivalent position with its trade value, margin and exposure
// match; a side-by-side comparison with a 1% move and exposure bars; quick lot tiles; and a reference table.
// The owner's purpose: "I trade a strategy on BTC with N lots at 10x; to equal it on the gold desk, how many lots do I
// choose at 10x, and what is the money in INR and dollars".
// Everything comes from what the page already reads every 15 s: Delta India's live BTCUSD, ETHUSD and XAUTUSD quotes
// (each desk status's `quotes`), Delta's lot sizes and leverage (each product's `contract_value` and `leverage`), and
// the page's USD/INR rate (`usd_inr`). It reads only; nothing here trades or writes.
// Styles are global under the tcv- prefix (styled-jsx scoped styles miss JSX built in helpers).
import { useState, type ReactNode } from "react";
import type { LiveStatus } from "../premium-strategies/LiveDelta";

type CoinKey = "BTC" | "ETH" | "GOLD";
type Coin = { k: CoinKey; product: string; name: string; unit: string; lots: string; low: string; sym: string; cv: number };
/** The three markets Delta India trades for the desks. `cv` = a lot's size when no server has read Delta's spec yet. */
const COINS: Coin[] = [
  { k: "BTC", product: "BTCUSD", name: "Bitcoin", unit: "BTC", lots: "BTC", low: "BTC", sym: "₿", cv: 0.001 },
  { k: "ETH", product: "ETHUSD", name: "Ether", unit: "ETH", lots: "ETH", low: "ETH", sym: "Ξ", cv: 0.01 },
  { k: "GOLD", product: "XAUTUSD", name: "Gold", unit: "XAUT", lots: "Gold", low: "gold", sym: "", cv: 0.001 },
];
const COIN = Object.fromEntries(COINS.map((c) => [c.k, c])) as Record<CoinKey, Coin>;
const LEVS = [1, 2, 3, 5, 10, 20, 25, 50, 100];
const TILES = [1, 2, 3, 5, 7, 10, 20, 50];
const REFS = [1, 2, 3, 5, 7, 10, 20, 50, 100];
const STALE_S = 300;          // a quote older than this is flagged

type Mkt = { price: number | null; at: number | null; cv: number; lev: number };
/** A market's freshest price over every desk the page has read, Delta's lot size and the desks' leverage. */
function marketOf(books: (LiveStatus | null)[], c: Coin): Mkt {
  let price: number | null = null;
  let at: number | null = null;
  let cv = 0;
  let lev = 0;
  for (const s of books) {
    if (!s) continue;
    const q = s.quotes?.[c.product];
    const qa = Number(q?.at) || 0;
    if (q && q.price > 0 && (price === null || qa > (at ?? 0))) { price = q.price; at = qa || null; }
    const p = (s.products?.[c.product] ?? null) as { contract_value?: number; leverage?: number } | null;
    if (!cv && Number(p?.contract_value) > 0) cv = Number(p?.contract_value);
    if (!lev && Number(p?.leverage) > 0) lev = Number(p?.leverage);
    if (!lev && s.desk_products?.includes(c.product) && s.limits?.leverage > 0) lev = s.limits.leverage;
  }
  if (price === null) {                    // no quote yet: an open trade's mark
    for (const s of books) {
      const t = s?.open.find((x) => x.product === c.product && Number(x.mark) > 0);
      if (t) { price = Number(t.mark); break; }
    }
  }
  return { price, at, cv: cv || c.cv, lev: lev || 10 };
}

const num = (v: number, max = 0, min = max) =>
  v.toLocaleString("en-US", { minimumFractionDigits: min, maximumFractionDigits: max });
const dollar = (v: number) => `$${num(v, v !== 0 && Math.abs(v) < 0.01 ? 4 : 2)}`;
/** Rupees as the mockup shows them: whole rupees (paise only under ₹100). */
const rupee = (v: number) => {
  const d = Math.abs(v) < 100 ? 2 : 0;
  return `₹${v.toLocaleString("en-IN", { minimumFractionDigits: d, maximumFractionDigits: d })}`;
};
const lotsWord = (c: Coin, n: number) => `${c.lots} lot${n === 1 ? "" : "s"}`;
const age = (s: number) => (s < 90 ? `${Math.max(0, Math.round(s))} s ago` : s < 5400 ? `${Math.round(s / 60)} min ago`
  : `${Math.round(s / 3600)} h ago`);

const svg = (d: ReactNode, size = 20, w = 2) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={w} strokeLinecap="round"
    strokeLinejoin="round" aria-hidden="true">{d}</svg>
);
const ARROWS = svg(<><path d="M4 8h15" /><path d="m15 4 4 4-4 4" /><path d="M20 16H5" /><path d="m9 12-4 4 4 4" /></>, 24);
const DOWN = svg(<><path d="M12 5v14" /><path d="m6 13 6 6 6-6" /></>, 18);
const RIGHT = svg(<><path d="M5 12h14" /><path d="m13 6 6 6-6 6" /></>, 22);
const CHEV = svg(<path d="m6 9 6 6 6-6" />, 16);
const GOLD_I = svg(<><circle cx="9" cy="9" r="5.5" /><path d="M14.6 10.2a5.5 5.5 0 1 1-4.4 4.4" /><path d="M9 7v4l1.5 1" /></>, 22, 1.7);
const coinIcon = (c: Coin) => (c.sym ? <span className="tcv-sym">{c.sym}</span> : GOLD_I);
/** Opts a header cell out of the app-wide DOM sort (components/SortableTables.tsx): React re-renders these tables. */
const NoSort = () => <span data-sort-mark="" hidden />;

export default function Conversion({ books, now }: { books: (LiveStatus | null)[]; now: number }) {
  const [a, setA] = useState<CoinKey>("BTC");
  const [b, setB] = useState<CoinKey>("GOLD");
  const [lots, setLots] = useState("1");
  const [levA, setLevA] = useState(10);
  const [levB, setLevB] = useState(10);

  const mk = Object.fromEntries(COINS.map((c) => [c.k, marketOf(books, c)])) as Record<CoinKey, Mkt>;
  const fxRead = books.map((s) => s?.usd_inr).filter((x): x is NonNullable<LiveStatus["usd_inr"]> => !!x && x.rate > 0)
    .sort((x, y) => Date.parse(y.asof ?? "") - Date.parse(x.asof ?? ""))[0] ?? null;
  const fx = fxRead?.rate ?? null;
  const inr = (v: number) => (fx ? rupee(v * fx) : "₹ —");
  const loaded = books.some(Boolean);
  const lotUsd = (k: CoinKey) => (mk[k].price ? mk[k].price! * mk[k].cv : null);

  const A = COIN[a];
  const B = COIN[b];
  const luA = lotUsd(a);
  const luB = lotUsd(b);
  const n = Number(lots.replace(/[,\s]/g, ""));
  const okN = lots.trim() !== "" && Number.isInteger(n) && n >= 1;
  // B lots per A lot, by trade value (lots × lot size × price). Leverage changes the margin, not the equivalent lots.
  const ratio = luA && luB ? luA / luB : null;
  const ready = okN && ratio !== null;
  // whole lots, rounded DOWN so the equivalent never exceeds the original exposure
  const wholeOf = (x: number) => Math.floor(x * ratio! + 1e-9);
  // when one A lot is worth less than one B lot, the tiles and the table step in the A lots that make 1 B lot
  const step = ratio !== null && ratio < 1 ? Math.ceil(1 / ratio - 1e-9) : 1;
  const exact = ready ? n * ratio! : 0;
  const whole = ready ? wholeOf(n) : 0;
  const valA = ready ? n * luA! : 0;
  const valB = ready ? whole * luB! : 0;
  const mA = valA / levA;
  const mB = valB / levB;
  const match = valA ? (100 * valB) / valA : 0;
  const top = Math.max(valA, valB) || 1;

  const pickA = (k: CoinKey) => { if (k === b) setB(a); setA(k); };
  const pickB = (k: CoinKey) => { if (k === a) setA(b); setB(k); };
  const swap = () => {
    const r = luA && luB ? luB / luA : null;               // the new direction's lots per lot
    setA(b); setB(a); setLevA(levB); setLevB(levA);
    setLots(String(r !== null && r < 1 ? Math.ceil(1 / r - 1e-9) : 1));
  };

  // the price snapshot: the older of the two quotes in use
  const ats = [mk[a].at, mk[b].at].filter((x): x is number => x !== null);
  const oldest = ats.length ? now - Math.min(...ats) : null;
  const stale = oldest !== null && oldest > STALE_S;
  const priceTip = [A, B].map((c) => `${c.product} ${mk[c.k].price ? dollar(mk[c.k].price!) : "—"}`).join(" · ")
    + (fx ? ` · ₹${fx} a dollar (${fxRead?.source ?? "USD/INR"})` : "") + ". Delta India's live quotes, refreshed every 15 s.";

  const coinSelect = (value: CoinKey, pick: (k: CoinKey) => void, label: string) => (
    <span className="tcv-name">
      <select value={value} aria-label={label} onChange={(e) => pick(e.target.value as CoinKey)}>
        {COINS.map((c) => <option key={c.k} value={c.k}>{c.name}</option>)}
      </select>
      <span className="tcv-chev">{CHEV}</span>
    </span>
  );
  const levSelect = (value: number, set: (v: number) => void, label: string) => (
    <span className="tcv-sel">
      <select value={value} aria-label={label} onChange={(e) => set(Number(e.target.value))}>
        {LEVS.map((l) => <option key={l} value={l}>{`${l}x`}</option>)}
      </select>
      <span className="tcv-chev">{CHEV}</span>
    </span>
  );

  return (
    <div className="tcv">
      <header className="tcv-head">
        <span className="tcv-logo">{ARROWS}</span>
        <span className="tcv-ht">
          <h3>Trade Conversion</h3>
          <span>Equivalent position sizing across markets</span>
        </span>
        <span className={`tcv-pill${stale ? " old" : ""}`} title={priceTip}>
          {`Price snapshot${oldest !== null ? ` · ${age(oldest)}` : ""}`}
        </span>
      </header>

      <section className="tcv-card tcv-trades" aria-label="Your trade and the equivalent trade">
        <div className="tcv-side">
          <div className="tcv-side-top"><span className="tcv-side-t">Your trade</span><span className="tcv-code">{A.product}</span></div>
          <div className="tcv-row">
            <span className="tcv-coin">
              <span className="tcv-ic">{coinIcon(A)}</span>
              <span className="tcv-cn">
                {coinSelect(a, pickA, "The market you trade")}
                <span className="tcv-per">{luA ? `${dollar(luA)} per lot` : "price not read yet"}</span>
              </span>
            </span>
            <span className="tcv-ins">
              <label className="tcv-in">
                <span className="tcv-k">Lots</span>
                <input type="text" inputMode="numeric" value={lots} aria-invalid={!okN} autoComplete="off" spellCheck={false}
                  onChange={(e) => setLots(e.target.value)} />
              </label>
              <span className="tcv-in">
                <span className="tcv-k">Leverage</span>
                {levSelect(levA, setLevA, "Your leverage")}
              </span>
            </span>
          </div>
        </div>
        <div className="tcv-mid">
          <button type="button" className="tcv-swap" onClick={swap} aria-label="Swap the two markets"
            title="Swap the two markets">{DOWN}</button>
        </div>
        <div className="tcv-side">
          <div className="tcv-side-top"><span className="tcv-side-t">Equivalent trade</span><span className="tcv-code">{B.product}</span></div>
          <div className="tcv-row">
            <span className="tcv-coin">
              <span className="tcv-ic">{coinIcon(B)}</span>
              <span className="tcv-cn">
                {coinSelect(b, pickB, "The market to match it on")}
                <span className="tcv-per">{luB ? `${dollar(luB)} per lot` : "price not read yet"}</span>
              </span>
            </span>
            <span className="tcv-ins">
              <span className="tcv-in">
                <span className="tcv-k">Whole lots</span>
                <b className="tcv-whole">{ready ? num(whole) : "—"}</b>
              </span>
              <span className="tcv-in">
                <span className="tcv-k">Leverage</span>
                {levSelect(levB, setLevB, "Leverage on the equivalent trade")}
              </span>
            </span>
          </div>
        </div>
      </section>

      <section className="tcv-result" aria-live="polite" aria-label={`Equivalent ${B.low} position`}>
        <span className="tcv-rk">{`Equivalent ${B.name} position`}</span>
        {!okN ? <span className="tcv-wait">Type your lots: a whole number, 1 or more.</span>
          : !ready ? <span className="tcv-wait">{loaded ? "Waiting for the prices this needs…" : "Reading the desks' prices…"}</span>
            : (<>
              <div className="tcv-big">
                <span className="tcv-big-a"><b>{num(n)}</b><span>{`${A.lots} lots`}</span></span>
                <span className="tcv-arrow">{RIGHT}</span>
                <span className="tcv-big-b"><b>{num(whole)}</b><span>{`${B.lots} lots`}</span></span>
              </div>
              <span className="tcv-exact">{`Exact conversion: ${num(exact, 4)} ${B.low} lots`}</span>
              {whole === 0 ? (
                <span className="tcv-less">{`Less than 1 ${B.low} lot: ${num(step)} ${A.low} lots make 1 ${B.low} lot.`}</span>
              ) : null}
              <div className="tcv-kpis">
                <div><span className="tcv-kk">Trade value</span><b>{dollar(valB)}</b><span className="tcv-ks">{inr(valB)}</span></div>
                <div><span className="tcv-kk">{`Margin · ${levB}x`}</span><b>{dollar(mB)}</b><span className="tcv-ks">{inr(mB)}</span></div>
                <div><span className="tcv-kk">Exposure match</span><b className="tcv-gain">{`${match.toFixed(2)}%`}</b>
                  <span className="tcv-ks">By trade value</span></div>
              </div>
            </>)}
      </section>

      {ready ? (
        <section className="tcv-card" aria-label="Trade comparison">
          <h4 className="tcv-h4">Trade comparison</h4>
          <div className="tcv-scroll">
            <table className="tcv-cmp">
              <thead>
                <tr>
                  <th className="l tcv-cap">Position details<NoSort /></th>
                  <th>{`${A.sym ? `${A.sym} ` : ""}${A.name}`}<NoSort /></th>
                  <th>{`${B.sym ? `${B.sym} ` : ""}${B.name}`}<NoSort /></th>
                </tr>
              </thead>
              <tbody>
                <tr><td className="l">Trading lots</td><td>{num(n)}</td><td>{num(whole)}</td></tr>
                <tr><td className="l">Asset quantity</td><td>{`${num(n * mk[a].cv, 8, 0)} ${A.unit}`}</td><td>{`${num(whole * mk[b].cv, 8, 0)} ${B.unit}`}</td></tr>
                <tr><td className="l">Leverage</td><td>{`${levA}x`}</td><td>{`${levB}x`}</td></tr>
                <tr><td className="l">Trade value</td><td><b>{dollar(valA)}</b><span>{inr(valA)}</span></td><td><b>{dollar(valB)}</b><span>{inr(valB)}</span></td></tr>
                <tr><td className="l">Required margin</td><td><b>{dollar(mA)}</b><span>{inr(mA)}</span></td><td><b>{dollar(mB)}</b><span>{inr(mB)}</span></td></tr>
                <tr><td className="l">1% upward move (long)</td><td className="tcv-gain">{`+${dollar(valA / 100)}`}</td><td className="tcv-gain">{`+${dollar(valB / 100)}`}</td></tr>
                <tr><td className="l">1% downward move (long)</td><td className="tcv-loss">{`−${dollar(valA / 100)}`}</td><td className="tcv-loss">{`−${dollar(valB / 100)}`}</td></tr>
              </tbody>
            </table>
          </div>
          <div className="tcv-exp">
            <span className="tcv-cap">Position exposure</span>
            <div className="tcv-bar-row">
              <span className="tcv-bar-k">{A.name}</span><b>{dollar(valA)}</b>
              <span className="tcv-bar"><i className="a" style={{ width: `${(100 * valA) / top}%` }} /></span>
            </div>
            <div className="tcv-bar-row">
              <span className="tcv-bar-k">{B.name}</span><b>{dollar(valB)}</b>
              <span className="tcv-bar"><i className="b" style={{ width: `${(100 * valB) / top}%` }} /></span>
            </div>
            <div className="tcv-diff">
              <span>Exposure difference</span>
              <b>{`${dollar(Math.abs(valA - valB))} · ${inr(Math.abs(valA - valB))}`}</b>
            </div>
          </div>
        </section>
      ) : null}

      <section className="tcv-card" aria-label="Quick lot conversion">
        <div className="tcv-card-h"><h4 className="tcv-h4">Quick lot conversion</h4><span>{`${A.lots} → ${B.name}`}</span></div>
        <div className="tcv-tiles">
          {TILES.map((k) => {
            const t = k * step;
            return (
              <button key={t} type="button" className={okN && t === n ? "on" : ""} aria-pressed={okN && t === n}
                onClick={() => setLots(String(t))}>
                <span className="tcv-tl">{`${num(t)} ${lotsWord(A, t)}`}</span>
                <span className="tcv-td" aria-hidden="true">↓</span>
                <b>{ratio !== null ? num(wholeOf(t)) : "—"}</b>
                <span className="tcv-tl">{`${B.lots} lots`}</span>
              </button>
            );
          })}
        </div>
      </section>

      <section className="tcv-card" aria-label="Conversion reference">
        <h4 className="tcv-h4">Conversion reference</h4>
        <div className="tcv-scroll">
          <table className="tcv-ref">
            <thead>
              <tr>
                <th className="l">{`${A.lots} lots`}<NoSort /></th>
                <th>{`Exact ${B.low} lots`}<NoSort /></th>
                <th>Whole lots<NoSort /></th>
                <th>{`${B.name} margin`}<NoSort /></th>
              </tr>
            </thead>
            <tbody>
              {REFS.map((k) => {
                const r = k * step;
                const w = ratio !== null ? wholeOf(r) : null;
                return (
                  <tr key={r} className={okN && r === n ? "on" : ""}>
                    <td className="l">{num(r)}</td>
                    <td>{ratio !== null ? num(r * ratio, 2) : "—"}</td>
                    <td className="tcv-gain">{w !== null ? num(w) : "—"}</td>
                    <td>{w !== null && luB ? inr((w * luB) / levB) : "—"}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      <div className="tcv-foot"><span>Delta Exchange · Read only</span><span>Margin before fees</span></div>
      <p className="tcv-note">
        {`Prices: ${priceTip} Whole lots are rounded down to avoid exceeding the `
          + "original exposure. Equivalent exposure does not imply equal trading risk: bitcoin, ether and gold move by "
          + "different amounts."}
      </p>

      <style jsx global>{`
        .tcv { display: flex; flex-direction: column; gap: 16px; padding: 18px; border-radius: 18px;
          background: var(--canvas-soft); border: 1px solid var(--panel-border); min-width: 0; color: var(--text); }
        .tcv-head { display: flex; align-items: center; gap: 14px; }
        .tcv-logo { flex: none; display: inline-flex; align-items: center; justify-content: center; width: 52px; height: 52px;
          border-radius: 12px; background: var(--brand-dim); color: var(--chart-s1); }
        .tcv-ht { display: flex; flex-direction: column; gap: 2px; min-width: 0; flex: 1; }
        .tcv-ht h3 { margin: 0; font-size: 24px; font-weight: 600; color: var(--text); line-height: 1.2; }
        .tcv-ht > span { font-size: 14.5px; color: var(--text-muted); }
        .tcv-pill { align-self: flex-start; font-size: 13px; font-weight: 600; padding: 5px 11px; border-radius: 999px;
          background: var(--panel-border); color: var(--text); white-space: nowrap; cursor: help; }
        .tcv-pill.old { background: var(--loss-dim); color: var(--loss); }
        .tcv-card { display: flex; flex-direction: column; gap: 12px; padding: 20px; border-radius: 16px; background: var(--panel);
          border: 1px solid var(--panel-border); min-width: 0; }
        .tcv-h4 { margin: 0; font-size: 18px; font-weight: 600; color: var(--text); }
        .tcv-card-h { display: flex; justify-content: space-between; align-items: baseline; gap: 12px; }
        .tcv-card-h > span { font-size: 14px; color: var(--text-muted); }
        .tcv-k { font-size: 14px; color: var(--text-muted); }
        .tcv-wait { font-size: 14px; color: var(--text-muted); }
        .tcv-gain, td.tcv-gain, b.tcv-gain { color: var(--gain); }
        .tcv-loss, td.tcv-loss { color: var(--loss); }

        .tcv-trades { gap: 0; padding: 20px 20px 16px; }
        .tcv-side { display: flex; flex-direction: column; gap: 14px; }
        .tcv-side-top { display: flex; justify-content: space-between; align-items: baseline; gap: 12px; }
        .tcv-side-t { font-size: 17px; font-weight: 600; color: var(--text); }
        .tcv-code { font-size: 14px; color: var(--text-muted); letter-spacing: 0.02em; }
        .tcv-row { display: flex; justify-content: space-between; align-items: flex-end; gap: 14px 20px; flex-wrap: wrap; }
        .tcv-coin { display: flex; align-items: center; gap: 14px; min-width: 0; }
        .tcv-ic { flex: none; display: inline-flex; align-items: center; justify-content: center; width: 50px; height: 50px;
          border-radius: 50%; background: var(--canvas-soft); color: var(--text); }
        .tcv-sym { font-size: 24px; font-weight: 700; line-height: 1; }
        .tcv-cn { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
        .tcv-name { position: relative; display: inline-flex; align-items: center; }
        .tcv-name select { appearance: none; -webkit-appearance: none; font: inherit; font-size: 20px; font-weight: 600;
          color: var(--text); background: none; border: 0; border-radius: 6px; padding: 0 24px 0 0; cursor: pointer; }
        .tcv-name .tcv-chev { right: 2px; }
        .tcv-per { font-size: 14.5px; color: var(--text-muted); font-variant-numeric: tabular-nums; }
        .tcv-ins { display: flex; align-items: flex-end; gap: 12px; }
        .tcv-in { display: flex; flex-direction: column; gap: 6px; }
        .tcv-in input { font: inherit; font-size: 17px; font-weight: 500; color: var(--text); background: var(--panel);
          border: 1px solid var(--panel-border); border-radius: 8px; padding: 0 14px; height: 46px; width: 110px;
          font-variant-numeric: tabular-nums; }
        .tcv-in input[aria-invalid="true"] { border-color: var(--loss); }
        .tcv-sel { position: relative; display: inline-flex; align-items: center; }
        .tcv-sel select { appearance: none; -webkit-appearance: none; font: inherit; font-size: 16px; color: var(--text);
          background: var(--panel); border: 1px solid var(--panel-border); border-radius: 8px; height: 46px;
          padding: 0 38px 0 16px; width: 100px; cursor: pointer; }
        .tcv-chev { position: absolute; right: 12px; display: inline-flex; pointer-events: none; color: var(--text-muted); }
        .tcv-whole { display: inline-flex; align-items: center; height: 46px; width: 110px; font-size: 30px; font-weight: 600;
          color: var(--gain); font-variant-numeric: tabular-nums; }
        .tcv-mid { position: relative; display: flex; justify-content: center; margin: 10px 0 18px; }
        .tcv-mid::after { content: ""; position: absolute; left: 0; right: 0; bottom: -10px; border-bottom: 1px solid var(--panel-border); }
        .tcv-swap { position: relative; z-index: 1; display: inline-flex; align-items: center; justify-content: center;
          width: 40px; height: 40px; border-radius: 50%; border: 1px solid var(--panel-border); background: var(--canvas-soft);
          color: var(--text-muted); cursor: pointer; }
        .tcv-swap:hover { color: var(--brand); background: var(--brand-dim); }
        .tcv input:focus-visible, .tcv select:focus-visible, .tcv button:focus-visible {
          outline: 2px solid var(--chart-s1); outline-offset: 2px; }

        .tcv-result { display: flex; flex-direction: column; align-items: center; gap: 6px; padding: 24px 20px 20px;
          border-radius: 16px; background: var(--brand-dim); text-align: center; }
        .tcv-rk { font-size: 15px; font-weight: 600; color: var(--text-muted); text-transform: uppercase; letter-spacing: 0.04em; }
        .tcv-big { display: flex; align-items: center; justify-content: center; gap: 28px; margin-top: 6px; }
        .tcv-big-a, .tcv-big-b { display: flex; flex-direction: column; align-items: center; gap: 2px; }
        .tcv-big-a b { font-size: 32px; font-weight: 600; color: var(--text); line-height: 1.1; font-variant-numeric: tabular-nums; }
        .tcv-big-a span { font-size: 15px; color: var(--text-muted); }
        .tcv-big-b b { font-size: 54px; font-weight: 700; color: var(--gain); line-height: 1; font-variant-numeric: tabular-nums; }
        .tcv-big-b span { font-size: 16px; font-weight: 600; color: var(--gain); }
        .tcv-arrow { display: inline-flex; color: var(--text-muted); }
        .tcv-exact { font-size: 15px; color: var(--text-muted); font-variant-numeric: tabular-nums; }
        .tcv-less { font-size: 13.5px; color: var(--loss); }
        .tcv-kpis { align-self: stretch; display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px;
          margin-top: 14px; padding-top: 18px; border-top: 1px solid var(--panel-border); }
        .tcv-kpis > div { display: flex; flex-direction: column; align-items: center; gap: 8px; min-width: 0; }
        .tcv-kk { font-size: 15px; color: var(--text-muted); }
        .tcv-kpis b { font-size: 21px; font-weight: 600; color: var(--text); font-variant-numeric: tabular-nums; }
        .tcv-kpis b.tcv-gain { color: var(--gain); }
        .tcv-ks { font-size: 14.5px; color: var(--text-muted); font-variant-numeric: tabular-nums; }

        .tcv-scroll { overflow-x: auto; }
        .tcv-cmp, .tcv-ref { width: 100%; border-collapse: collapse; font-size: 15px; font-variant-numeric: tabular-nums; }
        .tcv-cmp th, .tcv-ref th { font-weight: 600; color: var(--text); text-align: right; padding: 10px 0 12px;
          border-bottom: 1px solid var(--panel-border); white-space: nowrap; }
        .tcv-ref th { font-weight: 400; font-size: 13.5px; color: var(--text-muted); }
        .tcv-cmp td, .tcv-ref td { text-align: right; padding: 12px 0; border-bottom: 1px solid var(--panel-border);
          vertical-align: top; white-space: nowrap; color: var(--text); }
        .tcv-cmp th + th, .tcv-cmp td + td { padding-left: 24px; width: 26%; }
        .tcv-ref th + th, .tcv-ref td + td { padding-left: 24px; }
        .tcv-cmp tr:last-child td, .tcv-ref tr:last-child td { border-bottom: 0; }
        .tcv-cmp .l, .tcv-ref .l { text-align: left; }
        .tcv-cmp td.l { color: var(--text); font-size: 14.5px; }
        .tcv-cmp td b { display: block; font-weight: 500; }
        .tcv-cmp td span { display: block; font-size: 13px; color: var(--text-muted); }
        .tcv-ref tr.on td { background: var(--gain-dim); }
        .tcv-cmp td.tcv-gain, .tcv-ref td.tcv-gain { color: var(--gain); font-weight: 500; }
        .tcv-cmp td.tcv-loss { color: var(--loss); font-weight: 500; }
        .tcv-cap { font-size: 13.5px; font-weight: 400 !important; color: var(--text-muted) !important; text-transform: uppercase;
          letter-spacing: 0.03em; }
        .tcv-exp { display: flex; flex-direction: column; gap: 6px; padding-top: 4px; }
        .tcv-bar-row { display: flex; flex-direction: column; gap: 4px; margin-top: 6px; }
        .tcv-bar-k { font-size: 15px; color: var(--text-muted); }
        .tcv-bar-row b { font-size: 18px; font-weight: 600; font-variant-numeric: tabular-nums; }
        .tcv-bar { display: block; height: 14px; border-radius: 999px; background: var(--canvas-soft); overflow: hidden; margin-top: 6px; }
        .tcv-bar i { display: block; height: 100%; border-radius: 999px; }
        .tcv-bar i.a { background: var(--text-muted); }
        .tcv-bar i.b { background: var(--gain); }
        .tcv-diff { display: flex; justify-content: space-between; align-items: baseline; gap: 12px; margin-top: 10px; }
        .tcv-diff span { font-size: 15px; color: var(--text-muted); }
        .tcv-diff b { font-size: 18px; font-weight: 600; font-variant-numeric: tabular-nums; }

        .tcv-tiles { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; }
        .tcv-tiles button { display: flex; flex-direction: column; align-items: center; gap: 3px; padding: 14px 8px;
          border-radius: 12px; border: 1px solid var(--panel-border); background: var(--panel); color: var(--text);
          font: inherit; cursor: pointer; min-width: 0; }
        .tcv-tiles button:hover { border-color: var(--gain); }
        .tcv-tiles button.on { border: 2px solid var(--gain); background: var(--gain-dim); padding: 13px 7px; }
        .tcv-tl { font-size: 14.5px; color: var(--text-muted); }
        .tcv-td { font-size: 12px; color: var(--text-faint); }
        .tcv-tiles b { font-size: 24px; font-weight: 600; color: var(--gain); font-variant-numeric: tabular-nums; }

        .tcv-foot { display: flex; justify-content: space-between; gap: 12px; padding: 0 4px; font-size: 14px; color: var(--text-muted); }
        .tcv-note { margin: -6px 4px 0; font-size: 12.5px; line-height: 1.5; color: var(--text-faint); }

        @media (max-width: 760px) {
          .tcv { padding: 12px; }
          .tcv-card { padding: 14px 12px; }
          .tcv-head { flex-wrap: wrap; }
          .tcv-ht { flex: 1 1 calc(100% - 70px); }
          .tcv-ht h3 { font-size: 21px; }
          .tcv-pill { order: 3; margin-left: 66px; }
          .tcv-cmp, .tcv-ref { font-size: 13.5px; }
          .tcv-cmp td.l, .tcv-cmp th.l { white-space: normal; font-size: 13px; }
          .tcv-ref th { white-space: normal; }
          .tcv-ins { width: 100%; }
          .tcv-in { flex: 1; }
          .tcv-in input, .tcv-sel, .tcv-sel select, .tcv-whole { width: 100%; }
          .tcv-big { gap: 16px; }
          .tcv-big-b b { font-size: 44px; }
          .tcv-kpis { grid-template-columns: minmax(0, 1fr); }
          .tcv-tiles { grid-template-columns: repeat(2, minmax(0, 1fr)); }
          .tcv-cmp th + th, .tcv-cmp td + td, .tcv-ref th + th, .tcv-ref td + td { padding-left: 10px; }
          .tcv-cmp th + th, .tcv-cmp td + td { width: auto; }
        }
      `}</style>
    </div>
  );
}
