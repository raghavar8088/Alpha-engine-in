"use client";

// World Market Info: small shared pieces of the page (loading, errors, badges, cards, source links, quotes, a detail
// drawer). Text from the backend is always rendered as text; a link is drawn only for an http(s) URL.
import { useCallback, useEffect, useRef, useState } from "react";
import { type Any, safeUrl, ytAt, mmss, CLASS_LABEL, CLASS_TONE, RULE_LABEL, RULE_TONE } from "./wmi";

export function useLoad<T = Any>(fn: () => Promise<T>, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const run = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setData(await fn());
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  useEffect(() => {
    run();
  }, [run]);
  return { data, error, loading, reload: run };
}

export function Status({ loading, error, empty, children }: { loading?: boolean; error?: string | null; empty?: string | false;
  children?: React.ReactNode }) {
  if (error) {
    // a 404 from /api/wmi means the backend has not loaded this module yet (it is deployed with a backend restart)
    if (/^not found$/i.test(error.trim())) {
      return <div className="wmi-err">World Market Info&apos;s server part is not live on the backend yet: it goes live with the
        next backend restart. The research is stored and ready.</div>;
    }
    return <div className="wmi-err">Could not load: {error}</div>;
  }
  if (loading) return <div className="wmi-muted wmi-pad">Loading…</div>;
  if (empty) return <div className="wmi-muted wmi-pad">{empty}</div>;
  return <>{children}</>;
}

export function Badge({ tone = "", children, title }: { tone?: string; children: React.ReactNode; title?: string }) {
  return <span className={`wmi-badge ${tone}`} title={title}>{children}</span>;
}

export function ClassBadge({ cls }: { cls?: string }) {
  if (!cls) return null;
  return <Badge tone={CLASS_TONE[cls] ?? ""}>{CLASS_LABEL[cls] ?? cls}</Badge>;
}

export function RuleBadge({ label }: { label?: string }) {
  if (!label) return null;
  return <Badge tone={RULE_TONE[label] ?? ""} title={RULE_LABEL[label]}>{RULE_LABEL[label] ?? label}</Badge>;
}

export function Card({ title, right, children, foot }: { title?: React.ReactNode; right?: React.ReactNode;
  children: React.ReactNode; foot?: React.ReactNode }) {
  return (
    <section className="wmi-card">
      {(title || right) && (
        <div className="wmi-card-head"><b>{title}</b>{right && <span>{right}</span>}</div>
      )}
      {children}
      {foot && <p className="wmi-foot">{foot}</p>}
    </section>
  );
}

export function Tile({ k, v, s }: { k: string; v: React.ReactNode; s?: React.ReactNode }) {
  return (
    <div className="wmi-tile">
      <span className="wmi-k">{k}</span>
      <span className="wmi-v">{v}</span>
      {s && <span className="wmi-s">{s}</span>}
    </div>
  );
}

export function Ext({ href, children }: { href: unknown; children: React.ReactNode }) {
  const u = safeUrl(href);
  if (!u) return <>{children}</>;
  return <a href={u} target="_blank" rel="noopener noreferrer nofollow">{children}</a>;
}

/** A source reference: its title (linked when it is a web URL; a video at the cited second), publisher and locator. */
export function SourceRef({ s, locator, atS }: { s?: Any | null; locator?: string; atS?: number }) {
  if (!s) return <span className="wmi-muted">{locator}</span>;
  const href = atS != null ? ytAt(s.url, atS) : safeUrl(s.url);
  return (
    <span className="wmi-src">
      {href ? <a href={href} target="_blank" rel="noopener noreferrer nofollow">{s.title || s._id}</a> : <span>{s.title || s._id}</span>}
      {s.publisher && <span className="wmi-muted"> · {s.publisher}</span>}
      {locator && <span className="wmi-loc"> · {locator}</span>}
      {s.missing && <Badge tone="loss">not stored</Badge>}
    </span>
  );
}

export function Quote({ text, translation, note, lang }: { text?: string; translation?: string; note?: string; lang?: string }) {
  if (!text) return null;
  return (
    <blockquote className="wmi-quote" lang={lang}>
      “{text}”
      {translation && <div className="wmi-trans">Researcher&apos;s translation: {translation}</div>}
      {note && <div className="wmi-trans">Note: {note}</div>}
    </blockquote>
  );
}

