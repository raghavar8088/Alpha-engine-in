"use client";

// Delta Live Telegram Trading (1 Jan 2027): the signals of a desk's channels, each with its post, what became of it by its own
// stop and targets, and what the desk did with it. Shown by the desks' shared view (premium-strategies/LiveDelta.tsx), from the
// desk's status. Read only.
import { ago, ist, px, tone, usd, type Signal } from "../premium-strategies/LiveDelta";

/** The post a signal came from, as the server sends it (telegram_delta.rows). */
export type TgPost = { product: string | null; coin: string | null; url: string | null; posted: number; text: string | null;
  entry: number[] | null; entry_kind: string | null; targets: number[] };
/** A Telegram desk's reader of the channels: `ok` while its last sign of life is fresh; signals waiting for their price. */
export type TgState = { market: string; waiting: number; reader: { age_s: number | null; ok: boolean; error?: string | null;
  gold?: { px: number; at: number } | null; channels: Record<string, { at: number | null; top?: number | null; err?: string | null }> } };

/** What the desk did with a signal. */
const DID: Record<string, { label: string; cls: string }> = {
  open: { label: "Taken · open", cls: "open" }, entering: { label: "Taken · entering", cls: "open" }, closing: { label: "Taken · closing", cls: "open" },
  closed: { label: "Taken · closed", cls: "closed" }, waiting: { label: "Waiting", cls: "open" }, pending: { label: "Going in", cls: "open" },
  skipped: { label: "Not taken", cls: "skipped" }, missed: { label: "Not taken", cls: "skipped" }, off: { label: "Not taken", cls: "skipped" },
  before: { label: "Not taken", cls: "skipped" }, error: { label: "Error", cls: "error" },
};
const TOOK = new Set(["open", "entering", "closing", "closed"]);
const rr = (v: number | null | undefined) => (v === null || v === undefined ? "—" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(2)}R`);

/** A link to the post itself; its words on hover. */
export function PostLink({ url, who, text }: { url?: string | null; who: string; text?: string | null }) {
  return url && /^https:\/\/t\.me\//.test(url)
    ? <a className="ld-post" href={url} target="_blank" rel="noopener noreferrer" title={text || undefined} aria-label={`Open the post of ${who} in Telegram`}>Open post</a> : null;
}

export function TgSignals({ rows }: { rows: Signal[] }) {
  return (
    <div className="ld-card ld-scroll ld-log">
      <table className="ld-table ld-signals">
        <thead>
          <tr><th className="l">Posted (IST)</th><th className="l">Channel</th><th className="l">Signal</th><th>Entry → exit</th><th>Stop loss</th><th>Targets</th>
            <th title="What the signal made by its own stop and targets, after costs, in R: R = what it risks at its stop. Equal parts at each target.">Its result</th>
            <th className="l">This desk</th><th>Real P&amp;L</th></tr>
        </thead>
        <tbody>
          {rows.map((x) => {
            const d = x.desk, t = x.tg, st = DID[d.status] ?? { label: d.status, cls: "skipped" };
            const took = TOOK.has(d.status), real = d.status === "closed" ? d.pnl_usd : took ? (d.pnl_usd ?? 0) + (d.unrealised_usd ?? 0) : null;
            const asked = t?.entry?.length ? (t.entry[0] === t.entry[t.entry.length - 1] ? px(t.entry[0]) : `${px(t.entry[0])} to ${px(t.entry[t.entry.length - 1])}`) : null;
            const entered = x.open || x.r !== null || x.exit !== null || took;
            return (
              <tr key={x.id} className={took || d.status === "waiting" || d.status === "pending" ? "" : "ld-row-dim"}>
                <td className="l" style={{ minWidth: 104 }} data-sort={t?.posted}>{ist(t?.posted ?? x.entry_t)}<div className="ld-sub"><PostLink url={t?.url} who={x.acct} text={t?.text} /></div></td>
                <td className="l" style={{ minWidth: 104 }}><b>{x.acct}</b></td>
                <td className="l" style={{ minWidth: 104 }}><span className={`ld-side ${x.side > 0 ? "long" : "short"}`}>{x.side > 0 ? "Buy" : "Sell"}</span>{" "}
                  <span className="ld-chip">{t?.product ?? t?.coin ?? "—"}</span></td>
                <td>{entered ? `${px(x.entry)} → ${x.open ? "open" : px(x.exit)}` : asked ?? "at the market"}
                  {entered && t?.posted && x.entry_t - t.posted > 90 ? <div className="ld-sub">{`went in ${ist(x.entry_t)}`}</div> : null}</td>
                <td>{x.stop ? px(x.stop) : "none given"}</td>
                <td>{t?.targets.length ? t.targets.map((v) => px(v)).join(" · ") : "none given"}</td>
                <td className={`ld-num ${tone(x.open ? x.r_now : x.r)}`}>
                  {x.open ? <span className="ld-sub">{x.r_now !== null ? `${rr(x.r_now)} now` : "running"}</span> : rr(x.r)}
                  {!x.open && x.r !== null && x.reason ? <div className="ld-sub">{x.reason}</div> : null}</td>
                <td className="l ld-why"><span className={`ld-badge ${st.cls}`}>{d.mode === "shadow" ? `${st.label} (shadow)` : st.label}</span>
                  {took && d.contracts ? <div className="ld-sub">{`${d.contracts} contract${d.contracts === 1 ? "" : "s"}${(d.parts ?? 1) > 1 ? ` in ${d.parts} parts${d.parts_open && d.parts_open < d.parts! ? `, ${d.parts_open} still open` : ""}` : ""}`}</div> : null}
                  {d.why ? <div className="ld-sub">{d.why}</div> : null}</td>
                <td className={`ld-num ${tone(real)}`}>{real === null || real === undefined ? "—" : d.status === "closed" ? usd(real, true) : <span className="ld-sub">{usd(real, true)} so far</span>}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

/** One line on the program that reads the channels: fine, silent, or with channels it cannot open. */
export function readerLine(t: TgState | null | undefined, now: number, mine: string[]): { text: string; ok: boolean } {
  if (!t) return { text: "", ok: true };
  const r = t.reader, bad = mine.filter((c) => r.channels[c]?.err);
  if (!r.ok) return { ok: false, text: `The channels are not being read now${r.age_s === null ? "" : ` (last read ${ago(now - r.age_s, now)})`}: no new trade opens. Open trades keep their stops and targets.` };
  if (bad.length) return { ok: false, text: `${bad.join(", ")} cannot be read just now: no new signal comes from ${bad.length === 1 ? "it" : "them"} until it works again.` };
  return { ok: true, text: mine.length ? "Channels read every 5 seconds" : "The reader is running" };
}
