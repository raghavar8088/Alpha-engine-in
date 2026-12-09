"use client";
// News-Based Intraday Trading -> Confirmation Scanner: every stock with qualifying news today, its chart read on the last
// closed 5-minute bar, and each strategy's decision. Click a stock for exactly which conditions passed and which failed.
import { useMemo, useState } from "react";
import {
  type Any, STATUS_ORDER, STATUS_WORD, catWord, getScanner, getScannerSymbol, hmIST, num, pct, price, sentiment, statusClass,
  tIST, todayIST, usePoll,
} from "../../lib/newsIntraday";
import { Checks, Drawer, Empty, ErrorLine, ExportButtons, Pill, Th, cells, useSort } from "./NitBits";
import NitPriceChart, { chartInputs } from "./NitPriceChart";
import { exportTable } from "./nitExport";

const rank = (s: string) => { const i = STATUS_ORDER.indexOf(s); return i < 0 ? 99 : i; };
/** The furthest any strategy got with this stock (confirmed beats waiting beats refused). */
export function finalDecision(c: Any): { status: string; sid: string | null } {
  let best = { status: "NOT_APPLICABLE", sid: null as string | null };
  for (const [sid, d] of Object.entries((c.decisions ?? {}) as Record<string, Any>)) {
    if (rank(d.status) < rank(best.status)) best = { status: d.status, sid };
  }
  return best;
}
const techBest = (c: Any) => {
  const xs = Object.values((c.decisions ?? {}) as Record<string, Any>).map((d) => d.tech_score).filter((x) => typeof x === "number");
  return xs.length ? Math.max(...xs) : null;
};
const dayChange = (s: Any) => (typeof s?.gap_pct === "number" && typeof s?.ret_open_pct === "number"
  ? ((1 + s.gap_pct / 100) * (1 + s.ret_open_pct / 100) - 1) * 100 : null);
const emaWord = (s: Any) => {
  if (![s?.ema9, s?.ema20, s?.ema50].every((x) => typeof x === "number")) return "—";
  if (s.ema9 > s.ema20 && s.ema20 > s.ema50) return "Bullish (9 > 20 > 50)";
  if (s.ema9 < s.ema20 && s.ema20 < s.ema50) return "Bearish (9 < 20 < 50)";
  return "Mixed";
};
const breakout = (s: Any) => {
  if (typeof s?.c !== "number" || typeof s?.or_high !== "number" || typeof s?.or_low !== "number") return "—";
  return s.c > s.or_high ? "Above the opening range" : s.c < s.or_low ? "Below the opening range" : "Inside the opening range";
};
const rr = (c: Any) => {
  const d = Object.values((c.decisions ?? {}) as Record<string, Any>).find((x) => x.trigger?.target_r);
  return d ? `${Number(d.trigger.target_r).toFixed(1)} : 1 planned` : "—";
};
const market = (c: Any) => {
  const r = c.relative?.regime;
  if (!r) return "—";
  const bull = /Bullish/.test(r);
  const bear = /Bearish/.test(r);
  const agrees = (c.direction === 1 && bull) || (c.direction === -1 && bear);
  const against = (c.direction === 1 && bear) || (c.direction === -1 && bull);
  return `${r}${agrees ? " · with the news" : against ? " · against the news" : ""}`;
};
const liquidity = (c: Any) => (typeof c.turnover_cr === "number"
  ? `${c.turnover_cr >= 25 ? "OK" : "Thin"} · ₹${Math.round(c.turnover_cr).toLocaleString("en-IN")} cr/day` : "Unknown (refused)");

