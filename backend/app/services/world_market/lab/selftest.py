"""Functional verification before a strategy may trade - NOT a backtest: nothing here measures or ranks profit.

verify_specs   each strategy runs on synthetic markets (trend up, trend down, range with shocks), bar after bar, and
               every signal it emits must be well-formed: a side, a stop on the losing side within 0.05%-20% of the
               price, a target on the winning side, a valid entry type, positive time limits; its exit rule must
               answer for both sides; no exception may escape. The indicators it uses are checked for look-ahead
               (a value computed on the history up to a bar equals the value computed with later bars present).
               The market-intelligence read runs on the same data. Signal counts here say only that the rule CAN
               fire; they are never shown as results.
verify_broker  the paper broker's arithmetic on fixed scenarios: sizing from risk, book-walk fills, fees + GST,
               stops never better than the print that triggered them, targets only on a trade-through, breakeven
               after costs, partial exits, funding direction, resting orders and their expiry, time limits."""

from __future__ import annotations

import hashlib
import math
import time
from pathlib import Path

import numpy as np

from . import config as C
from . import indicators as I
from . import strategies as S
from .broker import BookState, Broker, Sink, leverage_for, liq_price
from .market import MarketData, intelligence, macro_events, next_funding

HERE = Path(__file__).parent


def code_hash() -> str:
    h = hashlib.sha256()
    for f in ("strategies.py", "indicators.py", "market.py", "broker.py", "selftest.py", "research.py"):
        try:
            h.update((HERE / f).read_bytes())
        except OSError:
            pass
    return h.hexdigest()[:16]


