"use client";

// Telegram signals: the look. Only theme tokens (globals.css), so light and dark both follow the app.

export default function Styles() {
  return (
    <style jsx global>{`
      .tgs { display: flex; flex-direction: column; gap: 16px; min-width: 0; color: var(--text); }
      .tgs h2, .tgs p, .tgs ul { margin: 0; }
      .tgs .dim { color: var(--text-muted); font-weight: 400; }
      .tgs a:focus-visible, .tgs button:focus-visible, .tgs input:focus-visible, .tgs select:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
      .tgs-tabs { display: flex; gap: 6px 28px; flex-wrap: wrap; border-bottom: 1px solid var(--panel-border); }
      .tgs-tabs button { display: inline-flex; align-items: center; gap: 8px; min-height: 46px; padding: 8px 2px; border: 0; border-bottom: 3px solid transparent; margin-bottom: -1px; background: none; color: var(--text-muted); font: inherit; font-size: 16px; font-weight: 700; cursor: pointer; }
      .tgs-tabs button:hover { color: var(--text); }
      .tgs-tabs button[aria-selected="true"] { color: var(--text); border-bottom-color: var(--action); }
      .tgs-tabs i { font-style: normal; font-size: 12px; padding: 1px 8px; border-radius: 999px; background: var(--brand-dim); color: var(--brand); font-variant-numeric: tabular-nums; }
      .tgs-state { font-size: 13px; color: var(--text-muted); }
      .tgs-state.late { padding: 10px 14px; border-radius: 10px; border: 1px solid var(--warn-border); background: var(--warn-dim); color: var(--text); }
      .tgs-filter { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; }
      .tgs-filter input, .tgs-filter select { height: 38px; padding: 0 12px; border-radius: 10px; border: 1px solid var(--panel-border); background: var(--panel); color: var(--text); font: inherit; font-size: 13.5px; min-width: 0; }
      .tgs-filter input { flex: 0 1 200px; }
      .tgs-filter select { flex: 0 1 240px; }
      .tgs-filter input:hover, .tgs-filter select:hover { border-color: var(--panel-border-hover); }
      .tgs-seg { display: inline-flex; gap: 3px; padding: 3px; border-radius: 11px; border: 1px solid var(--panel-border); background: var(--canvas-soft); }
      .tgs-seg button { min-height: 30px; padding: 4px 11px; border: 0; border-radius: 8px; background: none; color: var(--text-muted); font: inherit; font-size: 13px; font-weight: 700; cursor: pointer; white-space: nowrap; }
      .tgs-seg button:hover { color: var(--text); }
      .tgs-seg button[aria-pressed="true"] { background: var(--panel); color: var(--text); box-shadow: inset 0 0 0 1px var(--brand-border), var(--shadow-sm); }
      .tgs-count { margin-left: auto; font-size: 13.5px; font-weight: 700; white-space: nowrap; }
      .tgs-btn { min-height: 38px; padding: 7px 14px; border-radius: 10px; border: 1px solid var(--panel-border); background: var(--panel); color: var(--text); font: inherit; font-size: 13.5px; font-weight: 700; cursor: pointer; }
      .tgs-btn:hover { border-color: var(--panel-border-hover); background: var(--canvas-soft); }
      .tgs-btn.wide { align-self: center; }
      .tgs-empty { display: flex; flex-wrap: wrap; align-items: center; gap: 14px; padding: 18px 4px; font-size: 14.5px; }

      .tgs-day { display: flex; flex-direction: column; gap: 8px; }
      .tgs-day h2, .tgs-chans h2 { font-size: 16px; font-weight: 800; }
      .tgs-day h2 small { margin-left: 10px; font-size: 13px; font-weight: 400; color: var(--text-muted); }
      .tgs-scroll { overflow-x: auto; border: 1px solid var(--panel-border); border-radius: 14px; background: var(--panel); box-shadow: var(--shadow-sm); }
      .tgs table { width: 100%; min-width: 920px; table-layout: fixed; border-collapse: collapse; font-size: 13.5px; }
      .tgs .c1 { width: 64px; } .tgs .c2 { width: 24%; } .tgs .c3 { width: 84px; } .tgs .c4 { width: 17%; } .tgs .c5 { width: 21%; } .tgs .c6 { width: 12%; }
      .tgs th { padding: 9px 14px; text-align: left; font-size: 12px; font-weight: 700; color: var(--text-muted); background: var(--canvas-soft); border-bottom: 1px solid var(--panel-border); }
      .tgs td { padding: 11px 14px; vertical-align: top; border-bottom: 1px solid var(--panel-border); font-variant-numeric: tabular-nums; }
      .tgs tr:last-child td { border-bottom: 0; }
      .tgs tbody tr:hover td { background: var(--canvas-soft); }
      .tgs td small { display: block; font-size: 12px; color: var(--text-muted); }
      .tgs .when { color: var(--text-muted); }
      .tgs .what b { font-size: 14.5px; overflow-wrap: anywhere; }
      .tgs .what small { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
      .tgs .tags { display: flex; flex-wrap: wrap; gap: 5px; margin-top: 5px; }
      .tgs .tags i { font-style: normal; font-size: 11.5px; padding: 1px 8px; border-radius: 999px; border: 1px solid var(--panel-border); color: var(--text-muted); }
      .tgs-side { display: inline-flex; align-items: center; gap: 5px; padding: 3px 10px; border-radius: 8px; font-size: 12.5px; font-weight: 800; white-space: nowrap; }
      .tgs-side.buy { background: var(--gain-dim); color: var(--gain); }
      .tgs-side.sell { background: var(--loss-dim); color: var(--loss); }
      .tgs-side.none { background: var(--canvas-soft); color: var(--text-muted); }
      .tgs .strong { font-weight: 700; }
      .tgs .goals { display: flex; flex-wrap: wrap; gap: 2px 12px; }
      .tgs .stop { color: var(--loss); font-weight: 700; }
      .tgs .chan span { display: block; overflow-wrap: anywhere; }
      .tgs .chan a, .tgs-chans a { color: var(--brand); font-size: 12.5px; }
      .tgs-chans { display: flex; flex-direction: column; gap: 10px; margin-top: 10px; }
      .tgs-chans ul { list-style: none; padding: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(min(300px, 100%), 1fr)); gap: 0 28px; }
      .tgs-chans li { display: grid; grid-template-columns: 1fr auto; gap: 1px 12px; padding: 9px 0; border-bottom: 1px solid var(--panel-border); font-size: 13px; }
      .tgs-chans li a { font-size: 13.5px; font-weight: 700; overflow-wrap: anywhere; }
      .tgs-chans li .dim { grid-column: 1 / -1; font-size: 12px; }
      .tgs-foot { max-width: 80ch; font-size: 13px; line-height: 1.55; color: var(--text-muted); }
      .tgs-loading { display: grid; gap: 12px; }
      .tgs-loading span { height: 72px; border-radius: 14px; background: var(--canvas-soft); border: 1px solid var(--panel-border); }

      @media (max-width: 760px) {
        .tgs-tabs { gap: 4px 20px; }
        .tgs-tabs button { font-size: 15px; }
        .tgs-filter input, .tgs-filter select { flex: 1 1 140px; font-size: 16px; height: 42px; }
        .tgs-seg button { min-height: 36px; }
        .tgs-scroll { overflow: visible; border: 0; background: none; box-shadow: none; }
        .tgs table, .tgs tbody { display: block; min-width: 0; }
        .tgs colgroup, .tgs thead { display: none; }
        .tgs tbody { display: grid; gap: 10px; }
        .tgs tr { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 10px 12px; padding: 14px; border: 1px solid var(--panel-border); border-radius: 14px; background: var(--panel); box-shadow: var(--shadow-sm); }
        .tgs td { display: block; padding: 0; border: 0; min-width: 0; overflow-wrap: anywhere; }
        .tgs tbody tr:hover td { background: none; }
        .tgs td[data-h]::before { content: attr(data-h); display: block; font-size: 12px; font-weight: 400; color: var(--text-muted); }
        .tgs .what { grid-column: 1 / 3; grid-row: 1; }
        .tgs .side { grid-column: 3; grid-row: 1; justify-self: end; }
        .tgs .goals { flex-direction: column; }
        .tgs .chan { grid-column: 1 / 3; }
        .tgs .when { grid-column: 3; grid-row: 3; text-align: right; color: var(--text); }
      }
    `}</style>
  );
}
