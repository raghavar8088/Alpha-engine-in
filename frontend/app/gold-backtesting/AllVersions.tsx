"use client";

// Gold BACKTESTING -> All versions in one list (25 Dec 2026): every original and every version of the four studies in one table, with the
// filters and the sort working on ALL of them, 100 rows a page. The list (all.json) carries each row's figures but no trades; "View all
// details" reads that strategy's own file for them. The table sorts itself: the site-wide sorter (components/SortableTables.tsx) would only
// reorder the 100 rows on screen, so every head cell opts out of it with a hidden data-sort-mark, and data-lbf-off keeps the leaderboard
// bar (components/leaderboard/LeaderboardTools.tsx) away.
import { useCallback, useDeferredValue, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import GlassPanel from "../../components/GlassPanel";
import { TopScrollbar } from "../../components/TopScrollbar";
import { tone } from "../premium-strategies/format";
import GbDetails from "./GbDetails";
import { count, FileState, nameOf, pc, shortName, useGbFile } from "./GbShell";
import { CAPITAL, loadStudyFile, openRow, STUDY_IDS, type BtRow, type GbAll, type GbAllRow, type GbIndex, type StudyId } from "./gbData";
import LongBody from "../../components/leaderboard/LongBody";

const PAGE = 100;
const MONTHS = ["Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec (1–18)"];
const SHORT: Record<StudyId, string> = { own: "Own rules", exits: "Exits, filters", first: "First study", n281: "SF0451 N281" };
const version = (r: GbAllRow) => (r[2] === "original" ? "Original" : r[2]);
/** Rs 10 lakh's result in lakh of rupees: the list keeps two decimals of the %, so whole rupees would claim too much. */
const lakh = (pct: number) => `${pct > 0 ? "+" : pct < 0 ? "−" : ""}₹${((Math.abs(pct) * CAPITAL) / 1e7).toFixed(2)} lakh`;

type Col = {
  key: string; head: ReactNode; csv: string; tip?: string;
  at: (r: GbAllRow) => number | string | null;      // what it sorts by, and the CSV's value
  td: (r: GbAllRow) => ReactNode;                   // the whole cell
  first?: "asc" | "desc";                            // which way the first click sorts (numbers: the best on top)
};
const pctCol = (key: string, head: ReactNode, csv: string, at: (r: GbAllRow) => number | null, tip?: string): Col => ({
  key, head, csv, at, tip, td: (r) => <td key={key} className={tone(at(r))}>{at(r) == null ? <span className="gb-dim">—</span> : pc(at(r))}</td>,
});
const moneyCol = (key: string, head: ReactNode, csv: string, at: (r: GbAllRow) => number, tip: string): Col => ({
  key, head, csv, at, tip,
  td: (r) => <td key={key} className={tone(at(r))}><b>{pc(at(r))}</b><span className="gb-rs">{lakh(at(r))}</span></td>,
});

function columns(index: GbIndex): Col[] {
  return [
    { key: "s", head: "Strategy", csv: "Strategy", first: "asc", at: (r) => r[1],
      td: (r) => <td key="s" className="l gb-stick" title={nameOf(index, r[1])}><span className="gb-sid">{r[1]}</span><span className="gb-nm">{shortName(nameOf(index, r[1]))}</span></td> },
    { key: "v", head: "Version", csv: "Version", first: "asc", at: (r) => (r[2] === "original" ? "" : r[2]),
      td: (r) => <td key="v" className="l gb-stick2"><span className="gb-ver">{version(r)}</span></td> },
    { key: "st", head: "Study", csv: "Study", first: "asc", at: (r) => r[0],
      td: (r) => <td key="st" className="l">{SHORT[STUDY_IDS[r[0]]]}<span className="gb-nm">{index.studies.find((x) => x.id === STUDY_IDS[r[0]])?.date}</span></td> },
    moneyCol("p1", "Result at 1x", "Result at 1x (%)", (r) => r[5], "Net result on Rs 10 lakh, 1 June to 18 December 2026, every result reinvested, after all costs"),
    moneyCol("p10", "Result at 10x", "Result at 10x (%)", (r) => r[6], "The same trades with every position ten times as large"),
    { key: "w", head: "What changes", csv: "What changes", first: "asc", at: (r) => (r[2] === "original" ? "The strategy as it is" : r[16] || null),
      td: (r) => <td key="w" className="w">{r[2] === "original" ? "The strategy as it is" : r[16] || <span className="gb-dim">—</span>}</td> },
    { key: "n", head: "Trades", csv: "Trades", at: (r) => r[3], td: (r) => <td key="n">{count(r[3])}</td> },
    { key: "win", head: "Win rate", csv: "Win rate (%)", at: (r) => r[4], td: (r) => <td key="win">{r[4] == null ? <span className="gb-dim">—</span> : `${r[4].toFixed(1)}%`}</td> },
    { key: "up", head: "Months up (of 7)", csv: "Months up (of 7)", at: (r) => r[10], td: (r) => <td key="up">{r[10]}</td> },
    ...MONTHS.map((m, i): Col => ({
      key: `m${i}`, head: m, csv: `${m} at 1x (%)`, tip: "The month's result at 1x", at: (r) => r[11][i],
      td: (r) => <td key={`m${i}`} className={tone(r[11][i])}>{r[11][i] == null ? <span className="gb-dim">no trades</span> : pc(r[11][i])}</td>,
    })),
    pctCol("f1", "Deepest fall, 1x", "Deepest fall at 1x (%)", (r) => r[7], "The largest fall from a high of the account, counted when trades close"),
    { key: "f10", head: "Deepest fall, 10x", csv: "Deepest fall at 10x (%)", tip: "The same at 10x; an account that fell to 1% of its start is wiped out", at: (r) => r[8],
      td: (r) => <td key="f10" className={tone(r[8])}>{pc(r[8])}{r[9] && <span className="gb-rs">wiped out</span>}</td> },
    pctCol("q", "On spot gold", "Same months on spot gold, 1x (%)", (r) => r[12], "The same months on a second gold price (spot gold), at 1x"),
    pctCol("a", "2009–2020", "2009 to 2020 on spot gold, 1x (%)", (r) => r[13], "June 2009 to December 2020 on spot gold, at 1x"),
    pctCol("b", "2021–May 2026", "2021 to May 2026 on spot gold, 1x (%)", (r) => r[14], "January 2021 to May 2026 on spot gold, at 1x"),
    pctCol("z", "Slow fills, 1.5x costs", "Slow fills and 1.5 times the costs, 1x (%)", (r) => r[15], "June to December 2026 again, with slow fills and every cost 1.5 times as high"),
  ];
}

const compare = (a: number | string | null, b: number | string | null, dir: 1 | -1): number => {
  if (a == null || b == null) return a == null ? (b == null ? 0 : 1) : -1;            // nothing known sinks, whichever way it sorts
  return (typeof a === "number" && typeof b === "number" ? a - b : String(a).localeCompare(String(b), "en", { numeric: true })) * dir;
};
const quote = (v: number | string | null) => (v == null ? "" : typeof v === "number" ? String(v) : `"${v.replace(/"/g, '""')}"`);

export default function AllVersions({ index, lev }: { index: GbIndex; lev: 1 | 10 }) {
  const file = useGbFile<GbAll>("all");
  const cols = useMemo(() => columns(index), [index]);
  const [study, setStudy] = useState<number | "all">("all");
  const [sid, setSid] = useState("all");
  const [text, setText] = useState("");
  const query = useDeferredValue(text);
  const [least, setLeast] = useState(20);
  const [profit, setProfit] = useState(false);
  const [six, setSix] = useState(false);
  const [sort, setSort] = useState<{ key: string; dir: 1 | -1 }>({ key: "p1", dir: -1 });
  const [page, setPage] = useState(0);
  const boxRef = useRef<HTMLDivElement>(null);

  const rows = file.data?.rows;
  const inStudy = useMemo(() => {
    const n: Record<string, number> = { all: rows?.length ?? 0 };
    rows?.forEach((r) => { n[r[0]] = (n[r[0]] ?? 0) + 1; });
    return n;
  }, [rows]);
  const sids = useMemo(() => [...new Set((rows ?? []).filter((r) => study === "all" || r[0] === study).map((r) => r[1]))]
    .sort((a, b) => a.localeCompare(b, "en", { numeric: true })), [rows, study]);
  const wanted = sid !== "all" && !sids.includes(sid) ? "all" : sid;         // a strategy the picked study does not have
  const found = useMemo(() => {
    const words = query.toLowerCase().split(/\s+/).filter(Boolean);
    const col = cols.find((c) => c.key === sort.key) ?? cols[3];
    const hits = (rows ?? []).filter((r) => (study === "all" || r[0] === study) && (wanted === "all" || r[1] === wanted) && r[3] >= least
      && (!profit || r[5] > 0) && (!six || r[10] >= 6)
      && (!words.length || ((hay) => words.every((w) => hay.includes(w)))(`${r[1]}-${r[2]} ${r[1]} ${r[2]} ${nameOf(index, r[1])} ${r[16]}`.toLowerCase())));
    return hits.map((r) => ({ r, k: col.at(r) })).sort((x, y) => compare(x.k, y.k, sort.dir)).map((x) => x.r);
  }, [rows, cols, study, wanted, query, least, profit, six, sort, index]);

  useEffect(() => { setPage(0); }, [study, wanted, query, least, profit, six, sort]);
  const pages = Math.max(1, Math.ceil(found.length / PAGE));
  const at = Math.min(page, pages - 1);
  const shown = found.slice(at * PAGE, (at + 1) * PAGE);
  const go = (p: number) => { setPage(p); boxRef.current?.scrollTo({ top: 0 }); };
  const by = (c: Col) => setSort((s) => (s.key === c.key ? { key: c.key, dir: s.dir === 1 ? -1 : 1 } : { key: c.key, dir: c.first === "asc" ? 1 : -1 }));

  // "View all details": the row's strategy file holds its trades
  const [opened, setOpened] = useState<BtRow | null>(null);
  const [wait, setWait] = useState<string | null>(null);
  const [openErr, setOpenErr] = useState<string | null>(null);
  const close = useCallback(() => setOpened(null), []);
  const open = async (r: GbAllRow) => {
    const key = `${r[0]}|${r[1]}|${r[2]}`;
    setWait(key); setOpenErr(null);
    try {
      const f = await loadStudyFile(STUDY_IDS[r[0]], r[1]);
      const row = f.rows.find((x) => x.v === r[2]);
      if (!row) throw new Error(`${r[1]} ${r[2]} is not in its file.`);
      setOpened(openRow(f, row, shortName(nameOf(index, r[1]))));
    } catch (e) {
      setOpenErr(e instanceof Error ? e.message : "Could not read this version's trades.");
    } finally {
      setWait(null);
    }
  };

  const download = () => {
    const head = ["#", ...cols.map((c) => c.csv), "Wiped out at 10x on"];
    const body = found.map((r, i) => [i + 1, ...cols.map((c) => (c.key === "st" ? SHORT[STUDY_IDS[r[0]]] : c.key === "v" ? version(r) : c.at(r))), r[9] || null].map(quote).join(","));
    const url = URL.createObjectURL(new Blob([`\uFEFF${head.map(quote).join(",")}\r\n${body.join("\r\n")}\r\n`], { type: "text/csv;charset=utf-8" }));
    const a = document.createElement("a");
    a.href = url; a.download = `gold-backtesting-${found.length}-versions.csv`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 10_000);
  };

  if (!rows) return <FileState what="All versions in one list" error={file.error} retry={file.retry} />;
  const pager = (
    <div className="gb-pager">
      <button type="button" className="gb-btn" disabled={at === 0} onClick={() => go(at - 1)}>‹ Previous</button>
      <span>{`Page ${count(at + 1)} of ${count(pages)}`}</span>
      <button type="button" className="gb-btn" disabled={at >= pages - 1} onClick={() => go(at + 1)}>Next ›</button>
      <span>{found.length ? `rows ${count(at * PAGE + 1)} to ${count(at * PAGE + shown.length)} of ${count(found.length)}` : "no rows"}</span>
    </div>
  );
  return (
    <>
      <div className="ps-chips" role="tablist" aria-label="Which study">
        <button type="button" role="tab" aria-selected={study === "all"} className={`ps-chip${study === "all" ? " on" : ""}`} onClick={() => setStudy("all")}>
          {`All studies · ${count(inStudy.all)}`}
        </button>
        {STUDY_IDS.map((id, i) => (inStudy[i] ? (
          <button key={id} type="button" role="tab" aria-selected={study === i} className={`ps-chip${study === i ? " on" : ""}`} onClick={() => setStudy(i)}>
            {`${index.studies.find((x) => x.id === id)?.tab ?? SHORT[id]} · ${count(inStudy[i])}`}
          </button>
        ) : null))}
      </div>
      <GlassPanel title="All versions in one list" note="1 Jun – 18 Dec 2026 · Rs 10 lakh each · after all costs">
        <p className="gb-p">
          {`Every original and version of the ${index.studies.length} studies: ${count(rows.length)} rows. An original is listed once for each study it is in. Click a column's name to sort all of them by it.`}
        </p>
        <div className="gb-filters">
          <label>Strategy{" "}
            <select value={wanted} onChange={(e) => setSid(e.target.value)}>
              <option value="all">{`All ${sids.length}`}</option>
              {sids.map((x) => <option key={x} value={x}>{`${x} · ${shortName(nameOf(index, x))}`}</option>)}
            </select>
          </label>
          <label>Search{" "}
            <input type="search" value={text} placeholder="V285, stop 2x, no Friday…" onChange={(e) => setText(e.target.value)} />
          </label>
          <label>Trades{" "}
            <select value={least} onChange={(e) => setLeast(Number(e.target.value))}>
              {[0, 10, 20, 50].map((n) => <option key={n} value={n}>{n ? `${n} or more` : "any number"}</option>)}
            </select>
          </label>
          <label><input type="checkbox" checked={profit} onChange={(e) => setProfit(e.target.checked)} />In profit only</label>
          <label><input type="checkbox" checked={six} onChange={(e) => setSix(e.target.checked)} />Up in 6 or more months</label>
          <button type="button" className="gb-btn" disabled={!found.length} onClick={download}>{`Download these ${count(found.length)} rows (CSV)`}</button>
        </div>
        {openErr && <p className="ps-foot ps-neg" role="alert">{openErr}</p>}
        <TopScrollbar target={boxRef} />
        <div className="gb-box" ref={boxRef} data-lbf-off="">
          <table className="gb-tbl">
            <thead>
              <tr>
                <th scope="col">#<span data-sort-mark="" hidden /></th>
                {cols.map((c) => {
                  const on = sort.key === c.key;
                  const cls = c.key === "s" ? "l gb-stick" : c.key === "v" ? "l gb-stick2" : c.key === "st" ? "l" : c.key === "w" ? "w" : "";
                  return (
                    <th key={c.key} scope="col" className={`gb-sortable ${cls}`} title={c.tip} onClick={() => by(c)}
                      aria-sort={on ? (sort.dir === 1 ? "ascending" : "descending") : "none"}>
                      <button type="button">{c.head}</button>
                      <span className={`gb-arrow${on ? " on" : ""}`} aria-hidden="true">{on ? (sort.dir === 1 ? "▲" : "▼") : "▲▼"}</span>
                      <span data-sort-mark="" hidden />
                    </th>
                  );
                })}
                <th scope="col">Details<span data-sort-mark="" hidden /></th>
              </tr>
            </thead>
            <LongBody rows={shown}>
              {(r, i) => {
                const key = `${r[0]}|${r[1]}|${r[2]}`;
                return (
                  <tr key={key} className={r[2] === "original" ? "gb-orig" : undefined}>
                    <td className="gb-dim">{count(at * PAGE + i + 1)}</td>
                    {cols.map((c) => c.td(r))}
                    <td>
                      <button type="button" className="gb-btn" disabled={wait !== null} onClick={() => open(r)} aria-label={`View all details of ${r[1]} ${version(r)}`}>
                        {wait === key ? "Opening…" : "View all details"}
                      </button>
                    </td>
                  </tr>
                );
              }}
            </LongBody>
          </table>
        </div>
        {pager}
        {!found.length && <p className="ps-foot">No version matches these filters.</p>}
        <p className="ps-foot">
          Months are at 1x. &quot;On spot gold&quot; is the same months on a second gold price; if it is far below the 1x column, trust that version less.
        </p>
      </GlassPanel>
      {opened && <GbDetails row={opened} lev={lev} rules={index.rules} onClose={close} />}
    </>
  );
}
