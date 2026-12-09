"use client";

// The P&L & Activity Tracker (5 Dec 2026): App vs Delta, the Activity Timeline and Trace Trade. Read only: this tab
// finds and explains a difference between Delta's account and the app's trades, with the evidence; it never corrects
// one. The controls that act on a mismatch stay where they were, in the caution at the top of the desks' page.
import { useEffect, useMemo, useState } from "react";
import { GapSteps } from "./trackerCharts";
import { DataTable, KV, type Col } from "./trackerTable";
import { Drawer, Empty, Light, M, Pill, Section, Select, Stat, useNav, type Filters } from "./trackerBits";
import { CONFIDENCE, LIGHT, SEVERITY, TRACKER, dur, price, qs, sideText, signed, tIST, useMoney, useNow, usePoll,
  type Detection, type Episode, type Live, type OutsideOrder, type Poll, type Range, type Recon, type ReconRow,
  type Step, type TEvent, type Timeline, type Trace } from "./trackerData";
import { apiFetch } from "../../lib/api";

const splitKey = (k: string) => {
  const i = k.indexOf("|");
  return i < 0 ? null : { desk: k.slice(0, i), id: k.slice(i + 1) };
};
const gapText = (g: number) => (g > 0 ? `+${g}` : `${g}`);

function Confidence({ c }: { c: string }) {
  const x = CONFIDENCE[c] ?? { word: c, cls: "unk" };
  return <span className={`dtk-badge ${x.cls}`}>{x.word}</span>;
}

