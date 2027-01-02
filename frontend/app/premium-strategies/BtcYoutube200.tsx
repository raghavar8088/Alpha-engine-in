"use client";

// Bitcoin from YouTube, 200 more (27 Dec 2026, the owner: "i want 200 more bitcoin trading strategies, extract from the youtube then add it to the
// premium strategy module for the paper trading", then "for 1 create 10 optimized version strategies, do it for all the 200 strategies then push all the
// strategies to the paper trading"). One tab, two boards:
//   Original strategies            the live board of the two hundred accounts (Segments.tsx, handed in as children), then their rules and videos
//   10 Optimized Versions of each  two thousand more accounts. What each has made stands in its original's account (`versions`, written every five
//                                  minutes by premium-paper-service/btc200/desk.py); what it changes and its test are in /yv200/versions.json, read
//                                  once when the tab opens. The table sorts and filters all of them itself, 100 rows a page.
// Rules: ./btcYoutube200Data.ts. Paper only: nothing here can place an order.
import { Fragment, memo, useCallback, useDeferredValue, useEffect, useMemo, useState, type ReactNode } from "react";
import GlassPanel from "../../components/GlassPanel";
import { ScrollBox } from "../../components/TopScrollbar";
import { PAPER, type RowPick } from "../../components/leaderboard/lbRegistry";
import { RowPickMark } from "../../components/leaderboard/RowPick";
import DayByDay, { type DbdTarget } from "./DayByDay";
import type { Account, Summary } from "./PaperDesk";
import { YV_RULES, YV_VIDEOS, type YvRule } from "./btcYoutube200Data";
import { YV_START } from "./btcYoutube200Start";
import { DayStrip, loadTrades, type StripDay } from "./dailyStrip";
import { extraOf, figuresOf, type FactorCol, type Facts } from "./factorMath";
import { FACTOR_COLS, FactorTds, factorCsv, factorCsvHeads } from "./factors";
import { versionSums } from "./verData";
import { MONTHS, inr, istTime, pct, rupees, tone } from "./format";

const CAPITAL = 1_000_000, PAGE = 100, OF_EACH = 10;
const IN = new Intl.NumberFormat("en-IN");
const long = (iso: string) => `${+iso.slice(8, 10)} ${MONTHS[+iso.slice(5, 7) - 1]} ${iso.slice(0, 4)}`;
const RULES = new Map(YV_RULES.map((r) => [r[0], r]));

/** The chart of a rule in minutes: "15m", "4h", "1d". */
const minutes = (tf: string) => Number(tf.slice(0, -1)) * (tf.endsWith("d") ? 1440 : tf.endsWith("h") ? 60 : 1);
const inWords = (tf: string) => { const n = Number(tf.slice(0, -1)), u = tf.endsWith("d") ? "day" : tf.endsWith("h") ? "hour" : "minute"; return `${n} ${u}${n > 1 ? "s" : ""}`; };
const CHARTS: [string, (m: number) => boolean][] = [
  ["All charts", () => true],
  ["1 to 5 minutes", (m) => m <= 5],
  ["10 to 45 minutes", (m) => m > 5 && m < 60],
  ["1 to 12 hours", (m) => m >= 60 && m < 1440],
  ["1 day or longer", (m) => m >= 1440],
];

// -- the tests on past prices --------------------------------------------------------------------------------------------------------------------------

/** Trades, win rate %, result % (after costs, no leverage), deepest fall %. */
type Test = [number, number | null, number, number];
type Tests = { chosen: [string, string]; short: [string, string]; unseen: [string, string]; btc: { chosen: number; short: number; unseen: number };
  /** an original's two tests, then its versions: what each changes, its chart, its two tests */
  s: Record<string, { o: [Test, Test]; v: [string, string, Test, Test][] }> };

let asked: Promise<Tests> | null = null;
function loadTests(): Promise<Tests> {
  asked ??= fetch("/yv200/versions.json").then((r) => { if (!r.ok) throw new Error(`The versions' file could not be read (${r.status}).`); return r.json() as Promise<Tests>; })
    .catch((e) => { asked = null; throw e; });
  return asked;
}

const test = (t: Test) => (t[0] ? `${pct(t[2], 1)}, ${IN.format(t[0])} trades, ${t[1]?.toFixed(0)}% won, deepest fall ${t[3].toFixed(0)}%` : "no trade");

// -- the rules -----------------------------------------------------------------------------------------------------------------------------------------