export default function NitScanner() {
  const [day, setDay] = useState(todayIST());
  const [filter, setFilter] = useState("all");
  const [sym, setSym] = useState("");
  const [open, setOpen] = useState<string | null>(null);
  const live = day === todayIST();
  const sc = usePoll(() => getScanner(day), live ? 20000 : 0, [day, live]);
  const all = useMemo(() => (sc.data?.items ?? []) as Any[], [sc.data]);
  const items = useMemo(() => all.filter((c) => {
    const f = finalDecision(c).status;
    if (sym && !String(c.symbol).includes(sym.trim().toUpperCase())) return false;
    if (filter === "confirmed") return f.endsWith("_CONFIRMED");
    if (filter === "waiting") return f.startsWith("WAITING");
    if (filter === "refused") return !f.endsWith("_CONFIRMED") && !f.startsWith("WAITING");
    return true;
  }), [all, filter, sym]);
  const get = (c: Any, k: string): unknown => ({
    symbol: c.symbol, dir: c.direction, news: c.news_now?.score ?? c.news_score_at_receipt, tech: techBest(c), price: c.snapshot?.c,
    chg: dayChange(c.snapshot), gap: c.snapshot?.gap_pct, rsi: c.snapshot?.rsi, macd: c.snapshot?.macd_hist, adx: c.snapshot?.adx,
    rvol: c.snapshot?.rvol, atr: c.snapshot?.atr, sector: c.relative?.stock_vs_sector_pct, decision: -rank(finalDecision(c).status),
    turnover: c.turnover_cr,
  } as Record<string, unknown>)[k];
  const { sorted, sort, click } = useSort(items, get, { key: "news", desc: true });

  const doExport = (fmt: "csv" | "xlsx") => {
    const head = ["Stock", "Company", "News direction", "News score", "Technical score (best)", "Price (last closed 5-min bar)", "Day change %",
      "Gap %", "VWAP", "EMA alignment", "RSI(14)", "MACD histogram", "ADX", "Relative volume", "ATR(14)", "Sector rank", "Stock vs sector %",
      "Market", "Breakout", "Liquidity", "Risk-reward", "Eligible strategies", "Final decision", "Decided by", "Last scan (IST)"];
    const rows = sorted.map((c) => {
      const s = c.snapshot ?? {};
      const f = finalDecision(c);
      return cells([c.symbol, c.company, sentiment(c.direction).word, c.news_now?.score ?? c.news_score_at_receipt, techBest(c), s.c,
        dayChange(s), s.gap_pct, s.vwap, emaWord(s), s.rsi, s.macd_hist, s.adx, s.rvol, s.atr,
        c.relative?.sector_rank ? `${c.relative.sector_rank}/${c.relative.sectors_ranked}` : "", c.relative?.stock_vs_sector_pct, market(c),
        breakout(s), liquidity(c), rr(c), eligible(c).join(" "), STATUS_WORD[f.status] ?? f.status, f.sid, tIST(c.last_eval_at)]);
    });
    exportTable(fmt, `confirmation-scanner-${day}`, "Scanner", head, rows);
  };

  return (
    <section className="panel">
      <div className="head">
        <div><h2>Confirmation Scanner</h2>
          <p>Stocks with qualifying news, read on each closed 5-minute bar from {sc.data?.last_scan_at ? `the last scan at ${hmIST(sc.data.last_scan_at)} IST` : "the next scan"}. A trade needs the news AND these conditions; a high score never overrides a failed safety, data or risk check. Click a stock for its conditions.</p></div>
        <ExportButtons label="scanner" make={doExport} />
      </div>
      <div className="filters">
        <label>Day<input type="date" value={day} onChange={(e) => setDay(e.target.value || todayIST())} /></label>
        <label>Decision<select value={filter} onChange={(e) => setFilter(e.target.value)}>
          <option value="all">All</option><option value="confirmed">Confirmed</option><option value="waiting">Waiting</option>
          <option value="refused">Refused / expired / not applicable</option></select></label>
        <label>Stock<input value={sym} onChange={(e) => setSym(e.target.value)} placeholder="symbol" /></label>
        <span className="muted" style={{ fontSize: 11.5, paddingBottom: 6 }}>{items.length} of {all.length} stocks{live ? " · refreshes every 20 s" : ""}</span>
      </div>
      <ErrorLine error={sc.error} onRetry={sc.reload} />
      {sc.data && !all.length && <Empty>No stock qualified {live ? "yet today" : "that day"}: no announcement scored high enough with a clear direction. This is not a feed problem - the banner shows the feed’s health.</Empty>}
      {items.length > 0 && <div className="scroll"><table>
        <thead><tr>
          <Th k="symbol" sort={sort} onSort={click} className="l">Stock</Th><Th k="dir" sort={sort} onSort={click} className="l">News</Th>
          <Th k="news" sort={sort} onSort={click}>News score</Th><Th k="tech" sort={sort} onSort={click}>Tech score</Th>
          <Th k="price" sort={sort} onSort={click}>Price</Th><Th k="chg" sort={sort} onSort={click}>Change</Th>
          <Th k="gap" sort={sort} onSort={click}>Gap</Th><Th>VWAP</Th><Th className="l">EMA</Th>
          <Th k="rsi" sort={sort} onSort={click}>RSI</Th><Th k="macd" sort={sort} onSort={click}>MACD</Th>
          <Th k="adx" sort={sort} onSort={click}>ADX</Th><Th k="rvol" sort={sort} onSort={click}>Rel. vol</Th>
          <Th k="atr" sort={sort} onSort={click}>ATR</Th><Th k="sector" sort={sort} onSort={click}>Sector</Th>
          <Th className="l">Market</Th><Th className="l">Breakout</Th><Th k="turnover" sort={sort} onSort={click} className="l">Liquidity</Th>
          <Th className="l">Risk-reward</Th><Th className="l">Eligible</Th><Th k="decision" sort={sort} onSort={click} className="l">Final decision</Th>
        </tr></thead>
        <tbody>{sorted.map((c) => {
          const s = c.snapshot ?? {};
          const f = finalDecision(c);
          const sen = sentiment(c.direction);
          const ch = dayChange(s);
          return (
            <tr key={c._id} className="click" onClick={() => setOpen(c.symbol)}>
              <td className="l"><strong>{c.symbol}</strong><small>{c.company ?? ""}{c.tier === "B" ? " · outside the stream" : ""}</small></td>
              <td className="l"><Pill cls={sen.cls}>{sen.word}</Pill><small>{catWord(c.category)}</small></td>
              <td className="mono">{num(c.news_now?.score ?? c.news_score_at_receipt, 1)}<small>{c.news_now?.fresh ?? ""}</small></td>
              <td className="mono">{num(techBest(c), 0)}</td>
              <td className="mono">{price(s.c)}<small>{s.t ? `${hmIST(s.t)} bar` : ""}</small></td>
              <td className={`mono ${(ch ?? 0) > 0 ? "up" : (ch ?? 0) < 0 ? "down" : ""}`}>{pct(ch)}</td>
              <td className="mono">{pct(s.gap_pct)}</td>
              <td className="mono">{price(s.vwap)}<small>{typeof s.c === "number" && typeof s.vwap === "number" ? (s.c >= s.vwap ? "price above" : "price below") : ""}</small></td>
              <td className="l">{emaWord(s)}</td>
              <td className="mono">{num(s.rsi, 1)}</td>
              <td className="mono">{num(s.macd_hist, 3)}</td>
              <td className="mono">{num(s.adx, 1)}</td>
              <td className="mono">{typeof s.rvol === "number" ? `${num(s.rvol, 2)}x` : "—"}</td>
              <td className="mono">{num(s.atr, 2)}</td>
              <td className="mono">{c.relative?.sector_rank ? `${c.relative.sector_rank}/${c.relative.sectors_ranked}` : "—"}<small>{pct(c.relative?.stock_vs_sector_pct)} vs sector</small></td>
              <td className="l">{market(c)}</td>
              <td className="l">{breakout(s)}</td>
              <td className="l">{liquidity(c)}</td>
              <td className="l">{rr(c)}</td>
              <td className="l">{eligible(c).join(", ") || "—"}</td>
              <td className="l"><Pill cls={statusClass(f.status)}>{STATUS_WORD[f.status] ?? f.status}</Pill>{f.sid && <small>{f.sid}</small>}</td>
            </tr>
          );
        })}</tbody>
      </table></div>}
      {open && <ScannerDetail symbol={open} day={day} onClose={() => setOpen(null)} strategies={sc.data?.strategies ?? []} />}
    </section>
  );
}

