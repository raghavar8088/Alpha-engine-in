"use client";

// The lock of the page: one password for both tabs.

import { useState, type FormEvent } from "react";
import { unlock } from "../../lib/stockCalls";
import { Icon } from "./parts";

export default function Gate({ onOpen }: { onOpen: () => void }) {
  const [text, setText] = useState(""), [state, setState] = useState<"" | "busy" | "wrong" | "failed">("");
  const send = async (e: FormEvent) => {
    e.preventDefault();
    setState("busy");
    try { if (await unlock(text)) onOpen(); else setState("wrong"); } catch { setState("failed"); }
  };
  return (
    <form className="psc-gate" onSubmit={send}>
      <Icon><rect x="5" y="11" width="14" height="9" rx="2" /><path d="M8 11V8a4 4 0 0 1 8 0v3" /></Icon>
      <h2>These calls are locked</h2>
      <p>Type the password once. This browser keeps it until you lock the page again.</p>
      <label htmlFor="psc-pw">Password</label>
      <input id="psc-pw" type="password" autoComplete="current-password" autoCapitalize="none" spellCheck={false} autoFocus value={text} onChange={(e) => { setText(e.target.value); setState(""); }} aria-invalid={state === "wrong"} aria-describedby="psc-pw-say" />
      <button type="submit" className="psc-btn" disabled={!text.trim() || state === "busy"}>{state === "busy" ? "Opening…" : "Open the calls"}</button>
      <p id="psc-pw-say" role="status" className="psc-down">{state === "wrong" ? "This password is not right." : state === "failed" ? "The calls could not be read. Try again." : ""}</p>
    </form>
  );
}
