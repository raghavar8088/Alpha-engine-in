"use client";

// The combined view of "See strategies together" (26 Dec 2026): the ticked strategies' equity curve, which of them makes the
// money (untick one there and everything follows), the same figures beside every strategy of the table, the daily boxes and
// the calendar, the days, and every trade of theirs in one list. The Delta Exchange Live Trading page's own view
// (delta-live/Combined.tsx) is its model. Read only. Every figure is togetherFigures.ts's.
import { useDeferredValue, useEffect, useMemo, useRef, useState } from "react";
import EquityCurve, { type EqKind, type EqSeries } from "../../app/delta-live/EquityCurve";
import { DayBlock, DayCalendar } from "../../app/premium-strategies/dailyStrip";
import { REASON_LABEL } from "../../app/premium-strategies/dailyPnl";
import { day, istTime, pct, price } from "../../app/premium-strategies/format";
import { AUTO, flip, moneyOf, plural, rate, setTicked, strategies, tradesRead, useBoards, useTrades, type Board, type Money } from "./Together";
import { PAPER, type RowPick } from "./lbRegistry";
import { byNet, capitalOf, codeOf, dayRows, deepestFall, figOf, nameOf, sumOf, tradesOf, type Fig, type TogDayRow, type TogSum, type TogTrade } from "./togetherFigures";

const tone = (x: number | null | undefined) => (!x ? "" : x > 0 ? "gain" : "loss");

const cut = (s: string, n = 44) => (s.length > n ? `${s.slice(0, n - 1).trimEnd()}…` : s);

/** Why a trade closed, in words. */
function whyOf(r: string | null | undefined): string {
  if (!r) return "—";
  const s = REASON_LABEL[r] ?? (/^[a-z0-9_]+$/i.test(r) ? r.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase()) : r);
  return s.length > 40 ? `${s.slice(0, 38).trimEnd()}…` : s;
}

/** A strategy's net P&L as a bar from the zero line, all on one scale. */
function NetBar({ v, lo, hi }: { v: number; lo: number; hi: number }) {
  const span = hi - lo || 1, zero = (100 * -lo) / span, w = (100 * Math.abs(v)) / span;
  return (
    <span className="tgv-track" aria-hidden="true">
      {v ? <i className={`tgv-fill ${v > 0 ? "up" : "down"}`} style={v > 0 ? { left: `${zero}%`, width: `${w}%` } : { right: `${100 - zero}%`, width: `${w}%` }} /> : null}
      <i className="tgv-zero" style={{ left: `${zero}%` }} />
    </span>
  );
}

