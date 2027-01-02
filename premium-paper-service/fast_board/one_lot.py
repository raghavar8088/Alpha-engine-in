"""The Crypto and the Gold tab's own paper trades again, each at ONE LOT and 10x leverage (1 Jan 2027, the owner's asks: the tabs "Crypto 1Lot 10X"
and "Gold 1 Lot 10X").

No trade is added, left out or timed anew: every record the tab counts is here once, with its own entry, exit and costs. Only its
size changes: one Delta lot (0.001 BTC, 0.01 ETH, 0.001 XAUT; an option position, one lot of it) instead of the lots its account's sizing rule gave.
Pure: `figures` gets one book's records and returns dollars, `one_lot` a tab's two files: every
strategy's figures, and its trades, read when a strategy is opened; board.py writes them beside the tabs' files.
The Indian Market tab's options go the same way in rupees and without leverage: one_lot_india.py prices their records first.

    net         r_net x unit x lot: what the record made after all its costs, for one lot (r_net x unit is its result per coin)
    gross       its exit against its entry, one lot, before fees; cost = gross - net (Delta's fees with GST, funding where it is counted)
    margin      a future: a tenth of the position's value at the entry (10x). An option: the money the record itself says one lot blocks -
                the whole price for a bought one, which an exchange gives no leverage on
    held        the most margin at one moment: positions held together add up, a closed one gives its margin back first
    fall        the deepest fall of the running total of closed trades, in the order they closed
"""
import one_lot_india
import pack

# what one lot is, in the record's own units
LOTS = {"crypto": {"BTCUSD": 0.001, "BTC_SPOT": 0.001, "ETHUSD": 0.01, "BTC_OPT": 1.0},
        "gold": {"XAUTUSD": 0.001, "XAUUSD": 0.001, "XAUT_OPT": 1.0},
        "in_options": {one_lot_india.MKT: 1.0}}      # XAUUSD: the older strategies' name for the same Delta XAUTUSD prices
LOT = {m: x for s in LOTS.values() for m, x in s.items()}
OPTIONS = ("BTC_OPT", "XAUT_OPT", one_lot_india.MKT)
OZ = 0.001                    # the gold option buyers (GOB, GR70 ...) are recorded per ounce, without a margin of their own: a lot is 0.001 of it
IN_PRICE = {"XAUTUSD": (-0.15e-4, 0.95e-4), "XAUUSD": (-0.15e-4, 0.95e-4)}      # the slippage a price holds, as a share of the entry; see gross_of
LEVERAGE = 10
FIELDS = {"acct": 1, "mkt": 1, "sym": 1, "side": 1, "date": 1, "entry_t": 1, "exit_t": 1, "entry": 1, "exit": 1, "last": 1, "stop": 1, "target": 1,
          "unit": 1, "r_net": 1, "r_gross": 1, "margin_unit": 1, "reason": 1, "open": 1, "skip": 1, "sealed": 1, "rate": 1}
NEWEST = 40


def lot_of(t):
    return OZ if t["mkt"] == "XAUT_OPT" and not t.get("margin_unit") else LOT[t["mkt"]]


def net_of(t):
    return (t.get("r_net") or 0.0) * (t.get("unit") or 0.0) * lot_of(t)


def gross_of(t):
    own = (t.get("r_gross") or 0.0) * (t.get("unit") or 0.0)
    if t["mkt"] in OPTIONS:      # several legs can be in it: the record's own result before costs
        return own * lot_of(t)
    move = t["side"] * (t["exit"] - t["entry"])
    # the two differ by the slippage that is in the prices (up to 5.2 in 10,000 of the entry, on gold 0.9); by more when the trade was closed in parts:
    # its exit is then the last part's price, and only the record has the whole result
    low, high = IN_PRICE.get(t["mkt"], (-1.5e-4, 5.5e-4))
    return (move if low < (own - move) / t["entry"] < high else own) * LOT[t["mkt"]]


def margin_of(t):
    if t["mkt"] == one_lot_india.MKT:
        return t["margin_unit"]                      # nothing for a leg whose money stands on another leg of its combination
    if t["mkt"] in OPTIONS:
        return float(t.get("margin_unit") or t["entry"] * lot_of(t))
    return t["entry"] * LOT[t["mkt"]] / LEVERAGE


def most_held(trades):
    at = []
    for t in trades:
        m, start = margin_of(t), t["entry_t"]
        at.append((start, 1, m))
        if not t.get("open"):
            at.append((max(t.get("exit_t") or start, start + 1), 0, -m))
    held = most = 0.0
    for _, _, m in sorted(at):
        held += m
        most = max(most, held)
    return most


