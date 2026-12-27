"""Connection health, execution health and alerts for the Delta real-money account (5 Dec 2026). Read only: it
looks at Delta's answers, the desks' records and premium_live's own heartbeat in memory, and writes only the
tracker's collections (dtk_alerts, dtk_events, dtk_state).

A good connection is never taken as proof that execution is right: the overall light is the worse of the connection
checks and the execution checks (the account against the records, protection, unconfirmed orders, the engines)."""

from __future__ import annotations

import asyncio
import logging
import statistics
import uuid
from decimal import Decimal

from app.services.delta_tracker import core, live, options, sync
from app.services.delta_tracker.core import C, TrackerError, dz, fl, ist_text, now

logger = logging.getLogger("delta_tracker")

RANK = {"healthy": 0, "unknown": 1, "degraded": 2, "attention": 3, "critical": 4}
LIGHT = {"healthy": "🟢", "degraded": "🟡", "attention": "🟠", "critical": "🔴", "unknown": "⚪"}
PERSIST_S = 300.0               # a mismatch older than this is "persistent": critical
UNCONFIRMED_S = 120.0
SYNC_LATE_S, SYNC_STALE_S = 300.0, 1800.0
LAT_WARN_MS, LAT_BAD_MS = 2000.0, 5000.0
SLIP_WARN_BPS = 25.0            # entry fill this far beyond the strategy's planned price
FUNDING_WARN_PCT = 0.05         # funding rate (% per interval, Delta's figure) on the side the account pays
FEE_SHARE_WARN = 0.5            # a day's fees above this share of its gross P&L (and FEE_MIN_USD)
FEE_MIN_USD = 0.5
EVENT_ALERT_S = 86400.0         # alerts about one event (an outside order, a refused entry) stay up a day
DEEP_EVERY_S = 120.0


def worst(states) -> str:
    out = "healthy"
    for s in states:
        if RANK.get(s, 1) > RANK[out]:
            out = s
    return out


def _check(key, group, label, status, value=None, detail=None, at=None) -> dict:
    return {"key": key, "group": group, "label": label, "status": status, "light": LIGHT[status], "value": value,
            "detail": detail, "at": at}


def _age(t, at):
    return None if not t else at - float(t)


def _pct(vals, q):
    if not vals:
        return None
    vals = sorted(vals)
    return vals[min(len(vals) - 1, int(round(q * (len(vals) - 1))))]


def unconfirmed(t: dict, at: float) -> bool:
    """An order whose answer has not come in time, or an expired option the desk has not booked."""
    if t.get("status") not in ("entering", "closing"):
        return False
    if t.get("opt"):
        return options.booking_late(t, at)
    return at - float(t.get("updated_at") or t.get("created_at") or at) > UNCONFIRMED_S


def _since(t: dict):
    return t.get("settle_t") if t.get("opt") else t.get("updated_at") or t.get("created_at")


# ── what both the checks and the alerts look at ──────────────────────────────────────────────────────────────────


async def gather(database) -> dict:
    """One look at everything: the account now, the open real trades, the copy's progress, the engines' and the
    watcher's heartbeats, Delta's answers and the database."""
    at = now()
    g = {"at": at, "snap": None, "snap_error": None, "open": [], "sync": {}, "db_ms": None, "db_error": None,
         "recent": {"opened": [], "errors": [], "last_ok": None, "last_fail": None}}
    try:
        g["snap"] = await live.snapshot()
    except TrackerError as exc:
        g["snap_error"] = str(exc)[:240]
    if database is not None:
        t0 = now()
        try:
            await database.dtk_state.find_one({"_id": "ping"})
            g["db_ms"] = round((now() - t0) * 1000, 1)
        except Exception as exc:                     # noqa: BLE001
            g["db_error"] = f"{exc.__class__.__name__}: {str(exc)[:160]}"
        if g["db_error"] is None:
            try:
                g["open"] = await live.open_trades(database)
                for name in sync.STREAMS:
                    g["sync"][name] = await sync.state(database, name)
                for k, d in core.desks().items():
                    coll = getattr(database, d.trades_coll)
                    async for t in coll.find({"mode": "live", "opened_at": {"$gte": at - 86400}},
                                             {"created_at": 1, "opened_at": 1, "paper_entry_t": 1, "acct": 1}):
                        g["recent"]["opened"].append(t)
                    async for t in coll.find({"mode": "live", "status": "error", "updated_at": {"$gte": at - 86400}},
                                             {"acct": 1, "mkt": 1, "product": 1, "reason": 1, "updated_at": 1, "side": 1,
                                              "contracts": 1}):
                        t["desk"] = k
                        g["recent"]["errors"].append(t)
                    ok = await coll.find_one({"mode": "live", "opened_at": {"$gt": 0}}, {"opened_at": 1}, sort=[("opened_at", -1)])
                    if ok and (g["recent"]["last_ok"] is None or ok["opened_at"] > g["recent"]["last_ok"]):
                        g["recent"]["last_ok"] = float(ok["opened_at"])
                    bad = await coll.find_one({"mode": "live", "status": "error"}, {"updated_at": 1}, sort=[("updated_at", -1)])
                    if bad and bad.get("updated_at") and (g["recent"]["last_fail"] is None or bad["updated_at"] > g["recent"]["last_fail"]):
                        g["recent"]["last_fail"] = float(bad["updated_at"])
            except Exception as exc:                 # noqa: BLE001
                g["db_error"] = f"{exc.__class__.__name__}: {str(exc)[:160]}"
    pl = core.pl()
    w = getattr(pl, "_WATCH", {}) or {}
    g["watch"] = {"at": w.get("at") or None, "errors": w.get("errors"), "last_error": w.get("last_error"),
                  "stream": {k: dict(v) for k, v in (w.get("stream") or {}).items()}, "rest_at": w.get("rest_at") or None}
    g["tick_s"] = float(getattr(pl, "TICK_S", 20))
    g["watch_poll_s"] = float(getattr(pl, "WATCH_POLL_S", 1.0))
    g["api"] = {**C.stats, "cool_until": C.cool_until, "lat": list(C.lat), "fails": list(C.fails)}
    return g


