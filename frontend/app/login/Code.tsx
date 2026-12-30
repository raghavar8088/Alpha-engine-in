"use client";

// A device that is not known starts with a code (30 Dec 2026). Only one of the owner's own devices can show one: app/security/Logins.tsx.

import { FormEvent, useEffect, useRef, useState } from "react";

export default function Code(props: { busy: boolean; onAnswer: (code: string) => void; children: React.ReactNode }) {
  const [code, setCode] = useState("");
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => input.current?.focus(), []);

  function answer(e: FormEvent) {
    e.preventDefault();
    if (code.length === 8) props.onAnswer(code);
  }

  return (
    <form onSubmit={answer} autoComplete="off">
      <h1>This device is new</h1>
      <p>Get a code on your own phone or laptop: open the app there, then “Security” in the menu, then “Sign in a new device”.</p>
      <div className="si-field">
        <label htmlFor="code">Code</label>
        <div className="si-input">
          <input
            ref={input}
            id="code"
            type="text"
            autoComplete="off"
            autoCapitalize="characters"
            autoCorrect="off"
            spellCheck={false}
            placeholder="ABCD-EFGH"
            value={code.length > 4 ? `${code.slice(0, 4)}-${code.slice(4)}` : code}
            onChange={(e) => setCode(e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, "").slice(0, 8))}
          />
        </div>
      </div>
      {props.children}
      <button className="si-go" type="submit" disabled={props.busy || code.length < 8}>
        {props.busy ? "Checking…" : "Next"}
      </button>
    </form>
  );
}
