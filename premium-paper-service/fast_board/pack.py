"""One ready-made file per market tab of the Premium Strategies page (30 Dec 2026).

The page used to ask for every account of the desk (5.4 MB) and then, for the Rank and the day boxes, for the trades of every
strategy one by one: 1,854 requests on Options & F&O, 8 at a time, a quarter of a second of travel each. The page only ever
adds those trades up by day. Here they are added up once, for everybody: one file a tab, with that tab's accounts, their
books and each book's days. Pure: `pack` gets what the desk's database holds and returns plain JSON values.
"""

TABS = {"indian": ("in_options", "in_equity", "in_equity_daily"), "crypto": ("crypto",), "gold": ("gold",), "global": ("global",)}
SUFFIX = "_IXO"                                      # an index strategy's trade on the real option (asOption.ts)
LEAVE_ACC = {"by_market", "variants", "curve", "positions"}      # read only by the All accounts tab, which keeps the full answer
INDIAN_ONLY = ("high_grade", "cupid_share", "strongest_shares", "momentum_nifty500", "stocks_top")
TOP = 5                                              # the page's "Profit without top 5 trades"
DAY = 9                                              # values a day of days_of has
OTHER_MODULES = ("ath_stocks", "stock_calls")         # their own pages read these from their own answer


def num(x):
    """Four decimals; a result too small for them keeps its sign, so a day of a fraction of a paisa stays green or red."""
    if not isinstance(x, float):
        return x
    r = round(x, 4)
    if r == 0 and x != 0:
        return 0.0001 if x > 0 else -0.0001
    return int(r) if r == int(r) else r


def shown_mkt(mkt, as_option):
    """The market a trade is shown under, None when the page leaves the record out (asOption.ts asShown)."""
    m = str(mkt or "")
    if not m.endswith(SUFFIX):
        return None if m in as_option else m
    own = m[: -len(SUFFIX)]
    return own if own in as_option else None


def biggest(wins):
    return sorted(wins, reverse=True)[:TOP]


def extra(days):
    """What the days alone cannot say about a book's single trades: [the sum of their squared results, its five biggest winners], for the
    page's T-stat and its profit without them (2 Jan 2027)."""
    return [num(sum(d[7] for d in days)), *(num(p) for p in biggest([p for d in days for p in d[8]]))]


def days_of(trades, as_option):
    """{market: {date: [pnl, trades, wins, losses, gross won, gross lost, provisional, sum of the squared
    results, its biggest winners]}} of the closed trades, as the page groups them."""
    marked = any(str(t.get("mkt")) in as_option or str(t.get("mkt")).endswith(SUFFIX) for t in trades)
    out = {}
    for t in trades:
        if t.get("skip") or t.get("open") or not t.get("date"):
            continue
        m = shown_mkt(t.get("mkt"), as_option) if marked else str(t.get("mkt") or "")
        if m is None:
            continue
        p = t.get("pnl") or 0.0
        d = out.setdefault(m, {}).setdefault(t["date"], [0.0, 0, 0, 0, 0.0, 0.0, 0, 0.0, []])
        d[0] += p
        d[1] += 1
        d[7] += p * p
        if p > 0:
            d[2] += 1
            d[4] += p
            d[8] = biggest(d[8] + [p])
        elif p < 0:
            d[3] += 1
            d[5] -= p
        if t.get("sealed") is False:
            d[6] = 1
    return out


def pack(tab, accounts, status, days_by_acct, at=0):
    segs = TABS[tab]
    by_id = {a["id"]: a for a in accounts}
    # an account that trades on this tab comes with all its books: a study's own view also counts its other markets
    books = [(i, b) for i, bs in (status.get("books") or {}).items() if any(b.get("segment") in segs for b in bs) for b in bs]
    ids = sorted({i for i, _ in books if i in by_id})
    acc_k = [k for k in dict.fromkeys(k for i in ids for k in by_id[i]) if k not in LEAVE_ACC]
    book_k = list(dict.fromkeys(k for _, b in books for k in b))
    dates = sorted({d for i, b in books for d in days_by_acct.get(i, {}).get(b["mkt"], ())})
    place = {d: n for n, d in enumerate(dates)}
    rows, days, more = [], [], []
    for i, b in books:
        rows.append([i, *(num(b.get(k)) for k in book_k)])
        flat = []
        for d, v in sorted(days_by_acct.get(i, {}).get(b["mkt"], {}).items()):
            flat += [place[d], num(v[0]), v[1], v[2], v[3], num(v[4]), num(v[5]), v[6]]
        days.append(flat)
        more.append(extra(days_by_acct.get(i, {}).get(b["mkt"], {}).values()))
    st = {k: v for k, v in status.items() if k not in ("books", "segments", *OTHER_MODULES) and (tab == "indian" or k not in INDIAN_ONLY)}
    st["segments"] = {s: v for s, v in (status.get("segments") or {}).items() if s in segs}
    return {"v": 1, "tab": tab, "at": int(at), "status": st, "accK": acc_k, "acc": [[num(by_id[i].get(k)) for k in acc_k] for i in ids],
            "bookK": book_k, "books": rows, "dates": dates, "days": days, "x": more}