const SEARCHED = YV_RULES.map((r) => [r[0], r[1], r[3], r[5], r[6], r[7], r[8], YV_VIDEOS[r[9]]?.join(" ") ?? ""].join(" ").toLowerCase());
const wordsOf = (s: string) => s.toLowerCase().split(/\s+/).filter(Boolean);

function Rule({ r, tests }: { r: YvRule; tests: Tests | null }) {
  const [id, name, , chart, side, entry, stop, exit, filled, video] = r;
  const [channel, title] = YV_VIDEOS[video] ?? ["", ""];
  const t = tests?.s[id]?.o;
  return (
    <details className="yv-rule">
      <summary>
        <span className="yv-id">{id}</span>
        <span className="yv-name">{name}</span>
        <span className="yv-tags"><span>{r[2]}</span><span>{side}</span></span>
      </summary>
      <dl>
        <div><dt>Chart</dt><dd>{chart}</dd></div>
        <div><dt>Entry</dt><dd>{entry}</dd></div>
        <div><dt>Stop</dt><dd>{stop}</dd></div>
        <div><dt>Exit</dt><dd>{exit}</dd></div>
        {filled && <div><dt>Not in the video</dt><dd>{filled}</dd></div>}
        {t && tests && <div><dt>On past prices</dt><dd>{`${long((minutes(r[2]) < 5 ? tests.short : tests.chosen)[0])} to ${long(tests.chosen[1])}: ${test(t[0])}. ${long(tests.unseen[0])} to ${long(tests.unseen[1])}: ${test(t[1])}.`}</dd></div>}
        <div><dt>Video</dt><dd><a href={`https://www.youtube.com/watch?v=${video}`} target="_blank" rel="noreferrer">{title || "Watch on YouTube"}</a>{channel && ` · ${channel}`}</dd></div>
      </dl>
    </details>
  );
}

function Charts({ chart, set }: { chart: number; set: (i: number) => void }) {
  return (
    <div className="ps-chips" role="group" aria-label="Chart">
      {CHARTS.map(([words], i) => (
        <button key={words} type="button" aria-pressed={chart === i} className={`ps-chip${chart === i ? " on" : ""}`} onClick={() => set(i)}>{words}</button>
      ))}
    </div>
  );
}

function Rules({ tests }: { tests: Tests | null }) {
  const [chart, setChart] = useState(0);
  const [find, setFind] = useState("");
  const shown = useMemo(() => {
    const words = wordsOf(find);
    return YV_RULES.filter((r, i) => CHARTS[chart][1](minutes(r[2])) && words.every((w) => SEARCHED[i].includes(w)));
  }, [chart, find]);
  return (
    <div id="btc-youtube-200-rules">
      <GlassPanel title={`The ${YV_RULES.length} strategies and their rules`} note={`${Object.keys(YV_VIDEOS).length} YouTube videos · BTCUSD on Delta Exchange · ₹10,00,000 each at 1x`}>
        <ul className="yv-notes">
          <li><b>None of them is proven.</b> They trade as their videos teach them; only their trades from now on show which ones work.</li>
          <li><b>Where a video leaves something open,</b> the missing part was set for the account and is named in the rule.</li>
          <li>Paper only: these accounts place no real orders.</li>
        </ul>
        <div className="yv-bar">
          <input type="search" value={find} onChange={(e) => setFind(e.target.value)} placeholder="Search a rule, an indicator, a channel" aria-label="Search the strategies" />
          <Charts chart={chart} set={setChart} />
          <span className="yv-count" role="status">{shown.length} of {YV_RULES.length}</span>
        </div>
        <div className="yv-list">
          {shown.map((r) => <Rule key={r[0]} r={r} tests={tests} />)}
          {!shown.length && <p className="yv-none">No strategy matches. Clear the search or choose another chart.</p>}
        </div>
      </GlassPanel>
    </div>
  );
}

// -- the versions --------------------------------------------------------------------------------------------------------------------------------------

/** [version, money, return %, closed, won, open side (1, -1, 0), open result, today's result, deepest fall %, last entry, its last days with a result] */
type Live = [string, number, number, number, number, number, number, number, number, number | null, [string, number][]];
type Rec = { id: string; of: string; name: string; what: string; chart: string; min: number; text: string; pnl: number; ret: number; trades: number; wins: number; side: number; open: number; today: number;
  fall: number; days: StripDay[]; seen: Test; unseen: Test; f: Facts };
