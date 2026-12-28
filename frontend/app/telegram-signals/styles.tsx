"use client";

// Telegram signals: the look. Only theme tokens (globals.css), so light and dark both follow the app.

export default function Styles() {
  return (
    <style jsx global>{`
      .tgs { display: flex; flex-direction: column; gap: 16px; min-width: 0; color: var(--text); }
      .tgs h2, .tgs-state, .tgs-empty, .tgs-foot ul { margin: 0; }
      .tgs .dim { color: var(--text-muted); font-weight: 400; }
      .tgs a:focus-visible, .tgs button:focus-visible, .tgs input:focus-visible, .tgs select:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
      .tgs-tabs { display: flex; gap: 6px 28px; flex-wrap: wrap; border-bottom: 1px solid var(--panel-border); }
      .tgs-tabs button { display: inline-flex; align-items: center; gap: 8px; min-height: 46px; padding: 8px 2px; border: 0; border-bottom: 3px solid transparent; margin-bottom: -1px; background: none; color: var(--text-muted); font: inherit; font-size: 16px; font-weight: 700; cursor: pointer; }
      .tgs-tabs button:hover { color: var(--text); }
      .tgs-tabs button[aria-selected="true"] { color: var(--text); border-bottom-color: var(--action); }
      .tgs-tabs i { font-style: normal; font-size: 12px; padding: 1px 8px; border-radius: 999px; background: var(--brand-dim); color: var(--brand); font-variant-numeric: tabular-nums; }
      .tgs-sub { display: inline-flex; align-self: flex-start; gap: 4px; padding: 4px; border-radius: 12px; border: 1px solid var(--panel-border); background: var(--canvas-soft); }
      .tgs-sub button { display: inline-flex; align-items: center; gap: 8px; min-height: 38px; padding: 6px 16px; border: 0; border-radius: 9px; background: none; color: var(--text-muted); font: inherit; font-size: 14.5px; font-weight: 700; cursor: pointer; }
      .tgs-sub button:hover { color: var(--text); }
      .tgs-sub button[aria-selected="true"] { background: var(--panel); color: var(--text); box-shadow: inset 0 0 0 1px var(--brand-border), var(--shadow-sm); }
      .tgs-sub i { font-style: normal; font-size: 12px; font-weight: 700; color: var(--text-muted); font-variant-numeric: tabular-nums; }
      .tgs-state { font-size: 13px; color: var(--text-muted); }
      .tgs-state.late { padding: 10px 14px; border-radius: 10px; border: 1px solid var(--warn-border); background: var(--warn-dim); color: var(--text); }
      .tgs-filter { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; }
      .tgs-filter input, .tgs-filter select { height: 38px; padding: 0 12px; border-radius: 10px; border: 1px solid var(--panel-border); background: var(--panel); color: var(--text); font: inherit; font-size: 13.5px; min-width: 0; }
      .tgs-filter input { flex: 0 1 170px; }
      .tgs-filter select { flex: 0 1 200px; }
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
      .tgs-day table { width: 100%; min-width: 1120px; table-layout: fixed; border-collapse: collapse; font-size: 13.5px; }
      .tgs-day .c1 { width: 86px; } .tgs-day .c2 { width: 17%; } .tgs-day .c3 { width: 82px; } .tgs-day .c4 { width: 11%; } .tgs-day .c5 { width: 13%; } .tgs-day .c6 { width: 9%; } .tgs-day .c7 { width: 10.5%; } .tgs-day .c9 { width: 122px; }
      .tgs-day .pl .strong { white-space: nowrap; }
      .tgs-day th { padding: 9px 11px; text-align: left; font-size: 12px; font-weight: 700; color: var(--text-muted); background: var(--canvas-soft); border-bottom: 1px solid var(--panel-border); }
      .tgs-day td { padding: 11px 11px; vertical-align: top; border-bottom: 1px solid var(--panel-border); font-variant-numeric: tabular-nums; }
      .tgs-day tr:last-child td { border-bottom: 0; }
      .tgs-day tbody tr:hover td { background: var(--canvas-soft); }
      .tgs-day td small { display: block; font-size: 12px; color: var(--text-muted); }
      .tgs-day .when { color: var(--text-muted); white-space: nowrap; }
      .tgs-day .what b { font-size: 14.5px; overflow-wrap: anywhere; }
      .tgs-day .what small { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
      .tgs-day .tags { display: flex; flex-wrap: wrap; gap: 5px; margin-top: 5px; }
      .tgs-day .tags i { font-style: normal; font-size: 11.5px; padding: 1px 8px; border-radius: 999px; border: 1px solid var(--panel-border); color: var(--text-muted); }
      .tgs-side { display: inline-flex; align-items: center; gap: 5px; padding: 3px 10px; border-radius: 8px; font-size: 12.5px; font-weight: 800; white-space: nowrap; }
      .tgs-side.buy { background: var(--gain-dim); color: var(--gain); }
      .tgs-side.sell { background: var(--loss-dim); color: var(--loss); }
      .tgs-side.none { background: var(--canvas-soft); color: var(--text-muted); }
      .tgs-day .strong { font-weight: 700; }
      .tgs-day .goals { display: flex; flex-wrap: wrap; gap: 2px 12px; }
      .tgs-day .stop { color: var(--loss); font-weight: 700; }
      .tgs-day .clock { display: none; }
      :is(.tgs-day, .tgs-acc) .up { color: var(--gain); } :is(.tgs-day, .tgs-acc) .down { color: var(--loss); }
      .tgs-day .what .chan { display: block; margin-top: 6px; font-size: 12px; color: var(--text-muted); overflow-wrap: anywhere; }
      .tgs-day .chan a { color: var(--brand); white-space: nowrap; }
      .tgs-stat { display: inline-block; padding: 3px 9px; border-radius: 8px; font-size: 12.5px; font-weight: 700; background: var(--canvas-soft); color: var(--text); }
      .tgs-stat.good { background: var(--gain-dim); color: var(--gain); }
      .tgs-stat.bad { background: var(--loss-dim); color: var(--loss); }
      .tgs-stat.live { background: var(--brand-dim); color: var(--brand); }
      .tgs-stat.none { color: var(--text-muted); }
      .tgs-day .stat small { margin-top: 3px; }
      .tgs-acc { display: grid; grid-template-columns: 2fr 1fr 1fr 1fr; margin: 0; border: 1px solid var(--panel-border); border-radius: 14px; background: var(--panel); box-shadow: var(--shadow-sm); }
      .tgs-acc > div { padding: 14px 18px; min-width: 0; }
      .tgs-acc > div + div { border-left: 1px solid var(--panel-border); }
      .tgs-acc dt { font-size: 12.5px; color: var(--text-muted); }
      .tgs-acc dd { margin: 2px 0 0; font-size: 20px; font-weight: 800; font-variant-numeric: tabular-nums; }
      .tgs-acc .main dd:not(.sub) { font-size: 26px; }
      .tgs-acc dd.sub { font-size: 12.5px; font-weight: 400; color: var(--text-muted); }
      .tgs-chans { display: flex; flex-direction: column; gap: 10px; margin-top: 10px; }
      .tgs-chans h2 small { margin-left: 10px; font-size: 13px; font-weight: 400; color: var(--text-muted); }
      .tgs-foot { max-width: 86ch; margin-top: 8px; font-size: 13px; line-height: 1.55; color: var(--text-muted); }
      .tgs-foot h3 { margin: 0 0 6px; font-size: 14px; font-weight: 800; color: var(--text); }
      .tgs-foot ul { display: grid; gap: 5px; padding-left: 18px; }
      .tgs-loading { display: grid; gap: 12px; }
      .tgs-loading span { height: 72px; border-radius: 14px; background: var(--canvas-soft); border: 1px solid var(--panel-border); }

      @media (max-width: 760px) {
        .tgs-tabs { gap: 4px 14px; }
        .tgs-tabs button { font-size: 14px; gap: 5px; }
        .tgs-tabs i { padding: 1px 6px; font-size: 11.5px; }
        .tgs-sub { align-self: stretch; }
        .tgs-sub button { flex: 1; justify-content: center; padding: 6px 8px; }
        .tgs-seg { flex-wrap: wrap; }
        .tgs-filter input, .tgs-filter select { flex: 1 1 140px; font-size: 16px; height: 42px; }
        .tgs-seg button { min-height: 36px; }
        .tgs-scroll { overflow: visible; border: 0; background: none; box-shadow: none; }
        .tgs-day table, .tgs-day tbody { display: block; min-width: 0; }
        .tgs-day colgroup, .tgs-day thead { display: none; }
        .tgs-day tbody { display: grid; gap: 10px; }
        .tgs-day tr { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 10px 12px; padding: 14px; border: 1px solid var(--panel-border); border-radius: 14px; background: var(--panel); box-shadow: var(--shadow-sm); }
        .tgs-day td { display: block; padding: 0; border: 0; min-width: 0; overflow-wrap: anywhere; }
        .tgs-day tbody tr:hover td { background: none; }
        .tgs-day td[data-h]::before { content: attr(data-h); display: block; font-size: 12px; font-weight: 400; color: var(--text-muted); }
        .tgs-day .what { grid-column: 1 / 3; grid-row: 1; }
        .tgs-day .side { grid-column: 3; grid-row: 1; justify-self: end; }
        .tgs-day .goals { flex-direction: column; }
        .tgs-day .stat { grid-column: 1 / 3; }
        .tgs-day .when { display: none; }
        .tgs-day .clock { display: inline; font-weight: 700; color: var(--text); }
        .tgs-acc { grid-template-columns: 1fr 1fr 1fr; }
        .tgs-acc .main { grid-column: 1 / -1; border-bottom: 1px solid var(--panel-border); }
        .tgs-acc .main + div { border-left: 0; }
        .tgs-acc > div { padding: 12px 14px; }
      }
    `}</style>
  );
}
