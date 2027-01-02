"use client";

// What fills a channel's Telegram Signals View on the desks of Delta Live Telegram Trading (2 Jan 2027, the owner's ask: "the same exactly same
// view what we have in the Telegram channels"): the head and the cells of Telegram signals > Channels, ranked (ChannelBoard.tsx), from the same
// file and ranked among all the channels of that list, so every figure is the one that page shows. Read only: the switch and the lots are in
// the channel's own row above, here only its state is named.
import { useCallback, useEffect, useState, useSyncExternalStore } from "react";
import { createPortal } from "react-dom";
import UnderTableStyles from "../delta-live/UnderTableStyles";
import DayByDay, { type DbdTarget } from "../premium-strategies/DayByDay";
import PsBoardStyles from "../premium-strategies/PsBoardStyles";
import { RiskRankStyles } from "../premium-strategies/RiskRank";
import type { RiskBoard } from "../premium-strategies/rankEngine";
import { useRowSeen } from "../premium-strategies/rowSeen";
import { ChannelBoardStyles, ChannelCells, ChannelHead, MARKET, channelDetails, channelRank, rowOf, type Row } from "../telegram-signals/ChannelBoard";
import { at as when, loadSignals, type Signal } from "../../lib/telegramSignals";

type List = "crypto" | "gold";
const DAYS = 30, EVERY_MS = 300_000;      // as the Telegram signals page
type Data = { list: List | null; rows: Map<string, Row>; board: RiskBoard | null; at: string; read: number; error: string | null };
const NOTHING: Data = { list: null, rows: new Map(), board: null, at: "", read: 0, error: null };
let data = NOTHING;                       // kept when the last view is hidden: opening one again does not read the file again
const readers = new Set<() => void>();
const put = (d: Data) => { data = d; readers.forEach((f) => f()); };
const subscribe = (f: () => void) => { readers.add(f); return () => { readers.delete(f); }; };

async function read(list: List, alive: () => boolean) {
  try {
    const d = await loadSignals(list);
    if (!alive()) return;
    const of = new Map<string, Signal[]>();
    for (const s of d.calls) { const l = of.get(s.c); if (l) l.push(s); else of.set(s.c, [s]); }
    const rows = d.channels.map((c) => rowOf(c, of.get(c.u) ?? [])), now = Date.parse(`${d.at}:00+05:30`);
    put({ list, rows: new Map(rows.map((r) => [r.c.u.toLowerCase(), r])), at: d.at, read: Date.now(), error: null,
      board: channelRank(rows, new Date(now - DAYS * 86_400_000).toISOString(), MARKET[list], now) });
  } catch (e) {
    // the last figures stay; without any, the rows say why
    if (alive() && data.list !== list) put({ ...NOTHING, error: e instanceof Error ? e.message : "no answer" });
  }
}

/** Reads the list once for the whole table, and again every five minutes while a channel shows its view. */
export function TelegramBoardFeed({ board: list }: { board: List }) {
  useEffect(() => {
    let live = true;
    const alive = () => live;
    if (data.list !== list) put(NOTHING);
    if (data.list !== list || Date.now() - data.read > EVERY_MS) void read(list, alive);
    const t = window.setInterval(() => { if (!document.hidden) void read(list, alive); }, EVERY_MS);
    return () => { live = false; window.clearInterval(t); };
  }, [list]);
  return (<>
    <PsBoardStyles /><RiskRankStyles /><ChannelBoardStyles /><UnderTableStyles />
    <style jsx global>{`
      .tgb.tgb-in { padding: 0; border: 0; border-radius: 0; background: none; box-shadow: none; }
      .pvw.pvw.pvw.pvw .tgb-table.pvw-t :is(th, td):is(:nth-child(2), :nth-child(4), :nth-child(6), :nth-child(7), :nth-child(8)) { text-align: left; }
      .pvw.pvw.pvw.pvw .tgb-table.pvw-t td:is(:nth-child(2), .sg-status, .pd-mkts) { white-space: normal; }
      .pvw.pvw.pvw.pvw .tgb-table.pvw-t td:is(.dst-td, .tgb-wl) { min-width: 150px; text-align: left; }
      .pvw.pvw.pvw.pvw .tgb-table.pvw-t td.pd-mkts { min-width: 130px; }
      .tgb-live { display: inline-flex; margin-top: 6px; padding: 2px 10px; border-radius: 999px; border: 1px solid var(--panel-border); color: var(--text-muted);
        font-size: 12px; font-weight: 700; white-space: nowrap; }
      .tgb-live.on { border-color: var(--gain); background: var(--gain-dim); color: var(--gain); }
    `}</style>
  </>);
}

export function TelegramBoardRow({ u, live }: { u: string; live: { on: boolean; lots: number } }) {
  const d = useSyncExternalStore(subscribe, () => data, () => NOTHING);
  const [box, near] = useRowSeen<HTMLDivElement>();      // all of them opened together: each is drawn as it comes near the screen
  const [dbd, setDbd] = useState<DbdTarget | null>(null);
  const close = useCallback(() => setDbd(null), []);
  const r = d.rows.get(u.toLowerCase()), list = d.list;
  const say = d.error ? `The Telegram signals could not be read: ${d.error}` : !list ? "Loading the Telegram signals view…"
    : !r ? "This channel is not in the Telegram signals list now, so there is no row to show." : null;
  return (
    <div ref={box}>
      {say || !near || !r || !list ? <span className="pvw-say">{say ?? "…"}</span> : (<>
        <span className="pvw-say"><b>Telegram Signals View</b>{` · paper trading, ₹10 lakh in each signal of the last ${DAYS} days · figures of ${when(d.at)} IST`}</span>
        <div className="tgb tgb-in">
          <table className="ps-table sg-table tgb-table pvw-t" data-no-sort="">
            <ChannelHead />
            <tbody>
              <tr className="pd-row sg-still">
                <ChannelCells r={r} board={d.board} market={list} onDetails={() => setDbd(channelDetails(r, d.board, DAYS, list))}
                  live={<div><span className={`tgb-live${live.on ? " on" : ""}`} title="Its switch and its lots are in the row above">{`Live trading · ${live.on ? "ON" : "OFF"} · ${live.lots} lot${live.lots === 1 ? "" : "s"}`}</span></div>} />
              </tr>
            </tbody>
          </table>
        </div>
      </>)}
      {dbd && createPortal(<DayByDay target={dbd} onClose={close} />, document.body)}
    </div>
  );
}
