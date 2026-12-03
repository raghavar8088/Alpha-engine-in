"use client";

// The Bull-Run module's page for one stock. Everything shown comes from the stored scan (scores, gates, flags,
// forecasts, chart), the cached screener.in filing page (statements, shareholding) and NSE's own feeds
// (announcements, bulk and block deals). Where no source exists the page says so instead of filling a gap.
import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import PageHeader from "../../../components/PageHeader";
import {
  Any, RATING_CLASS, STAGE_SHORT, addWatch, ago, crore, day, fetchStock, fmt, fmtFixed, inr, pct, removeWatch,
  signClass, stageClass,
} from "../../../lib/bullRun";
import { LineChart } from "../charts";
import BrsStyles from "../styles";

const SECTIONS: [string, string][] = [
  ["overview", "Overview"], ["chart", "Chart"], ["timeline", "Bull-run timeline"], ["technical", "Technical"],
  ["fundamental", "Score breakdown"], ["financials", "Financial results"], ["holding", "Shareholding & institutions"],
  ["valuation", "Valuation"], ["peers", "Peers & sector"], ["forecast", "Return ranges"], ["risks", "Risks & red flags"],
  ["news", "Announcements"], ["company", "Company"], ["data", "Data & sources"],
];
const CAT_ORDER = ["growth", "profitability", "debt_cash", "business", "governance", "valuation", "momentum", "technical",
  "volume", "rs_sector", "breakout"];
const CATALYST_RE = /(order|contract|capacity|expansion|acqui|launch|approval|award|commission|plant|capex|new product|export|joint venture|agreement)/i;
const MGMT_RE = /(investor presentation|transcript|analyst|institutional investor|earnings call|conference call)/i;

function Check({ ok, label, why }: { ok: boolean | null | undefined; label: string; why?: string }) {
  return (
    <div className="check">
      <span className={ok == null ? "u" : ok ? "y" : "n"}>{ok == null ? "?" : ok ? "✓" : "✗"}</span>
      <span>{label}</span><span className="faint">{why ?? ""}</span>
    </div>
  );
}

function Stmt({ t, max = 14 }: { t: Any; max?: number }) {
  if (!t?.rows?.length) return <p className="note">screener.in published no table.</p>;
  const per: string[] = t.periods.slice(-max);
  const off = t.periods.length - per.length;
  return (
    <div className="brs-scroll">
      <table className="stmt">
        <thead><tr><th>Rs crore</th>{per.map((p) => <th key={p}>{p}</th>)}</tr></thead>
        <tbody>{t.rows.map((r: Any) => (
          <tr key={r.label}><td>{r.label}</td>{per.map((_, i) => {
            const v = r.values[off + i];
            return <td key={i}>{v == null ? "—" : Number(v).toLocaleString("en-IN", { maximumFractionDigits: 2 })}</td>;
          })}</tr>
        ))}</tbody>
      </table>
    </div>
  );
}

function Parts({ c, label }: { c: Any; label: string }) {
  if (!c) return null;
  return (
    <div className="card">
      <h3>{label} <span className="sub">score {c.score == null ? "not scored (no data)" : fmt(c.score, 0)} · {Math.round((c.coverage ?? 0) * 100)}% of its weight had data{c.capped ? ` · capped: ${c.capped}` : ""}</span></h3>
      <table className="brs-mini">
        <thead><tr><th>Measure</th><th>Value</th><th>Score (0-100)</th><th>Weight</th></tr></thead>
        <tbody>{(c.parts ?? []).map((p: Any) => (
          <tr key={p.k}>
            <td>{p.label}</td>
            <td>{p.value == null ? <span className="faint">not published</span> : typeof p.value === "boolean" ? (p.value ? "yes" : "no")
              : typeof p.value === "number" ? `${fmt(p.value, 2)}${p.unit === "%" ? "%" : p.unit && p.unit !== "yes/no" ? ` ${p.unit}` : ""}` : String(p.value)}</td>
            <td>{p.score == null ? "—" : fmt(p.score, 0)}</td><td>{Math.round(p.weight * 100)}%</td>
          </tr>
        ))}</tbody>
      </table>
    </div>
  );
}

