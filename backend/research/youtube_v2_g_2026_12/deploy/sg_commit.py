"""List G (Version 2 batch 3, + list J's late books) commit, built in a private index: never touches the working tree or the real index.

    python -I deploy/sg_commit.py <stage dir> <message file>        -> prints PUSH <sha> and MERGE <sha>

PUSH: origin/main + both research packages (no logs, no caches), the patched desk files from <stage>/desk, the patched
Dockerfile.premium from <stage>/docker, the three page files. Every blob is the file's bytes with CRLF turned into LF (what
git stores here; core.autocrlf=true). MERGE: local main + the same paths (each path is the same blob on main and on
origin before the change, checked here), parents main and PUSH. Nothing is pushed or moved: the caller pushes PUSH,
then moves main with update-ref (old value checked)."""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(r"D:\INDIAN MARKET")
PKGS = ["backend/research/youtube_v2_stocks_2026_12", "backend/research/youtube_v2_g_2026_12"]
SKIP_DIRS = {"logs", "__pycache__"}
DESK = ["settings.py", "research.py", "segments.py", "cycle.py", "catalog.py", "test_yc6.py", "test_yc6b.py"]


def git(*a, env=None, inp=None) -> str:
    r = subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True, env=env, input=inp)
    if r.returncode:
        raise SystemExit(f"git {' '.join(a)}: {r.stderr.decode(errors='replace')}")
    return r.stdout.decode().strip()


def blob(data: bytes) -> str:
    data = data.replace(b"\r\n", b"\n")
    if b"\r" in data:
        raise SystemExit("a bare CR")
    return git("hash-object", "-w", "--stdin", "--no-filters", inp=data)


def files(stage: Path) -> dict[str, bytes]:
    out: dict[str, bytes] = {}
    for pkg in PKGS:
        base = ROOT / pkg
        for p in sorted(base.rglob("*")):
            rel = p.relative_to(base)
            if p.is_dir() or rel.parts[0] in SKIP_DIRS or "__pycache__" in rel.parts or p.suffix in (".pyc",):
                continue
            out[f"{pkg}/{rel.as_posix()}"] = p.read_bytes()
    for f in DESK:
        out[f"premium-paper-service/{f}"] = (stage / "desk" / f).read_bytes()
    out["docker/Dockerfile.premium"] = (stage / "docker" / "Dockerfile.premium").read_bytes()
    for f in ("IndiaV2.tsx", "indiaV2bData.ts", "indiaV2gData.ts"):
        out[f"frontend/app/premium-strategies/{f}"] = (ROOT / "frontend/app/premium-strategies" / f).read_bytes()
    return out


def tree_with(base: str, paths: dict[str, str]) -> str:
    idx = Path(tempfile.mkdtemp(prefix="v2g_idx_")) / "index"
    env = {**os.environ, "GIT_INDEX_FILE": str(idx)}
    git("read-tree", base, env=env)
    info = "".join(f"100644 {sha}\t{p}\n" for p, sha in paths.items())
    git("update-index", "--add", "--index-info", env=env, inp=info.encode())
    return git("write-tree", env=env)


def blob_at(ref: str, path: str) -> str:
    """The blob id of path at ref, or "" when the path is not there."""
    return subprocess.run(["git", "-C", str(ROOT), "rev-parse", "-q", "--verify", f"{ref}:{path}"],
                          capture_output=True, text=True).stdout.strip()


def main(stage: str, msg_file: str) -> None:
    st = Path(stage)
    shas = {p: blob(b) for p, b in files(st).items()}
    origin, main_ = git("rev-parse", "origin/main"), git("rev-parse", "main")
    changed = {p: s for p, s in shas.items() if blob_at(origin, p) != s}
    msg = Path(msg_file).read_text(encoding="utf-8")
    t1 = tree_with(origin, changed)
    push = git("commit-tree", t1, "-p", origin, "-F", "-", inp=msg.encode())
    # local main: a file-level three-way merge of PUSH into main from their merge base, so origin commits main does not
    # have yet (other sessions' pushes) come in with their files too - a merge that only overlaid this change's files
    # would record those commits as merged while dropping their changes. Any file changed on both sides differently stops.
    base = git("merge-base", main_, push)
    names = git("diff", "--name-only", "--no-renames", base, push).splitlines()
    take, conflicts = {}, []
    for p in names:
        b, m, n = blob_at(base, p), blob_at(main_, p), blob_at(push, p)
        if m == n:
            continue                                   # main already has it
        if m == b:
            take[p] = n                                # only the push side changed it ("" = deleted there)
        else:
            conflicts.append(p)
    if conflicts:
        raise SystemExit("changed on both main and the push side - merge these by hand: " + ", ".join(conflicts[:20]))
    idx = Path(tempfile.mkdtemp(prefix="v2g_idx_")) / "index"
    env = {**os.environ, "GIT_INDEX_FILE": str(idx)}
    git("read-tree", main_, env=env)
    def mode(p: str) -> str:
        out = git("ls-tree", push, "--", p)              # "<mode> blob <sha>\t<path>"
        return out.split()[0] if out else "100644"
    info = "".join((f"{mode(p)} {s}\t{p}\n" if s else f"0 {'0' * 40}\t{p}\n") for p, s in take.items())
    if info:
        git("update-index", "--add", "--remove", "--index-info", env=env, inp=info.encode())
    t2 = git("write-tree", env=env)
    merge = git("commit-tree", t2, "-p", main_, "-p", push, "-m", f"Merge {push[:8]} (pushed) into local main")
    print("merge base", base[:8], "| files the merge brings into main:", len(take),
          "(of which this change:", len([p for p in take if p in changed]), ")")
    print("files", len(shas), "changed", len(changed))
    print("ORIGIN", origin)
    print("MAIN", main_)
    print("PUSH", push)
    print("MERGE", merge)
    print(git("diff", "--stat", origin, push).splitlines()[-1])


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
