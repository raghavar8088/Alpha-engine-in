"""Adds the Version 2 (100-channel Indian list) views to the frontend files in a folder (a copy of origin's frontend/):
the Premium Strategies page's Indian Market chip, the shared board's study name, a Version 2 tab in Index Intraday and
in Options Selling, and Version 2 sub-pages for Intraday Stocks and the Gold Desk (linked from their tab strips).
Anchored edits; refuses to run twice. The component (premium-strategies/IndiaV2.tsx) and its data (indiaV2Data.ts) are
copied in by the caller.

    python -I v2_front_patch.py <frontend dir>
"""

from __future__ import annotations

import sys
from pathlib import Path


def _read(path: Path) -> tuple[str, bool]:
    s = path.read_bytes().decode("utf-8")
    return s.replace("\r\n", "\n"), "\r\n" in s            # a Windows checkout has CRLF; the anchors are LF


def _write(path: Path, s: str, crlf: bool) -> None:
    path.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf-8"))


def edit(path: Path, pairs, marker: str) -> None:
    s, crlf = _read(path)
    if marker in s:
        raise SystemExit(f"{path}: already patched")
    for old, new in pairs:
        n = s.count(old)
        if n != 1:
            raise SystemExit(f"{path.name}: anchor found {n} times: {old[:90]!r}")
        s = s.replace(old, new)
    _write(path, s, crlf)
    print("patched", path.relative_to(path.parents[2]))


def edit_all(path: Path, old: str, new: str, times: int) -> None:
    s, crlf = _read(path)
    if s.count(old) != times:
        raise SystemExit(f"{path.name}: {old[:60]!r} found {s.count(old)} times, expected {times}")
    _write(path, s.replace(old, new), crlf)


SUB = '''"use client";

// {label} / Version 2: the owner's 100-channel Indian YouTube list (batch 1, channels 1-25) - this module's strategies
// on the live ranked board (each on its own Rs 10 lakh paper account) with their rules, sources, checks and switches
// folded below. Paper only: premium-strategies/IndiaV2.tsx; the desk runs them as source youtube_v2.
import Link from "next/link";
import PageHeader from "../../../components/PageHeader";
import {{ IndiaV2Tab }} from "../../premium-strategies/IndiaV2";

export default function {fn}() {{
  return (
    <div className="page">
      <Link href="{back}" style={{{{ fontSize: 13 }}}}>← {label}</Link>
      <PageHeader
        crumb="{label} / Version 2"
        title="Version 2 · the 100-channel Indian list"
        subtitle="Strategies read from the owner's 100 YouTube channels with the Video Lab, each paper trading its own ₹10 lakh on live data (not backtested). Kept apart from every older collection of this module."
      />
      <IndiaV2Tab modules={{{mods}}} />
    </div>
  );
}}
'''


