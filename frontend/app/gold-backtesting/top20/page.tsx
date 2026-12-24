"use client";

// Gold BACKTESTING -> Top 20 strategies (25 Dec 2026), the module's child page, as the owner asked: "I want for this top 20, add it as the sub
// module data" and "add this top 20 of top 20 versions for the paper trading in this module". The 20 best gold strategies of 1 June - 18
// December 2026: each one's original and its 20 best versions on the module's board, the 50 best of those 400 month by month and day by day,
// and the 400 on paper. Data: /gbt/top20.json (gbData.ts). Its own code split: the parent page links here with prefetch off.
import { useEffect, useMemo, useState } from "react";
import { tone } from "../../premium-strategies/format";
import GbBoard from "../GbBoard";
import { ChildHeader, count, FileState, GbBanner, GbStyles, nameOf, pc, setQuery, useGbFile, useRows } from "../GbShell";
import PaperBoards from "../PaperBoards";
import type { BtRow, GbFile, GbIndex } from "../gbData";
import { TopDays, TopMonths } from "./TopTables";

type View = "tables" | "months" | "december" | "november" | "paper";
const TABS: { id: View; label: string }[] = [
  { id: "tables", label: "The 20 tables" },
  { id: "months", label: "Top 50 · month by month" },
  { id: "december", label: "December, day by day" },
  { id: "november", label: "November, day by day" },
  { id: "paper", label: "Paper trading" },
];

/** The 20 tables: all 420 rows on one board, or one strategy's original and its best 20 in their own order. */
function Tables({ rows, index, sid, pick, lev, setLev }: {
  rows: BtRow[]; index: GbIndex; sid: string; pick: (sid: string) => void; lev: 1 | 10; setLev: (x: 1 | 10) => void;
}) {
  const sids = useMemo(() => [...new Set(rows.map((r) => r.s))], [rows]);       // the file's order: the 20 strategies as ranked
  const one = sids.includes(sid) ? sid : "all";
  const shown = useMemo(() => (one === "all" ? rows : rows.filter((r) => r.s === one)), [rows, one]);
  const s = index.studies.find((x) => x.id === "own")?.strategies.find((x) => x.sid === one);
  const versions = rows.filter((r) => r.v !== "original").length;
  return (
    <>
      <div className="ps-chips" role="tablist" aria-label="Which table">
        <button type="button" role="tab" aria-selected={one === "all"} className={`ps-chip${one === "all" ? " on" : ""}`} onClick={() => pick("all")}>{`All ${rows.length} in one board`}</button>
        {sids.map((x, i) => (
          <button key={x} type="button" role="tab" aria-selected={one === x} title={nameOf(index, x)} className={`ps-chip${one === x ? " on" : ""}`} onClick={() => pick(x)}>{`${i + 1}. ${x}`}</button>
        ))}
      </div>
      {s ? (
        <p className="gb-p">
          <b>{`${sids.indexOf(one) + 1}. ${one} ${nameOf(index, one)}.`}</b>
          {` The original and the best ${shown.length - 1} of its ${count(s.rows)} versions; ${count(s.up)} of the ${count(s.rows)} made money and ${count(s.beat)} beat the original. The original made `}
          <b className={tone(s.orig[0])}>{pc(s.orig[0])}</b>{" at 1x and "}<b className={tone(s.orig[1])}>{pc(s.orig[1])}</b>{` at 10x; the best version, ${s.best[0]}, `}
          <b className={tone(s.best[1])}>{pc(s.best[1])}</b>{" and "}<b className={tone(s.best[2])}>{pc(s.best[2])}</b>.
        </p>
      ) : (
        <p className="gb-p">
          {`The ${sids.length} strategies that made the most from 1 June to 18 December 2026, each with its best 20 of 500 changed versions: ${rows.length - versions} originals and ${versions} versions. Pick a strategy to see its own table.`}
        </p>
      )}
      <GbBoard key={one} rows={shown} lev={lev} setLev={setLev} order={one === "all" ? "rank" : "given"} rules={index.rules}
        what={one === "all" ? "the 20 originals and their best 20 versions" : `${one}, the original and its best ${shown.length - 1}`}
        title={one === "all" ? `All ${rows.length}: ${rows.length - versions} originals and ${versions} versions` : `${one}: the original and its best ${shown.length - 1} versions`} />
    </>
  );
}

export default function GoldTop20Page() {
  const index = useGbFile<GbIndex>("index");
  const [view, setView] = useState<View | null>(null);       // from the address (?tab=months, ?s=SF0466), once the page is on screen
  const [sid, setSid] = useState("all");
  const [lev, setLev] = useState<1 | 10>(1);                 // the board's and the months table's
  const [dayLev, setDayLev] = useState<1 | 10>(10);          // the day tables were asked for at 10x
  useEffect(() => {
    const q = new URLSearchParams(window.location.search);
    const tab = q.get("tab");
    setSid(q.get("s") ?? "all");
    setView(TABS.find((t) => t.id === tab)?.id ?? "tables");
  }, []);
  const file = useGbFile<GbFile>(view && view !== "paper" ? "top20" : null);
  const x = index.data;
  const none = useMemo<GbIndex>(() => ({ made: "", studies: [], rules: {} }), []);
  const rows = useRows(x ? file.data : null, x ?? none);
  const open = (v: View, s = sid) => {
    setView(v); setSid(s);
    setQuery({ tab: v === "tables" ? undefined : v, s: v === "tables" && s !== "all" ? s : undefined });
  };
  return (
    <div className="ps-page gb">
      <ChildHeader
        parent={{ href: "/gold-backtesting", label: "Gold BACKTESTING" }}
        title="Top 20 strategies"
        subtitle="The 20 gold strategies that made the most from 1 June to 18 December 2026, each with its 20 best versions: their tables, their months, their days and their paper trades."
      />
      <GbBanner paper={view === "paper"} />
      <div className="ps-tabs" role="tablist" aria-label="Top 20 strategies">
        {TABS.map((t) => (
          <button key={t.id} type="button" role="tab" aria-selected={view === t.id} className={`ps-tab${view === t.id ? " on" : ""}`} onClick={() => open(t.id)}>{t.label}</button>
        ))}
      </div>
      {view === "paper" ? <PaperBoards index={x} start="gold_tuned_versions" />
        : !x || !rows || !view ? <FileState what="The top 20 tables" error={index.error ?? file.error} retry={() => { if (index.error) index.retry(); if (file.error) file.retry(); }} />
          : view === "tables" ? <Tables rows={rows} index={x} sid={sid} pick={(s) => open("tables", s)} lev={lev} setLev={setLev} />
            : view === "months" ? <TopMonths rows={rows} index={x} lev={lev} setLev={setLev} />
              : <TopDays key={view} rows={rows} index={x} lev={dayLev} setLev={setDayLev} ym={view === "december" ? "2026-12" : "2026-11"} />}
      <GbStyles />
    </div>
  );
}
