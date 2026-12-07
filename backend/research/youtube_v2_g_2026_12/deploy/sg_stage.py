"""Builds the deploy stage of Version 2 list G (+ the late list-J books) from the container's own desk files.

    python -I sg_stage.py <base dir: the container's settings/research/segments/cycle/catalog/test_yc6/test_yc6b.py>
                          <stage dir> <start ISO>

1. every base file must be byte-identical to origin/main's copy (the commit then carries exactly what the container runs);
2. stage/desk = the base files patched by sg_desk_patch.py; stage/base/<f>.md5 = the md5 of each base file (sg_deploy.sh
   refuses to copy over a container file that changed since); 3. stage/docker/Dockerfile.premium = origin's + list G's COPY
   line (for the commit); 4. stage/research_j = list J's runtime files, stage/research_g = list G's (LF bytes, what git
   stores); 5. stage/ids.txt = the new accounts (YC6G); stage/sg_box_test.py."""

from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PKG = HERE.parent
JPKG = PKG.parent / "youtube_v2_stocks_2026_12"
ROOT = PKG.parents[2]
DESK = ("settings.py", "research.py", "segments.py", "cycle.py", "catalog.py", "test_yc6.py", "test_yc6b.py")
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(PKG))


def origin(path: str) -> bytes:
    return subprocess.run(["git", "-C", str(ROOT), "show", f"origin/main:{path}"], capture_output=True, check=True).stdout


def lf(p: Path) -> bytes:
    data = p.read_bytes().replace(b"\r\n", b"\n")
    if b"\r" in data:
        raise SystemExit(f"{p.name} has a bare CR")
    return data


def main(base: str, stage: str, start_iso: str) -> None:
    b, s = Path(base), Path(stage)
    if s.exists():
        shutil.rmtree(s)
    for sub in ("desk", "base", "research_j", "research_g", "docker"):
        (s / sub).mkdir(parents=True)
    for f in DESK:
        got = (b / f).read_bytes()
        if got != origin(f"premium-paper-service/{f}"):
            raise SystemExit(f"{f}: the container's copy differs from origin/main - find out who changed it before deploying")
        (s / "desk" / f).write_bytes(got)
        (s / "base" / f"{f}.md5").write_text(hashlib.md5(got).hexdigest(), encoding="ascii")
    (s / "docker" / "Dockerfile.premium").write_bytes(origin("docker/Dockerfile.premium"))
    import sg_desk_patch as P
    late_j, g = P.main(str(s / "desk"), start_iso, str(s / "docker" / "Dockerfile.premium"))
    SJS = P.SJS
    for f in ["sj_lib.py", "sj_strategies.py"] + [f"{w}.py" for w in SJS.WORKERS if w != "sj_example" and (JPKG / f"{w}.py").exists()]:
        (s / "research_j" / f).write_bytes(lf(JPKG / f))
    for f in ["sg_strategies.py"] + [f"{w}.py" for w in P.SGS.WORKERS if (PKG / f"{w}.py").exists()]:
        (s / "research_g" / f).write_bytes(lf(PKG / f))
    shutil.copy2(HERE / "sg_box_test.py", s / "sg_box_test.py")
    base_cat = (b / "catalog.py").read_text(encoding="utf-8")
    keep = P.deployed_g(base_cat) if "YC6G_STRATEGIES" in base_cat else []      # a top-up: the books already deployed
    new = [x for x in late_j + g if x not in set(keep)]
    (s / "ids.txt").write_text("\n".join(new) + "\n", encoding="ascii")          # must be free on the desk
    (s / "keep3.txt").write_text("".join(x + "\n" for x in keep), encoding="ascii")  # their books must not change
    print(f"new accounts {len(new)}: {' '.join(new)} | already deployed (kept unchanged) {len(keep)}")
    print("stage", s, "| research_j", sorted(p.name for p in (s / "research_j").iterdir()),
          "| research_g", sorted(p.name for p in (s / "research_g").iterdir()), "| accounts", len(late_j) + len(g))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3])
