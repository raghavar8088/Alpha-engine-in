"use client";
// 7 Dec 2026, the owner: "in this module add a tab, name it Conversion: 1 BTC to gold lots, gold lots to BTC lots, BTC
// to ETH, ETH to BTC, in INR how much, in dollars how much". A calculator on what the page already reads every 15 s:
// Delta India's live BTCUSD, ETHUSD and XAUTUSD quotes (each desk status's `quotes`), Delta's lot sizes (each product's
// `contract_value`: 0.001 BTC, 0.01 ETH, 0.001 XAUT on 7 Dec) and leverage, and the page's USD/INR rate (`usd_inr`).
// It reads only; nothing here trades or writes.
import { useState } from "react";
import type { LiveStatus } from "../premium-strategies/LiveDelta";

type Coin = { k: "BTC" | "ETH" | "GOLD"; product: string; name: string; unit: string; lots: string; cv: number };
/** The three coins Delta India trades for the desks. `cv` = a lot's size when no server has read Delta's spec yet. */
const COINS: Coin[] = [
  { k: "BTC", product: "BTCUSD", name: "Bitcoin", unit: "BTC", lots: "BTC", cv: 0.001 },
  { k: "ETH", product: "ETHUSD", name: "Ether", unit: "ETH", lots: "ETH", cv: 0.01 },
  { k: "GOLD", product: "XAUTUSD", name: "Gold", unit: "XAUT", lots: "gold", cv: 0.001 },
];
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
/** The owner's own examples first. */
const QUICK: { amt: string; from: UnitKey; to: UnitKey; label: string }[] = [
  { amt: "1", from: "BTC", to: "GOLD_LOT", label: "1 BTC → gold lots" },
  { amt: "1", from: "GOLD_LOT", to: "BTC_LOT", label: "1 gold lot → BTC lots" },
  { amt: "1", from: "BTC", to: "ETH", label: "1 BTC → ETH" },
  { amt: "1", from: "ETH", to: "BTC", label: "1 ETH → BTC" },
  { amt: "1", from: "BTC_LOT", to: "GOLD_LOT", label: "1 BTC lot → gold lots" },
  { amt: "1", from: "BTC", to: "INR", label: "1 BTC → ₹" },
  { amt: "100", from: "USD", to: "BTC_LOT", label: "$100 → BTC lots" },
  { amt: "10000", from: "INR", to: "GOLD_LOT", label: "₹10,000 → gold lots" },
];
const STALE_S = 300;          // a quote older than this is flagged

type Mkt = { price: number | null; at: number | null; cv: number; lev: number };
/** A coin's freshest price over every desk the page has read, Delta's lot size and the leverage. */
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
const rupee = (v: number) =>
  `₹${v.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: v !== 0 && Math.abs(v) < 0.01 ? 6 : 2 })}`;
const lotsWord = (c: Coin, v: number) => `${c.lots} lot${v === 1 ? "" : "s"}`;
/** An amount in a unit, as words: "1 BTC", "12,574.53 gold lots", "$47,216.79", "₹43,77,705.30". */
function said(v: number, u: UnitKey): string {
  if (u === "USD") return dollar(v);
  if (u === "INR") return rupee(v);
  const c = coinOf(u)!;
  return isLot(u) ? `${qty(v)} ${lotsWord(c, v)}` : `${qty(v)} ${c.unit}`;
}
const istTime = (t: number) => new Date(t * 1000).toLocaleTimeString("en-IN",
  { timeZone: "Asia/Kolkata", hour: "2-digit", minute: "2-digit", hour12: false });
const age = (s: number) => (s < 90 ? `${Math.max(0, Math.round(s))} s ago` : s < 5400 ? `${Math.round(s / 60)} min ago`
  : `${Math.round(s / 3600)} h ago`);

const Swap = () => (
  <svg width={18} height={18} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round"
    strokeLinejoin="round" aria-hidden="true"><path d="M7 16H3m0 0 3-3m-3 3 3 3" /><path d="M3 16h14" />
    <path d="M17 8h4m0 0-3-3m3 3-3 3" /><path d="M21 8H7" /></svg>
);
const Logo = () => (
  <svg width={22} height={22} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round"
    strokeLinejoin="round" aria-hidden="true"><circle cx="8" cy="8" r="5" /><circle cx="16" cy="16" r="5" />
    <path d="M8 6v4M6.5 8h3" /><path d="M14.5 16h3" /></svg>
);
const Chev = () => (
  <svg width={16} height={16} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round"
    strokeLinejoin="round" aria-hidden="true"><path d="m6 9 6 6 6-6" /></svg>
);
/** Opts a header cell out of the app-wide DOM sort (components/SortableTables.tsx): React re-renders these tables. */
const NoSort = () => <span data-sort-mark="" hidden />;

