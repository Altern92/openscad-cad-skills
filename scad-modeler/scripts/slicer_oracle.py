#!/usr/bin/env python3
"""Second opinion on printability from a real slicer (P48, 2026-11-29). Optional: never a validate gate.

Slices each STL with Bambu Studio's CLI (support on, as oriented) and compares the support the slicer
generates with check_printability.py's overhang verdict:
  AGREE            both say support / both say none
  MISSED (exit 3)  the slicer prints support where check_printability passed: a possible false PASS
  STRICTER (NOTE)  check_printability FAILs an overhang the slicer prints without support (seen 2026-11-29:
                   a horizontal Ø4 hole; the slicer's support_threshold_angle is 30 deg from horizontal,
                   ours 45 deg from vertical). Kept as information, the threshold is not changed from here.
Profiles: the app's BBL system profiles, flattened along "inherits" (machine, process, filament names below).
The slicer binary comes from $SLICER_BIN, else /Applications/BambuStudio.app/Contents/MacOS/BambuStudio.
Not checked: PrusaSlicer / OrcaSlicer (same CLI family, other flags); the slicer's own warnings.

Usage: python3 slicer_oracle.py part.stl [...] [--machine NAME] [--process NAME] [--filament NAME]
Exit: 0 agree or stricter only, 2 no slicer found, 3 a MISSED part, 4 usage / slicer error.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
APP = "/Applications/BambuStudio.app/Contents"
SUPPORT_S = 1.0   # seconds of support printing below which the slicer counts as "no support" (float noise)


def flatten(root, kind, name, **over):
    path = os.path.join(root, kind, name + ".json")
    if not os.path.isfile(path):
        usage(f"no {kind} profile {name!r} in {root}")
    d = json.load(open(path))
    base = flatten(root, kind, d["inherits"]) if d.get("inherits") else {}
    base.update({k: v for k, v in d.items() if k != "inherits"})
    base.update(over)
    return base


def usage(msg):
    print(f"ERROR: {msg}", file=sys.stderr)
    sys.exit(4)


def slice_support(binary, settings, stl, work):
    out = os.path.join(work, os.path.basename(stl) + ".out")
    os.makedirs(out, exist_ok=True)
    r = subprocess.run([binary, "--load-settings", f"{settings['m']};{settings['p']}", "--load-filaments", settings["f"],
                        "--slice", "0", "--outputdir", out, stl], capture_output=True, text=True, timeout=600)
    res = os.path.join(out, "result.json")
    if r.returncode != 0 or not os.path.isfile(res):
        usage(f"slicer failed on {stl} (exit {r.returncode}): {(r.stderr or r.stdout)[-300:]}")
    t = json.load(open(res))["sliced_plates"][0]["feature_type_times"]
    return float(t.get("Support", 0.0)) + float(t.get("Support interface", 0.0))


def checker_overhang(stl):
    r = subprocess.run([sys.executable, os.path.join(HERE, "check_printability.py"), "--stl", stl],
                       capture_output=True, text=True)
    return "UNSUPPORTED OVERHANG" in r.stdout + r.stderr


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("stls", nargs="+")
    ap.add_argument("--machine", default="Bambu Lab X1 Carbon 0.4 nozzle")
    ap.add_argument("--process", default="0.20mm Standard @BBL X1C")
    ap.add_argument("--filament", default="Bambu PLA Basic @BBL X1C")
    a = ap.parse_args()
    binary = os.environ.get("SLICER_BIN") or os.path.join(APP, "MacOS", "BambuStudio")
    if not os.access(binary, os.X_OK):
        print(f"SKIP slicer_oracle: no slicer at {binary} (set SLICER_BIN)")
        return 2
    root = os.environ.get("SLICER_PROFILES") or os.path.join(APP, "Resources", "profiles", "BBL")
    work = tempfile.mkdtemp(prefix="slicer_oracle_")
    settings = {}
    for key, kind, name, over in (("m", "machine", a.machine, {}), ("p", "process", a.process, {"enable_support": "1"}),
                                  ("f", "filament", a.filament, {})):
        settings[key] = os.path.join(work, key + ".json")
        json.dump(flatten(root, kind, name, **over), open(settings[key], "w"))
    missed = 0
    for stl in a.stls:
        sup = slice_support(binary, settings, os.path.abspath(stl), work)
        ours = checker_overhang(stl)
        theirs = sup >= SUPPORT_S
        verdict = "AGREE" if ours == theirs else ("MISSED" if theirs else "STRICTER")
        missed += verdict == "MISSED"
        print(f"{verdict:8} {os.path.basename(stl)}: slicer support {sup:.1f} s, check_printability "
              f"{'FAILs an overhang' if ours else 'no overhang FAIL'}"
              + (" -- Hint: look at the region the slicer supports; check_printability may have a false PASS there"
                 if verdict == "MISSED" else ""))
    print(f"SLICER_ORACLE: {len(a.stls)} part(s), {missed} missed")
    return 3 if missed else 0


if __name__ == "__main__":
    sys.exit(main())
