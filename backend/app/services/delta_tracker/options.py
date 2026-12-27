"""The Delta Options desks (delta_options_live) in this tracker (28 Dec 2026, the owner's ask). Read only, like the rest.

WHY. The tracker was built on 5 Dec 2026 for premium_live's futures desks. The options desks came on 13 Dec with a
module, collections and order ids of their own ("o5...", not "p5..."). Until this file every option they held read as
a position no trade here owns, every order of theirs as one sent outside this app, and the page's light was red while
any option was open, with nothing wrong: a real fault would have been hidden behind it.

WHAT. A copy is one paper option position copied to Delta: one or more legs, each on a contract of its own. Delta nets
by contract, so each LEG is read here as one trade in the shape the rest of the tracker uses (`row`, marked `opt`).
What an option leg does differently:
- its orders never rest (immediate-or-cancel) and each has a client order id of its own, so a leg has several;
- no stop rests on Delta for it: the desk closes a leg when its paper position closes it. It is "watched" while the
  desk's pass runs, and unprotected once that has stalled (`engine_ok`);
- one held to its expiry is closed by Delta itself, with no order: one settlement fill a contract, for all the legs
  that held it together, and none when they cancel each other out. The desk books it about two minutes later, so for
  BOOK_S after an expiry its record may still hold what Delta no longer does.
In the counts a COPY, not a leg, is one trade of its strategy (pnl.whole).
"""

from __future__ import annotations

import logging
from collections import defaultdict
from decimal import Decimal

from app.services.delta_tracker import core
from app.services.delta_tracker.core import ZERO, dz, fl, ist_text, now, sgn

logger = logging.getLogger("delta_tracker")

BOOK_S = 600.0                  # the desk books an expiry about 130 s after it; not booked by this is a fault
UNRECORDED_S = 120.0            # a fill the desk has not recorded yet: its copy is saved after the pass's last order
ERRORS_S = 900.0                # the desk's count of refused orders is reset only by a fill: old ones are not shown
WORDS = {"BTC": "BTC options", "XAUT": "Gold options"}
SETTLED = "settled by Delta at expiry"
COPY_FIELDS = {"_id": 1, "desk": 1, "acct": 1, "mkt": 1, "name": 1, "lots": 1, "status": 1, "mode": 1, "created_at": 1,
               "updated_at": 1, "opened_at": 1, "closed_at": 1, "close_reason": 1, "legs": 1, "paper": 1, "capital_usd": 1}
SETTLE_ROLE = {"kind": "settlement", "role": "settlement", "desk": None, "trade_id": None}


def od():
    """delta_options_live, read only: its desks, its collections' names, and how it makes its client order ids."""
    from app.services import delta_options_live
    return delta_options_live


def desks() -> dict:
    return dict(od().DESKS)


def word(desk: str) -> str:
    """What an options desk trades, for a strategy's row: its trades are in many contracts."""
    d = desks().get(desk)
    return WORDS.get(d.und, d.und) if d else "options"


def is_option(sym) -> bool:
    return od().parse(str(sym or "")) is not None


def is_expiry(o: dict) -> bool:
    """The order Delta writes into its own history when it settles an expiring option: no client id, no source, made at
    the moment the contract expires (nobody can trade it from then on). Not an order anyone sent."""
    p = od().parse(str(o.get("product") or ""))
    return p is not None and not o.get("cid") and not o.get("src") and float(o.get("at") or 0) >= p[3] - 1


def sender(o: dict) -> dict:
    """Who an order in Delta's history belongs to (core.CidMap.who's answer): "settlement" for an expiry."""
    return dict(SETTLE_ROLE) if is_expiry(o) else core.CIDS.who(o.get("cid"), o.get("side"))


# ── the desk's records ───────────────────────────────────────────────────────────────────────────────────────────


async def copies(database, q: dict | None = None) -> list[dict]:
    coll = getattr(database, od().TRADES, None)
    if coll is None:
        return []
    return [c async for c in coll.find({"mode": "live", **(q or {})}, COPY_FIELDS)]


def leg_id(copy_id, i: int) -> str:
    return f"{copy_id}|L{int(i) + 1}"


