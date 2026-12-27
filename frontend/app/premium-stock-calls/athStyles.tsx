"use client";

// All time high stocks trading: what styles.tsx does not have yet. Only theme tokens (globals.css), so light and dark both follow the app.

export default function AthStyles() {
  return (
    <style jsx global>{`
      .ath-tabs { margin-top: -4px; }
      .ath-tabs button { font-size: 16px; }

      .ath-rate { display: grid; gap: 3px; align-content: start; min-width: 80px; font-variant-numeric: tabular-nums; }
      .ath-rate b { font-size: 15px; line-height: 1.15; }
      .ath-rate small { font-size: 11.5px; line-height: 1.3; color: var(--text-muted); white-space: nowrap; }
      .ath-meter { display: block; height: 5px; border-radius: 999px; background: var(--canvas-edge); overflow: hidden; }
      .ath-meter > span { display: block; height: 100%; border-radius: 999px; }
      .ath-rates { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; }
      .ath-rates .ath-rate { min-width: 0; }
      .ath-rates small { overflow: hidden; text-overflow: ellipsis; }
      .ath-rates.big { gap: 16px 36px; }
      .ath-rate.big { gap: 6px; }
      .ath-rate.big b { font-size: 34px; line-height: 1; letter-spacing: -0.02em; font-variant-numeric: normal; }
      .ath-rate.big small { font-size: 13px; }
      .ath-rate.big small.what { font-weight: 700; color: var(--text); }
      .ath-rate.big .ath-meter { height: 9px; }

      .ath-spark { display: block; max-width: 100%; }
      .ath-spark polyline { fill: none; stroke: var(--chart-s1); stroke-width: 1.8; stroke-linejoin: round; stroke-linecap: round; }
      .ath-spark circle { fill: var(--chart-s1); }
      .ath-spark .top { stroke: var(--chart-axis); stroke-dasharray: 3 3; }
      .ath-card .ath-spark { width: 100%; height: auto; }
      .ath-young { font-size: 12.5px; }

      .ath-cols .col { fill: var(--chart-neutral); }
      .ath-cols .col.last { fill: var(--chart-s1); }
      .ath-cols .col.on { fill: var(--text-muted); }
      .ath-cols .col.minus { fill: var(--chart-down); }
      .psc-chart.ath-cols .cap { font-weight: 700; font-size: 12.5px; fill: var(--text); }
      .ath-hero .ath-cols .grid { stroke: var(--chrome-border); }
      .ath-hero .ath-cols .zero { stroke: var(--chrome-faint); }
      .ath-hero .ath-cols text { fill: var(--chrome-text); }
      .ath-hero .ath-cols .col { fill: var(--chrome-icon); opacity: 0.75; }
      .ath-hero .ath-cols .col.last { fill: var(--action); opacity: 1; }
      .ath-hero .ath-cols .col.on { fill: var(--chrome-strong); opacity: 1; }
      .ath-hero .ath-cols .cap { fill: var(--chrome-strong); font-size: 14px; }
      .ath-hero .psc-tip { color: var(--text); }
      .psc-kpis.three { grid-template-columns: repeat(3, minmax(0, 1fr)); }
      .ath-line .wash { fill: var(--chart-s1); opacity: 0.1; }
      .ath-line .record { stroke: var(--text-muted); stroke-width: 1.5; stroke-dasharray: 6 4; }
      .psc-chart.ath-line .record-text { font-weight: 700; fill: var(--text); font-size: 12.5px; }

      .ath-look { grid-template-columns: minmax(0, 1.7fr) minmax(0, 1fr); }
      .ath-best { list-style: none; padding: 6px 8px; }
      .ath-best li + li { border-top: 1px solid var(--panel-border); }
      .ath-best a { display: grid; grid-template-columns: 34px minmax(0, 1fr) repeat(3, 88px); align-items: center; gap: 14px; padding: 9px 12px; border-radius: 12px; color: var(--text); text-decoration: none; }
      .ath-best a:hover { background: var(--canvas-soft); }
      .ath-best .who b, .ath-best .who small { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
      .ath-best .who small { font-size: 12px; color: var(--text-muted); }
      .ath-best .ath-rate { grid-template-columns: auto 1fr; column-gap: 7px; align-items: baseline; min-width: 0; }
      .ath-best .ath-rate .what { grid-column: 1 / -1; }
      .ath-best .ath-rate > small:last-child { display: none; }
      .ath-best .ath-rate .ath-meter { align-self: center; }
      .ath-secs { display: flex; flex-direction: column; padding: 8px; }
      .ath-secs button { display: grid; grid-template-columns: minmax(0, 1.25fr) minmax(0, 1fr) 26px; align-items: center; gap: 12px; padding: 8px 10px; border: 0; border-radius: 9px; background: none; color: var(--text); font: inherit; font-size: 13px; text-align: left; cursor: pointer; }
      .ath-secs button:hover { background: var(--canvas-soft); }
      .ath-secs button[aria-pressed="true"] { background: var(--brand-dim); box-shadow: inset 0 0 0 1px var(--brand-border); }
      .ath-secs .name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
      .ath-secs .bar > span { display: block; height: 12px; border-radius: 0 4px 4px 0; background: var(--chart-s1); }
      .ath-secs b { text-align: right; font-variant-numeric: tabular-nums; }
      .ath-secs .more { display: block; color: var(--accent); font-weight: 700; }

      .ath-flips { display: flex; flex-wrap: wrap; gap: 7px; }
      .ath-flip { display: inline-flex; align-items: center; gap: 6px; min-height: 34px; padding: 6px 13px; border-radius: 999px; border: 1px solid var(--panel-border); background: var(--panel); color: var(--text-muted); font: inherit; font-size: 13px; font-weight: 700; cursor: pointer; white-space: nowrap; }
      .ath-flip:hover { border-color: var(--panel-border-hover); color: var(--text); }
      .ath-flip[aria-pressed="true"] { background: var(--brand-dim); border-color: var(--brand-border); color: var(--brand); }
      .psc-date select { max-width: 210px; }

      .ath-notes { display: flex; flex-wrap: wrap; gap: 5px; }
      .ath-notes span { padding: 1px 8px; border-radius: 6px; background: var(--canvas-soft); border: 1px solid var(--panel-border); color: var(--text-muted); font-size: 11.5px; font-weight: 700; white-space: nowrap; }
      .ath-notes .warn { background: var(--warn-dim); border-color: var(--warn-border); color: var(--warn); }
      .psc-td-who .ath-notes { margin-top: 4px; }
      .ath-new { display: inline-flex; align-items: center; gap: 4px; color: var(--gain); font-weight: 700; }
      .psc-chips .ath-new { padding: 5px 11px; border-radius: 999px; background: var(--gain-dim); font-size: 12px; }
      .psc-td-who .ath-has { min-width: 0; margin: 6px 0 0 44px; padding: 3px 10px; color: var(--on-brand); display: inline-flex; gap: 5px; }
      .ath-1y { display: block; margin-top: 2px; font-size: 12px; }
      .ath-t .psc-td-who small { max-width: 172px; }
      .ath-t .psc-td-who a { min-width: 0; }
      .psc-foot.ath-next { padding-top: 14px; border-top: 1px solid var(--panel-border); font-size: 13.5px; }
      .ath-t th, .ath-t td { padding-left: 9px; padding-right: 9px; }
      .ath-t th:first-child, .ath-t td:first-child { padding-left: 16px; }
      .ath-t th:last-child, .ath-t td:last-child { padding-right: 16px; }
      .ath-t td { vertical-align: middle; }
      .ath-t .psc-act { text-decoration: none; }
      .ath-why { display: block; margin-top: 4px; font-size: 12px; color: var(--text-muted); white-space: normal; max-width: 200px; }
      .ath-why.one { white-space: nowrap; }
      .ath-firm-s { display: inline-flex; align-items: center; gap: 5px; color: var(--gain); font-weight: 700; white-space: nowrap; }
      .psc-chip.ath-firm { color: var(--gain); border-color: rgba(var(--gain-rgb), 0.3); background: var(--gain-dim); }
      .psc-chips a.psc-act { text-decoration: none; }

      .psc-card dl.ath-levels { display: flex; flex-direction: column; border-radius: 12px; border: 1px solid var(--panel-border); background: var(--panel-tint); overflow: hidden; }
      .psc-card dl.ath-levels > div { display: grid; grid-template-columns: minmax(0, 1fr) auto 104px; align-items: center; gap: 10px; padding: 7px 13px; text-align: left; border-left: 0; }
      .psc-card dl.ath-levels > div + div { border-top: 1px solid var(--panel-border); }
      .psc-card .ath-levels dt { display: flex; align-items: center; gap: 6px; font-size: 13px; color: var(--text); }
      .psc-card .ath-levels dt::before { content: ""; width: 9px; height: 9px; border-radius: 50%; background: var(--chart-s1); flex: none; }
      .psc-card .ath-levels .stop dt::before { background: var(--chart-down); border-radius: 2px; }
      .psc-card .ath-levels .goal dt::before { background: var(--chart-up); }
      .psc-card .ath-levels dd { margin: 0; font-size: 14.5px; text-align: right; }
      .psc-card .ath-levels .way { font-size: 12.5px; font-weight: 400; color: var(--text-muted); }
      .psc-card .ath-levels .goal .way { color: var(--gain); }
      .psc-card .ath-levels .stop .way { color: var(--loss); }
      .psc-card .ath-levels .hit { background: var(--gain-dim); }

      .ath-bar-r { display: flex; align-items: center; gap: 14px; }
      .ath-out { text-decoration: none; }
      .ath-parts { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(300px, 100%), 1fr)); gap: 12px 36px; padding: 16px 20px; border-top: 1px solid var(--panel-border); }
      .ath-parts > div { display: grid; grid-template-columns: 158px minmax(0, 1fr) 30px; align-items: center; gap: 12px; font-size: 13.5px; }
      .ath-parts .ath-meter { height: 8px; }
      .ath-parts b { text-align: right; font-variant-numeric: tabular-nums; }
      .ath-say { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(240px, 100%), 1fr)); gap: 16px 28px; padding: 16px 20px; border-top: 1px solid var(--panel-border); font-size: 13.5px; line-height: 1.5; }
      .ath-say h3 { font-size: 13.5px; margin-bottom: 5px; padding-left: 10px; border-left: 4px solid var(--chart-up); }
      .ath-say .weak h3 { border-color: var(--chart-neutral); }
      .ath-say .risk h3 { border-color: var(--chart-down); }
      .ath-say ul { padding-left: 28px; color: var(--text-muted); }
      .ath-pair { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(340px, 100%), 1fr)); gap: 18px 28px; padding: 16px 20px; }
      .ath-pair h3 { font-size: 13.5px; margin-bottom: 4px; }

      .ath-money { display: flex; flex-wrap: wrap; align-items: flex-end; gap: 12px 22px; }
      .ath-money label { font-size: 13px; color: var(--text-muted); }
      .ath-money label > span { display: flex; align-items: center; gap: 6px; margin-top: 5px; padding: 0 12px; height: 44px; border-radius: 11px; border: 1px solid var(--panel-border); background: var(--canvas-soft); color: var(--text); font-size: 16px; }
      .ath-money label > span:focus-within { outline: 2px solid var(--accent); outline-offset: 2px; }
      .psc .ath-money input { width: 120px; border: 0; background: none; color: var(--text); font: inherit; font-size: 17px; font-weight: 700; outline: none; font-variant-numeric: tabular-nums; }
      .ath-money p { flex: 1 1 200px; font-size: 13.5px; line-height: 1.5; color: var(--text-muted); }
      .ath-money p b { color: var(--text); }
      .ath-ways { list-style: none; padding: 0 20px 14px; font-size: 13.5px; }
      .ath-ways li { display: grid; grid-template-columns: minmax(0, 1.5fr) minmax(70px, 1fr) 62px 88px; align-items: center; gap: 12px; padding: 9px 0; border-top: 1px solid var(--panel-border); }
      .ath-ways b { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
      .ath-ways .bar { position: relative; height: 12px; }
      .ath-ways .bar::before { content: ""; position: absolute; left: 50%; top: -4px; bottom: -4px; width: 1px; background: var(--chart-axis); }
      .ath-ways .bar > span { position: absolute; top: 0; bottom: 0; }
      .ath-ways .bar .up { left: 50%; background: var(--chart-up); border-radius: 0 4px 4px 0; }
      .ath-ways .bar .down { right: 50%; background: var(--chart-down); border-radius: 4px 0 0 4px; }
      .ath-checks { list-style: none; padding: 8px 20px 14px; }
      .ath-checks li { display: flex; gap: 12px; padding: 10px 0; }
      .ath-checks li + li { border-top: 1px solid var(--panel-border); }
      .ath-checks .psc-i { width: 26px; height: 26px; padding: 5px; border-radius: 50%; background: var(--canvas-soft); color: var(--text-muted); }
      .ath-checks .ok .psc-i { background: var(--gain-dim); color: var(--gain); }
      .ath-checks .no .psc-i { background: var(--warn-dim); color: var(--warn); }
      .ath-checks b, .ath-checks small { display: block; }
      .ath-checks b { font-size: 14px; }
      .ath-checks small { font-size: 12.5px; line-height: 1.5; color: var(--text-muted); }
      .psc-foot.ath-what { padding: 16px 20px 0; font-size: 14px; color: var(--text); }

      @media (max-width: 1240px) {
        .ath-look { grid-template-columns: 1fr; }
      }
      @media (max-width: 640px) {
        .ath-tabs { display: grid; grid-template-columns: 1fr 1fr; gap: 0 10px; }
        .ath-tabs button { font-size: 14px; line-height: 1.25; text-align: left; justify-content: space-between; }
        .psc-seg.main.ath-three { grid-template-columns: 1fr 1fr 1.25fr; }
        .psc-seg.main.ath-three button { flex-wrap: wrap; gap: 2px 6px; font-size: 12.5px; padding: 7px 4px; }
        .psc-kpis.three > div { padding: 10px 9px; }
        .psc-kpis.three small { font-size: 11.5px; }
        .ath-best { padding: 4px; }
        .ath-best a { grid-template-columns: 34px minmax(0, 1fr) minmax(0, 1fr) minmax(0, 1fr); gap: 8px 12px; padding: 11px 8px; }
        .ath-best .who { grid-column: 2 / -1; }
        .ath-best .ath-rate:nth-child(3) { grid-column: 1 / 3; }
        .ath-rates.big { gap: 12px; }
        .ath-rate.big b { font-size: 27px; }
        .ath-rate.big small { font-size: 12px; }
        .ath-parts, .ath-say, .ath-pair { padding: 14px; }
        .ath-parts > div { grid-template-columns: 142px minmax(0, 1fr) 28px; }
        .ath-ways { padding: 0 14px 12px; }
        .ath-ways li { grid-template-columns: minmax(0, 1fr) 58px 84px; }
        .ath-ways .bar { grid-column: 1 / -1; grid-row: 2; }
        .ath-checks { padding: 6px 14px 12px; }
        .psc-date select { max-width: none; }
        .ath-bar-r > .psc-dim { display: none; }
        .psc-callbar { gap: 8px; }
        .psc-callbar .psc-btn, .psc-callbar a { padding-left: 11px; padding-right: 11px; font-size: 12.5px; white-space: nowrap; }
      }
    `}</style>
  );
}
