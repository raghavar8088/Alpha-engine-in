"use client";

// Tells the server what kind of device this is, for the list of devices on /login (30 Dec 2026). A browser's own name does
// not say it: a phone that asks for the desktop site calls itself a Linux computer. Once for each opened page, and again
// when somebody comes back to it after a while, because each visit is listed with what it said itself.

import { useEffect } from "react";

const AGAIN_MS = 10 * 60 * 1000;
type More = { model?: string; platformVersion?: string };
type Hints = Navigator & { userAgentData?: { getHighEntropyValues(names: string[]): Promise<More> } };

async function tell() {
  try {
    const about = navigator as Hints;
    const more: More = (await about.userAgentData?.getHighEntropyValues(["model", "platformVersion"]).catch(() => null)) ?? {};
    await fetch("/api/auth/device", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ touch: about.maxTouchPoints, screen: `${screen.width}x${screen.height}`, platform: about.platform, model: more.model, system: more.platformVersion }),
    });
  } catch {
    /* the list then shows the browser's own name only */
  }
}

export default function DeviceFacts() {
  useEffect(() => {
    let told = 0;
    const look = () => {
      if (document.visibilityState !== "visible" || Date.now() - told < AGAIN_MS || !/(?:^|; )ta_in=1/.test(document.cookie)) return;
      told = Date.now();
      void tell();
    };
    look();
    document.addEventListener("visibilitychange", look);
    return () => document.removeEventListener("visibilitychange", look);
  }, []);
  return null;
}
