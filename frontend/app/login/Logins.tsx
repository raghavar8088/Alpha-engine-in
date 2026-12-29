"use client";

// Who signed in and who tried (30 Dec 2026), from the server's own list. Only a signed-in device can read it.

import { useCallback, useEffect, useState } from "react";

type Row = { at: string; what: string; device?: string; from: string; with: string };
type List = { rows: Row[]; blocked: number; wrong: number; closed: boolean; own_device: boolean };

/** "2026-12-30 00:54:24", India time, as "30 Dec, 12:54 AM". */
function when(at: string): string {
  const time = new Date(`${at.replace(" ", "T")}+05:30`);
  return time
    .toLocaleString("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit", hour12: true, timeZone: "Asia/Kolkata" })
    .replace(/[ap]m$/i, (half) => half.toUpperCase());
}

/** What a browser says about itself, in a few words. */
function browser(text: string): string {
  if (!text.startsWith("Mozilla/") || text.includes("Headless")) return "A program, not a browser";
  const name = ["Edg", "OPR", "SamsungBrowser", "Firefox", "Chrome", "Safari"].find((n) => text.includes(`${n}/`)) ?? "Browser";
  const system = ["Android", "iPhone", "iPad", "Windows", "Mac OS", "Linux"].find((n) => text.includes(n));
  const plain = { Edg: "Edge", OPR: "Opera", SamsungBrowser: "Samsung browser" }[name] ?? name;
  return system ? `${plain} on ${system}` : plain;
}

export default function Logins({ onError }: { onError: (text: string) => void }) {
  const [list, setList] = useState<List | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const res = await fetch("/api/auth/log", { cache: "no-store" });
      if (res.ok) setList(await res.json());
    } catch {
      /* the rest of the page works without the list */
    }
  }, []);
  useEffect(() => {
    void load();
  }, [load]);

  async function open() {
    setBusy(true);
    const res = await fetch("/api/auth/open", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" }).catch(() => null);
    if (!res?.ok) onError("That did not work. Try again in a minute.");
    await load();
    setBusy(false);
  }

  if (!list) return null;
  return (
    <section className="si-logins">
      <h2>Logins and tries</h2>
      {list.wrong + list.blocked > 0 && (
        <>
          <p>
            Wrong answers from unknown devices: <b>{list.wrong}</b>. Blocked devices: <b>{list.blocked}</b>.
            {list.closed && " There were too many, so no new device can sign in now."}
          </p>
          {list.own_device && (
            <button className="si-plain" type="button" disabled={busy} onClick={open}>Let blocked devices try again</button>
          )}
        </>
      )}
      <ul tabIndex={0} aria-label="Logins and tries, newest first">
        {list.rows.map((row, i) => (
          <li key={i}>
            <b data-kind={/wrong|blocked|closed|refused/.test(row.what) ? "bad" : row.what === "signed in" ? "good" : undefined}>
              {row.what.charAt(0).toUpperCase() + row.what.slice(1)}
            </b>
            <time>{when(row.at)}</time>
            <span>{row.device || browser(row.with)}, {row.from.split(" ").pop()}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}
