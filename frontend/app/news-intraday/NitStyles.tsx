"use client";
// News-Based Intraday Trading: the page's styles, scoped under .nit, theme tokens only (globals.css), never a hex value.
export default function NitStyles() {
  return (
    <style jsx global>{`
      .nit { display: flex; flex-direction: column; gap: 16px; padding-bottom: 32px; }
      .nit .page-header { margin-bottom: 0; }
      .nit .paper-badge { display: inline-block; border-radius: 6px; padding: 6px 10px; font-size: 11px; font-weight: 800;
        letter-spacing: .3px; background: var(--brand-dim); color: var(--brand); border: 1px solid var(--brand-border); }
      .nit .banner { display: flex; flex-wrap: wrap; gap: 8px 18px; align-items: center; padding: 12px 16px; border-radius: 10px;
        background: var(--canvas-soft); border: 1px solid var(--panel-border); font-size: 12.5px; color: var(--text-muted); line-height: 1.6; }
      .nit .banner strong { color: var(--text); }
      .nit .banner .grow { flex: 1 1 320px; }
      .nit .banner.warn { background: var(--warn-dim); border-color: var(--warn-border); color: var(--text); }
      .nit .banner.bad { background: var(--loss-dim); border-color: var(--loss); color: var(--text); }
      .nit .tabs { display: flex; gap: 6px; flex-wrap: wrap; border-bottom: 1px solid var(--panel-border); padding-bottom: 10px; }
      .nit .tabs button { background: var(--canvas-soft); color: var(--text-muted); border: 1px solid var(--panel-border);
        border-radius: 8px; padding: 8px 12px; font: inherit; font-size: 12.5px; font-weight: 650; cursor: pointer; }
      .nit .tabs button.on { background: var(--brand-dim); color: var(--brand); border-color: var(--brand-border); }
      .nit .tabs .count { margin-left: 6px; font-size: 11px; color: var(--text-faint); }
      .nit .panel { border: 1px solid var(--panel-border); background: var(--panel); border-radius: 12px; overflow: hidden; }
      .nit .panel > .head { padding: 14px 16px; display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 10px 16px; }
      .nit .panel > .head h2 { font-size: 15px; margin: 0; color: var(--text); }
      .nit .panel > .head p { margin: 4px 0 0; font-size: 12px; color: var(--text-muted); line-height: 1.55; max-width: 980px; }
      .nit .panel > .body { padding: 0 16px 16px; }
      .nit .grid2 { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; }
      .nit .grid3 { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 16px; }
      .nit .stats { display: grid; grid-template-columns: repeat(auto-fill, minmax(170px, 1fr)); gap: 10px; }
      .nit .stat { padding: 12px 14px; background: var(--panel); border: 1px solid var(--panel-border); border-radius: 10px;
        display: flex; flex-direction: column; gap: 4px; min-width: 0; }
      .nit .stat-label { font-size: 11.5px; color: var(--text-muted); }
      .nit .stat-value { font-family: var(--font-data); font-variant-numeric: tabular-nums; font-size: 19px; color: var(--text);
        overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
      .nit .stat small, .nit small { display: block; font-size: 11px; color: var(--text-muted); line-height: 1.45; }
      .nit .up, .nit .stat.up .stat-value { color: var(--gain); }
      .nit .down, .nit .stat.down .stat-value { color: var(--loss); }
      .nit .muted { color: var(--text-muted); }
      .nit .faint { color: var(--text-faint); }
      .nit .mono { font-family: var(--font-data); font-variant-numeric: tabular-nums; }
      .nit .scroll { overflow-x: auto; }
      .nit table { width: 100%; border-collapse: collapse; font-size: 12px; font-variant-numeric: tabular-nums; }
      .nit th { font-size: 10px; font-weight: 700; text-transform: uppercase; letter-spacing: .3px; color: var(--text-muted);
        background: var(--canvas-soft); text-align: right; padding: 9px 10px; white-space: nowrap; border-bottom: 1px solid var(--panel-border);
        position: sticky; top: 0; z-index: 1; }
      .nit th.sortable { cursor: pointer; user-select: none; }
      .nit th.sortable:hover, .nit th.sorted { color: var(--text); }
      .nit th .arrow { font-size: 9px; }
      .nit td { padding: 8px 10px; text-align: right; white-space: nowrap; border-bottom: 1px solid var(--panel-border); color: var(--text); vertical-align: top; }
      .nit th.l, .nit td.l { text-align: left; }
      .nit td.wrap { white-space: normal; min-width: 240px; max-width: 420px; line-height: 1.45; }
      .nit tbody tr:hover { background: var(--canvas-soft); }
      .nit tbody tr.click { cursor: pointer; }
      .nit tr:last-child td { border-bottom: 0; }
      .nit .pill { display: inline-block; border-radius: 6px; padding: 2px 7px; font-size: 10.5px; font-weight: 750; letter-spacing: .2px;
        border: 1px solid var(--panel-border); background: var(--canvas-soft); color: var(--text-muted); white-space: nowrap; }
      .nit .pill + .pill { margin-left: 4px; }
      .nit .pill.s-pos, .nit .pill.st-go, .nit .pill.on { background: var(--gain-dim); color: var(--gain); border-color: var(--gain); }
      .nit .pill.s-neg, .nit .pill.st-stop, .nit .pill.bad { background: var(--loss-dim); color: var(--loss); border-color: var(--loss); }
      .nit .pill.s-unc, .nit .pill.st-wait, .nit .pill.warn { background: var(--warn-dim); color: var(--text); border-color: var(--warn-border); }
      .nit .pill.s-neu, .nit .pill.st-mute { background: var(--canvas-soft); color: var(--text-muted); }
      .nit .pill.brand { background: var(--brand-dim); color: var(--brand); border-color: var(--brand-border); }
      .nit .filters { display: flex; flex-wrap: wrap; gap: 8px 12px; align-items: flex-end; padding: 0 16px 12px; }
      .nit .filters label { display: flex; flex-direction: column; gap: 4px; font-size: 11px; color: var(--text-muted); }
      .nit .filters label.inline { flex-direction: row; align-items: center; gap: 6px; padding-bottom: 6px; }
      .nit input, .nit select, .nit textarea { background: var(--canvas-soft); color: var(--text); border: 1px solid var(--panel-border);
        border-radius: 7px; font: inherit; font-size: 12px; padding: 6px 8px; }
      .nit input[type="number"] { width: 92px; }
      .nit input[type="date"] { width: 140px; }
      .nit input[type="checkbox"] { width: auto; }
      .nit button { font: inherit; }
      .nit .btn, .nit .exports button, .nit .err button { background: var(--canvas-soft); color: var(--text); border: 1px solid var(--panel-border);
        border-radius: 7px; padding: 6px 11px; font-size: 12px; font-weight: 650; cursor: pointer; }
      .nit .btn:hover, .nit .exports button:hover { border-color: var(--panel-border-hover); }
      .nit .btn.primary { background: var(--brand-dim); color: var(--brand); border-color: var(--brand-border); }
      .nit .btn.danger { background: var(--loss-dim); color: var(--loss); border-color: var(--loss); }
      .nit .btn:disabled { opacity: .55; cursor: not-allowed; }
      .nit .exports { display: inline-flex; align-items: center; gap: 6px; flex-wrap: wrap; }
      .nit .exports-label { font-size: 11.5px; color: var(--text-muted); }
      .nit .empty { padding: 22px 16px; font-size: 13px; color: var(--text-muted); line-height: 1.6; }
      .nit .err { border: 1px solid var(--loss); background: var(--loss-dim); color: var(--text); padding: 10px 14px; border-radius: 10px; font-size: 12.5px; }
      .nit .err button { margin-left: 10px; }
      .nit .note { font-size: 11.5px; color: var(--text-muted); line-height: 1.6; padding: 0 16px 12px; }
      .nit .switch { display: inline-flex; align-items: center; gap: 6px; cursor: pointer; font-size: 11px; font-weight: 700; }
      .nit .switch .track { width: 30px; height: 16px; border-radius: 9px; background: var(--panel-border); position: relative; transition: background .15s; }
      .nit .switch .track::after { content: ""; position: absolute; top: 2px; left: 2px; width: 12px; height: 12px; border-radius: 50%;
        background: var(--panel); transition: left .15s; }
      .nit .switch.on .track { background: var(--gain); }
      .nit .switch.on .track::after { left: 16px; }
      .nit .switch:disabled { opacity: .5; cursor: wait; }
      .nit .checks { margin: 6px 0 4px; }
      .nit .checks td, .nit .checks th { padding: 6px 8px; }
      .nit .checks th:nth-child(-n+2), .nit .checks td:nth-child(-n+2), .nit .checks th:nth-child(4), .nit .checks td:nth-child(4) { text-align: left; }
      .nit .ck { display: inline-block; width: 16px; text-align: center; font-weight: 900; }
      .nit .ck-pass { color: var(--gain); }
      .nit .ck-fail { color: var(--loss); }
      .nit .ck-wait { color: var(--warn); }
      .nit .ck-na { color: var(--text-faint); }
      .nit .ck-word { font-size: 11px; color: var(--text-muted); }
      .nit .kv { display: grid; grid-template-columns: max-content 1fr; gap: 5px 14px; font-size: 12.5px; }
      .nit .kv dt { color: var(--text-muted); }
      .nit .kv dd { margin: 0; color: var(--text); overflow-wrap: anywhere; }
      .nit .section-title { font-size: 12px; font-weight: 800; letter-spacing: .3px; text-transform: uppercase; color: var(--text-muted); margin: 18px 0 8px; }
      .nit .explain { white-space: pre-wrap; font-size: 12.5px; line-height: 1.7; color: var(--text); background: var(--canvas-soft);
        border: 1px solid var(--panel-border); border-radius: 10px; padding: 12px 14px; }
      .nit .funnel { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; font-size: 12px; color: var(--text-muted); padding: 0 16px 14px; }
      .nit .funnel b { color: var(--text); font-family: var(--font-data); font-size: 15px; margin-right: 4px; }
      .nit .funnel .arrow { color: var(--text-faint); }
      .nit .ctrl { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
      .nit .chart-box { padding: 4px 12px 14px; }
      .nit .chart-title { font-size: 12.5px; font-weight: 700; color: var(--text); padding: 12px 16px 2px; }
      .nit .chart-sub { font-size: 11px; color: var(--text-muted); padding: 0 16px 6px; }
      .nit .warnings { color: var(--text); font-size: 11px; white-space: normal; min-width: 200px; line-height: 1.45; text-align: left; }
      .nit .tag { font-size: 10px; color: var(--text-faint); margin-left: 4px; }
      .nit th.hyp, .nit td.hyp { background: var(--canvas-soft); color: var(--text-muted); font-style: italic; }
      .nit .fields { display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 10px 14px; }
      .nit .field { display: flex; flex-direction: column; gap: 4px; padding: 8px 10px; border: 1px solid var(--panel-border); border-radius: 9px; background: var(--canvas-soft); }
      .nit .field.wide { grid-column: 1 / -1; }
      .nit .field.changed { border-color: var(--brand-border); background: var(--brand-dim); }
      .nit .flabel { font-size: 11.5px; color: var(--text-muted); line-height: 1.4; }
      .nit .field input[type="number"], .nit .field input[type="time"] { width: 140px; }
      .nit .cats { display: flex; flex-wrap: wrap; gap: 4px 14px; font-size: 12px; }
      .nit .inline { display: inline-flex; align-items: center; gap: 6px; font-size: 12px; color: var(--text); }
      .nit .savebar { display: flex; flex-wrap: wrap; gap: 10px; align-items: flex-end; margin-top: 16px; padding-top: 12px; border-top: 1px solid var(--panel-border); }
      .nit .savebar label { display: flex; flex-direction: column; gap: 4px; }
      .nit-drawer-wrap { position: fixed; inset: 0; z-index: 1000; display: flex; justify-content: flex-end; }
      .nit-drawer-wrap .nit-backdrop { position: absolute; inset: 0; background: var(--scrim); }
      .nit-drawer-wrap .nit-drawer { position: relative; width: min(920px, 100vw); height: 100%; background: var(--panel);
        border-left: 1px solid var(--panel-border); box-shadow: var(--shadow-lg); display: flex; flex-direction: column; }
      .nit-drawer-wrap .nit-drawer.wide { width: min(1180px, 100vw); }
      .nit-drawer-wrap header { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; padding: 16px 18px;
        border-bottom: 1px solid var(--panel-border); }
      .nit-drawer-wrap header h3 { margin: 0; font-size: 16px; color: var(--text); }
      .nit-drawer-wrap header p { margin: 4px 0 0; font-size: 12px; color: var(--text-muted); }
      .nit-drawer-wrap .x { background: none; border: 0; color: var(--text-muted); font-size: 24px; line-height: 1; cursor: pointer; }
      .nit-drawer-wrap .nit-drawer-body { overflow-y: auto; padding: 14px 18px 30px; }
      .nit button:focus-visible, .nit select:focus-visible, .nit input:focus-visible, .nit-drawer-wrap button:focus-visible { outline: 2px solid var(--brand); outline-offset: 2px; }
      @media (max-width: 1100px) { .nit .grid2, .nit .grid3 { grid-template-columns: 1fr; } }
    `}</style>
  );
}
