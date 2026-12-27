"use client";

// Stocks Intraday Top 10: the 40 versions inside each account, in the order they get the money. Loaded only when opened (./StocksTop.tsx).
import { useState } from "react";
import GlassPanel from "../../components/GlassPanel";
import { ST_INSIDE, ST_RULES, ST_STRATEGIES } from "./stocksTopRuleWords";

const IDS = Object.keys(ST_INSIDE);

export default function StocksTopRules() {
  const [id, setId] = useState(IDS[0]);
  const a = ST_INSIDE[id];
  return (
    <GlassPanel title={`Inside ${id}`} note={`${a.rules.length} versions, first come first`}>
      <div className="ps-chips" role="group" aria-label="Account">
        {IDS.map((i) => <button key={i} type="button" className={`ps-chip${id === i ? " on" : ""}`} aria-pressed={id === i} onClick={() => setId(i)}>{i}</button>)}
      </div>
      <p className="st-p">
        {`One sum of ₹10,00,000, no borrowing. Only the 200 NSE shares with the highest turnover are traded, on 5-minute candles, from 09:20; everything is closed by 15:10. When two versions want to trade at the same moment, the one higher in this list goes first, and the next gets what money is left. At most ${a.places} positions at once, one in a share, and an order is never more than 10% of what the share trades in five minutes. `}
        {"“In the trade's direction” means: for a short sale the sign is turned round, so +1% is a fall of 1%. A usual daily range is the share's average day over 14 days, from low to high, the overnight gap included."}
      </p>
      {a.rules.map(([n, most], k) => {
        const [sid, made, lines] = ST_RULES[n];
        return (
          <div key={`${id}-${n}-${k}`} className="st-rule">
            <h5>{`${k + 1}. ${ST_STRATEGIES[sid][0]} `}<span>{`${sid}, ${made} · up to ${most}% of the money in a trade`}</span></h5>
            <dl>
              <div><dt>Signal</dt><dd>{ST_STRATEGIES[sid][1]}</dd></div>
              {lines.map(([label, text]) => <div key={label}><dt>{label}</dt><dd>{text}</dd></div>)}
            </dl>
          </div>
        );
      })}
    </GlassPanel>
  );
}