# ── the checks ───────────────────────────────────────────────────────────────────────────────────────────────────


def checks(g: dict) -> list[dict]:
    """Every check with its light and the reason. Pure."""
    at, out = g["at"], []
    api = g["api"]
    snap = g["snap"]
    # connection
    if api.get("auth_ok") is False:
        out.append(_check("auth", "connection", "Authentication", "critical", "refused",
                          "Delta refused the API keys (HTTP 401/403)", api.get("auth_at")))
    elif api.get("auth_ok") is None:
        out.append(_check("auth", "connection", "Authentication", "unknown", "not tried yet", None, None))
    else:
        out.append(_check("auth", "connection", "Authentication", "healthy", "accepted",
                          f"last signed answer {ist_text(api.get('auth_at'))}", api.get("auth_at")))
    lat5 = [ms for t, ms, _k in api["lat"] if at - t < 300]
    fails5 = [x for x in api["fails"] if at - x[0] < 300]
    tries = len(lat5) + sum(1 for x in fails5 if "no answer" in x[2])
    ok_age = _age(api.get("last_ok_at"), at)
    if ok_age is None:
        st, det = "unknown", "no answer read yet"
    elif ok_age > 120:
        st, det = "critical", f"no good answer for {ok_age:.0f} s ({api.get('last_fail')})"
    elif tries and len(fails5) / tries > 0.2:
        st, det = "degraded", f"{len(fails5)} of {tries} reads failed in 5 min (last: {api.get('last_fail')})"
    else:
        st, det = "healthy", f"{len(lat5)} reads in 5 min, {len(fails5)} failed"
    out.append(_check("rest", "connection", "Delta REST API", st, f"{len(fails5)} failed / {tries}", det, api.get("last_ok_at")))
    p50, p95 = _pct(lat5, 0.5), _pct(lat5, 0.95)
    st = "unknown" if p95 is None else "attention" if p95 > LAT_BAD_MS else "degraded" if p95 > LAT_WARN_MS else "healthy"
    out.append(_check("api_latency", "connection", "API latency", st,
                      None if p50 is None else f"{p50:.0f} ms median, {p95:.0f} ms p95", "over the last 5 minutes"))
    cool = api.get("cool_until") or 0
    rl_hour = sum(1 for x in api["fails"] if at - x[0] < 3600 and "429" in x[2])
    if cool > at:
        out.append(_check("rate_limit", "connection", "Rate limiting", "attention", f"waiting {cool - at:.0f} s",
                          "Delta's rate limit was reached: the tracker waits it out (the desks keep priority)", cool))
    else:
        out.append(_check("rate_limit", "connection", "Rate limiting", "degraded" if rl_hour else "healthy",
                          f"{rl_hour} in the last hour", None, api.get("last_429_at")))
    streams = g["watch"]["stream"]
    if streams:
        bad = {k: v.get("error") for k, v in streams.items() if v.get("error")}
        out.append(_check("websocket", "connection", "Delta price stream (the desks' watcher)",
                          "degraded" if bad else "healthy", f"{len(streams) - len(bad)} of {len(streams)} connected",
                          ("down: " + "; ".join(f"{k}: {v}" for k, v in bad.items()) + " (the watcher reads the REST ticker)")
                          if bad else "Delta's l1_orderbook stream, public; the tracker itself reads REST"))
    else:
        out.append(_check("websocket", "connection", "Delta price stream (the desks' watcher)", "unknown", "not started",
                          "the desks' watcher has not opened Delta's stream (no watched product, or not started)"))
    if snap is None:
        out.append(_check("freshness", "connection", "Account data freshness", "critical", "not read", g["snap_error"]))
    else:
        for name in ("positions", "orders", "wallet", "tickers"):
            v = snap["fresh"][name]
            age = _age(v.get("ok_at"), at)
            st = "unknown" if age is None else "critical" if age > 120 else "attention" if age > 30 else "healthy"
            out.append(_check(f"fresh_{name}", "connection", f"{name.capitalize()} sync", st,
                              None if age is None else f"{age:.0f} s ago", v.get("error"), v.get("ok_at")))
    for name, st_ in g["sync"].items():
        age = _age(st_.get("last_ok"), at)
        holes = len(st_.get("holes") or [])
        if age is None:
            st, det = "unknown", "not copied yet"
        elif age > SYNC_STALE_S:
            st, det = "attention", f"last copied {age / 60:.0f} min ago"
        elif age > SYNC_LATE_S or holes:
            st, det = "degraded", f"last copied {age:.0f} s ago" + (f"; {holes} window(s) still to read" if holes else "")
        else:
            st, det = "healthy", f"copied {age:.0f} s ago"
        if st_.get("last_err") and (st_.get("last_err_at") or 0) > (st_.get("last_ok") or 0):
            det += f"; last error: {st_['last_err']}"
        det += "; history complete back to Delta's earliest" if st_.get("back_done") else "; still copying older history"
        out.append(_check(f"sync_{name}", "connection", f"{sync.STREAMS[name]['what'].capitalize()} copy", st,
                          ist_text(st_.get("newest_us", 0) / 1e6) if st_.get("newest_us") else None, det, st_.get("last_ok")))
    if g["db_error"]:
        out.append(_check("db", "connection", "Database", "critical", "failing", g["db_error"]))
    else:
        out.append(_check("db", "connection", "Database", "degraded" if (g["db_ms"] or 0) > 1000 else "healthy",
                          f"{g['db_ms']} ms", "the desks' database (read by the tracker; it writes only its own dtk_ collections)"))
    # execution
    if snap is not None:
        open_syms = {p["product"] for p in snap["positions"] if p["size"]}
        for k, st_ in (snap.get("desks") or {}).items():
            last = st_.get("last_cycle_at")
            age = _age(last, at)
            mine = set(st_.get("products") or []) & open_syms
            lim = max(300.0, 6 * g["tick_s"])
            if st_.get("mode") not in ("live", "shadow") and not mine:
                st, det = "healthy", "off, nothing open"
            elif age is None:
                st, det = "unknown", "no cycle recorded"
            elif age > lim:
                st = "critical" if mine else "attention"
                det = f"no cycle for {age / 60:.1f} min" + (f" while {', '.join(sorted(mine))} positions are open" if mine else "")
            elif int(st_.get("errors_in_row") or 0) >= 3:
                st, det = "degraded", f"{st_.get('errors_in_row')} failed cycles in a row: {st_.get('last_error')}"
            elif mine and options.paper_quiet_s(st_):
                quiet = options.paper_quiet_s(st_)
                st, det = "attention", ("the paper desk it copies has been silent "
                                        + ("a long time" if quiet == float("inf") else f"{quiet / 60:.0f} min")
                                        + f" while {', '.join(sorted(mine))} are open: their exits wait for it")
            else:
                st, det = "healthy", f"last cycle {age:.0f} s ago (every {g['tick_s']:.0f} s)"
            out.append(_check(f"engine_{k}", "execution", f"Engine: {st_.get('title') or k}", st,
                              st_.get("mode"), det, last))
        watched = [t for t in g["open"] if (t.get("legs") or {}).get("stop_app") or (t.get("legs") or {}).get("target_app")]
        wage = _age(g["watch"]["at"], at)
        lim = max(30.0, 20 * g["watch_poll_s"])
        if not watched:
            out.append(_check("protection_monitor", "execution", "Protection monitoring", "healthy", "nothing watched",
                              "no open trade has a stop or target watched by this server", g["watch"]["at"]))
        elif wage is None or wage > lim:
            out.append(_check("protection_monitor", "execution", "Protection monitoring", "critical",
                              "stalled" if wage else "not running",
                              f"{len(watched)} trade(s) rely on this server's watched stop or target; the watcher last looked "
                              f"{'never' if wage is None else f'{wage:.0f} s ago'}", g["watch"]["at"]))
        else:
            out.append(_check("protection_monitor", "execution", "Protection monitoring", "healthy",
                              f"{len(watched)} watched", f"the watcher looked {wage:.1f} s ago", g["watch"]["at"]))
        rows = snap.get("recon") or []
        bad = [r for r in rows if r["status"] == "mismatch"]
        part = [r for r in rows if r["status"] == "partial"]
        pend = [r for r in rows if r["status"] == "pending"]
        stale = [r for r in rows if r["status"] == "stale"]
        if bad:
            persistent = [r for r in bad if at - float(r.get("gap_seen_at") or at) > PERSIST_S]
            st = "critical" if persistent else "attention"
            det = "; ".join(f"{r['product']}: Delta {r['delta']:+d}, app {r['app']:+d} (difference {r['diff']:+d})" for r in bad)
        elif part:
            st, det = "attention", "; ".join(f"{r['product']}: {r['orphan_orders']} orphan order(s), "
                                             f"{r['unprotected_trades']} unprotected trade(s)" for r in part)
        elif stale:
            st, det = "unknown", "positions not read recently"
        elif pend:
            st, det = "degraded", "; ".join(f"{r['product']}: settling" for r in pend)
        else:
            st, det = "healthy", f"{len(rows)} product(s) match"
        out.append(_check("recon", "execution", "Application vs Delta positions", st,
                          f"{len(bad)} mismatch, {len(part)} partial", det))
        pos = [p for p in snap["positions"] if p["size"]]
        bare = [p for p in pos if p["protection"] == "unprotected"]
        half = [p for p in pos if p["protection"] == "partial"]
        seen = [p for p in pos if p["protection"] == "watched"]     # options: no stop rests on Delta, their desk closes them
        st = "critical" if bare else "attention" if half else "healthy"
        det = [f"{p['product']} {p['size']:+d}: {p['protection']} (stop cover {p['stop_cover']}, watched {p['watched']})"
               for p in bare + half] + ([options_watched(len(seen))] if seen else [])
        out.append(_check("protection", "execution", "Positions protected", st,
                          f"{len(pos) - len(bare) - len(half) - len(seen)} of {len(pos)} fully"
                          + (f", {len(seen)} watched by this server" if seen else ""), "; ".join(det) or None))
        liq = [p for p in pos if p.get("liq_risk") in ("critical", "warning")]
        st = "critical" if any(p["liq_risk"] == "critical" for p in liq) else "attention" if liq else "healthy"
        out.append(_check("liquidation", "execution", "Liquidation distance", st,
                          ", ".join(f"{p['product']} {p['liq_distance_pct']}%" for p in pos if p.get("liq_distance_pct") is not None) or None,
                          "the mark's distance to the liquidation price"))
    unconf = [t for t in g["open"] if unconfirmed(t, at)]
    out.append(_check("unconfirmed", "execution", "Unconfirmed orders", "critical" if unconf else "healthy",
                      str(len(unconf)), "; ".join(f"{t['desk']} {t.get('acct')} {t.get('status')} since "
                                                  f"{ist_text(_since(t))}" for t in unconf[:5]) or None))
    lat = [float(t["opened_at"]) - float(t["created_at"]) for t in g["recent"]["opened"]
           if t.get("opened_at") and t.get("created_at") and float(t["opened_at"]) >= float(t["created_at"])]
    if lat:
        p50e, p95e = statistics.median(lat), _pct(lat, 0.95)
        st = "degraded" if p95e > 10 else "healthy"
        out.append(_check("exec_latency", "execution", "Execution latency (decision to fill)", st,
                          f"{p50e:.2f} s median, {p95e:.2f} s p95", f"{len(lat)} entries in the last 24 h"))
    else:
        out.append(_check("exec_latency", "execution", "Execution latency (decision to fill)", "unknown", None,
                          "no entry in the last 24 h"))
    errs = g["recent"]["errors"]
    out.append(_check("failures", "execution", "Failed executions (24 h)", "degraded" if errs else "healthy", str(len(errs)),
                      "; ".join(f"{t['desk']} {t.get('acct')}: {str(t.get('reason') or '')[:80]}" for t in errs[-3:]) or None))
    out.append(_check("last_exec", "execution", "Last successful / failed execution", "healthy",
                      f"{ist_text(g['recent']['last_ok']) or '—'} / {ist_text(g['recent']['last_fail']) or '—'}",
                      None, g["recent"]["last_ok"]))
    return out