/** Its deepest fall and the two years the choice had not seen are columns of their own. */
const HAS: FactorCol[] = ["dd", "oos"];
/** {version: [closed trades, rupees won, rupees lost, weeks in profit, weeks, the squares, the biggest winners]} (premium-paper-service/fast_board/factors.py) */
type Sums = Record<string, number[]>;
const NO_DAYS: StripDay[] = [];
function factsOf(id: string, x: Sums | null, trades: number, net: number, fall: number): Facts {
  const s = x?.[id], won = s?.[1] ?? null, lost = s?.[2] ?? null;
  return { closed: trades ? s?.[0] ?? trades : 0, realised: (won ?? 0) - (lost ?? 0), net, won, lost, capital: CAPITAL, days: trades ? null : NO_DAYS, x: s ? extraOf(s.slice(5)) : null, weeks: s ? [s[3], s[4]] : undefined, ddPct: fall };
}
const NONE: [string, number][] = [];

function versionsOf(tests: Tests, accounts: Account[], sums: Sums | null): Rec[] {
  const live = new Map<string, Live>();
  accounts.forEach((a) => ((a as Account & { versions?: Live[] }).versions ?? []).forEach((v) => live.set(`${a.id}-${v[0]}`, v)));
  return YV_RULES.flatMap(([of, name]) => (tests.s[of]?.v ?? []).map(([what, chart, seen, unseen], k): Rec => {
    const id = `${of}-V${String(k + 1).padStart(2, "0")}`, v = live.get(id);
    return { id, of, name, what, chart, min: minutes(chart), text: `${id} ${name} ${what}`.toLowerCase(), pnl: v ? v[1] - CAPITAL : 0, ret: v?.[2] ?? 0, trades: v?.[3] ?? 0, wins: v?.[4] ?? 0,
      side: v?.[5] ?? 0, open: v?.[6] ?? 0, today: v?.[7] ?? 0, fall: v?.[8] ?? 0, days: (v?.[10] ?? NONE).map(([date, pnl]) => ({ date, pnl })), seen, unseen, f: factsOf(id, sums, v?.[3] ?? 0, v ? v[1] - CAPITAL : 0, v?.[8] ?? 0) };
  }));
}

type New = "exp" | "pf" | "t" | "rdd" | "cons" | "top5";
type By = "id" | "pnl" | "today" | "trades" | "win" | "fall" | "seen" | "unseen" | New;
const VALUE: Record<By, (r: Rec) => number | null> = {
  id: () => 0, pnl: (r) => (r.trades || r.side ? r.pnl : null), today: (r) => (r.trades || r.side ? r.today : null), trades: (r) => r.trades, win: (r) => (r.trades ? r.wins / r.trades : null),
  fall: (r) => (r.trades ? r.fall : null), seen: (r) => (r.seen[0] ? r.seen[2] : null), unseen: (r) => (r.unseen[0] ? r.unseen[2] : null),
  exp: (r) => (r.f.x ? figuresOf(r.f).exp : null), pf: (r) => figuresOf(r.f).pf ?? null, t: (r) => figuresOf(r.f).t ?? null, rdd: (r) => figuresOf(r.f).rdd ?? null, top5: (r) => figuresOf(r.f).top5 ?? null,
  cons: (r) => { const w = figuresOf(r.f).cons; return w ? w[0] / w[1] : null; },
};
type Pick = "all" | "up" | "down" | "open" | "none" | "held";
const PICKS: [Pick, string, (r: Rec) => boolean][] = [
  ["all", "All", () => true], ["up", "In profit", (r) => r.pnl > 0], ["down", "In loss", (r) => r.pnl < 0], ["open", "Open now", (r) => r.side !== 0],
  ["none", "No trade yet", (r) => !r.trades && !r.side], ["held", "In profit in the unseen years", (r) => r.unseen[2] > 0],
];
const stampOf = (r: Rec) => `${r.trades}|${r.pnl}|${r.side}`;
const tradesOf = (r: Rec) => loadTrades(r.id, stampOf(r));

