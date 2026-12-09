// News-Based Intraday Trading: one wording for the health of the news feed, the market data and the engine, used by
// the banner, the Overview cards and System Health. It keeps "the feed works and there is no news" apart from "the feed
// is not working".
import { type Overview, ago, secondsAgo } from "../../lib/newsIntraday";

export type Health = { word: string; cls: "ok" | "warn" | "bad" | "idle"; detail: string };

/** Mon-Fri 09:00-15:35 IST (exchange holidays are not known here, so a holiday reads as "market hours"). */
export function marketHours(now = Date.now()): boolean {
  const ist = new Date(now + 19800000);
  const d = ist.getUTCDay();
  const m = ist.getUTCHours() * 60 + ist.getUTCMinutes();
  return d >= 1 && d <= 5 && m >= 540 && m <= 935;
}

export function engineHealth(ov: Overview | null): Health {
  if (!ov) return { word: "—", cls: "idle", detail: "loading" };
  const age = secondsAgo(ov.engine?.at);
  if (age === null) return { word: "Not running", cls: "bad", detail: "no heartbeat has ever been written: the engine has not started on the server" };
  if (age > 120) return { word: "Stopped", cls: "bad", detail: `last heartbeat ${ago(ov.engine?.at)} (it writes one every 20 s)` };
  return { word: "Running", cls: "ok", detail: `heartbeat ${ago(ov.engine?.at)}${ov.engine?.cycle_ms ? ` · cycle ${Math.round(ov.engine.cycle_ms)} ms` : ""}` };
}

export function feedHealth(ov: Overview | null): Health {
  if (!ov) return { word: "—", cls: "idle", detail: "loading" };
  const eng = engineHealth(ov);
  if (eng.cls === "bad") return { word: "Not running", cls: "bad", detail: `the engine that reads NSE is not running (${eng.detail})` };
  const c = ov.collector;
  if (!c || !c.polls) return { word: "Starting", cls: "warn", detail: "the engine has not read NSE yet" };
  const lastOk = secondsAgo(c.last_ok_at);
  const interval = Number(c.interval_s || 60);
  const err = c.last_error ? ` · last error: ${String(c.last_error).slice(0, 120)}` : "";
  if (lastOk === null) return { word: "Unavailable", cls: "bad", detail: `no successful read of NSE yet${err}` };
  if (lastOk > Math.max(interval * 3, 300)) return { word: "Delayed", cls: "warn", detail: `last good read of NSE ${ago(c.last_ok_at)}${err}` };
  const n = ov.news_today?.total ?? 0;
  return { word: "Live", cls: "ok", detail: `NSE read ${ago(c.last_ok_at)}, every ${interval} s · ${n ? `${n} announcement${n === 1 ? "" : "s"} today` : "no announcement yet today (the feed is working)"}` };
}

export function streamHealth(ov: Overview | null): Health {
  if (!ov) return { word: "—", cls: "idle", detail: "loading" };
  const s = ov.stream;
  if (!s || s.connected === null || s.connected === undefined) {
    return engineHealth(ov).cls === "bad" ? { word: "Unknown", cls: "bad", detail: "no engine heartbeat to read it from" }
      : { word: "Unknown", cls: "warn", detail: "the shared Angel stream is not loaded in this process" };
  }
  if (s.connected) return { word: "Live", cls: "ok", detail: `${s.tokens ?? 0} instruments on the shared Angel stream (read-only)` };
  if (!marketHours()) return { word: "Idle", cls: "idle", detail: "outside market hours: the shared stream rests" };
  return { word: "Disconnected", cls: "bad", detail: "the shared Angel stream is not connected: no entries can confirm without fresh bars" };
}