export function Evidence({ ev, sources }: { ev: Any[]; sources: Any[] }) {
  const by: Record<string, Any> = {};
  for (const s of sources || []) by[s._id] = s;
  return (
    <ul className="wmi-ev">
      {ev.map((e, i) => (
        <li key={i}>
          <div className="wmi-ev-head">
            <Badge tone={e.stance === "contradicts" ? "loss" : e.stance === "context" ? "muted" : "soft"}>{e.stance}</Badge>
            <Badge title="Who the source is, for this kind of claim">{e.authority}</Badge>
            <Badge tone="muted" title="How faithfully the claim was taken from the source">{e.extraction}</Badge>
            <SourceRef s={by[e.source_id] ?? { _id: e.source_id, missing: true }} locator={e.locator ?? (e.at_s != null ? mmss(e.at_s) : "")}
              atS={e.at_s} />
          </div>
          {e.excerpt && (e.extraction === "verbatim" || e.extraction === "close_paraphrase"
            ? <Quote text={e.excerpt} /> : <div className="wmi-muted">Summary: {e.excerpt}</div>)}
        </li>
      ))}
    </ul>
  );
}

export function Chips({ items, tone = "" }: { items?: string[]; tone?: string }) {
  if (!items || !items.length) return <span className="wmi-muted">—</span>;
  return <span className="wmi-chips">{items.map((x) => <Badge key={x} tone={tone}>{x}</Badge>)}</span>;
}

export function List({ items, empty = "—" }: { items?: string[]; empty?: string }) {
  if (!items || !items.length) return <p className="wmi-muted">{empty}</p>;
  return <ul className="wmi-list">{items.map((x, i) => <li key={i}>{x}</li>)}</ul>;
}

export function Drawer({ title, onClose, children }: { title: React.ReactNode; onClose: () => void; children: React.ReactNode }) {
  const ref = useRef<HTMLElement>(null);
  useEffect(() => {
    const k = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [onClose]);
  useEffect(() => {
    ref.current?.scrollIntoView({ behavior: "smooth", block: "start" });       // opened from a row far below
  }, [title]);
  return (
    <section ref={ref} className="wmi-card wmi-drawer" aria-label="details">
      <div className="wmi-card-head">
        <b>{title}</b>
        <span><button className="wmi-btn" onClick={onClose}>Close</button></span>
      </div>
      <div className="wmi-pad wmi-stack">{children}</div>
    </section>
  );
}

export function Seg<T extends string>({ value, options, onChange }: { value: T; options: [T, string][]; onChange: (v: T) => void }) {
  return (
    <span className="wmi-seg">
      {options.map(([k, label]) => (
        <button key={k} className={`wmi-seg-b${value === k ? " on" : ""}`} onClick={() => onChange(k)}>{label}</button>
      ))}
    </span>
  );
}

/** Any small results object (an analysis's `results`), shown as rows, never as HTML. */
export function KV({ data, depth = 0 }: { data: unknown; depth?: number }) {
  if (data == null) return <span className="wmi-muted">—</span>;
  if (typeof data !== "object") return <span>{typeof data === "number" ? data.toLocaleString("en-IN", { maximumFractionDigits: 4 }) : String(data)}</span>;
  if (Array.isArray(data)) {
    if (!data.length) return <span className="wmi-muted">none</span>;
    if (data.every((r) => r && typeof r === "object" && !Array.isArray(r))) {
      const cols = Array.from(new Set(data.flatMap((r) => Object.keys(r as Any)))).slice(0, 10);
      return (
        <div className="wmi-scroll">
          <table className="wmi-table">
            <thead><tr>{cols.map((c) => <th key={c} className="l">{c.replace(/_/g, " ")}</th>)}</tr></thead>
            <tbody>
              {data.slice(0, 60).map((r, i) => (
                <tr key={i}>{cols.map((c) => <td key={c} className="l"><KV data={(r as Any)[c]} depth={depth + 1} /></td>)}</tr>
              ))}
            </tbody>
          </table>
        </div>
      );
    }
    return <span>{data.slice(0, 30).map((x) => (typeof x === "object" ? JSON.stringify(x) : String(x))).join(", ")}</span>;
  }
  if (depth > 2) return <span className="wmi-code">{JSON.stringify(data).slice(0, 400)}</span>;
  return (
    <dl className="wmi-kv">
      {Object.entries(data as Any).map(([k, v]) => (
        <div key={k}><dt>{k.replace(/_/g, " ")}</dt><dd><KV data={v} depth={depth + 1} /></dd></div>
      ))}
    </dl>
  );
}