# ------------------------------------------------------------------------------------------- synthetic markets
def _series(seed: int, kind: str, days: int = 92, start: int | None = None):
    rng = np.random.default_rng(seed)
    n = days * 1440
    t0 = (start or (int(time.time()) // 86400 * 86400 - days * 86400))
    t = t0 + 60 * np.arange(n, dtype=np.int64)
    vol = np.empty(n)
    v = 0.0006
    for i in range(0, n, 240):                                    # volatility regimes every 4 hours
        v = float(np.clip(v * math.exp(rng.normal(0, 0.25)), 0.00025, 0.0025))
        vol[i:i + 240] = v
    drift = np.zeros(n)                                           # per minute: 0.000005 = about 0.7% a day
    if kind == "up":
        drift[:] = 0.000005
    elif kind == "down":
        drift[:] = -0.000005
    seg = n // 12
    for k in range(12):                                           # alternating sub-trends inside every scenario
        drift[k * seg:(k + 1) * seg] += (0.00002 if k % 2 == 0 else -0.00002) * (1 if kind != "range" else 1.5)
    if kind == "range":
        drift *= np.sign(np.sin(np.arange(n) / 700.0))
    r = drift + vol * rng.standard_t(4, n) / math.sqrt(2)
    for j in rng.choice(n - 100, 12, replace=False):              # shocks (liquidation-like) and their reversals
        r[j] += rng.choice([-1, 1]) * 0.012
        r[j + 1:j + 20] += -np.sign(r[j]) * 0.0002
    c = 43000 * np.exp(np.cumsum(r))
    o = np.concatenate([[c[0]], c[:-1]])
    hi = np.maximum(o, c) * (1 + np.abs(rng.normal(0, 0.0003, n)))
    lo = np.minimum(o, c) * (1 - np.abs(rng.normal(0, 0.0003, n)))
    vlm = np.round(rng.lognormal(7.5, 0.6, n) * (1 + 300 * np.abs(r)))
    share = np.clip(0.5 + r / (4 * vol), 0.05, 0.95)
    buy = np.round(vlm * share)
    sell = vlm - buy
    return np.column_stack([t, o, hi, lo, c, vlm, buy, sell])


def _agg(a: np.ndarray, sec: int) -> np.ndarray:
    k = a[:, 0].astype(np.int64) // sec
    need = sec // 60
    idx = np.flatnonzero(np.diff(np.concatenate([[k[0] - 1], k])))
    out = []
    for j, s in enumerate(idx):
        e = idx[j + 1] if j + 1 < len(idx) else len(a)
        if e - s != need:
            continue
        g = a[s:e]
        out.append([k[s] * sec, g[0, 1], g[:, 2].max(), g[:, 3].min(), g[-1, 4], g[:, 5].sum(), g[:, 6].sum(), g[:, 7].sum()])
    return np.array(out)


class Synth:
    """A MarketData whose bars can be cut at any time (only bars CLOSED by then are visible)."""

    def __init__(self, seed: int, kind: str, mvrv: float, netflow_z: float):
        self.kind = kind
        a1 = _series(seed, kind)
        self.full = {tf: (a1 if tf == "1m" else _agg(a1, sec)) for tf, sec in C.TF.items()}
        rng = np.random.default_rng(seed + 7)
        t1h = self.full["1h"][:, 0].astype(np.int64)
        self.oi = 60000 * np.exp(np.cumsum(rng.normal(0, 0.004, len(a1))))
        self.fund = np.clip(0.01 + np.cumsum(rng.normal(0, 0.002, len(t1h))) * 0.2, -0.05, 0.05)
        self.t1h = t1h
        md = self.md = MarketData()
        md.oi_hist = [(int(t), float(self.oi[i * 60])) for i, t in enumerate(t1h)]
        md.funding_hist = [(int(t), float(f)) for t, f in zip(t1h, self.fund)]
        md.onchain = {"latest": {"CapMVRVCur": mvrv, "date": "synthetic"}, "netflow": {"z": netflow_z}}
        eth = self.full["5m"].copy()
        eth[:, 1:5] = eth[:, 1:5] / 43000 * 1500 * (1 + rng.normal(0, 0.0005, (len(eth), 1)))
        nq = self.full["5m"].copy()
        nq[:, 1:5] = nq[:, 1:5] / 43000 * 21000
        self.eth, self.nq = eth, nq
        self.t_end = int(a1[-1, 0]) + 60
        md.events = macro_events() + [{"kind": "cpi", "t": self.t_end - 5 * 3600, "label": "CPI synthetic"}]
        self.rng = rng

    def cut(self, now: int):
        md = self.md
        for tf, arr in self.full.items():
            sec = C.TF[tf]
            k = int(np.searchsorted(arr[:, 0], now - sec, side="right"))
            keep = C.KEEP_BARS[tf]
            b = md.bars[tf]
            b.rows = arr[max(0, k - keep):k].tolist()
            b._touch()
        for arr, b in ((self.eth, md.refs["ETHUSD"]["bars"]), (self.nq, md.nq["bars"])):
            k = int(np.searchsorted(arr[:, 0], now - 300, side="right"))
            b.rows = arr[max(0, k - 2000):k].tolist()
            b._touch()
        i1 = int(np.searchsorted(self.full["1m"][:, 0], now - 60, side="right")) - 1
        px = float(self.full["1m"][i1, 4])
        md.ticker = {"oi": float(self.oi[i1]), "spot": px, "mark": px}
        md.oi_min = {int(self.full["1m"][j, 0]): float(self.oi[j]) for j in range(max(0, i1 - 1500), i1 + 1, 5)}
        j = max(0, int(np.searchsorted(self.t1h, now, side="right")) - 1)
        md.funding_rate = float(self.fund[j])
        md.next_funding_t = next_funding(now)
        md.mark = px
        imb = self.rng.uniform(-0.6, 0.6)
        bsz, asz = 1000 * (1 + imb), 1000 * (1 - imb)
        md.book.set([(px - 0.5 * (k + 1), bsz) for k in range(40)], [(px + 0.5 * k, asz) for k in range(40)], now, recv=now)
        md.flow.recent.clear()
        for k in range(30):
            md.flow.trade(now - 59 + 2 * k, px, float(self.rng.integers(10, 200)), 1 if self.rng.random() < 0.5 + imb / 2 else -1)
        md.ws["connected"] = True
        return px


# --------------------------------------------------------------------------------------------- the checks
def check_signal(sig, px: float) -> str | None:
    if not isinstance(sig, S.Signal):
        return f"returned {type(sig).__name__}, not a Signal"
    if sig.side not in (1, -1):
        return f"side {sig.side}"
    ref = sig.ref
    if not I.fin(ref, sig.stop) or ref <= 0:
        return "non-finite reference or stop"
    d = (ref - sig.stop) * sig.side
    if d <= 0:
        return f"stop {sig.stop} not on the losing side of {ref}"
    if not (0.0005 <= d / ref <= 0.20):
        return f"stop distance {d / ref:.4%} outside 0.05%-20%"
    if sig.target is not None and (sig.target - ref) * sig.side <= 0:
        return f"target {sig.target} not on the winning side of {ref}"
    if sig.entry not in ("market", "limit"):
        return f"entry {sig.entry}"
    if sig.entry == "limit" and (sig.limit is None or sig.ttl_s <= 0):
        return "limit entry without a price or a validity"
    if sig.max_hold_s <= 0:
        return "no time limit"
    if sig.be_r is not None and sig.be_r <= 0:
        return "breakeven trigger <= 0"
    if sig.trail and (sig.trail.get("kind") not in ("atr", "st") or sig.trail.get("tf") not in C.TF):
        return f"bad trail {sig.trail}"
    if sig.partial and not (0 < sig.partial[0] < 1 and sig.partial[1] > 0):
        return f"bad partial {sig.partial}"
    if abs(ref - px) / px > 0.08:
        return f"reference {ref} far from the market {px}"
    return None


def lookahead_check(seed: int = 3) -> list[str]:
    """Indicator values at a bar must not change when later bars are appended."""
    rng = np.random.default_rng(seed)
    n = 900
    c = 40000 * np.exp(np.cumsum(rng.normal(0, 0.003, n)))
    h, l = c * (1 + np.abs(rng.normal(0, 0.002, n))), c * (1 - np.abs(rng.normal(0, 0.002, n)))
    v = rng.lognormal(5, 0.5, n)
    t = 1_700_000_000 + 300 * np.arange(n)
    fns = {
        "ema": lambda k: I.ema(c[:k], 20), "sma": lambda k: I.sma(c[:k], 20), "rsi": lambda k: I.rsi(c[:k], 14),
        "atr": lambda k: I.atr(h[:k], l[:k], c[:k], 14), "adx": lambda k: I.adx(h[:k], l[:k], c[:k], 14)[0],
        "bollinger": lambda k: I.bollinger(c[:k], 30, 2)[1], "keltner": lambda k: I.keltner(h[:k], l[:k], c[:k], 20, 2)[1],
        "macd": lambda k: I.macd(c[:k])[2], "roc": lambda k: I.roc(c[:k], 8),
        "supertrend": lambda k: I.supertrend(h[:k], l[:k], c[:k], 10, 3)[0],
        "vwap": lambda k: I.session_vwap(t[:k], h[:k], l[:k], c[:k], v[:k])[0],
        "swing_high": lambda k: I.swings(h[:k], l[:k], 3, 3)[0], "swing_low": lambda k: I.swings(h[:k], l[:k], 3, 3)[1],
        "prior_high": lambda k: I.prior_highest(h[:k], 20), "pct_rank": lambda k: I.pct_rank(c[:k], 200),
        "linreg": lambda k: I.linreg_slope(c[:k], 12),
    }
    bad = []
    for name, f in fns.items():
        full = f(n)
        for k in (250, 400, 611, 777):
            part = f(k)
            a, b = part[k - 1], full[k - 1]
            if not ((np.isnan(a) and np.isnan(b)) or abs(a - b) <= 1e-9 * max(1.0, abs(b))):
                bad.append(f"{name} at bar {k - 1}: {a} with history only vs {b} with later bars")
                break
    return bad


SCENARIOS = [(11, "up", 0.85, -2.0), (12, "down", 3.3, 2.0), (13, "range", 1.8, 0.3)]


def verify_specs(specs: list, quick: bool = False) -> dict:
    """{key: {ok, why, calls, signals, exits_checked, errors}}."""
    la = lookahead_check()
    res = {sp.key: {"ok": True, "why": None, "calls": 0, "signals": 0, "long": 0, "short": 0, "errors": [],
                    "exits_checked": 0} for sp in specs}
    intel_errors = []
    steps_a = 60 if quick else 220
    steps_b = 60 if quick else 220
    for seed, kind, mvrv, nz in (SCENARIOS[:1] if quick else SCENARIOS):
        syn = Synth(seed, kind, mvrv, nz)
        states = {sp.key: {} for sp in specs}
        grid = [syn.t_end - 3600 * k for k in range(steps_a, 0, -1)] + [syn.t_end - 300 * k for k in range(steps_b, 0, -1)]
        for i, now in enumerate(grid):
            px = syn.cut(now)
            intel = {}
            if i % 12 == 0:
                try:
                    intel = intelligence(syn.md, now)
                except Exception as exc:  # noqa: BLE001
                    intel_errors.append(f"{kind}: {type(exc).__name__}: {exc}")
            for sp in specs:
                sec = C.TF[sp.tf]
                if sp.scan == "bar" and now % sec:
                    continue
                r = res[sp.key]
                ctx = S.Ctx(syn.md, now, intel, states[sp.key])
                sig = None
                try:
                    for dt in ((0, 5, 10, 15) if sp.scan == "tick" else (0,)):   # a tick rule sees several scans
                        ctx.now = now + dt
                        r["calls"] += 1
                        sig = sp.fn(ctx, sp.params) or sig
                except Exception as exc:  # noqa: BLE001
                    r["errors"].append(f"{kind} t={now}: {type(exc).__name__}: {exc}")
                    continue
                if sig is not None:
                    why = check_signal(sig, px)
                    if why:
                        r["errors"].append(f"{kind} t={now}: malformed signal: {why}")
                    else:
                        r["signals"] += 1
                        r["long" if sig.side > 0 else "short"] += 1
                if sp.exit_fn is not None and i % 5 == 0:
                    for side in (1, -1):
                        pos = {"side": side, "entry_px": px, "stop": px * (1 - side * 0.01), "qty": 10, "status": "open"}
                        try:
                            out = sp.exit_fn(ctx, sp.params, pos)
                            if out is not None and not isinstance(out, str):
                                r["errors"].append(f"exit rule returned {type(out).__name__}")
                            r["exits_checked"] += 1
                        except Exception as exc:  # noqa: BLE001
                            r["errors"].append(f"{kind} exit rule: {type(exc).__name__}: {exc}")
    for k, r in res.items():
        if r["errors"]:
            r["ok"] = False
            r["why"] = r["errors"][0]
            r["errors"] = r["errors"][:5]
        elif r["calls"] == 0:
            r["ok"] = False
            r["why"] = "never evaluated"
        if la:
            r["ok"] = False
            r["why"] = "indicator look-ahead: " + la[0]
        r["exercised"] = r["signals"] > 0
        r["lookahead_ok"] = not la
        r["intel_ok"] = not intel_errors
        r["checked_t"] = time.time()
        r["hash"] = code_hash()
    if intel_errors:
        for r in res.values():
            r["intel_errors"] = intel_errors[:3]
    return res


# --------------------------------------------------------------------------------------------- the broker
class _MemSink(Sink):
    def __init__(self):
        self.trades, self.orders, self.logs, self.positions = [], [], [], {}

    def pos(self, p):
        self.positions[p["_id"]] = dict(p)

    def pos_gone(self, pid):
        self.positions.pop(pid, None)

    def trade(self, tr):
        self.trades.append(tr)

    def order(self, o):
        self.orders.append(o)

    def log(self, level, msg, **kw):
        self.logs.append((level, msg))


def _bench(px: float = 43000.0, fx: float = 90.0):
    md = MarketData()
    md.book.set([(px - 0.5 * (k + 1), 50) for k in range(60)], [(px + 0.5 * k, 50) for k in range(60)], time.time())
    sink = _MemSink()
    clock = {"t": 1_800_000_000.0}
    books = {}

    def book_of(b):
        if b not in books:
            books[b] = BookState(b, 1_000_000.0)
        return books[b]

    br = Broker(book_of, sink, lambda: fx, md, lambda: clock["t"])
    spec = S.Spec("TEST-1", "test", "intraday", "5m", lambda c, p: None, "", {}, [])
    return md, br, sink, clock, spec, books


def verify_broker() -> dict:
    checks = []

    def ok(name, cond, detail=""):
        checks.append({"check": name, "ok": bool(cond), "detail": detail})

    settings = dict(C.DEFAULT_SETTINGS)
    fx = 90.0
    # 1. sizing, market fill by walking the book, fees + GST, stop fill never better than the triggering print
    md, br, sink, clock, spec, books = _bench()
    sig = S.Signal(side=1, stop=42800.0, target=43400.0, ref=43000.0, be_r=None)
    p, why = br.open("rec:T", spec, sig, risk_inr=5000, leverage=10, free_margin_inr=1e6, signal_id="s", regime="x", settings=settings)
    ok("market entry opens", p is not None, why)
    if p:
        exp_qty = int(5000 / fx / ((43000.0 - 42800.0) * C.CONTRACT_BTC))
        ok("size from risk", p["qty"] == exp_qty, f"{p['qty']} vs {exp_qty}")
        vw, _ = md.book.walk(1, p["qty"])
        ok("entry = book walk", abs(p["entry_px"] - vw) < 1e-9, f"{p['entry_px']} vs {vw}")
        fee = p["entry_px"] * p["qty"] * C.CONTRACT_BTC * C.TAKER_FEE
        ok("taker fee + 18% GST", abs(p["fees_usd"] - fee) < 1e-9 and abs(p["gst_usd"] - fee * 0.18) < 1e-9)
        clock["t"] += 60
        br.on_trade(clock["t"], 42800.5)
        ok("no stop above the stop price", p["_id"] in br.positions)
        br.on_trade(clock["t"], 42799.0)
        ok("stop triggers on a print through it", p["_id"] not in br.positions)
        tr = sink.trades[-1] if sink.trades else None
        if tr:
            ok("stop fill never better than the print", tr["exit_px"] <= 42799.0, f"exit {tr['exit_px']}")
            gross = (tr["exit_px"] - tr["entry_px"]) * tr["qty"] * C.CONTRACT_BTC
            ok("gross P&L arithmetic", abs(tr["gross_usd"] - gross) < 1e-6, f"{tr['gross_usd']} vs {gross}")
            ok("net = gross - fees - GST + funding",
               abs(tr["net_usd"] - (tr["gross_usd"] - tr["fees_usd"] - tr["gst_usd"] + tr["funding_usd"])) < 1e-9)
            ok("INR at the trade's rate", abs(tr["net_inr"] - tr["net_usd"] * fx) < 1e-6)
            ok("a stopped trade loses about 1R plus costs", -1.6 < tr["r"] < -0.95, f"{tr['r']:.3f}R")
            ok("book equity follows the trade", abs(books["rec:T"].realised - tr["net_inr"]) < 1e-6)
    # 2. targets fill only on a trade-through, as a maker
    md, br, sink, clock, spec, books = _bench()
    sig = S.Signal(side=-1, stop=43200.0, target=42600.0, ref=43000.0, be_r=None)
    p, _ = br.open("rec:T", spec, sig, risk_inr=5000, leverage=10, free_margin_inr=1e6, signal_id="s", regime=None, settings=settings)
    if p:
        br.on_trade(clock["t"] + 5, 42600.0)
        ok("a touch of the target is not a fill", p["_id"] in br.positions)
        br.on_trade(clock["t"] + 6, 42599.5)
        tr = sink.trades[-1] if sink.trades else {}
        ok("short target fills at the target on a trade-through", tr.get("exit_px") == 42600.0 and tr.get("reason") == "target",
           str(tr.get("exit_px")))
        ok("target exit pays the maker fee", tr and abs(tr["exits"][0]["fee_usd"] - 42600.0 * tr["qty"] * C.CONTRACT_BTC * C.MAKER_FEE) < 1e-9)
        ok("a winning short is positive", tr and tr["net_inr"] > 0)
    # 3. breakeven after costs
    md, br, sink, clock, spec, books = _bench()
    sig = S.Signal(side=1, stop=42800.0, target=None, ref=43000.0, be_r=1.0, max_hold_s=3600)
    p, _ = br.open("rec:T", spec, sig, risk_inr=5000, leverage=10, free_margin_inr=1e6, signal_id="s", regime=None, settings=settings)
    if p:
        br.on_trade(clock["t"] + 1, p["entry_px"] + p["r_dist"] + 1)
        ok("stop moves to breakeven after costs at +1R", p["stop"] > p["entry_px"], f"stop {p['stop']} entry {p['entry_px']}")
        md.book.set([(p["stop"] - 0.5 * k, 500) for k in range(60)], [(p["stop"] + 0.5 * (k + 1), 500) for k in range(60)], time.time())
        br.on_trade(clock["t"] + 2, p["stop"] - 0.5)
        tr = sink.trades[-1] if sink.trades else {}
        ok("breakeven exit is near zero", tr and abs(tr["r"]) < 0.08, f"{tr.get('r')}")
        ok("its reason says breakeven", tr.get("reason") == "breakeven stop", tr.get("reason"))
    # 4. funding direction: longs pay a positive rate
    md, br, sink, clock, spec, books = _bench()
    sig = S.Signal(side=1, stop=42500.0, target=None, ref=43000.0, be_r=None, max_hold_s=86400)
    p, _ = br.open("rec:T", spec, sig, risk_inr=5000, leverage=10, free_margin_inr=1e6, signal_id="s", regime=None, settings=settings)
    if p:
        br.on_funding(clock["t"] + 10, 0.01, 43000.0)
        exp = -p["qty"] * C.CONTRACT_BTC * 43000.0 * 0.0001
        ok("a long pays positive funding", abs(p["funding_usd"] - exp) < 1e-9 and exp < 0, f"{p['funding_usd']}")
        clock["t"] += 86400 + 1
        br.on_clock(clock["t"])
        tr = sink.trades[-1] if sink.trades else {}
        ok("the time limit closes at market", tr.get("reason") == "time limit")
        ok("funding is in the trade's net", tr and abs(tr["funding_usd"] - exp) < 1e-9)
    # 5. resting entry: never crosses, fills on a trade-through, expires
    md, br, sink, clock, spec, books = _bench()
    sig = S.Signal(side=1, stop=42700.0, target=43600.0, ref=42950.0, entry="limit", limit=42950.0, ttl_s=600, be_r=None)
    p, _ = br.open("desk", spec, sig, risk_inr=5000, leverage=10, free_margin_inr=1e6, signal_id="s", regime=None, settings=settings)
    if p:
        ok("resting buy waits", p["status"] == "pending" and p["limit"] == 42950.0)
        br.on_trade(clock["t"] + 1, 42950.0)
        ok("a touch is not a fill", p["status"] == "pending")
        br.on_trade(clock["t"] + 2, 42949.5)
        ok("a trade-through fills it as a maker", p["status"] == "open" and p["entry_px"] == 42950.0 and p["maker_entry"])
        ok("desk orders are logged", any(o["status"] == "filled" for o in sink.orders))
    sig = S.Signal(side=-1, stop=43300.0, target=42500.0, ref=42990.0, entry="limit", limit=42990.0, ttl_s=60, be_r=None)
    p, _ = br.open("rec:T2", spec, sig, risk_inr=5000, leverage=10, free_margin_inr=1e6, signal_id="s", regime=None, settings=settings)
    if p:
        ok("a sell limit below the ask is re-priced to the ask (post-only)", p["limit"] == md.book.asks[0][0], str(p["limit"]))
        br.on_clock(clock["t"] + 61)
        ok("an unfilled resting order expires", p["_id"] not in br.positions)
    # 6. partial exit and breakeven on the rest
    md, br, sink, clock, spec, books = _bench()
    sig = S.Signal(side=1, stop=42800.0, target=None, ref=43000.0, be_r=None, partial=(0.5, 1.5), max_hold_s=86400)
    p, _ = br.open("rec:T", spec, sig, risk_inr=5000, leverage=10, free_margin_inr=1e6, signal_id="s", regime=None, settings=settings)
    if p:
        q0 = p["qty"]
        br.on_trade(clock["t"] + 1, p["partial_px"] + 0.5)
        ok("half exits at 1.5R", p["qty"] == q0 - int(q0 * 0.5), f"{p['qty']} of {q0}")
        ok("the rest moves to breakeven", p["stop"] > p["entry_px"])
    # 7. leverage and liquidation
    ok("a wide stop lowers leverage", leverage_for(0.12, 10) < 10 and leverage_for(0.005, 10) == 10)
    ok("liquidation beyond the stop", liq_price(43000, 1, leverage_for(0.12, 10)) < 43000 * (1 - 0.12))
    # 8. cost guard
    md, br, sink, clock, spec, books = _bench()
    sig = S.Signal(side=1, stop=42950.0, target=43100.0, ref=43000.0, be_r=None)
    p, why = br.open("rec:T", spec, sig, risk_inr=5000, leverage=10, free_margin_inr=1e6, signal_id="s", regime=None, settings=settings)
    ok("the cost guard refuses a too-tight stop", p is None and "costs" in why, why)
    bad = [c for c in checks if not c["ok"]]
    return {"ok": not bad, "why": (bad[0]["check"] + ": " + bad[0]["detail"]) if bad else None, "checks": checks,
            "t": time.time()}
