"use client";

// Telegram signals, Option buying tab: which channels are on the real-money desk of Telegram Live Trading Indian Option (2 Jan 2027, the
// owner's ask: the Live trading filters of the Crypto and Gold tabs on the Indian market too). That desk has its own list, so a channel is
// not added here: its line only says that it is there, ON or OFF, and opens the desk. Read only.
import { useEffect, useState } from "react";
import { fetchSummary } from "../../lib/telegramLive";

export type IndianDesk = Map<string, { on: boolean; lots: number }>;
const EVERY_MS = 120_000;

/** The desk's channels, or null while loading, off, or on a server without the desk. A failed read keeps the last answer. */
export function useIndianDesk(enabled: boolean): IndianDesk | null {
  const [desk, setDesk] = useState<IndianDesk | null>(null);
  useEffect(() => {
    if (!enabled) return;
    let live = true;
    const read = () => {
      if (document.hidden) return;
      fetchSummary().then((s) => { if (live && Array.isArray(s?.channels)) setDesk(new Map(s.channels.map((c) => [c.channel, { on: c.on, lots: c.lots }]))); }).catch(() => undefined);
    };
    read();
    const t = window.setInterval(read, EVERY_MS);
    return () => { live = false; window.clearInterval(t); };
  }, [enabled]);
  return enabled ? desk : null;
}

/** Under the channel's name; nothing for a channel that is not on the desk. */
export function IndianDeskTag({ at }: { at?: { on: boolean; lots: number } }) {
  if (!at) return null;
  return (
    <a href="/telegram-live-trading" title="Open Telegram Live Trading Indian Option: its switch and its lots are there"
      style={{ display: "inline-flex", marginTop: 6, padding: "2px 10px", borderRadius: 999, fontSize: 12, fontWeight: 700, textDecoration: "none", whiteSpace: "nowrap",
        border: `1px solid ${at.on ? "var(--gain)" : "var(--panel-border)"}`, background: at.on ? "var(--gain-dim)" : "transparent", color: at.on ? "var(--gain)" : "var(--text-muted)" }}>
      {`Live trading · ${at.on ? "ON" : "OFF"} · ${at.lots} lot${at.lots === 1 ? "" : "s"}`}
    </a>
  );
}