function StepsTable({ steps }: { steps: Step[] }) {
  const nav = useNav();
  return (
    <table className="dtk-mini">
      <thead><tr><th className="l">Time (IST)</th><th>Gap change</th><th className="l">Cause</th><th className="l">Order</th><th className="l">Side</th>
        <th>Size</th><th>Price</th><th className="l">Source</th><th className="l">Trade</th></tr></thead>
      <tbody>
        {steps.map((s, i) => (
          <tr key={`${s.at}|${i}`} className={s.cause === "outside" ? "ext" : ""}>
            <td className="l">{s.when}</td>
            <td className={s.delta ? "down" : ""}>{gapText(s.delta)}</td>
            <td className="l">{s.cause_text}</td>
            <td className="l">{s.order_id ?? "—"}</td>
            <td className="l">{sideText(s.side)}</td>
            <td>{s.size ?? "—"}</td>
            <td>{price(s.price)}</td>
            <td className="l">{s.source ?? "—"}</td>
            <td className="l">{s.desk && s.trade_id ? (
              <button type="button" className="dtk-link" onClick={() => nav.trace(s.desk as string, s.trade_id as string)}>{`${s.strategy ?? s.trade_id} · Trace`}</button>
            ) : "—"}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** The gap (Delta − app) after each step of an episode, starting from what it was before the first step. */
function gapPoints(e: Episode) {
  const total = e.steps.reduce((a, s) => a + s.delta, 0);
  let g = e.gap - total;
  const pts = [{ at: e.steps[0]?.at ?? e.start, gap: g, what: e.from_before_history ? "before Delta's history this tracker read" : "before" }];
  for (const s of e.steps) {
    g += s.delta;
    pts.push({ at: s.at, gap: g, what: `${s.when}: ${s.cause_text}${s.size ? ` (${sideText(s.side)} ${s.size})` : ""}` });
  }
  if (e.ongoing) pts.push({ at: Date.now() / 1000, gap: e.gap, what: "now" });
  return pts;
}

function EpisodeCard({ e, now }: { e: Episode; now: number }) {
  const m = useMoney();
  const nav = useNav();
  const [steps, setSteps] = useState(false);
  return (
    <article className={`dtk-ep ${e.ongoing ? "on" : ""}`} aria-label={`${e.product} mismatch`}>
      <header className="dtk-ep-h">
        <b>{e.product}</b>
        <Light s={e.ongoing ? (e.catching_up ? "pending" : "mismatch") : "matched"} map={LIGHT} />
        <span>{`since ${tIST(e.start)} · ${dur(e.ongoing ? now - e.start : e.duration_s)}`}</span>
        <span>{`gap now ${gapText(e.live_diff ?? e.gap)} · largest ${e.max_gap}`}</span>
        {e.exposure_usd ? <span>{`exposure ${m.fmt(e.exposure_usd, { signed: false })}`}</span> : null}
        <Confidence c={e.confidence} />
      </header>
      <p className="dtk-ep-v">{e.verdict}</p>
      {e.catching_up ? <p className="dtk-note">The newest fills are still being copied: the gap may close by itself within seconds.</p> : null}
      <div className="dtk-two">
        <div>
          <div className="dtk-mini-t">Gap over the episode <span>(contracts, Delta − app)</span></div>
          <GapSteps points={gapPoints(e)} label={`${e.product}: the gap after each step`} />
        </div>
        <div>
          <KV items={[
            ["What it means", e.consequence ?? "—"],
            ["Trades it affects", e.affected_n ? `${e.affected_n} open trade(s); ${e.unheld ?? 0} contract(s) not held on Delta, ${e.unmanaged ?? 0} held that no trade owns` : "none open"],
            ["By cause", Object.entries(e.by_cause).map(([k, v]) => `${k} ${gapText(v)}`).join(", ") || "—"],
            ["Where it came from", e.sources.join(", ") || "—"],
            ["What to do", e.action ?? "—"],
          ]} />
        </div>
      </div>
      {e.outside_orders.length ? (
        <>
          <div className="dtk-mini-t">Orders that caused it</div>
          <table className="dtk-mini">
            <thead><tr><th className="l">Order</th><th className="l">Time (IST)</th><th className="l">Side</th><th>Size</th><th>Price</th><th className="l">Type</th><th className="l">Placed from</th></tr></thead>
            <tbody>{e.outside_orders.map((o) => (
              <tr key={o.order_id} className="ext"><td className="l">{o.order_id}</td><td className="l">{o.when}</td><td className="l">{sideText(o.side)}</td>
                <td>{o.size}</td><td>{price(o.price)}</td><td className="l">{(o.order_type ?? "").replace("_order", "")}</td><td className="l">{o.source}</td></tr>))}
            </tbody>
          </table>
        </>
      ) : null}
      {e.affected?.length ? (
        <>
          <div className="dtk-mini-t">Open trades on {e.product}</div>
          <div className="dtk-chips">
            {e.affected.map((t) => (
              <button key={`${t.desk}|${t.trade_id}`} type="button" className="dtk-chip" onClick={() => nav.trace(t.desk, t.trade_id)}
                title={`${nav.deskTitle(t.desk)} · opened ${tIST(t.opened_at)}`}>
                {`${t.strategy ?? t.trade_id} ${sideText(t.side)} ${t.contracts}`}
              </button>
            ))}
          </div>
        </>
      ) : null}
      <button type="button" className="dtk-link" aria-expanded={steps} onClick={() => setSteps((x) => !x)}>
        {steps ? "Hide the steps" : `Every step (${e.steps_n})`}
      </button>
      {steps ? <StepsTable steps={e.steps} /> : null}
    </article>
  );
}

/** Every episode once: the history holds the ongoing ones too (current is the same episodes, with their details). */
function episodesOf(r: Recon): Episode[] {
  const seen = new Set<string>();
  return [...r.current, ...r.history].filter((e) => {
    const k = `${e.product}|${e.start}`;
    return seen.has(k) ? false : (seen.add(k), true);
  });
}

export function ReconTab({ live }: { live: Poll<Live> }) {
  const nav = useNav();
  const now = useNow(5000);
  const rp = usePoll<Recon>(`${TRACKER}/recon`, 15000);
  const r = rp.data;
  const rows = live.data?.recon ?? r?.now ?? [];
  const cols: Col<ReconRow>[] = [
    { key: "product", label: "Instrument", value: (x) => x.product, align: "l", w: 96, render: (x) => <b>{x.product}</b> },
    { key: "status", label: "Status", value: (x) => x.status, align: "l", w: 200, render: (x) => <Light s={x.settling ? "pending" : x.status} map={LIGHT} /> },
    { key: "app", label: "App's trades", value: (x) => x.app, w: 100, render: (x) => signed(x.app), help: "The open trades' net contracts (long +, short −)" },
    { key: "delta", label: "Delta holds", value: (x) => x.delta, w: 96, render: (x) => signed(x.delta) },
    { key: "diff", label: "Difference", value: (x) => x.diff, w: 92, render: (x) => <b className={x.diff ? "down" : ""}>{x.diff ? gapText(x.diff) : "0"}</b>, help: "Delta − app" },
    { key: "held", label: "Held", value: (x) => x.held, w: 64, help: "Contracts of the app's trades that Delta holds" },
    { key: "unheld", label: "Not held", value: (x) => x.unheld, w: 78, help: "Contracts of the app's trades that Delta does not hold" },
    { key: "unmanaged", label: "No trade owns", value: (x) => x.unmanaged, w: 104, help: "Contracts on Delta that no open trade owns" },
    { key: "desks", label: "By desk", value: (x) => x.desks.map((d) => `${d.title} ${signed(d.net)}`).join("; "), align: "l", w: 260,
      render: (x) => x.desks.map((d) => `${d.title} ${signed(d.net)} (${d.trades})`).join(" · ") || "—" },
    { key: "orph", label: "Orphaned orders", value: (x) => x.orphan_orders, w: 112, cls: (x) => (x.orphan_orders ? "down" : "") },
    { key: "bare", label: "Unprotected trades", value: (x) => x.unprotected_trades, w: 122, cls: (x) => (x.unprotected_trades ? "down" : "") },
    { key: "flight", label: "In flight", value: (x) => x.in_flight, w: 72, help: "Trades whose orders are being placed now" },
    { key: "since", label: "Gap seen since", value: (x) => x.gap_seen_at ?? null, align: "l", w: 132, render: (x) => (x.diff && x.gap_seen_at ? tIST(x.gap_seen_at) : "—") },
  ];
  const detCols: Col<Detection>[] = [
    { key: "at", label: "Time (IST)", value: (d) => d.at, align: "l", w: 132, render: (d) => tIST(d.at) },
    { key: "sev", label: "Severity", value: (d) => d.severity, align: "l", w: 100, render: (d) => <Light s={d.severity} map={SEVERITY} /> },
    { key: "kind", label: "Kind", value: (d) => d.kind, align: "l", w: 96 },
    { key: "title", label: "Issue", value: (d) => d.title, align: "l", w: 280 },
    { key: "detail", label: "Evidence", value: (d) => d.detail, align: "l", w: 320 },
    { key: "product", label: "Instrument", value: (d) => d.product, align: "l", w: 88 },
    { key: "desk", label: "Desk", value: (d) => (d.desk ? nav.deskTitle(d.desk) : ""), align: "l", w: 140 },
    { key: "strategy", label: "Strategy", value: (d) => d.strategy, align: "l", w: 86 },
    { key: "impact", label: "Impact", value: (d) => d.impact_usd ?? null, w: 90, render: (d) => <M v={d.impact_usd ?? null} /> },
    { key: "trace", label: "Trade", value: (d) => d.trade_id, align: "l", w: 120, sortable: false,
      render: (d) => (d.desk && d.trade_id ? <button type="button" className="dtk-link" onClick={() => nav.trace(d.desk as string, d.trade_id as string)}>Trace</button> : "—") },
  ];
  const histCols: Col<Episode>[] = [
    { key: "start", label: "Started (IST)", value: (e) => e.start, align: "l", w: 132, render: (e) => tIST(e.start) },
    { key: "end", label: "Ended (IST)", value: (e) => e.end, align: "l", w: 132, render: (e) => (e.ongoing ? <Pill cls="bad">ongoing</Pill> : tIST(e.end)) },
    { key: "dur", label: "Lasted", value: (e) => e.duration_s, w: 96, render: (e) => dur(e.duration_s) },
    { key: "product", label: "Instrument", value: (e) => e.product, align: "l", w: 88 },
    { key: "max", label: "Largest gap", value: (e) => e.max_gap, w: 92 },
    { key: "conf", label: "Cause", value: (e) => e.confidence, align: "l", w: 210, render: (e) => <Confidence c={e.confidence} /> },
    { key: "verdict", label: "What happened", value: (e) => e.verdict, align: "l", w: 420 },
    { key: "src", label: "Source", value: (e) => e.sources.join(", "), align: "l", w: 150 },
  ];
  const outCols: Col<OutsideOrder>[] = [
    { key: "at", label: "Time (IST)", value: (o) => o.at, align: "l", w: 132, render: (o) => tIST(o.at) },
    { key: "id", label: "Order", value: (o) => o.order_id, align: "l", w: 90 },
    { key: "product", label: "Instrument", value: (o) => o.product, align: "l", w: 88 },
    { key: "side", label: "Side", value: (o) => o.side, align: "l", w: 60, render: (o) => <span className={o.side === "buy" ? "up" : "down"}>{sideText(o.side)}</span> },
    { key: "size", label: "Size", value: (o) => o.size, w: 60 },
    { key: "px", label: "Price", value: (o) => o.price, w: 92, render: (o) => price(o.price) },
    { key: "type", label: "Type", value: (o) => (o.order_type ?? "").replace("_order", ""), align: "l", w: 80 },
    { key: "ro", label: "Reduce-only", value: (o) => (o.reduce_only ? "yes" : "no"), w: 90 },
    { key: "fills", label: "Fills", value: (o) => o.fills, w: 56 },
    { key: "fee", label: "Fees", value: (o) => o.fee, w: 84, render: (o) => <M v={o.fee === null ? null : -o.fee} /> },
    { key: "src", label: "Placed from", value: (o) => o.source, align: "l", w: 170 },
  ];
  const bad = rows.filter((x) => x.status !== "matched");
  return (
    <>
      <div className="dtk-callout" role="note">
        <b>Read only.</b> This tab finds a difference between Delta&apos;s account and the app&apos;s trades and shows its cause
        and evidence; it never sends, closes or cancels an order. The controls that act on a mismatch are unchanged, in the
        caution at the top of the desks&apos; page (switch to <i>Main Desk</i> above).
      </div>
      <Section title="Each instrument now" poll={live.data ? live : rp} every={live.data ? "every 2 s" : "every 15 s"} staleAfter={20}
        sub="Delta nets every desk's trades in a product into one position; the app's open trades in it should add up to the same number.">
        <div className="dtk-stats tight">
          {(["matched", "pending", "partial", "mismatch"] as const).map((k) => (
            <Stat key={k} k={LIGHT[k].word} v={<><span aria-hidden="true">{LIGHT[k].dot}</span>{" "}{rows.filter((x) => (x.settling ? "pending" : x.status) === k).length}</>} />
          ))}
          <Stat k="Mismatch history" v={r ? r.history_n : "…"} sub="episodes in the history read" />
        </div>
        <DataTable rows={rows} cols={cols} rowKey={(x) => x.product} name="delta-app-vs-delta" caption="App vs Delta by instrument"
          sort={{ key: "diff", dir: -1 }} rowCls={(x) => (x.status === "mismatch" ? "bad" : x.status === "partial" ? "warn" : "")}
          empty="No position on Delta and no open trade in the app." page={50} />
        {!bad.length && rows.length ? <p className="dtk-note">Every instrument matches.</p> : null}
      </Section>

      <Section title="Current mismatches: cause and evidence" poll={rp} every="every 15 s" staleAfter={90}
        sub="Worked out from Delta's own fills and orders, step by step: which order changed the account, who sent it, and which of the app's trades it touches. Where the records cannot establish the cause, it says so.">
        {r ? (r.current.length ? r.current.map((e) => <EpisodeCard key={`${e.product}|${e.start}`} e={e} now={now} />)
          : <Empty>No mismatch now.</Empty>) : null}
      </Section>

      <Section title="Issues found on each trade" poll={rp} every="every 15 s"
        sub="Duplicates, missing or extra contracts, prices and fees that differ from Delta's fills, reversals by an outside order, trades the app records but Delta never filled.">
        {r ? <DataTable rows={r.detections} cols={detCols} rowKey={(d) => `${d.kind}|${d.at}|${d.trade_id ?? d.product ?? ""}`} name="delta-detections"
          caption="Issues found" sort={{ key: "at", dir: -1 }} rowCls={(d) => (d.severity === "critical" ? "bad" : "")} empty="No issue found." /> : null}
      </Section>

      <Section title="Mismatch history" poll={rp} every="every 15 s"
        sub={r ? `Every episode in the history read (Delta's fills from ${tIST(r.fills_from)}, ${r.fills_n} fills).${Object.keys(r.gap_at_history_start).length ? ` A gap already open when that history starts: ${Object.entries(r.gap_at_history_start).map(([k, v]) => `${k} ${gapText(v)}`).join(", ")}.` : ""}` : undefined}>
        {r ? <DataTable rows={episodesOf(r)} cols={histCols} rowKey={(e) => `${e.product}|${e.start}`} name="delta-mismatch-history"
          caption="Mismatch history" sort={{ key: "start", dir: -1 }} expand={(e) => <StepsTable steps={e.steps} />}
          empty="No mismatch in the history read." /> : null}
      </Section>

      <Section title="Orders placed outside this app" poll={rp} every="every 15 s"
        sub="Orders on the account that no trade here records: Delta's website or mobile app, or another program using the API keys.">
        {r ? <DataTable rows={r.outside} cols={outCols} rowKey={(o) => o.order_id} name="delta-outside-orders" caption="Orders outside this app"
          sort={{ key: "at", dir: -1 }} rowCls={() => "ext"} empty="No order outside this app in the history read." /> : null}
      </Section>
    </>
  );
}

// ── Activity Timeline ────────────────────────────────────────────────────────────────────────────────────────────

export function TimelineTab({ range, filters }: { range: Range; filters: Filters }) {
  const nav = useNav();
  const [groups, setGroups] = useState<string[]>([]);
  const [product, setProduct] = useState(filters.product);
  const [desk, setDesk] = useState(filters.desk);
  const [strategy, setStrategy] = useState(filters.strategy);
  const [severity, setSeverity] = useState("");
  const [qText, setQText] = useState(filters.q);
  const [q, setQ] = useState(filters.q);
  const [older, setOlder] = useState<TEvent[]>([]);
  const [olderMore, setOlderMore] = useState<{ more: boolean; next: number | null } | null>(null);
  const [loadingOlder, setLoadingOlder] = useState(false);
  const [open, setOpen] = useState<string | null>(null);
  useEffect(() => {
    const t = setTimeout(() => setQ(qText.trim()), 400);
    return () => clearTimeout(t);
  }, [qText]);
  const base = { from: range.from, to: range.to, groups: groups.join(","), product, desk, strategy, severity, q };
  const path = `${TRACKER}/timeline${qs({ ...base, limit: 300 })}`;
  const tl = usePoll<Timeline>(path, 15000);
  useEffect(() => { setOlder([]); setOlderMore(null); }, [path]);
  const d = tl.data;
  const events = useMemo(() => {
    const seen = new Set<string>();
    return [...(d?.events ?? []), ...older].filter((e) => (seen.has(e.id) ? false : (seen.add(e.id), true)));
  }, [d, older]);
  const more = olderMore ? olderMore.more : d?.more;
  const next = olderMore ? olderMore.next : d?.next_before;
  const loadOlder = async () => {
    if (!next) return;
    setLoadingOlder(true);
    try {
      const x = (await apiFetch(`${TRACKER}/timeline${qs({ ...base, limit: 300, before: next })}`)) as Timeline;
      setOlder((o) => [...o, ...x.events]);
      setOlderMore({ more: x.more, next: x.next_before });
    } finally {
      setLoadingOlder(false);
    }
  };
  const toggle = (g: string) => setGroups((x) => (x.includes(g) ? x.filter((y) => y !== g) : [...x, g]));
  let lastDay = "";
  return (
    <Section title="Activity timeline" poll={tl} every="every 15 s" staleAfter={90}
      sub={<>Everything that happened on the account, newest first: signals and decisions, orders, fills, the position, stops and targets, orders from outside this app, funding, App vs Delta, the connection and the switches. Click an event for its evidence.{d?.orders_capped ? " (Only the newest orders were read: narrow the dates to see older ones.)" : ""}</>}>
      <div className="dtk-filters">
        <div className="dtk-chips" role="group" aria-label="Event groups">
          {Object.entries(d?.groups ?? {}).map(([k, t]) => (
            <button key={k} type="button" className={`dtk-chip${groups.includes(k) ? " on" : ""}`} aria-pressed={groups.includes(k)} onClick={() => toggle(k)}>
              {t}{d?.counts[k] !== undefined ? <small>{` ${d.counts[k]}`}</small> : null}
            </button>
          ))}
          {groups.length ? <button type="button" className="dtk-link" onClick={() => setGroups([])}>All groups</button> : null}
        </div>
        <div className="dtk-tbl-bar">
          <input className="dtk-search" type="search" value={qText} onChange={(e) => setQText(e.target.value)} placeholder="Search events" aria-label="Search events" />
          <Select label="Instrument" value={product} set={setProduct} options={["BTCUSD", "ETHUSD", "XAUTUSD"]} />
          <Select label="Desk" value={desk} set={setDesk} options={nav.desks} />
          <input className="dtk-search sm" value={strategy} onChange={(e) => setStrategy(e.target.value.trim().toUpperCase())} placeholder="Strategy" aria-label="Strategy" />
          <Select label="Severity" value={severity} set={setSeverity} options={[["critical", "Critical"], ["warning", "Warning"], ["info", "Info"]]} />
          <span className="dtk-tbl-n">{d ? `${events.length} of ${d.matched} shown` : ""}</span>
        </div>
      </div>
      {d && !events.length ? <Empty>No event in this range with these filters.</Empty> : null}
      <ol className={`dtk-tl${tl.changing ? " dtk-dim" : ""}`}>
        {events.map((e) => {
          const day = e.when.slice(0, 11);
          const head = day !== lastDay ? <li className="dtk-tl-day" key={`d|${day}`}>{day}</li> : null;
          lastDay = day;
          const tk = e.trade_key ? splitKey(e.trade_key) : null;
          const isOpen = open === e.id;
          const sev = SEVERITY[e.severity] ?? SEVERITY.info;
          return [head, (
            <li key={e.id} className={`dtk-tl-ev ${sev.cls}${isOpen ? " open" : ""}`}>
              <button type="button" className="dtk-tl-row" aria-expanded={isOpen} onClick={() => setOpen(isOpen ? null : e.id)}>
                <span className="dtk-tl-t">{e.when.slice(12)}</span>
                <span className="dtk-tl-sev" title={sev.word} aria-label={sev.word}>{sev.dot}</span>
                <span className="dtk-tl-g">{d?.groups[e.group] ?? e.group}</span>
                <span className="dtk-tl-title">{e.title}{e.detail ? <small>{e.detail}</small> : null}</span>
                <span className="dtk-tl-tags">{[e.product, e.desk_title, e.strategy].filter(Boolean).join(" · ")}</span>
              </button>
              {isOpen ? (
                <div className="dtk-tl-x">
                  <KV items={[["When (IST)", e.when], ["Kind", e.kind], ["Severity", sev.word], ["Source", e.source], ["Order", e.order_id], ["Fill", e.fill_id],
                    ["Trade", e.trade_key], ...(e.data ? Object.entries(e.data).map(([k, v]) => [k, typeof v === "object" ? JSON.stringify(v) : String(v)] as [string, string]) : [])]} />
                  {tk ? <button type="button" className="dtk-btn" onClick={() => nav.trace(tk.desk, tk.id)}>Trace this trade</button> : null}
                </div>
              ) : null}
            </li>
          )];
        })}
      </ol>
      {more && next ? (
        <div className="dtk-more">
          <button type="button" className="dtk-btn" disabled={loadingOlder} onClick={loadOlder}>{loadingOlder ? "Reading…" : "Load older events"}</button>
        </div>
      ) : null}
    </Section>
  );
}

// ── Trace Trade ──────────────────────────────────────────────────────────────────────────────────────────────────

const STEP_CLS: Record<string, string> = { ok: "ok", info: "info", warn: "warn", bad: "bad", error: "bad", warning: "warn" };
const cellText = (v: unknown) => (v === null || v === undefined || v === "" ? "—" : typeof v === "object" ? JSON.stringify(v) : String(v));

function RawTable({ rows, cols }: { rows: Record<string, unknown>[]; cols: [string, string, ((v: unknown) => string)?][] }) {
  if (!rows.length) return <p className="dtk-note">None.</p>;
  return (
    <div className="dtk-scroll-x">
      <table className="dtk-mini">
        <thead><tr>{cols.map(([k, l]) => <th key={k} className="l">{l}</th>)}</tr></thead>
        <tbody>{rows.map((r, i) => <tr key={i}>{cols.map(([k, , f]) => <td key={k} className="l">{f ? f(r[k]) : cellText(r[k])}</td>)}</tr>)}</tbody>
      </table>
    </div>
  );
}

export function TraceDrawer({ desk, id, onClose }: { desk: string; id: string; onClose: () => void }) {
  const m = useMoney();
  const nav = useNav();
  const tp = usePoll<Trace>(`${TRACKER}/trace${qs({ desk, id })}`, 30000);
  const t = tp.data;
  const row = t?.row;
  const ts = (v: unknown) => (typeof v === "number" ? tIST(v) : cellText(v));
  return (
    <Drawer title={`Trace trade · ${nav.deskTitle(desk)} · ${id}`} onClose={onClose} wide>
      {tp.err ? <div className="dtk-err" role="alert">{tp.missing ? "This trade is not in the real-money records (or the tracker is not on the server yet)." : `Could not read it: ${tp.err}`}</div> : null}
      {!t ? <p className="dtk-note">{tp.loading ? "Reading the trade, its orders, fills and ledger…" : ""}</p> : (
        <div className="dtk-trace">
          {row ? (
            <div className="dtk-stats tight">
              <Stat k="Strategy" v={row.strategy} sub={row.strategy_name ?? undefined} />
              <Stat k="Trade" v={`${row.direction} ${row.contracts} ${row.product}`} sub={row.status} />
              <Stat k="Entry → exit" v={`${price(row.entry_px)} → ${price(row.exit_px)}`} sub={dur(row.held_s)} />
              <Stat k="Net P&L" v={<M v={row.status === "closed" ? row.net : row.unrealised} />} sub={row.status === "closed" ? <>gross <M v={row.gross} /> · fees {m.fmt(row.fees, { signed: false })}</> : "unrealised"} />
              <Stat k="The app's own net" v={<M v={row.app_net} />} />
              <Stat k="How it closed" v={t.how_closed ?? row.how} />
            </div>
          ) : null}
          <div className="dtk-two">
            <div>
              <div className="dtk-mini-t">Its life, step by step</div>
              <ol className="dtk-steps">
                {t.steps.map((s, i) => (
                  <li key={i} className={STEP_CLS[s.kind] ?? "info"}>
                    <span className="dtk-steps-t">{s.when}</span>
                    <b>{s.what}</b>
                    {s.detail ? <span>{s.detail}</span> : null}
                    {s.evidence ? (
                      <details><summary>Evidence</summary><pre>{JSON.stringify(s.evidence, null, 2)}</pre></details>
                    ) : null}
                  </li>
                ))}
              </ol>
            </div>
            <div>
              <div className="dtk-mini-t">Latency</div>
              <KV items={Object.entries(t.latency).map(([k, v]) => [k.replace(/_s$/, "").replace(/_/g, " "), v === null ? "—" : `${v.toFixed(v < 10 ? 2 : 1)} s`] as [string, string])} />
              <div className="dtk-mini-t">Best and worst while open</div>
              {t.extremes ? (
                <KV items={[["Best price", cellText(t.extremes.best_px)], ["Worst price", cellText(t.extremes.worst_px)],
                  ["Most in profit (MFE)", <M key="f" v={t.extremes.mfe_usd as number | null} />], ["Most in loss (MAE)", <M key="a" v={t.extremes.mae_usd as number | null} />],
                  ["From", `${cellText(t.extremes.candles)} candles of ${cellText(t.extremes.resolution)}`], ["Note", cellText(t.extremes.note)]]} />
              ) : <p className="dtk-note">Not available (Delta&apos;s candles for the trade could not be read).</p>}
              <div className="dtk-mini-t">Client order id</div>
              <p className="dtk-note"><code>{t.client_order_id_base}</code>{" "}+ the role&apos;s suffix: how Delta&apos;s orders are matched to this trade.</p>
            </div>
          </div>
          <div className="dtk-mini-t">{`Delta's orders for it (${t.orders.length})`}</div>
          <RawTable rows={t.orders} cols={[["_id", "Order"], ["at", "Placed (IST)", ts], ["side", "Side"], ["size", "Size"], ["filled", "Filled"], ["otype", "Type"],
            ["stype", "Stop type"], ["stop_px", "Trigger"], ["limit_px", "Limit"], ["avg", "Avg"], ["state", "State"], ["cancel", "Cancel reason"], ["fee", "Fee"], ["cid", "Client id"]]} />
          <div className="dtk-mini-t">{`Delta's fills (${t.fills.length})`}</div>
          <RawTable rows={t.fills} cols={[["_id", "Fill"], ["at", "Time (IST)", ts], ["side", "Side"], ["size", "Size"], ["price", "Price"], ["fee", "Fee"],
            ["role", "Liquidity"], ["order_id", "Order"], ["pos_after", "Position after"], ["o_src", "Source"]]} />
          <div className="dtk-mini-t">{`Wallet entries (${t.ledger.length})`}</div>
          <RawTable rows={t.ledger as unknown as Record<string, unknown>[]} cols={[["id", "Entry"], ["at", "Time (IST)", ts], ["kind_text", "Kind"], ["amount", "Amount"], ["gst", "GST"], ["balance", "Balance after"]]} />
          <details className="dtk-raw"><summary>The trade record</summary><pre>{JSON.stringify(t.record, null, 2)}</pre></details>
        </div>
      )}
    </Drawer>
  );
}
