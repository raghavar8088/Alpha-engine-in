"use client";

// What every view of these strategies says first: this module's own page and its tab in Premium Strategies (30 Dec 2026).
import Link from "next/link";

export default function NoteSteady() {
  return (
    <div className="ps-banner" role="note">
      <span className="ps-pill ps-pill-warn">Paper only</span>
      <span>
        <b>Not proven: do not use real money on these yet.</b>{" "}
        With 1 lot each, all five made money in the backtest from August 2020 to December 2026. But they were chosen when those years were already known, so
        only the paper trades from now on are a real test. NST-01, NST-02 and NST-05 trade only on NIFTY&apos;s weekly expiry day; NST-03 and NST-04 can trade every day.
        The sixth of the set, “Lean: open interest”, is TGN-21 on <Link href="/top-grade-nifty">Top Grade NIFTY Options Strategies</Link>.
      </span>
    </div>
  );
}
