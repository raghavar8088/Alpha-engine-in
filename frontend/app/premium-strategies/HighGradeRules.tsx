"use client";

// High Grade Strategies: the 40 rules inside each account, in the order they get the money. Loaded only when opened (./HighGrade.tsx).
import { useState } from "react";
import GlassPanel from "../../components/GlassPanel";
import { HG_INSIDE, HG_RULES } from "./highGradeRuleWords";

const IDS = Object.keys(HG_INSIDE);

export default function HighGradeRules() {
  const [id, setId] = useState(IDS[0]);
  const a = HG_INSIDE[id];
  return (
    <GlassPanel title={`Inside ${id}`} note="40 rules, first come first">
      <div className="ps-chips" role="group" aria-label="Account">
        {IDS.map((i) => <button key={i} type="button" className={`ps-chip${id === i ? " on" : ""}`} aria-pressed={id === i} onClick={() => setId(i)}>{i}</button>)}
      </div>
      <p className="hg-p">
        {`One sum of ₹10,00,000, no borrowing, shares bought to keep for days (delivery). A share must trade at least ₹10 crore a day and cost more than ₹50. The rules are checked after the close and act on the next trading day; no share is kept longer than 63 trading days. `}
        {a.places === 1 ? "This account holds one share at a time. " : `This account has room for up to ${a.places} shares, but one share may take all the money, so it often holds only one. `}
        {a.perDay < 99 ? `At most ${a.perDay} new buys a day. ` : ""}
        {a.places > 1 && a.lots > 1 ? `It may buy up to ${a.lots} times into the same share, only while the earlier buys are in profit. ` : ""}
        {"ATR is the average daily range over 14 days. \"1 risk\" is the distance from the buy price to the stop-loss."}
      </p>
      {a.rules.map((n, k) => (
        <div key={`${id}-${n}-${k}`} className="hg-rule">
          <h5>{`${k + 1}. ${HG_RULES[n][0]}`}</h5>
          <dl>{HG_RULES[n][1].map(([label, text]) => <div key={label + text.slice(0, 20)}><dt>{label}</dt><dd>{text}</dd></div>)}</dl>
        </div>
      ))}
    </GlassPanel>
  );
}
