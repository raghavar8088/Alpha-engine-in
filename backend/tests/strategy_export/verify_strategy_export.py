"""Strategy Data Export: pure checks (no database, no network).

  python tests/strategy_export/verify_strategy_export.py       (from backend/, with the app importable)

Synthetic trades of three kinds of board (a rank board, two markets of one paper account, a real-money desk with
fills) go through metrics -> sheets -> every writer; the files are opened again and read back. The job lifecycle runs
a real worker process against a source that cannot be reached and must end "failed" with its reason.
"""

from __future__ import annotations

import asyncio
import csv
import io
import json
import os
import re
import sys
import tempfile
import time
import zipfile

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

failures = 0


def check(name: str, ok: bool, detail: str = "") -> None:
    global failures
    print(("  PASS " if ok else "  FAIL ") + name + ("" if ok else f"  {detail}"))
    if not ok:
        failures += 1


from app.services.strategy_export import metrics as M  # noqa: E402
from app.services.strategy_export import sheets as S  # noqa: E402
from app.services.strategy_export import spec, writers  # noqa: E402
from app.services.strategy_export.sources import Dataset, blank, clean_raw, is_secret  # noqa: E402

T0 = 1796515200.0      # 2026-12-06 00:00 UTC


def tr(strategy, day, net, i, side=1, fees=None, gross=None, entry_t=None, hold=3600.0, **kw):
    et = entry_t if entry_t is not None else T0 - 86400 * (10 - int(day[-2:]) % 10) + i * 600
    return blank(strategy=strategy, trade_id=f"{strategy}-{i}", mode=kw.pop("mode", "paper"), day=day, net=net,
                 side=side, entry_t=et, exit_t=et + hold, entry=100.0, exit=101.0, qty=10.0, fees=fees, gross=gross,
                 deployed=1000.0, currency="INR", reason=kw.pop("reason", "target"), **kw)


print("\n1. spec: ranges, validation, names")
from datetime import datetime, timezone  # noqa: E402
now = datetime(2026, 12, 7, 10, 0, tzinfo=timezone.utc)
check("7d = today and the six days before", spec.range_days("7d", now=now) == ("2026-12-01", "2026-12-07"))
check("yesterday", spec.range_days("yesterday", now=now) == ("2026-12-06", "2026-12-06"))
check("3m", spec.range_days("3m", now=now) == ("2026-09-08", "2026-12-07"), str(spec.range_days("3m", now=now)))
check("1y", spec.range_days("1y", now=now) == ("2025-12-08", "2026-12-07"), str(spec.range_days("1y", now=now)))
check("all = no bounds", spec.range_days("all", now=now) == (None, None))
for bad, body in (("no source", {}), ("unknown report", {"source": {"kind": "premium"}, "report": "x", "select": {"ids": ["A"]}}),
                  ("premium without ids", {"source": {"kind": "premium"}}),
                  ("custom range backwards", {"source": {"kind": "premium"}, "select": {"ids": ["A"]},
                                              "range": {"preset": "custom", "from": "2026-12-05", "to": "2026-12-01"}}),
                  ("an unsafe id", {"source": {"kind": "premium"}, "select": {"ids": ["a$b"]}}),
                  ("ids mode with none", {"source": {"kind": "premium"}, "select": {"mode": "ids", "ids": []}})):
    try:
        spec.parse(body, now=now)
        check(f"refuses: {bad}", False, "accepted")
    except ValueError:
        check(f"refuses: {bad}", True)
req = spec.parse({"source": {"kind": "premium"}, "module": "Premium Strategies", "select": {"ids": ["A|NSE", "A|MCX", "B"]},
                  "labels": {"A|NSE": {"name": "Alpha\x00 NSE", "capital": "x"}}}, now=now)
check("defaults: full report, xlsx, all time", (req["report"], req["format"], req["range"]["preset"]) == ("full", "xlsx", "all"))
check("labels: control characters stripped, a bad capital dropped",
      req["labels"]["A|NSE"] == {"name": "Alpha  NSE", "capital": None, "market": None}, str(req["labels"]))