const Row = memo(function Row({ r, at, onOpen }: { r: Rec; at: number; onOpen: (id: string) => void }) {
  const pick = useMemo<RowPick>(() => ({ board: "premium-yv200-versions", id: r.id, code: r.id, name: r.what, market: "Bitcoin", capital: CAPITAL, words: PAPER, net: r.pnl - r.open, trades: r.trades,
    stamp: stampOf(r), load: () => tradesOf(r) }), [r]);
  const any = r.trades > 0 || r.side !== 0;
  const old = (t: Test) => (<>{t[0] ? pct(t[2], 1) : "—"}<div className="pd-sub">{t[0] ? `${IN.format(t[0])} trades, ${t[1]?.toFixed(0)}% won` : "no trade"}</div></>);
  return (
    <tr>
      <td className="yv-at"><RowPickMark pick={pick} />{IN.format(at)}</td>
      <td className="yv-what">
        <div><span className="pd-id">{r.id}</span> {r.what}</div>
        <div className="pd-sub">{`Version of ${r.of}: ${r.name}`}</div>
        <button type="button" className="ps-chip dbd-open" title="Its paper trading day by day: P&L, curve, win rates, drawdown and every trade, and its rules" onClick={() => onOpen(r.id)}>View all details</button>
      </td>
      <td>{inWords(r.chart)}</td>
      <td><span className={`yv-pill${r.side ? " on" : ""}`}>{r.side > 0 ? "Buy open" : r.side < 0 ? "Sell open" : r.trades ? "Waiting" : "No trade yet"}</span></td>
      <td className={tone(any ? r.pnl : null)}>{any ? inr(r.pnl) : "—"}{r.side ? <div className="pd-sub">{`${inr(r.open)} still open`}</div> : null}</td>
      <td className={tone(any ? r.ret : null)}>{any ? pct(r.ret) : "—"}</td>
      <td className={tone(any ? r.today : null)}>{any ? inr(r.today) : "—"}</td>
      <td>{IN.format(r.trades)}</td>
      <td>{r.trades ? `${((100 * r.wins) / r.trades).toFixed(1)}%` : "—"}</td>
      <td>{r.days.length ? <DayStrip days={r.days} capital={CAPITAL} max={7} /> : "—"}</td>
      <td>{r.trades ? `${r.fall.toFixed(1)}%` : "—"}</td>
      <FactorTds f={r.f} skip={HAS} />
      <td className={tone(r.seen[0] ? r.seen[2] : null)}>{old(r.seen)}</td>
      <td className={`yv-new ${tone(r.unseen[0] ? r.unseen[2] : null)}`}>{old(r.unseen)}</td>
    </tr>
  );
});

function saveCsv(name: string, rows: (string | number | null)[][]) {
  const q = (v: string | number | null) => { const s = v == null ? "" : String(v); return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s; };
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([`\uFEFF${rows.map((r) => r.map(q).join(",")).join("\r\n")}\r\n`], { type: "text/csv;charset=utf-8" }));
  a.download = name;
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 10000);
}

const share = (n: number, of: number) => (of ? `${Math.round((100 * n) / of)}%` : "—");
const mean = (x: number[]) => (x.length ? x.reduce((s, v) => s + v, 0) / x.length : 0);

