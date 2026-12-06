"""Builds the deploy stage of Version 2 batch 2 (list J) from the container's own desk files, and a full desk copy to test.

    python -I sj_stage.py <base dir: the container's settings/research/segments/cycle/catalog/test_yc6.py> <stage dir> <start ISO>

1. every base file is compared with origin/main's copy (they must be the same bytes: the commit then carries exactly what
   the container runs); 2. stage/desk = the base files patched by sj_desk_patch.py, plus test_yc6b.py; 3. stage/base/<f>.md5
   = the md5 of each base file (sj_deploy.sh refuses to copy over a container file that changed since); 4. stage/research
   = the list-J files the desk imports; 5. stage/full = every desk file of origin/main with the patched ones over them, for
   test_yc6b.py and test_yc6.py."""

from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PKG = HERE.parent
ROOT = PKG.parents[2]
DESK = ("settings.py", "research.py", "segments.py", "cycle.py", "catalog.py", "test_yc6.py")
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(PKG))


def origin(path: str) -> bytes:
    return subprocess.run(["git", "-C", str(ROOT), "show", f"origin/main:{path}"], capture_output=True, check=True).stdout


def main(base: str, stage: str, start_iso: str) -> None:
    b, s = Path(base), Path(stage)
    if s.exists():
        shutil.rmtree(s)
    for sub in ("desk", "base", "research", "full"):
        (s / sub).mkdir(parents=True)
    for f in DESK:
        got = (b / f).read_bytes()
        want = origin(f"premium-paper-service/{f}")
        if got != want:
            raise SystemExit(f"{f}: the container's copy differs from origin/main - find out who changed it before deploying")
        (s / "desk" / f).write_bytes(got)
        (s / "base" / f"{f}.md5").write_text(hashlib.md5(got).hexdigest(), encoding="ascii")
    import sj_desk_patch as P
    (s / "docker").mkdir()
    (s / "docker" / "Dockerfile.premium").write_bytes(origin("docker/Dockerfile.premium"))   # for the commit only
    P.main(str(s / "desk"), start_iso, str(s / "docker" / "Dockerfile.premium"))
    shutil.copy2(HERE / "test_yc6b.py", s / "desk" / "test_yc6b.py")
    import sj_strategies as SS
    files = ["sj_lib.py", "sj_strategies.py"] + [f"{w}.py" for w in SS.WORKERS if w != "sj_example" and (PKG / f"{w}.py").exists()]
    for f in files:
        # the working copies may carry CRLF (core.autocrlf=true; git stores LF): the container gets the LF bytes git stores
        data = (PKG / f).read_bytes().replace(b"\r\n", b"\n")
        if b"\r" in data:
            raise SystemExit(f"{f} has a bare CR")
        (s / "research" / f).write_bytes(data)
    names = subprocess.run(["git", "-C", str(ROOT), "ls-tree", "--name-only", "origin/main", "premium-paper-service/"],
                           capture_output=True, text=True, check=True).stdout.split()
    for n in names:
        if n.endswith(".py"):
            (s / "full" / Path(n).name).write_bytes(origin(n))
    for f in list(DESK) + ["test_yc6b.py"]:
        shutil.copy2(s / "desk" / f, s / "full" / f)
    shutil.copy2(HERE / "sj_box_test.py", s / "sj_box_test.py")              # run in the container: shadow, then live
    (s / "ids.txt").write_text("\n".join(SS.NEW) + "\n", encoding="ascii")   # the new account ids (must be free on the desk)
    print("stage", s, "research", files, "accounts", len(SS.NEW))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3])