def options_watched(n: int) -> str:
    """The one way the options are guarded, said wherever they are counted: a green light must not read as a stop."""
    return (f"{n} option position{'' if n == 1 else 's'}: no stop rests on Delta; the options desk closes "
            f"{'it' if n == 1 else 'them'} from this server when the paper trade closes")


def overall(cs: list[dict]) -> dict:
    conn = worst(c["status"] for c in cs if c["group"] == "connection")
    exe = worst(c["status"] for c in cs if c["group"] == "execution")
    st = worst([conn, exe])
    reasons = [f"{c['label']}: {c['detail'] or c['value']}" for c in sorted(cs, key=lambda c: -RANK[c["status"]])
               if c["status"] not in ("healthy",)][:8]
    words = {"healthy": "Healthy", "degraded": "Degraded", "attention": "Attention required", "critical": "Critical",
             "unknown": "Unknown"}
    return {"status": st, "light": LIGHT[st], "text": words[st], "connection": conn, "execution": exe,
            "reasons": reasons,
            "note": "A good API connection is not proof that execution is right: the light is the worse of the "
                    "connection and the execution checks."}


# ── alerts ───────────────────────────────────────────────────────────────────────────────────────────────────────


def _alert(severity, kind, title, *, product=None, desk=None, strategy=None, description=None, evidence=None,
           impact=None, action=None, first_seen=None) -> dict:
    return {"severity": severity, "kind": kind, "title": title, "product": product, "desk": desk, "strategy": strategy,
            "description": description, "evidence": evidence, "impact": impact, "action": action,
            "first_seen": first_seen}


