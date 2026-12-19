"""The paper broker: positions of every book (each strategy's forward record and the shared desk) filled against
Delta Exchange India's LIVE public data. Never a real order: this module only does arithmetic on prices it is given.

Fill model (what a real account would have got, never better):
  market entry/exit  walks the live L2 book for the whole size (taker fee + GST); a stop exit is also never better
                     than the trade print that triggered it
  resting limit      (entries of some strategies, targets, partial exits) fills only when the tape trades THROUGH
                     its price by a tick - queue position is unknown, so a touch is not a fill (maker fee + GST)
  stops              trigger on Delta's last traded price, then fill as a market order
  funding            every position open at 00/08/16 UTC pays or receives the full 8 hours at the mark price
  costs              fees + 18% GST on the fee; funding has no fee; INR at the rate of the moment (Settings)
  leverage           margin = notional / leverage; a wide stop lowers the leverage of that position so its
                     liquidation price sits at least 1.5x the stop distance away (Delta's isolated margin)."""

from __future__ import annotations

import math
from typing import Callable

from . import config as C
from .market import ist_day

FEE = {True: C.MAKER_FEE, False: C.TAKER_FEE}


def fee_parts(notional_usd: float, maker: bool) -> tuple[float, float]:
    f = abs(notional_usd) * FEE[maker]
    return f, f * C.GST


def cost_r(ref: float, stop: float, maker_entry: bool) -> float:
    """Round-trip costs (entry + a taker stop exit, GST included) as a share of the risk."""
    dist = abs(ref - stop)
    if dist <= 0:
        return math.inf
    per_btc = ref * (FEE[maker_entry] + C.TAKER_FEE) * (1 + C.GST)
    return per_btc / dist


def be_offset(entry: float, maker_entry: bool) -> float:
    """Price distance that pays the entry fee and a taker exit (the 'breakeven after costs' stop)."""
    return entry * (FEE[maker_entry] + C.TAKER_FEE) * (1 + C.GST)


def leverage_for(stop_pct: float, wanted: float) -> float:
    cap = 1.0 / (1.5 * stop_pct + C.MAINT_MARGIN) if stop_pct > 0 else wanted
    return max(1.0, min(wanted, math.floor(cap * 10) / 10))


def liq_price(entry: float, side: int, lev: float) -> float:
    return entry * (1 - side * (1.0 / lev - C.MAINT_MARGIN))


def tick(x: float) -> float:
    return round(x / C.TICK) * C.TICK


class Sink:
    """Where the broker's events go (the engine persists them; tests collect them)."""

    def pos(self, p: dict): ...
    def pos_gone(self, pid: str): ...
    def trade(self, tr: dict): ...
    def order(self, o: dict): ...
    def log(self, level: str, msg: str, **kw): ...


