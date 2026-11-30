#!/usr/bin/env python3
"""Build a parts/<name>.py build123d part into STL + STEP, or read a STEP back (P50, 2026-11-30).

Runs ONLY under the optional STEP venv (setup_env.sh --step; SCAD_STEP_VENV overrides the path), in its own
process: validate_scad.sh and check_step.py call it, nothing in the mesh venv imports build123d.

Part contract: the script is plain build123d Python that leaves the finished solid in a top-level variable
`result` (a Part/Solid/Compound, or the BuildPart context itself). Declarations are the same lines as in a
.scad part, written as Python comments: `# EXPECTED_BBOX: [60, 40, 5]`, `# EXPECTED_THROUGH_HOLES: 4`, ...
The script runs with its own directory as the working directory; it must not export files itself.

Usage:
  step_part.py build PART.py OUT.stl OUT.step   export `result` (STL linear deflection TOL mm)
  step_part.py inspect FILE.step                print {"solids", "faces", "volume", "area"} as JSON
Exit: 0 ok, 3 the part or the STEP is bad (message on stderr).
"""
import json
import os
import runpy
import sys

TOL = 0.01          # STL linear deflection, mm: check_step.py bounds |V_brep - V_stl| by area * TOL
ANGULAR_TOL = 0.1   # radians


def fail(msg):
    print(f"ERROR: {msg}", file=sys.stderr)
    sys.exit(3)


def build(script, stl, step):
    import build123d as bd
    script, stl, step = (os.path.abspath(p) for p in (script, stl, step))
    os.chdir(os.path.dirname(script))
    g = runpy.run_path(script, run_name="__step_part__")
    if "result" not in g:
        fail(f"{script} sets no top-level `result` -- end the script with result = <your Part> (see SKILL.md, .py parts)")
    shape = getattr(g["result"], "part", g["result"])  # a BuildPart context carries its Part in .part
    if not isinstance(shape, bd.Shape):
        fail(f"{script}: `result` is a {type(shape).__name__}, not a build123d shape")
    if not shape.solids():
        fail(f"{script}: `result` has no solid (a sketch, face or imported mesh?) -- build it with extrude/revolve/loft")
    if not bd.export_stl(shape, stl, tolerance=TOL, angular_tolerance=ANGULAR_TOL):
        fail(f"STL export failed: {stl}")
    if not bd.export_step(shape, step):
        fail(f"STEP export failed: {step}")
    print(f"built {os.path.basename(script)}: {len(shape.solids())} solid(s), B-rep volume {shape.volume:.3f} mm^3")


def inspect(step):
    import build123d as bd
    try:
        s = bd.import_step(step)
    except Exception as e:  # OCP raises plain ValueError/RuntimeError on an unreadable file
        fail(f"cannot read {step}: {e}")
    print(json.dumps({"solids": len(s.solids()), "faces": len(s.faces()), "volume": s.volume, "area": s.area}))


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["build"] and len(a) == 4:
        build(*a[1:])
    elif a[:1] == ["inspect"] and len(a) == 2:
        inspect(a[1])
    else:
        print(__doc__, file=sys.stderr)
        sys.exit(4)
