"use client";

// Security (30 Dec 2026): who uses the app, the code for a new device, the password, signing out. These stood on the
// sign-in page first; the owner wants them inside the app. The server gives the lists to the owner's own devices only.

import { FormEvent, useCallback, useEffect, useState } from "react";
import PageHeader from "@/components/PageHeader";
import PasswordField from "@/components/PasswordField";
import { send, type What } from "@/lib/signIn";
import SignInStyles from "../login/styles";
import Devices from "./Devices";
import Logins, { type List } from "./Logins";
import Styles from "./styles";

export default function SecurityPage() {
  const [list, setList] = useState<List | null>(null);
  const [missing, setMissing] = useState(false);
  const [reading, setReading] = useState(false);
  const [password, setPassword] = useState("");
  const [fresh, setFresh] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<{ at: What; text: string } | null>(null);
  const [done, setDone] = useState(false);

  const load = useCallback(async () => {
    setReading(true);
    const res = await fetch("/api/auth/log", { cache: "no-store" }).catch(() => null);
    const answer: List | null = res?.ok ? await res.json().catch(() => null) : null;
    if (answer) setList(answer);
    setMissing(!answer);
    setReading(false);
  }, []);
  useEffect(() => {
    void load();
  }, [load]);

  async function run(what: What, body: object, then: () => void) {
    setBusy(true);
    setError(null);
    setDone(false);
    const problem = await send(what, body);
    if (problem) setError({ at: what, text: problem });
    else then();
    setBusy(false);
  }

  function change(e: FormEvent) {
    e.preventDefault();
    void run("change", { password, new: fresh }, () => {
      setPassword("");
      setFresh("");
      setDone(true);
      void load();
    });
  }

  const out = (everywhere: boolean) => run("logout", { everywhere }, () => location.replace("/login"));
  const odd = list?.devices?.filter((one) => one.odd.length).length ?? 0;

  return (
    <div>
      <SignInStyles />
      <Styles />
      <PageHeader crumb="Security" title="Security" subtitle="Who uses the app, the code for a new device, the password and signing out." onRefresh={load} refreshing={reading} />
      {odd > 0 && (
        <p className="sec-alarm" role="alert">
          {odd === 1 ? "One device below is marked red." : `${odd} devices below are marked red.`} If that was not you, press “Sign out on all devices”.
        </p>
      )}
      {missing && <p className="sec-alarm" role="alert">The list of logins could not be read. Press Refresh to try again.</p>}
      <div className="sec">
        <div>
          {list?.own_device && list.devices && list.visits && <Devices devices={list.devices} visits={list.visits} since={list.kept_since ?? null} />}
          {list && !list.own_device && (
            <section className="si-card">
              <h2>Who uses the app</h2>
              <p>Only your own phone and laptop can see this. This device was let in with a code, so it cannot.</p>
            </section>
          )}
          {!list && !missing && <section className="si-card"><p role="status">One moment…</p></section>}
        </div>
        <div>
          {list?.own_device && <Logins list={list} reload={load} />}
          <form onSubmit={change} className="si-card">
            <h2>Change the password</h2>
            <p>Every other device then has to sign in again.</p>
            {/* The browser's password manager needs a name to save the password under: the same one as on the sign-in form. */}
            <input className="si-hidden" type="text" name="username" autoComplete="username" value="TradingAI" readOnly tabIndex={-1} aria-hidden="true" />
            <PasswordField id="current" label="Password now" value={password} onChange={setPassword} />
            <PasswordField id="fresh" label="New password, 10 characters or more" value={fresh} onChange={setFresh} fresh />
            {error?.at === "change" && <p className="si-error" role="alert">{error.text}</p>}
            {done && <p className="si-done" role="status">The password is changed. Every other device has to sign in again.</p>}
            <button className="si-plain" type="submit" disabled={busy || !password || fresh.length < 10}>Change it</button>
          </form>
          <section className="si-card">
            <h2>Sign out</h2>
            <p>A device stays signed in for 30 days. After “Sign out on all devices” everybody has to sign in again, this device too.</p>
            {error?.at === "logout" && <p className="si-error" role="alert">{error.text}</p>}
            <div className="sec-out">
              <button className="si-plain" type="button" disabled={busy} onClick={() => out(false)}>Sign out here</button>
              <button className="si-plain sec-all" type="button" disabled={busy} onClick={() => out(true)}>Sign out on all devices</button>
            </div>
          </section>
        </div>
      </div>
    </div>
  );
}
