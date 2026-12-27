"use client";

// Premium stock trade calls: the look. Only theme tokens (globals.css), so light and dark both follow the app.

export default function Styles() {
  return (
    <style jsx global>{`
      .psc { display: flex; flex-direction: column; gap: 18px; min-width: 0; color: var(--text); --psc-up-on: color-mix(in srgb, var(--chart-up) 42%, var(--chrome-strong)); --psc-down-on: color-mix(in srgb, var(--chart-down) 42%, var(--chrome-strong)); }
      .psc h2, .psc h3, .psc p, .psc dl, .psc dd, .psc ul, .psc ol { margin: 0; }
      .psc .psc-up { color: var(--gain); }
      .psc .psc-down { color: var(--loss); }
      .psc-dim { color: var(--text-muted); }
      .psc-i { width: 1em; height: 1em; flex: none; }
      .psc a:focus-visible, .psc button:focus-visible, .psc input:focus-visible, .psc select:focus-visible, .psc summary:focus-visible, .psc svg:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
      .psc-top-tabs { display: flex; flex-wrap: wrap; gap: 8px; }
      .psc-top-tabs a { display: inline-flex; align-items: center; justify-content: center; min-height: 46px; padding: 9px 22px; border-radius: 13px; border: 1px solid var(--panel-border); background: var(--panel); color: var(--text-muted); font-size: 15px; font-weight: 700; line-height: 1.25; text-align: center; text-decoration: none; box-shadow: var(--shadow-sm); }
      .psc-top-tabs a:hover { color: var(--text); border-color: var(--panel-border-hover); }
      .psc-top-tabs a[aria-current="page"] { background: var(--brand-solid); border-color: var(--brand-solid); color: var(--on-brand); }
      .psc-notice { display: flex; flex-wrap: wrap; gap: 4px 18px; padding: 10px 16px; border-radius: 12px; border: 1px solid var(--warn-border); background: var(--warn-dim); font-size: 13px; line-height: 1.5; }
      .psc-notice b { color: var(--warn); letter-spacing: 0.05em; }
      .psc-gate { align-self: center; width: min(440px, 100%); margin: 24px 0 60px; padding: 32px; display: flex; flex-direction: column; gap: 12px; border-radius: 20px; border: 1px solid var(--panel-border); background: var(--panel); box-shadow: var(--shadow-md); }
      .psc-gate > .psc-i { width: 34px; height: 34px; color: var(--accent); }
      .psc-gate h2 { font-family: var(--font-display); font-size: 22px; font-weight: 800; }
      .psc-gate p { font-size: 14px; line-height: 1.55; color: var(--text-muted); }
      .psc-gate p.psc-down { min-height: 1.5em; color: var(--loss); }
      .psc-gate label { font-size: 13px; font-weight: 700; }
      .psc-gate input { height: 46px; padding: 0 14px; border-radius: 12px; border: 1px solid var(--panel-border); background: var(--canvas-soft); color: var(--text); font: inherit; font-size: 16px; }
      .psc-gate .psc-btn { justify-content: center; min-height: 46px; }
      .psc-note { padding: 10px 16px; border-radius: 12px; border: 1px solid var(--brand-border); background: var(--brand-dim); font-size: 13.5px; line-height: 1.5; }

      .psc-hero { display: grid; grid-template-columns: minmax(0, 1.08fr) minmax(0, 1fr); gap: 28px; padding: 30px; border-radius: 22px; color: var(--chrome-strong); box-shadow: var(--shadow-md);
                  background: radial-gradient(90% 130% at 0% 0%, rgba(var(--accent-rgb), 0.24), transparent 46%), var(--brand-gradient); }
      .psc-hero-l { display: flex; flex-direction: column; gap: 14px; justify-content: center; min-width: 0; }
      .psc-eyebrow { font-size: 12.5px; font-weight: 700; color: var(--chrome-text); }
      .psc-hero h2 { font-family: var(--font-display); font-size: clamp(26px, 2.9vw, 40px); line-height: 1.12; font-weight: 800; letter-spacing: -0.02em; text-wrap: balance; }
      .psc-lead { font-size: 15px; line-height: 1.6; color: var(--chrome-text); max-width: 56ch; }
      .psc-when { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; font-size: 13px; color: var(--chrome-text); }
      .psc-when b { color: var(--chrome-strong); }
      .psc-find { position: relative; max-width: 520px; }
      .psc-find > .psc-i { position: absolute; left: 16px; top: 15px; width: 18px; height: 18px; color: var(--chrome-text); pointer-events: none; }
      .psc-find input { width: 100%; height: 48px; padding: 0 16px 0 44px; border-radius: 14px; border: 1px solid var(--chrome-border); background: var(--chrome-hover); color: var(--chrome-strong); font: inherit; font-size: 15px; }
      .psc-find input::placeholder { color: var(--chrome-text); opacity: 1; }
      .psc-find input:hover { border-color: var(--chrome-faint); }
      .psc-hits { position: absolute; z-index: 20; left: 0; right: 0; top: 54px; padding: 6px; border-radius: 14px; background: var(--panel); color: var(--text); border: 1px solid var(--panel-border); box-shadow: var(--shadow-lg); max-height: 420px; overflow-y: auto; }
      .psc-hits p { padding: 12px; font-size: 13.5px; color: var(--text-muted); }
      .psc-hits a { display: flex; align-items: center; gap: 10px; padding: 8px 10px; border-radius: 10px; color: var(--text); text-decoration: none; }
      .psc-hits a:hover { background: var(--canvas-soft); }
      .psc-hits a > span:nth-child(2) { flex: 1; min-width: 0; }
      .psc-hits b, .psc-hits small { display: block; }
      .psc-hits small { font-size: 12px; color: var(--text-muted); }

      .psc-score { display: flex; flex-direction: column; gap: 12px; padding: 20px; border-radius: 18px; border: 1px solid var(--chrome-border); background: var(--chrome-hover); min-width: 0; }
      .psc-score-head { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px; }
      .psc-score h3 { font-size: 15px; }
      .psc-score .up { color: var(--psc-up-on); }
      .psc-score .down { color: var(--psc-down-on); }
      .psc-total { display: flex; flex-wrap: wrap; align-items: baseline; gap: 4px 12px; }
      .psc-total b { font-size: 38px; line-height: 1.05; font-weight: 800; letter-spacing: -0.02em; font-variant-numeric: tabular-nums; }
      .psc-total span, .psc-vs, .psc-fine { font-size: 13px; color: var(--chrome-text); line-height: 1.5; }
      .psc-kpis { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
      .psc-kpis > div { padding: 12px 14px; border-radius: 13px; background: rgba(0, 0, 0, 0.18); border: 1px solid var(--chrome-border); min-width: 0; }
      .psc-kpis span, .psc-kpis small { display: block; font-size: 12px; color: var(--chrome-text); }
      .psc-kpis b { display: block; margin: 3px 0 2px; font-size: 22px; line-height: 1.15; font-variant-numeric: tabular-nums; }
      .psc-none { padding: 26px 0; font-size: 15px; line-height: 1.6; color: var(--chrome-text); }
      .psc-none b { color: var(--chrome-strong); }

      .psc-seg { display: inline-flex; flex-wrap: wrap; gap: 3px; padding: 3px; border-radius: 12px; border: 1px solid var(--panel-border); background: var(--canvas-soft); }
      .psc-seg button { display: inline-flex; align-items: center; gap: 7px; min-height: 34px; padding: 6px 13px; border: 0; border-radius: 9px; background: transparent; color: var(--text-muted); font: inherit; font-size: 13px; font-weight: 700; cursor: pointer; }
      .psc-seg button:hover { color: var(--text); }
      .psc-seg button[aria-pressed="true"] { background: var(--panel); color: var(--text); box-shadow: inset 0 0 0 1px var(--brand-border), var(--shadow-sm); }
      .psc-seg i, .psc-tabs i { font-style: normal; font-size: 12px; font-weight: 700; padding: 1px 7px; border-radius: 999px; background: var(--brand-dim); color: var(--brand); font-variant-numeric: tabular-nums; }
      .psc-seg.main button { font-size: 14px; padding: 8px 16px; }
      .psc-seg.main button[aria-pressed="true"] { background: var(--brand-solid); color: var(--on-brand); }
      .psc-seg.main button[aria-pressed="true"] i { background: var(--chrome-hover); color: var(--on-brand); }
      .psc-seg.icons button { padding: 6px 9px; font-size: 17px; }
      .psc-score .psc-seg { background: transparent; border-color: var(--chrome-border); }
      .psc-score .psc-seg button { color: var(--chrome-text); min-height: 30px; padding: 4px 10px; font-size: 12.5px; }
      .psc-score .psc-seg button:hover { color: var(--chrome-strong); }
      .psc-score .psc-seg button[aria-pressed="true"] { background: var(--chrome-strong); color: var(--brand-deep, var(--chrome)); }

      .psc-latest { overflow: hidden; border-radius: 14px; border: 1px solid var(--panel-border); background: var(--panel); box-shadow: var(--shadow-sm); }
      .psc-latest-in { display: flex; width: max-content; animation: psc-move 90s linear infinite; }
      .psc-latest:hover .psc-latest-in, .psc-latest:focus-within .psc-latest-in { animation-play-state: paused; }
      .psc-latest-row { display: flex; }
      .psc-latest a { display: inline-flex; align-items: center; gap: 10px; padding: 11px 20px; border-right: 1px solid var(--panel-border); color: var(--text-muted); text-decoration: none; font-size: 13px; white-space: nowrap; }
      .psc-latest a:hover { background: var(--canvas-soft); color: var(--text); }
      .psc-latest b { color: var(--text); }
      .psc-tag { padding: 3px 9px; border-radius: 7px; font-size: 12px; font-weight: 700; }
      .psc-tag.win { background: var(--gain-dim); color: var(--gain); }
      .psc-tag.loss { background: var(--loss-dim); color: var(--loss); }
      @keyframes psc-move { to { transform: translateX(-50%); } }
      @media (prefers-reduced-motion: reduce) {
        .psc-latest { overflow-x: auto; }
        .psc-latest-in { animation: none; }
        .psc-latest-row[aria-hidden] { display: none; }
      }

      .psc-new, .psc-all { display: flex; flex-direction: column; gap: 14px; scroll-margin-top: 16px; }
      .psc-h { display: flex; flex-wrap: wrap; align-items: baseline; gap: 4px 14px; }
      .psc-h h2 { font-family: var(--font-display); font-size: 22px; font-weight: 800; letter-spacing: -0.01em; }
      .psc-h p { font-size: 13.5px; color: var(--text-muted); line-height: 1.5; }
      .psc-filter { display: flex; flex-direction: column; gap: 12px; padding: 14px; border-radius: 18px; border: 1px solid var(--panel-border); background: var(--panel); box-shadow: var(--shadow-sm); }
      .psc-filter-1, .psc-filter-2 { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; }
      .psc-filter-1 > .psc-seg:last-child { margin-left: auto; }
      .psc-search { position: relative; flex: 1 1 220px; max-width: 340px; }
      .psc-search .psc-i { position: absolute; left: 12px; top: 11px; width: 16px; height: 16px; color: var(--text-muted); pointer-events: none; }
      .psc-search input { width: 100%; padding-left: 36px !important; }
      .psc-search input, .psc-date input, .psc-date select { height: 38px; padding: 0 10px; border-radius: 10px; border: 1px solid var(--panel-border); background: var(--canvas-soft); color: var(--text); font: inherit; font-size: 13.5px; }
      .psc-search input:hover, .psc-date input:hover, .psc-date select:hover { border-color: var(--panel-border-hover); }
      .psc-date { display: inline-flex; align-items: center; gap: 7px; font-size: 13px; color: var(--text-muted); white-space: nowrap; }
      .psc-count { margin-left: auto; font-size: 13.5px; font-weight: 700; white-space: nowrap; }
      .psc-btn { display: inline-flex; align-items: center; gap: 7px; min-height: 38px; padding: 7px 14px; border-radius: 10px; border: 1px solid var(--panel-border); background: var(--panel); color: var(--text); font: inherit; font-size: 13.5px; font-weight: 700; cursor: pointer; white-space: nowrap; }
      .psc-btn:hover:not(:disabled) { border-color: var(--panel-border-hover); background: var(--canvas-soft); }
      .psc-btn:disabled { opacity: 0.45; cursor: default; }
      .psc-tabs { display: flex; flex-wrap: wrap; gap: 6px 26px; border-bottom: 1px solid var(--panel-border); }
      .psc-tabs button { display: inline-flex; align-items: center; gap: 8px; min-height: 42px; padding: 8px 2px; border: 0; border-bottom: 3px solid transparent; margin-bottom: -1px; background: none; color: var(--text-muted); font: inherit; font-size: 14.5px; font-weight: 700; cursor: pointer; }
      .psc-tabs button:hover { color: var(--text); }
      .psc-tabs button[aria-pressed="true"] { color: var(--text); border-bottom-color: var(--action); }

      .psc-cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(330px, 100%), 1fr)); gap: 16px; }
      .psc-cards.fit { grid-template-columns: repeat(auto-fit, minmax(min(330px, 100%), 1fr)); }
      .psc-card { display: flex; flex-direction: column; gap: 14px; padding: 18px; border-radius: 18px; border: 1px solid var(--panel-border); background: var(--panel); color: var(--text); text-decoration: none; box-shadow: var(--shadow-sm); transition: transform 0.16s ease, box-shadow 0.16s ease, border-color 0.16s ease; min-width: 0; }
      .psc-card:hover { transform: translateY(-3px); border-color: var(--panel-border-hover); box-shadow: var(--shadow-md); }
      .psc-chips { display: flex; flex-wrap: wrap; gap: 7px; align-items: center; }
      .psc-chip { padding: 5px 11px; border-radius: 999px; background: var(--canvas-soft); border: 1px solid var(--panel-border); font-size: 12px; font-weight: 700; color: var(--text-muted); white-space: nowrap; }
      .psc-chip-back { border-style: dashed; }
      .psc-chip-live { color: var(--gain); }
      .psc-act { display: inline-flex; align-items: center; gap: 5px; padding: 5px 11px; border-radius: 999px; font-size: 12px; font-weight: 800; white-space: nowrap; }
      .psc-act.big { font-size: 14px; padding: 7px 15px; }
      .psc-act-buy { background: var(--gain-solid); color: var(--on-brand); }
      .psc-act-hold { background: var(--brand-dim); color: var(--brand); }
      .psc-act-part { background: var(--warn-dim); color: var(--warn); box-shadow: inset 0 0 0 1px var(--warn-border); }
      .psc-act-win { background: var(--gain-dim); color: var(--gain); }
      .psc-act-loss { background: var(--loss-dim); color: var(--loss); }
      .psc-act-flat { background: var(--canvas-soft); color: var(--text-muted); }
      .psc-card-mid { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; }
      .psc-card-who { min-width: 0; }
      .psc-card-who h3 { font-size: 19px; line-height: 1.25; font-weight: 800; letter-spacing: -0.01em; overflow-wrap: anywhere; }
      .psc-card-who .name { font-size: 12.5px; color: var(--text-muted); overflow: hidden; text-overflow: ellipsis; display: -webkit-box; -webkit-line-clamp: 1; -webkit-box-orient: vertical; }
      .psc-card-who .price { margin-top: 5px; font-size: 13.5px; font-variant-numeric: tabular-nums; }
      .psc-card-who .price b { font-size: 16px; margin-right: 4px; }
      .psc-box { flex: none; min-width: 104px; padding: 9px 13px; border-radius: 13px; text-align: center; border: 1px solid var(--panel-border); background: var(--canvas-soft); font-variant-numeric: tabular-nums; }
      .psc-box small, .psc-box span { display: block; font-size: 12px; color: var(--text-muted); }
      .psc-box b { display: block; font-size: 22px; line-height: 1.25; letter-spacing: -0.01em; }
      .psc-box.up { background: var(--gain-dim); border-color: rgba(var(--gain-rgb), 0.3); }
      .psc-box.up b { color: var(--gain); }
      .psc-box.down { background: var(--loss-dim); border-color: rgba(var(--loss-rgb), 0.3); }
      .psc-box.down b { color: var(--loss); }
      .psc-card dl { display: grid; grid-template-columns: 1.4fr 1fr 1fr; border-radius: 12px; border: 1px solid var(--panel-border); background: var(--panel-tint); }
      .psc-card dl.even { grid-template-columns: repeat(3, 1fr); }
      .psc-card.sale dl { grid-template-columns: 1fr 1fr; }
      .psc-card dl > div { padding: 9px 4px; text-align: center; min-width: 0; }
      .psc-card dl > div + div { border-left: 1px solid var(--panel-border); }
      .psc-card dt { font-size: 11.5px; color: var(--text-muted); }
      .psc-card dd { font-size: 13px; font-weight: 700; margin-top: 2px; font-variant-numeric: tabular-nums; white-space: nowrap; letter-spacing: -0.01em; }
      .psc-card-end { display: flex; justify-content: space-between; gap: 10px; margin-top: auto; font-size: 12.5px; color: var(--text-muted); }
      .psc-card-end b { white-space: nowrap; }

      .psc-track-bar { position: relative; height: 10px; border-radius: 999px; background: var(--canvas-edge); }
      .psc-track-bar > span { position: absolute; top: 0; bottom: 0; }
      .psc-track-risk { background: var(--loss-dim); border-radius: 999px 0 0 999px; }
      .psc-track-fill.up { background: var(--chart-up); }
      .psc-track-fill.down { background: var(--chart-down); }
      .psc-track-range { background: var(--brand-solid); min-width: 4px; }
      .psc-track .psc-track-stop { top: -4px; bottom: -4px; width: 4px; margin-left: -2px; border-radius: 3px; background: var(--chart-down); box-shadow: 0 0 0 2px var(--panel); }
      .psc-track .psc-track-goal { top: -3px; bottom: auto; width: 16px; height: 16px; margin-left: -8px; border-radius: 50%; background: var(--panel); border: 2.5px solid var(--chart-axis); display: grid; place-items: center; font-size: 10px; }
      .psc-track .psc-track-goal.hit { background: var(--chart-up); border-color: var(--chart-up); color: var(--on-brand); }
      .psc-track .psc-track-now { top: -5px; bottom: auto; width: 20px; height: 20px; margin-left: -10px; border-radius: 50%; background: var(--panel); border: 5px solid var(--chart-up); box-shadow: 0 0 0 2px var(--panel), var(--shadow-sm); }
      .psc-track .psc-track-now.down { border-color: var(--chart-down); }
      .psc-track .psc-track-now.flat { border-color: var(--chart-s1); }
      .psc-card:not(.wide) .psc-track { padding: 6px 8px; }
      .psc-card:not(.wide) .psc-track .psc-track-bar { height: 7px; }
      .psc-card:not(.wide) .psc-track .psc-track-goal { top: -3px; width: 13px; height: 13px; margin-left: -6.5px; border-width: 2px; font-size: 8px; }
      .psc-card:not(.wide) .psc-track .psc-track-now { top: -4.5px; width: 16px; height: 16px; margin-left: -8px; border-width: 4px; }
      .psc-track.big { padding: 6px 4px 2px; }
      .psc-track.big .psc-track-bar { height: 12px; margin: 10px 0 14px; }
      .psc-track.big .psc-track-goal { top: -4px; width: 20px; height: 20px; margin-left: -10px; font-size: 12px; }
      .psc-track.big .psc-track-now { top: -6px; width: 24px; height: 24px; margin-left: -12px; border-width: 6px; }
      .psc-track-row { position: relative; height: 36px; font-variant-numeric: tabular-nums; }
      .psc-track-row > span { position: absolute; transform: translateX(-50%); text-align: center; white-space: nowrap; }
      .psc-track-row small, .psc-track-row b { display: block; }
      .psc-track-row small { font-size: 11.5px; color: var(--text-muted); }
      .psc-track-row b { font-size: 13.5px; }
      .psc-track-row .hit b, .psc-track-row .hit small, .psc-track-row .now.up b { color: var(--gain); }
      .psc-track-row .stop b, .psc-track-row .now.down b { color: var(--loss); }

      .psc-call { display: flex; flex-direction: column; gap: 16px; min-width: 0; }
      .psc-callbar { display: flex; align-items: center; justify-content: space-between; font-size: 13px; }
      .psc-top { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 20px 32px; padding: 22px 24px; border-radius: 20px; border: 1px solid var(--panel-border); background: var(--panel); box-shadow: var(--shadow-sm); }
      .psc-who { display: flex; gap: 16px; align-items: flex-start; min-width: 0; }
      .psc-who h2 { font-family: var(--font-display); font-size: 30px; line-height: 1.1; font-weight: 800; letter-spacing: -0.02em; overflow-wrap: anywhere; }
      .psc-who p { margin: 4px 0 12px; font-size: 14px; color: var(--text-muted); }
      .psc-mark { flex: none; display: grid; place-items: center; width: 34px; height: 34px; border-radius: 10px; background: var(--brand-gradient); color: var(--chrome-strong); font-size: 13px; font-weight: 800; }
      .psc-who .psc-mark { width: 54px; height: 54px; border-radius: 15px; font-size: 19px; }
      .psc-nums { display: flex; flex-wrap: wrap; gap: 14px 34px; font-variant-numeric: tabular-nums; }
      .psc-nums small, .psc-nums span { display: block; font-size: 12.5px; color: var(--text-muted); }
      .psc-nums b { display: block; font-size: 27px; line-height: 1.25; letter-spacing: -0.02em; }
      .psc-nums span span { display: inline; }
      .psc-nums .psc-up { color: var(--gain); }
      .psc-nums .psc-down { color: var(--loss); }
      .psc-pad { padding: 18px 20px; min-width: 0; }
      .psc-facts { display: grid; grid-template-columns: repeat(auto-fill, minmax(170px, 1fr)); overflow: hidden; border-top: 1px solid var(--panel-border); }
      .psc-facts > div { padding: 13px 20px; box-shadow: 1px 1px 0 0 var(--panel-border); }
      .psc-facts dt { font-size: 12.5px; color: var(--text-muted); }
      .psc-facts dd { font-size: 15px; font-weight: 700; margin-top: 3px; font-variant-numeric: tabular-nums; }
      .psc-facts small { display: block; font-size: 12px; font-weight: 400; color: var(--text-muted); margin-top: 1px; }
      .psc-held { border-top: 1px solid var(--panel-border); }
      .psc-held > div:first-child { display: flex; justify-content: space-between; font-size: 13.5px; margin-bottom: 8px; }
      .psc-meter { height: 10px; border-radius: 999px; background: var(--canvas-edge); overflow: hidden; }
      .psc-meter span { display: block; height: 100%; border-radius: 999px; background: var(--chart-s1); }
      .psc-two { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(420px, 100%), 1fr)); gap: 16px; align-items: start; }
      .psc-why { padding: 16px 22px 14px 38px; font-size: 14px; line-height: 1.6; }
      .psc-why li + li { margin-top: 7px; }
      .psc-foot { padding: 0 20px 16px; font-size: 12.5px; line-height: 1.6; color: var(--text-muted); }
      .psc-end { padding: 0 4px; }
      .psc-story { list-style: none; padding: 18px 20px 6px 34px; font-size: 14px; line-height: 1.5; }
      .psc-story li { position: relative; padding: 0 0 16px 18px; border-left: 2px solid var(--panel-border); }
      .psc-story li:last-child { border-left-color: transparent; }
      .psc-story li::before { content: ""; position: absolute; left: -7px; top: 4px; width: 12px; height: 12px; border-radius: 50%; background: var(--chart-neutral); box-shadow: 0 0 0 3px var(--panel); }
      .psc-story li.up::before { background: var(--chart-up); }
      .psc-story li.down::before { background: var(--chart-down); }
      .psc-story li.open::before { background: var(--panel); border: 3px solid var(--chart-s1); }
      .psc-story time { display: block; font-size: 12.5px; color: var(--text-muted); }
      .psc-story p { color: var(--text-muted); font-size: 13.5px; }

      .psc-chart { position: relative; min-width: 0; }
      .psc-chart svg { display: block; touch-action: pan-y; border-radius: 6px; font-family: var(--font-ui); }
      .psc-chart .grid { stroke: var(--chart-grid); }
      .psc-chart .tick, .psc-chart .zero { stroke: var(--chart-axis); }
      .psc-chart text { font-size: 11.5px; fill: var(--text-muted); font-variant-numeric: tabular-nums; }
      .psc-chart .up line { stroke: var(--chart-up); }
      .psc-chart .up rect { fill: var(--chart-up); }
      .psc-chart .down line { stroke: var(--chart-down); }
      .psc-chart .down rect { fill: var(--chart-down); }
      .psc-chart rect.range { fill: var(--chart-s1); opacity: 0.28; }
      .psc-chart line.goal { stroke: var(--chart-up); stroke-width: 1.5; }
      .psc-chart line.stop { stroke: var(--chart-down); stroke-width: 1.5; stroke-dasharray: 5 4; }
      .psc-chart line.stop.old { opacity: 0.35; }
      .psc-chart line.made { stroke: var(--chart-axis); stroke-dasharray: 2 3; }
      .psc-chart .made-text { font-weight: 700; }
      .psc-chart line.cross { stroke: var(--text-faint); }
      .psc-chart .closes { fill: none; stroke: var(--chart-s1); stroke-width: 2; stroke-linejoin: round; }
      .psc-chart circle.now { fill: var(--chart-s1); stroke: var(--panel); stroke-width: 2; }
      .psc-chart .level line { stroke: var(--chart-axis); }
      .psc-chart .level text { font-weight: 700; fill: var(--text); }
      .psc-chart .level tspan { font-weight: 400; }
      .psc-chart .mark path { fill: var(--chart-s1); stroke: var(--panel); stroke-width: 1.5; paint-order: stroke; }
      .psc-chart .mark.win path { fill: var(--chart-up); }
      .psc-chart .mark.loss path { fill: var(--chart-down); }
      .psc-chart .mark text { font-weight: 700; fill: var(--text); stroke: var(--panel); stroke-width: 3px; paint-order: stroke; }
      .psc-chart path.s1, .psc-chart path.s2 { fill: none; stroke-width: 2; stroke-linejoin: round; }
      .psc-chart path.s1 { stroke: var(--chart-s1); }
      .psc-chart path.s2 { stroke: var(--chart-s2); }
      .psc-chart circle.s1 { fill: var(--chart-s1); stroke: var(--panel); stroke-width: 2; }
      .psc-chart circle.s2 { fill: var(--chart-s2); stroke: var(--panel); stroke-width: 2; }
      .psc-chart .end { font-weight: 700; fill: var(--text); font-size: 13px; }
      .psc-chart .end .who { font-weight: 400; font-size: 11.5px; fill: var(--text-muted); }
      .psc-legend { display: flex; gap: 18px; font-size: 12.5px; color: var(--text-muted); margin-bottom: 6px; }
      .psc-legend span::before { content: ""; display: inline-block; width: 14px; height: 3px; border-radius: 2px; margin-right: 7px; vertical-align: 3px; background: var(--chart-s1); }
      .psc-legend .s2::before { background: var(--chart-s2); }
      .psc-tip { position: absolute; top: 34px; min-width: 150px; padding: 9px 12px; border-radius: 10px; background: var(--panel); border: 1px solid var(--panel-border-hover); box-shadow: var(--shadow-md); font-size: 12.5px; pointer-events: none; z-index: 3; font-variant-numeric: tabular-nums; }
      .psc-tip b { display: block; margin-bottom: 3px; }
      .psc-tip span { display: flex; justify-content: space-between; gap: 16px; color: var(--text-muted); }
      .psc-tip i { font-style: normal; font-weight: 700; color: var(--text); }
      .psc-tip i.psc-up { color: var(--gain); }
      .psc-tip i.psc-down { color: var(--loss); }
      .psc-wait { height: 300px; display: grid; place-items: center; color: var(--text-muted); border-radius: 12px; background: var(--canvas-soft); }
      .psc-more { border-top: 1px solid var(--panel-border); }
      .psc-more summary { padding: 12px 20px; font-size: 13.5px; font-weight: 700; cursor: pointer; color: var(--text-muted); }
      .psc-more summary:hover { color: var(--text); }

      .psc-scroll { overflow-x: auto; }
      .psc-tall { max-height: 420px; overflow-y: auto; }
      .psc-tall thead th { position: sticky; top: 0; background: var(--panel); z-index: 1; }
      .psc-t { width: 100%; border-collapse: collapse; font-size: 13.5px; }
      .psc-t th { text-align: left; font-size: 12.5px; color: var(--text-muted); padding: 11px 14px; border-bottom: 1px solid var(--panel-border); white-space: nowrap; font-weight: 700; }
      .psc-t td { padding: 10px 14px; border-bottom: 1px solid var(--panel-border); }
      .psc-t tbody tr:last-child td, .psc-t tbody tr:last-child th { border-bottom: 0; }
      .psc-t tbody tr:hover td { background: var(--panel-tint); }
      .psc-t .r { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
      .psc-t .n { white-space: nowrap; }
      .psc-t .r small { display: block; font-size: 12px; color: var(--text-muted); }
      .psc-t tfoot td, .psc-t tr.sum td { border-top: 1px solid var(--panel-border-hover); background: var(--canvas-soft); font-weight: 700; }
      .psc-td-who a { display: flex; align-items: center; gap: 10px; color: var(--text); text-decoration: none; min-width: 180px; }
      .psc-td-who a:hover b { text-decoration: underline; }
      .psc-td-who b, .psc-td-who small { display: block; }
      .psc-td-who small { font-size: 12px; color: var(--text-muted); max-width: 230px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
      .psc-link { color: var(--accent); font-weight: 700; }
      .psc-rules td, .psc-rules th { vertical-align: top; white-space: normal; min-width: 130px; line-height: 1.5; }
      .psc-rules tbody th { color: var(--text); }
      .psc-empty { padding: 34px 20px; text-align: center; font-size: 14.5px; line-height: 1.8; color: var(--text-muted); }
      .psc-pages { display: flex; align-items: center; justify-content: center; flex-wrap: wrap; gap: 14px; font-size: 13.5px; color: var(--text-muted); }
      .psc-loading { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 16px; }
      .psc-loading span { height: 220px; border-radius: 18px; background: var(--skeleton); animation: psc-wait 1.4s ease-in-out infinite; }
      @keyframes psc-wait { 50% { opacity: 0.55; } }

      @media (max-width: 1080px) {
        .psc-hero { grid-template-columns: 1fr; }
        .psc-filter-1 > .psc-seg:last-child { margin-left: 0; }
      }
      @media (max-width: 640px) {
        .psc { gap: 14px; }
        .psc-top-tabs { display: grid; grid-template-columns: 2fr 3fr; }
        .psc-top-tabs a { padding: 8px 12px; font-size: 14px; }
        .psc-hero { padding: 20px 16px; border-radius: 18px; gap: 20px; }
        .psc-score { padding: 15px; }
        .psc-total b { font-size: 32px; }
        .psc-filter { padding: 10px; }
        .psc-seg.main { display: grid; grid-template-columns: 1fr 1fr; width: 100%; }
        .psc-seg.main button { justify-content: center; padding: 9px 8px; font-size: 13.5px; }
        .psc-search { max-width: none; flex-basis: 100%; }
        .psc-date { flex: 1 1 45%; }
        .psc-date input, .psc-date select { flex: 1; min-width: 0; font-size: 16px; }
        .psc-search input, .psc-find input { font-size: 16px; }
        .psc-tabs { gap: 4px 18px; }
        .psc-top { padding: 16px; }
        .psc-who h2 { font-size: 24px; }
        .psc-who .psc-mark { width: 44px; height: 44px; font-size: 16px; }
        .psc-nums b { font-size: 22px; }
        .psc-pad { padding: 14px 12px; }
        .psc-facts { grid-template-columns: 1fr 1fr; }
        .psc-facts > div { padding: 11px 14px; }
        .psc-why { padding-right: 14px; }
        .psc-story { padding: 14px 12px 4px 24px; }
        .psc-t th, .psc-t td { padding: 9px 11px; }
      }
      @media (prefers-reduced-motion: reduce) {
        .psc-card, .psc-card:hover { transition: none; transform: none; }
        .psc-loading span { animation: none; }
      }
    `}</style>
  );
}
