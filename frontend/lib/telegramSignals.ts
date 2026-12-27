// Telegram signals (27 Dec 2026): the data of the page /telegram-signals, written every 5 minutes by a job of its own on the server.
// It reads the public web pages of the channels and turns the posts, and the words in their pictures, into calls by fixed rules (no AI).
// A level that a post does not give stays empty. Read only: nothing here can place an order.

import { apiFetch } from "./api";

export type Market = "in" | "gold" | "crypto";
export interface Signal {
  k: string;
  /** channel, post number, time of the post (IST) */
  c: string; p: number; t: string;
  m: Market; kind: "stock" | "option" | "index" | "gold" | "coin";
  /** symbol, when the name is on NSE's lists; the name to show */
  s?: string; n: string; side: "buy" | "sell";
  e?: number[]; ek?: "above" | "below" | "at" | "cmp" | "range";
  /** targets as prices, or in percent of the entry */
  tp?: number[]; tpp?: number[];
  sl?: number; slp?: number; nosl?: 1;
  hz?: string;
  /** a share to watch: the post gives no price at all */
  watch?: 1;
  /** price seen in the post's picture */
  px?: number;
  /** 1: the share's name was read from the picture, 2: the whole call was */
  pic?: 1 | 2;
}
export interface Channel { u: string; n: string; ok?: string | null; err?: 1 | null; last?: string | null; posts: number; calls: number }
export interface Signals { at: string; days: number; channels: Channel[]; calls: Signal[] }

export const MARKETS: [Market, string][] = [["in", "Indian market"], ["gold", "Gold"], ["crypto", "Crypto"]];

export async function loadSignals(): Promise<Signals | null> {
  const d = await apiFetch("/api/premium-paper/summary");
  const s = d?.status?.telegram_signals;
  return s && Array.isArray(s.calls) && Array.isArray(s.channels) ? (s as Signals) : null;
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
export const day = (t: string) => `${Number(t.slice(8, 10))} ${MONTHS[Number(t.slice(5, 7)) - 1] ?? ""}`;
export const weekday = (t: string) => `${["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"][new Date(`${t.slice(0, 10)}T00:00:00Z`).getUTCDay()]}, ${day(t)}`;
/** today's date in India, some days back */
export const dateBack = (days: number) => new Date(Date.now() + 19_800_000 - days * 86_400_000).toISOString().slice(0, 10);
export const minutesSince = (t: string) => (Date.now() - new Date(`${t}:00+05:30`).getTime()) / 60_000;

export function price(v: number, m: Market): string {
  return (m === "in" ? "₹" : "$") + v.toLocaleString(m === "in" ? "en-IN" : "en-US", { maximumFractionDigits: 2 });
}
const plain = (v: number) => String(Number(v.toFixed(2)));
const span = (a: number[], f: (v: number) => string) => (a.length > 1 && a[1] !== a[0] ? `${f(a[0])} to ${f(a[1])}` : f(a[0]));

export function entryOf(s: Signal): { text: string; small?: string } {
  if (!s.e) return { text: "Not given", small: s.px ? `${price(s.px, s.m)} on the chart` : undefined };
  const t = span(s.e, (v) => price(v, s.m));
  return s.ek === "above" ? { text: `Above ${t}` } : s.ek === "below" ? { text: `Below ${t}` } : { text: t, small: s.ek === "cmp" ? "price at that time" : undefined };
}
export function targetsOf(s: Signal): string[] {
  if (s.tp?.length) return s.tp.map((v) => price(v, s.m));
  if (s.tpp) { const sign = s.side === "buy" ? "+" : "−"; return [s.tpp[0] === s.tpp[1] ? `${sign}${plain(s.tpp[0])}%` : `${sign}${plain(s.tpp[0])}% to ${sign}${plain(s.tpp[1])}%`]; }
  return [];
}
export function stopOf(s: Signal): string | null {
  if (s.sl != null) return price(s.sl, s.m);
  if (s.slp != null) return `${plain(s.slp)}% from entry`;
  return s.nosl ? "No stop loss" : null;
}
export const kindWord = (s: Signal) => (s.kind === "option" ? "Option" : s.kind === "index" ? "Index" : s.kind === "stock" ? "Share" : "");
export const postLink = (s: Signal) => `https://t.me/${s.c}/${s.p}`;
