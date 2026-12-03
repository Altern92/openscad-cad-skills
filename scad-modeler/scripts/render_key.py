#!/usr/bin/env python3
"""P58 render cache key: sha256 over everything that decides an OpenSCAD render's output.

Key = OpenSCAD version string + the openscad arguments (backend, flags, every -D) + for the .scad file and
every file it include<>s / use<>s, recursively: the resolved path and its bytes. An include is resolved the
way OpenSCAD does it: next to the including file, then OPENSCADPATH and the default library dirs
(doctor.library_search_paths). No key (exit 1) when an include cannot be resolved or the file reads other
files (import(), surface()) or uses unseeded random numbers or system fonts. Those renders always run.

Usage (validate_scad.sh calls hit / store around each render; KF is <stl dir>/.cache/<stl name>):
  render_key.py key SCAD [ARGS...]            print the key, exit 1 if the render is not cacheable
  render_key.py hit KF STL SCAD [ARGS...]     exit 0 if KF holds this key and STL's sha256; else delete KF, exit 1
  render_key.py store KF STL SCAD [ARGS...]   write the key and STL's sha256 to KF (after a successful render)
OPENSCAD_VERSION (exported by validate_scad.sh) saves one `openscad --version` call per render.
"""
import hashlib
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from doctor import library_search_paths  # noqa: E402

READS_FILES = re.compile(rb"\b(?:import|surface)\s*\(")
UNCACHEABLE = re.compile(rb"\b(rands|text|textmetrics)\s*\(")
SOURCE_TOKEN = re.compile(
    rb'(?P<include>\b(?:include|use)\b(?:\s|/\*[\s\S]*?\*/|//[^\r\n]*\r?\n)*<(?P<path>[^>]*)>)'
    rb'|(?P<comment>//[^\r\n]*|/\*[\s\S]*?\*/)'
    rb'|"(?:\\[\s\S]|[^"\\])*"'
)
DELIMITER = re.compile(rb"[][(){},]")
NAMED_ARGUMENT = re.compile(rb"^([a-zA-Z_$][\w$]*)\s*=(?!=)")


def scan_source(raw):
    """Mask comments, string literals and include paths before searching for calls."""
    includes = []

    def mask(match):
        if match.group("include"):
            includes.append(match.group("path"))
            return b" "
        if match.group("comment"):
            return b" "  # do not fuse neighboring tokens
        return b'""'  # preserve an argument slot without scanning its string contents

    return SOURCE_TOKEN.sub(mask, raw), includes


def seeded_rands(data, start):
    """Check for a fourth positional argument or an explicit seed parameter."""
    expected = [b")"]
    args = []
    for token in DELIMITER.finditer(data, start):
        char = token.group()
        if char in (b"(", b"[", b"{"):
            expected.append({b"(": b")", b"[": b"]", b"{": b"}"}[char])
        elif char == b"," and len(expected) == 1:
            args.append(data[start:token.start()].strip())
            start = token.end()
        elif char in (b")", b"]", b"}"):
            if char != expected.pop():
                return False
            if not expected:
                args.append(data[start:token.start()].strip())
                break
    if expected or not all(args):
        return False
    names = [m[1] for arg in args if (m := NAMED_ARGUMENT.match(arg))]
    return b"seed" in names or (not names and len(args) == 4)


def resolve(name, here, libs):
    for d in [here] + libs:
        p = os.path.join(d, name)
        if os.path.isfile(p):
            return os.path.realpath(p)
    return None


def key(scad, args):
    version = os.environ.get("OPENSCAD_VERSION")
    if not version:
        r = subprocess.run([os.environ.get("OPENSCAD", "openscad"), "--version"], capture_output=True, text=True)
        version = (r.stdout + r.stderr).strip()
    if not version:
        return None
    h = hashlib.sha256()
    h.update(version.encode() + b"\0" + "\0".join(args).encode() + b"\0")
    libs = library_search_paths()
    todo, seen = [os.path.realpath(scad)], set()
    while todo:
        f = todo.pop()
        if f in seen:
            continue
        seen.add(f)
        raw = open(f, "rb").read()
        data, includes = scan_source(raw)
        # shortcut: a file that reads meshes/images is never cached; key their bytes if that ever costs time
        if READS_FILES.search(data):
            return None
        for dynamic in UNCACHEABLE.finditer(data):
            if dynamic[1] == b"rands" and seeded_rands(data, dynamic.end()):
                continue
            name = dynamic.group(1).decode("ascii")
            print(f"Render cache bypass: {name}() in {os.path.basename(f)} uses randomness or external fonts",
                  file=sys.stderr)
            return None
        h.update(f.encode() + b"\0" + hashlib.sha256(raw).digest())
        for name in includes:
            p = resolve(name.decode("utf-8", "replace").strip(), os.path.dirname(f), libs)
            if p is None:
                return None  # an include we cannot see could change the output: render, never reuse
            todo.append(p)
    return h.hexdigest()


def file_sha(p):
    with open(p, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def main(argv):
    mode = argv[0]
    if mode == "key":
        k = key(argv[1], argv[2:])
        if k is None:
            return 1
        print(k)
        return 0
    kf, stl, scad, args = argv[1], argv[2], argv[3], argv[4:]
    k = key(scad, args)
    if mode == "hit":
        try:
            ok = k is not None and os.path.getsize(stl) > 0 and open(kf).read().split() == [k, file_sha(stl)]
        except OSError:
            ok = False
        if not ok and os.path.exists(kf):
            os.remove(kf)
        return 0 if ok else 1
    if mode == "store":
        if k is None:
            return 1
        os.makedirs(os.path.dirname(kf) or ".", exist_ok=True)
        with open(kf, "w") as fh:
            fh.write(f"{k} {file_sha(stl)}\n")
        return 0
    print(__doc__, file=sys.stderr)
    return 4


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
