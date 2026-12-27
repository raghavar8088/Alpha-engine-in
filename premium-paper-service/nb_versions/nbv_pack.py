"""Trades as columns of small whole numbers, packed as text: what the page reads, for the two years' test and for the paper trading alike."""
import base64
import collections
import gzip
import json


def pack(x) -> str: return base64.b64encode(gzip.compress(json.dumps(x, separators=(",", ":"), ensure_ascii=False).encode(), 9, mtime=0)).decode()


def trades(docs) -> list:
    """ledger documents (one a leg) -> trades in the order they were opened. An option sold in two parts is one trade: its exit is the average price of
    the sales. A call and a put bought together are two."""
    g = collections.OrderedDict()
    for d in sorted(docs, key=lambda d: (d["entry_t"], d["_id"])):
        k = (d["acct"], d["entry_t"], d["sym"], d["side"], d["entry"], d["setup"].split(" · second half")[0]); g.setdefault(k, []).append(d)
    out = []
    for (acct, t, sym, side, entry, _), L in g.items():
        q = sum(int(d["fixed_qty"]) for d in L); op = any(d["open"] for d in L); last = max(L, key=lambda d: (d["open"], d["exit_t"] or 0))
        out.append({"acct": acct, "date": L[0]["date"], "entry_t": t, "exit_t": None if op else int(last["exit_t"]), "sym": sym, "side": side, "q": q, "entry": entry, "exit": sum(d["exit"] * d["fixed_qty"] for d in L) / q,
                    "net": sum(d["r_net"] * d["unit"] * d["fixed_qty"] for d in L), "why": "open" if op else last["reason"], "open": op, "parts": len(L)})
    return out


def columns(ts, at) -> dict:
    """a = at(account), s = contract (sym), sd = side (only if something was sold to open), q, en / ex = paise, t = minute of the entry after t0, h = minutes
    held (-1: still open), p = rupees after charges, w = why it ended, x = rows sold in parts"""
    t0 = ts[0]["entry_t"] // 60 * 60 if ts else 0; syms, whys = {}, {}; c = {k: [] for k in ("a", "s", "q", "en", "ex", "t", "h", "p", "w")}
    for d in ts:
        c["a"].append(at(d["acct"])); c["s"].append(syms.setdefault(d["sym"], len(syms))); c["q"].append(d["q"]); c["en"].append(round(d["entry"] * 100)); c["ex"].append(round(d["exit"] * 100))
        c["t"].append((d["entry_t"] - t0) // 60); c["h"].append(-1 if d["open"] else max((d["exit_t"] - d["entry_t"]) // 60, 0)); c["p"].append(round(d["net"])); c["w"].append(whys.setdefault(d["why"], len(whys)))
    if any(d["side"] < 0 for d in ts): c["sd"] = [d["side"] for d in ts]
    x = [i for i, d in enumerate(ts) if d["parts"] > 1]
    if x: c["x"] = x
    return {"t0": t0, "sym": list(syms), "why": list(whys), **c}