ACTION_FIX = ("Open the desk's page (Delta Exchange Live Trading): its caution can book trades Delta no longer holds as "
              "closed, or close / match the difference with one order. This tracker never sends an order.")


def live_alerts(g: dict) -> dict[str, dict]:
    """Alerts on the account and the desks now. Pure."""
    at, out = g["at"], {}
    snap = g["snap"]
    api = g["api"]
    if snap is None or snap["fresh"]["positions"].get("stale"):
        out["stale|positions"] = _alert("warning", "stale_data", "Positions not read recently",
                                        description=(g.get("snap_error") or (snap or {}).get("fresh", {}).get("positions", {}).get("error")
                                                     or "the last positions read is older than 30 s"),
                                        action="See Connection Health.")
    if api.get("auth_ok") is False:
        out["api|auth"] = _alert("critical", "api", "Delta refused the API keys",
                                 description="signed reads answer HTTP 401/403", action="Check the keys on the server.")
    elif api.get("last_ok_at") and at - api["last_ok_at"] > 120:
        out["api|down"] = _alert("critical", "api", "Delta's API not answering",
                                 description=f"no good answer for {at - api['last_ok_at']:.0f} s: {api.get('last_fail')}",
                                 action="See Connection Health; the desks retry by themselves.")
    lat5 = [ms for t, ms, _k in api["lat"] if at - t < 300]
    if lat5 and _pct(lat5, 0.95) > LAT_BAD_MS * 0.6:
        out["api|slow"] = _alert("warning", "api_latency", "Delta's API is slow",
                                 description=f"{_pct(lat5, 0.95):.0f} ms p95 over 5 min")
    if (api.get("cool_until") or 0) > at:
        out["api|ratelimit"] = _alert("warning", "rate_limit", "Delta's rate limit reached",
                                      description=f"the tracker waits {api['cool_until'] - at:.0f} s")
    for name, st_ in g["sync"].items():
        if st_.get("last_ok") and at - st_["last_ok"] > SYNC_LATE_S:
            out[f"sync|{name}"] = _alert("warning", "delayed_sync", f"{sync.STREAMS[name]['what'].capitalize()} copy delayed",
                                         description=f"last copied {(at - st_['last_ok']) / 60:.0f} min ago; "
                                                     f"{st_.get('last_err') or ''}")
    if snap is None or snap["fresh"]["positions"].get("stale"):
        return out                                  # no judgement on positions from a stale read
    cvs = {p["product"]: (p.get("cv"), p.get("mark")) for p in snap["positions"]}
    for r in snap.get("recon") or []:
        sym = r["product"]
        if r["status"] == "mismatch":
            seen = float(r.get("gap_seen_at") or at)
            cv, mark = cvs.get(sym, (None, None))
            expo = abs(r["diff"]) * cv * mark if (cv and mark) else None
            out[f"mismatch|{sym}"] = _alert(
                "critical" if at - seen > PERSIST_S else "warning", "mismatch",
                ("Persistent mismatch" if at - seen > PERSIST_S else "Mismatch") + f": {sym}", product=sym,
                description=f"Delta holds {r['delta']:+d}, the app's open trades {r['app']:+d} (difference {r['diff']:+d})",
                evidence={"delta": r["delta"], "app": r["app"], "diff": r["diff"], "unheld": r["unheld"],
                          "unmanaged": r["unmanaged"], "desks": [d["desk"] for d in r["desks"]], "since": seen},
                impact=(f"${expo:,.2f} of exposure no trade accounts for" if expo is not None else None),
                action="See App vs Delta for the cause and evidence. " + ACTION_FIX, first_seen=seen)
            if r["app"] == 0 and r["delta"]:
                out[f"unexpected|{sym}"] = _alert("critical", "unexpected_position", f"Unexpected position: {sym}",
                                                  product=sym,
                                                  description=f"Delta holds {r['delta']:+d} and no open trade here owns any of it",
                                                  action=ACTION_FIX, first_seen=seen)
        if r.get("orphan_orders"):
            out[f"orphan|{sym}"] = _alert("warning", "orphan_order", f"Orphaned protective order: {sym}", product=sym,
                                          description=f"{r['orphan_orders']} resting order(s) with this app's id whose "
                                                      "trade is not open", action="See Live Orders (orphan).")
    for p in snap["positions"]:
        if not p["size"]:
            continue
        sym = p["product"]
        if p["protection"] == "unprotected":
            ours = bool(p.get("opt") and p.get("trades"))      # an options desk's: its pass has stopped
            out[f"unprotected|{sym}"] = _alert("critical", "unprotected", f"Unprotected position: {sym}", product=sym,
                                               description=f"{p['size']:+d} contracts with no stop resting on Delta and "
                                                           + ("the options desk that closes them not running" if ours
                                                              else "none watched by this server"),
                                               impact=f"${p.get('value_usd') or 0:,.2f} notional",
                                               action="Check the backend: nothing follows this option's exit until the "
                                                      "options desk runs again." if ours else
                                                      "See Live Positions; the desk restores its stops each cycle.")
        if p.get("liq_risk") in ("critical", "warning"):
            out[f"liq|{sym}"] = _alert("critical" if p["liq_risk"] == "critical" else "warning", "liquidation",
                                       f"Liquidation risk: {sym}", product=sym,
                                       description=f"mark {p['mark']} is {p['liq_distance_pct']}% from liquidation at {p['liq']}")
        tk = (snap.get("tickers") or {}).get(sym) or {}
        rate = tk.get("funding_rate")
        if rate is not None and abs(float(rate)) >= FUNDING_WARN_PCT and float(rate) * p["size"] > 0:
            out[f"funding|{sym}"] = _alert("warning", "funding", f"High funding: {sym}", product=sym,
                                           description=f"funding rate {float(rate):+.4f}% on the side the account holds "
                                                       f"({p['size']:+d})")
    for o in snap.get("orders") or []:
        if int(o.get("filled") or 0) > 0 and int(o.get("unfilled") or 0) > 0:
            out[f"partial|{o['id']}"] = _alert("warning", "partial_fill", f"Partially filled order: {o.get('product')}",
                                               product=o.get("product"), desk=o.get("desk"), strategy=o.get("strategy"),
                                               description=f"{o.get('side')} {o.get('filled')} of {o.get('size')} filled, "
                                                           f"{o.get('unfilled')} resting",
                                               evidence={"order_id": o["id"], "cid": o.get("cid")})
    for t in g["open"]:
        if unconfirmed(t, at):
            out[f"unconfirmed|{t['desk']}|{t['_id']}"] = _alert(
                "critical", "unconfirmed", f"Unconfirmed execution: {t.get('acct')}", product=t.get("product"),
                desk=t["desk"], strategy=t.get("acct"),
                description=(f"expired {ist_text(_since(t))}, not booked by the options desk yet" if t.get("opt") else
                             f"{t.get('status')} since {ist_text(_since(t))}"),
                evidence={"trade_id": str(t["_id"]), "reason": t.get("reason")})
    open_syms = {p["product"] for p in snap["positions"] if p["size"]}
    for k, st_ in (snap.get("desks") or {}).items():
        mine = set(st_.get("products") or []) & open_syms
        age = _age(st_.get("last_cycle_at"), at)
        if mine and st_.get("mode") in ("live", "shadow") and age is not None and age > max(300.0, 6 * g["tick_s"]):
            out[f"engine|{k}"] = _alert("critical", "engine", f"Engine stalled with positions open: {st_.get('title') or k}",
                                        desk=k, description=f"no cycle for {age / 60:.1f} min; open: {', '.join(sorted(mine))}")
    watched = [t for t in g["open"] if (t.get("legs") or {}).get("stop_app") or (t.get("legs") or {}).get("target_app")]
    wage = _age(g["watch"]["at"], at)
    if watched and (wage is None or wage > max(30.0, 20 * g["watch_poll_s"])):
        out["watcher"] = _alert("critical", "protection_monitor", "Protection monitoring stopped",
                                description=f"{len(watched)} trade(s) rely on this server's watched stop or target; "
                                            f"the watcher last looked {'never' if wage is None else f'{wage:.0f} s ago'}")
    return out


