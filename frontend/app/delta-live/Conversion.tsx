"use client";
// 7 Dec 2026, the owner: "in this module add a tab, name it Conversion: 1 BTC to gold lots, gold lots to BTC lots, BTC
// to ETH, ETH to BTC, in INR how much, in dollars how much" (a84d90b8). Then, the same evening: "also add the margin;
// I am not able to understand this UI, make it easy. The purpose: say I trade a strategy on BTC with 7 lots at 10x;
// to equal it on the gold desk, how many lots do I choose at 10x, and what is the money in INR and dollars".
// So the tab opens on that question (Match a trade on another desk), then one lot of each coin, then the converter;
// the full price table sits in a fold.
// Everything comes from what the page already reads every 15 s: Delta India's live BTCUSD, ETHUSD and XAUTUSD quotes
// (each desk status's `quotes`), Delta's lot sizes and leverage (each product's `contract_value` and `leverage`), and
// the page's USD/INR rate (`usd_inr`). It reads only; nothing here trades or writes.
// Styles are global under the cvx- prefix, so the small parts below (Side, Sel) are styled too.
import { useState, type ReactNode } from "react";
import type { LiveStatus } from "../premium-strategies/LiveDelta";

type CoinKey = "BTC" | "ETH" | "GOLD";
type Coin = { k: CoinKey; product: string; name: string; what: string; unit: string; lots: string; cv: number };
/** The three coins Delta India trades for the desks. `cv` = a lot's size when no server has read Delta's spec yet. */
const COINS: Coin[] = [
  { k: "BTC", product: "BTCUSD", name: "Bitcoin", what: "bitcoin", unit: "BTC", lots: "BTC", cv: 0.001 },
  { k: "ETH", product: "ETHUSD", name: "Ether", what: "ether", unit: "ETH", lots: "ETH", cv: 0.01 },
  { k: "GOLD", product: "XAUTUSD", name: "Gold", what: "gold", unit: "XAUT", lots: "gold", cv: 0.001 },
];
const COIN = Object.fromEntries(COINS.map((c) => [c.k, c])) as Record<CoinKey, Coin>;
const LEVS = [1, 2, 3, 5, 10, 20, 25, 50, 100];

type UnitKey = "BTC" | "BTC_LOT" | "ETH" | "ETH_LOT" | "GOLD" | "GOLD_LOT" | "USD" | "INR";
const UNITS: { k: UnitKey; name: string }[] = [
  { k: "BTC", name: "Bitcoin (BTC)" },
  { k: "BTC_LOT", name: "Bitcoin lots (BTCUSD)" },
  { k: "ETH", name: "Ether (ETH)" },
  { k: "ETH_LOT", name: "Ether lots (ETHUSD)" },
  { k: "GOLD", name: "Gold (XAUT, troy ounces)" },
  { k: "GOLD_LOT", name: "Gold lots (XAUTUSD)" },
  { k: "USD", name: "US dollars ($)" },
  { k: "INR", name: "Indian rupees (₹)" },
];
const isLot = (u: UnitKey) => u.endsWith("_LOT");
const coinOf = (u: UnitKey) => COINS.find((c) => u === c.k || u === `${c.k}_LOT`) ?? null;
const QUICK: { amt: string; from: UnitKey; to: UnitKey; label: string }[] = [
  { amt: "1", from: "BTC", to: "GOLD_LOT", label: "1 BTC → gold lots" },
  { amt: "1", from: "BTC", to: "ETH", label: "1 BTC → ETH" },
  { amt: "1", from: "ETH", to: "BTC", label: "1 ETH → BTC" },
  { amt: "1", from: "BTC", to: "INR", label: "1 BTC → ₹" },
  { amt: "100", from: "USD", to: "BTC_LOT", label: "$100 → BTC lots" },
  { amt: "10000", from: "INR", to: "GOLD_LOT", label: "₹10,000 → gold lots" },
];
const STALE_S = 300;          // a quote older than this is flagged

type Mkt = { price: number | null; at: number | null; cv: number; lev: number };
/** A coin's freshest price over every desk the page has read, Delta's lot size and the desks' leverage. */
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

const num = (v: number, max: number, min = 0) =>
  v.toLocaleString("en-US", { minimumFractionDigits: min, maximumFractionDigits: max });