def figures(trades):
    """One book's figures in dollars; `trades`: its records without the skipped signals."""
    done = sorted((t for t in trades if not t.get("open")), key=lambda t: (t.get("exit_t") or 0, t["entry_t"]))
    on = [t for t in trades if t.get("open")]
    net = run = top = fall = 0.0
    wins = 0
    won = lost = sq = 0.0
    winners = []
    days = {}
    for t in done:
        p = net_of(t)
        net += p
        run += p
        top = max(top, run)
        fall = max(fall, top - run)
        wins += p > 0
        won += max(p, 0.0)
        lost += max(-p, 0.0)
        sq += p * p
        if p > 0:
            winners.append(p)
        d = days.setdefault(t["date"], [0.0, 0, 0, 0])
        d[0] += p
        d[1] += 1
        d[2] += p > 0
        d[3] |= t.get("sealed") is False
    open_net, gross = sum(map(net_of, on)), sum(map(gross_of, trades))      # before fees, the fees and the margins: open positions too, as the board's P&L
    return {"closed": len(done), "wins": wins, "net": net, "gross": gross, "cost": gross - net - open_net, "open": len(on), "openNet": open_net,
            "held": most_held(trades), "used": sum(map(margin_of, trades)), "fall": fall, "days": days,
            "won": won, "lost": lost, "sq": sq, "top5": sum(pack.biggest(winners))}


KEYS = ("closed", "wins", "net", "gross", "cost", "open", "openNet", "held", "used", "fall", "won", "lost", "sq", "top5")
SHOW = ("date", "sym", "side", "entry_t", "exit_t", "entry", "exit", "last", "stop", "target", "reason", "sealed")


def num(x):
    return round(x, 6) if isinstance(x, float) else x


def line(t, show=SHOW):
    return [num(t.get(k)) for k in show] + [num(net_of(t))]


def one_lot(status, read, memory, at=0, seg="crypto"):
    """(the figures' file, the trades' file, what the next run keeps). `read(ids)`: the records of those accounts. An account is read again when its book says another
    number of trades than the last run saw, holds a position (its open result moves) or has a trade that is not final; the desk writes
    its trades before its figures, so a book whose records do not match the board yet keeps what the last run made of it."""
    india = seg == "in_options"
    show = (*SHOW, "lots") if india else SHOW
    books = {(i, b["mkt"]): b for i, bs in (status.get("books") or {}).items() for b in bs if b.get("segment") == seg and (india or b["mkt"] in LOTS[seg])}
    old = {tuple(k.split("|", 1)): v for k, v in (memory.get("books") or {}).items()}

    def sign(b):
        return [b.get("closed"), b.get("open"), round((b.get("pnl") or 0) - (b.get("unrealised") or 0), 2)]

    todo = {k for k, b in books.items() if k not in old or len(old[k]["f"]) != len(KEYS) or old[k]["sign"] != sign(b) or b.get("open") or any(d[3] for d in old[k]["days"].values())}
    got = {}
    found = read(sorted({i for i, _ in todo})) if todo else ()
    for t in one_lot_india.records(found, set(status.get("as_option") or [])) if india else found:
        k = (t["acct"], t.get("shown") or t["mkt"])
        if k in todo and not t.get("skip"):
            got.setdefault(k, []).append(t)
    keep, off = {}, []
    for k, b in books.items():
        if k not in todo:
            keep[k] = old[k]
            continue
        ts = got.get(k, [])
        f = figures(ts)
        if f["closed"] != b.get("closed") or f["open"] != b.get("open"):
            off.append("|".join(k))
            if k in old and len(old[k]["f"]) == len(KEYS):
                keep[k] = old[k]
                continue
        keep[k] = {"sign": sign(b), "f": [num(f[x]) for x in KEYS], "days": {d: [num(v[0]), v[1], v[2], v[3]] for d, v in f["days"].items()},
                   "on": [line(t, show) for t in ts if t.get("open")],
                   "done": [line(t, show) for t in sorted((t for t in ts if not t.get("open")), key=lambda t: -(t.get("exit_t") or 0))],
                   "fx": max(((t["entry_t"], t["rate"]) for t in ts if t.get("rate")), default=None)}
    fx = max((tuple(v["fx"]) for v in keep.values() if v.get("fx")), default=(0, None))[1]
    dates = sorted({d for v in keep.values() for d in v["days"]})
    place = {d: n for n, d in enumerate(dates)}
    exit_at = SHOW.index("exit_t") + 1
    out = {"v": 1, "at": int(at), "fx": fx, "lev": 1 if india else LEVERAGE, "keys": KEYS, "dates": dates, "off": off,
           "rows": [["|".join(k), *v["f"], [x for d, p in sorted(v["days"].items()) for x in (place[d], *p)]] for k, v in keep.items()],
           "show": ["key", *show, "net"], "open": [["|".join(k), *x] for k, v in keep.items() for x in v["on"]],
           "closed": sorted((["|".join(k), *x] for k, v in keep.items() for x in v["done"][:NEWEST]), key=lambda x: -(x[exit_at] or 0))[:400]}
    trades = {"v": 1, "at": int(at), "show": [*show, "net"], "books": {"|".join(k): [v["on"], v["done"]] for k, v in keep.items()}}
    return out, trades, {"books": {"|".join(k): v for k, v in keep.items()}}