function Versions({ tests, accounts, err }: { tests: Tests | null; accounts: Account[]; err: string | null }) {
  const [pick, setPick] = useState<Pick>("all");
  const [chart, setChart] = useState(0);
  const [find, setFind] = useState("");
  const [best, setBest] = useState(false);
  const [sort, setSort] = useState<{ by: By; dir: 1 | -1 }>({ by: "pnl", dir: -1 });
  const [page, setPage] = useState(0);
  const [openId, setOpenId] = useState<string | null>(null);
  const words = useDeferredValue(find);
  const [sums, setSums] = useState<Sums | null>(null);
  useEffect(() => {                                      // with every new answer of the desk
    let on = true;
    versionSums().then((x) => { if (on && x) setSums(x); });
    return () => { on = false; };
  }, [accounts]);
  const recs = useMemo(() => (tests ? versionsOf(tests, accounts, sums) : []), [tests, accounts, sums]);
  const found = useMemo(() => { const w = wordsOf(words); return recs.filter((r) => CHARTS[chart][1](r.min) && w.every((x) => r.text.includes(x))); }, [recs, words, chart]);
  const list = useMemo(() => {
    const v = VALUE[sort.by], fits = PICKS.find((p) => p[0] === pick)![2];
    // no value: always last. Equal: the better one in the unseen years, then its number
    const l = found.filter(fits).map((r) => [v(r), r] as const).sort(([a, p], [b, q]) => (sort.by === "id" ? sort.dir * p.id.localeCompare(q.id)
      : a === b ? q.unseen[2] - p.unseen[2] || p.id.localeCompare(q.id) : a == null ? 1 : b == null ? -1 : sort.dir * (a > b ? 1 : -1))).map((x) => x[1]);
    if (!best) return l;
    const had = new Set<string>();
    return l.filter((r) => !had.has(r.of) && had.add(r.of));
  }, [found, pick, best, sort]);
  const all = useMemo(() => {
    const sum = (f: (r: Rec) => number) => recs.reduce((s, r) => s + f(r), 0), then = recs.filter((r) => r.unseen[0]), from = tests ? Object.values(tests.s).map((x) => x.o[1]).filter((t) => t[0]) : [];
    return { pnl: sum((r) => r.pnl), open: recs.filter((r) => r.side).length, openPnl: sum((r) => r.open), trades: sum((r) => r.trades), wins: sum((r) => r.wins), today: sum((r) => r.today),
      up: recs.filter((r) => r.pnl > 0).length, down: recs.filter((r) => r.pnl < 0).length, none: recs.filter((r) => !r.trades && !r.side).length,
      later: share(then.filter((r) => r.unseen[2] > 0).length, then.length), each: mean(then.map((r) => r.unseen[2])),
      origLater: share(from.filter((t) => t[2] > 0).length, from.length), origEach: mean(from.map((t) => t[2])) };
  }, [recs, tests]);
  const open = useCallback((id: string) => setOpenId(id), []);
  const close = useCallback(() => setOpenId(null), []);
  const target = useMemo<DbdTarget | null>(() => {
    const r = openId ? recs.find((x) => x.id === openId) : null, o = r && RULES.get(r.of);
    if (!r || !o || !tests) return null;
    const from = r.min < 5 ? tests.short : tests.chosen;
    return { id: r.id, name: r.what, capital: CAPITAL, market: "Bitcoin", channel: `Version of ${r.of}: ${r.name}`, stamp: stampOf(r),
      own: { load: () => tradesOf(r), basis: "the money the account started with", source: "Paper trading on Delta Exchange's live BTCUSD prices, after its fees, slippage and funding; no real order is placed." },
      extra: (
        <dl className="yv-more">
          <div><dt>This version</dt><dd>{r.what}</dd></div>
          <div><dt>The strategy</dt><dd>{`${o[1]} (${o[3]}). Entry: ${o[5]} Stop: ${o[6]} Exit: ${o[7]}`}</dd></div>
          <div><dt>{`${long(from[0])} to ${long(from[1])}`}</dt><dd>{`${test(r.seen)}. It was chosen on these years, so this part proves nothing.`}</dd></div>
          <div><dt>{`${long(tests.unseen[0])} to ${long(tests.unseen[1])}`}</dt><dd>{`${test(r.unseen)}. The choice had not seen these years.`}</dd></div>
        </dl>
      ) };
  }, [openId, recs, tests]);

  if (err && !tests) return <GlassPanel title="10 Optimized Versions of each"><p className="ps-foot ps-neg">{err}</p></GlassPanel>;
  if (!tests) return <GlassPanel title="10 Optimized Versions of each"><p className="ps-foot">Loading the versions…</p></GlassPanel>;
  const pages = Math.max(1, Math.ceil(list.length / PAGE)), at = Math.min(page, pages - 1), shown = list.slice(at * PAGE, (at + 1) * PAGE);
  const go = <T,>(f: (v: T) => void) => (v: T) => { f(v); setPage(0); };
  const by = (k: By) => { setPage(0); setSort((s) => (s.by === k ? { by: k, dir: s.dir === 1 ? -1 : 1 } : { by: k, dir: k === "id" || k === "fall" ? 1 : -1 })); };
  const head = (k: By, name: string, tip: string, cls = "") => (
    <th className={cls} title={tip} aria-sort={sort.by === k ? (sort.dir === 1 ? "ascending" : "descending") : "none"}>
      <button type="button" className="yv-sort" onClick={() => by(k)}>{name}<span aria-hidden="true" className={sort.by === k ? "on" : ""}>{sort.by === k ? (sort.dir === 1 ? "▲" : "▼") : "▲▼"}</span></button>
      <span data-sort-mark="" hidden />
    </th>
  );
  const plain = (name: string, tip = "") => <th title={tip || undefined}>{name}<span data-sort-mark="" hidden /></th>;
  const tile = (name: string, value: ReactNode, sub: string, cls = "") => (
    <div className="pd-tile"><span className="ps-stat-label">{name}</span><span className={`pd-tile-val ${cls}`}>{value}</span><span className="pd-tile-sub">{sub}</span></div>
  );
  const pager = pages > 1 && (
    <div className="yv-pages">
      <button type="button" className="ps-chip" disabled={at === 0} onClick={() => setPage(at - 1)}>Back</button>
      <span>{`${IN.format(at * PAGE + 1)} to ${IN.format(Math.min((at + 1) * PAGE, list.length))} of ${IN.format(list.length)}`}</span>
      <button type="button" className="ps-chip" disabled={at >= pages - 1} onClick={() => setPage(at + 1)}>Next {PAGE}</button>
    </div>
  );
  const seenYears = `${long(tests.chosen[0])} to ${long(tests.chosen[1])}`, newYears = `${long(tests.unseen[0])} to ${long(tests.unseen[1])}`;
  const download = () => saveCsv(`bitcoin_youtube_versions_${list.length}.csv`, [["Version", "What it changes", "Original", "Original's name", "Chart", "P&L (Rs)", "Of that, still open (Rs)", "Return (%)", "Today (Rs)", "Closed trades", "Win rate (%)", "Deepest fall (%)", ...factorCsvHeads(HAS),
    "Chosen years: return (%)", "Chosen years: trades", "Chosen years: win rate (%)", "Chosen years: deepest fall (%)", "Unseen years: return (%)", "Unseen years: trades", "Unseen years: win rate (%)", "Unseen years: deepest fall (%)"],
    ...list.map((r) => [r.id, r.what, r.of, r.name, inWords(r.chart), r.pnl, r.open, r.ret, r.today, r.trades, r.trades ? Number(((100 * r.wins) / r.trades).toFixed(1)) : null, r.trades ? r.fall : null, ...factorCsv(r.f, HAS),
      ...[r.seen, r.unseen].flatMap((t) => [t[0] ? t[2] : null, t[0], t[1], t[0] ? t[3] : null])])]);
  return (
    <>
      <div className="ps-banner" role="note">
        <span className="ps-pill ps-pill-warn">Paper only</span>
        <span>
          <b>{`${IN.format(recs.length)} versions, each with its own ₹10,00,000 and no leverage, on Delta Exchange's live BTCUSD candles from ${istTime(Date.parse(YV_START) / 1000)} IST.`}</b>
          {` A version is the video's rule with other numbers, another chart, other exits or a filter. The ten best of each strategy were chosen on ${seenYears}. The two years after that were looked at once, after the choice: the blue column is the honest one. None is proven.`}
        </span>
      </div>
      <div className="pd-tiles">
        {tile("Versions", IN.format(recs.length), `${IN.format(all.up)} in profit, ${IN.format(all.down)} in loss, ${IN.format(all.none)} without a trade yet`)}
        {tile("P&L, after costs", inr(all.pnl), `${inr(all.today)} today`, tone(all.pnl))}
        {tile("Open now", IN.format(all.open), all.open ? `${inr(all.openPnl)} so far` : "no open position")}
        {tile("Closed trades", IN.format(all.trades), all.trades ? `${((100 * all.wins) / all.trades).toFixed(1)}% won` : "none yet")}
        {tile("In profit in the unseen years", all.later, `average ${pct(all.each, 1)} an account. Their originals: ${all.origLater}, average ${pct(all.origEach, 1)}. Bitcoin itself ${pct(tests.btc.unseen, 1)}`)}
      </div>
      <GlassPanel title="10 Optimized Versions of each" note={`${IN.format(list.length)} of ${IN.format(recs.length)}`}>
        <div className="ps-chips">
          {PICKS.map(([k, t, f]) => (
            <button key={k} type="button" className={`ps-chip${pick === k ? " on" : ""}`} aria-pressed={pick === k} onClick={() => go(setPick)(k)}>{`${t} · ${IN.format(found.filter(f).length)}`}</button>
          ))}
          <button type="button" className={`ps-chip${best ? " on" : ""}`} aria-pressed={best} title="Of the ten versions of a strategy, only the first in the present order" onClick={() => go(setBest)(!best)}>Best version of each</button>
          <button type="button" className="ps-chip yv-csv" title="Every version the filters leave, not only the rows on this page" onClick={download}>Download CSV</button>
        </div>
        <div className="yv-bar">
          <input type="search" value={find} onChange={(e) => go(setFind)(e.target.value)} placeholder="Find in all versions, e.g. YV-014 or trailing" aria-label="Search the versions" />
          <Charts chart={chart} set={go(setChart)} />
          {pager}
        </div>
        {!list.length ? <p className="yv-none">No version fits. Clear the search or choose another filter.</p> : (<>
          <ScrollBox className="ps-scroll">
            <table className="ps-table yv-table">
              <thead><tr>
                {plain("#", "Its place in the present order")}{head("id", "Version", "What the version changes")}{plain("Chart")}{plain("Status")}
                {head("pnl", "P&L", "Net P&L after all costs, with the open trade at the last price")}{plain("Return", "The P&L as a share of ₹10,00,000")}{head("today", "Today", "Closed today, and the open trade")}
                {head("trades", "Trades", "Closed trades")}{head("win", "Win rate", "Winning trades as a share of its closed trades")}
                {plain("Last days", "One box for each of the last 7 days on which it closed a trade: the number is the day of the month, green in profit, red in loss")}
                {head("fall", "Deepest fall", "The largest fall of the account from its highest value, on paper so far")}
                {FACTOR_COLS.filter(([k]) => !HAS.includes(k)).map(([k, label, say]) => <Fragment key={k}>{head(k as New, label, say)}</Fragment>)}
                {head("seen", "Years it was chosen on", `Its return ${seenYears} (charts under 5 minutes: from ${long(tests.short[0])}). It was chosen on these years, so they always look good`)}
                {head("unseen", "Unseen two years", `Its return ${newYears}: the choice had not seen these years`, "yv-new")}
              </tr></thead>
              <tbody>{shown.map((r, i) => <Row key={r.id} r={r} at={at * PAGE + i + 1} onOpen={open} />)}</tbody>
            </table>
          </ScrollBox>
          {pager}
          <p className="ps-foot">Click a column&apos;s name to sort all versions by it. The tests used the same costs as the paper trading: Delta&apos;s fees, slippage and funding. Results on past prices are no proof for the future.</p>
        </>)}
      </GlassPanel>
      {target && <DayByDay target={target} onClose={close} />}
    </>
  );
}