check("file name: module + report + date",
      spec.file_name(req, "xlsx", datetime(2026, 12, 7).date()) == "Premium_Strategies_Full_Report_2026-12-07.xlsx",
      spec.file_name(req, "xlsx", datetime(2026, 12, 7).date()))
one = dict(req, select={"mode": "ids", "ids": ["DT-02"]})
check("file name: one strategy", spec.file_name(one, "xlsx", datetime(2026, 12, 7).date()) == "DT-02_Complete_Performance_2026-12-07.xlsx")
check("the same request is the same job", spec.fingerprint(req) == spec.fingerprint(json.loads(json.dumps(req))))
odd = spec.parse({"source": {"kind": "premium"}, "select": {"ids": ["v2_orb+vwap (15m)", "TW-01", "A|NSE"]}}, now=now)
check("ids as the boards write them are accepted", odd["select"]["ids"] == ["v2_orb+vwap (15m)", "TW-01", "A|NSE"])
oddname = spec.file_name(dict(odd, select={"mode": "ids", "ids": ["v2_orb+vwap (15m)"]}), "xlsx", datetime(2026, 12, 7).date())
check("file name: an odd id is made safe", oddname == "v2_orb_vwap_15m_Complete_Performance_2026-12-07.xlsx", oddname)

print("\n2. records: credentials never exported")
raw = clean_raw({"sym": "X", "api_key": "k", "access_token": "t", "plan": {"risk_usd": 5, "secret": "s"}, "pin": 1234,
                 "author": "a", "spinner": 1})
check("secret fields dropped, nested too", "api_key" not in raw and "access_token" not in raw and "plan.secret" not in raw
      and "pin" not in raw and raw.get("plan.risk_usd") == 5, str(raw))
check("lookalike names kept (author, spinner)", raw.get("author") == "a" and raw.get("spinner") == 1)
check("is_secret", is_secret("refresh_token") and is_secret("PASSWORD") and not is_secret("pnl"))

print("\n3. metrics from known trades")
A = [tr("A", "2026-12-01", 100.0, 1), tr("A", "2026-12-01", -40.0, 2), tr("A", "2026-12-02", -30.0, 3, side=-1),
     tr("A", "2026-12-03", 50.0, 4), tr("A", "2026-12-04", 0.0, 5)]
m = M.strategy_metrics(A, [], 1000.0, 252, "2026-12-07")
check("net = sum of the records' net", m["net"] == 80.0)
check("trades / wins / losses / breakeven", (m["closed"], m["wins"], m["losses"], m["breakeven"]) == (5, 2, 2, 1))
check("win rate 40%", abs(m["win_rate"] - 40.0) < 1e-9)
check("profit factor 150 / 70", abs(m["profit_factor"] - 150 / 70) < 1e-9)
check("trading days 4; win days 2, loss days 1, flat 1",
      (m["trading_days"], m["win_days"], m["loss_days"], m["flat_days"]) == (4, 2, 1, 1))
check("winning days % kept apart from win rate", m["win_days_pct"] == 50.0 and m["win_rate"] == 40.0)
check("return % on the capital basis", abs(m["return_pct"] - 8.0) < 1e-9)
check("max drawdown 70 (1100 -> 1030)", abs(m["max_dd"] - 70.0) < 1e-9 and abs(m["max_dd_pct"] - 100 * 70 / 1100) < 1e-9,
      f"{m['max_dd']} {m['max_dd_pct']}")
check("long / short split", (m["long_trades"], m["short_trades"], m["short_pnl"]) == (4, 1, -30.0))
check("streaks", (m["max_win_streak"], m["max_loss_streak"]) == (1, 2))
check("no capital basis: returns N/A, never guessed",
      M.strategy_metrics(A, [], None, 252, "2026-12-07")["return_pct"] is None)
