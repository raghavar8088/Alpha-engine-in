"use client";

// Sign in: the look. Only theme tokens (globals.css), so light and dark both follow the app.

export default function Styles() {
  return (
    <style jsx global>{`
      .si { min-height: calc(100vh - 64px); min-height: calc(100dvh - 64px); display: grid; grid-template-columns: minmax(0, 1fr); place-items: center; padding-bottom: 32px; }
      .si-card { width: min(420px, 100%); padding: 32px; border: 1px solid var(--panel-border); border-radius: 20px; background: var(--panel); color: var(--text); box-shadow: var(--shadow-lg); }
      .si-card h1 { margin: 0; font-size: 24px; font-weight: 800; }
      .si-card h2 { margin: 0; font-size: 16px; font-weight: 800; }
      .si-card p { margin: 8px 0 0; font-size: 14.5px; line-height: 1.5; color: var(--text-muted); }
      .si-card form { display: flex; flex-direction: column; }
      .si-brand { display: flex; align-items: center; gap: 12px; margin-bottom: 28px; font-family: var(--font-display); font-size: 18px; font-weight: 800; }
      .si-brand span { width: 40px; height: 40px; border-radius: 12px; display: grid; place-items: center; background: var(--action-gradient); color: var(--on-accent); }
      .si-brand svg { width: 20px; height: 20px; }
      .si-field { margin-top: 18px; }
      .si-field label { display: block; margin-bottom: 6px; font-size: 13.5px; font-weight: 700; }
      .si-input { display: flex; align-items: center; border: 1px solid var(--panel-border-hover); border-radius: 12px; background: var(--panel); }
      .si-input:focus-within { border-color: var(--brand); box-shadow: 0 0 0 3px var(--brand-dim); }
      .si-input input { flex: 1; min-width: 0; height: 48px; padding: 0 14px; border: 0; background: none; font-size: 16px; }
      .si-input input:focus-visible { outline: none; }
      .si-input button { height: 40px; margin-right: 4px; padding: 0 12px; border: 0; border-radius: 9px; background: none; font-size: 13.5px; font-weight: 700; color: var(--text-muted); }
      .si-input button:hover { color: var(--text); background: var(--canvas-soft); }
      .si-card .si-error { margin-top: 12px; font-weight: 700; color: var(--loss); }
      .si-card .si-done { margin-top: 12px; font-weight: 700; color: var(--gain); }
      .si-go { display: grid; place-items: center; width: 100%; min-height: 50px; margin-top: 20px; border: 0; border-radius: 12px; background: var(--brand-solid); color: var(--on-brand); font-size: 16px; font-weight: 700; text-decoration: none; }
      .si-go:hover:not(:disabled) { background: color-mix(in srgb, var(--brand-solid) 88%, var(--on-brand)); }
      .si-go:disabled { opacity: 0.55; cursor: default; }
      .si-plain { min-height: 44px; margin-top: 16px; padding: 0 16px; border: 1px solid var(--panel-border-hover); border-radius: 12px; background: var(--panel); font-size: 14.5px; font-weight: 700; }
      .si-plain:hover:not(:disabled) { background: var(--canvas-soft); }
      .si-plain:disabled { opacity: 0.55; cursor: default; }
      .si-logins { margin-top: 28px; padding-top: 24px; border-top: 1px solid var(--panel-border); }
      .si-logins ul { max-height: 340px; margin: 14px 0 0; padding: 0; overflow-y: auto; list-style: none; border: 1px solid var(--panel-border); border-radius: 12px; }
      .si-logins li { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 2px 12px; padding: 10px 14px; font-size: 14px; border-bottom: 1px solid var(--panel-border); }
      .si-logins li:last-child { border-bottom: 0; }
      .si-logins li b[data-kind="bad"] { color: var(--loss); }
      .si-logins li b[data-kind="good"] { color: var(--gain); }
      .si-logins li time { color: var(--text-muted); white-space: nowrap; }
      .si-logins li span { flex-basis: 100%; font-size: 13px; color: var(--text-muted); overflow-wrap: anywhere; }
      .si-code { margin-top: 16px; padding: 14px 16px 16px; border: 1px solid var(--panel-border-hover); border-radius: 12px; background: var(--canvas-soft); }
      .si-code p:first-child { margin-top: 0; }
      .si-code output { display: block; margin-top: 10px; font-size: 32px; font-weight: 800; letter-spacing: 0.06em; font-variant-numeric: tabular-nums; }
      .si-change { margin-top: 28px; padding-top: 24px; border-top: 1px solid var(--panel-border); }
      .si-out { display: flex; flex-wrap: wrap; gap: 0 10px; margin-top: 28px; padding-top: 8px; border-top: 1px solid var(--panel-border); }
      .si-out button { flex: 1 1 auto; white-space: nowrap; }
      .si-hidden { position: absolute; width: 1px; height: 1px; opacity: 0; pointer-events: none; }
      @media (max-width: 900px) { .si { min-height: calc(100vh - 72px); min-height: calc(100dvh - 72px); } }
      @media (max-width: 520px) { .si-card { padding: 24px 20px; } }
    `}</style>
  );
}
