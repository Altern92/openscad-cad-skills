#!/usr/bin/env python3
"""The STEP of a build123d part is a real solid and the same shape as its STL (P50, 2026-11-30).

Re-imports <part>.step in the optional STEP venv (step_part.py inspect, its own process) and requires
  >= 1 solid and >= 1 face (the spike's STL -> STEP route wrote a 0-face STEP with no error), and
  |V_brep - V_stl| <= area_brep * TOL + 1e-6 * V_brep, TOL = the STL's linear deflection (step_part.TOL):
  each facet lies within TOL of the true surface, so the meshed volume cannot differ by more than area * TOL.
The STL volume is measured here (trimesh, mesh venv), so a stale or swapped STL is caught too.

Usage: python3 check_step.py --step build/x.step --stl build/x.stl
Exit: 0 pass, 2 no STEP venv (SKIP: nothing checked), 3 fail, 4 usage.
"""
import argparse
import json
import os
import subprocess
import sys

import trimesh

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from step_part import TOL  # noqa: E402  (step_part imports build123d only inside its functions)

EXIT_OK, EXIT_NONE, EXIT_FAIL, EXIT_USAGE = 0, 2, 3, 4


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--step", required=True)
    ap.add_argument("--stl", required=True)
    a = ap.parse_args()
    for p in (a.step, a.stl):
        if not os.path.isfile(p):
            print(f"ERROR: no file {p}", file=sys.stderr)
            return EXIT_USAGE
    venv = os.environ.get("SCAD_STEP_VENV") or os.path.expanduser("~/.local/share/scad-modeler/venv-step")
    py = os.path.join(venv, "bin", "python")
    if not os.access(py, os.X_OK):
        print(f"SKIP step: no STEP venv at {venv} -- run setup_env.sh --step; nothing was checked")
        return EXIT_NONE
    r = subprocess.run([py, os.path.join(os.path.dirname(os.path.abspath(__file__)), "step_part.py"), "inspect", a.step],
                       capture_output=True, text=True)
    name = os.path.basename(a.step)
    if r.returncode:
        print(f"FAIL step {name}: the STEP does not re-import -- {r.stderr.strip()[-400:]} -- Hint: rebuild the part; "
              "a STEP written by hand or by another tool is not checked here")
        return EXIT_FAIL
    d = json.loads(r.stdout.strip().splitlines()[-1])
    if d["solids"] < 1 or d["faces"] < 1:
        print(f"FAIL step {name}: re-imported STEP has {d['solids']} solid(s) and {d['faces']} face(s) -- Hint: the "
              "exported shape is not a solid (a mesh imported with import_stl, a sketch or a lone face exports an "
              "empty STEP without any error); build the part from solids (extrude/revolve/loft) and set result to it")
        return EXIT_FAIL
    vs = float(trimesh.load(a.stl, force="mesh").volume)
    vb, area = float(d["volume"]), float(d["area"])
    bound = area * TOL + 1e-6 * abs(vb)
    head = (f"step {name}: {d['solids']} solid(s), {d['faces']} faces, B-rep volume {vb:.3f} mm^3, STL volume "
            f"{vs:.3f} mm^3 (|diff| {abs(vb - vs):.3f}, bound {bound:.3f} = area {area:.1f} x {TOL:g} mm)")
    if abs(vb - vs) > bound:
        print(f"FAIL {head} -- Hint: the STEP and the STL are not the same shape (a stale file, or two different "
              "objects exported); rebuild both from the part script")
        return EXIT_FAIL
    print(f"OK   {head}")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