def cids(copy_id, i: int, n: int) -> list[str]:
    """Every client order id a leg's first `n` tries can have had (the desk counts its fills and its tries)."""
    make = od()._cid
    return [make(str(copy_id), int(i), k) for k in range(max(0, int(n)))]


async def cid_map(database) -> dict[str, tuple[str, str, int]]:
    """Client order id -> (desk, leg, the leg's side), for every order the options desks can have sent."""
    out: dict[str, tuple[str, str, int]] = {}
    for t in rows(await copies(database)):
        for c in cids(t["copy"], t["leg"], t["tries"]):
            out[c] = (t["desk"], t["_id"], t["side"])
    return out


def _avg(fs: list[dict]) -> float | None:
    n = sum(abs(int(f["qty"])) for f in fs)
    return sum(abs(int(f["qty"])) * float(f.get("price") or 0.0) for f in fs) / n if n else None


def row(c: dict, x: dict) -> dict:
    """One leg of a copy as a trade of this tracker, from the desk's own record."""
    O, desk, i = od(), str(c["desk"]), int(x.get("i") or 0)
    und, sym = desks()[desk].und, str(x["sym"])
    cv = float(O.CV.get(und, 0.001))
    raw = [f for f in x.get("fills") or [] if isinstance(f, dict)]
    fs = [f for f in raw if int(f.get("qty") or 0)]
    side = sgn(int(x.get("side") or 0)) or (sgn(int(fs[0]["qty"])) if fs else 0)
    ins = [f for f in fs if sgn(int(f["qty"])) == side]
    outs = [f for f in fs if sgn(int(f["qty"])) == -side]
    n, held = sum(abs(int(f["qty"])) for f in ins), int(x.get("held") or 0)
    closed = bool(ins) and held == 0
    end = float(outs[-1].get("at") or 0) if (closed and outs) else None
    copy_end = float(c.get("closed_at") or 0)
    if not closed:
        why = None
    elif x.get("settled"):
        why = SETTLED
    else:                                             # the copy's own reason, unless this leg went before the others
        why = c.get("close_reason") if copy_end and (end is None or copy_end - end < 120) else "its paper leg closed"
    fill, parsed, settle_t = _avg(ins), O.parse(sym), x.get("settle_t")
    fees = float(x.get("fees") or 0.0)
    entry_fee = sum(float(f.get("fee") or 0.0) for f in ins)
    spot = float(x.get("spot") or (parsed[2] if parsed else 0.0) or 0.0)
    margin = n * cv * ((fill or 0.0) + (spot / O.LEVERAGE if side < 0 else 0.0))     # as the desk estimates its own
    paper = c.get("paper") or {}
    return {
        "_id": leg_id(c["_id"], i), "desk": desk, "opt": True, "copy": str(c["_id"]), "leg": i,
        "copy_open": c.get("status") == "open", "copy_margin": c.get("capital_usd"),
        "tries": len(raw) + int(x.get("tries") or 0) + 1,
        "acct": c.get("acct"), "mkt": c.get("mkt"), "name": c.get("name"), "product": sym, "side": side, "contracts": n,
        "held": held, "status": "closed" if closed else "open" if held else "waiting", "mode": "live",
        "fill": fill, "opened_at": float(ins[0].get("at") or 0) or None if ins else None, "created_at": c.get("created_at"),
        "updated_at": c.get("updated_at"), "closed_at": end or (copy_end or None if closed else None), "close_reason": why,
        "exit_price": _avg(outs) if closed else None, "exit_basis": x.get("settle_src") if x.get("settled") else None,
        "entry_fee": entry_fee, "exit_fee": max(0.0, fees - entry_fee), "fees": fees,
        "pnl_usd": round(float(x.get("cash") or 0.0) * cv - fees, 8) if closed else None,
        "paper_entry_t": paper.get("entry_t"), "setup": paper.get("setup"),
        "entry_order": {"id": ins[0].get("id") if ins else None}, "plan": {"margin_usd": round(margin, 6)}, "legs": {},
        "settle_t": None if settle_t is None else float(settle_t), "lots": c.get("lots"),
        "rec": [{"at": float(f.get("at") or 0), "qty": int(f["qty"]), "price": f.get("price"), "fee": f.get("fee"),
                 "id": None if f.get("id") is None else str(f["id"]), "settle": bool(f.get("settle"))} for f in fs]}


