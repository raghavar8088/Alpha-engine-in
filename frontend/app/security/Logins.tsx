"use client";

// Who signed in and who tried (30 Dec 2026), from the server's own list, and the code that lets a new device in. Both are
// for the owner's own devices only.

import { useEffect, useState } from "react";
import { browser, moment, type Device, type Visit } from "./words";

type Row = { at: string; what: string; device?: string; from: string; with: string };
export type List = {
  rows: Row[];
  blocked: number;
  closed: boolean;
  codes?: boolean;
  own_device: boolean;
  devices?: Device[];
  visits?: Visit[];
  kept_since?: number | null;
};

const CODE_LASTS = 10 * 60 * 1000;

/** "2026-12-30 00:54:24", India time, as "30 Dec, 12:54 AM". */
const when = (at: string) => moment(Date.parse(`${at.replace(" ", "T")}+05:30`) / 1000);

export default function Logins({ list, reload }: { list: List; reload: () => Promise<void> }) {
  const [code, setCode] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState(false);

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
    await reload();
    setBusy(false);
  }

  return (
    <section className="si-card">
      <h2>Logins and tries</h2>
      {list.closed && <p>No new device can sign in now. Your own devices are not affected.</p>}
      {list.blocked > 0 && <p>Blocked devices: <b>{list.blocked}</b>. A new code lets them try again.</p>}
      <ul className="sec-list" tabIndex={0} aria-label="Logins and tries, newest first">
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
        <div className="sec-code" role="status">
          <p>Type this code on the new device within 10 minutes. It works once.</p>
          <output>{code}</output>
          <p>Never tell it to anybody.</p>
        </div>
      )}
      {failed && <p className="si-error" role="alert">That did not work. Try again in a minute.</p>}
      {list.codes && !code && (
        <button className="si-plain" type="button" disabled={busy} onClick={invite}>Sign in a new device</button>
      )}
    </section>
  );
}