DETECTION_SEVERITY = {"duplicate": "critical", "missing": "critical", "db_sync": "critical", "unconfirmed": "critical",
                      "reversal": "critical", "quantity": "warning", "price": "warning", "fees": "warning",
                      "pnl": "warning"}


def deep_alerts(rep: dict, rows: list[dict], days: list[dict], errors: list[dict], at: float) -> dict[str, dict]:
    """Alerts from the reconciliation's findings and the day's trades (events of the last EVENT_ALERT_S). Pure."""
    out = {}
    for d in rep.get("detections") or []:
        if not d.get("at") or at - d["at"] > EVENT_ALERT_S:
            continue
        key = f"det|{d['kind']}|{d.get('desk')}|{d.get('trade_id') or d.get('product')}|{int(d['at'])}"
        out[key] = _alert(DETECTION_SEVERITY.get(d["kind"], "warning"), d["kind"], d["title"], product=d.get("product"),
                          desk=d.get("desk"), strategy=d.get("strategy"), description=d.get("detail"),
                          evidence={"trade_id": d.get("trade_id"), "at": d["at"]},
                          impact=(f"${d['impact_usd']}" if d.get("impact_usd") is not None else None),
                          action="See Trade History / Trace Trade for this trade.", first_seen=d["at"])
    for o in rep.get("outside") or []:
        if at - o["at"] > EVENT_ALERT_S:
            continue
        out[f"outside|{o['order_id']}"] = _alert(
            "critical", "external", f"Order placed outside this app: {o['side']} {o['size']} {o['product']}",
            product=o["product"], description=f"at {o.get('price')} ({o['source']}); no trade here records it",
            evidence={"order_id": o["order_id"], "at": o["at"], "fills": o.get("fills")},
            impact="the account's position changed with no strategy owning the change",
            action="See App vs Delta. " + ACTION_FIX, first_seen=o["at"])
    for t in errors:
        ts = float(t.get("updated_at") or 0)
        if at - ts > EVENT_ALERT_S:
            continue
        out[f"rejected|{t['desk']}|{t['_id']}"] = _alert(
            "warning", "rejected", f"Entry refused or failed: {t.get('acct')}", product=t.get("product"), desk=t["desk"],
            strategy=t.get("acct"), description=str(t.get("reason") or "")[:240], first_seen=ts)
    for r in rows:
        if r.get("entry_at") and at - r["entry_at"] < EVENT_ALERT_S and r.get("slippage_bps") is not None \
                and r["slippage_bps"] > SLIP_WARN_BPS:
            out[f"slip|{r['key']}"] = _alert(
                "warning", "slippage", f"High slippage: {r['strategy']} {r['product']}", product=r["product"],
                desk=r["desk"], strategy=r["strategy"],
                description=f"entry {r['entry_px']} against the plan's {r['plan_px']}: {r['slippage_bps']:.1f} bps "
                            f"(${r.get('slippage_usd')})", first_seen=r["entry_at"])
    if days:
        d = days[-1]
        fees, gross = -dz(d["fees"]), (None if d["gross"] is None else dz(d["gross"]))   # Decimals: never x float
        if fees > Decimal(str(FEE_MIN_USD)) and gross is not None and gross > 0 and                 fees > gross * Decimal(str(FEE_SHARE_WARN)):
            out[f"fees|{d['day']}"] = _alert("warning", "fees", "Fees above half of today's gross P&L",
                                             description=f"fees ${fl(fees, 4)} against gross ${fl(gross, 4)}")
    return out