// -- the tab -------------------------------------------------------------------------------------------------------------------------------------------

export default function BtcYoutube200({ summary, children }: { summary: Summary | null; children: ReactNode }) {
  const [view, setView] = useState<"o" | "v">("o");
  const [tests, setTests] = useState<Tests | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    let on = true;
    loadTests().then((t) => { if (on) { setTests(t); setErr(null); } }).catch((e) => { if (on) setErr(e instanceof Error ? e.message : "The versions' file could not be read."); });
    return () => { on = false; };
  }, [view]);
  const mine = useMemo(() => (summary?.accounts ?? []).filter((a) => a.source === "btc_youtube_200"), [summary]);
  const tab = (k: "o" | "v", name: string, n: number) => (
    <button type="button" role="tab" aria-selected={view === k} className={`yv-tab${view === k ? " on" : ""}`} onClick={() => setView(k)}>{name}<span>{IN.format(n)}</span></button>
  );
  return (
    <div className="yv">
      <div className="yv-tabs" role="tablist" aria-label="Which strategies">
        {tab("o", "Original strategies", YV_RULES.length)}
        {tab("v", "10 Optimized Versions of each", YV_RULES.length * OF_EACH)}
      </div>
      {view === "o" ? <>{children}<Rules tests={tests} /></> : <Versions tests={tests} accounts={mine} err={err} />}
      <style jsx global>{`
        .yv { display: grid; gap: 16px; grid-template-columns: minmax(0, 1fr); }
        .yv-tabs { display: flex; flex-wrap: wrap; gap: 8px; }
        .yv-tab { display: inline-flex; align-items: center; gap: 8px; padding: 9px 16px; border: 1px solid var(--panel-border); border-radius: 999px; background: var(--canvas-soft); color: var(--text-muted); font: inherit; font-size: 13px; font-weight: 700; cursor: pointer; }
        .yv-tab:hover { color: var(--text); }
        .yv-tab.on { color: var(--purple); border-color: var(--purple); background: var(--purple-dim); }
        .yv-tab span { padding: 1px 7px; border-radius: 999px; background: var(--panel); color: var(--text-muted); font-size: 11px; font-weight: 800; }
        .yv-pill { display: inline-block; padding: 3px 9px; border: 1px solid var(--panel-border); border-radius: 999px; background: var(--panel); color: var(--text-muted); font-size: 11px; font-weight: 800; white-space: nowrap; }
        .yv-pill.on { border-color: transparent; background: var(--purple-dim); color: var(--purple); }
        .yv-notes { margin: 0 0 14px; padding: 0 0 0 16px; font-size: 12.5px; line-height: 1.6; color: var(--text-muted); }
        .yv-notes b { color: var(--text); }
        .yv-bar { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; margin: 0 0 10px; }
        .yv-bar input { flex: 1 1 260px; min-width: 0; min-height: 36px; padding: 6px 12px; font: inherit; font-size: 13px; color: var(--text); background: transparent; border: 1px solid var(--panel-border); border-radius: 10px; }
        .yv-bar input:focus-visible { outline: 2px solid var(--accent, currentColor); outline-offset: 1px; }
        .yv-bar .ps-chips { margin: 0; }
        .yv-count { font-size: 12px; color: var(--text-muted); font-variant-numeric: tabular-nums; }
        .yv-rule { border-bottom: 1px solid var(--panel-border); }
        .yv-rule summary { display: grid; grid-template-columns: 62px minmax(0, 1fr) auto; gap: 10px; align-items: baseline; padding: 9px 4px; cursor: pointer; font-size: 13px; list-style: none; }
        .yv-rule summary::-webkit-details-marker { display: none; }
        .yv-rule summary:hover .yv-name { text-decoration: underline; }
        .yv-id { font-size: 11.5px; color: var(--text-muted); font-variant-numeric: tabular-nums; }
        .yv-name { font-weight: 600; }
        .yv-tags { display: flex; gap: 6px; font-size: 11px; color: var(--text-muted); white-space: nowrap; }
        .yv-tags span { padding: 1px 7px; border: 1px solid var(--panel-border); border-radius: 999px; }
        .yv-rule dl, .yv-more { margin: 0 0 12px; padding: 0 4px 0 76px; font-size: 12.5px; line-height: 1.6; }
        .yv-more { margin: 14px 0; padding: 0; }
        .yv-rule dl > div, .yv-more > div { display: grid; grid-template-columns: 116px minmax(0, 1fr); gap: 12px; padding: 3px 0; }
        .yv-more > div { grid-template-columns: 200px minmax(0, 1fr); }
        .yv-rule dt, .yv-more dt { font-weight: 600; }
        .yv-rule dd, .yv-more dd { margin: 0; color: var(--text-muted); overflow-wrap: anywhere; }
        .yv-rule a { text-decoration: underline; }
        .yv-none { margin: 14px 4px; font-size: 13px; color: var(--text-muted); }
        .yv-csv { margin-left: auto; }
        .yv-pages { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 12px; font-size: 13px; color: var(--text-muted); font-variant-numeric: tabular-nums; }
        .yv-pages button:disabled { opacity: .45; cursor: default; }
        .yv-sort { display: inline-flex; align-items: center; gap: 5px; padding: 0; border: 0; background: none; font: inherit; color: inherit; letter-spacing: inherit; text-transform: inherit; text-align: inherit; cursor: pointer; }
        .yv-sort span { font-size: 8.5px; letter-spacing: -1px; opacity: .3; }
        .yv-sort span.on { opacity: 1; }
        .yv-table td { vertical-align: top; }
        .yv-table td.yv-at { color: var(--text-muted); font-variant-numeric: tabular-nums; }
        .yv-table th:nth-child(2), .yv-table td.yv-what { text-align: left; }
        .yv-table td.yv-what { min-width: 400px; max-width: 560px; white-space: normal; line-height: 1.5; }
        .yv-table td.yv-what .pd-sub { max-width: none; }
        .yv-table .dst { text-align: left; }
        td.yv-new, th.yv-new { background: var(--brand-dim); }
        @media (max-width: 640px) {
          .yv .panel-head { flex-wrap: wrap; row-gap: 2px; }
          .yv .panel-note { white-space: normal; }
          .yv-csv { margin-left: 0; }
          .yv-rule summary { grid-template-columns: minmax(0, 1fr); gap: 3px; }
          .yv-rule dl { padding: 0 4px; }
          .yv-rule dl > div, .yv-more > div { grid-template-columns: minmax(0, 1fr); gap: 0; }
          .yv-table td.yv-what { min-width: 240px; }
        }
      `}</style>
    </div>
  );
}