export default function StockPage({ symbol }: { symbol: string }) {
  const [d, setD] = useState<Any>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const load = useCallback(async () => {
    try {
      setD(await fetchStock(symbol));
      setErr(null);
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    }
  }, [symbol]);
  useEffect(() => { load(); }, [load]);

  const r = d?.row ?? {};
  const det = d?.detail ?? {};
  const f = d?.features ?? {};
  const tech = det.tech ?? {};
  const ch = det.chart ?? {};
  const markers = useMemo(() => {
    const out: { i: number; label: string }[] = [];
    const dates: string[] = ch.d ?? [];
    const at = (iso?: string, label?: string) => {
      if (!iso) return;
      const i = dates.indexOf(iso);
      if (i >= 0) out.push({ i, label: label ?? "" });
    };
    at(r.run_start, "run start");
    at(r.confirm_date, "confirmed");
    return out;
  }, [ch.d, r.run_start, r.confirm_date]);

  const toggleWatch = async () => {
    setBusy(true);
    try {
      if (d?.watch) await removeWatch(symbol); else await addWatch(symbol);
      await load();
    } finally {
      setBusy(false);
    }
  };

  if (err) {
    return <div className="brs"><BrsStyles /><PageHeader crumb="Fundamental Rating › Bull-Run Stocks" title={symbol} />
      <div className="err">{err}</div><Link href="/bull-run-stocks">← Back to the leaderboard</Link></div>;
  }
  if (!d) return <div className="brs"><BrsStyles /><PageHeader crumb="Fundamental Rating › Bull-Run Stocks" title={symbol} /><p className="note">Loading…</p></div>;

  const w = d.weights ?? {};
  const cats = r.cats ?? {};
  const live = CAT_ORDER.filter((k) => cats[k] != null && (w[k] ?? 0) > 0);
  const lw = live.reduce((a, k) => a + (w[k] ?? 0), 0);
  const gates: Any[] = det.gates ?? [];
  const flags: Any[] = det.flags ?? [];
  const fc: Any[] = det.forecast ?? [];
  const ann: Any[] = det.ann ?? [];
  const catalysts = ann.filter((a) => CATALYST_RE.test(`${a.desc ?? ""} ${a.text ?? ""}`));
  const mgmt = ann.filter((a) => MGMT_RE.test(`${a.desc ?? ""} ${a.text ?? ""}`));
  const tt = det.checklists?.trend_template ?? {};
  const TT_LABELS: Record<string, string> = {
    above_150_200: "Close above the 150- and 200-day averages", "150_above_200": "150-day above the 200-day",
    "200_rising": "200-day rising for a month or more", "50_above_150_200": "50-day above the 150- and 200-day",
    above_50: "Close above the 50-day", "30pct_above_low": "30%+ above the 52-week low",
    within_25pct_high: "Within 25% of the 52-week high", rs_70: "RS rating 70+",
  };
  const v = (x: Any) => (x == null ? "—" : x);
  const sh = d.statements?.shareholding;
  const peHist: Any[] = det.pe_hist ?? [];

  return (
    <div className="brs">
      <BrsStyles />
      <PageHeader crumb="Fundamental Rating › Bull-Run Stocks" title={`${r.name ?? symbol} (${symbol})`}
        subtitle={<>{r.sector ?? "—"} · {r.industry ?? "—"} · {r.cap_bucket ?? "—"}{r.index_label ? ` · ${r.index_label}` : ""} ·
          {" "}data as of {day(r.v_at)}</>}
        onRefresh={load}
        actions={<><button className="btn" onClick={toggleWatch} disabled={busy}>{d.watch ? "★ On watchlist" : "☆ Add to watchlist"}</button>
          <Link className="btn" href="/bull-run-stocks">← Leaderboard</Link></>} />
      <nav className="sec-nav">{SECTIONS.map(([k, l]) => <a key={k} href={`#${k}`}>{l}</a>)}</nav>

      <section id="overview">
        <div className="hero">
          <span className="px">{inr(r.ltp ?? r.close)}</span>
          <span className={signClass(r.ltp_chg ?? r.chg1d)}>{pct(r.ltp_chg ?? r.chg1d)} {r.ltp != null ? `live, ${ago(r.ltp_at)}` : "last session"}</span>
          {r.rating ? <span className={`badge ${RATING_CLASS[r.rating_key] ?? ""}`}>{r.rating} · {fmt(r.overall, 0)}/100</span> : <span className="badge r-mid">Insufficient data for a rating</span>}
          <span className={`badge ${stageClass(r.stage)}`}>{r.stage_label ?? "—"}</span>
          <span className={`badge ${r.qualified ? "r-top" : "st-base"}`}>{r.qualified ? `Qualified${r.q_since ? ` since ${day(r.q_since)}` : ""}` : "Not qualified"}</span>
          <span>Market cap <b>{crore(r.mcap)}</b></span>
        </div>
        <div className="tiles">
          {[["Overall combined", r.overall], ["Fundamental strength", r.fund], ["Technical strength", r.technical], ["Momentum", r.momentum],
            ["Bull-run strength", r.bull], ["Financial growth", r.growth_score], ["Business quality", r.business_score],
            ["Valuation", r.valuation_score], ["Institutional confidence", r.inst_score], ["Sector strength", r.sector_score],
            ["Trend sustainability", r.scores?.sustain], ["Risk (higher = riskier)", r.risk_score]].map(([l, x]) => (
            <div className="tile" key={l as string}><div className="l">{l}</div><div className="v">{x == null ? "—" : fmt(x, 0)}</div></div>
          ))}
        </div>
        <div className="grid2">
          <div className="card">
            <h3>{r.qualified ? "Why it qualifies" : "Qualification gates"}<span className="sub">thresholds are on the main page&apos;s settings</span></h3>
            {gates.map((g) => <Check key={g.k} ok={g.ok} label={g.label} why={`${typeof g.value === "number" ? fmt(g.value, 1) : v(g.value)} (needs ${g.need})`} />)}
            <h3 style={{ marginTop: 14 }}>What would end the qualification</h3>
            <ul className="facts">
              {gates.filter((g) => typeof g.value === "number").map((g) => {
                const need = Number(String(g.need).replace(/[^\d.]/g, ""));
                return <li key={g.k}>{g.label} falling below {g.need.replace(">= ", "")}{Number.isFinite(need) ? ` (now ${fmt(g.value, 1)}, margin ${fmt(g.value - need, 1)})` : ""}</li>;
              })}
              <li>The stage leaving the confirmed set, i.e. any of these closes:</li>
              {(tech.invalidation ?? []).map((x: Any) => <li key={x.k} style={{ marginLeft: 16 }}>{x.label}: {inr(x.level)}</li>)}
              <li>A critical red flag: any very-high flag (auditor resignation, exchange GSM surveillance, negative net worth, pledge over 50%), or a high one on losses, operating cash flow, debt, dilution, promoter selling or pledge, manipulation or surveillance</li>
            </ul>
          </div>
          <div className="card">
            <h3>Why this rating<span className="sub">each category&apos;s score × its share of the weight</span></h3>
            <table className="brs-mini">
              <thead><tr><th>Category</th><th>Score</th><th>Weight</th><th>Share used</th><th>Adds</th></tr></thead>
              <tbody>{CAT_ORDER.map((k) => {
                const s = cats[k];
                const share = s != null && lw ? (w[k] ?? 0) / lw : 0;
                return <tr key={k}><td>{d.category_labels?.[k] ?? k}</td><td>{s == null ? "no data" : fmt(s, 0)}</td><td>{w[k]}%</td>
                  <td>{s == null ? "—" : `${(share * 100).toFixed(1)}%`}</td><td>{s == null ? "—" : fmtFixed(s * share, 1)}</td></tr>;
              })}</tbody>
            </table>
            <p className="note">Combined = sum of the last column = <b>{fmt(r.overall, 1)}</b>. Fundamental strength uses the first six rows alone
              ({Math.round((r.fund_cov ?? 0) * 100)}% of their weight had data); a missing category passes its weight on, never scores 0.</p>
            <div className="grid2" style={{ gap: 10 }}>
              <div><b style={{ fontSize: 13 }}>Strengths (scored 80+)</b><ul className="facts">{(d.strengths ?? []).map((x: string) => <li key={x}>{x}</li>)}{!d.strengths?.length && <li className="faint">none</li>}</ul></div>
              <div><b style={{ fontSize: 13 }}>Weaknesses (scored 40 or less)</b><ul className="facts">{(d.weaknesses ?? []).map((x: string) => <li key={x}>{x}</li>)}{!d.weaknesses?.length && <li className="faint">none</li>}</ul></div>
            </div>
          </div>
        </div>
      </section>

      <section id="chart" className="card">
        <h3>Price<span className="sub">adjusted for splits and bonuses; last {ch.d?.length ?? 0} sessions</span></h3>
        {ch.d?.length ? (
          <>
            <LineChart title={`${symbol} close with its 50- and 200-day averages`} x={ch.d} markers={markers}
              series={[{ key: "c", label: "Close", color: "var(--brs-s1)", values: ch.c },
                { key: "s50", label: "50-day", color: "var(--brs-s2)", values: ch.sma50 },
                { key: "s200", label: "200-day", color: "var(--brs-s3)", values: ch.sma200 }]}
              xFmt={(s) => day(s)} height={300} />
            <div className="grid2">
              <LineChart title="RSI (14)" x={ch.d} yDomain={[0, 100]} height={150} xFmt={(s) => day(s)}
                series={[{ key: "rsi", label: "RSI", color: "var(--brs-s1)", values: ch.rsi }]} yFmt={(x) => x.toFixed(0)} />
              <LineChart title="Bull-run stage (1 accumulation … 9 ended; 0 = not enough history)" x={ch.d} yDomain={[0, 9]} height={150}
                xFmt={(s) => day(s)} series={[{ key: "stage", label: "Stage", color: "var(--brs-s1)", values: ch.stage }]}
                yFmt={(x) => String(Math.round(x))} />
            </div>
          </>
        ) : <p className="note">No chart data stored for this stock yet.</p>}
      </section>

      <section id="timeline" className="card">
        <h3>Bull-run timeline</h3>
        {r.run_start ? (
          <table className="kv" style={{ maxWidth: 760 }}><tbody>
            <tr><td>Current stage</td><td><span className={`badge ${stageClass(r.stage)}`}>{r.stage_label}</span></td></tr>
            <tr><td>Run started (lowest close before the uptrend held)</td><td>{day(r.run_start)} at {inr(r.run_start_px)}{r.run_start_clipped ? " (began before the 4-year window; the start is the window's first session)" : ""}</td></tr>
            <tr><td>Uptrend first held (close and 50-day above the 200-day)</td><td>{day(tech.run_b_date)}</td></tr>
            <tr><td>Confirmed by the trend template</td><td>{r.confirm_date ? day(r.confirm_date) : "not yet"}</td></tr>
            <tr><td>Golden cross (50-day over 200-day, last year)</td><td>{r.golden_cross ? day(r.golden_cross) : "none in the last year"}</td></tr>
            <tr><td>Highest close in the run</td><td>{inr(r.run_peak)} on {day(r.run_peak_date)}</td></tr>
            <tr><td>Current price</td><td>{inr(r.close)} ({pct(r.dd_from_peak)} from the run&apos;s peak)</td></tr>
            <tr><td>Duration</td><td>{fmt(r.run_cal_days, 0)} days ({fmt(r.run_days, 0)} sessions)</td></tr>
            <tr><td>Return since the run started</td><td className={signClass(r.run_ret)}>{pct(r.run_ret)}</td></tr>
            <tr><td>Deepest correction inside the run</td><td>{pct(r.run_mdd)}</td></tr>
            <tr><td>Sessions above the 50-day during the run</td><td>{tech.run_above50 != null ? `${fmt(tech.run_above50, 0)}%` : "—"}</td></tr>
            <tr><td>Momentum direction</td><td>{r.accel ? "accelerating (1- and 3-month momentum faster than a month ago)" : "not accelerating"}</td></tr>
            <tr><td>Trend sustainability score</td><td>{fmt(r.scores?.sustain, 0)}</td></tr>
            <tr><td>Reversal risk</td><td><b className={`risk-${String(r.reversal_risk).replace(" ", "")}`}>{r.reversal_risk}</b> {(r.reversal_why ?? []).join(", ")}</td></tr>
          </tbody></table>
        ) : (
          <p className="note">Not in a bull run now ({r.stage_label}).{r.last_run_end ? ` The last run ended on ${day(r.last_run_end)} at ${inr(r.last_run_end_px)}; ${pct(r.since_end_ret)} since.` : ""}</p>
        )}
      </section>

      <section id="technical" className="grid2">
        <div className="card">
          <h3>Indicators</h3>
          <table className="kv"><tbody>
            <tr><td>RSI (14) / MFI (14)</td><td>{fmt(r.rsi, 0)} / {fmt(tech.mfi, 0)}</td></tr>
            <tr><td>MACD / signal / histogram</td><td>{fmt(tech.macd, 2)} / {fmt(tech.macd_sig, 2)} / {fmt(tech.macd_hist, 2)}{tech.macd_cross_up ? " · bullish cross in the last 10 sessions" : ""}</td></tr>
            <tr><td>ADX / +DI / −DI</td><td>{fmt(r.adx, 0)} / {fmt(tech.pdi, 0)} / {fmt(tech.mdi, 0)}</td></tr>
            <tr><td>Supertrend (10, 3)</td><td>{tech.st_up ? "up" : "down"} at {inr(tech.st)}</td></tr>
            <tr><td>Moving averages 20 / 50 / 100 / 150 / 200</td><td>{[tech.sma20, tech.sma50, tech.sma100, tech.sma150, tech.sma200].map((x) => fmt(x, 1)).join(" / ")}</td></tr>
            <tr><td>Bullish alignment (close &gt; 20 &gt; 50 &gt; 100 &gt; 200)</td><td>{tech.ma_aligned == null ? "—" : tech.ma_aligned ? "yes" : "no"}</td></tr>
            <tr><td>200-day slope (1 month)</td><td>{pct(tech.sma200_slope, 2)}</td></tr>
            <tr><td>Daily / weekly / monthly trend</td><td>{[tech.daily_up, tech.weekly_up, tech.monthly_up].map((x) => x == null ? "—" : x ? "up" : "not up").join(" / ")}</td></tr>
            <tr><td>Higher highs / higher lows (last 3 swings)</td><td>{tech.hh ? "yes" : "no"} / {tech.hl ? "yes" : "no"}</td></tr>
            <tr><td>VWAP 20 sessions / anchored at the run start</td><td>{inr(tech.vwap20)} / {inr(tech.avwap)}</td></tr>
            <tr><td>Bollinger width vs its 120-session low</td><td>{fmt(tech.bb_expansion, 2)}x</td></tr>
            <tr><td>ATR (14)</td><td>{inr(tech.atr)} ({pctPlainSafe(tech.atr_pct)} of price)</td></tr>
            <tr><td>OBV</td><td>{tech.obv_up ? "rising" : "not rising"}{tech.obv_high ? ", at a 52-week high" : ""}</td></tr>
            <tr><td>Up-day / down-day volume (50 sessions)</td><td>{fmt(tech.ud_vol, 2)}</td></tr>
            <tr><td>Relative volume today / last 5 sessions</td><td>{fmt(r.rv, 2)}x / {fmt(r.rv5 ?? tech.rv5, 2)}</td></tr>
            <tr><td>Delivery % (20 sessions) and vs its 60-session average</td><td>{fmt(r.deliv_20d, 1)}% · {fmt(tech.deliv_ratio, 2)}x</td></tr>
            <tr><td>Distribution days (25 sessions)</td><td>{fmt(r.dist25, 0)}</td></tr>
            <tr><td>RS rating (IBD weighting, 1-99)</td><td>{fmt(r.rs_rating, 0)}</td></tr>
            <tr><td>vs NIFTY 50: 3M / 6M / 1Y</td><td>{pct(r.rs_n50_3m)} / {pct(r.rs_n50_6m)} / {pct(r.rs_n50_1y)}</td></tr>
            <tr><td>vs NIFTY 500: 3M / 6M / 1Y</td><td>{pct(r.rs_n500_3m)} / {pct(r.rs_n500_6m)} / {pct(r.rs_n500_1y)}</td></tr>
            <tr><td>vs its sector&apos;s median, 3M</td><td>{pct(r.sector_rel_3m)}</td></tr>
            <tr><td>52-week high / distance</td><td>{inr(r.hi52)} / {pct(r.from_hi52)}{r.new_hi52 ? " · new 52-week high this week" : ""}</td></tr>
            <tr><td>All-time high / distance</td><td>{inr(r.ath)} / {pct(r.from_ath)}{r.new_ath ? " · at an all-time high" : ""}</td></tr>
            <tr><td>Support / resistance</td><td>{inr(r.support)} / {r.resistance ? inr(r.resistance) : "none overhead (at highs)"}</td></tr>
            <tr><td>Extension above the 50- / 200-day</td><td>{pct(r.ext50)} / {pct(r.ext200)}</td></tr>
          </tbody></table>
        </div>
        <div>
          <div className="card">
            <h3>Trend template (Minervini){" "}<span className="sub">{r.tt ?? "—"} of 8</span></h3>
            {Object.keys(TT_LABELS).map((k) => <Check key={k} ok={tt[k]} label={TT_LABELS[k]} />)}
          </div>
          <div className="card">
            <h3>CAN SLIM checklist (O&apos;Neil)</h3>
            {(det.checklists?.canslim ?? []).map((x: Any) => <Check key={x.k} ok={x.ok} label={`${x.k}: ${x.label}`} why={x.why} />)}
          </div>
          <div className="card">
            <h3>Patterns and setups<span className="sub">descriptors; not part of any score</span></h3>
            <ul className="facts">
              {tech.vcp ? <li>Volatility contraction: pullbacks {tech.vcp.contractions.join("% → ")}%, pivot {inr(tech.vcp.pivot)}, volume at {tech.vcp.vol_dry}x its 50-day average</li> : <li className="faint">No volatility contraction (VCP)</li>}
              {tech.base ? <li>Base: {tech.base.length} sessions, {tech.base.depth}% deep, pivot {inr(tech.base.pivot)}{tech.base.ended_ago ? `, ended ${tech.base.ended_ago} sessions ago` : ""}</li> : <li className="faint">No tight base (15-60 sessions within 15%)</li>}
              {r.potential_bo && <li>Potential breakout: within 5% below the pivot {inr(r.pivot)}</li>}
              {r.fresh_bo && <li>Fresh breakout above the prior 52-week high in the last 10 sessions{r.fresh_bo_vol ? " on 1.5x+ volume" : ""}</li>}
              {tech.retest && <li>Breakout above {inr(tech.retest.level)} on {day(tech.retest.date)} retested and held</li>}
              {r.failed_bo && <li className="down">Failed breakout: back 5%+ below a recent breakout level</li>}
              {r.healthy_pullback && <li>Healthy pullback: {pct(r.from_hi52)} from the high, holding the 50-day on lighter volume</li>}
              {(tech.patterns ?? []).map((p: Any) => <li key={p.name + p.state}>{p.name} ({p.state}): {p.why}</li>)}
              {tech.recovery_10d != null && <li>Recovery from the 10-session low: {pct(tech.recovery_10d)}</li>}
            </ul>
          </div>
        </div>
      </section>

      <section id="fundamental">
        <div className="grid2">
          {["growth", "profitability", "debt_cash", "business", "governance", "valuation", "institutional", "sector"].map((k) => (
            <Parts key={k} c={det.breakdown?.[k]} label={d.category_labels?.[k] ?? (k === "institutional" ? "Institutional confidence" : "Sector strength")} />
          ))}
        </div>
        <div className="card">
          <h3>Piotroski F-score<span className="sub">{f.piotroski ? `${f.piotroski.score} of ${f.piotroski.of} signals that could be read` : "not computed"}</span></h3>
          {(f.piotroski?.items ?? []).map((x: Any) => <Check key={x.k} ok={x.ok} label={x.label} why={x.proxy ?? ""} />)}
        </div>
        <p className="note">Technical categories (momentum {fmt(cats.momentum, 0)}, technical {fmt(cats.technical, 0)}, volume {fmt(cats.volume, 0)},
          relative strength and sector {fmt(cats.rs_sector, 0)}, breakout and sustainability {fmt(cats.breakout, 0)}) are computed by the rules in
          {" "}app/services/bull_run/tech.py, the same code the 2016-2026 backtest ran.</p>
      </section>

      <section id="financials">
        <div className="card"><h3>Quarterly results<span className="sub">{f.q_latest ? `latest ${f.q_latest}` : ""}</span></h3><Stmt t={d.statements?.quarters} max={13} /></div>
        <div className="card"><h3>Profit and loss, yearly</h3><Stmt t={d.statements?.annual} max={13} /></div>
        <div className="card"><h3>Balance sheet</h3><Stmt t={d.statements?.balance_sheet} max={13} /></div>
        <div className="card"><h3>Cash flow</h3><Stmt t={d.statements?.cash_flow} max={13} /></div>
        <div className="card"><h3>Efficiency ratios</h3><Stmt t={d.statements?.ratios} max={13} /></div>
        <div className="card">
          <h3>Derived figures</h3>
          <table className="kv"><tbody>
            <tr><td>Revenue CAGR 3 / 5 / 10 years</td><td>{pct(f.sales_cagr3, 0)} / {pct(f.sales_cagr5, 0)} / {pct(f.sales_cagr10, 0)}</td></tr>
            <tr><td>Profit CAGR 3 / 5 / 10 years</td><td>{pct(f.profit_cagr3, 0)} / {pct(f.profit_cagr5, 0)} / {pct(f.profit_cagr10, 0)}</td></tr>
            <tr><td>EPS CAGR 3 years · operating profit (EBITDA) CAGR 3 years</td><td>{pct(f.eps_cagr3)} · {pct(f.op_cagr3)}</td></tr>
            <tr><td>Latest quarter YoY: revenue / profit / EPS / operating profit</td><td>{pct(f.q_sales_yoy)} / {pct(f.q_np_yoy)} / {pct(f.q_eps_yoy)} / {pct(f.q_op_yoy)}</td></tr>
            <tr><td>Quarter on quarter: revenue / profit</td><td>{pct(f.q_sales_qoq)} / {pct(f.q_np_qoq)}</td></tr>
            <tr><td>Earnings accelerating (3 quarters)</td><td>{f.q_np_accel == null ? "not enough quarters" : f.q_np_accel ? "yes" : "no"}</td></tr>
            <tr><td>ROE / ROCE / ROA / ROIC (approx.)</td><td>{fmt(f.roe, 1)}% / {fmt(f.roce, 1)}% / {fmt(f.roa, 1)}% / {fmt(f.roic, 1)}%</td></tr>
            <tr><td>Operating (EBITDA) margin TTM / 3-year average / net margin</td><td>{fmt(f.opm_ttm, 1)}% / {fmt(f.opm_avg3, 1)}% / {fmt(f.net_margin_ttm, 1)}%</td></tr>
            <tr><td>Asset turnover · inventory turnover</td><td>{fmt(f.asset_turnover, 2)}x · {fmt(f.inventory_turnover, 1)}x</td></tr>
            <tr><td>Debt / equity · borrowings · debt / EBITDA · interest cover</td><td>{fmt(f.de, 2)} · {crore(f.borrowings)} · {fmt(f.debt_ebitda, 2)}x · {fmt(f.interest_cover, 1)}x</td></tr>
            <tr><td>Debtor days · inventory days · cash conversion cycle · working-capital days</td><td>{fmt(f.debtor_days, 0)} · {fmt(f.inventory_days, 0)} · {fmt(f.ccc, 0)} · {fmt(f.wc_days, 0)}</td></tr>
            <tr><td>Operating cash flow (latest year) · CFO / profit, 3 years · CFO / EBITDA</td><td>{crore(f.cfo)} · {fmt(f.cfo_np3, 2)}x · {fmt(f.cfo_ebitda, 0)}%</td></tr>
            <tr><td>Free cash flow (latest year) · 3-year total · growth</td><td>{crore(f.fcf)} · {crore(f.fcf3)} · {pct(f.fcf_growth)} <span className="faint">({f.fcf_basis})</span></td></tr>
            <tr><td>Other income / pre-tax profit (one-off income check)</td><td>{fmt(f.other_income_share, 0)}%</td></tr>
            <tr><td>Accruals (profit minus operating cash, / assets)</td><td>{f.accruals == null ? "—" : `${(f.accruals * 100).toFixed(1)}%`}</td></tr>
            {f.lender && <tr><td>Gross / net NPA · NIM proxy · deposit growth · net worth / assets</td><td>{fmt(f.gnpa, 2)}% / {fmt(f.nnpa, 2)}% · {fmt(f.nim_proxy, 2)}% · {pct(f.deposit_growth)} · {fmt(f.equity_assets, 1)}%</td></tr>}
          </tbody></table>
        </div>
      </section>

      <section id="holding" className="grid2">
        <div className="card"><h3>Shareholding history (%)</h3><Stmt t={sh} max={12} /></div>
        <div className="card">
          <h3>Institutional activity</h3>
          <table className="kv"><tbody>
            <tr><td>Promoter · change 1Q / 4Q</td><td>{fmt(f.promoter, 2)}% · {pct(f.promoter_chg_1q, 2)} / {pct(f.promoter_chg_4q, 2)}</td></tr>
            <tr><td>FII · change 1Q / 4Q</td><td>{fmt(f.fii, 2)}% · {pct(f.fii_chg_1q, 2)} / {pct(f.fii_chg_4q, 2)}</td></tr>
            <tr><td>DII (mutual funds, insurers, banks) · change 1Q / 4Q</td><td>{fmt(f.dii, 2)}% · {pct(f.dii_chg_1q, 2)} / {pct(f.dii_chg_4q, 2)}</td></tr>
            <tr><td>Shareholders, change over 4 quarters</td><td>{pct(f.holders_chg_4q)}</td></tr>
            <tr><td>Promoter pledge</td><td>{r.pledge == null ? "not available (NSE's pledge feed does not answer this server)" : `${fmt(r.pledge, 1)}%`}</td></tr>
          </tbody></table>
          <h3 style={{ marginTop: 12 }}>Bulk and block deals, last 90 days<span className="sub">NSE files, collected from 4 Nov 2026</span></h3>
          {(det.deals ?? []).length ? (
            <div className="brs-scroll"><table className="brs-mini">
              <thead><tr><th>Day</th><th>Kind</th><th>Client</th><th>Side</th><th>Quantity</th><th>Price</th></tr></thead>
              <tbody>{det.deals.map((x: Any, i: number) => (
                <tr key={i}><td>{day(x.d)}</td><td>{x.kind}</td><td>{x.client}{x.inst ? " (institution)" : ""}</td><td>{x.side}</td><td>{fmt(x.qty, 0)}</td><td>{inr(x.price)}</td></tr>
              ))}</tbody></table></div>
          ) : <p className="note">No bulk or block deal in the last 90 days.</p>}
        </div>
      </section>

      <section id="valuation" className="grid2">
        <div className="card">
          <h3>Valuation at {inr(r.close)}</h3>
          <table className="kv"><tbody>
            <tr><td>P/E · industry median ({det.ind?.group ?? "—"})</td><td>{fmt(r.pe, 1)} · {fmt(det.ind?.pe_med, 1)}</td></tr>
            <tr><td>P/E against its own 5-year median</td><td>{r.pe_hist_med ? `${fmt(r.pe_hist_med, 1)} median` : "not enough history"}</td></tr>
            <tr><td>P/B · industry median</td><td>{fmt(r.pb, 2)} · {fmt(det.ind?.pb_med, 2)}</td></tr>
            <tr><td>PEG (P/E / 3-year profit CAGR)</td><td>{fmt(r.peg, 2)}</td></tr>
            <tr><td>EV / EBITDA (no cash netted)</td><td>{fmt(r.ev_ebitda, 1)}</td></tr>
            <tr><td>Price / sales</td><td>{fmt(r.ps, 2)}</td></tr>
            <tr><td>Free-cash-flow yield · dividend yield</td><td>{pct(r.fcf_yield, 2)} · {fmt(r.div_yield, 2)}%</td></tr>
            <tr><td>Graham number (√(22.5 × EPS × book value)) · margin of safety</td><td>{inr(r.graham)} · {pct(r.graham_mos)}</td></tr>
          </tbody></table>
          <p className="note">The Graham number is a textbook formula for a conservative fair value, not a price target. The historical P/E uses
            year-end prices with today&apos;s share count, an approximation.</p>
        </div>
        <div className="card">
          <h3>P/E at past fiscal year-ends<span className="sub">approximate</span></h3>
          {peHist.length ? (
            <table className="brs-mini"><thead><tr><th>Year-end</th><th>P/E</th></tr></thead>
              <tbody>{peHist.map((x: Any) => <tr key={x.fy}><td>{day(x.fy)}</td><td>{fmt(x.pe, 1)}</td></tr>)}</tbody></table>
          ) : <p className="note">Not enough priced year-ends (10-year price store, filed annual profits).</p>}
        </div>
      </section>

      <section id="peers" className="grid2">
        <div className="card">
          <h3>Peers<span className="sub">{det.ind?.group ?? r.industry ?? ""}, largest first</span></h3>
          <div className="brs-scroll"><table className="brs-mini">
            <thead><tr><th>Stock</th><th>Mcap</th><th>Overall</th><th>Fund.</th><th>Bull</th><th>P/E</th><th>ROCE</th><th>D/E</th><th>Profit gr.</th><th>1Y</th><th>Stage</th></tr></thead>
            <tbody>{(d.peers ?? []).map((p: Any) => (
              <tr key={p.symbol} style={p.symbol === symbol ? { fontWeight: 700 } : undefined}>
                <td><Link href={`/bull-run-stocks/${encodeURIComponent(p.symbol)}`}>{p.symbol}</Link></td><td>{crore(p.mcap)}</td>
                <td>{fmt(p.overall, 0)}</td><td>{fmt(p.fund, 0)}</td><td>{fmt(p.bull, 0)}</td><td>{fmt(p.pe, 1)}</td><td>{fmt(p.roce, 1)}</td>
                <td>{fmt(p.de, 2)}</td><td className={signClass(p.profit_growth)}>{pct(p.profit_growth)}</td><td className={signClass(p.r1y)}>{pct(p.r1y)}</td>
                <td>{STAGE_SHORT[p.stage] ?? "—"}</td>
              </tr>
            ))}</tbody></table></div>
        </div>
        <div className="card">
          <h3>Sector: {r.sector ?? "—"}</h3>
          {d.sector ? (
            <table className="kv"><tbody>
              <tr><td>Stocks in the sector</td><td>{d.sector.n}</td></tr>
              <tr><td>Median return 1M / 3M / 6M</td><td>{pct(d.sector.r1m)} / {pct(d.sector.r3m)} / {pct(d.sector.r6m)}</td></tr>
              <tr><td>3-month strength among sectors (percentile)</td><td>{fmt(d.sector.r3m_pct, 0)}</td></tr>
              <tr><td>Stocks above their 50-day</td><td>{d.sector.breadth50 == null ? "—" : `${fmt(d.sector.breadth50, 0)}%`}</td></tr>
              <tr><td>1-month rank change (rotation)</td><td>{d.sector.rank_gain == null ? "—" : `${d.sector.rank_gain > 0 ? "+" : ""}${d.sector.rank_gain} places`}</td></tr>
              <tr><td>This stock&apos;s rank in the sector (combined score)</td><td>{r.sector_rank ? `${r.sector_rank} of ${r.sector_n}` : "—"}</td></tr>
            </tbody></table>
          ) : <p className="note">No sector statistics.</p>}
        </div>
      </section>

      <section id="forecast" className="card">
        <h3>Return ranges<span className="sub">estimates, not historical returns and not price targets</span></h3>
        <div className="brs-scroll"><table className="brs-mini">
          <thead><tr><th>Horizon</th><th>Bearish (10th pct)</th><th>Base (median)</th><th>Bullish (90th pct)</th><th>Price range</th>
            <th>Downside (5th pct)</th><th>Reward / risk</th><th>Confidence</th><th>How it was made</th></tr></thead>
          <tbody>{fc.map((x: Any) => x.status !== "ok" ? (
            <tr key={x.h}><td>{x.label}</td><td colSpan={8} className="faint" style={{ textAlign: "left" }}>Insufficient data: {x.reason}</td></tr>
          ) : (
            <tr key={x.h}><td>{x.label}</td><td className="down">{pct(x.bear)}</td><td className={signClass(x.base)}>{pct(x.base)}</td>
              <td className="up">{pct(x.bull)}</td><td>{inr(x.bear_px, 0)} – {inr(x.bull_px, 0)}</td><td>{pct(x.down)}</td>
              <td>{x.rr == null ? "—" : `${x.rr}`}</td><td>{x.conf}</td>
              <td style={{ textAlign: "left", whiteSpace: "normal", minWidth: 280 }} className="faint">{x.method}. {x.accuracy ? `Accuracy: ${x.accuracy}. ` : ""}{x.assumptions}</td></tr>
          ))}</tbody></table></div>
        <p className="note">Up to 3 months: the Fundamental Rating module&apos;s volatility model for this stock. 6 months to 3 years: the spread of
          outcomes for NSE stocks in the same bull-run stage and volatility third, 2016-2026 (backtest tab). Neither knows this
          company&apos;s next results; both describe ranges, not probabilities of a specific price.</p>
      </section>

      <section id="risks" className="grid2">
        <div className="card">
          <h3>Risks and red flags<span className="sub">overall <b className={`risk-${String(r.risk_label).replace(" ", "")}`}>{r.risk_label}</b>, score {fmt(r.risk_score, 0)}/100</span></h3>
          {flags.length ? flags.map((x: Any) => (
            <div key={x.k + x.label} className="flag"><span className={`lv lvl-${x.level}`}>{x.level_label}</span><b>{x.label}</b> — {x.why}</div>
          )) : <p className="note">No red flag raised by the rules.</p>}
          <p className="note">Low 3, moderate 10, high 25, very high 45 points each, capped at 100. Any very-high flag blocks qualification.</p>
        </div>
        <div className="card">
          <h3>Data reliability</h3>
          <p className="note">{r.data_ok ? "Financial data current and complete enough to rate." : `Not reliable enough to qualify: ${r.data_note ?? "see the gates"}.`}</p>
          {r.data_note && <p className="note">{r.data_note}</p>}
          <h3>What changed for this stock</h3>
          {(d.events ?? []).length ? <ul className="facts">{d.events.map((e: Any, i: number) => <li key={i}>{day(e.day)}: {e.label}{e.detail ? ` (${e.detail})` : ""}</li>)}</ul>
            : <p className="note">Nothing recorded yet.</p>}
          <h3>Paper trades<span className="sub">₹10 lakh each; stop −10%, half at +10%, the rest at +20%</span></h3>
          {(d.paper ?? []).length ? <ul className="facts">{d.paper.map((p: Any) => (
            <li key={p._id}>{p.status === "PENDING" ? `qualified ${day(p.signal_day)}: buys at the next open`
              : p.status === "CANCELLED" ? `not bought: ${p.cancel_reason}`
              : `bought ${day(p.entry_day)} at ${inr(p.entry_px)} × ${fmt(p.qty, 0)}; ${(p.exits ?? []).map((e: Any) => `${e.reason} ${fmt(e.qty, 0)} @ ${inr(e.px)}`).join(", ") || "nothing sold yet"}; ${p.status === "OPEN" ? "open" : `closed ${day(p.close_day)}`}, P&L ${pct(p.ret_pct, 2)}`}</li>
          ))}</ul> : <p className="note">No paper trade in this stock.</p>}
          <h3>Qualification history</h3>
          {(d.episodes ?? []).length ? <ul className="facts">{d.episodes.map((e: Any, i: number) => (
            <li key={i}>{day(e.start)} at {inr(e.start_px)} → {e.end ? `${day(e.end)} at ${inr(e.end_px)} (${pct(e.ret)}; ${e.end_reason || "—"})` : `open (${pct(e.ret)})`}</li>
          ))}</ul> : <p className="note">Never qualified since tracking began.</p>}
        </div>
      </section>

      <section id="news" className="grid2">
        <div className="card">
          <h3>Corporate announcements, last 90 days<span className="sub">NSE filings</span></h3>
          {ann.length ? <div className="brs-scroll"><ul className="facts">{ann.map((a: Any, i: number) => (
            <li key={i}><span className="faint">{day(a.t)}</span> <b>{a.desc}</b>{a.text ? ` — ${a.text.slice(0, 220)}` : ""}{" "}
              {a.file && <a href={a.file} target="_blank" rel="noopener noreferrer">filing</a>}</li>
          ))}</ul></div> : <p className="note">None stored for the last 90 days.</p>}
        </div>
        <div>
          <div className="card">
            <h3>Growth catalysts on file<span className="sub">announcements about orders, capacity, launches, approvals, acquisitions</span></h3>
            {catalysts.length ? <ul className="facts">{catalysts.slice(0, 12).map((a: Any, i: number) => (
              <li key={i}><span className="faint">{day(a.t)}</span> {a.desc}{a.text ? ` — ${a.text.slice(0, 160)}` : ""} {a.file && <a href={a.file} target="_blank" rel="noopener noreferrer">filing</a>}</li>
            ))}</ul> : <p className="note">No such announcement in the last 90 days.</p>}
          </div>
          <div className="card">
            <h3>Management commentary on file<span className="sub">investor presentations and call transcripts filed with NSE</span></h3>
            {mgmt.length ? <ul className="facts">{mgmt.slice(0, 10).map((a: Any, i: number) => (
              <li key={i}><span className="faint">{day(a.t)}</span> {a.desc} {a.file && <a href={a.file} target="_blank" rel="noopener noreferrer">open</a>}</li>
            ))}</ul> : <p className="note">None filed in the last 90 days. The module does not read or summarise these documents; open them from here.</p>}
          </div>
        </div>
      </section>

      <section id="company" className="card">
        <h3>Company overview</h3>
        <p className="note">{d.about || "screener.in published no description."}</p>
        <div className="grid2">
          <div><b style={{ fontSize: 13 }}>screener.in&apos;s machine-generated pros</b><ul className="facts">{(d.pros ?? []).map((x: string) => <li key={x}>{x}</li>)}{!d.pros?.length && <li className="faint">none</li>}</ul></div>
          <div><b style={{ fontSize: 13 }}>…and cons</b><ul className="facts">{(d.cons ?? []).map((x: string) => <li key={x}>{x}</li>)}{!d.cons?.length && <li className="faint">none</li>}</ul></div>
        </div>
        <p className="note">Moat, market leadership, pricing power and management quality are not observable in filings directly. The business-quality
          score uses measurable stand-ins and names them: years of ROCE above 15%, margin steadiness, the growth record, revenue rank in the
          industry and growth against the industry median.</p>
      </section>

      <section id="data" className="card">
        <h3>Data and sources</h3>
        <table className="kv"><tbody>
          <tr><td>Prices</td><td>NSE bhavcopy, adjusted for splits, bonuses and consolidations (NSE corporate actions); scan as of {day(r.v_at)}{r.ltp_at ? `; live price ${ago(r.ltp_at)} (Angel One)` : ""}</td></tr>
          <tr><td>Financial statements and shareholding</td><td>screener.in ({d.source?.basis ?? "—"}), read {ago(d.source?.fetched_at)}{d.source?.url ? <> · <a href={d.source.url} target="_blank" rel="noopener noreferrer">source page</a></> : null}{d.source?.basis_note ? ` · ${d.source.basis_note}` : ""}</td></tr>
          <tr><td>Announcements, bulk and block deals</td><td>NSE corporate announcements and deal files</td></tr>
          <tr><td>Surveillance</td><td>NSE ASM / GSM lists</td></tr>
        </tbody></table>
        <h3 style={{ marginTop: 12 }}>Not available from the current sources</h3>
        <ul className="facts">{(d.not_available ?? []).map((x: string) => <li key={x}>{x}</li>)}</ul>
      </section>
    </div>
  );
}

function pctPlainSafe(v: unknown) {
  return typeof v === "number" && Number.isFinite(v) ? `${v.toFixed(2)}%` : "—";
}