async def _event(database, kind, title, *, group="system", severity="info", detail=None, product=None, desk=None,
                 strategy=None, data=None, at=None) -> None:
    try:
        await database.dtk_events.insert_one({"_id": uuid.uuid4().hex, "at": at or now(), "kind": kind, "group": group,
                                              "title": title, "severity": severity, "detail": detail,
                                              "product": product, "desk": desk, "strategy": strategy, "data": data or {}})
    except Exception:                                # noqa: BLE001
        logger.warning("delta tracker: event not written", exc_info=True)


EVENT_OF = {"mismatch": ("mismatch_detected", "mismatch_resolved", "recon"),
            "unexpected_position": ("alert_raised", "alert_resolved", "recon"),
            "api": ("api_lost", "api_restored", "system"), "engine": ("engine_stalled", "engine_resumed", "system"),
            "protection_monitor": ("watcher_stalled", "watcher_resumed", "system"),
            "unprotected": ("alert_raised", "alert_resolved", "recon")}
UPDATABLE = ("severity", "title", "description", "evidence", "impact", "action", "product", "desk", "strategy")


async def apply(database, raised: dict[str, dict], src: str, at: float | None = None) -> dict:
    """Store this pass's alerts: a new one is inserted (and an event written for the critical kinds), a standing one
    refreshed, one no longer raised resolved (with its time). Only alerts of this pass's source are resolved."""
    at = at or now()
    coll = database.dtk_alerts
    active = {}
    async for a in coll.find({"resolved_at": None, "src": src}):
        active[a["key"]] = a
    made = resolved = 0
    for key, a in raised.items():
        cur = active.get(key)
        if cur is None:
            doc = {**a, "_id": f"{key}|{int(at * 1000)}", "key": key, "src": src, "first_seen": a.get("first_seen") or at,
                   "last_seen": at, "resolved_at": None, "status": "active", "count": 1}
            await coll.insert_one(doc)
            made += 1
            ev = EVENT_OF.get(a["kind"])
            if ev or a["severity"] == "critical":
                kind_, _r, group = ev or ("alert_raised", "alert_resolved", "recon")
                await _event(database, kind_, a["title"], group=group, severity=a["severity"],
                             detail=a.get("description"), product=a.get("product"), desk=a.get("desk"),
                             strategy=a.get("strategy"), data={"alert": doc["_id"]}, at=at)
        else:
            upd = {k: a.get(k) for k in UPDATABLE if a.get(k) != cur.get(k)}
            if upd or at - float(cur.get("last_seen") or 0) > 60:
                upd.update(last_seen=at, count=int(cur.get("count") or 0) + 1)
                await coll.update_one({"_id": cur["_id"]}, {"$set": upd})
    for key, cur in active.items():
        if key in raised:
            continue
        await coll.update_one({"_id": cur["_id"]}, {"$set": {"resolved_at": at, "status": "resolved"}})
        resolved += 1
        ev = EVENT_OF.get(cur.get("kind"))
        if ev or cur.get("severity") == "critical":
            _m, kind_, group = ev or ("alert_raised", "alert_resolved", "recon")
            await _event(database, kind_, f"Resolved: {cur.get('title')}", group=group, severity="info",
                         detail=f"lasted {(at - float(cur.get('first_seen') or at)) / 60:.1f} min", product=cur.get("product"),
                         desk=cur.get("desk"), strategy=cur.get("strategy"), data={"alert": cur["_id"]}, at=at)
    return {"raised": len(raised), "new": made, "resolved": resolved}