_UNREADABLE: set[str] = set()     # copies already logged: they are read every few seconds


def rows(cs: list[dict]) -> list[dict]:
    """Every leg of these copies. A record that cannot be read is left out, and logged once: what it holds then shows as
    a difference with Delta, never as an error of the whole page."""
    out, known = [], desks()
    for c in cs:
        for x in c.get("legs") or []:
            try:
                if str(c.get("desk")) in known:
                    out.append(row(c, x))
            except (TypeError, ValueError, KeyError, AttributeError, IndexError) as exc:
                if str(c.get("_id")) not in _UNREADABLE:
                    _UNREADABLE.add(str(c.get("_id")))
                    logger.warning("delta tracker: a leg of option copy %s could not be read (%s: %s)", c.get("_id"),
                                   exc.__class__.__name__, str(exc)[:120])
    return out


async def open_legs(database) -> list[dict]:
    """The option legs held now, each an open trade; one past its expiry is "closing" (Delta has settled it, the desk
    books it within minutes)."""
    at, out = now(), []
    for t in rows(await copies(database, {"status": "open"})):
        if t["held"]:
            t["contracts"], t["side"] = abs(t["held"]), sgn(t["held"])
            t["status"] = "closing" if t["settle_t"] and at >= t["settle_t"] else "open"
            out.append(t)
    return out


def booking_late(t: dict, at: float) -> bool:
    """An expired leg the desk's record still holds this long after its expiry."""
    return t.get("status") == "closing" and at > float(t.get("settle_t") or 0) + BOOK_S


STATE_FIELDS = ("mode", "since", "last_error", "last_error_at", "last_cycle_at", "pick_cfg", "pick_log", "paper_age_s")


async def states(database, held: list[dict] | None = None) -> dict[str, dict]:
    """Each options desk's switch, strategies and last pass, and the contracts it holds (live.desk_states' shape)."""
    O, out, coll = od(), {}, getattr(database, od().STATE, None)
    for k, d in desks().items():
        st = (await coll.find_one({"_id": k}) if coll is not None else None) or {}
        fresh = now() - float(st.get("last_error_at") or 0) < ERRORS_S
        picks = O._picks(d, st)
        out[k] = {**{f: st.get(f) for f in STATE_FIELDS}, "mode": st.get("mode") or "off", "opt": True, "title": d.title,
                  "errors_in_row": int(st.get("errors_in_row") or 0) if fresh else 0, "switched_off": None,
                  "products": sorted({t["product"] for t in held or [] if t["desk"] == k}),
                  "picks": [(p.acct, p.mkt, p.name) for p in picks], "picks_n": len(picks)}
    return out


def engine_ok(st: dict | None, at: float) -> bool:
    """The desk's pass runs (every TICK_S): its open legs follow their paper exits."""
    last = float((st or {}).get("last_cycle_at") or 0)
    return bool(last) and at - last <= max(300.0, 6.0 * od().TICK_S)


def paper_quiet_s(st: dict) -> float | None:
    """Seconds the paper desk it copies has been silent, once that is too long (exits wait for it); else None."""
    if not st.get("opt") or not st.get("last_cycle_at"):
        return None
    age = st.get("paper_age_s")
    return float("inf") if age is None else float(age) if float(age) >= od().PAPER_STALE_S else None


def protection(t: dict, st: dict | None, at: float) -> dict:
    """An option leg's protection: this server closes it when its paper position closes; nothing rests on Delta."""
    ok = engine_ok(st, at)
    return {"state": "settling" if t.get("status") == "closing" else "watched" if ok else "unprotected",
            "stop": None, "stop_on_delta": False, "stop_watched": ok, "target": None, "target_on_delta": False,
            "target_watched": ok}


# ── the desk's records beside Delta's fills ──────────────────────────────────────────────────────────────────────


