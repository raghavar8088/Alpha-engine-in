"use client";

// What every view of these strategies says first: this module's own page and its tab in Premium Strategies (30 Dec 2026).
export default function NoteTopGrade() {
  return (
    <div className="ps-banner" role="note">
      <span className="ps-pill ps-pill-warn">Paper only</span>
      <span>
        <b>Not proven: do not use real money on these.</b>{" "}
        TGN-01 to TGN-20 made 43% to 56% a month in the backtest of the last 2 years, the same years they were chosen on. On older years they had never
        seen (August 2020 to December 2024), the first ten (TGN-01 to TGN-10) all lost money. The second ten (TGN-11 to TGN-20)
        are not tested on those years. The open-interest rule (TGN-21) made money in every year from 2020 to 2026 in the backtest, but its
        profit has become smaller.
      </span>
    </div>
  );
}
