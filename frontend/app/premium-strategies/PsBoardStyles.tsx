"use client";

// The Premium Strategies page's own styles for its boards (ps-*, pd-*), copied verbatim from the <style jsx global> block
// at the end of ./page.tsx (2 Dec 2026), for a board shown OUTSIDE that page: Index Option Buying > Version 2 renders
// the same live trading board (./Segments) and needs these rules there. Keep in step with page.tsx's block when it changes.
export default function PsBoardStyles() {
  return (
    <style jsx global>{`
      .ps-page { display: flex; flex-direction: column; gap: 16px; }
      .ps-banner { display: flex; gap: 12px; align-items: flex-start; padding: 12px 16px; border-radius: 10px;
                   background: var(--warn-dim); border: 1px solid var(--panel-border); font-size: 13px; line-height: 1.6;
                   color: var(--text-muted); }
      .ps-banner b { color: var(--text); }
      .ps-pill { display: inline-block; padding: 3px 9px; border-radius: 999px; font-size: 11px; font-weight: 800;
                 white-space: nowrap; letter-spacing: 0.01em; }
      .ps-pill-warn { background: var(--warn); color: #fff; }
      .ps-pill-loss { background: var(--loss-dim); color: var(--loss); }
      .ps-page .panel { padding-bottom: 14px; }
      .ps-page .panel > :not(.panel-head) { margin-left: 18px; margin-right: 18px; }
      .ps-page .panel > .panel-head + * { margin-top: 12px; }
      .ps-pill-neutral { background: var(--canvas-soft); color: var(--text-muted); border: 1px solid var(--panel-border); }
      .pd-wait { background: var(--canvas-soft); }
      .pd-tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 12px; }
      .pd-tile { display: flex; flex-direction: column; gap: 4px; padding: 14px 16px; border-radius: 12px; background: var(--panel);
                 border: 1px solid var(--panel-border); }
      .pd-tile-val { font-size: 22px; font-weight: 800; color: var(--text); font-variant-numeric: tabular-nums; }
      .pd-tile-sub { font-size: 11.5px; color: var(--text-faint); }
      .pd-table td { vertical-align: top; }
      .pd-row { cursor: pointer; }
      .pd-row.on td { background: var(--canvas-soft); }
      .pd-name { background: none; border: none; padding: 0; font: inherit; font-weight: 700; color: var(--text); cursor: pointer; text-align: left;
                 white-space: normal; max-width: 330px; }
      .pd-name:hover { color: var(--purple); }
      .pd-id { font-weight: 800; color: var(--purple); margin-right: 2px; }
      .pd-sub { font-size: 11px; color: var(--text-faint); white-space: normal; max-width: 330px; margin-top: 2px; }
      .pd-mkts { white-space: normal !important; max-width: 170px; color: var(--text-muted) !important; text-align: left !important; }
      .pd-selected { scroll-margin-top: 16px; }
      .pd-close { float: right; margin: 0 0 6px 8px; }
      .pd-detail { display: flex; flex-direction: column; gap: 10px; }
      .pd-detail h4 { margin: 6px 0 6px; font-size: 12.5px; font-weight: 800; color: var(--text); }
      .pd-detail-grid { display: grid; grid-template-columns: minmax(0, 2fr) minmax(220px, 1fr); gap: 18px; }
      .pd-skip td { color: var(--text-faint) !important; }
      .pd-more { align-self: flex-start; }
      .pd-feeds { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 10px; font-size: 12.5px; }
      .pd-feed { display: flex; flex-direction: column; gap: 2px; }
      .pd-feed-name { font-weight: 700; color: var(--text); }
      .pd-section { margin-top: 6px; }
      .pd-section h3 { margin: 0 0 3px; font-size: 15px; font-weight: 800; color: var(--text); }
      .pd-section p { margin: 0; font-size: 12.5px; line-height: 1.55; color: var(--text-muted); }
      .pd-group { display: flex; flex-direction: column; gap: 12px; }
      .pd-paper { display: flex; flex-direction: column; gap: 2px; font-size: 12.5px; color: var(--text-muted); }
      .pd-paper b { font-weight: 800; }
      .pd-books { border-top: 1px solid var(--panel-border); padding-top: 4px; }
      .pd-books .ps-table td, .pd-books .ps-table th { padding: 6px 8px; }
      .pd-rule-plain { font-size: 12.5px; line-height: 1.55; }
      .pd-rule-plain dd { margin: 0; color: var(--text-muted); }
      .ps-rule dd a { color: var(--purple); }
      .ps-tabs { display: flex; flex-wrap: wrap; gap: 6px; border-bottom: 1px solid var(--panel-border); }
      .ps-tab { background: none; border: none; border-bottom: 2px solid transparent; padding: 9px 14px; font-size: 13px;
                font-weight: 700; color: var(--text-muted); cursor: pointer; margin-bottom: -1px; }
      .ps-tab:hover { color: var(--text); }
      .ps-tab.on { color: var(--purple); border-bottom-color: var(--purple); }
      .ps-cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 14px; }
      .ps-card { display: flex; flex-direction: column; gap: 10px; padding: 16px; border-radius: 14px; background: var(--panel);
                 border: 1px solid var(--panel-border); }
      .ps-card-top { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
      .ps-fam { font-size: 10px; font-weight: 800; letter-spacing: 0.06em; text-transform: uppercase; padding: 3px 8px;
                border-radius: 6px; }
      .ps-fam.orig { background: var(--canvas-soft); color: var(--text-muted); border: 1px solid var(--panel-border); }
      .ps-fam.up { background: var(--purple-dim); color: var(--purple); }
      .ps-card-name { font-size: 16px; font-weight: 800; color: var(--text); }
      .ps-card-idea { font-size: 12.5px; line-height: 1.55; color: var(--text-muted); }
      .ps-stats { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; padding: 10px 0;
                  border-top: 1px solid var(--panel-border); border-bottom: 1px solid var(--panel-border); }
      .ps-stats > div { display: flex; flex-direction: column; gap: 3px; min-width: 0; }
      .ps-stat-label { font-size: 10.5px; color: var(--text-faint); font-weight: 700; }
      .ps-stat-val { font-size: 16px; font-weight: 800; color: var(--text); }
      .ps-card-note { font-size: 12px; line-height: 1.5; color: var(--text-muted); }
      .ps-rules summary { cursor: pointer; font-size: 12.5px; font-weight: 800; color: var(--purple); }
      .ps-rules dl, .ps-common { margin: 10px 0 0; display: flex; flex-direction: column; gap: 8px; }
      .ps-rule { display: grid; grid-template-columns: 96px 1fr; gap: 10px; font-size: 12.5px; line-height: 1.55; }
      .ps-rule dt { font-weight: 800; color: var(--text); }
      .ps-rule dd { margin: 0; color: var(--text-muted); }
      .ps-scroll { overflow-x: auto; }
      .ps-tall { max-height: 520px; overflow-y: auto; }
      .ps-table { width: 100%; border-collapse: collapse; font-size: 12.5px; font-variant-numeric: tabular-nums; }
      .ps-table th { text-align: right; font-size: 10.5px; font-weight: 800; color: var(--text-muted); text-transform: uppercase;
                     letter-spacing: 0.04em; padding: 8px 10px; border-bottom: 1px solid var(--panel-border); white-space: nowrap;
                     position: sticky; top: 0; background: var(--panel); }
      .ps-table td { text-align: right; padding: 8px 10px; border-bottom: 1px solid var(--panel-border); white-space: nowrap;
                     color: var(--text); }
      .ps-table th:first-child, .ps-table td:first-child { text-align: left; }
      .ps-table tbody tr:hover td { background: var(--canvas-soft); }
      .ps-name { font-weight: 700; }
      .ps-strong { font-weight: 800; }
      .ps-total td { font-weight: 800; background: var(--canvas-soft); }
      .ps-pos { color: var(--gain) !important; }
      .ps-neg { color: var(--loss) !important; }
      .ps-faint { color: var(--text-faint); }
      .ps-foot { margin: 12px 0 0; font-size: 12px; line-height: 1.55; color: var(--text-muted); }
      .ps-chips { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 12px; }
      .ps-chip { background: var(--canvas-soft); border: 1px solid var(--panel-border); color: var(--text-muted); padding: 6px 12px;
                 border-radius: 8px; font-size: 12px; font-weight: 700; cursor: pointer; }
      .ps-chip.on { color: var(--purple); border-color: var(--purple); background: var(--purple-dim); }
      .ps-curves { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 14px; }
      .ps-curve { padding: 12px; border-radius: 12px; border: 1px solid var(--panel-border); background: var(--panel); }
      .ps-curve-head { display: flex; justify-content: space-between; gap: 8px; align-items: baseline; }
      .ps-curve-name { font-size: 12.5px; font-weight: 800; color: var(--text); }
      .ps-curve-end { font-size: 14px; font-weight: 800; }
      .ps-curve-svg { width: 100%; height: auto; display: block; margin-top: 6px; cursor: crosshair; }
      .ps-zero { stroke: var(--panel-border-hover); stroke-width: 1; }
      .ps-line { fill: none; stroke: var(--purple); stroke-width: 2; stroke-linejoin: round; stroke-linecap: round; }
      .ps-cross { stroke: var(--text-faint); stroke-width: 1; }
      .ps-dot { fill: var(--purple); stroke: var(--panel); stroke-width: 2; }
      .ps-tick { font-size: 9.5px; fill: var(--text-faint); font-variant-numeric: tabular-nums; }
      .ps-curve-tip { min-height: 18px; margin-top: 4px; font-size: 11.5px; color: var(--text-muted); }
      .ps-list { margin: 0; padding-left: 18px; display: flex; flex-direction: column; gap: 10px; font-size: 13px; line-height: 1.6;
                 color: var(--text-muted); }
      .ps-list b { color: var(--text); }
      .ps-list code { font-size: 12px; background: var(--canvas-soft); padding: 1px 5px; border-radius: 4px; }
      @media (max-width: 720px) {
        .pd-detail-grid { grid-template-columns: minmax(0, 1fr); }
      }
      @media (max-width: 640px) {
        .ps-banner { flex-direction: column; }
        .ps-rule { grid-template-columns: 1fr; gap: 2px; }
      }
    `}</style>
  );
}