_OBS = {"deep_at": 0.0, "modes": None}


async def observe(database, deep: bool | None = None) -> dict:
    """One monitoring pass (the background loop's): alerts on the account now; every DEEP_EVERY_S also the
    reconciliation's findings; and events for a desk switched on or off. Never raises."""
    out = {}
    try:
        g = await gather(database)
        out["live"] = await apply(database, live_alerts(g), "live", g["at"])
        snap = g["snap"]
        if snap is not None:
            modes = {k: v.get("mode") for k, v in (snap.get("desks") or {}).items()}
            if _OBS["modes"] is None:
                st = await database.dtk_state.find_one({"_id": "observe"}) or {}
                _OBS["modes"] = st.get("modes") or modes
            for k, m in modes.items():
                was = (_OBS["modes"] or {}).get(k)
                if was is not None and was != m:
                    await _event(database, "desk_mode", f"{core.desk_title(k)} switched {was} to {m}", group="switch",
                                 severity="warning", desk=k, data={"from": was, "to": m})
            if modes != _OBS["modes"]:
                _OBS["modes"] = modes
                await database.dtk_state.update_one({"_id": "observe"}, {"$set": {"modes": modes, "updated": now()}},
                                                    upsert=True)
        if deep or (deep is None and now() - _OBS["deep_at"] > DEEP_EVERY_S):
            _OBS["deep_at"] = now()
            from app.services.delta_tracker import pnl, recon
            rep = await recon.report()
            ds = await pnl.dataset()
            out["deep"] = await apply(database, deep_alerts(rep, ds["rows"], ds["days"], g["recent"]["errors"], g["at"]),
                                      "deep", g["at"])
    except Exception:                                # noqa: BLE001 - monitoring never stops the loop
        logger.warning("delta tracker: observe pass failed", exc_info=True)
    return out


