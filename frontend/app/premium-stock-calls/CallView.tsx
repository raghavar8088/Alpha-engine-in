"use client";

// One call: where it stands, its levels and price bar, the chart, why it was made, and what has happened since.

import { useEffect, useState } from "react";
import GlassPanel from "../../components/GlassPanel";
import { HORIZONS, STAKE, action, bookedOf, cls, day, heldDays, loadSeries, num, partWord, pc, priceOf, resultOf, rs, running, sp, srs, weekday, type Call, type Live, type Quotes, type Series } from "../../lib/stockCalls";
import { ActionChip, BackChip, CandleChart, HorizonChip, Icon, Mark, Move, Track } from "./parts";

/** What happened, oldest first, in sentences. */
function story(c: Call): { day: string; title: string; text: string; tone: "up" | "down" | "" }[] {
  const out: { day: string; title: string; text: string; tone: "up" | "down" | "" }[] = [];
  const H = HORIZONS[c.h];
  let paid = 0, hit = 0;                                                    // the price paid, in shares of that day
  out.push({ day: c.made, title: "Call made", text: `Closing price ${rs(c.c)}. Buy between ${rs(c.lo)} and ${rs(c.hi)}, stop loss ${rs(c.sl0)}, target${c.t.length > 1 ? "s" : ""} ${c.t.map(rs).join(", ")}.`, tone: "" });
  for (const [d, what, price, part] of c.ev) {
    const gain = paid ? price / paid - 1 : 0, how = part >= 0.999 ? "All shares" : hit ? "The rest" : `${partWord(part).charAt(0).toUpperCase()}${partWord(part).slice(1)}`;
    if (what === "buy") { paid = price; out.push({ day: d, title: `Bought at ${rs(price)}`, text: `On paper, with ${rs(STAKE)}.`, tone: "" }); }
    else if (what === "split") { paid *= price; out.push({ day: d, title: "Levels changed with the share", text: `Split, bonus issue, rights issue or demerger: every level times ${num(price, 3)}. Nothing was won or lost by it.`, tone: "" }); }
    else if (what === "cash") out.push(price > 0.08 * paid ? { day: d, title: `${rs(price)} a share added`, text: "The value of what was split off from the company (rights or demerger).", tone: "" } : { day: d, title: `Dividend of ${rs(price)} a share`, text: "Added to the result.", tone: "up" });
    else if (/^T\d$/.test(what)) {
      hit = Number(what.slice(1));
      const last = hit === c.t.length;
      out.push({ day: d, title: `Target ${hit} reached`, text: `${last ? "The rest was" : `${partWord(part).charAt(0).toUpperCase()}${partWord(part).slice(1)} of the shares ${part > 0.3 ? "were" : "was"}`} sold at ${rs(price)} (${sp(gain)}).${last ? " The call is finished." : ` The stop loss moved up to ${hit === 1 ? "the buying price" : `target ${hit - 1}`}.`}`, tone: "up" });
    } else if (what === "stop") out.push({ day: d, title: hit ? "Raised stop loss reached" : "Stop loss reached", text: `${how} sold at ${rs(price)} (${sp(gain)}).`, tone: gain > 0 ? "up" : "down" });
    else if (what === "time") out.push({ day: d, title: "The longest time was over", text: `${how} sold at the closing price ${rs(price)} (${sp(gain)}), after ${H.days} trading days.`, tone: gain > 0 ? "up" : "down" });
    else out.push({ day: d, title: "No longer traded", text: `No trading for more than 30 days. Counted as sold at the last price ${rs(price)} (${sp(gain)}).`, tone: gain > 0 ? "up" : "down" });
  }
  if (c.st === "void" && c.end) out.push({ day: c.end[0], title: "Not bought", text: c.end[2] === "opened below the stop loss" ? `It opened at ${rs(c.end[1])}, below the stop loss.` : "The price did not come into the buy range within 3 trading days. The call counts nowhere.", tone: "" });
  return out;
}

function reasons(c: Call): string[] {
  const w = c.why, H = HORIZONS[c.h];
  return [
    `Place ${w.place} among the strongest shares of NSE: ${sp(w.score, 0)} in the eight months that ended a month before the call.`,
    c.h === "swing" ? "It closed at its highest price of the last 20 trading days, and the day before it had not." : c.h === "short"
      ? `It had come back to its 20-day average (${sp(w.from20)} from it), the average was rising, and the share closed up that day.`
      : "It is one of the 50 strongest shares and closed above its 50-day average.",
    `The price was ${pc(w.above)} above its 200-day average.`,
    `It usually moves ${pc(w.atr, 1)} a day, so the stop loss of ${H.stop}% is ${num(H.stop / 100 / w.atr, 1)} usual days away.`,
    `Shares worth ₹${num(w.traded)} crore change hands on an average day.`,
  ];
}