/** Coins and lots: more decimals the smaller the number. */
const qty = (v: number) => {
  const a = Math.abs(v);
  return num(v, a >= 1000 ? 2 : a >= 1 ? 4 : a >= 0.01 ? 6 : 8);
};
const dollar = (v: number) => `$${num(v, v !== 0 && Math.abs(v) < 0.01 ? 6 : 2, 2)}`;
/** Rupees as the desk rows show them: paise under ₹1,000, whole rupees above. */
const rupee = (v: number) => {
  const d = Math.abs(v) < 1000 ? 2 : 0;
  return `₹${v.toLocaleString("en-IN", { minimumFractionDigits: d, maximumFractionDigits: d })}`;
};
const pct = (v: number) => `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(2)}%`;
const lotsOf = (c: Coin, n: number) => `${num(n, 0)} ${c.lots} lot${n === 1 ? "" : "s"}`;
/** An amount in a unit, as words: "1 BTC", "12,574.53 gold lots", "$47,216.79", "₹43,77,705". */
function said(v: number, u: UnitKey): string {
  if (u === "USD") return dollar(v);
  if (u === "INR") return rupee(v);
  const c = coinOf(u)!;
  return isLot(u) ? `${qty(v)} ${c.lots} lot${v === 1 ? "" : "s"}` : `${qty(v)} ${c.unit}`;
}
const istTime = (t: number) => new Date(t * 1000).toLocaleTimeString("en-IN",
  { timeZone: "Asia/Kolkata", hour: "2-digit", minute: "2-digit", hour12: false });
const age = (s: number) => (s < 90 ? `${Math.max(0, Math.round(s))} s ago` : s < 5400 ? `${Math.round(s / 60)} min ago`
  : `${Math.round(s / 3600)} h ago`);

const svg = (d: ReactNode, size = 18) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round"
    strokeLinejoin="round" aria-hidden="true">{d}</svg>
);
const SWAP = svg(<><path d="M7 16H3m0 0 3-3m-3 3 3 3" /><path d="M3 16h14" /><path d="M17 8h4m0 0-3-3m3 3-3 3" /><path d="M21 8H7" /></>);
const SCALE = svg(<><path d="M12 3v18" /><path d="M5 21h14" /><path d="M3 8h18" /><path d="m6 8-3 7a3 3 0 0 0 6 0Z" />
  <path d="m18 8-3 7a3 3 0 0 0 6 0Z" /></>, 22);
const COINS_I = svg(<><circle cx="8" cy="8" r="5" /><circle cx="16" cy="16" r="5" /><path d="M8 6v4M6.5 8h3" /><path d="M14.5 16h3" /></>, 22);
const CHEV = svg(<path d="m6 9 6 6 6-6" />, 16);
const INFO = svg(<><circle cx="12" cy="12" r="9" /><path d="M12 11v5" /><path d="M12 8h.01" /></>, 16);
/** Opts a header cell out of the app-wide DOM sort (components/SortableTables.tsx): React re-renders these tables. */
const NoSort = () => <span data-sort-mark="" hidden />;

function Sel<T extends string | number>({ value, options, onChange, label, wide }: {
  value: T; options: [T, string][]; onChange: (v: T) => void; label: string; wide?: boolean }) {
  return (
    <span className={`cvx-sel${wide ? " cvx-sel-w" : ""}`}>
      <select value={String(value)} aria-label={label}
        onChange={(e) => onChange(options.find(([k]) => String(k) === e.target.value)![0])}>
        {options.map(([k, name]) => <option key={String(k)} value={String(k)}>{name}</option>)}
      </select>
      <span className="cvx-chev">{CHEV}</span>
    </span>
  );
}