async def health(database) -> dict:
    """The Connection Health tab."""
    g = await gather(database)
    cs = checks(g)
    active = []
    if database is not None and g["db_error"] is None:
        dead = await core.gone(database)
        async for a in database.dtk_alerts.find({"resolved_at": None}):
            if not about_deleted(dead, a):
                active.append(a)
    return {"at": g["at"], "overall": overall(cs), "checks": cs,
            "alerts_active": {"critical": sum(1 for a in active if a.get("severity") == "critical"),
                              "warning": sum(1 for a in active if a.get("severity") == "warning")},
            "api": {k: g["api"].get(k) for k in ("ok", "failed", "rate_limited", "last_ok_at", "last_fail_at", "last_fail",
                                                  "since", "last_429_at")},
            "watcher": {k: g["watch"].get(k) for k in ("at", "errors", "last_error", "rest_at")},
            "tracker": {"read_only": True, "client": "GET only (ReadOnlyDelta)", "writes": "dtk_* collections only"}}


def about_deleted(dead: core.Gone, a: dict) -> bool:
    """A stored alert about a strategy since deleted from that desk (25 Dec 2026): kept, but shown and counted nowhere."""
    return dead.hides(a.get("desk"), a.get("first_seen"), a.get("strategy"), a.get("product"), a.get("title"))


async def alerts(database, *, status: str | None = None, severity: str | None = None, product: str | None = None,
                 strategy: str | None = None, from_ts: float | None = None, to_ts: float | None = None,
                 limit: int = 300) -> dict:
    q: dict = {}
    if status == "active":
        q["resolved_at"] = None
    if severity:
        q["severity"] = severity
    if product:
        q["product"] = product
    if strategy:
        q["strategy"] = strategy
    dead = await core.gone(database)
    rows = [a async for a in database.dtk_alerts.find(q).sort("last_seen", -1).limit(2000) if not about_deleted(dead, a)]
    if status == "resolved":
        rows = [a for a in rows if a.get("resolved_at")]
    if from_ts:
        rows = [a for a in rows if float(a.get("last_seen") or 0) >= from_ts]
    if to_ts:
        rows = [a for a in rows if float(a.get("first_seen") or 0) < to_ts]
    for a in rows:
        a["id"] = a.pop("_id")
        a["light"] = "🔴" if a.get("severity") == "critical" else "🟡"
    return {"alerts": rows[:limit], "n": len(rows),
            "active": {"critical": sum(1 for a in rows if a.get("resolved_at") is None and a.get("severity") == "critical"),
                       "warning": sum(1 for a in rows if a.get("resolved_at") is None and a.get("severity") == "warning")}}
