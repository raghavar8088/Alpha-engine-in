"use client";

// Premium Strategies > Crypto > BTC Strategy Lab (1 Jan 2027, the owner: "add all the paper trading strategies here to the Premium Strategies module also, do not remove
// from here, add there"): the lab tab of World Market Info itself, on the same accounts. Nothing is copied and nothing is moved.
import { LabTab } from "./WmiLab";
import { Styles, useWriteKey } from "./WorldMarketInfo";

export default function InPremium() {
  const [key, setKey] = useWriteKey();
  return (
    <div className="wmi">
      <p className="wmi-muted" style={{ margin: 0 }}>Paper money only, traded forward on live prices. No strategy here was backtested or picked on past profit, and none of them is proven.</p>
      <LabTab writeKey={key} setKey={setKey} />
      <Styles />
    </div>
  );
}