check("no losing trade: profit factor N/A with the reason",
      M.strategy_metrics(A[:1], [], 1000.0, 252, "2026-12-07")["pf_note"] == "no losing trade")
dd = M.drawdown([(1, 110.0), (2, 90.0), (3, 95.0), (4, 111.0)], 100.0)
check("drawdown recovery: trough to the old peak", dd["max"] == 20.0 and dd["recovery"] == 2, str(dd))

print("\n4. sheets: no double counting, shared capital once")
ds = Dataset("Premium Strategies - Test", "premium", "test", "paper", "INR")
B = [tr("B|NSE", "2026-12-01", 200.0, 1, fees=10.0, gross=210.0), tr("B|MCX", "2026-12-02", -50.0, 2, fees=5.0, gross=-45.0)]
C = [tr("C", f"2026-12-0{d}", (-1) ** d * 10.0 * d, d) for d in range(1, 10)]
evil = tr("C", "2026-12-09", 1.0, 99, reason="=HYPERLINK(\"http://x\",\"y\")")
C.append(evil)
ds.trades = A + B + C
ds.opens = [blank(strategy="C", trade_id="C-open", mode="paper", side=1, entry_t=T0, entry=10.0, last=11.0, qty=1.0,
                  unrealized=1.0, currency="INR", status="open")]
ds.strategies = {"A": {"name": "Alpha", "capital": 1000.0, "capital_group": "A"},
                 "B|NSE": {"name": "Beta NSE", "capital": 500.0, "capital_group": "B"},
                 "B|MCX": {"name": "Beta MCX", "capital": 500.0, "capital_group": "B"},
                 "C": {"name": "Gamma", "capital": None, "capital_group": "C"}}
req2 = dict(req, report="full", select={"mode": "all", "ids": list(ds.strategies)})
b, built = S.build(ds, req2, "2026-12-07")
names = [s.name for s in built]
check("full report: every sheet", all(n in names for n in (
    "Executive Summary", "Leaderboard", "Trade History", "Daily Performance", "Weekly Performance", "Monthly Performance",
    "Monthly Heatmap", "Equity Curve", "Open Positions", "Configuration", "Risk Analysis", "Time Analysis",
    "Execution Log", "Charges", "Comparison", "Data Definitions", "Portfolio Daily")), str(names))
port = sum(x["net"] for x in b.port_days.values())
check("portfolio net = every trade once", abs(port - sum(t["net"] for t in ds.trades)) < 1e-9, f"{port}")
check("shared capital counted once (A 1000 + B 500)", b.allocated == 1500.0 and b.cap_missing == 1, f"{b.allocated}")
lead = {r["Strategy ID"]: r for r in built[names.index("Leaderboard")].sections[0].rows}
check("leaderboard net per strategy", lead["B|NSE"]["Net P&L after charges"] == 200.0 and lead["A"]["Total trades"] == 5)
check("costs: gross and fees only as stored", lead["B|NSE"]["Total trading cost"] == 10.0 and lead["A"]["Total trading cost"] is None)
summ = {r["Item"]: r["Value"] for r in built[0].sections[0].rows}
check("summary: total return N/A while a strategy has no capital", str(summ["Total return %"]).startswith("N/A"))
check("summary: total trades", summ["Total closed trades"] == len(ds.trades))
for rep in ("leaderboard", "trades", "daily", "monthly", "open", "config", "execution", "selected"):
    _, bs = S.build(ds, dict(req2, report=rep), "2026-12-07")
    check(f"report {rep}: builds, ends with the definitions", bs[-1].name == "Data Definitions", str([s.name for s in bs]))
sel = S.Build(ds, dict(req2, select={"mode": "profitable", "ids": list(ds.strategies)}), "2026-12-07")
check("selection: profitable", set(sel.keys) == {k for k in ds.strategies if sel.m[k]["net"] > 0})

from app.services.strategy_export.sources import _apply_filters  # noqa: E402