def _expiring(t: dict, on_delta: bool) -> int:
    """The change its expiry makes to a leg's holding: as the desk booked it, or (it has not yet, and Delta has settled
    the contract) what the record still holds, taken away."""
    q = sum(f["qty"] for f in t["rec"] if f["settle"])
    return q if q else -t["held"] if (t["held"] and on_delta) else 0


def join_legs(ts: list[dict], mine: dict, ended: dict, cv: dict, first: float | None, last: float | None) -> tuple[dict, dict]:
    """(each leg beside its own fills on Delta, in recon.join's shape; what each settlement fill closed that no leg here
    held). `mine`: (desk, leg) -> [(fill, who)]; `ended`: contract -> its settlement fills. Pure."""
    sides: dict[str, list] = defaultdict(list)
    for t in ts:
        ch = _expiring(t, bool(ended.get(t["product"])))
        if ch:
            sides[t["product"]].append((t, ch))
    part, left = {}, {}
    for sym, hs in sides.items():
        fs, net, gross = [f for f, _k in ended.get(sym) or []], sum(ch for _t, ch in hs), sum(abs(ch) for _t, ch in hs)
        for t, ch in hs:
            if fs:                                    # one fill settles all of them: its price, and its fee by size
                f, share = fs[0], Decimal(abs(ch)) / Decimal(gross)
                part[t["_id"]] = (ch, f["at"], {
                    **f, "signed": ch, "size": abs(ch), "side": "buy" if ch > 0 else "sell",
                    "fee": str(dz(f["fee"]) * share),
                    "fee_ex_gst": None if f.get("fee_ex_gst") is None else str(dz(f["fee_ex_gst"]) * share)})
            else:                                     # legs that cancel out: Delta had no position left to settle
                part[t["_id"]] = (ch, t["settle_t"] if net == 0 and t["settle_t"] else None, None)
        for n, f in enumerate(fs):
            left[f["_id"]] = sum(int(y["signed"]) for y in fs) - net if n == 0 else 0
        for _f, k in ended.get(sym) or []:
            k["desk"] = hs[0][0]["desk"] if len({t["desk"] for t, _ch in hs}) == 1 else None
    return {(t["desk"], t["_id"]): _joined(t, mine.get((t["desk"], t["_id"]), []), part.get(t["_id"]), cv.get(t["product"]),
                                           first, last) for t in ts}, left