class Broker:
    def __init__(self, book_of, sink: Sink, fx: Callable[[], float], md, now: Callable[[], float]):
        self.positions: dict[str, dict] = {}
        self.book_of = book_of          # book id -> BookState
        self.sink = sink
        self.fx = fx                    # current USD/INR
        self.md = md
        self.now = now
        self.seq = 0

    # ------------------------------------------------------------------------------------------------- queries
    def of_book(self, book: str) -> list[dict]:
        return [p for p in self.positions.values() if p["book"] == book]

    def has(self, book: str, key: str) -> bool:
        return any(p["book"] == book and p["key"] == key for p in self.positions.values())

    def mtm_usd(self, p: dict, px: float | None = None) -> float:
        """Net P&L of a position so far (USD): realised partials + open P&L - costs paid + funding."""
        px = px or self.md.price()
        openp = 0.0
        if p["status"] == "open" and px:
            openp = (px - p["entry_px"]) * p["side"] * p["qty"] * C.CONTRACT_BTC
        return p.get("realised_usd", 0.0) + openp - p.get("fees_usd", 0.0) - p.get("gst_usd", 0.0) + p.get("funding_usd", 0.0)

    def open_risk_inr(self, p: dict) -> float:
        if p["status"] == "pending":
            return p["risk_inr"]
        per = (p["entry_px"] - p["stop"]) * p["side"]
        return max(0.0, per) * p["qty"] * C.CONTRACT_BTC * p["usd_inr"]

    def margin_inr(self, p: dict) -> float:
        px = p.get("entry_px") or p.get("limit") or 0.0
        return p["qty"] * C.CONTRACT_BTC * px * p["usd_inr"] / p["lev"]

    # -------------------------------------------------------------------------------------------------- sizing
    @staticmethod
    def size(risk_inr: float, r_dist: float, usd_inr: float) -> int:
        if r_dist <= 0 or usd_inr <= 0:
            return 0
        q = int(math.floor(risk_inr / usd_inr / (r_dist * C.CONTRACT_BTC)))
        return max(0, min(q, C.MAX_CONTRACTS))

    # ---------------------------------------------------------------------------------------------------- entry
    def open(self, book: str, spec, sig, *, risk_inr: float, leverage: float, free_margin_inr: float,
             signal_id: str, regime: str | None, settings: dict) -> tuple[dict | None, str]:
        """Open (market) or rest (limit) a position for `book`. Returns (position, why-not)."""
        md, now, fx = self.md, self.now(), self.fx()
        bk = md.book
        if not bk.ok:
            return None, "no live order book"
        side = sig.side
        if sig.entry == "limit":
            touch = bk.bids[0][0] if side > 0 else bk.asks[0][0]
            rest = tick(min(sig.limit, touch) if side > 0 else max(sig.limit, touch))   # post-only: never crosses
            est = rest
        else:
            est = bk.asks[0][0] if side > 0 else bk.bids[0][0]
        if (est - sig.stop) * side <= 0:
            return None, "price already through the stop"
        if sig.target is not None and (sig.target - est) * side <= 0:
            return None, "price already through the target"
        r_dist = abs(est - sig.stop)
        maker = sig.entry == "limit"
        cr = cost_r(est, sig.stop, maker)
        if cr > settings["max_cost_r"]:
            return None, f"costs {cr:.2f}R exceed the {settings['max_cost_r']:.2f}R limit"
        lev = leverage_for(r_dist / est, leverage)
        qty = self.size(risk_inr, r_dist, fx)
        if qty < 1:
            return None, "one contract would risk more than allowed"
        margin = qty * C.CONTRACT_BTC * est * fx / lev
        note = ""
        if margin > free_margin_inr:
            q2 = int(free_margin_inr * lev / (C.CONTRACT_BTC * est * fx))
            if q2 < 1:
                return None, "no free margin"
            note = f"size cut {qty}->{q2} by free margin"
            qty = q2
        self.seq += 1
        pid = f"{book}|{spec.key}|{int(now * 1000)}|{self.seq}"
        p = {"_id": pid, "book": book, "kind": "desk" if book == C.DESK else "rec", "key": spec.key, "sid": spec.sid,
             "version": spec.version, "name": spec.name, "cat": spec.cat, "tf": spec.tf, "side": side, "qty": qty,
             "qty0": qty, "ref": sig.ref, "stop0": sig.stop, "stop": sig.stop, "target": sig.target, "be_r": sig.be_r,
             "be_done": False, "trail": sig.trail, "partial": list(sig.partial) if sig.partial else None,
             "partial_done": False, "max_hold_s": sig.max_hold_s, "usd_inr": fx, "lev": lev, "signal": signal_id,
             "regime": regime, "note": sig.note, "size_note": note, "feats": sig.feats, "created_t": now,
             "fees_usd": 0.0, "gst_usd": 0.0, "funding_usd": 0.0, "realised_usd": 0.0, "exits": [],
             "risk_inr": qty * r_dist * C.CONTRACT_BTC * fx, "maker_entry": maker}
        if maker:
            p.update(status="pending", limit=rest, expires=now + max(30, sig.ttl_s))
            self.positions[pid] = p
            self._order(p, "limit", side, qty, rest, "open", "entry (post-only, rests at the touch or better)")
            self.sink.pos(p)
            return p, ""
        vwap, _ = bk.walk(side, qty)
        if vwap is None:
            return None, "empty book side"
        if (vwap - sig.stop) * side <= 0 or (sig.target is not None and (sig.target - vwap) * side <= 0):
            return None, "the fill would be through the stop or target"
        self._fill_entry(p, vwap, now, maker=False)
        self.positions[pid] = p
        self._order(p, "market", side, qty, vwap, "filled", "entry")
        self.sink.pos(p)
        return p, ""

    def _fill_entry(self, p: dict, px: float, t: float, maker: bool):
        p["status"] = "open"
        p["entry_px"] = px
        p["entry_t"] = t
        p["maker_entry"] = maker
        p["hi"] = p["lo"] = px
        p["r_dist"] = abs(px - p["stop0"])
        p["risk_inr"] = p["qty"] * p["r_dist"] * C.CONTRACT_BTC * p["usd_inr"]
        p["deadline"] = t + p["max_hold_s"]
        p["slip_bp"] = (px - p["ref"]) * p["side"] / p["ref"] * 1e4
        f, g = fee_parts(px * p["qty"] * C.CONTRACT_BTC, maker)
        p["fees_usd"] += f
        p["gst_usd"] += g
        p["liq_px"] = liq_price(px, p["side"], p["lev"])
        p["margin_inr"] = self.margin_inr(p)
        p["be_px"] = px + p["side"] * be_offset(px, maker)
        if p.get("partial"):
            frac, r = p["partial"]
            p["partial_px"] = tick(px + p["side"] * r * p["r_dist"])
            p["partial_qty"] = max(1, int(p["qty"] * frac)) if p["qty"] >= 2 else 0

    # ----------------------------------------------------------------------------------------------- the tape
    def on_trade(self, t: float, px: float):
        """Every public trade print: limit fills, stops, targets, partials, breakeven, liquidation."""
        for p in list(self.positions.values()):
            s = p["side"]
            if p["status"] == "pending":
                if (p["limit"] - px) * s >= C.TICK:                 # traded through the resting order
                    self._fill_entry(p, p["limit"], t, maker=True)
                    self._order(p, "limit", s, p["qty"], p["limit"], "filled", "entry filled (traded through)")
                    self.sink.log("info", f"{p['book']} {p['key']}: resting {'buy' if s > 0 else 'sell'} filled at {p['limit']:.1f}",
                                  book=p["book"], key=p["key"])
                    self.sink.pos(p)
                continue
            if px > p["hi"]:
                p["hi"] = px
            if px < p["lo"]:
                p["lo"] = px
            # liquidation before anything (a gap through both)
            if (px - p["liq_px"]) * s <= 0:
                self._exit(p, p["qty"], p["liq_px"], t, "liquidated", maker=False)
                continue
            if (px - p["stop"]) * s <= 0:
                vwap, _ = self.md.book.walk(-s, p["qty"])
                fill = px if vwap is None else (min(vwap, px) if s > 0 else max(vwap, px))
                reason = "trailing stop" if p.get("trail_moved") else (
                    "breakeven stop" if p["stop"] != p["stop0"] else "stop")
                self._exit(p, p["qty"], fill, t, reason, maker=False)
                continue
            if p.get("partial") and not p["partial_done"] and p.get("partial_qty") and (px - p["partial_px"]) * s >= C.TICK:
                p["partial_done"] = True
                self._exit(p, p["partial_qty"], p["partial_px"], t, "partial target", maker=True, final=False)
                if p["_id"] not in self.positions:
                    continue
                be = p["be_px"]
                if (be - p["stop"]) * s > 0:
                    p["stop"] = tick(be)
                    p["be_done"] = True
                self.sink.pos(p)
            if p["target"] is not None and (px - p["target"]) * s >= C.TICK:
                self._exit(p, p["qty"], p["target"], t, "target", maker=True)
                continue
            if p["be_r"] is not None and not p["be_done"]:
                fav = (p["hi"] - p["entry_px"]) if s > 0 else (p["entry_px"] - p["lo"])
                if fav >= p["be_r"] * p["r_dist"]:
                    be = p["be_px"]
                    p["be_done"] = True
                    if (be - p["stop"]) * s > 0:
                        p["stop"] = tick(be)
                        self.sink.pos(p)

    # ----------------------------------------------------------------------------------------------- the clock
    def on_clock(self, now: float):
        for p in list(self.positions.values()):
            if p["status"] == "pending" and now >= p["expires"]:
                self._order(p, "limit", p["side"], p["qty"], p["limit"], "cancelled", "not filled in time")
                self.positions.pop(p["_id"], None)
                self.sink.pos_gone(p["_id"])
                self.sink.log("info", f"{p['book']} {p['key']}: resting entry at {p['limit']:.1f} expired unfilled",
                              book=p["book"], key=p["key"])
            elif p["status"] == "open" and now >= p["deadline"]:
                self.close(p, "time limit")

    def on_funding(self, t: float, rate_pct: float, mark: float):
        """A funding snapshot: positive rate = longs pay shorts (percent of notional at the mark)."""
        for p in self.positions.values():
            if p["status"] != "open" or p["qty"] <= 0:
                continue
            amt = -p["side"] * p["qty"] * C.CONTRACT_BTC * mark * rate_pct / 100.0
            p["funding_usd"] += amt
            p.setdefault("fundings", []).append({"t": t, "rate_pct": rate_pct, "mark": mark, "usd": round(amt, 6)})
            self.sink.pos(p)

    def trail_update(self, tf: str, bars_of):
        """At a bar close: ratchet trailing stops of positions whose trail uses this timeframe."""
        for p in self.positions.values():
            tr = p.get("trail")
            if p["status"] != "open" or not tr or tr.get("tf") != tf:
                continue
            s = p["side"]
            fav = (p["hi"] - p["entry_px"]) if s > 0 else (p["entry_px"] - p["lo"])
            if fav < tr.get("from_r", 0) * p["r_dist"]:
                continue
            b = bars_of(tf)
            new = None
            if tr["kind"] == "atr":
                a = b.atr(tr.get("n", 14))
                if len(a) and a[-1] == a[-1]:
                    new = (p["hi"] - tr["k"] * a[-1]) if s > 0 else (p["lo"] + tr["k"] * a[-1])
            elif tr["kind"] == "st":
                line, d = b.supertrend(tr.get("n", 10), tr.get("k", 3.0))
                if len(d) and d[-1] == s and line[-1] == line[-1]:
                    new = line[-1]
            if new is not None and (new - p["stop"]) * s > 0:
                p["stop"] = tick(new)
                p["trail_moved"] = True
                self.sink.pos(p)

    # ------------------------------------------------------------------------------------------------- exits
    def close(self, p: dict, reason: str) -> bool:
        if p["_id"] not in self.positions:
            return False
        if p["status"] == "pending":
            self._order(p, "limit", p["side"], p["qty"], p["limit"], "cancelled", reason)
            self.positions.pop(p["_id"], None)
            self.sink.pos_gone(p["_id"])
            return True
        s = p["side"]
        vwap, _ = self.md.book.walk(-s, p["qty"])
        px = vwap if vwap is not None else self.md.price()
        if px is None:
            return False
        self._exit(p, p["qty"], px, self.now(), reason, maker=False)
        return True

    def _exit(self, p: dict, qty: int, px: float, t: float, reason: str, maker: bool, final: bool = True):
        qty = min(qty, p["qty"])
        if qty <= 0:
            return
        s = p["side"]
        gross = (px - p["entry_px"]) * s * qty * C.CONTRACT_BTC
        f, g = fee_parts(px * qty * C.CONTRACT_BTC, maker)
        p["fees_usd"] += f
        p["gst_usd"] += g
        p["realised_usd"] += gross
        p["qty"] -= qty
        p["exits"].append({"t": t, "px": px, "qty": qty, "reason": reason, "maker": maker, "fee_usd": f, "gst_usd": g})
        self._order(p, "limit" if maker else "market", -s, qty, px, "filled", reason)
        if p["qty"] > 0 and not final:
            return
        if p["qty"] > 0:            # a final exit of the remainder was asked for a smaller size: close the rest
            return self._exit(p, p["qty"], px, t, reason, maker)
        self._finish(p, t, reason)

    def _finish(self, p: dict, t: float, reason: str):
        fx = self.fx()
        q_exit = sum(e["qty"] for e in p["exits"])
        avg_exit = sum(e["px"] * e["qty"] for e in p["exits"]) / q_exit if q_exit else p["entry_px"]
        gross, fees, gst, fund = p["realised_usd"], p["fees_usd"], p["gst_usd"], p["funding_usd"]
        net = gross - fees - gst + fund
        mfe = ((p["hi"] - p["entry_px"]) if p["side"] > 0 else (p["entry_px"] - p["lo"])) / p["r_dist"] if p["r_dist"] else 0
        mae = ((p["entry_px"] - p["lo"]) if p["side"] > 0 else (p["hi"] - p["entry_px"])) / p["r_dist"] if p["r_dist"] else 0
        tr = {
            "_id": p["_id"], "book": p["book"], "kind": p["kind"], "key": p["key"], "sid": p["sid"],
            "version": p["version"], "name": p["name"], "cat": p["cat"], "tf": p["tf"], "side": p["side"],
            "qty": p["qty0"], "btc": round(p["qty0"] * C.CONTRACT_BTC, 6), "entry_t": p["entry_t"],
            "entry_px": p["entry_px"], "exit_t": t, "exit_px": round(avg_exit, 2), "exits": p["exits"],
            "stop0": p["stop0"], "target": p["target"], "reason": reason, "maker_entry": p["maker_entry"],
            "slip_bp": round(p.get("slip_bp", 0.0), 3), "lev": p["lev"], "usd_inr": fx,
            "gross_usd": gross, "fees_usd": fees, "gst_usd": gst, "funding_usd": fund, "net_usd": net,
            "gross_inr": gross * fx, "fees_inr": fees * fx, "gst_inr": gst * fx, "charges_inr": (fees + gst) * fx,
            "funding_inr": fund * fx, "net_inr": net * fx, "risk_inr": p["risk_inr"],
            "r": (net * fx / p["risk_inr"]) if p["risk_inr"] else 0.0, "mfe_r": round(mfe, 3), "mae_r": round(mae, 3),
            "hold_s": t - p["entry_t"], "day": ist_day(t), "entry_day": ist_day(p["entry_t"]), "regime": p.get("regime"),
            "signal": p.get("signal"), "note": p.get("note"), "feats": p.get("feats"), "margin_inr": p.get("margin_inr"),
            "fundings": p.get("fundings", []), "result": "win" if net > 0 else "loss",
        }
        self.positions.pop(p["_id"], None)
        self.sink.pos_gone(p["_id"])
        bs = self.book_of(p["book"])
        if bs is not None:
            bs.closed(tr)
        self.sink.trade(tr)
        self.sink.log("info", f"{p['book']} {p['key']}: closed {'long' if p['side'] > 0 else 'short'} {p['qty0']} ct, "
                              f"{reason}, net Rs {tr['net_inr']:,.0f} ({tr['r']:+.2f}R)", book=p["book"], key=p["key"])

    # -------------------------------------------------------------------------------------------- orders log
    def _order(self, p: dict, typ: str, side: int, qty: int, px: float | None, status: str, note: str):
        if p["book"] != C.DESK:
            return
        self.seq += 1
        self.sink.order({"_id": f"{p['_id']}|o{self.seq}", "book": p["book"], "pos": p["_id"], "key": p["key"],
                         "type": typ, "side": "buy" if side > 0 else "sell", "qty": qty,
                         "px": None if px is None else round(px, 2), "status": status, "t": self.now(), "note": note})

    # -------------------------------------------------------------------------------------------- restore
    def restore(self, docs: list[dict]):
        for d in docs:
            self.positions[d["_id"]] = d


class BookState:
    """One paper account: a strategy's forward record (own Rs 10 lakh) or the shared desk."""

    def __init__(self, book: str, capital: float):
        self.id = book
        self.capital = capital
        self.realised = 0.0          # net INR of closed trades
        self.n = 0
        self.last_trade_t = None
        self.streak = 0              # consecutive losses (current)
        self.on_close: list[Callable] = []

    def closed(self, tr: dict):
        self.realised += tr["net_inr"]
        self.n += 1
        self.last_trade_t = tr["exit_t"]
        self.streak = self.streak + 1 if tr["net_inr"] <= 0 else 0
        for fn in self.on_close:
            fn(tr)

    def equity(self, broker: Broker) -> float:
        fx = broker.fx()
        return self.capital + self.realised + sum(broker.mtm_usd(p) * fx for p in broker.of_book(self.id))

    def used_margin(self, broker: Broker) -> float:
        return sum(broker.margin_inr(p) for p in broker.of_book(self.id))