def _fd():
    return [tr("A", "2026-12-01", 5.0, 1), tr("A", "2026-12-01", 5.0, 2, variant="mirror"),
            tr("A", "2026-12-01", 5.0, 3, variant="original"), tr("A", "2026-12-02", -5.0, 4, side=-1, market="MCX")]


fd = Dataset("m", "rank", "s", "paper", "INR")
fd.trades = _fd()
_apply_filters(fd, {"variant": "mirror"})
check("filter: mirror = the trades tagged as one", [t["trade_id"] for t in fd.trades] == ["A-2"], str([t["trade_id"] for t in fd.trades]))
fd.trades = _fd()
_apply_filters(fd, {"variant": "original"})
check("filter: original = untagged or tagged original", [t["trade_id"] for t in fd.trades] == ["A-1", "A-3", "A-4"],
      str([t["trade_id"] for t in fd.trades]))
_apply_filters(fd, {"side": "short", "market": "mcx"})
check("filter: side and market (any case)", [t["trade_id"] for t in fd.trades] == ["A-4"], str([t["trade_id"] for t in fd.trades]))

print("\n5. writers: xlsx / csv / json read back")
tmp = tempfile.mkdtemp(prefix="sx_test_")
noop = lambda *a: None  # noqa: E731
try:
    import xlsxwriter  # noqa: F401
    have_xlsx = True
except ImportError:
    have_xlsx = False
    print("  (xlsxwriter is not installed here: the workbook checks are skipped)")
if have_xlsx:
    p = os.path.join(tmp, "t.xlsx")
    n = writers.write_xlsx(S.build(ds, req2, "2026-12-07")[1], p, "INR", noop, lambda: None)
    z = zipfile.ZipFile(p)
    check("xlsx is a valid zip with a workbook", "xl/workbook.xml" in z.namelist() and z.testzip() is None)
    wbx = z.read("xl/workbook.xml").decode()
    check("xlsx: the sheets are in it", "Executive Summary" in wbx and "Trade History" in wbx and "Data Definitions" in wbx)
    sheets_xml = "".join(z.read(f).decode() for f in z.namelist() if f.startswith("xl/worksheets/sheet"))
    check("xlsx: no formula anywhere (text is never evaluated)", "<f>" not in sheets_xml and "<f " not in sheets_xml)
    check("xlsx: the formula-looking reason is plain text", "=HYPERLINK(" in sheets_xml.replace("&quot;", '"'))
    check("xlsx: charts", any(f.startswith("xl/charts/chart") for f in z.namelist()))
    order = re.findall(r'<sheet name="([^"]+)" sheetId="(\d+)"', wbx)
    drawn = {nm for nm, sid in order if "<drawing " in z.read(f"xl/worksheets/sheet{sid}.xml").decode()}
    for nm in ("Executive Summary", "Daily Performance", "Equity Curve", "Portfolio Daily"):
        check(f"xlsx: charts on {nm}", nm in drawn, str(sorted(drawn)))
    check("xlsx: frozen panes and a filter", "<pane " in sheets_xml and "<autoFilter " in sheets_xml)
    check("xlsx: rows written", n >= len(ds.trades))
    check("xlsx: money as numbers", re.search(r'<c r="[A-Z]+\d+" s="\d+"><v>200</v>', sheets_xml) is not None)
