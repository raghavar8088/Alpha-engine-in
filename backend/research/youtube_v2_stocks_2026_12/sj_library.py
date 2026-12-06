"""Every strategy already on the Premium paper desk's YouTube registry (the 11- and 20-channel studies, the channel
shortlist, The Trade Room, gold 21-40, Index option buying V2, Gold V2 and Version 2 batch 1), one line each, so a list-J
method can be checked for duplicates by searching its words: id | study | channel | name | markets.

    python -I sj_library.py      -> registry/desk_library.txt
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
R = HERE.parent
sys.stdout.reconfigure(encoding="utf-8")
for _p in (HERE, R / "youtube_v2_2026_11", R / "youtube_gold_v2_2026_11", R / "youtube_index_v2_2026_12",
           R / "youtube_gold_2026_11", R / "youtube_traderoom_2026_11", R / "youtube_shortlist_2026_11",
           R / "youtube_intraday4_2026_11", R / "youtube_channels20_2026_11", R / "youtube_channels11_2026_11",
           R / "youtube_top20_2026_11", R / "booming_bulls_2026_11", R / "crypto_playlist_2026_11"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import ze_common  # noqa: E402,F401

import yc_strategies as YS  # noqa: E402

STUDIES = [("yc_strategies", "channels11"), ("zc_strategies", "channels20"), ("ze_strategies", "shortlist"),
           ("zt_strategies", "traderoom"), ("zg_strategies", "gold21-40"), ("iv_strategies", "index_v2"),
           ("gv_strategies", "gold_v2"), ("v2_strategies", "version2_batch1")]


def main() -> None:
    seen: dict = {}
    for mod, tag in STUDIES:
        before = set(YS.STRATEGIES)
        try:
            __import__(mod)
        except Exception as exc:  # noqa: BLE001
            print("could not import", mod, repr(exc)[:200])
            continue
        for sid in set(YS.STRATEGIES) - before if mod != "yc_strategies" else set(YS.STRATEGIES):
            seen.setdefault(sid, tag)
    lines = []
    for sid, st in sorted(YS.STRATEGIES.items()):
        chan = getattr(st, "channel_name", None) or getattr(st, "chan", "") or ""
        try:
            chan = chan if isinstance(chan, str) else str(chan)
        except Exception:  # noqa: BLE001
            chan = ""
        lines.append(f"{sid} | {seen.get(sid, '?')} | {chan} | {st.name} | {','.join(st.markets)}")
    # the top-20 and Booming Bulls books (catalog names) are older than the registry: listed from the desk catalog
    import subprocess
    try:
        cat = subprocess.run(["git", "-C", str(R.parents[1]), "show", "origin/main:premium-paper-service/catalog.py"],
                             capture_output=True, text=True, encoding="utf-8", check=True).stdout
        import re
        for m in re.finditer(r'_a\("((?:YT|BB|VWAP)-[\w-]+)", (?:YT|BB|VW), "([^"]+)", ([^,]+),', cat):
            lines.append(f"{m.group(1)} | top20/booming_bulls | {m.group(3).strip()} | {m.group(2)} | (catalog)")
    except Exception as exc:  # noqa: BLE001
        print("catalog not read:", repr(exc)[:120])
    (HERE / "registry").mkdir(exist_ok=True)
    (HERE / "registry" / "desk_library.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(len(lines), "strategies listed")


if __name__ == "__main__":
    main()
