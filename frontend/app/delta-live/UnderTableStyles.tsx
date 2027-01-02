"use client";

// A board's row inside another table (PremiumBoardRow.tsx, TelegramBoardRow.tsx): what the outer table says about its cells is undone here.
export default function UnderTableStyles() {
  return (
    <style jsx global>{`
      /* the board's cells inside another table: that table's own rules for its cells are undone here (.pvw repeated: above them) */
      .pvw.pvw.pvw.pvw .pvw-t { width: auto; min-width: 0; table-layout: auto; border-collapse: collapse; font-size: 12.5px; background: var(--panel);
        border: 1px solid var(--panel-border); }
      .pvw.pvw.pvw.pvw .pvw-t th { position: static; text-align: right; vertical-align: middle; white-space: nowrap; padding: 8px 10px; max-width: none; min-width: 0;
        line-height: normal; font-size: 10.5px; color: var(--text-muted); background: var(--panel); border-bottom: 1px solid var(--panel-border); }
      .pvw.pvw.pvw.pvw .pvw-t td { text-align: right; vertical-align: top; white-space: nowrap; padding: 8px 10px; max-width: none; min-width: 0; overflow: visible;
        color: var(--text); background: var(--panel); border-bottom: 0; }
      .pvw.pvw.pvw.pvw .pvw-t :is(th, td):first-child, .pvw.pvw.pvw.pvw .pvw-t th:is(:nth-child(2), :nth-child(3)) { text-align: left; }
      .pvw.pvw.pvw.pvw .pvw-t td:nth-child(2) { min-width: 250px; }
      .pvw.pvw.pvw.pvw .pvw-t td.pd-mkts { max-width: 170px; }
      .pvw.pvw.pvw.pvw .pvw-t td.sg-status { min-width: 240px; max-width: 420px; }
      .pvw.pvw.pvw.pvw .pvw-t td.mec-mon { min-width: 318px; }
      .pvw.pvw.pvw.pvw .pvw-t td.mec-eq { min-width: 150px; }
      .pvw-say { position: sticky; left: 10px; display: inline-block; padding: 8px 0 6px; font-size: 12px; color: var(--text-muted); }
      .pvw-say b { color: var(--purple); }
    `}</style>
  );
}
