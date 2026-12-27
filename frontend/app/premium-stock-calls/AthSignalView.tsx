"use client";

// One swing signal: entry, stop loss and targets, the chart, what it can bring for one's own money, what to check, why it was made and what has happened since.

import { useEffect, useMemo, useState } from "react";
import GlassPanel from "../../components/GlassPanel";
import { GOOD, MOST_DAYS, PLANS, entry, nextResults, strong, ways, when, type Ath, type Share, type Signal } from "../../lib/athStocks";
import { STAKE, bookedOf, cls, day, daysBetween, heldDays, num, partWord, pc, priceOf, resultOf, rs, running, sp, srs, weekday, type Quotes } from "../../lib/stockCalls";
import { CandleChart, Icon, Mark, Move, Track } from "./parts";
import { Back, PlanChip, Ratings, SignalChip } from "./athParts";
import { Business, RatingParts, TradingView, useFacts } from "./AthShare";
import { Notes } from "./AthStocks";
import { notBought } from "./AthSignals";
import type { Link } from "./AllTimeHigh";

const cap = (t: string) => t.charAt(0).toUpperCase() + t.slice(1);
/** What happened, oldest first, in sentences. */
function story(s: Signal): { day: string; title: string; text: string; tone: "up" | "down" | "" }[] {
  const out: ReturnType<typeof story> = [{ day: s.made, title: "Signal made", text: `Closing price ${rs(s.c)}. Entry ${rs(s.lo)} to ${rs(s.hi)}, stop loss ${rs(s.sl0)}, targets ${s.t.map(rs).join(", ")}.`, tone: "" }];
  let paid = 0, hit = 0;                                                    // the price paid, in shares of that day
  for (const [d, what, price, part] of s.ev) {
    const gain = paid ? price / paid - 1 : 0, tone = gain > 0 ? "up" as const : "down" as const, how = part >= 0.999 ? "All shares" : hit ? "The rest" : cap(partWord(part));
    if (what === "buy") { paid = price; out.push({ day: d, title: `Bought at ${rs(price)}`, text: `On paper, with ${rs(STAKE)}.`, tone: "" }); }
    else if (what === "split") { paid *= price; out.push({ day: d, title: "Levels changed with the share", text: `Split, bonus issue, rights issue or demerger: every level times ${num(price, 3)}. Nothing was won or lost by it.`, tone: "" }); }
    else if (what === "cash") out.push({ day: d, title: price > 0.08 * paid ? `${rs(price)} a share added` : `Dividend of ${rs(price)} a share`, text: price > 0.08 * paid ? "The value of what was split off from the company (rights or demerger)." : "Added to the result.", tone: "up" });
    else if (/^T\d$/.test(what)) {
      hit = Number(what.slice(1));
      const last = hit === s.t.length;
      out.push({ day: d, title: `Target ${hit} reached`, text: `${last ? "The rest was" : "A third of the shares was"} sold at ${rs(price)} (${sp(gain)}).${last ? " The signal is finished." : ` The stop loss moved up to ${hit === 1 ? "the buying price" : "target 1"}.`}`, tone: "up" });
    } else if (what === "stop") out.push({ day: d, title: hit ? "Raised stop loss reached" : "Stop loss reached", text: `${how} sold at ${rs(price)} (${sp(gain)}).`, tone });
    else if (what === "time") out.push({ day: d, title: "The longest time was over", text: `${how} sold at the closing price ${rs(price)} (${sp(gain)}), after ${MOST_DAYS} trading days.`, tone });
    else out.push({ day: d, title: "No longer traded", text: `No trading for more than 30 days. Counted as sold at the last price ${rs(price)} (${sp(gain)}).`, tone });
  }
  if (s.st === "void" && s.end) out.push({ day: s.end[0], title: "Not bought", text: `${notBought(s)}. The signal counts nowhere.`, tone: "" });
  return out;
}