def _joined(t: dict, own: list, expiry: tuple | None, cvv, first: float | None, last: float | None) -> dict:
    """One leg: its orders' fills on Delta against the desk's record of them, order by order.
    `moves`: each change of the leg's holding in the record, at the time of the fill that made it (so the two cancel out
    in the account's history); `gaps`: what one side has and the other does not, each with its cause."""
    rec: dict[str, list] = {}
    for f in t["rec"]:
        if not f["settle"]:
            r = rec.setdefault(f["id"] or f"at {f['at']}", [0, f["at"]])
            r[0] += f["qty"]
    got: dict[str, list] = {}
    for f, _k in own:
        d = got.setdefault(str(f.get("order_id")), [0, f["at"]])
        d[0] += int(f["signed"])
    moves, gaps = [], []
    for oid in {**rec, **got}:
        r, d = rec.get(oid), got.get(oid)
        if r and d:
            moves.append((d[1], r[0]))
            if d[0] != r[0]:
                gaps.append({"at": d[1], "delta": d[0] - r[0], "cause": "option_size_differs", "order_id": oid})
        elif d:
            gaps.append({"at": d[1], "delta": d[0], "cause": "option_fill_unrecorded", "order_id": oid})
        else:
            moves.append((r[1], r[0]))
            if first is not None and last is not None and first <= r[1] <= last:       # inside the copied history
                gaps.append({"at": r[1], "delta": -r[0], "cause": "option_fill_missing", "order_id": oid})
    entry, exits = [f for f, k in own if k["role"] == "entry"], [f for f, k in own if k["role"] != "entry"]
    fills, unbooked = list(own), False
    if expiry is not None:
        ch, at_, f = expiry
        booked = next((r["at"] for r in t["rec"] if r["settle"]), None)
        when = at_ if at_ is not None else booked
        moves.append((when, ch))
        if f is not None:
            exits = exits + [f]
            fills.append((f, SETTLE_ROLE))
        elif at_ is None and first is not None and last is not None and first <= when <= last:
            gaps.append({"at": when, "delta": -ch, "cause": "option_no_settlement", "order_id": None})
        if booked is None:                            # settled on Delta, still held in the record: closed, booked soon
            unbooked = True
            t.update(status="closed", held=0, close_reason=SETTLED, closed_at=when,
                     exit_price=fl(dz(f["price"]), 8) if f is not None else None)
    q = t["side"] * t["contracts"]
    E, X = sum(int(f["signed"]) for f in entry), sum(int(f["signed"]) for f in exits)
    closed = t["status"] == "closed"
    fee = sum((dz(f["fee"]) for f, _k in fills), ZERO)
    gst = None if not fills or any(f.get("fee_ex_gst") is None for f, _k in fills) else \
        sum((dz(f["fee"]) - dz(f["fee_ex_gst"]) for f, _k in fills), ZERO)
    flat = closed and bool(entry) and bool(exits) and E + X == 0
    gross = -sum((Decimal(int(f["signed"])) * dz(f["price"]) for f, _k in fills), ZERO) * cvv if flat and cvv is not None else None

    def px(fs):
        n = sum(abs(int(f["signed"])) for f in fs)
        return sum((Decimal(abs(int(f["signed"]))) * dz(f["price"]) for f in fs), ZERO) / n if n else None
    return {"t": t, "opt": True, "q": q, "own": fills, "entry": entry, "exits": exits, "offsets": [], "E": E, "X": X,
            "entered": bool(q), "closed": closed, "moves": moves, "gaps": gaps, "unbooked": unbooked,
            "how": "open" if not closed else SETTLED if expiry is not None else "own order" if exits else "no fill read",
            "t_open": entry[0]["at"] if entry else t.get("opened_at"),
            "t_close": (max(f["at"] for f in exits) if exits else t.get("closed_at")) if closed else None,
            "entry_px": px(entry), "exit_px": px(exits), "fees": fee, "gst": gst,
            "entry_fee": sum((dz(f["fee"]) for f in entry), ZERO), "exit_fee": sum((dz(f["fee"]) for f in exits), ZERO),
            "gross": gross, "net": None if gross is None else gross - fee, "confirmed": bool(flat and E == q),
            "first_fill_at": first}


CAUSE_TEXT = {
    "settlement": "an option Delta settled at its expiry that no trade here held",
    "option_size_differs": "an order of the options desk that filled a different size than its record",
    "option_fill_unrecorded": "an order of the options desk that filled on Delta and is not in its record",
    "option_fill_missing": "a fill in the options desk's record that Delta's history does not have",
    "option_no_settlement": "an option the desk booked as settled with no settlement on Delta",
}
AMBIGUOUS = frozenset({"option_fill_missing", "option_no_settlement"})
PX_TOL, FEE_TOL = Decimal("0.0000001"), Decimal("0.000005")