export default function TogetherView({ board, onClose }: { board: Board; onClose: () => void }) {
  const v = useBoards();
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const k = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", k);
    box.current?.focus({ preventScroll: true });
    return () => window.removeEventListener("keydown", k);
  }, [onClose]);
  // what was ticked when the view opened stays listed, so one unticked here can be ticked again
  const [opened] = useState(() => board.sel);
  const ticks = board.sel;
  const sel = useDeferredValue(ticks);                    // a tick answers at once; the figures follow
  // eslint-disable-next-line react-hooks/exhaustive-deps -- `v` changes with the rows' records
  const items = useMemo(() => [...opened].map((id) => board.items.get(id)).filter((p): p is RowPick => !!p), [board, opened, v]);
  const [big, setBig] = useState(false);                  // a big selection's trades, once the owner asks
  const got = useTrades(board, items, items.length <= AUTO || big, true);
  // eslint-disable-next-line react-hooks/exhaustive-deps -- `got.turn` says that more was read
  const listed = useMemo(() => items.map((p) => figOf(p, tradesRead(board, p))).sort(byNet), [items, board, got.turn]);
  const picked = useMemo(() => listed.filter((x) => sel.has(x.pick.id)), [listed, sel]);
  const sum = useMemo(() => sumOf(picked), [picked]);
  // eslint-disable-next-line react-hooks/exhaustive-deps -- as above
  const all = useMemo(() => sumOf([...board.items.values()].map((p) => figOf(p, tradesRead(board, p)))), [board, v, got.turn]);
  const missing = useMemo(() => picked.filter((f) => !tradesRead(board, f.pick)).length, [picked, board]);
  const ready = missing === 0;
  const list = useMemo(() => (ready ? tradesOf(picked.map((f) => ({ pick: f.pick, trades: tradesRead(board, f.pick) ?? [] }))) : []), [ready, picked, board]);
  const differs = picked.filter((f) => f.differs);
  const fall = useMemo(() => (ready && !differs.length ? deepestFall(list) : null), [ready, list, differs.length]);
  const n = picked.length;
  const words = items[0]?.words ?? PAPER, usd = !!items[0]?.usd;
  const m = useMemo<Money>(() => moneyOf(usd), [usd]);
  const them = n === 1 ? "this strategy" : `these ${n} strategies`;
  const { cap, what } = useMemo(() => capitalOf(picked), [picked]);
  const wait = sum.known < n;
  const kind = useMemo<EqKind>(() => ({ money: m, unit: usd ? "USD" : "INR", trade: words.trade, after: words.after, day: words.day, lead: words.lead,
    returnTip: (b) => (b ? `Net P&L ÷ ${m(b)}, the capital it is measured on, with no compounding.` : "No capital is recorded to take a return on.") }), [m, usd, words]);
  const series = useMemo<EqSeries[]>(() => {
    const one = (f: Fig): EqSeries => ({ key: f.pick.id, label: cut(`${codeOf(f.pick)}${nameOf(f.pick) ? ` · ${nameOf(f.pick)}` : ""}`), days: f.days, openUsd: f.openPnl,
      openN: f.openN, startedAt: f.startedAt, stats: f.days.length ? { net: f.net, trades: f.trades ?? 0, wins: f.wins ?? 0, maxDd: null, basisUsd: f.pick.capital || null } : null });
    if (n === 1) return [one(picked[0])];
    return [{ key: "sel", label: `All ${n} selected`, days: sum.days, openUsd: sum.openPnl, openN: sum.openN, startedAt: sum.startedAt,
      stats: sum.days.length ? { net: sum.net, trades: sum.trades ?? 0, wins: sum.wins ?? 0, maxDd: fall, basisUsd: cap } : null },
    ...[...picked].sort((a, b) => codeOf(a.pick).localeCompare(codeOf(b.pick), "en", { numeric: true })).map(one)];
  }, [picked, n, sum, cap, fall]);
  const rows = useMemo(() => dayRows(picked, sum.days).reverse(), [picked, sum]);
  const best = picked.find((x) => x.days.length && x.net > 0) ?? null;
  const worst = [...picked].reverse().find((x) => x.days.length && x.net < 0) ?? null;
  const basis = cap ? `${what} (${m(cap)})` : "";

  return (
    <div className="tgv-back" data-lbf-off="" onClick={onClose} role="presentation">
      <div className="tgv-view" ref={box} tabIndex={-1} role="dialog" aria-modal="true" aria-label={`${strategies(n)} together`}
        onClick={(e) => e.stopPropagation()}>
        <header className="tgv-head">
          <h3>{n ? `${strategies(n)} together` : "No strategy ticked"}</h3>
          <button type="button" className="lbp-chip" onClick={onClose}>Close</button>
        </header>
        <p className="tgv-sub">{`${board.name} · ${words.where} · only the strategies you ticked`}</p>

        {n && sum.days.length && !wait ? (
          <p className="tgv-lead">
            {n === 1 ? "It made " : "Together they made "}<b className={tone(sum.net)}>{m(sum.net, true)}</b>
            {cap ? <>{" ("}<b className={tone(sum.net)}>{pct((100 * sum.net) / cap)}</b>{` on ${basis})`}</> : null}
            {sum.trades !== null ? ` from ${plural(sum.trades, `closed ${words.trade}`)}, with ` : ", with "}
            <b className="gain">{plural(sum.up, "win day")}</b>{" and "}<b className="loss">{plural(sum.down, "loss day")}</b>
            {sum.flat ? ` (${sum.flat} flat).` : "."}
            {n > 1 && best ? <>{" The most came from "}<b>{codeOf(best.pick)}</b>{" ("}<b className="gain">{m(best.net, true)}</b>{")"}</> : null}
            {n > 1 && best && worst ? <>{"; "}<b>{codeOf(worst.pick)}</b>{" lost the most ("}<b className="loss">{m(worst.net, true)}</b>{")."}</>
              : n > 1 && best ? "; none of them lost money."
                : n > 1 && worst ? <>{" None of them made money; "}<b>{codeOf(worst.pick)}</b>{" lost the most ("}<b className="loss">{m(worst.net, true)}</b>{")."}</> : null}
          </p>
        ) : null}

        <div className="tgv-two">
          <div className="tgv-curve">
            {n ? (
              <EquityCurve title={`Equity · ${n === 1 ? codeOf(picked[0].pick) : `${n} strategies together`}`} series={series} kind={kind} wait={wait}
                plotNote={`Cumulative net P&L of ${them} only (${usd ? "USD" : "INR"})`} basis={`the closed ${words.trade}s of ${them} only`} />
            ) : <p className="tgv-none">Tick at least one strategy in the list to see its curve, days and trades.</p>}
          </div>
          <div className="tgv-side"><WhoPays listed={listed} ticks={ticks} net={sum.net} board={board} m={m} trade={words.trade} /></div>
        </div>

        {n ? (
          <>
            {n < all.n && all.known === all.n && !wait ? <Beside sum={sum} all={all} m={m} /> : null}
            {sum.days.length ? (
              <div className="tgv-two tgv-days">
                <section className="tgv-card">
                  <DayBlock days={sum.days} capital={cap ?? undefined} money={(x) => m(x, true)}
                    note={`${n === 1 ? "this strategy" : `the ${n} strategies together`}: one box per ${words.day} with a closed ${words.trade}, ${words.after}; hover a box for its day`} />
                  <div className="tgv-cal"><DayCalendar days={sum.days} capital={cap ?? undefined} money={(x) => m(x, true)} basis={basis || undefined} /></div>
                </section>
                <DayTable rows={rows} cap={cap} many={n > 1} m={m} dayWord={words.day} />
              </div>
            ) : wait ? <p className="tgv-none">Reading their days…</p> : null}
            {ready ? <TradeList trades={list} m={m} words={words.trade} unit={usd ? "$" : "₹"} />
              : (
                <section className="tgv-card tgv-wait" role="status">
                  <h4>{`Their ${words.trade}s in one list`}</h4>
                  {items.length > AUTO && !big ? (
                    <>
                      <p>{`The trades of ${strategies(items.length)}. So many are read only when you ask, to keep the server free.`}</p>
                      <button type="button" className="lbp-go" onClick={() => setBig(true)}>Read their trades</button>
                    </>
                  ) : got.failed ? (
                    <>
                      <p>{`The trades of ${strategies(got.failed)} could not be read just now.`}</p>
                      <button type="button" className="lbp-chip" onClick={got.again}>Try again</button>
                    </>
                  ) : <p>{`Reading their trades: ${strategies(missing)} to go…`}</p>}
                </section>
              )}
            {differs.length ? (
              <p className="tgv-foot">{`For ${differs.map((f) => codeOf(f.pick)).join(", ")} the trades listed add up to a different total than the table shows. `
                + "The running total in the list follows the trades; the figures above follow the table's day boxes where it has them."}</p>
            ) : null}
            <p className="tgv-foot">
              {`Every figure is counted as the table's own daily boxes and View all details count it: closed ${words.trade}s, ${words.after}. `
                + (cap ? `Return % is the net P&L ÷ ${basis}. ` : "No return % is shown: no capital is recorded for at least one of them. ")
                + "These are past results: picking the past winners always looks better than what follows."}
            </p>
          </>
        ) : null}
      </div>
      <style jsx global>{`
        .tgv-back { position: fixed; inset: 0; z-index: 1000; display: flex; justify-content: center; align-items: flex-start; overflow-y: auto;
          overscroll-behavior: contain; padding: 24px 16px; background: rgba(8, 14, 30, 0.55); }
        .tgv-view { display: flex; flex-direction: column; gap: 14px; width: 100%; max-width: 1360px; padding: 20px; border: 1px solid var(--panel-border);
          border-radius: 18px; background: var(--canvas); color: var(--text); outline: none; box-shadow: 0 18px 50px rgba(0, 0, 0, 0.25); font-size: 13px; }
        /* its name and Close stay on screen while the view is scrolled (the offset is the backdrop's own padding) */
        .tgv-head { position: sticky; top: -24px; z-index: 5; display: flex; justify-content: space-between; align-items: center; gap: 12px; margin: -20px -20px 0;
          padding: 14px 20px 8px; border-radius: 18px 18px 0 0; background: var(--canvas); }
        .tgv-head h3 { margin: 0; font-family: var(--font-display); font-size: 22px; font-weight: 800; line-height: 1.2; }
        .tgv-sub { margin: -14px 0 0; color: var(--text-muted); }
        .tgv-lead { margin: 0; font-size: 15px; line-height: 1.55; }
        .tgv-lead b { white-space: nowrap; }
        .tgv-two { display: grid; grid-template-columns: minmax(0, 1fr) 390px; gap: 14px; align-items: stretch; }
        .tgv-two.tgv-days { grid-template-columns: minmax(0, 5fr) minmax(0, 7fr); }
        .tgv-curve { min-width: 0; }
        .tgv-view .tgv-curve .eqc.eqc-l .eqc-kpis { grid-template-columns: repeat(3, minmax(0, 1fr)); }
        .tgv-card { min-width: 0; display: flex; flex-direction: column; gap: 10px; padding: 16px 18px; border: 1px solid var(--panel-border); border-radius: 18px;
          background: var(--panel); box-shadow: var(--shadow-sm); }
        .tgv-card h4 { margin: 0; font-size: 15px; font-weight: 800; color: var(--text); }
        .tgv-card p { margin: 0; line-height: 1.5; }
        .tgv-wait { align-items: flex-start; color: var(--text-secondary); }
        .tgv-none { margin: 0; padding: 28px 12px; text-align: center; color: var(--text-muted); }
        .tgv-cal { margin-top: 8px; }
        .tgv-who-h { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px 12px; }
        /* the list is at most as tall as the curve beside it, whatever its length, and scrolls inside */
        .tgv-side { position: relative; min-width: 0; }
        .tgv-side > .tgv-who { position: absolute; top: 0; left: 0; right: 0; max-height: 100%; overflow: hidden; }
        .tgv-who ul { flex: 1 1 auto; min-height: 0; overflow-y: auto; margin: 0 -8px; padding: 0; list-style: none; }
        .tgv-who li + li { border-top: 1px solid var(--panel-border); }
        .tgv-who label { display: grid; grid-template-columns: 18px minmax(0, 1fr) auto; align-items: center; gap: 5px 10px; padding: 9px 8px; cursor: pointer; }
        .tgv-who label:hover { background: var(--canvas-soft); }
        .tgv-who-n { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
        .tgv-who-n b { font-size: 13.5px; }
        .tgv-who-n i { font-style: normal; font-size: 11.5px; color: var(--text-muted); }
        .tgv-who-v { font-family: var(--font-data); font-size: 14.5px; font-variant-numeric: tabular-nums; }
        .tgv-track { grid-column: 2 / 4; position: relative; height: 10px; }
        .tgv-fill { position: absolute; top: 0; bottom: 0; min-width: 2px; }
        .tgv-fill.up { background: var(--gain-solid); border-radius: 0 4px 4px 0; }
        .tgv-fill.down { background: var(--loss-solid); border-radius: 4px 0 0 4px; }
        .tgv-zero { position: absolute; top: -2px; bottom: -2px; width: 1px; background: var(--text-faint); }
        .tgv-who-s { grid-column: 2 / 4; display: flex; flex-wrap: wrap; gap: 0 14px; font-size: 11.5px; line-height: 1.5; color: var(--text-muted); }
        .tgv-who li.off .tgv-who-n, .tgv-who li.off .tgv-who-v, .tgv-who li.off .tgv-track { opacity: 0.45; }
        .tgv-x { overflow-x: auto; border: 1px solid var(--panel-border); border-radius: 12px; }
        .tgv-tall { max-height: 620px; overflow-y: auto; }
        .tgv-dt .tgv-tall { flex: 1 1 0; min-height: 320px; max-height: none; }
        .tgv-t { width: 100%; border-collapse: collapse; font-size: 12.5px; font-variant-numeric: tabular-nums; }
        .tgv-t th, .tgv-t td { padding: 7px 10px; border-bottom: 1px solid var(--panel-border); text-align: right; white-space: nowrap; }
        .tgv-t .l, .tgv-t-two th:first-child { text-align: left; }
        .tgv-t thead th { position: sticky; top: 0; z-index: 1; background: var(--panel-tint, var(--canvas-soft)); font-size: 11.5px; font-weight: 700; color: var(--text-muted); }
        .tgv-t th button { padding: 0; border: 0; background: none; font: inherit; color: inherit; cursor: pointer; }
        .tgv-t th button i { font-style: normal; font-size: 9px; }
        .tgv-t tbody tr:last-child th, .tgv-t tbody tr:last-child td { border-bottom: 0; }
        .tgv-t tbody tr:hover td { background: var(--canvas-soft); }
        .tgv-t tr.open td { background: var(--brand-dim); }
        .tgv-t-two tbody th { font-weight: 700; color: var(--text); }
        .tgv-t-two tr.on th, .tgv-t-two tr.on td { background: var(--brand-dim); font-weight: 800; }
        .tgv-more { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
        .tgv-foot { margin: 0; font-size: 12px; line-height: 1.55; color: var(--text-muted); }
        @media (max-width: 1100px) {
          .tgv-two, .tgv-two.tgv-days { grid-template-columns: minmax(0, 1fr); }
          .tgv-side > .tgv-who { position: static; max-height: 520px; }
          .tgv-dt .tgv-tall { flex: none; max-height: 460px; }
        }
        @media (max-width: 640px) {
          .tgv-back { padding: 8px 6px; }
          .tgv-view { padding: 12px 10px; border-radius: 14px; }
          .tgv-head { top: -8px; margin: -12px -10px 0; padding: 10px 10px 8px; border-radius: 14px 14px 0 0; }
          .tgv-head h3 { font-size: 19px; }
          .tgv-card { padding: 12px; }
          .tgv-lead { font-size: 14px; }
          .tgv-cal .dcal-grid { gap: 3px; }                 /* each day's return in full in a narrow box */
          .tgv-cal .dcal-day { padding: 4px 0; }
          .tgv-cal .dcal-v { font-size: 9px; letter-spacing: -0.02em; }
          .tgv-go { flex: 1 1 auto; }
        }
        .tgv-who input { width: 18px; height: 18px; margin: 0; accent-color: var(--chart-s1); cursor: pointer; }
        .tgv-who input:focus-visible, .tgv-t th button:focus-visible { outline: 2px solid var(--chart-s1); outline-offset: 2px; }
        .tgv-view .gain { color: var(--gain); }
        .tgv-view .loss { color: var(--loss); }
        .tgv-view .lbp-chip.on { border-color: var(--chart-s1); background: var(--brand-dim); color: var(--brand); }
        .tgv-view .lbp-chip span { font-weight: 600; color: var(--text-muted); }
        .tgv-t .tgv-cut { max-width: 230px; overflow: hidden; text-overflow: ellipsis; }
      `}</style>
    </div>
  );
}

