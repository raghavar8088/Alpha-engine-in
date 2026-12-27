"use client";

// All calls together: against the NIFTY 500, by month, by kind, and how they ended.

import { useMemo } from "react";
import GlassPanel from "../../components/GlassPanel";
import { HORIZONS, H_KEYS, STAKE, bought, cls, day, heldDays, history, month, num, ofKind, pc, priceOf, resultOf, rs, sp, srs, stats, type Call, type Fixed, type Kind, type Live, type Quotes } from "../../lib/stockCalls";
import { ResultLine } from "./parts";

export default function Results({ calls, fixed, live, quotes, kind }: { calls: Call[]; fixed: Fixed; live: Live | null; quotes: Quotes; kind: Kind }) {
  const rows = useMemo(() => history(fixed, live, kind), [fixed, live, kind]);
  const mine = useMemo(() => calls.filter((c) => ofKind(c, kind)), [calls, kind]);
  const months = useMemo(() => {
    const out: { m: string; rs: number; ix: number; made: number; buys: number; ended: number }[] = [];
    for (let i = 1, a = rows[0]; i < rows.length; i++) {
      if (i < rows.length - 1 && rows[i].day.slice(0, 7) === rows[i + 1].day.slice(0, 7)) continue;
      const m = rows[i].day.slice(0, 7), inM = (d?: string) => d?.slice(0, 7) === m;
      out.push({ m, rs: rows[i].rs - a.rs, ix: rows[i].ix / a.ix - 1, made: mine.filter((c) => inM(c.made)).length, buys: mine.filter((c) => inM(c.buy?.[0])).length, ended: mine.filter((c) => c.st === "done" && inM(c.end?.[0])).length });
      a = rows[i];
    }
    return out;
  }, [rows, mine]);
  if (rows.length < 2 || !mine.some(bought)) {
    return <GlassPanel title="Results"><p className="psc-empty">{kind === "live" ? mine.length ? `${num(mine.length)} live ${mine.length === 1 ? "call is" : "calls are"} made, none is bought yet. The results appear here after the first purchase.` : "The first live calls are made on Monday, 28 Dec 2026, after the close. Their results appear here after the first purchase." : "No call has been bought yet."}</p></GlassPanel>;
  }
  const last = rows[rows.length - 1], first = rows[0], pot = fixed.pot, ixAll = last.ix / first.ix - 1;
  const kinds = [...H_KEYS.map((h) => ({ h: h as string, name: HORIZONS[h].name, s: stats(mine.filter((c) => c.h === h), quotes) })), { h: "all", name: "All calls", s: stats(mine, quotes) }];
  const ends = [
    { name: "Last target reached", x: mine.filter((c) => c.st === "done" && c.end?.[2].startsWith("T")) },
    { name: "A target reached, the rest at the raised stop loss", x: mine.filter((c) => c.st === "done" && c.end?.[2] === "stop" && (c.hit ?? 0) > 0) },
    { name: "Stop loss before any target", x: mine.filter((c) => c.st === "done" && c.end?.[2] === "stop" && !(c.hit ?? 0)) },
    { name: "Longest time was over", x: mine.filter((c) => c.st === "done" && c.end?.[2] === "time") },
    { name: "No longer traded", x: mine.filter((c) => c.st === "done" && c.end?.[2] === "no trading") },
    { name: "Still open", x: mine.filter((c) => c.st === "open" || c.st === "part") },
  ].filter((e) => e.x.length).map((e) => ({ ...e, sum: e.x.reduce((a, c) => a + (resultOf(c, priceOf(c, quotes)?.price) ?? 0), 0), held: e.x.reduce((a, c) => a + heldDays(c), 0) / e.x.length }));
  const total = ends.reduce((a, e) => a + e.x.length, 0);
  return (
    <>
      <GlassPanel title={`${day(first.day)} to ${day(last.day)}`} note={`in % of ${rs(pot)}`}>
        <div className="psc-pad"><ResultLine rows={rows} pot={pot} /></div>
        <p className="psc-foot">{rs(STAKE)} in every call and at most {num(pot / STAKE)} calls at the same time, so the pot is {rs(pot)}. Money that waits for a call earns nothing here. Costs of 0.25% for buying and 0.25% for selling are taken off, dividends are added, open calls count at the closing price.</p>
      </GlassPanel>

      <GlassPanel title="Long term, Short term, Swing" note="after costs, open calls included">
        <div className="psc-scroll">
          <table className="psc-t">
            <thead><tr><th>Kind</th><th className="r">Bought</th><th className="r">In profit</th><th className="r">Average a call</th><th className="r">Together</th><th className="r">Best</th><th className="r">Worst</th><th className="r">Held</th></tr></thead>
            <tbody>{kinds.map(({ h, name, s }) => <tr key={h} className={h === "all" ? "sum" : ""}><td><b>{name}</b></td><td className="r">{num(s.bought)}</td><td className="r">{s.bought ? `${pc(s.won / s.bought)} (${s.won})` : "—"}</td><td className={`r ${cls(s.avg)}`}>{s.bought ? sp(s.avg, 2) : "—"}</td><td className={`r ${cls(s.sum)}`}>{srs(s.sum * STAKE)}</td><td className="r psc-up">{s.bought ? sp(s.best) : "—"}</td><td className="r psc-down">{s.bought ? sp(s.worst) : "—"}</td><td className="r">{s.held ? `${num(s.held)} days` : "—"}</td></tr>)}</tbody>
          </table>
        </div>
      </GlassPanel>

      <GlassPanel title="Month by month" note="open calls at the price of the month's last day">
        <div className="psc-scroll">
          <table className="psc-t psc-m">
            <thead><tr><th>Month</th><th className="r">Profit or loss</th><th className="r">% of {rs(pot)}</th><th className="r">NIFTY 500</th><th className="r">Calls made</th><th className="r">Bought</th><th className="r">Ended</th></tr></thead>
            <tbody>{months.map((m) => <tr key={m.m}><td data-sort={m.m}><b>{month(m.m)}</b></td><td className={`r ${cls(Math.round(m.rs))}`}>{srs(m.rs)}</td><td className={`r ${cls(m.rs)}`}>{sp(m.rs / pot, 2)}</td><td className={`r ${cls(m.ix)}`}>{sp(m.ix, 2)}</td><td className="r">{num(m.made)}</td><td className="r">{num(m.buys)}</td><td className="r">{num(m.ended)}</td></tr>)}</tbody>
            <tfoot><tr><td><b>Together</b></td><td className={`r ${cls(last.rs)}`}>{srs(last.rs)}</td><td className={`r ${cls(last.rs)}`}>{sp(last.rs / pot, 2)}</td><td className={`r ${cls(ixAll)}`}>{sp(ixAll, 2)}</td><td className="r">{num(mine.length)}</td><td className="r">{num(mine.filter(bought).length)}</td><td className="r">{num(mine.filter((c) => c.st === "done").length)}</td></tr></tfoot>
          </table>
        </div>
      </GlassPanel>

      <GlassPanel title="How the calls ended">
        <div className="psc-scroll">
          <table className="psc-t">
            <thead><tr><th>End</th><th className="r">Calls</th><th className="r">Average a call</th><th className="r">Together</th><th className="r">Held</th></tr></thead>
            <tbody>{ends.map((e) => <tr key={e.name}><td><b>{e.name}</b></td><td className="r">{num(e.x.length)} ({pc(e.x.length / total)})</td><td className={`r ${cls(e.sum)}`}>{sp(e.sum / e.x.length, 1)}</td><td className={`r ${cls(e.sum)}`}>{srs(e.sum * STAKE)}</td><td className="r">{num(e.held)} days</td></tr>)}</tbody>
          </table>
        </div>
      </GlassPanel>
    </>
  );
}