def issues(desk: str, tid: str, x: dict, at: float) -> list[dict]:
    """What is wrong between one leg's record and Delta's fills. The fee the desk books for an expiry is its estimate
    (Delta gives it only on the settlement), so an expired leg is judged on its result, a cent a contract allowed."""
    t, out = x["t"], []
    base = {"desk": desk, "trade_id": tid, "strategy": t.get("acct"), "product": t.get("product")}
    for g in x["gaps"]:
        if at - g["at"] > UNRECORDED_S:
            out.append({**base, "kind": "db_sync", "severity": "critical", "at": g["at"],
                        "title": f"Options desk: {CAUSE_TEXT[g['cause']]}",
                        "detail": f"{g['delta']:+d} contract(s)" + (f", order {g['order_id']}" if g.get("order_id") else "")})
    if x["unbooked"] and at - x["t_close"] > BOOK_S:
        out.append({**base, "kind": "unconfirmed", "severity": "critical", "at": x["t_close"],
                    "title": "Settled by Delta at its expiry, still open in the options desk's record",
                    "detail": f"settled {ist_text(x['t_close'])}; the desk books an expiry within about two minutes"})
    if x["entry_px"] is not None and t.get("fill") is not None and abs(dz(t["fill"]) - x["entry_px"]) > PX_TOL * x["entry_px"]:
        out.append({**base, "kind": "price", "severity": "warning", "at": x["t_open"],
                    "title": "Recorded entry price differs from Delta's fills",
                    "detail": f"record {t['fill']}, Delta {fl(x['entry_px'], 8)}"})
    if not x["confirmed"] or x["unbooked"] or t.get("pnl_usd") is None:
        return out
    expired = x["how"] == SETTLED
    if not expired and abs(dz(t["fees"]) - x["fees"]) > FEE_TOL:
        out.append({**base, "kind": "fees", "severity": "warning", "at": x["t_close"],
                    "title": "Recorded fees differ from Delta's", "impact_usd": fl(x["fees"] - dz(t["fees"]), 6),
                    "detail": f"record ${fl(dz(t['fees']), 6)}, Delta ${fl(x['fees'], 6)}"})
    off = x["net"] - dz(t["pnl_usd"])
    if abs(off) > (Decimal("0.01") * (1 + t["contracts"]) if expired else Decimal("0.0001")):
        out.append({**base, "kind": "pnl", "severity": "warning", "at": x["t_close"],
                    "title": "Recorded P&L differs from Delta's fills", "impact_usd": fl(off, 6),
                    "detail": f"record ${t['pnl_usd']}, from Delta's fills ${fl(x['net'], 6)}"})
    return out


# ── a copy as one trade of its strategy ──────────────────────────────────────────────────────────────────────────


def whole(legs: list[dict]) -> dict:
    """One copy's legs (pnl.trade_row's rows) as the ONE trade its strategy made: their money added up, open until its
    last leg is closed and the desk has closed it. Where a leg's own figure is not known, neither is the whole's."""
    legs = sorted(legs, key=lambda r: (r["entry_at"] or 0, r["id"]))
    a = legs[0]
    is_open = a["copy_open"] or any(r["status"] != "closed" for r in legs)

    def total(k, rs=None):
        vs = [r.get(k) for r in (rs if rs is not None else legs)]
        return None if any(v is None for v in vs) else fl(sum((dz(v) for v in vs), ZERO), 8)
    done, live_ = [r for r in legs if r["status"] == "closed"], [r for r in legs if r["status"] != "closed"]
    net, app_net = total("net", done), total("app_net", done)
    unreal = total("unrealised", live_)
    ends = [r["exit_at"] for r in done if r["exit_at"]]
    end = max(ends) if (ends and not is_open) else None
    side = sgn(sum(r["side"] * r["contracts"] for r in legs))
    margin = dz(a["copy_margin"]) or sum((dz(r["margin"]) for r in legs), ZERO)
    bases = [r["basis"] for r in legs if r["basis"] not in ("confirmed", "open")]
    return {**a, "id": a["copy"], "key": f"{a['desk']}|{a['copy']}", "product": word(a["desk"]), "side": side,
            "direction": "Options", "contracts": sum(r["contracts"] for r in legs), "status": "open" if is_open else "closed",
            "contracts_held": sum(r["side"] * r["contracts"] for r in live_), "legs_n": len(legs),
            "products_open": sorted({r["product"] for r in live_}), "entry_px": None, "exit_px": None, "exit_at": end,
            "held_s": (end - a["entry_at"]) if (end and a["entry_at"]) else a["held_s"],
            "basis": "open" if is_open else (bases[0] if bases else "confirmed"),
            "gross": None if is_open else total("gross"), "net": None if is_open else net,
            "net_after_funding": None if is_open else net, "app_net": None if is_open else app_net,
            "fees": total("fees"), "costs": total("fees"), "funding_est": None,
            "unrealised": fl(dz(unreal) + dz(net), 8) if (is_open and unreal is not None and net is not None) else None,
            "margin": fl(margin, 8), "ret_pct": fl(dz(net) / margin * 100, 4) if (not is_open and net is not None and margin) else None,
            "slippage_bps": None, "slippage_usd": None, "day_closed": core.ist_day(end) if end else None}