export default function Conversion({ books, now }: { books: (LiveStatus | null)[]; now: number }) {
  const [amt, setAmt] = useState("1");
  const [from, setFrom] = useState<UnitKey>("BTC");
  const [to, setTo] = useState<UnitKey>("GOLD_LOT");
  const [fxText, setFxText] = useState<string | null>(null);     // the owner's own USD/INR, while typed

  const mk = Object.fromEntries(COINS.map((c) => [c.k, marketOf(books, c)])) as Record<Coin["k"], Mkt>;
  const fxRead = books.map((s) => s?.usd_inr).filter((x): x is NonNullable<LiveStatus["usd_inr"]> => !!x && x.rate > 0)
    .sort((a, b) => Date.parse(b.asof ?? "") - Date.parse(a.asof ?? ""))[0] ?? null;
  const fxOwn = fxText !== null ? Number(fxText.replace(/[,\s]/g, "")) : NaN;
  const fx = fxText !== null && Number.isFinite(fxOwn) && fxOwn > 0 ? fxOwn : fxRead?.rate ?? null;
  const fxMine = fxText !== null && fx !== null && fx !== fxRead?.rate;

  /** One unit's worth in dollars; null while its price (or the USD/INR rate) is unknown. */
  const usdPer = (u: UnitKey): number | null => {
    if (u === "USD") return 1;
    if (u === "INR") return fx ? 1 / fx : null;
    const c = coinOf(u)!;
    const m = mk[c.k];
    return m.price ? (isLot(u) ? m.price * m.cv : m.price) : null;
  };
  const lotUsd = (c: Coin) => (mk[c.k].price ? mk[c.k].price! * mk[c.k].cv : null);

  const amount = Number(amt.replace(/[,\s_]/g, ""));
  const okAmt = amt.trim() !== "" && Number.isFinite(amount) && amount >= 0;
  const pf = usdPer(from);
  const pt = usdPer(to);
  const usdAmt = okAmt && pf !== null ? amount * pf : null;
  const result = usdAmt !== null && pt ? usdAmt / pt : null;
  const toCoin = coinOf(to);
  const whole = result !== null && isLot(to) ? Math.floor(result + 1e-9) : null;
  const loaded = books.some(Boolean);

  const pick = (q: (typeof QUICK)[number]) => { setAmt(q.amt); setFrom(q.from); setTo(q.to); };

  return (
    <section className="cv" aria-label="Conversion">
      <header className="cv-head">
        <span className="cv-logo"><Logo /></span>
        <span>
          <h3>Conversion</h3>
          <span className="cv-sub">Bitcoin, ether and gold: coins, Delta lots, dollars and rupees, at Delta India&apos;s live prices</span>
        </span>
      </header>

      <div className="cv-calc">
        <label className="cv-f cv-f-amt">
          <span className="cv-k">Amount</span>
          <input type="text" inputMode="decimal" value={amt} onChange={(e) => setAmt(e.target.value)}
            aria-invalid={!okAmt} autoComplete="off" spellCheck={false} />
        </label>
        <label className="cv-f" htmlFor="cv-from">
          <span className="cv-k">From</span>
          <span className="cv-sel">
            <select id="cv-from" value={from} onChange={(e) => setFrom(e.target.value as UnitKey)}>
              {UNITS.map((u) => <option key={u.k} value={u.k}>{u.name}</option>)}
            </select>
            <span className="cv-chev"><Chev /></span>
          </span>
        </label>
        <button type="button" className="cv-swap" onClick={() => { setFrom(to); setTo(from); }}
          aria-label="Swap From and To" title="Swap From and To"><Swap /></button>
        <label className="cv-f" htmlFor="cv-to">
          <span className="cv-k">To</span>
          <span className="cv-sel">
            <select id="cv-to" value={to} onChange={(e) => setTo(e.target.value as UnitKey)}>
              {UNITS.map((u) => <option key={u.k} value={u.k}>{u.name}</option>)}
            </select>
            <span className="cv-chev"><Chev /></span>
          </span>
        </label>
      </div>

      <div className="cv-quick" aria-label="Quick conversions">
        {QUICK.map((q) => {
          const on = q.amt === amt && q.from === from && q.to === to;
          return (
            <button key={q.label} type="button" className={on ? "on" : ""} aria-pressed={on} onClick={() => pick(q)}>
              {q.label}
            </button>
          );
        })}
      </div>

      <div className="cv-out" aria-live="polite">
        {!okAmt ? <span className="cv-wait">Type an amount: a number such as 1, 0.5 or 10000.</span>
          : result === null ? <span className="cv-wait">{loaded ? "Waiting for the price this needs…" : "Reading the desks' prices…"}</span>
            : (<>
              <div className="cv-eq">
                <span className="cv-from">{`${said(amount, from)} =`}</span>
                <b>{said(result, to)}</b>
              </div>
              <div className="cv-money">
                <span><span className="cv-mk">In US dollars</span><b>{dollar(usdAmt!)}</b></span>
                <span><span className="cv-mk">In Indian rupees</span><b>{fx ? rupee(usdAmt! * fx) : "—"}</b></span>
                {toCoin && isLot(to) && whole !== null ? (
                  <span>
                    <span className="cv-mk">Delta trades whole lots</span>
                    <b>{whole ? `${num(whole, 0)} ${lotsWord(toCoin, whole)}` : "less than 1 lot"}</b>
                    <span className="cv-ms">{whole
                      ? `= ${dollar(whole * lotUsd(toCoin)!)}${fx ? ` · ${rupee(whole * lotUsd(toCoin)! * fx)}` : ""} · margin ${dollar(whole * lotUsd(toCoin)! / mk[toCoin.k].lev)} at ${mk[toCoin.k].lev}x`
                      : `the smallest trade is 1 lot = ${dollar(lotUsd(toCoin)!)}`}</span>
                  </span>
                ) : null}
              </div>
            </>)}
      </div>

      {okAmt && usdAmt !== null ? (
        <div className="cv-card">
          <h4>{`${said(amount, from)} is the same money as`}</h4>
          <div className="cv-scroll">
            <table className="cv-t">
              <thead>
                <tr>
                  <th className="l">Market<NoSort /></th><th>Price<NoSort /></th><th>In coins<NoSort /></th>
                  <th>In Delta lots<NoSort /></th><th>Whole lots<NoSort /></th><th>Margin for the whole lots<NoSort /></th>
                </tr>
              </thead>
              <tbody>
                {COINS.map((c) => {
                  const m = mk[c.k];
                  const lu = lotUsd(c);
                  const lots = lu ? usdAmt / lu : null;
                  const w = lots !== null ? Math.floor(lots + 1e-9) : null;
                  return (
                    <tr key={c.k}>
                      <td className="l"><b>{c.name}</b> <span className="cv-dim">{c.product}</span></td>
                      <td>{m.price ? dollar(m.price) : "—"}</td>
                      <td>{m.price ? `${qty(usdAmt / m.price)} ${c.unit}` : "—"}</td>
                      <td>{lots !== null ? qty(lots) : "—"}</td>
                      <td>{w !== null ? num(w, 0) : "—"}</td>
                      <td>{w && lu ? `${dollar((w * lu) / m.lev)}${fx ? ` · ${rupee(((w * lu) / m.lev) * fx)}` : ""} at ${m.lev}x` : "—"}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      ) : null}

      <div className="cv-two">
        <div className="cv-card">
          <h4>One coin of each</h4>
          <div className="cv-scroll">
            <table className="cv-t">
              <thead>
                <tr>
                  <th className="l">Coin<NoSort /></th><th>In $<NoSort /></th><th>In ₹<NoSort /></th>
                  {COINS.map((c) => <th key={c.k}>{`= ${c.unit}`}<NoSort /></th>)}
                </tr>
              </thead>
              <tbody>
                {COINS.map((r) => {
                  const p = mk[r.k].price;
                  return (
                    <tr key={r.k}>
                      <td className="l"><b>{`1 ${r.unit}`}</b> <span className="cv-dim">{r.name.toLowerCase()}</span></td>
                      <td>{p ? dollar(p) : "—"}</td>
                      <td>{p && fx ? rupee(p * fx) : "—"}</td>
                      {COINS.map((c) => {
                        const q = mk[c.k].price;
                        return <td key={c.k} className={c.k === r.k ? "cv-dim" : ""}>{p && q ? qty(p / q) : "—"}</td>;
                      })}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>

        <div className="cv-card">
          <h4>One Delta lot of each</h4>
          <div className="cv-scroll">
            <table className="cv-t">
              <thead>
                <tr>
                  <th className="l">Lot<NoSort /></th><th>Size<NoSort /></th><th>In $<NoSort /></th><th>In ₹<NoSort /></th>
                  <th>Margin<NoSort /></th>
                  {COINS.map((c) => <th key={c.k}>{`= ${c.lots} lots`}<NoSort /></th>)}
                </tr>
              </thead>
              <tbody>
                {COINS.map((r) => {
                  const lu = lotUsd(r);
                  return (
                    <tr key={r.k}>
                      <td className="l"><b>{`1 ${r.lots} lot`}</b> <span className="cv-dim">{r.product}</span></td>
                      <td>{`${num(mk[r.k].cv, 8)} ${r.unit}`}</td>
                      <td>{lu ? dollar(lu) : "—"}</td>
                      <td>{lu && fx ? rupee(lu * fx) : "—"}</td>
                      <td>{lu ? `${dollar(lu / mk[r.k].lev)} at ${mk[r.k].lev}x` : "—"}</td>
                      {COINS.map((c) => {
                        const lc = lotUsd(c);
                        return <td key={c.k} className={c.k === r.k ? "cv-dim" : ""}>{lu && lc ? qty(lu / lc) : "—"}</td>;
                      })}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <div className="cv-fx">
        <label className="cv-f cv-f-fx">
          <span className="cv-k">USD/INR (₹ a dollar)</span>
          <input type="text" inputMode="decimal" value={fxText ?? (fxRead ? String(fxRead.rate) : "")}
            placeholder="not read yet" onChange={(e) => setFxText(e.target.value)} autoComplete="off" spellCheck={false}
            aria-invalid={fxText !== null && !(fxOwn > 0)} />
        </label>
        <span className="cv-fx-s">
          {fxMine ? <>Your rate. <button type="button" className="cv-link" onClick={() => setFxText(null)}>{`Use the page's ₹${fxRead?.rate ?? "—"}`}</button></>
            : fxRead ? `The page's rate, from ${fxRead.source ?? "USD/INR"}${fxRead.asof ? `, read ${istTime(Date.parse(fxRead.asof) / 1000)} IST` : ""}. Type another (Delta's own rupee rate, say) to use it here.`
              : "No USD/INR rate read yet: type one to see rupees."}
        </span>
      </div>

      <p className="cv-note">
        <b>Prices:</b>
        {COINS.map((c) => {
          const m = mk[c.k];
          const old = m.at !== null && now - m.at > STALE_S;
          return (
            <span key={c.k} className={old ? "cv-old" : ""}>
              {` ${c.product} ${m.price ? dollar(m.price) : "—"}${m.at !== null ? ` (${age(now - m.at)}${old ? ", old" : ""})` : m.price ? " (an open trade's mark)" : ""};`}
            </span>
          );
        })}
        {" Delta India's live quotes as the desks read them, refreshed every 15 s. A lot is Delta's contract: "
          + COINS.map((c) => `${num(mk[c.k].cv, 8)} ${c.unit}`).join(", ") + ". XAUT is Tether Gold, 1 troy ounce (31.1 g) of "
          + "gold each. Margin is a position's value ÷ the leverage, before fees. Delta keeps the wallet in dollars; rupees "
          + "here are at the rate above."}
      </p>

      <style jsx>{`
        .cv { display: flex; flex-direction: column; gap: 16px; padding: 20px; background: var(--panel);
          border: 1px solid var(--panel-border); border-radius: 18px; box-shadow: var(--shadow-sm); min-width: 0; }
        .cv-head { display: flex; align-items: center; gap: 14px; }
        .cv-logo { flex: none; display: inline-flex; align-items: center; justify-content: center; width: 46px; height: 46px;
          border-radius: 12px; background: var(--brand-dim); color: var(--chart-s1); }
        .cv-head h3 { margin: 0; font-family: var(--font-display); font-size: 21px; font-weight: 800; color: var(--text); }
        .cv-sub { display: block; margin-top: 3px; font-size: 13.5px; color: var(--text-muted); }
        .cv-calc { display: grid; grid-template-columns: minmax(120px, 200px) minmax(0, 1fr) auto minmax(0, 1fr); gap: 12px;
          align-items: end; }
        .cv-f { display: flex; flex-direction: column; gap: 5px; min-width: 0; }
        .cv-k { font-size: 12px; color: var(--text-muted); }
        .cv-f input { font: inherit; font-size: 16px; font-weight: 700; color: var(--text); background: var(--panel);
          border: 1px solid var(--panel-border); border-radius: 9px; padding: 9px 12px; min-width: 0; width: 100%;
          font-variant-numeric: tabular-nums; }
        .cv-f input[aria-invalid="true"] { border-color: var(--loss); }
        .cv-f input:focus-visible, .cv-sel select:focus-visible, .cv-swap:focus-visible, .cv-quick button:focus-visible,
        .cv-link:focus-visible { outline: 2px solid var(--chart-s1); outline-offset: 1px; }
        .cv-sel { position: relative; display: flex; align-items: center; }
        .cv-sel select { appearance: none; -webkit-appearance: none; font: inherit; font-size: 14px; color: var(--text);
          background: var(--panel); border: 1px solid var(--panel-border); border-radius: 9px; padding: 10px 34px 10px 12px;
          width: 100%; cursor: pointer; }
        .cv-chev { position: absolute; right: 11px; display: inline-flex; pointer-events: none; color: var(--text-muted); }
        .cv-swap { display: inline-flex; align-items: center; justify-content: center; width: 42px; height: 42px;
          border-radius: 50%; border: 1px solid var(--panel-border); background: var(--canvas-soft); color: var(--brand);
          cursor: pointer; }
        .cv-swap:hover { background: var(--brand-dim); }
        .cv-quick { display: flex; flex-wrap: wrap; gap: 8px; }
        .cv-quick button { font: inherit; font-size: 12.5px; font-weight: 700; padding: 6px 11px; border-radius: 999px;
          border: 1px solid var(--panel-border); background: var(--panel); color: var(--text-muted); cursor: pointer; }
        .cv-quick button:hover { color: var(--text); }
        .cv-quick button.on { background: var(--brand-dim); color: var(--brand); border-color: transparent; }
        .cv-out { display: flex; flex-direction: column; gap: 12px; padding: 16px 18px; border-radius: 14px;
          background: var(--canvas-soft); min-height: 64px; justify-content: center; }
        .cv-wait { font-size: 13.5px; color: var(--text-muted); }
        .cv-eq { display: flex; align-items: baseline; gap: 10px; flex-wrap: wrap; }
        .cv-from { font-size: 17px; color: var(--text-muted); font-variant-numeric: tabular-nums; }
        .cv-eq b { font-family: var(--font-display); font-size: 30px; font-weight: 800; color: var(--text);
          font-variant-numeric: tabular-nums; overflow-wrap: anywhere; }
        .cv-money { display: flex; flex-wrap: wrap; gap: 10px 28px; }
        .cv-money > span { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
        .cv-mk { font-size: 12px; color: var(--text-muted); }
        .cv-money b { font-family: var(--font-display); font-size: 18px; font-weight: 800; color: var(--text);
          font-variant-numeric: tabular-nums; }
        .cv-ms { font-size: 12px; color: var(--text-faint); font-variant-numeric: tabular-nums; }
        .cv-two { display: flex; flex-direction: column; gap: 16px; }
        .cv-card { border: 1px solid var(--panel-border); border-radius: 14px; padding: 14px 16px; min-width: 0; }
        .cv-card h4 { margin: 0 0 8px; font-family: var(--font-display); font-size: 16px; font-weight: 800; color: var(--text); }
        .cv-scroll { overflow-x: auto; }
        .cv-t { width: 100%; border-collapse: collapse; font-size: 13px; font-variant-numeric: tabular-nums; }
        .cv-t th { font-size: 11.5px; font-weight: 700; color: var(--text-muted); text-align: right; padding: 6px 10px;
          border-bottom: 1px solid var(--panel-border); white-space: nowrap; }
        .cv-t td { text-align: right; padding: 8px 10px; color: var(--text); white-space: nowrap; }
        .cv-t tr + tr td { border-top: 1px solid var(--panel-border); }
        .cv-t .l { text-align: left; }
        .cv-dim { color: var(--text-faint); }
        td.cv-dim { color: var(--text-faint); }
        .cv-fx { display: flex; align-items: flex-end; gap: 10px 16px; flex-wrap: wrap; }
        .cv-f-fx { width: 180px; }
        .cv-f-fx input { font-size: 14px; }
        .cv-fx-s { font-size: 12.5px; color: var(--text-muted); padding-bottom: 10px; }
        .cv-link { font: inherit; padding: 0; border: 0; background: none; color: var(--brand); font-weight: 700;
          text-decoration: underline; cursor: pointer; }
        .cv-note { margin: 0; padding: 11px 14px; border-radius: 10px; background: var(--brand-dim); color: var(--text);
          font-size: 12.5px; line-height: 1.5; }
        .cv-old { color: var(--loss); }
        @media (max-width: 720px) {
          .cv { padding: 14px; }
          .cv-calc { grid-template-columns: minmax(0, 1fr) auto; }
          .cv-f-amt { grid-column: 1 / -1; }
          .cv-calc > .cv-f:nth-of-type(2) { grid-column: 1 / 2; }
          .cv-swap { grid-column: 2; grid-row: 2; }
          .cv-calc > .cv-f:last-child { grid-column: 1 / -1; }
          .cv-eq b { font-size: 24px; }
        }
      `}</style>
    </section>
  );
}