function reasons(s: Signal): string[] {
  const w = s.why, stop = 1 - s.sl0 / entry(s);
  const first = {
    year: `It closed above ${rs(w.rec)}, the record of ${when(w.recday)}. That record had stood for a year or longer.`,
    new: `It closed above ${rs(w.rec)}, the record of ${when(w.recday)}. That record had stood for 20 trading days or longer.`,
    lead: `It made a new all-time high of ${rs(w.top)} that day, and closed at its highest closing price ever.`,
    back: `Its all-time high of ${rs(w.top)} was ${num(w.age)} trading days old (${when(w.topday)}). The price had come back 4% to 15%, and that day it closed above the high of the day before.`,
    above: `It closed ${pc(1 - s.c / w.top, 1)} under its all-time high of ${rs(w.top)} from ${when(w.topday)}. It is bought only if the price goes above that high.`,
  }[s.k];
  return [
    first, `Place ${num(w.place)} of ${num(w.of)} shares by strength: ${sp(w.score, 0)} in the eight months that ended a month before.`, `${sp(w.m1, 0)} in the last month, and ${pc(s.c / w.m200 - 1)} above its 200-day average.`,
    `It usually moves ${pc(w.atr, 1)} a day, so the stop loss of ${pc(stop, 1)} is ${num(stop / w.atr, 1)} usual days away.`, `Shares worth ₹${num(w.traded)} crore change hands on an average day${w.vol == null ? "" : `; that day it was ${num(w.vol, 1)} times as much as usual`}.`,
  ];
}

/** Things to look at before buying by hand. The rules do not use them. */
function checks(s: Signal, share: Share | undefined, a: Ath): { ok: boolean | null; text: string; more: string }[] {
  const out: ReturnType<typeof checks> = [], fund = share?.fund ?? s.rate?.[1] ?? null, mom = share?.mom ?? s.rate?.[2] ?? null, wide = a.list.wide, n = nextResults(share?.next ?? null);
  out.push(fund == null || mom == null ? { ok: null, text: "Not all ratings are there", more: `Fundamental ${fund == null ? "—" : num(fund, 1)}, momentum ${mom == null ? "—" : num(mom, 1)}` } : { ok: strong(fund, mom), text: strong(fund, mom) ? "Strong company" : "Not both ratings are high", more: `Fundamental ${num(fund, 1)}, momentum ${num(mom, 1)}; strong means both ${GOOD} or more` });
  if (s.why.vol != null) out.push({ ok: s.why.vol >= 1.5, text: s.why.vol >= 1.5 ? "Many buyers that day" : "No unusual trading that day", more: `${num(s.why.vol, 1)} times the usual trading; 1.5 times or more is usually a good sign` });
  if (share) {
    out.push({ ok: !share.flag, text: share.flag ? "On NSE's watch list" : "Not on NSE's watch lists", more: share.flag ? `${share.flag}: buying can need the full amount at once, and the daily price limit is often small` : "No ASM, GSM or ESM surveillance" });
    if (n) { const d = daysBetween(a.list.day, n.day); out.push({ ok: d < 0 || d > 14, text: d >= 0 && d <= 14 ? "Results are near" : "No results in the next two weeks", more: `${n.fixed ? "Board meeting" : "Next results at the latest"}: ${day(n.day)}. On such a day the price can jump past the stop loss` }); }
  }
  if (wide && wide[1]) out.push({ ok: wide[0] / wide[1] > 0.5, text: wide[0] / wide[1] > 0.5 ? "The market is with you" : "The market is weak", more: `${pc(wide[0] / wide[1])} of ${num(wide[1])} shares are above their 200-day average; more than half is usually a good sign` });
  return out;
}

const MONEY = "ath-money";
/** What the signal can bring and cost for one's own amount. */
function OwnMoney({ s }: { s: Signal }) {
  const [text, setText] = useState(String(STAKE));
  useEffect(() => { try { const v = localStorage.getItem(MONEY); if (v) setText(v); } catch { /* the usual amount */ } }, []);
  const money = Math.min(Math.max(Number(text.replace(/[^\d]/g, "")) || 0, 0), 1e9), at = s.buy?.[2] ?? s.hi, n = Math.floor(money / at), used = n * at, all = ways(s, at);
  const top = Math.max(...all.map((w) => Math.abs(w.v)));
  return (
    <GlassPanel title="What it can bring, and cost" note="after costs of 0.25% each way">
      <div className="psc-pad ath-money">
        <label>Your money in this share<span><b>₹</b><input inputMode="numeric" value={money ? num(money) : ""} onChange={(e) => { const v = e.target.value.replace(/[^\d]/g, "").slice(0, 9); setText(v); try { localStorage.setItem(MONEY, v); } catch { /* not kept */ } }} aria-describedby="ath-money-say" /></span></label>
        <p id="ath-money-say">{n > 0 ? <><b>{num(n)} {n === 1 ? "share" : "shares"}</b> at {rs(at)} = {rs(Math.round(used))}. A third is sold at each target{n < 3 ? "; with so few shares that is not possible" : ""}.</> : `One share costs ${rs(at)}.`}</p>
      </div>
      <ul className="ath-ways">
        {all.map((w) => <li key={w.name}><span>{w.name}</span><span className="bar" aria-hidden="true"><span className={w.v >= 0 ? "up" : "down"} style={{ width: `${(50 * Math.abs(w.v)) / top}%` }} /></span><b className={cls(w.v)}>{sp(w.v)}</b><b className={cls(w.v)}>{n > 0 ? srs(w.v * used) : "—"}</b></li>)}
      </ul>
      <p className="psc-foot">These are the ends that the rules allow, not a forecast. How often each one comes is not known yet: the signals are not tested. If a share opens far below the stop loss, the loss is larger.</p>
    </GlassPanel>
  );
}