function eligible(c: Any): string[] {
  return Object.entries((c.decisions ?? {}) as Record<string, Any>).filter(([, d]) => !["NOT_APPLICABLE", "OFF"].includes(d.status)).map(([k]) => k).sort();
}

export function ScannerDetail({ symbol, day, onClose, strategies }: { symbol: string; day: string; onClose: () => void; strategies: Any[] }) {
  const d = usePoll(() => getScannerSymbol(symbol, day), day === todayIST() ? 30000 : 0, [symbol, day]);
  const cands = (d.data?.candidates ?? []) as Any[];
  const ci = chartInputs(d.data);
  const levels = ((d.data?.positions ?? []) as Any[]).flatMap((p) => [
    { price: Number(p.stoploss), label: `${p.strategy_id} stop`, kind: "stop" as const },
    { price: Number(p.target), label: `${p.strategy_id} target`, kind: "target" as const },
  ]).filter((l) => Number.isFinite(l.price));
  const name = (sid: string) => strategies.find((s: Any) => s.id === sid)?.name ?? "";
  return (
    <Drawer wide title={`${symbol} · conditions`} sub={`Session ${day}. ✓ passed · ✗ failed · … not yet · – no data (never counted as a pass).`} onClose={onClose}>
      <ErrorLine error={d.error} onRetry={d.reload} />
      <NitPriceChart series={ci.series} newsAt={ci.newsAt} entries={ci.entries} levels={levels} />
      {!cands.length && <Empty>{d.data ? "No candidate for this stock that day." : "Loading…"}</Empty>}
      {cands.map((c) => (
        <div key={c._id}>
          <div className="section-title">News: {catWord(c.category)} · score {num(c.news_now?.score ?? c.news_score_at_receipt, 1)} ({c.news_now?.class ?? ""}, {c.news_now?.fresh ?? catWord(c.timing)})</div>
          <dl className="kv">
            <dt>Disseminated</dt><dd>{tIST(c.disseminated_at)} IST · eligible from {tIST(c.eligible_from)} IST</dd>
            <dt>Short selling</dt><dd>{c.short_ok ? "allowed" : "not allowed"} ({c.short_reason ?? "—"})</dd>
            <dt>Price band</dt><dd>{c.circuit ? `±${c.circuit.band_pct}% · ${price(c.circuit.lower)} to ${price(c.circuit.upper)}` : "unknown"}</dd>
            <dt>Traded value</dt><dd>{liquidity(c)} ({c.turnover_source ?? "—"})</dd>
            {c.note && <><dt>Note</dt><dd>{c.note}</dd></>}
          </dl>
          {Object.entries((c.decisions ?? {}) as Record<string, Any>).sort(([a], [b]) => a.localeCompare(b)).map(([sid, dec]) => (
            <details key={sid} open={dec.status?.endsWith("_CONFIRMED")} style={{ borderBottom: "1px solid var(--panel-border)", padding: "8px 0" }}>
              <summary style={{ cursor: "pointer", fontSize: 13 }}>
                <strong>{sid}</strong> {name(sid)}{" "}<Pill cls={statusClass(dec.status)}>{dec.label ?? STATUS_WORD[dec.status] ?? dec.status}</Pill>
                {typeof dec.tech_score === "number" && <span className="muted"> · technical {dec.tech_score.toFixed(0)}/100</span>}
              </summary>
              {(dec.reasons ?? []).length > 0 && <p style={{ fontSize: 12.5, margin: "8px 0" }}><strong>Why:</strong> {dec.reasons.join("; ")}</p>}
              <div className="section-title">Strategy conditions</div>
              <Checks checks={dec.checks ?? []} />
              {dec.tech_groups && <>
                <div className="section-title">Technical confirmation score by group</div>
                <div className="ctrl" style={{ fontSize: 12 }}>{Object.entries(dec.tech_groups as Record<string, Any>).map(([g, v]) => (
                  <Pill key={g} cls="st-mute">{g.replaceAll("_", " ")} {Number(v.points).toFixed(1)}/{v.max}</Pill>))}</div>
                <Checks checks={dec.tech_checks ?? []} />
              </>}
              {dec.trigger && <p className="muted" style={{ fontSize: 12 }}>Trigger: {dec.trigger.level_name} {price(dec.trigger.level)} · stop {price(dec.trigger.stop)} · target {dec.trigger.target_r}R · setup {dec.trigger.setup_id}</p>}
            </details>
          ))}
        </div>
      ))}
    </Drawer>
  );
}
