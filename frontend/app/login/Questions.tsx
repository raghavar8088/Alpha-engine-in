"use client";

// A device that is not known answers two questions before the password (30 Dec 2026). The answers stay in this browser: it
// makes one slow fingerprint of both, the same sum as fingerprint() in backend/app/core/app_login.py, and sends only that.

import { FormEvent, useEffect, useRef, useState } from "react";

const ROUNDS = 600_000;

async function fingerprint(birth: string, pan: string, salt: string): Promise<string> {
  const bytes = (text: string) => new TextEncoder().encode(text);
  const key = await crypto.subtle.importKey("raw", bytes(`${birth}|${pan}`), "PBKDF2", false, ["deriveBits"]);
  const bits = await crypto.subtle.deriveBits({ name: "PBKDF2", hash: "SHA-256", salt: bytes(salt), iterations: ROUNDS }, key, 256);
  return Array.from(new Uint8Array(bits), (b) => b.toString(16).padStart(2, "0")).join("");
}

/** The digits of a date while it is typed, day first. A slash after a single digit fills in the zero: 5/9/1988. */
function digits(typed: string): string {
  return typed.replace(/(^|\/)(\d)(?=\/)/g, (_, before, digit) => `${before}0${digit}`).replace(/\D/g, "").slice(0, 8);
}

/** Whether DDMMYYYY is a day that has been. */
function isDay(day: string): boolean {
  const [d, m, y] = [Number(day.slice(0, 2)), Number(day.slice(2, 4)), Number(day.slice(4))];
  const date = new Date(Date.UTC(y, m - 1, d));
  return day.length === 8 && y >= 1900 && date.getTime() < Date.now() && date.getUTCMonth() === m - 1 && date.getUTCDate() === d;
}

export default function Questions(props: { salt: string; busy: boolean; onAnswer: (proof: string) => void; children: React.ReactNode }) {
  const [birth, setBirth] = useState("");
  const [pan, setPan] = useState("");
  const [hint, setHint] = useState<string | null>(null);
  const [working, setWorking] = useState(false);
  const first = useRef<HTMLInputElement>(null);
  useEffect(() => first.current?.focus(), []);

  // A slip in the form is told here and costs no try: only a complete answer goes to the server.
  async function answer(e: FormEvent) {
    e.preventDefault();
    if (!isDay(birth)) return setHint("Type the date as day, month and year, for example 05/09/1988.");
    if (!/^[A-Z]{5}\d{4}[A-Z]$/.test(pan)) return setHint("A PAN number has 5 letters, 4 digits and 1 letter, for example ABCDE1234F.");
    setHint(null);
    setWorking(true);
    try {
      props.onAnswer(await fingerprint(birth, pan, props.salt));
    } catch {
      setHint("This browser cannot do this check. Open the app with https:// in an up-to-date browser.");
    }
    setWorking(false);
  }

  return (
    <form onSubmit={answer} autoComplete="off">
      <h1>This device is new</h1>
      <p>Answer two questions first, then type the app password.</p>
      <div className="si-field">
        <label htmlFor="birth">Date of birth</label>
        <div className="si-input">
          <input
            ref={first}
            id="birth"
            type="text"
            inputMode="numeric"
            autoComplete="off"
            placeholder="DD/MM/YYYY"
            value={[birth.slice(0, 2), birth.slice(2, 4), birth.slice(4)].filter(Boolean).join("/")}
            onChange={(e) => setBirth(digits(e.target.value))}
          />
        </div>
      </div>
      <div className="si-field">
        <label htmlFor="pan">PAN number</label>
        <div className="si-input">
          <input
            id="pan"
            type="text"
            autoComplete="off"
            autoCapitalize="characters"
            autoCorrect="off"
            spellCheck={false}
            placeholder="ABCDE1234F"
            value={pan}
            onChange={(e) => setPan(e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, "").slice(0, 10))}
          />
        </div>
      </div>
      {hint ? <p className="si-error" role="alert">{hint}</p> : props.children}
      <button className="si-go" type="submit" disabled={props.busy || working || !birth || !pan}>
        {props.busy || working ? "Checking…" : "Next"}
      </button>
    </form>
  );
}