export default function AthSignalView({ s, a, quotes, onBack, link }: { s: Signal; a: Ath; quotes: Quotes; onBack: () => void; link: Link }) {
  const c = a.calls[a.signals.indexOf(s)], series = useMemo(() => a.series(s.id), [a, s.id]), share = a.list.shares.find((x) => x.sym === s.sym), facts = useFacts(s.sym);
  const p = priceOf(c, quotes), r = resultOf(c, p?.price), now = p?.price ?? null, live = running(c), left = s.left ?? 1, hit = s.hit ?? 0, next = s.t[hit], at = entry(s), moved = s.sl > s.sl0 + 1e-6, booked = bookedOf(c), steps = story(s), list = live ? checks(s, share, a) : [];
  const touch = live && p?.now && now ? s.buy ? (now >= next ? `The price is above target ${hit + 1}. The server books it this evening.` : now <= s.sl ? "The price is at the stop loss. The server books it this evening." : "") : now >= s.lo && now <= s.hi ? "The price is in the buy range now." : s.k !== "above" && now < s.lo && now > s.sl ? "The price is below the buy range now: it can still be bought." : now > s.hi ? "The price is above the buy range now." : "" : "";
  return (
    <div className="psc-call">
      <div className="psc-callbar"><Back onBack={onBack}>Back to the signals</Back><span className="ath-bar-r"><span className="psc-dim">Signal {s.id}</span><TradingView sym={s.sym} /></span></div>
      <section className="psc-top">
        <div className="psc-who">
          <Mark sym={s.sym} />
          <div>
            <h2>{s.sym}</h2>
            <p>{s.name}{s.sec ? ` · ${s.sec}` : ""} · NSE</p>
            <div className="psc-chips"><SignalChip s={s} c={c} big /><PlanChip s={s} />{strong(s.rate?.[1], s.rate?.[2]) && <span className="psc-chip ath-firm">Strong company</span>}{share && <Notes s={share} />}</div>
          </div>
        </div>
        <div className="psc-nums">
          <div><small>{p?.now ? `Price, ${a.list.at.slice(11)}` : `Closing price, ${day(p?.day ?? s.made)}`}</small><b>{rs(now ?? s.c)}</b><span>{p && <Move pct={p.pct} />} {p?.now ? "today" : "that day"}</span></div>
          {r != null ? <div><small>{s.st === "done" ? "Result" : "Result so far"}</small><b className={cls(r)}>{sp(r)}</b><span className={cls(r)}>{srs(r * STAKE)} on {rs(STAKE)}</span></div> : <div><small>Target 1</small><b className="psc-up">{sp(s.t[0] / at - 1)}</b><span>{rs(s.t[0])}</span></div>}
          {live && s.buy && now && <div><small>Way to target {hit + 1}</small><b>{sp(next / now - 1)}</b><span>{rs(next)}</span></div>}
          {!s.buy && live && <div><small>Stop loss</small><b className="psc-down">{sp(s.sl / at - 1)}</b><span>{rs(s.sl)}</span></div>}
        </div>
      </section>
      {touch && <p className="psc-note">{touch}</p>}

      <GlassPanel title="Entry, stop loss, targets">
        <div className="psc-pad"><Track c={c} price={s.st === "done" ? s.end?.[1] ?? null : now} big /></div>
        <dl className="psc-facts">
          <div><dt>Entry</dt><dd>{rs(s.lo)} to {rs(s.hi)}<small>{s.k === "above" ? "only if the price goes above the old high" : "buy at this price or below"}</small></dd></div>
          <div><dt>{moved ? "Stop loss, moved up" : "Stop loss"}</dt><dd>{rs(s.sl)}<small>{moved ? `first ${rs(s.sl0)} (${sp(s.sl0 / at - 1)})` : sp(s.sl / at - 1)}</small></dd></div>
          {s.t.map((t, i) => <div key={i}><dt>Target {i + 1}{hit > i ? " ✓" : ""}</dt><dd>{rs(t)}<small>{sp(t / at - 1)}, {i === 2 ? "the rest" : "a third"} is sold</small></dd></div>)}
          {s.buy && <div><dt>Bought</dt><dd>{rs(s.buy[1])}<small>{weekday(s.buy[0])}</small></dd></div>}
          {s.st === "wait" && <div><dt>Can be bought until</dt><dd>{s.until ? day(s.until) : "—"}<small>then the signal ends</small></dd></div>}
          {live && s.buy && s.until && <div><dt>Longest time</dt><dd>{day(s.until)}<small>then the rest is sold</small></dd></div>}
          {s.end && <div><dt>Ended</dt><dd>{day(s.end[0])}<small>{s.buy ? `held ${num(heldDays(c))} days` : notBought(s)}</small></dd></div>}
          {booked != null && live && <div><dt>Part profit booked</dt><dd className={cls(booked)}>{sp(booked)}<small>on the part that is sold</small></dd></div>}
          {s.buy && live && <div><dt>Shares still held</dt><dd>{pc(left)}</dd></div>}
        </dl>
      </GlassPanel>

      <GlassPanel title="Chart" note="one candle a day, NSE"><div className="psc-pad">{series ? <CandleChart c={c} s={series} price={live ? now : null} word="Signal" /> : <p className="psc-dim">The chart of this old signal is no longer kept.</p>}</div></GlassPanel>

      <div className="psc-two">
        {live && <OwnMoney s={s} />}
        {live && (
          <GlassPanel title="Look at this before you buy" note="the rules do not use it">
            <ul className="ath-checks">{list.map((x) => <li key={x.text} className={x.ok == null ? "" : x.ok ? "ok" : "no"}><Icon>{x.ok == null ? <path d="M6 12h12" /> : x.ok ? <path d="M5 12.5l4.5 4.5L19 7.5" /> : <><path d="M12 7v6" /><path d="M12 17v.01" /></>}</Icon><span><b>{x.text}</b><small>{x.more}</small></span></li>)}</ul>
          </GlassPanel>
        )}
        <GlassPanel title="Why this signal"><p className="psc-foot ath-what"><b>{PLANS[s.k].name}.</b> {PLANS[s.k].what}</p><ul className="psc-why">{reasons(s).map((x) => <li key={x}>{x}</li>)}</ul></GlassPanel>
        <GlassPanel title="What has happened">
          <ol className="psc-story">
            {steps.map((x, i) => <li key={i} className={x.tone}><time dateTime={x.day}>{weekday(x.day)}</time><b>{x.title}</b><p>{x.text}</p></li>)}
            {live && <li className="open"><time>Now</time><b>{s.buy ? "Hold" : "Waiting for the entry"}</b><p>{s.buy ? `${pc(left)} of the shares are held. The next step is ${rs(next)} (target ${hit + 1}) or ${rs(s.sl)} (stop loss).` : s.k === "above" ? `Bought on paper if the price reaches ${rs(s.lo)}, up to ${rs(s.hi)}.` : `Bought on paper as soon as the price is at ${rs(s.hi)} or below.`}</p></li>}
          </ol>
        </GlassPanel>
      </div>

      <GlassPanel title="Ratings" note={share ? `0 to 10, as of ${day(a.list.rates)}` : "on the evening of the signal"}>
        <div className="psc-pad"><Ratings stock={share ? share.stock : s.rate?.[0]} fund={share ? share.fund : s.rate?.[1]} mom={share ? share.mom : s.rate?.[2]} big /></div>
        <RatingParts parts={share?.parts ?? null} facts={facts} />
        {share && <p className="psc-foot"><a className="psc-link" {...link({ share: s.sym, sig: "", sub: "stocks" })}>Everything about {s.sym}</a></p>}
      </GlassPanel>
      <Business facts={facts} next={share?.next ?? null} today={a.list.day} />
      <p className="psc-foot psc-end">Paper money. No order is sent anywhere, and nothing here is investment advice.</p>
    </div>
  );
}