function Prices({ s }: { s: Series }) {
  const from = Math.max(0, s.c.length - 60);
  return (
    <details className="psc-more">
      <summary>These prices as a table</summary>
      <div className="psc-scroll psc-tall">
        <table className="psc-t">
          <thead><tr><th>Day</th><th className="r">Open</th><th className="r">High</th><th className="r">Low</th><th className="r">Close</th><th className="r">Day</th></tr></thead>
          <tbody>{s.c.slice(from).map((_, k) => from + k).reverse().map((i) => (
            <tr key={i}><td>{s.days[i] ? weekday(s.days[i]) : "—"}</td><td className="r">{rs(s.o[i])}</td><td className="r">{rs(s.h[i])}</td><td className="r">{rs(s.l[i])}</td><td className="r">{rs(s.c[i])}</td>
              <td className={`r ${i ? cls(s.c[i] / s.c[i - 1] - 1) : ""}`}>{i ? sp(s.c[i] / s.c[i - 1] - 1, 2) : "—"}</td></tr>))}</tbody>
        </table>
      </div>
    </details>
  );
}

export default function CallView({ c, live, quotes, others, onBack, link }: {
  c: Call; live: Live | null; quotes: Quotes; others: Call[]; onBack: () => void; link: (id: string) => { href: string; onClick: (e: React.MouseEvent) => void };
}) {
  const [s, setS] = useState<Series | null | undefined>(undefined);
  const [failed, setFailed] = useState("");
  useEffect(() => {
    let on = true;
    loadSeries(c.id, live).then((x) => { if (on) { setS(x); setFailed(""); } }).catch((e) => { if (on) { setS(null); setFailed(e instanceof Error ? e.message : String(e)); } });
    return () => { on = false; };
  }, [c.id, live]);
  const p = priceOf(c, quotes), r = resultOf(c, p?.price), H = HORIZONS[c.h], a = action(c), next = c.t[c.hit ?? 0], now = p?.price ?? null, left = c.left ?? 1;
  const steps = story(c), booked = bookedOf(c), raised = c.sl > c.sl0 + 1e-6;
  const touch = running(c) && p?.now && c.buy ? (now! >= next ? `The price is above target ${(c.hit ?? 0) + 1}. The server books it this evening.` : now! <= c.sl ? "The price is at the stop loss. The server books it this evening." : "") : "";
  return (
    <div className="psc-call">
      <div className="psc-callbar">
        <button type="button" className="psc-btn" onClick={onBack}><Icon><path d="M15 5l-7 7 7 7" /></Icon>All calls</button>
        <span className="psc-dim">Call {c.id}</span>
      </div>

      <section className="psc-top">
        <div className="psc-who">
          <Mark sym={c.sym} />
          <div>
            <h2>{c.sym}</h2>
            <p>{c.name}{c.sec ? ` · ${c.sec}` : ""} · NSE</p>
            <div className="psc-chips"><ActionChip c={c} big /><HorizonChip h={c.h} /><BackChip c={c} /></div>
          </div>
        </div>
        <div className="psc-nums">
          {p && <div><small>{p.now ? "Price now" : `Closing price, ${day(p.day)}`}</small><b>{rs(p.price)}</b><span><Move pct={p.pct} /> {p.now ? "today" : "that day"}</span></div>}
          {r != null && <div><small>{c.st === "done" ? "Result" : "Result so far"}</small><b className={cls(r)}>{sp(r)}</b><span className={cls(r)}>{srs(r * STAKE)} on {rs(STAKE)}</span></div>}
          {r == null && c.st === "wait" && <div><small>Target 1</small><b className="psc-up">{sp(c.t[0] / c.hi - 1)}</b><span>{rs(c.t[0])}</span></div>}
          {running(c) && c.buy && next && now && <div><small>Way to target {(c.hit ?? 0) + 1}</small><b>{sp(next / now - 1)}</b><span>{rs(next)}</span></div>}
        </div>
      </section>
      {touch && <p className="psc-note">{touch}</p>}

      <GlassPanel title={c.st === "done" ? "How far it went" : "Where the price stands"}>
        <div className="psc-pad"><Track c={c} price={c.st === "done" ? c.end?.[1] ?? null : now} big /></div>
        <dl className="psc-facts">
          <div><dt>Buy range</dt><dd>{rs(c.lo)} to {rs(c.hi)}</dd></div>
          <div><dt>{raised ? "Stop loss, moved up" : "Stop loss"}</dt><dd>{rs(c.sl)}{raised && <small>first {rs(c.sl0)} (−{H.stop}%)</small>}{!raised && <small>−{H.stop}%</small>}</dd></div>
          {c.t.map((t, i) => <div key={i}><dt>Target {i + 1}{(c.hit ?? 0) > i ? " ✓" : ""}</dt><dd>{rs(t)}<small>+{H.goals[i]}%, {i === c.t.length - 1 ? "the rest is" : `${partWord(H.parts[i])} is`} sold</small></dd></div>)}
          <div><dt>Made on</dt><dd>{day(c.made)}<small>after the close</small></dd></div>
          {c.buy && <div><dt>Bought</dt><dd>{rs(c.buy[1])}<small>{weekday(c.buy[0])}</small></dd></div>}
          {c.st === "wait" && <div><dt>Can be bought until</dt><dd>{c.until ? day(c.until) : "—"}<small>at {rs(c.hi)} or below</small></dd></div>}
          {running(c) && c.buy && c.until && <div><dt>Longest time</dt><dd>{day(c.until)}<small>then the rest is sold</small></dd></div>}
          {c.end && <div><dt>Ended</dt><dd>{day(c.end[0])}<small>{c.buy ? `held ${heldDays(c)} days, ${a.text.charAt(0).toLowerCase()}${a.text.slice(1)}` : a.text}</small></dd></div>}
          {booked != null && running(c) && <div><dt>Part profit booked</dt><dd className={cls(booked)}>{sp(booked)}<small>on the part that is sold</small></dd></div>}
        </dl>
        {c.buy && running(c) && (
          <div className="psc-pad psc-held">
            <div><span>Shares still held</span><b>{pc(left)}</b></div>
            <div className="psc-meter" role="img" aria-label={`${pc(left)} of the shares are still held`}><span style={{ width: `${100 * left}%` }} /></div>
          </div>
        )}
      </GlassPanel>

      <GlassPanel title="Chart" note={s?.closesOnly ? "closing prices" : "one candle a day, NSE"}>
        <div className="psc-pad">
          {s === undefined ? <div className="psc-wait" aria-busy="true">Loading the prices…</div> : s ? <CandleChart c={c} s={s} price={running(c) ? now : null} /> : <p className="psc-dim">{failed || "No chart for this call."}</p>}
        </div>
        {s && !s.closesOnly && <Prices s={s} />}
      </GlassPanel>

      <div className="psc-two">
        <GlassPanel title="Why this share">
          <ul className="psc-why">{reasons(c).map((x) => <li key={x}>{x}</li>)}</ul>
          <p className="psc-foot">These facts chose the share, nothing else: no news and no opinion. They do not say that the price will rise.</p>
        </GlassPanel>
        <GlassPanel title="What has happened">
          <ol className="psc-story">
            {steps.map((x, i) => <li key={i} className={x.tone}><time dateTime={x.day}>{weekday(x.day)}</time><b>{x.title}</b><p>{x.text}</p></li>)}
            {running(c) && <li className="open"><time>Now</time><b>{a.text}</b><p>{c.st === "wait" ? `Bought on paper as soon as the price is at ${rs(c.hi)} or below.` : `${pc(left)} of the shares ${left > 0.3 ? "are" : "is"} held. The next step is ${rs(next)} (target ${(c.hit ?? 0) + 1}) or ${rs(c.sl)} (stop loss).`}</p></li>}
          </ol>
        </GlassPanel>
      </div>

      {others.length > 0 && (
        <GlassPanel title={`Other calls in ${c.sym}`} note={`${others.length}`}>
          <div className="psc-scroll">
            <table className="psc-t">
              <thead><tr><th>Made on</th><th>Kind</th><th>State</th><th className="r">Buy range</th><th className="r">Result</th><th className="r">Rupees</th><th /></tr></thead>
              <tbody>{others.map((o) => { const v = resultOf(o, priceOf(o, quotes)?.price); return (
                <tr key={o.id}><td className="n" data-sort={o.made}>{day(o.made)}</td><td className="n">{HORIZONS[o.h].name}</td><td className="n"><ActionChip c={o} /></td><td className="r">{rs(o.lo)} to {rs(o.hi)}</td><td className={`r ${cls(v)}`}>{sp(v)}</td><td className={`r ${cls(v)}`}>{v == null ? "—" : srs(v * STAKE)}</td>
                  <td className="r"><a className="psc-link" {...link(o.id)}>Open</a></td></tr>); })}</tbody>
            </table>
          </div>
        </GlassPanel>
      )}
      <p className="psc-foot psc-end">Paper money. No order is sent anywhere, and nothing here is investment advice.</p>
    </div>
  );
}