pz = os.path.join(tmp, "t.part.zip")
out, n = writers.write_csv(S.build(ds, req2, "2026-12-07")[1], pz, noop, lambda: None)
z = zipfile.ZipFile(out)
check("csv: a zip of tables", out.endswith(".zip") and len(z.namelist()) > 10, str(z.namelist()[:3]))
th = next(f for f in z.namelist() if f.startswith("Trade History"))
rows = list(csv.reader(io.TextIOWrapper(z.open(th), encoding="utf-8-sig")))
check("csv: every trade and open trade", len(rows) - 1 == len(ds.trades) + len(ds.opens), str(len(rows)))
check("csv: formula text neutralised", any(c.startswith("'=HYPERLINK") for r in rows for c in r))
lead_csv = next(f for f in z.namelist() if f.startswith("Leaderboard"))
lr = list(csv.DictReader(io.TextIOWrapper(z.open(lead_csv), encoding="utf-8-sig")))
check("csv: percents as percent numbers", any(abs(float(r["Total return %"]) - 8.0) < 1e-9 for r in lr if r["Strategy ID"] == "A"))
check("csv: N/A where a number cannot be given", any(r["Total return %"] == "N/A" for r in lr if r["Strategy ID"] == "C"))
_, bs = S.build(ds, dict(req2, report="open"), "2026-12-07")
out1, _ = writers.write_csv([bs[0]], os.path.join(tmp, "o.part.zip"), noop, lambda: None)
check("csv: one table comes as a plain .csv", out1.endswith(".csv"))
pj = os.path.join(tmp, "t.json")
writers.write_json(S.build(ds, req2, "2026-12-07")[1], pj, {"m": 1}, noop, lambda: None)
doc = json.load(open(pj, encoding="utf-8"))
th = next(s for s in doc["sheets"] if s["name"] == "Trade History")
check("json: valid, every trade", len(th["sections"][0]["rows"]) == len(ds.trades) + len(ds.opens))

print("\n6. jobs: a real worker process, a source it cannot reach")
os.environ["STRATEGY_EXPORT_DIR"] = os.path.join(tmp, "jobs")
os.environ["FACTORY_MONGO_URL"] = ""
import importlib  # noqa: E402
from app.services.strategy_export import jobs  # noqa: E402
importlib.reload(jobs)


async def lifecycle():
    j = await jobs.create(req)
    j2 = await jobs.create(req)
    same = j["id"] == j2["id"]
    for _ in range(120):
        await asyncio.sleep(0.5)
        m = jobs.read(j["id"])
        if m and m["status"] in ("done", "failed", "cancelled"):
            break
    return same, jobs.read(j["id"])

same, m = asyncio.run(lifecycle())
check("a double click is one job", same)
check("the job ends failed, with the reason", m["status"] == "failed" and "not configured" in (m.get("error") or ""),
      f"{m.get('status')} {m.get('error')}")
check("history lists it", any(x["id"] == m["id"] for x in jobs.all_jobs()))
m["finished_at"] = time.time() - (jobs.RETENTION_H + 1) * 3600
jobs.write(m)
jobs.cleanup()
check("retention removes an old job and its files", jobs.read(m["id"]) is None
      and not any(f.startswith(m["id"]) for f in os.listdir(jobs._dir())))


async def cancel_flow():
    os.environ["FACTORY_MONGO_URL"] = "mongodb://127.0.0.1:1/x"     # the worker waits on a server that never answers
    j = await jobs.create(req)
    for _ in range(60):
        await asyncio.sleep(0.25)
        if (jobs.read(j["id"]) or {}).get("pid"):
            break
    open(os.path.join(jobs._dir(), f"{j['id']}.part"), "w").close()  # as if half the file had been written
    await jobs.cancel(j["id"])
    for _ in range(60):
        await asyncio.sleep(0.25)
        mm = jobs.read(j["id"]) or {}
        if mm.get("status") in ("done", "failed", "cancelled") and j["id"] not in jobs._procs:
            break
    await asyncio.sleep(0.3)
    os.environ["FACTORY_MONGO_URL"] = ""
    return jobs.read(j["id"]), [f for f in os.listdir(jobs._dir())
                                if f.startswith(j["id"]) and (".part" in f or f.endswith(".cancel"))]


mc, left = asyncio.run(cancel_flow())
check("cancel stops a running export", bool(mc) and mc["status"] == "cancelled",
      f"{mc and mc.get('status')} {mc and mc.get('error')}")
check("a cancelled export leaves no cancel flag or half-written file", not left, str(left))

print("\n" + ("ALL PASS" if not failures else f"{failures} FAILED"))
sys.exit(1 if failures else 0)
