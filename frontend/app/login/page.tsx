"use client";

// Sign in (30 Dec 2026): one password opens the whole app. A device that is not known first needs a code from one of the
// owner's own devices and answers two questions. The server checks and decides; this page only asks. Opened without ?next=
// by somebody who is signed in, it is the place to see the logins, to let in a new device, to change the password or to
// sign out.

import { FormEvent, useEffect, useRef, useState } from "react";
import Code from "./Code";
import Logins from "./Logins";
import Questions from "./Questions";
import Styles from "./styles";

type Me = { signed_in: boolean; until: number | null; ask?: "code" | "questions" | "password" | "blocked" | "closed"; left?: number; salt?: string };
type What = "code" | "questions" | "login" | "logout" | "change";

const SHUT = {
  blocked: ["This device is blocked", "There were five wrong answers from here. A new code from one of your own devices opens it again: “Password and sign out” in the menu, then “Sign in a new device”."],
  closed: ["No new devices at the moment", "Only the owner’s own devices can sign in now."],
};

/** The page asked for before the sign-in. Only a path of this app, never another website. */
function wanted(): string | null {
  const next = new URLSearchParams(location.search).get("next");
  if (!next?.startsWith("/")) return null;
  try {
    // The browser's own reading decides: it drops a tab or a line break, so /<tab>/other.example is another website.
    const to = new URL(next, location.origin);
    return to.origin === location.origin && to.pathname !== "/login" ? to.href : null;
  } catch {
    return null;
  }
}

