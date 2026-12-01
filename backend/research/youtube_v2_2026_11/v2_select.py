"""Candidate videos for Version 2, from the Trading Video Lab's catalogue of each listed channel (titles, durations,
views and the Lab's title classifier; nothing is watched here).
    python -I v2_select.py S1        -> registry/candidates_S1.json, registry/CANDIDATES_S1.md   (one section at a time)

The rules are the channel-shortlist study's (ze_select.py), unchanged: a public video or live stream (no Shorts) of
5-120 minutes whose title the Lab's classifier marks P1, or P2 with a setup word; not a re-upload, not a market call,
and not covered by an earlier study (registry/covered_v2.json). Ranked by ze_select.score, fixed before any video is
read. `F` marks a video the abandoned list F (16 Nov) had picked from the same channel by its title."""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ZE = HERE.parent / "youtube_shortlist_2026_11"
LAB = HERE.parents[2] / "youtube-video-explainer-reviewed"
sys.path.insert(0, str(ZE))
import ze_select as ZS  # noqa: E402


def main(section: str) -> None:
    reg = json.loads((HERE / "registry" / "channels_v2.json").read_text(encoding="utf-8"))
    covered = set(json.loads((HERE / "registry" / "covered_v2.json").read_text(encoding="utf-8"))["videos"])
    f_picks = set()
    fp = ZE / "catalogue" / "selection" / "picks_f.tsv"
    if fp.exists():
        f_picks = {ln.split("\t")[0] for ln in fp.read_text(encoding="utf-8").splitlines()[1:] if ln.strip()}
    out, md = {}, [f"# Version 2 candidates, section {section} (ranked by title score; nothing watched yet)", "",
                   "Columns: score | video id | minutes | views | published | title. cov = this channel's videos an",
                   "earlier study already covered (never re-read). F = list F's pick.", ""]
    for r in sorted(reg.values(), key=lambda x: x["pos"]):
        if r["section"] != section:
            continue
        f = LAB / "data" / "channels" / f"{r.get('pick')}.json"
        if not r.get("pick") or not f.exists():
            out[r["key"]] = {"key": r["key"], "pos": r["pos"], "listed": False}
            md += [f"## {r['pos']} {r['key']} - {r['name']}: NO CATALOGUE", ""]
            continue
        cat = json.loads(f.read_text(encoding="utf-8"))
        vids = [e for e in cat["entries"] if e["kind"] in ("video", "stream")]
        cov = [e["id"] for e in vids if e["id"] in covered]
        cand = []
        for e in vids:
            if e.get("dup_of") or e.get("calls") or e["id"] in covered:
                continue
            if not (300 <= (e.get("duration") or 0) <= 7200):
                continue
            if e.get("priority") == "P1" or (e.get("priority") == "P2" and ZS.SETUP.search(e["title"])):
                cand.append({**{k: e.get(k) for k in ("id", "title", "duration", "views", "published", "priority",
                                                       "families", "market")},
                             "score": ZS.score(e), "f": e["id"] in f_picks})
        cand.sort(key=lambda c: -c["score"])
        out[r["key"]] = {"key": r["key"], "pos": r["pos"], "name": r["name"], "title": cat["channel"]["title"],
                         "focus": r["focus"], "listed": True, "videos": len(vids), "covered": cov, "candidates": cand[:40]}
        md += [f"## {r['pos']} {r['key']} - {r['name']} ({cat['channel']['title']}) - {r['focus']}",
               f"videos {len(vids)}, candidates {len(cand)}, cov {len(cov)}"]
        for c in cand[:14]:
            md.append(f"- {c['score']:5.2f} | {c['id']} | {round((c['duration'] or 0) / 60)}m | {c['views'] or 0} | "
                      f"{c['published'] or '-'} | {'F ' if c['f'] else ''}{c['title'][:120]}")
        md.append("")
    (HERE / "registry" / f"candidates_{section}.json").write_text(json.dumps(out, indent=1, ensure_ascii=False),
                                                                   encoding="utf-8")
    (HERE / "registry" / f"CANDIDATES_{section}.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(section, "channels", len(out), "listed", sum(1 for v in out.values() if v.get("listed")),
          "candidates", sum(len(v.get("candidates", [])) for v in out.values()))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "S1")
