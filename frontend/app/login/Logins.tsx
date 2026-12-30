"use client";

// Who signed in and who tried (30 Dec 2026), from the server's own list. Only a signed-in device can read it. One of the
// owner's own devices can also make the code that lets a new device in.

import { useCallback, useEffect, useState } from "react";

type Row = { at: string; what: string; device?: string; from: string; with: string };
type List = { rows: Row[]; blocked: number; closed: boolean; codes?: boolean; own_device: boolean };

const CODE_LASTS = 10 * 60 * 1000;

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

export default function Logins() {
  const [list, setList] = useState<List | null>(null);
  const [code, setCode] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);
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

  useEffect(() => {
    if (!code) return;
    const end = setTimeout(() => setCode(null), CODE_LASTS);
    return () => clearTimeout(end);
  }, [code]);

  async function invite() {
    setBusy(true);
    const res = await fetch("/api/auth/invite", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" }).catch(() => null);
    const answer = res?.ok ? await res.json().catch(() => null) : null;
    setCode(answer?.code ?? null);
    setFailed(!answer?.code);
    await load();
    setBusy(false);
  }

  if (!list) return null;
  return (
    <section className="si-logins">
      <h2>Logins and tries</h2>
      {list.closed && <p>No new device can sign in now. Your own devices are not affected.</p>}
      {list.blocked > 0 && <p>Blocked devices: <b>{list.blocked}</b>. A new code lets them try again.</p>}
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
      {code && (
        <div className="si-code" role="status">
          <p>Type this code on the new device within 10 minutes. It works once.</p>
          <output>{code}</output>
          <p>Never tell it to anybody.</p>
        </div>
      )}
      {failed && <p className="si-error" role="alert">That did not work. Try again in a minute.</p>}
      {list.own_device && list.codes && !code && (
        <button className="si-plain" type="button" disabled={busy} onClick={invite}>Sign in a new device</button>
      )}
    </section>
  );
}
