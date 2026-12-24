"use client";

// Gold BACKTESTING (25 Dec 2026), directly below Gold Desk, as the owner asked: "create a module below the gold desk, name it as the Gold
// BACKTESTING, add this session's backtest data there, pin to pin everything: all the strategies and their versions, all the trades' data;
// it should look like the Premium Strategies module with all the features of its table". Four gold studies of 21-24 Dec 2026, one tab each,
// every version with its own trades (static files under /gbt/, gbData.ts). Its child page holds the top 20 tables (./top20).
// Backtests only: nothing here is live but the Paper trading tab, which only reads the Premium paper desk, and nothing can place an order.
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import GlassPanel from "../../components/GlassPanel";
import PageHeader from "../../components/PageHeader";
import { tone } from "../premium-strategies/format";
import AllVersions from "./AllVersions";
import GbBoard from "./GbBoard";
import { count, FileState, GbBanner, GbStyles, nameOf, pc, setQuery, useGbFile, useRows } from "./GbShell";
import HowTested from "./HowTested";
import PaperBoards from "./PaperBoards";
import { STUDY_IDS, type GbFile, type GbIndex, type GbStudy, type StudyId } from "./gbData";

type View = "originals" | StudyId | "all" | "paper" | "how";
const isStudy = (v: string | null): v is StudyId => STUDY_IDS.includes(v as StudyId);
type BoardProps = { lev: 1 | 10; setLev: (x: 1 | 10) => void; index: GbIndex };

/** The strategies as they are, before any change. */
function Originals({ lev, setLev, index }: BoardProps) {
  const file = useGbFile<GbFile>("originals");
  const rows = useRows(file.data, index);
  if (!rows) return <FileState what="The originals" error={file.error} retry={file.retry} />;
  const up = rows.filter((r) => r.at(1).pct > 0).length;
  return (
    <>
      <p className="gb-p">
        {`The ${rows.length} gold strategies as they trade on the paper desk, before any change. `}
        <b>{`${up} of ${rows.length} made money`}</b>
        {" from 1 June to 18 December 2026 at 1x, after all costs. Their changed versions are in the next tabs."}
      </p>
      <GbBoard rows={rows} lev={lev} setLev={setLev} what="the originals" title={`The ${rows.length} original strategies`} rules={index.rules} order="rank" />
    </>
  );
}

/** One study: a chip per strategy, what the study was, and the picked strategy's original and versions on the board. */
function Study({ study, sid, pick, lev, setLev, index }: BoardProps & { study: GbStudy; sid?: string; pick: (sid: string) => void }) {
  const s = study.strategies.find((x) => x.sid === sid) ?? study.strategies[0];
  const file = useGbFile<GbFile>(`${study.id}/${s.sid}`);
  const rows = useRows(file.data, index);
  const beat = study.strategies.reduce((n, x) => n + x.beat, 0);
  return (
    <>
      <GlassPanel title={study.title} note={study.date}>
        <p className="gb-p">{study.what}</p>
        <p className="gb-p">
          <b>{`${count(study.up)} of the ${count(study.versions)} versions made money and ${count(beat)} beat their original`}</b>
          {` from 1 June to 18 December 2026, at 1x. ${study.luck}`}
        </p>
      </GlassPanel>
      <div className={`ps-chips${study.strategies.length > 24 ? " gb-many" : ""}`} role="tablist" aria-label="Strategies of this study">
        {study.strategies.map((x) => (
          <button key={x.sid} type="button" role="tab" aria-selected={x === s} title={nameOf(index, x.sid)} className={`ps-chip${x === s ? " on" : ""}`} onClick={() => pick(x.sid)}>
            {`${x.sid} · ${count(x.rows)}`}
          </button>
        ))}
      </div>
      <p className="gb-p">
        <b>{`${s.sid} ${nameOf(index, s.sid)}.`}</b>
        {` ${count(s.up)} of its ${count(s.rows)} versions made money, ${count(s.beat)} beat the original. The original made `}
        <b className={tone(s.orig[0])}>{pc(s.orig[0])}</b>{" at 1x and "}<b className={tone(s.orig[1])}>{pc(s.orig[1])}</b>
        {` at 10x; the best version, ${s.best[0]}, `}
        <b className={tone(s.best[1])}>{pc(s.best[1])}</b>{" and "}<b className={tone(s.best[2])}>{pc(s.best[2])}</b>.
      </p>
      {rows ? (
        <GbBoard key={`${study.id}|${s.sid}`} rows={rows} lev={lev} setLev={setLev} what={`${s.sid}, the original and its versions`} title={`${s.sid}: the original and ${count(rows.length - 1)} versions`}
          rules={index.rules} order="rank" />
      ) : <FileState what={`${s.sid}: the original and its versions`} error={file.error} retry={file.retry} />}
    </>
  );
}

