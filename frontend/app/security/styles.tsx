"use client";

// Security: the look. The cards, fields and buttons are those of the sign-in form (app/login/styles.tsx).

export default function Styles() {
  return (
    <style jsx global>{`
      .sec, .sec > div { display: grid; grid-template-columns: minmax(0, 1fr); gap: 20px; align-items: start; }
      .sec { padding-bottom: 40px; }
      .sec > div:empty { display: none; }
      .sec .si-card { width: 100%; padding: 22px 24px 24px; border-radius: 16px; box-shadow: none; }
      .sec .si-plain { justify-self: start; }
      .sec form .si-plain { align-self: flex-start; }
      .sec-alarm { margin: 0 0 20px; padding: 12px 16px; border: 1px solid var(--loss); border-radius: 12px; background: var(--panel); font-size: 14.5px; font-weight: 700; color: var(--loss); }
      .sec-list { max-height: 460px; margin: 14px 0 0; padding: 0; overflow-y: auto; list-style: none; border: 1px solid var(--panel-border); border-radius: 12px; }
      .sec-list li { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 2px 12px; padding: 10px 14px; font-size: 14px; border-bottom: 1px solid var(--panel-border); }
      .sec-list li:last-child { border-bottom: 0; }
      .sec-list b[data-kind="bad"], .sec-list .sec-odd { color: var(--loss); }
      .sec-list b[data-kind="good"] { color: var(--gain); }
      .sec-list time { color: var(--text-muted); white-space: nowrap; }
      .sec-list span { flex-basis: 100%; font-size: 13px; color: var(--text-muted); overflow-wrap: anywhere; }
      .sec-list .sec-odd { font-weight: 700; }
      .sec-code { margin-top: 16px; padding: 14px 16px 16px; border: 1px solid var(--panel-border-hover); border-radius: 12px; background: var(--canvas-soft); }
      .sec-code p:first-child { margin-top: 0; }
      .sec-code output { display: block; margin-top: 10px; font-size: 32px; font-weight: 800; letter-spacing: 0.06em; font-variant-numeric: tabular-nums; }
      .sec-out { display: flex; flex-wrap: wrap; gap: 0 10px; }
      .sec-out .sec-all { border-color: var(--loss); color: var(--loss); }
      @media (min-width: 1100px) { .sec { grid-template-columns: repeat(2, minmax(0, 1fr)); } .sec > div:empty + div { grid-column: 1 / -1; } }
      @media (max-width: 520px) { .sec .si-card { padding: 20px 16px; } }
    `}</style>
  );
}