def main(front: str) -> None:
    F = Path(front)
    app = F / "app"
    # 1. the shared board names the study
    seg = app / "premium-strategies" / "Segments.tsx"
    edit(seg, [('"youtube_index_v2", ', '"youtube_index_v2", "youtube_v2", '),
               ('const studyLabel = (s: string) => (', 'const studyLabel = (s: string) => (s === "youtube_v2" ? "Version 2 · 100-channel Indian list" : ')],
         '"youtube_v2", ')
    # 2. Premium Strategies > Indian Market: a chip beside the index option-buying Version 2
    pg = app / "premium-strategies" / "page.tsx"
    s = pg.read_text(encoding="utf-8")
    chip_end = [ln for ln in s.splitlines() if "Version 2 · 100-channel index option-buying list" in ln][0]
    render = [ln for ln in s.splitlines() if 'indianView === "iv2" && <IndexV2' in ln][0]
    edit(pg, [('import IndexV2 from "./IndexV2";\n', 'import IndexV2 from "./IndexV2";\nimport IndiaV2 from "./IndiaV2";\n'),
              ('useState<"iv2" | "accounts">', 'useState<"iv2" | "india2" | "accounts">'),
              (chip_end + "\n          </button>\n", chip_end + "\n          </button>\n"
               '          <button role="tab" aria-selected={indianView === "india2"} className={`ps-chip${indianView === "india2" ? " on" : ""}`} onClick={() => setIndianView("india2")}>\n'
               "            Version 2 · 100-channel Indian list (new)\n          </button>\n"),
              (render + "\n", render + "\n" + '      {tab === "indian" && indianView === "india2" && <IndiaV2 summary={summary} error={error} />}\n')],
         "IndiaV2")
    # 3. Index Intraday: a Version 2 tab (its index books and the NIFTY options bought)
    ii = app / "index-intraday" / "page.tsx"
    s = ii.read_text(encoding="utf-8")
    first_import = [ln for ln in s.splitlines() if ln.startswith("import RiskPanel")][0]
    edit(ii, [(first_import + "\n", first_import + '\nimport { IndiaV2Tab } from "../premium-strategies/IndiaV2";\n'),
              ('type Tab = "overview" | "strategies" | "factory" | "terminal" | "lab" | "journal" | "risk";',
               'type Tab = "overview" | "strategies" | "factory" | "terminal" | "lab" | "journal" | "risk" | "v2";'),
              ('  ["risk", "Risk Management"],\n', '  ["risk", "Risk Management"],\n  ["v2", "Version 2 · 100-channel list"],\n'),
              ('        {tab === "risk" && <RiskPanel />}\n',
               '        {tab === "risk" && <RiskPanel />}\n        {tab === "v2" && <IndiaV2Tab modules={["index-intraday", "options"]} />}\n')],
         "IndiaV2Tab")
    # 4. Options Selling: a Version 2 tab (the NIFTY options sold)
    ps = app / "prelive-selling" / "page.tsx"
    edit_all(ps, '"desk" | "pt01" | "top2L" | "top10L" | "factory" | "sf10" | "desk10"',
             '"desk" | "pt01" | "top2L" | "top10L" | "factory" | "sf10" | "desk10" | "v2"', 3)
    edit(ps, [('import SellingEachAccounts from "./SellingEachAccounts";\n',
               'import SellingEachAccounts from "./SellingEachAccounts";\nimport { IndiaV2Tab } from "../premium-strategies/IndiaV2";\n'),
              ('saved === "sf10" || saved === "desk10") setTab(saved);', 'saved === "sf10" || saved === "desk10" || saved === "v2") setTab(saved);'),
              ('          ["desk10", "Top 10 of the desk · ₹10 lakh each"],\n',
               '          ["desk10", "Top 10 of the desk · ₹10 lakh each"],\n          ["v2", "Version 2 · 100-channel list"],\n'),
              ('      {tab === "factory" ? (\n', '      {tab === "v2" ? (\n        <IndiaV2Tab modules={["prelive-selling"]} />\n      ) : tab === "factory" ? (\n')],
         "IndiaV2Tab")
    # 5. Intraday Stocks and the Gold Desk: a link in their tab strips to a Version 2 sub-page
    ist = app / "intraday-stocks" / "page.tsx"
    edit(ist, [('        <Link href="/intraday-stocks/ai-approved" className="tab">\n          AI Approved\n        </Link>\n',
                '        <Link href="/intraday-stocks/ai-approved" className="tab">\n          AI Approved\n        </Link>\n'
                '        <Link href="/intraday-stocks/version2" className="tab">\n          Version 2 · 100-channel list\n        </Link>\n')],
         "/intraday-stocks/version2")
    gd = app / "gold-desk" / "page.tsx"
    edit(gd, [('        <a href="/gold-desk/ai-approved" className="ptab" style={{ textDecoration: "none" }}>\n',
               '        <a href="/gold-desk/version2" className="ptab" style={{ textDecoration: "none" }}>\n'
               '          <span>Version 2 · Indian list</span>\n          <span className="tv">its gold strategies · ₹10 lakh each</span>\n        </a>\n'
               '        <a href="/gold-desk/ai-approved" className="ptab" style={{ textDecoration: "none" }}>\n')],
         "/gold-desk/version2")
    for d, fn, label, back, mods in (("intraday-stocks", "IntradayStocksVersion2Page", "Intraday Stocks", "/intraday-stocks", '["intraday-stocks"]'),
                                     ("gold-desk", "GoldDeskVersion2Page", "Gold Desk", "/gold-desk", '["gold-desk"]')):
        out = app / d / "version2" / "page.tsx"
        out.parent.mkdir(exist_ok=True)
        out.write_bytes(SUB.format(label=label, fn=fn, back=back, mods=mods).encode("utf-8"))
        print("wrote", out.relative_to(F))


if __name__ == "__main__":
    main(sys.argv[1])
