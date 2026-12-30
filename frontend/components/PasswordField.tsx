"use client";

// A password with a button that shows it, for the sign-in form and the Security page. The look is in app/login/styles.tsx.

import { useEffect, useRef, useState } from "react";

export default function PasswordField(props: { id: string; label: string; value: string; onChange: (v: string) => void; fresh?: boolean; focus?: boolean }) {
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
