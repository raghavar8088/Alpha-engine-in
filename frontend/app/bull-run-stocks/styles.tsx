"use client";

// Styles for the Bull-Run module, global but scoped under .brs; colours come from the globals.css tokens. The three
// chart series colours are the dataviz skill's validated categorical slots (blue, orange, aqua), stepped for light
// and dark and declared once here as --brs-s1..3.
export default function BrsStyles() {
  return (
    <style jsx global>{`
      .brs { --brs-s1: #257de0; --brs-s2: #f47230; --brs-s3: #00b894; color: var(--text); }
      @media (prefers-color-scheme: dark) {
        :root:where(:not([data-theme="light"])) .brs { --brs-s1: #338ced; --brs-s2: #e76624; --brs-s3: #00a888; }
      }
      :root[data-theme="dark"] .brs { --brs-s1: #338ced; --brs-s2: #e76624; --brs-s3: #00a888; }
      .brs .note { color: var(--text-muted); font-size: 13px; line-height: 1.55; }
      .brs .faint { color: var(--text-faint); }
      .brs .up { color: var(--gain); }
      .brs .down { color: var(--loss); }
      .brs .banner { display: flex; gap: 12px; align-items: flex-start; padding: 12px 16px; border-radius: 12px;
        background: var(--warn-dim); border: 1px solid var(--warn-border); margin: 0 0 16px; font-size: 13.5px; line-height: 1.55; }
      .brs .banner b.tag { flex: 0 0 auto; background: var(--warn); color: var(--panel); border-radius: 999px; padding: 2px 10px; font-size: 12px; }
      .brs .statusline { display: flex; flex-wrap: wrap; gap: 6px 18px; font-size: 12.5px; color: var(--text-muted); margin: -8px 0 14px; }
      .brs .statusline b { color: var(--text); font-weight: 600; }
      .brs .tabs { display: flex; flex-wrap: wrap; gap: 2px 4px; border-bottom: 1px solid var(--panel-border); margin-bottom: 16px; }
      .brs .tabs button { background: none; border: none; border-bottom: 2px solid transparent; padding: 9px 11px; font-size: 13.5px;
        font-weight: 600; color: var(--text-muted); cursor: pointer; margin-bottom: -1px; border-radius: 6px 6px 0 0; }
      .brs .tabs button:hover { color: var(--text); background: var(--brand-dim); }
      .brs .tabs button.on { color: var(--brand); border-bottom-color: var(--brand); }
      .brs .tabs .count { font-weight: 500; color: var(--text-faint); margin-left: 4px; font-size: 12px; }
      .brs .card { background: var(--panel); border: 1px solid var(--panel-border); border-radius: 14px; padding: 16px 18px;
        box-shadow: var(--shadow-sm); margin-bottom: 16px; }
      .brs .card h3 { margin: 0 0 10px; font-size: 15.5px; font-weight: 700; }
      .brs .card h3 .sub { font-weight: 500; font-size: 12.5px; color: var(--text-faint); margin-left: 8px; }
      .brs .tiles { display: grid; grid-template-columns: repeat(auto-fill, minmax(168px, 1fr)); gap: 10px; margin-bottom: 16px; }
      .brs .tile { background: var(--panel); border: 1px solid var(--panel-border); border-radius: 12px; padding: 12px 14px; }
      .brs .tile .l { font-size: 12px; color: var(--text-muted); font-weight: 600; }
      .brs .tile .v { font-size: 24px; font-weight: 700; margin-top: 2px; font-family: var(--font-data, inherit); }
      .brs .tile .d { font-size: 12px; color: var(--text-faint); margin-top: 2px; }
      .brs button.tile { text-align: left; cursor: pointer; font: inherit; color: inherit; }
      .brs button.tile:hover { border-color: var(--brand-border); }
      .brs .grid2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(340px, 1fr)); gap: 16px; }
      .brs .grid3 { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 16px; }
      .brs .toolbar { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 10px; }
      .brs .toolbar input, .brs .toolbar select, .brs .drawer input, .brs .drawer select {
        background: var(--panel); color: var(--text); border: 1px solid var(--panel-border); border-radius: 8px; padding: 6px 9px; font-size: 13px; }
      .brs .toolbar input[type="search"] { min-width: 200px; }
      .brs .toolbar .num { width: 74px; }
      .brs .btn { background: var(--panel); color: var(--text); border: 1px solid var(--panel-border); border-radius: 8px; padding: 6px 11px;
        font-size: 13px; font-weight: 600; cursor: pointer; }
      .brs .btn:hover { border-color: var(--brand-border); color: var(--brand); }
      .brs .btn.primary { background: var(--brand-solid, var(--brand)); color: var(--on-brand, #fff); border-color: transparent; }
      .brs .btn:disabled { opacity: 0.5; cursor: default; }
      .brs .linkish { background: none; border: none; color: var(--brand); cursor: pointer; font-size: 12.5px; padding: 0; font-weight: 600; }
      .brs .chip { display: inline-block; padding: 1px 8px; border-radius: 999px; font-size: 11.5px; font-weight: 600; border: 1px solid var(--panel-border);
        color: var(--text-muted); white-space: nowrap; }
      .brs .chip.on { background: var(--brand-dim); color: var(--brand); border-color: var(--brand-border); }
      .brs .badge { display: inline-block; padding: 2px 8px; border-radius: 6px; font-size: 12px; font-weight: 700; white-space: nowrap; }
      .brs .r-top { background: var(--gain-dim); color: var(--gain); }
      .brs .r-good { background: var(--gain-dim); color: var(--gain); opacity: 0.9; }
      .brs .r-ok { background: var(--brand-dim); color: var(--brand); }
      .brs .r-mid { background: var(--warn-dim); color: var(--warn); }
      .brs .r-low { background: var(--loss-dim); color: var(--loss); }
      .brs .st-run { background: var(--gain-dim); color: var(--gain); }
      .brs .st-early { background: var(--brand-dim); color: var(--brand); }
      .brs .st-hot { background: var(--warn-dim); color: var(--warn); }
      .brs .st-weak, .brs .st-end { background: var(--loss-dim); color: var(--loss); }
      .brs .st-base { background: var(--canvas); color: var(--text-muted); }
      .brs .risk-Low { color: var(--gain); } .brs .risk-Moderate { color: var(--warn); }
      .brs .risk-High, .brs .risk-Very.High, .brs .risk-VeryHigh { color: var(--loss); font-weight: 700; }
      .brs .tablewrap { overflow: auto; max-height: 72vh; border: 1px solid var(--panel-border); border-radius: 12px; background: var(--panel); }
      .brs table.lb { border-collapse: separate; border-spacing: 0; width: max-content; min-width: 100%; font-size: 12.8px; }
      .brs table.lb th { position: sticky; top: 0; background: var(--panel); z-index: 2; text-align: right; padding: 8px 10px; font-size: 11.5px;
        color: var(--text-muted); font-weight: 700; border-bottom: 1px solid var(--panel-border); white-space: nowrap; cursor: pointer; user-select: none; }
      .brs table.lb th.l, .brs table.lb td.l { text-align: left; }
      .brs table.lb th.on { color: var(--brand); }
      .brs table.lb td { padding: 7px 10px; border-bottom: 1px solid var(--panel-border); text-align: right; white-space: nowrap;
        font-family: var(--font-data, inherit); }
      .brs table.lb tr:hover td { background: var(--brand-dim); }
      .brs table.lb td.sticky, .brs table.lb th.sticky { position: sticky; left: 0; z-index: 1; background: var(--panel); }
      .brs table.lb th.sticky { z-index: 3; }
      .brs table.lb a { color: var(--brand); font-weight: 700; text-decoration: none; }
      .brs table.lb .nm { color: var(--text-muted); font-size: 11.5px; display: block; max-width: 220px; overflow: hidden; text-overflow: ellipsis; }
      .brs .pager { display: flex; gap: 8px; align-items: center; justify-content: flex-end; margin-top: 10px; font-size: 13px; color: var(--text-muted); }
      .brs .pop { position: absolute; z-index: 40; background: var(--panel); border: 1px solid var(--panel-border); border-radius: 12px;
        box-shadow: var(--shadow-lg); padding: 12px; width: 560px; max-height: 60vh; overflow: auto; }
      .brs .pop .cols { display: grid; grid-template-columns: repeat(3, 1fr); gap: 4px 12px; font-size: 12.5px; }
      .brs .pop label { display: flex; gap: 6px; align-items: center; cursor: pointer; }
      .brs .drawer-bg { position: fixed; inset: 0; background: var(--scrim, rgba(0,0,0,0.35)); z-index: 80; }
      .brs .drawer { position: fixed; right: 0; top: 0; bottom: 0; width: min(560px, 96vw); background: var(--panel); z-index: 81;
        padding: 20px 22px; overflow: auto; box-shadow: var(--shadow-lg); }
      .brs .drawer h2 { margin: 0 0 6px; font-size: 18px; }
      .brs .wrow { display: grid; grid-template-columns: 1fr 86px; gap: 8px; align-items: center; padding: 5px 0; font-size: 13px;
        border-bottom: 1px solid var(--panel-border); }
      .brs .wrow input { width: 80px; text-align: right; }
      .brs .err { color: var(--loss); font-size: 13px; margin: 8px 0; }
      .brs .ok { color: var(--gain); font-size: 13px; margin: 8px 0; }
      .brs table.kv, .brs table.brs-mini, .brs table.stmt { border-collapse: collapse; width: 100%; font-size: 12.8px; }
      .brs table.kv td, .brs table.brs-mini td, .brs table.brs-mini th, .brs table.stmt td, .brs table.stmt th {
        padding: 5px 8px; border-bottom: 1px solid var(--panel-border); text-align: right; white-space: nowrap; }
      .brs table.kv td:first-child, .brs table.brs-mini td:first-child, .brs table.brs-mini th:first-child,
      .brs table.stmt td:first-child, .brs table.stmt th:first-child { text-align: left; white-space: normal; }
      .brs table.stmt th, .brs table.brs-mini th { color: var(--text-muted); font-size: 11.5px; font-weight: 700; }
      .brs .brs-scroll { overflow: auto; max-height: 420px; }
      .brs .check { display: grid; grid-template-columns: 22px 1fr auto; gap: 6px; padding: 4px 0; font-size: 13px; border-bottom: 1px solid var(--panel-border); }
      .brs .check .y { color: var(--gain); font-weight: 800; } .brs .check .n { color: var(--loss); font-weight: 800; }
      .brs .check .u { color: var(--text-faint); font-weight: 800; }
      .brs .flag { padding: 7px 0; border-bottom: 1px solid var(--panel-border); font-size: 13px; }
      .brs .flag .lv { font-weight: 700; margin-right: 6px; }
      .brs .lvl-very_high, .brs .lvl-high { color: var(--loss); } .brs .lvl-moderate { color: var(--warn); } .brs .lvl-low { color: var(--text-muted); }
      .brs ul.facts { margin: 0; padding-left: 18px; font-size: 13px; line-height: 1.6; }
      .brs .hero { display: flex; flex-wrap: wrap; gap: 12px 28px; align-items: baseline; margin-bottom: 14px; }
      .brs .hero .px { font-size: 30px; font-weight: 800; font-family: var(--font-data, inherit); }
      .brs .sec-nav { display: flex; flex-wrap: wrap; gap: 6px; margin: 0 0 14px; position: sticky; top: 0; z-index: 5; background: var(--canvas); padding: 6px 0; }
      .brs .sec-nav a { font-size: 12.5px; font-weight: 600; color: var(--text-muted); text-decoration: none; padding: 4px 9px;
        border: 1px solid var(--panel-border); border-radius: 999px; background: var(--panel); }
      .brs .sec-nav a:hover { color: var(--brand); border-color: var(--brand-border); }
      .brs .brs-chart { margin: 0 0 14px; }
      .brs .brs-chart figcaption { display: flex; flex-wrap: wrap; gap: 6px 14px; align-items: center; font-size: 13px; margin-bottom: 6px; }
      .brs .brs-chart figcaption .t { font-weight: 700; }
      .brs .brs-chart .legend { display: flex; gap: 12px; color: var(--text-muted); font-size: 12px; }
      .brs .brs-chart .lg i { display: inline-block; width: 14px; height: 2px; vertical-align: middle; margin-right: 5px; border-radius: 1px; }
      .brs .brs-chart .plot { position: relative; }
      .brs .brs-chart svg { width: 100%; height: auto; display: block; }
      .brs .brs-chart .grid { stroke: var(--panel-border); stroke-width: 1; }
      .brs .brs-chart .ax { fill: var(--text-faint); font-size: 10.5px; }
      .brs .brs-chart .end { fill: var(--text-muted); font-size: 10.5px; font-weight: 600; }
      .brs .brs-chart .cross { stroke: var(--text-faint); stroke-width: 1; }
      .brs .brs-chart .mark-line { stroke: var(--text-faint); stroke-width: 1; }
      .brs .brs-chart .ring { stroke: var(--panel); stroke-width: 2; }
      .brs .brs-chart .tip { position: absolute; top: 8px; transform: translateX(-50%); background: var(--tooltip, var(--panel)); color: var(--tooltip-text, var(--text));
        border: 1px solid var(--panel-border); border-radius: 8px; padding: 6px 9px; font-size: 12px; pointer-events: none; white-space: nowrap; box-shadow: var(--shadow-md); }
      .brs .brs-chart .tip-h { font-size: 11px; opacity: 0.8; margin-bottom: 2px; }
      .brs .brs-chart .tip-r { display: flex; gap: 6px; align-items: center; }
      .brs .brs-chart .tip-r i { width: 10px; height: 2px; display: inline-block; }
      .brs .brs-chart .tip-r span { opacity: 0.75; }
      .brs .brs-bars .rows { display: grid; gap: 4px; }
      .brs .brs-bars figcaption { font-weight: 700; font-size: 13px; margin-bottom: 6px; }
      .brs .brs-bars .row { display: grid; grid-template-columns: minmax(110px, 38%) 1fr 64px; gap: 8px; align-items: center; font-size: 12.5px; border-radius: 6px; padding: 1px 2px; }
      .brs .brs-bars .row.on { background: var(--brand-dim); }
      .brs .brs-bars .lbl { color: var(--text-muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
      .brs .brs-bars .track { height: 12px; }
      .brs .brs-bars .bar { display: block; height: 12px; background: var(--brs-s1); border-radius: 0 4px 4px 0; }
      .brs .brs-bars .val { text-align: right; font-family: var(--font-data, inherit); }
      .brs .heat td.h { font-weight: 700; }
      .brs .stagebar { display: flex; height: 14px; border-radius: 4px; overflow: hidden; gap: 1px; }
      .brs .split { display: flex; gap: 8px; flex-wrap: wrap; }
      .brs details summary { cursor: pointer; font-weight: 600; font-size: 13px; color: var(--brand); }
      .brs dl.dres { display: grid; grid-template-columns: repeat(auto-fill, minmax(175px, 1fr)); gap: 16px 18px; margin: 10px 0 16px; }
      .brs dl.dres > div { border-left: 2px solid var(--panel-border); padding-left: 12px; }
      .brs dl.dres dt { font-size: 10.5px; font-weight: 800; letter-spacing: 0.05em; text-transform: uppercase; color: var(--text-muted); }
      .brs dl.dres dd { margin: 3px 0 0; font-size: 21px; font-weight: 800; font-family: var(--font-data, inherit); }
      .brs dl.dres dd.s { font-size: 12px; font-weight: 500; color: var(--text-muted); font-family: inherit; line-height: 1.4; }
      .brs .dres-days { border-top: 1px solid var(--panel-border); padding-top: 14px; }
      .brs .tile .v.up { color: var(--gain); }
      .brs .tile .v.down { color: var(--loss); }
    `}</style>
  );
}
