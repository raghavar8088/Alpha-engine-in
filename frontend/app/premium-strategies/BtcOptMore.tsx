"use client";

// Twelve more Bitcoin option buyers (24 Dec 2026, the owner, on two tables of the study behind the best six: "we need to add the BTC
// strategies for paper trading in the Premium Strategies module"). Their paper accounts (source btc_option_web,
// premium-paper-service/btc_opt_web.py) show on the live board above this; the table is the six's (BtcOptTable), on
// ./btcOptMoreData.ts. Paper only: nothing here can place an order.
import GlassPanel from "../../components/GlassPanel";
import { BtcOptTable } from "./BtcOptBest6";
import { BOW_LIST } from "./btcOptMoreData";
import { BOW_START } from "./btcOptMoreStart";
import { istTime } from "./format";
import type { Summary } from "./PaperDesk";

const START_IST = istTime(Date.parse(BOW_START) / 1000);

export default function BtcOptMore({ summary }: { summary: Summary | null }) {
  return (
    <div className="bo">
      <GlassPanel title="12 more Bitcoin option buyers" note="Delta BTC options · buying only · paper">
        <p className="bo-intro">
          {`Ten trade their rules as published on the web (V000). S202-V273 and S042-V093 are the two of the study's eight steadiest versions that lost money in the last six months. A signal up buys a call, a signal down buys a put, one trade at a time, at the real ask; it sells at the real bid. Paper trading from ${START_IST} IST.`}
        </p>
        <p className="bo-intro">
          Each account starts with ₹10,00,000, like the others on this page, and puts 1% of it in a trade. The ₹50,000 column shows the same trades at 10x: each one controls ₹5,00,000 of Bitcoin.
        </p>
        <ul className="bo-notes">
          <li>Not proven. They were picked after the months shown here, so the figures flatter them, and none passed the study&apos;s luck test.</li>
          <li>S257, S334 and S308 follow the same signal. They opened the same 5 trades in the six months, so read them as one idea, not three.</li>
          <li>₹50,000 at 10x can run out: in the six months S042-V093 fell to ₹11,844 and S425-V000 to ₹12,944.</li>
          <li>Most of them trade rarely. On the real quotes this desk recorded from 10 to 23 December 2026, five had no trade and six lost money.</li>
          <li>Paper only: these accounts place no real orders.</li>
        </ul>
        <BtcOptTable list={BOW_LIST} source="btc_option_web" summary={summary} />
      </GlassPanel>
    </div>
  );
}
