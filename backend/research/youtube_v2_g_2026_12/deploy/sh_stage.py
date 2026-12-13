"""Builds the deploy stage of wave H (list-J / list-G strategies coded after list G's start) from the container's own desk
files: every base file must equal origin/main's; stage/desk = the base patched by sh_desk_patch.py; stage/base/<f>.md5;
stage/docker/Dockerfile.premium = origin's (unchanged: both packages are already copied); stage/research_j and
stage/research_g = both packages' runtime files (LF); stage/ids.txt = the new YC6H accounts; stage/sh_box_test.py.

    python -I sh_stage.py <base dir> <stage dir> <start ISO: the deploy time>
"""

from __future__ import annotations

import hashlib
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sg_stage as S  # noqa: E402  (origin(), lf(), DESK, the package paths)


def main(base: str, stage: str, start_iso: str) -> None:
    b, s = Path(base), Path(stage)
    if s.exists():
        shutil.rmtree(s)
    for sub in ("desk", "base", "research_j", "research_g", "docker"):
        (s / sub).mkdir(parents=True)
    for f in S.DESK:
        got = (b / f).read_bytes()
        if got != S.origin(f"premium-paper-service/{f}"):
            raise SystemExit(f"{f}: the container's copy differs from origin/main - find out who changed it before deploying")
        (s / "desk" / f).write_bytes(got)
        (s / "base" / f"{f}.md5").write_text(hashlib.md5(got).hexdigest(), encoding="ascii")
    (s / "docker" / "Dockerfile.premium").write_bytes(S.origin("docker/Dockerfile.premium"))
    import sh_desk_patch as P
    ids = P.main(str(s / "desk"), start_iso)
    for f in ["sj_lib.py", "sj_strategies.py"] + [f"{w}.py" for w in P.SJS.WORKERS if w != "sj_example" and (S.JPKG / f"{w}.py").exists()]:
        (s / "research_j" / f).write_bytes(S.lf(S.JPKG / f))
    for f in ["sg_strategies.py"] + [f"{w}.py" for w in P.SGS.WORKERS if (S.PKG / f"{w}.py").exists()]:
        (s / "research_g" / f).write_bytes(S.lf(S.PKG / f))
    shutil.copy2(HERE / "sh_box_test.py", s / "sh_box_test.py")
    (s / "ids.txt").write_text("\n".join(ids) + "\n", encoding="ascii")
    print("stage", s, "| wave H accounts", len(ids), ":", " ".join(ids))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3])