/** Which of them makes the money: each one's net P&L as a bar from the same zero line, the most first, with a tick to leave
 *  it out or bring it back. */
function WhoPays({ listed, ticks, net, board, m, trade }: { listed: Fig[]; ticks: ReadonlySet<string>; net: number; board: Board; m: Money; trade: string }) {
  const nets = listed.map((x) => x.net);
  const lo = Math.min(0, ...nets), hi = Math.max(0, ...nets);
  const inList = new Set(listed.map((x) => x.pick.id));
  // the ticks of strategies this view does not list are never touched
  const keep = (ids: string[]) => setTicked(board, [...[...board.sel].filter((x) => !inList.has(x)), ...ids]);
  return (
    <section className="tgv-card tgv-who">
      <div className="tgv-who-h">
        <h4>Which ones make the money</h4>
        <span className="lbp-quick">
          <button type="button" className="lbp-chip" onClick={() => keep(listed.map((x) => x.pick.id))}>{`All ${listed.length}`}</button>
          <button type="button" className="lbp-chip" onClick={() => keep(listed.filter((x) => x.net > 0).map((x) => x.pick.id))}>Only in profit</button>
        </span>
      </div>
      <p className="lbp-dim">Untick one to leave it out: everything here follows.</p>
      <ul>
        {listed.map((x) => {
          const p = x.pick, on = ticks.has(p.id), got = x.days.length > 0, code = codeOf(p);
          const up = x.days.filter((d) => d.pnl > 0).length, down = x.days.filter((d) => d.pnl < 0).length;
          const other = on ? net - x.net : net + x.net;
          return (
            <li key={p.id} className={on ? "" : "off"}>
              <label>
                <input type="checkbox" checked={on} onChange={(e) => flip(board, p.id, e.target.checked)} />
                <span className="tgv-who-n" title={p.name ?? p.id}><b>{code}</b>{nameOf(p) ? <i>{` ${nameOf(p)}`}</i> : null}{p.market ? <i>{` · ${p.market}`}</i> : null}</span>
                <b className={`tgv-who-v ${got ? tone(x.net) : ""}`}>{got ? m(x.net, true) : "—"}</b>
                <NetBar v={x.net} lo={lo} hi={hi} />
                {got ? (
                  <span className="tgv-who-s">
                    {x.trades !== null ? <span>{`${plural(x.trades, "trade")}, ${rate(x.wins, x.trades)} won`}</span> : null}
                    <span>{`${plural(up, "win day")}, ${plural(down, "loss day")}`}</span>
                    {listed.length > 1 ? <span>{`Total ${on ? "without" : "with"} it: ${m(other, true)}`}</span> : null}
                  </span>
                ) : <span className="tgv-who-s">{x.known ? `No closed ${trade} yet` : "Reading its days…"}</span>}
              </label>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

/** The ticked ones' figures beside those of every strategy of the table. */
function Beside({ sum, all, m }: { sum: TogSum; all: TogSum; m: Money }) {
  const line = (k: string, s: TogSum, cls: string) => {
    const d = s.days.length;
    return (
      <tr className={cls}>
        <th scope="row">{k}</th>
        <td className={tone(s.net)}>{d ? m(s.net, true) : "—"}</td>
        <td>{s.trades === null ? "—" : s.trades.toLocaleString("en-US")}</td>
        <td>{rate(s.wins, s.trades)}</td>
        <td className="gain">{s.up}</td>
        <td className="loss">{s.down}</td>
        <td>{d ? `${((100 * s.up) / d).toFixed(0)}%` : "—"}</td>
        <td className={d ? tone(s.net) : ""}>{d ? m(s.net / d, true) : "—"}</td>
        <td className={tone(s.best?.pnl)}>{s.best ? m(s.best.pnl, true) : "—"}</td>
        <td className={tone(s.worst?.pnl)}>{s.worst ? m(s.worst.pnl, true) : "—"}</td>
        <td className={tone(s.fall)}>{d ? m(s.fall, true) : "—"}</td>
      </tr>
    );
  };
  return (
    <section className="tgv-card">
      <h4>{`The ${sum.n} ticked, beside all ${all.n} on this board`}</h4>
      <div className="tgv-x">
        <table className="tgv-t tgv-t-two">
          <thead><tr>{["Strategies", "Net P&L", "Trades", "Trades won", "Win days", "Loss days", "Days won", "A trading day", "Best day", "Worst day", "Deepest fall"].map((k) => (
            <th key={k} title={k === "Deepest fall" ? "The deepest fall of the running total from its peak, at day ends" : k === "A trading day" ? "Net P&L ÷ the days a trade closed" : undefined}>
              {k}<span data-sort-mark="" hidden /></th>))}</tr></thead>
          <tbody>
            {line(`${sum.n} ticked`, sum, "on")}
            {line(`All ${all.n}`, all, "")}
          </tbody>
        </table>
      </div>
    </section>
  );
}

/** Their days, the latest first, each with the strategy that made the most and the one that lost the most that day. */
function DayTable({ rows, cap, many, m, dayWord }: { rows: TogDayRow[]; cap: number | null; many: boolean; m: Money; dayWord: string }) {
  return (
    <section className="tgv-card tgv-dt">
      <h4>{`Day by day (${plural(rows.length, dayWord)})`}</h4>
      <div className="tgv-x tgv-tall">
        <table className="tgv-t">
          <thead><tr><th className="l">Day</th><th>Trades</th><th>Won</th><th>{"Net P&L"}</th>{cap ? <th>Return</th> : null}<th>Running total</th>
            {many ? <><th className="l">Made the most</th><th className="l">Lost the most</th></> : null}</tr></thead>
          <tbody>
            {rows.map((d) => (
              <tr key={d.date}>
                <td className="l" data-sort={d.date}>{day(d.date)}</td>
                <td>{d.trades}</td>
                <td>{d.wins}</td>
                <td className={tone(d.pnl)}>{m(d.pnl, true)}</td>
                {cap ? <td className={tone(d.pnl)}>{pct((100 * d.pnl) / cap)}</td> : null}
                <td className={tone(d.run)}>{m(d.run, true)}</td>
                {many ? (
                  <>
                    <td className="l" data-sort={d.up?.pnl ?? ""}>{d.up ? <>{`${d.up.code} `}<span className="gain">{m(d.up.pnl, true)}</span></> : "—"}</td>
                    <td className="l" data-sort={d.down?.pnl ?? ""}>{d.down ? <>{`${d.down.code} `}<span className="loss">{m(d.down.pnl, true)}</span></> : "—"}</td>
                  </>
                ) : null}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

type Col = { k: string; label: string; l?: boolean; tip?: string; v: (x: TogTrade) => number | string | null };
type Show = "all" | "won" | "lost" | "open";
const PAGE = 100;
/** Every trade of theirs in one list, the latest first. It sorts itself (a head's hidden mark tells the app-wide sorter
 *  so): that one orders the rows on the page, and here only a page of them is drawn. */
function TradeList({ trades, m, words, unit }: { trades: TogTrade[]; m: Money; words: string; unit: string }) {
  const [show, setShow] = useState<Show>("all");
  const [sort, setSort] = useState<{ k: string; dir: 1 | -1 }>({ k: "closed", dir: -1 });
  const [n, setN] = useState(PAGE);
  const count: Record<Show, number> = { all: trades.length, won: trades.filter((x) => !x.open && x.pnl > 0).length,
    lost: trades.filter((x) => !x.open && x.pnl <= 0).length, open: trades.filter((x) => x.open).length };
  const sided = trades.some((x) => x.t.side), named = trades.some((x) => x.t.sym);
  const cols: Col[] = [
    // the list's own order is by day, then by the time each one closed
    { k: "closed", label: "Closed (IST)", l: true, v: (x) => (x.open ? "~" : `${x.t.date}|${x.t.exit_t ?? x.t.entry_t ?? 0}`) },
    { k: "opened", label: "Opened (IST)", l: true, v: (x) => x.t.entry_t ?? null },
    { k: "code", label: "Strategy", l: true, v: (x) => codeOf(x.pick) },
    ...(named ? [{ k: "sym", label: "Instrument", l: true, v: (x: TogTrade) => x.t.sym ?? null }] : []),
    ...(sided ? [{ k: "side", label: "Side", l: true, v: (x: TogTrade) => x.t.side ?? null }] : []),
    { k: "qty", label: "Qty", v: (x) => x.t.qty ?? null },
    { k: "entry", label: "Entry", v: (x) => x.t.entry ?? null },
    { k: "exit", label: "Exit / now", tip: "A closed trade's exit price, an open one's last price", v: (x) => (x.open ? x.t.last : x.t.exit) ?? null },
    { k: "pnl", label: `Net P&L (${unit})`, tip: "After costs; an open trade's is its P&L at its last price", v: (x) => x.pnl },
    { k: "run", label: `Running total (${unit})`, tip: "The ticked strategies' net P&L from the start through this trade", v: (x) => x.run },
    { k: "why", label: "Why it closed", l: true, v: (x) => (x.open ? "Open" : whyOf(x.t.reason)) },
  ];
  const col = cols.find((c) => c.k === sort.k) ?? cols[0];
  const rows = trades.map((x, i) => ({ x, i, v: col.v(x) }))
    .filter(({ x }) => show === "all" || (show === "open" ? x.open : !x.open && (show === "won") === (x.pnl > 0)))
    .sort((a, b) => (a.v === null || b.v === null ? (a.v === null ? 1 : 0) - (b.v === null ? 1 : 0)
      : (col.k === "closed" ? a.i - b.i : typeof a.v === "number" && typeof b.v === "number" ? (a.v === b.v ? 0 : a.v < b.v ? -1 : 1)
        : String(a.v).localeCompare(String(b.v), "en", { numeric: true })) * sort.dir) || b.i - a.i);
  const by = (k: string, l?: boolean) => { setSort((s) => (s.k === k ? { k, dir: s.dir === 1 ? -1 : 1 } : { k, dir: l && k !== "closed" && k !== "opened" ? 1 : -1 })); setN(PAGE); };
  const names: [Show, string][] = [["all", "All"], ["won", "Won"], ["lost", "Lost or flat"], ["open", "Open now"]];
  return (
    <section className="tgv-card">
      <div className="tgv-who-h">
        <h4>{`Their ${words}s in one list (${trades.length.toLocaleString("en-US")})`}</h4>
        <span className="lbp-quick" role="group" aria-label="Show the trades">
          {names.map(([k, label]) => (
            <button key={k} type="button" className={`lbp-chip${show === k ? " on" : ""}`} aria-pressed={show === k}
              onClick={() => { setShow(k); setN(PAGE); }}>{label} <span>{count[k].toLocaleString("en-US")}</span></button>
          ))}
        </span>
      </div>
      {rows.length ? (
        <div className="tgv-x tgv-tall">
          <table className="tgv-t">
            <thead><tr>
              {cols.map((c) => (
                <th key={c.k} className={c.l ? "l" : undefined} title={c.tip} aria-sort={sort.k === c.k ? (sort.dir === 1 ? "ascending" : "descending") : undefined}>
                  <button type="button" onClick={() => by(c.k, c.l)}>{c.label}<i aria-hidden="true">{sort.k === c.k ? (sort.dir === 1 ? " ▲" : " ▼") : ""}</i></button>
                  <span data-sort-mark="" hidden />
                </th>
              ))}
            </tr></thead>
            <tbody>
              {rows.slice(0, n).map(({ x }) => (
                <tr key={x.uid} className={x.open ? "open" : undefined}>
                  <td className="l">{x.open ? "Open now" : x.t.exit_t ? istTime(x.t.exit_t) : day(x.t.date)}</td>
                  <td className="l">{istTime(x.t.entry_t)}</td>
                  <td className="l tgv-cut" title={x.pick.name ?? x.pick.id}><b>{codeOf(x.pick)}</b></td>
                  {named ? <td className="l tgv-cut" title={x.t.sym}>{x.t.sym ?? "—"}</td> : null}
                  {sided ? <td className={`l ${tone(x.t.side)}`}>{!x.t.side ? "—" : x.t.side > 0 ? "Long" : "Short"}</td> : null}
                  <td>{x.t.qty == null ? "—" : Number(x.t.qty.toFixed(4))}</td>
                  <td>{price(x.t.entry)}</td>
                  <td>{price(x.open ? x.t.last : x.t.exit)}</td>
                  <td className={tone(x.pnl)}><b>{m(x.pnl, true)}</b></td>
                  <td className={tone(x.run)}>{x.run === null ? "—" : m(x.run, true)}</td>
                  <td className="l" title={x.t.reason ?? undefined}>{x.open ? "Still open" : whyOf(x.t.reason)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : <p className="tgv-none">{show === "open" ? "None of them has a trade open now." : "No trade to show."}</p>}
      {rows.length > n ? (
        <div className="tgv-more">
          <span className="lbp-dim">{`${n.toLocaleString("en-US")} of ${rows.length.toLocaleString("en-US")} shown`}</span>
          <button type="button" className="lbp-chip" onClick={() => setN(n + PAGE)}>{`Show ${Math.min(PAGE, rows.length - n)} more`}</button>
          {rows.length - n > PAGE ? <button type="button" className="lbp-chip" onClick={() => setN(rows.length)}>Show all</button> : null}
        </div>
      ) : null}
    </section>
  );
}