export default function GoldBacktestingPage() {
  const index = useGbFile<GbIndex>("index");
  // what is open comes from the address (?tab=all, ?study=own&s=SF0466), read once the page is on screen: null until then
  const [view, setView] = useState<View | null>(null);
  const [picked, setPicked] = useState<Partial<Record<StudyId, string>>>({});      // the strategy last opened in each study's tab
  const [lev, setLev] = useState<1 | 10>(1);
  useEffect(() => {
    const q = new URLSearchParams(window.location.search);
    const st = q.get("study"), s = q.get("s"), tab = q.get("tab");
    if (isStudy(st)) { setView(st); if (s) setPicked({ [st]: s }); } else setView(tab === "all" || tab === "paper" || tab === "how" ? tab : "originals");
  }, []);
  const open = (v: View, s?: string) => {
    setView(v);
    if (isStudy(v)) {
      const sid = s ?? picked[v];
      if (s) setPicked((p) => ({ ...p, [v]: s }));
      setQuery({ study: v, s: sid });
    } else setQuery({ tab: v === "originals" ? undefined : v });
  };

  const x = index.data;
  const sums = useMemo(() => x && { strategies: Object.keys(x.rules).length, versions: x.studies.reduce((n, s) => n + s.versions, 0), trades: x.studies.reduce((n, s) => n + s.trades, 0) }, [x]);
  const tabs: { id: View; label: string }[] = [
    { id: "originals", label: sums ? `All ${sums.strategies} originals` : "All originals" },
    ...(x?.studies ?? []).map((s) => ({ id: s.id, label: s.tab })),
    { id: "all", label: "All versions in one list" },
    { id: "paper", label: "Paper trading" },
    { id: "how", label: "How it was tested" },
  ];
  const study = x?.studies.find((s) => s.id === view);
  return (
    <div className="ps-page gb">
      <PageHeader
        crumb="Gold BACKTESTING"
        title="Gold BACKTESTING"
        subtitle={sums ? `${sums.strategies} gold strategies and ${count(sums.versions)} versions of them, tested on Delta's gold price from 1 June to 18 December 2026 after all costs. All ${count(sums.trades)} trades are here.`
          : "Gold strategies and their versions, tested on Delta's gold price from 1 June to 18 December 2026 after all costs, with every trade."}
      />
      <GbBanner paper={view === "paper"} />
      <div className="ps-tabs" role="tablist" aria-label="Gold BACKTESTING">
        {tabs.map((t) => (
          <button key={t.id} type="button" role="tab" aria-selected={view === t.id} className={`ps-tab${view === t.id ? " on" : ""}`} onClick={() => open(t.id)}>{t.label}</button>
        ))}
        {/* the child page; prefetch off: this page never loads its code or data */}
        <Link href="/gold-backtesting/top20" prefetch={false} className="ps-tab">Top 20 strategies</Link>
      </div>
      {view === "paper" ? <PaperBoards index={x} />
        : !x || !view ? <FileState what="The studies" error={index.error} retry={index.retry} />
          : view === "originals" ? <Originals lev={lev} setLev={setLev} index={x} />
            : view === "all" ? <AllVersions index={x} lev={lev} />
              : view === "how" ? <HowTested index={x} />
                : study && <Study key={study.id} study={study} sid={picked[study.id]} pick={(s) => open(study.id, s)} lev={lev} setLev={setLev} index={x} />}
      <GbStyles />
    </div>
  );
}