/** null when it worked, otherwise what to tell the person. */
async function send(what: What, body: object): Promise<string | null> {
  try {
    const res = await fetch(`/api/auth/${what}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (res.ok) return null;
    const answer = await res.json().catch(() => null);
    return typeof answer?.detail === "string" ? answer.detail : "The server did not answer. Try again in a minute.";
  } catch {
    return "No connection to the server. Check your internet and try again.";
  }
}

function PasswordField(props: { id: string; label: string; value: string; onChange: (v: string) => void; fresh?: boolean; focus?: boolean }) {
  const [shown, setShown] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (props.focus) input.current?.focus();
  }, [props.focus]);
  return (
    <div className="si-field">
      <label htmlFor={props.id}>{props.label}</label>
      <div className="si-input">
        <input
          ref={input}
          id={props.id}
          type={shown ? "text" : "password"}
          autoComplete={props.fresh ? "new-password" : "current-password"}
          autoCapitalize="none"
          autoCorrect="off"
          spellCheck={false}
          value={props.value}
          onChange={(e) => props.onChange(e.target.value)}
        />
        <button type="button" onClick={() => setShown(!shown)} aria-pressed={shown} aria-label={`${shown ? "Hide" : "Show"} ${props.label.toLowerCase()}`}>
          {shown ? "Hide" : "Show"}
        </button>
      </div>
    </div>
  );
}

export default function SignInPage() {
  const [me, setMe] = useState<Me | null>(null);
  const [password, setPassword] = useState("");
  const [fresh, setFresh] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const [answered, setAnswered] = useState(false);

  async function look() {
    let now: Me | null = null;
    try {
      const res = await fetch("/api/auth/me", { cache: "no-store" });
      if (res.ok) now = await res.json();
    } catch {
      /* the form says so when it is used */
    }
    if (!now) return setMe((before) => before ?? { signed_in: false, until: null });
    // The mark lib/signInGuard.ts looks for. If the browser lost it but kept the sign-in, the two would send it in circles.
    if (now.signed_in) document.cookie = "ta_in=1; Path=/; Max-Age=2592000; Secure; SameSite=Lax";
    const next = wanted();
    if (now.signed_in && next) location.replace(next);
    else setMe(now);
  }
  useEffect(() => {
    void look();
  }, []);

  async function run(what: What, body: object, then: () => void) {
    setBusy(true);
    setError(null);
    setDone(null);
    const problem = await send(what, body);
    if (problem) {
      setError(problem);
      void look(); // what is asked next may be something else now: blocked, or the form again when the sign-in has ended
    } else then();
    setBusy(false);
  }

  function signIn(e: FormEvent) {
    e.preventDefault();
    if (password) void run("login", { password }, () => location.replace(wanted() ?? "/"));
  }

  function change(e: FormEvent) {
    e.preventDefault();
    void run("change", { password, new: fresh }, () => {
      setPassword("");
      setFresh("");
      setDone("The password is changed. Every other device has to sign in again.");
      void look();
    });
  }

  function answer(proof: string) {
    void run("questions", { proof }, () => {
      setAnswered(true);
      void look();
    });
  }

  const ask = me && !me.signed_in ? me.ask ?? "password" : null;
  const told = error ? (
    <p className="si-error" role="alert">{error}</p>
  ) : (
    me?.left !== undefined && me.left < 5 && <p>{me.left === 1 ? "1 try" : `${me.left} tries`} left.</p>
  );
  const out = (everywhere: boolean) => run("logout", { everywhere }, () => location.replace("/login"));

  return (
    <div className="si">
      <Styles />
      <div className="si-card">
        <div className="si-brand">
          <span aria-hidden="true">
            <svg width={20} height={20} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2.4} strokeLinecap="round" strokeLinejoin="round">
              <path d="M3 17l6-6 4 4 8-8" />
              <path d="M15 6h6v6" />
            </svg>
          </span>
          TradingAI
        </div>

        {me === null && <p className="si-wait" role="status">One moment…</p>}

        {(ask === "blocked" || ask === "closed") && (
          <>
            <h1>{SHUT[ask][0]}</h1>
            <p>{SHUT[ask][1]}</p>
            {ask === "blocked" && <button className="si-plain" type="button" onClick={() => look()}>Try again</button>}
          </>
        )}

        {ask === "code" && <Code busy={busy} onAnswer={(code) => void run("code", { code }, () => void look())}>{told}</Code>}

        {ask === "questions" && <Questions salt={me?.salt ?? ""} busy={busy} onAnswer={answer}>{told}</Questions>}

        {ask === "password" && (
          <form onSubmit={signIn}>
            <h1>{answered ? "Now the password" : "Sign in"}</h1>
            <p>Type the app password. This device then stays signed in for 30 days.</p>
            {/* The browser's password manager needs a name to save the password under. */}
            <input className="si-hidden" type="text" name="username" autoComplete="username" value="TradingAI" readOnly tabIndex={-1} aria-hidden="true" />
            <PasswordField id="password" label="Password" value={password} onChange={setPassword} focus />
            {told}
            <button className="si-go" type="submit" disabled={busy || !password}>
              {busy ? "Checking…" : "Open the app"}
            </button>
          </form>
        )}

        {me?.signed_in && (
          <>
            <h1>You are signed in</h1>
            {me.until && (
              <p>
                On this device until{" "}
                {new Date(me.until * 1000).toLocaleDateString("en-IN", { day: "numeric", month: "long", year: "numeric", timeZone: "Asia/Kolkata" })}.
              </p>
            )}
            <a className="si-go" href="/">Open the app</a>
            <Logins />
            <form onSubmit={change} className="si-change">
              <h2>Change the password</h2>
              <input className="si-hidden" type="text" name="username" autoComplete="username" value="TradingAI" readOnly tabIndex={-1} aria-hidden="true" />
              <PasswordField id="current" label="Password now" value={password} onChange={setPassword} />
              <PasswordField id="fresh" label="New password, 10 characters or more" value={fresh} onChange={setFresh} fresh />
              {error && <p className="si-error" role="alert">{error}</p>}
              {done && <p className="si-done" role="status">{done}</p>}
              <button className="si-plain" type="submit" disabled={busy || !password || fresh.length < 10}>Change it</button>
            </form>
            <div className="si-out">
              <button className="si-plain" type="button" disabled={busy} onClick={() => out(false)}>Sign out here</button>
              <button className="si-plain" type="button" disabled={busy} onClick={() => out(true)}>Sign out on all devices</button>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
