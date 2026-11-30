#!/usr/bin/env python3
"""P58 verdict cache: run a per-part checker, or replay its saved output and exit code when nothing it reads changed.

Usage: verdict_cache.py CHECKER.py --stl STL --scad SCAD [ARGS...]   (validate_scad.sh wraps the per-part checks)

Key = sha256 of: the STL's bytes; the .scad and its include/use closure (render_key.key: every declaration
and every included file a checker may parse, e.g. $fn from params.scad); every scripts/*.py (the checker
and the helpers it imports); the checker's name and arguments; the interpreter and mesh library versions.
Saved in <stl dir>/.cache/verdicts/<stl name>.<checker>. A replay prints `VERDICT CACHED: ...` first.
Not cached (always run): SCAD_NO_CACHE=1, no render key (unresolvable include, import()/surface()), a run
that wrote to stderr or exited other than 0/3 (PASS/FAIL; 1 = crash, 2/4/5 = no verdict). A stale verdict must never be replayed.
"""
import glob
import hashlib
import importlib.metadata
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from render_key import file_sha, key as closure_key  # noqa: E402

LIBS = ("trimesh", "numpy", "scipy", "networkx", "shapely", "manifold3d", "rtree")


def arg(args, name):
    return args[args.index(name) + 1] if name in args[:-1] else None


def verdict_key(checker, args):
    stl, scad = arg(args, "--stl"), arg(args, "--scad")
    if not stl or not scad or not os.path.isfile(stl) or not os.path.isfile(scad):
        return None
    closure = closure_key(scad, [])
    if closure is None:
        return None
    h = hashlib.sha256()
    h.update(b"stl\0" + file_sha(stl).encode())
    h.update(b"scad\0" + closure.encode())
    for p in sorted(glob.glob(os.path.join(os.path.dirname(os.path.abspath(checker)), "*.py"))):
        h.update(b"code\0" + os.path.basename(p).encode() + file_sha(p).encode())
    h.update(b"args\0" + os.path.basename(checker).encode() + b"\0" + "\0".join(args).encode())
    env = [sys.executable, sys.version, os.environ.get("SCAD_PYTHON", "")]
    for lib in LIBS:
        try:
            env.append(f"{lib}={importlib.metadata.version(lib)}")
        except importlib.metadata.PackageNotFoundError:
            env.append(f"{lib}=-")
    h.update(b"env\0" + "\0".join(env).encode())
    return h.hexdigest()


def main(argv):
    checker, args = argv[0], argv[1:]
    cmd = [sys.executable, checker] + args
    k = None if os.environ.get("SCAD_NO_CACHE", "0") == "1" else verdict_key(checker, args)
    if k is None:
        return subprocess.call(cmd)
    stl = arg(args, "--stl")
    cf = os.path.join(os.path.dirname(stl) or ".", ".cache", "verdicts", f"{os.path.basename(stl)}.{os.path.basename(checker)}")
    try:
        with open(cf, encoding="utf-8") as fh:
            saved_key, rc, out = fh.readline().strip(), fh.readline().strip(), fh.read()
        if saved_key == k and rc in ("0", "3"):
            print(f"VERDICT CACHED: {os.path.basename(checker)} on {stl} (STL, .scad closure, checker code and args unchanged)")
            sys.stdout.write(out)
            return int(rc)
    except (OSError, UnicodeDecodeError):
        pass
    r = subprocess.run(cmd, capture_output=True, text=True)
    sys.stdout.write(r.stdout)
    sys.stdout.flush()
    sys.stderr.write(r.stderr)
    if r.returncode in (0, 3) and not r.stderr:  # PASS or FAIL; never 1 (a crash)
        os.makedirs(os.path.dirname(cf), exist_ok=True)
        tmp = f"{cf}.{os.getpid()}"
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write(f"{k}\n{r.returncode}\n{r.stdout}")
        os.replace(tmp, cf)
    return r.returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
