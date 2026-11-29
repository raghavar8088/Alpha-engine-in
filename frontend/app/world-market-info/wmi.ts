// World Market Info: the API calls, shared types and formatting of the module's page. Everything the backend returns
// came from stored research, imported pages or Delta's public data: it is rendered as text only (React escapes it),
// links are used only when they are http(s), and nothing here can trade.
import { apiFetch } from "../../lib/api";

export const ASSET = "BTC";
export const BASE = "/api/wmi";

export type Any = Record<string, any>; // eslint-disable-line @typescript-eslint/no-explicit-any

export async function wmiGet(path: string): Promise<Any> {
  return apiFetch(`${BASE}${path}`);
}

export async function wmiPost(path: string, body: Any, key?: string): Promise<Any> {
  return apiFetch(`${BASE}${path}`, {
    method: "POST",
    body: JSON.stringify(body),
    headers: key ? { "X-WMI-Key": key } : {},
  });
}

export const assetPath = (p: string) => `/${ASSET}${p}`;

/** A link target only when it is a plain web URL (imported content is untrusted: no javascript:, data: or internal:). */
export function safeUrl(u: unknown): string | null {
  return typeof u === "string" && /^https?:\/\/[^\s]+$/i.test(u) ? u : null;
}

export function ytAt(url: unknown, s: unknown): string | null {
  const u = safeUrl(url);
  if (!u || typeof s !== "number") return u;
  return `${u}${u.includes("?") ? "&" : "?"}t=${Math.max(0, Math.floor(s))}s`;
}

export function mmss(s: unknown): string {
  if (typeof s !== "number" || !isFinite(s)) return "—";
  const t = Math.max(0, Math.floor(s));
  const h = Math.floor(t / 3600), m = Math.floor((t % 3600) / 60), x = t % 60;
  return h ? `${h}:${String(m).padStart(2, "0")}:${String(x).padStart(2, "0")}` : `${String(m).padStart(2, "0")}:${String(x).padStart(2, "0")}`;
}

/** Epoch seconds or an ISO string, shown in IST. */
export function ist(v: unknown, withTime = true): string {
  if (v == null || v === "") return "—";
  const d = typeof v === "number" ? new Date(v * 1000) : new Date(String(v));
  if (isNaN(d.getTime())) return String(v);
  return d.toLocaleString("en-IN", {
    timeZone: "Asia/Kolkata", day: "2-digit", month: "short", year: "numeric",
    ...(withTime ? { hour: "2-digit", minute: "2-digit", hour12: false } : {}),
  }) + (withTime ? " IST" : "");
}

export function ago(s: unknown): string {
  if (typeof s !== "number" || !isFinite(s)) return "never";
  if (s < 90) return `${Math.round(s)} s ago`;
  if (s < 5400) return `${Math.round(s / 60)} min ago`;
  if (s < 172800) return `${Math.round(s / 3600)} h ago`;
  return `${Math.round(s / 86400)} days ago`;
}

export const num = (v: unknown, d = 2) =>
  typeof v === "number" && isFinite(v) ? v.toLocaleString("en-IN", { maximumFractionDigits: d }) : "—";

/** US-dollar amounts with US digit grouping (the venue settles in USD). */
export const usd = (v: unknown, d = 0) =>
  typeof v === "number" && isFinite(v) ? `$${v.toLocaleString("en-US", { maximumFractionDigits: d })}` : "—";

export const CLASS_LABEL: Record<string, string> = {
  documented_fact: "Documented fact", empirical_observation: "Empirical observation", creator_claim: "Creator claim",
  research_hypothesis: "Research hypothesis", interpretation: "Interpretation", disputed: "Disputed",
  outdated: "Outdated", insufficient_evidence: "Insufficient evidence",
};
export const CLASS_TONE: Record<string, string> = {
  documented_fact: "on", empirical_observation: "soft", creator_claim: "warn", research_hypothesis: "",
  interpretation: "", disputed: "loss", outdated: "muted", insufficient_evidence: "muted",
};
export const RULE_LABEL: Record<string, string> = {
  stated: "Explicitly stated", inferred: "Inferred", proposed: "Proposed by researcher", unspecified: "Unspecified",
};
export const RULE_TONE: Record<string, string> = { stated: "on", inferred: "soft", proposed: "warn", unspecified: "muted" };
export const CARD_STATE_LABEL: Record<string, string> = {
  discovered: "Discovered", extracted: "Extracted", needs_clarification: "Needs clarification",
  research_ready: "Research ready", backtest_ready: "Backtest ready", evaluated: "Evaluated", rejected: "Rejected",
  paper_candidate: "Paper candidate",
};
export const CARD_RULES: [string, string][] = [
  ["regime_filter", "Regime / filter"], ["entry", "Entry"], ["entry_timing", "Entry timing"], ["order_type", "Order type"],
  ["stop", "Stop"], ["target", "Target"], ["exit", "Exit"], ["sizing", "Sizing"], ["max_hold", "Maximum hold"],
  ["reentry", "Re-entry"], ["no_trade", "No-trade conditions"], ["costs", "Costs"],
];
export const CATEGORY_LABEL: Record<string, string> = {
  foundations: "Bitcoin foundations", market_structure: "Market structure", price_behavior: "Price behaviour",
  technical_analysis: "Technical analysis", order_flow: "Liquidity and order flow", derivatives: "Derivatives",
  onchain: "On-chain analysis", macro: "Macro and cross-market", risk_process: "Trading process and risk",
  delta_venue: "Delta-specific BTC trading",
};
export const TRANSCRIPT_LABEL: Record<string, string> = {
  full_captions: "Captions (uploaded)", auto_captions: "Auto-captions", partial: "Partial", user_supplied: "User supplied",
  none: "Metadata only",
};
export const ACCESS_TONE: Record<string, string> = {
  ok: "on", metadata_only: "soft", blocked: "loss", paywalled: "loss", not_found: "loss", failed: "loss",
  unchecked: "warn", changed: "warn", retracted: "loss",
};
export const JOB_TONE: Record<string, string> = {
  completed: "on", partial: "soft", processing: "warn", queued: "", discovered: "", paused: "muted",
  blocked: "loss", failed: "loss", cancelled: "muted",
};