/** One side of a matched trade: its lots, what they hold, their value, margin and a 1% move, in $ and ₹. */
function Side({ head, coin, lots, lev, m, fx, pick }: {
  head: string; coin: Coin; lots: number; lev: number; m: Mkt & { price: number }; fx: number | null; pick?: boolean }) {
  const value = lots * m.cv * m.price;
  const margin = value / lev;
  const rows: [string, number, string][] = [
    ["Trade value", value, "what the position is worth: lots × lot size × price"],
    [`Margin at ${lev}x`, margin, "the money Delta blocks from the wallet while it is open: trade value ÷ leverage"],
    ["A 1% price move", value / 100, "what the trade gains or loses when the price moves 1%"],
  ];
  return (
    <div className={`cvx-side${pick ? " cvx-pick" : ""}`}>
      <span className="cvx-side-h">{head}</span>
      <b className="cvx-lots">{lotsOf(coin, lots)}</b>
      <span className="cvx-side-s">{`${qty(lots * m.cv)} ${coin.unit} of ${coin.what} at ${dollar(m.price)}`}</span>
      <dl className="cvx-dl">
        {rows.map(([k, v, tip], i) => (
          <div key={k} title={tip}>
            <dt>{k}</dt>
            <dd><b>{`${i === 2 ? "±" : ""}${dollar(v)}`}</b><span>{fx ? `${i === 2 ? "±" : ""}${rupee(v * fx)}` : "₹ —"}</span></dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

export default function Conversion({ books, now }: { books: (LiveStatus | null)[]; now: number }) {
  // the match (the owner's example first: 7 BTC lots at 10x, the same on gold at 10x)
  const [lots, setLots] = useState("7");
  const [a, setA] = useState<CoinKey>("BTC");
  const [b, setB] = useState<CoinKey>("GOLD");
  const [levA, setLevA] = useState(10);
  const [levB, setLevB] = useState(10);
  const [by, setBy] = useState<"value" | "margin">("value");
  // the converter
  const [amt, setAmt] = useState("1");
  const [from, setFrom] = useState<UnitKey>("BTC");
  const [to, setTo] = useState<UnitKey>("GOLD_LOT");
  const [fxText, setFxText] = useState<string | null>(null);     // the owner's own USD/INR, while typed

  const mk = Object.fromEntries(COINS.map((c) => [c.k, marketOf(books, c)])) as Record<CoinKey, Mkt>;
  const fxRead = books.map((s) => s?.usd_inr).filter((x): x is NonNullable<LiveStatus["usd_inr"]> => !!x && x.rate > 0)
    .sort((x, y) => Date.parse(y.asof ?? "") - Date.parse(x.asof ?? ""))[0] ?? null;
  const fxOwn = fxText !== null ? Number(fxText.replace(/[,\s]/g, "")) : NaN;
  const fx = fxText !== null && Number.isFinite(fxOwn) && fxOwn > 0 ? fxOwn : fxRead?.rate ?? null;
  const fxMine = fxText !== null && fx !== null && fx !== fxRead?.rate;
  const loaded = books.some(Boolean);
  const lotUsd = (k: CoinKey) => (mk[k].price ? mk[k].price! * mk[k].cv : null);
  const priced = (k: CoinKey) => ({ ...mk[k], price: mk[k].price ?? 0 });

  // ── the match ──
  const lotsN = Math.floor(Number(lots.replace(/[,\s]/g, "")));
  const okLots = Number.isFinite(lotsN) && lotsN >= 1;
  const luA = lotUsd(a);
  const luB = lotUsd(b);
  const sameLev = levA === levB;
  const how = sameLev ? "value" : by;
  const valueA = okLots && luA ? lotsN * luA : null;
  // the lots on the other coin that hold the same trade value (or, at another leverage if asked, the same margin)
  const exact = valueA !== null && luB ? (how === "value" ? valueA / luB : ((valueA / levA) * levB) / luB) : null;
  const nearest = exact !== null ? Math.max(1, Math.round(exact)) : null;
  const target = (n: number) => (how === "value" ? n * luB! : (n * luB!) / levB);      // what is matched, for n lots
  const goal = valueA !== null ? (how === "value" ? valueA : valueA / levA) : null;
  const off = (n: number) => (goal ? (100 * (target(n) - goal)) / goal : 0);
  const others = exact !== null && nearest !== null
    ? [Math.floor(exact), Math.ceil(exact)].filter((n, i, xs) => n >= 1 && n !== nearest && xs.indexOf(n) === i) : [];
  const swapMatch = () => {
    setA(b); setB(a); setLevA(levB); setLevB(levA);
    if (nearest !== null) setLots(String(nearest));
  };
  const coinOpts: [CoinKey, string][] = COINS.map((c) => [c.k, `${c.name} (${c.product})`]);
  const levOpts: [number, string][] = LEVS.map((l) => [l, `${l}x`]);

  // ── the converter ──
  const usdPer = (u: UnitKey): number | null => {
    if (u === "USD") return 1;
    if (u === "INR") return fx ? 1 / fx : null;
    const c = coinOf(u)!;
    const m = mk[c.k];
    return m.price ? (isLot(u) ? m.price * m.cv : m.price) : null;
  };
  const amount = Number(amt.replace(/[,\s_]/g, ""));
  const okAmt = amt.trim() !== "" && Number.isFinite(amount) && amount >= 0;
  const pf = usdPer(from);
  const pt = usdPer(to);
  const usdAmt = okAmt && pf !== null ? amount * pf : null;
  const result = usdAmt !== null && pt ? usdAmt / pt : null;
  const toCoin = coinOf(to);
  const whole = result !== null && isLot(to) ? Math.floor(result + 1e-9) : null;
  const unitOpts: [UnitKey, string][] = UNITS.map((u) => [u.k, u.name]);

  return (
    <div className="cvx">
      {/* 1. the owner's question: the same trade on another desk */}
      <section className="cvx-card" aria-label="Match a trade on another desk">
        <header className="cvx-h">
          <span className="cvx-logo">{SCALE}</span>
          <span>
            <h3>Match a trade on another desk</h3>
            <span className="cvx-sub">The same size of trade in another coin: how many lots to choose, and the money it takes</span>
          </span>
        </header>

        <div className="cvx-ask">
          <div className="cvx-line">
            <span className="cvx-w">I trade</span>
            <span className="cvx-step">
              <button type="button" aria-label="One lot less" onClick={() => setLots(String(Math.max(1, (okLots ? lotsN : 2) - 1)))}>−</button>
              <input type="text" inputMode="numeric" value={lots} aria-label="Lots you trade" aria-invalid={!okLots}
                onChange={(e) => setLots(e.target.value)} autoComplete="off" spellCheck={false} />
              <button type="button" aria-label="One lot more" onClick={() => setLots(String((okLots ? lotsN : 0) + 1))}>+</button>
            </span>
            <span className="cvx-w">lots of</span>
            <Sel value={a} options={coinOpts} onChange={setA} label="The coin you trade" wide />
            <span className="cvx-w">at</span>
            <Sel value={levA} options={levOpts} onChange={setLevA} label="Your leverage" />
          </div>
          <div className="cvx-line">
            <span className="cvx-w">The same trade on</span>
            <Sel value={b} options={coinOpts} onChange={setB} label="The coin to match it on" wide />
            <span className="cvx-w">at</span>
            <Sel value={levB} options={levOpts} onChange={setLevB} label="Leverage there" />
            <button type="button" className="cvx-swap-t" onClick={swapMatch} title="Swap the two coins">{SWAP}<span>Swap</span></button>
          </div>
          {!sameLev ? (
            <div className="cvx-by" role="radiogroup" aria-label="Match by">
              <span className="cvx-w">The leverages differ. Match the</span>
              <button type="button" role="radio" aria-checked={by === "value"} className={by === "value" ? "on" : ""}
                onClick={() => setBy("value")}>same trade value</button>
              <button type="button" role="radio" aria-checked={by === "margin"} className={by === "margin" ? "on" : ""}
                onClick={() => setBy("margin")}>same margin</button>
            </div>
          ) : null}
        </div>

        {!okLots ? <p className="cvx-wait">Type how many lots you trade: a whole number, 1 or more.</p>
          : nearest === null || !luA || !luB ? <p className="cvx-wait">{loaded ? "Waiting for the prices this needs…" : "Reading the desks' prices…"}</p>
            : (<>
              <div className="cvx-answer" aria-live="polite">
                <span className="cvx-answer-k">{`Choose on the ${COIN[b].what} desk`}</span>
                <b>{lotsOf(COIN[b], nearest)}</b>
                <span className="cvx-answer-s">
                  {exact! < 0.5 ? `Less than 1 ${COIN[b].lots} lot would match; 1 lot is Delta's smallest, ${num(nearest / exact!, 1)} times bigger.`
                    : `Exactly ${qty(exact!)} would match; ${num(nearest, 0)} is the nearest whole lot (${pct(off(nearest))} ${how === "value" ? "trade value" : "margin"}).`
                      + (others.length ? ` ${others.map((n) => `${lotsOf(COIN[b], n)}: ${pct(off(n))}`).join(" · ")}.` : "")}
                </span>
              </div>
              <div className="cvx-pair">
                <Side head={`Your ${COIN[a].what} trade`} coin={COIN[a]} lots={lotsN} lev={levA} m={priced(a)} fx={fx} />
                <span className="cvx-eq" aria-hidden="true">=</span>
                <Side head={`The same on ${COIN[b].what}`} coin={COIN[b]} lots={nearest} lev={levB} m={priced(b)} fx={fx} pick />
              </div>
            </>)}

        <div className="cvx-words">
          <span className="cvx-words-i">{INFO}</span>
          <ul>
            <li><b>Lot</b>{` is Delta's contract: 1 BTC lot = ${num(mk.BTC.cv, 8)} BTC, 1 ETH lot = ${num(mk.ETH.cv, 8)} ETH, 1 gold lot = ${num(mk.GOLD.cv, 8)} XAUT (Tether Gold, 1 troy ounce of gold each).`}</li>
            <li><b>Trade value</b> is what the position is worth: lots × lot size × price. Two trades of the same value gain or lose the same dollars on the same % move.</li>
            <li><b>Margin</b> is the money Delta blocks from your wallet while the trade is open: trade value ÷ leverage. At 10x, $100 of trade value blocks $10.</li>
          </ul>
        </div>
      </section>

      {/* 2. one lot of each coin, worded as the desks' rows word it */}
      <section className="cvx-card" aria-label="One lot of each coin">
        <h4 className="cvx-t4">{`One lot of each, at ${mk.BTC.lev === mk.GOLD.lev && mk.BTC.lev === mk.ETH.lev ? `${mk.BTC.lev}x, as the desks trade` : "the desks' leverage"}`}</h4>
        <div className="cvx-lots3">
          {COINS.map((c) => {
            const lu = lotUsd(c.k);
            const m = mk[c.k];
            return (
              <div key={c.k} className="cvx-lot">
                <span className="cvx-lot-h"><b>{c.name}</b> <span className="cvx-chip">{c.product}</span></span>
                <span className="cvx-lot-s">{`1 lot = ${num(m.cv, 8)} ${c.unit}`}</span>
                <b className="cvx-lot-v">{lu ? `${dollar(lu)} · ${fx ? rupee(lu * fx) : "₹ —"} of ${c.what}` : "—"}</b>
                <span className="cvx-lot-m">{lu ? `margin ${dollar(lu / m.lev)} · ${fx ? rupee((lu / m.lev) * fx) : "₹ —"} at ${m.lev}x` : ""}</span>
                <span className="cvx-lot-x">
                  {COINS.filter((o) => o.k !== c.k).map((o) => {
                    const lo = lotUsd(o.k);
                    return <span key={o.k}>{lu && lo ? `= ${qty(lu / lo)} ${o.lots} lots` : ""}</span>;
                  })}
                </span>
              </div>
            );
          })}
        </div>
      </section>

      {/* 3. any amount in any unit */}
      <section className="cvx-card" aria-label="Convert any amount">
        <header className="cvx-h">
          <span className="cvx-logo">{COINS_I}</span>
          <span>
            <h3>Convert any amount</h3>
            <span className="cvx-sub">Coins, lots, dollars and rupees, one into another</span>
          </span>
        </header>
        <div className="cvx-calc">
          <label className="cvx-f">
            <span className="cvx-k">Amount</span>
            <input type="text" inputMode="decimal" value={amt} onChange={(e) => setAmt(e.target.value)}
              aria-invalid={!okAmt} autoComplete="off" spellCheck={false} />
          </label>
          <span className="cvx-f">
            <span className="cvx-k">From</span>
            <Sel value={from} options={unitOpts} onChange={setFrom} label="From" wide />
          </span>
          <button type="button" className="cvx-swap" onClick={() => { setFrom(to); setTo(from); }}
            aria-label="Swap From and To" title="Swap From and To">{SWAP}</button>
          <span className="cvx-f">
            <span className="cvx-k">To</span>
            <Sel value={to} options={unitOpts} onChange={setTo} label="To" wide />
          </span>
        </div>
        <div className="cvx-quick" aria-label="Quick conversions">
          {QUICK.map((q) => {
            const on = q.amt === amt && q.from === from && q.to === to;
            return (
              <button key={q.label} type="button" className={on ? "on" : ""} aria-pressed={on}
                onClick={() => { setAmt(q.amt); setFrom(q.from); setTo(q.to); }}>{q.label}</button>
            );
          })}
        </div>
        <div className="cvx-out" aria-live="polite">
          {!okAmt ? <span className="cvx-wait">Type an amount: a number such as 1, 0.5 or 10000.</span>
            : result === null ? <span className="cvx-wait">{loaded ? "Waiting for the price this needs…" : "Reading the desks' prices…"}</span>
              : (<>
                <div className="cvx-res">
                  <span>{`${said(amount, from)} =`}</span>
                  <b>{said(result, to)}</b>
                </div>
                <div className="cvx-money">
                  <span><span className="cvx-k">In US dollars</span><b>{dollar(usdAmt!)}</b></span>
                  <span><span className="cvx-k">In Indian rupees</span><b>{fx ? rupee(usdAmt! * fx) : "—"}</b></span>
                  {toCoin && whole !== null ? (
                    <span>
                      <span className="cvx-k">Whole lots you can trade</span>
                      <b>{whole ? lotsOf(toCoin, whole) : "less than 1 lot"}</b>
                      <span className="cvx-ms">{whole
                        ? `${dollar(whole * lotUsd(toCoin.k)!)} trade value · margin ${dollar((whole * lotUsd(toCoin.k)!) / mk[toCoin.k].lev)}${fx ? ` (${rupee(((whole * lotUsd(toCoin.k)!) / mk[toCoin.k].lev) * fx)})` : ""} at ${mk[toCoin.k].lev}x`
                        : `the smallest trade is 1 lot = ${dollar(lotUsd(toCoin.k)!)}`}</span>
                    </span>
                  ) : null}
                </div>
              </>)}
        </div>
      </section>

      {/* 4. the full table, folded */}
      <details className="cvx-card cvx-more">
        <summary>Every price in one table</summary>
        <div className="cvx-scroll">
          <table className="cvx-t">
            <thead>
              <tr>
                <th className="l">Coin<NoSort /></th><th>Price in $<NoSort /></th><th>Price in ₹<NoSort /></th>
                {COINS.map((c) => <th key={c.k}>{`= ${c.unit}`}<NoSort /></th>)}
                <th>1 lot<NoSort /></th><th>1 lot in $<NoSort /></th><th>1 lot in ₹<NoSort /></th><th>Margin a lot<NoSort /></th>
              </tr>
            </thead>
            <tbody>
              {COINS.map((r) => {
                const p = mk[r.k].price;
                const lu = lotUsd(r.k);
                return (
                  <tr key={r.k}>
                    <td className="l"><b>{`1 ${r.unit}`}</b> <span className="cvx-dim">{r.what}</span></td>
                    <td>{p ? dollar(p) : "—"}</td>
                    <td>{p && fx ? rupee(p * fx) : "—"}</td>
                    {COINS.map((c) => {
                      const q = mk[c.k].price;
                      return <td key={c.k} className={c.k === r.k ? "cvx-dim" : ""}>{p && q ? qty(p / q) : "—"}</td>;
                    })}
                    <td>{`${num(mk[r.k].cv, 8)} ${r.unit}`}</td>
                    <td>{lu ? dollar(lu) : "—"}</td>
                    <td>{lu && fx ? rupee(lu * fx) : "—"}</td>
                    <td>{lu ? `${dollar(lu / mk[r.k].lev)} at ${mk[r.k].lev}x` : "—"}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </details>

      <div className="cvx-foot">
        <label className="cvx-f cvx-f-fx">
          <span className="cvx-k">USD/INR (₹ a dollar)</span>
          <input type="text" inputMode="decimal" value={fxText ?? (fxRead ? String(fxRead.rate) : "")}
            placeholder="not read yet" onChange={(e) => setFxText(e.target.value)} autoComplete="off" spellCheck={false}
            aria-invalid={fxText !== null && !(fxOwn > 0)} />
        </label>
        <span className="cvx-foot-s">
          {fxMine ? <>Your rate. <button type="button" className="cvx-link" onClick={() => setFxText(null)}>{`Use the page's ₹${fxRead?.rate ?? "—"}`}</button></>
            : fxRead ? `The page's rate, from ${fxRead.source ?? "USD/INR"}${fxRead.asof ? `, read ${istTime(Date.parse(fxRead.asof) / 1000)} IST` : ""}. Type another (Delta's own rupee rate, say) to use it here.`
              : "No USD/INR rate read yet: type one to see rupees."}
          <br />
          {"Prices: "}
          {COINS.map((c, i) => {
            const m = mk[c.k];
            const old = m.at !== null && now - m.at > STALE_S;
            return (
              <span key={c.k} className={old ? "cvx-old" : ""}>
                {`${i ? " · " : ""}${c.product} ${m.price ? dollar(m.price) : "—"}${m.at !== null ? ` (${age(now - m.at)}${old ? ", old" : ""})` : m.price ? " (an open trade's mark)" : ""}`}
              </span>
            );
          })}
          {". Delta India's live quotes as the desks read them, refreshed every 15 s. Fees are not included."}
        </span>
      </div>

      <style jsx global>{`
        .cvx { display: flex; flex-direction: column; gap: 16px; min-width: 0; }
        .cvx-card { display: flex; flex-direction: column; gap: 16px; padding: 20px; background: var(--panel);
          border: 1px solid var(--panel-border); border-radius: 18px; box-shadow: var(--shadow-sm); min-width: 0; }
        .cvx-h { display: flex; align-items: center; gap: 14px; }
        .cvx-logo { flex: none; display: inline-flex; align-items: center; justify-content: center; width: 46px; height: 46px;
          border-radius: 12px; background: var(--brand-dim); color: var(--chart-s1); }
        .cvx-h h3 { margin: 0; font-family: var(--font-display); font-size: 21px; font-weight: 800; color: var(--text); }
        .cvx-sub { display: block; margin-top: 3px; font-size: 13.5px; color: var(--text-muted); }
        .cvx-t4 { margin: 0; font-family: var(--font-display); font-size: 17px; font-weight: 800; color: var(--text); }
        .cvx-k { font-size: 12px; color: var(--text-muted); }
        .cvx-w { font-size: 15px; font-weight: 600; color: var(--text); white-space: nowrap; }
        .cvx-wait { margin: 0; font-size: 13.5px; color: var(--text-muted); }
        .cvx-dim, td.cvx-dim { color: var(--text-faint); }

        .cvx-sel { position: relative; display: inline-flex; align-items: center; min-width: 0; }
        .cvx-sel select { appearance: none; -webkit-appearance: none; font: inherit; font-size: 14.5px; font-weight: 600;
          color: var(--text); background: var(--panel); border: 1px solid var(--panel-border); border-radius: 9px;
          padding: 9px 34px 9px 12px; cursor: pointer; max-width: 100%; }
        .cvx-sel-w select { min-width: 200px; }
        .cvx-chev { position: absolute; right: 11px; display: inline-flex; pointer-events: none; color: var(--text-muted); }
        .cvx input { font: inherit; font-size: 16px; font-weight: 700; color: var(--text); background: var(--panel);
          border: 1px solid var(--panel-border); border-radius: 9px; padding: 9px 12px; min-width: 0;
          font-variant-numeric: tabular-nums; }
        .cvx input[aria-invalid="true"] { border-color: var(--loss); }
        .cvx input:focus-visible, .cvx select:focus-visible, .cvx button:focus-visible, .cvx summary:focus-visible {
          outline: 2px solid var(--chart-s1); outline-offset: 1px; }

        .cvx-ask { display: flex; flex-direction: column; gap: 12px; padding: 16px; border-radius: 14px; background: var(--canvas-soft); }
        .cvx-line { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
        .cvx-step { display: inline-flex; align-items: center; gap: 6px; }
        .cvx-step button { width: 38px; height: 40px; border-radius: 9px; border: 1px solid var(--panel-border);
          background: var(--panel); color: var(--text); font: inherit; font-size: 18px; font-weight: 800; cursor: pointer; }
        .cvx-step input { width: 76px; text-align: center; font-size: 18px; }
        .cvx-swap-t { display: inline-flex; align-items: center; gap: 6px; margin-left: auto; font: inherit; font-size: 13px;
          font-weight: 700; padding: 8px 12px; border-radius: 999px; border: 1px solid var(--panel-border);
          background: var(--panel); color: var(--brand); cursor: pointer; }
        .cvx-by { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
        .cvx-by button, .cvx-quick button { font: inherit; font-size: 12.5px; font-weight: 700; padding: 6px 11px;
          border-radius: 999px; border: 1px solid var(--panel-border); background: var(--panel); color: var(--text-muted);
          cursor: pointer; }
        .cvx-by button.on, .cvx-quick button.on { background: var(--brand-dim); color: var(--brand); border-color: transparent; }

        .cvx-answer { display: flex; flex-direction: column; gap: 4px; padding: 16px 18px; border-radius: 14px;
          background: var(--gain-dim); }
        .cvx-answer-k { font-size: 13px; font-weight: 700; color: var(--gain); text-transform: uppercase; letter-spacing: 0.04em; }
        .cvx-answer b { font-family: var(--font-display); font-size: 34px; font-weight: 800; color: var(--text);
          font-variant-numeric: tabular-nums; line-height: 1.15; }
        .cvx-answer-s { font-size: 13px; color: var(--text-muted); font-variant-numeric: tabular-nums; }
        .cvx-pair { display: grid; grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr); gap: 12px; align-items: stretch; }
        .cvx-eq { align-self: center; font-family: var(--font-display); font-size: 28px; font-weight: 800; color: var(--text-faint); }
        .cvx-side { display: flex; flex-direction: column; gap: 4px; padding: 16px 18px; border-radius: 14px;
          border: 1px solid var(--panel-border); background: var(--panel); min-width: 0; }
        .cvx-pick { border-color: var(--gain); box-shadow: 0 0 0 1px var(--gain); }
        .cvx-side-h { font-size: 12.5px; font-weight: 700; color: var(--text-muted); text-transform: uppercase; letter-spacing: 0.04em; }
        .cvx-lots { font-family: var(--font-display); font-size: 24px; font-weight: 800; color: var(--text); }
        .cvx-side-s { font-size: 12.5px; color: var(--text-faint); font-variant-numeric: tabular-nums; }
        .cvx-dl { margin: 8px 0 0; display: flex; flex-direction: column; }
        .cvx-dl > div { display: flex; justify-content: space-between; align-items: baseline; gap: 12px; padding: 9px 0;
          border-top: 1px solid var(--panel-border); cursor: help; }
        .cvx-dl dt { font-size: 13.5px; color: var(--text-muted); }
        .cvx-dl dd { margin: 0; display: flex; align-items: baseline; gap: 10px; font-variant-numeric: tabular-nums; }
        .cvx-dl dd b { font-size: 17px; font-weight: 800; color: var(--text); white-space: nowrap; }
        .cvx-dl dd span { font-size: 13.5px; color: var(--text-muted); min-width: 76px; text-align: right; white-space: nowrap; }
        .cvx-words { display: flex; gap: 10px; padding: 12px 14px; border-radius: 10px; background: var(--brand-dim);
          font-size: 13px; line-height: 1.5; color: var(--text); }
        .cvx-words-i { flex: none; display: inline-flex; margin-top: 2px; color: var(--chart-s1); }
        .cvx-words ul { margin: 0; padding-left: 16px; display: flex; flex-direction: column; gap: 3px; }

        .cvx-lots3 { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 250px), 1fr)); gap: 12px; }
        .cvx-lot { display: flex; flex-direction: column; gap: 4px; padding: 14px 16px; border-radius: 12px;
          border: 1px solid var(--panel-border); min-width: 0; }
        .cvx-lot-h { display: flex; align-items: center; gap: 8px; font-size: 15px; color: var(--text); }
        .cvx-chip { font-size: 11px; font-weight: 800; padding: 2px 8px; border-radius: 999px; background: var(--canvas-soft);
          color: var(--text-muted); }
        .cvx-lot-s { font-size: 12.5px; color: var(--text-faint); }
        .cvx-lot-v { font-size: 15px; font-weight: 800; color: var(--text); font-variant-numeric: tabular-nums; }
        .cvx-lot-m { font-size: 13px; color: var(--text-muted); font-variant-numeric: tabular-nums; }
        .cvx-lot-x { display: flex; flex-wrap: wrap; gap: 4px 12px; margin-top: 4px; font-size: 12.5px; color: var(--brand);
          font-weight: 700; font-variant-numeric: tabular-nums; }

        .cvx-calc { display: grid; grid-template-columns: minmax(120px, 200px) minmax(0, 1fr) auto minmax(0, 1fr); gap: 12px;
          align-items: end; }
        .cvx-f { display: flex; flex-direction: column; gap: 5px; min-width: 0; }
        .cvx-f .cvx-sel, .cvx-f .cvx-sel select, .cvx-f input { width: 100%; }
        .cvx-f .cvx-sel-w select { min-width: 0; }
        .cvx-swap { display: inline-flex; align-items: center; justify-content: center; width: 42px; height: 42px;
          border-radius: 50%; border: 1px solid var(--panel-border); background: var(--canvas-soft); color: var(--brand);
          cursor: pointer; }
        .cvx-quick { display: flex; flex-wrap: wrap; gap: 8px; }
        .cvx-out { display: flex; flex-direction: column; gap: 12px; padding: 16px 18px; border-radius: 14px;
          background: var(--canvas-soft); min-height: 64px; justify-content: center; }
        .cvx-res { display: flex; align-items: baseline; gap: 10px; flex-wrap: wrap; }
        .cvx-res > span { font-size: 16px; color: var(--text-muted); font-variant-numeric: tabular-nums; }
        .cvx-res b { font-family: var(--font-display); font-size: 26px; font-weight: 800; color: var(--text);
          font-variant-numeric: tabular-nums; overflow-wrap: anywhere; }
        .cvx-money { display: flex; flex-wrap: wrap; gap: 10px 28px; }
        .cvx-money > span { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
        .cvx-money b { font-family: var(--font-display); font-size: 17px; font-weight: 800; color: var(--text);
          font-variant-numeric: tabular-nums; }
        .cvx-ms { font-size: 12px; color: var(--text-faint); font-variant-numeric: tabular-nums; }

        .cvx-more { gap: 12px; }
        .cvx-more summary { cursor: pointer; font-family: var(--font-display); font-size: 16px; font-weight: 800; color: var(--text); }
        .cvx-scroll { overflow-x: auto; }
        .cvx-t { width: 100%; border-collapse: collapse; font-size: 13px; font-variant-numeric: tabular-nums; }
        .cvx-t th { font-size: 11.5px; font-weight: 700; color: var(--text-muted); text-align: right; padding: 6px 10px;
          border-bottom: 1px solid var(--panel-border); white-space: nowrap; }
        .cvx-t td { text-align: right; padding: 8px 10px; color: var(--text); white-space: nowrap; }
        .cvx-t tr + tr td { border-top: 1px solid var(--panel-border); }
        .cvx-t .l { text-align: left; }

        .cvx-foot { display: flex; align-items: flex-end; gap: 10px 16px; flex-wrap: wrap; padding: 0 4px; }
        .cvx-f-fx { width: 170px; }
        .cvx-f-fx input { font-size: 14px; }
        .cvx-foot-s { flex: 1 1 360px; font-size: 12.5px; line-height: 1.55; color: var(--text-muted); }
        .cvx-link { font: inherit; padding: 0; border: 0; background: none; color: var(--brand); font-weight: 700;
          text-decoration: underline; cursor: pointer; }
        .cvx-old { color: var(--loss); }

        @media (max-width: 760px) {
          .cvx-card { padding: 14px; }
          .cvx-pair { grid-template-columns: minmax(0, 1fr); }
          .cvx-eq { justify-self: center; font-size: 22px; }
          .cvx-swap-t { margin-left: 0; }
          .cvx-sel-w select { min-width: 0; }
          .cvx-calc { grid-template-columns: minmax(0, 1fr) auto; }
          .cvx-calc > .cvx-f:first-child { grid-column: 1 / -1; }
          .cvx-calc > .cvx-f:last-child { grid-column: 1 / -1; }
          .cvx-answer b { font-size: 28px; }
          .cvx-dl dd { flex-direction: column; align-items: flex-end; gap: 0; }
          .cvx-dl dd span { min-width: 0; }
        }
      `}</style>
    </div>
  );
}
