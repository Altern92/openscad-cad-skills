#!/usr/bin/env bash
# The cavities are connected to the outside, but only the 4 mm outlet provides useful clearance.
set -euo pipefail
python_cmd=$(bash "$SCAD_MODELER_SCRIPTS/resolve_python.sh" --print)
"$python_cmd" - "$SCAD_MODELER_SCRIPTS/check_printability.py" <<'PY'
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np
import trimesh

body = trimesh.creation.box(extents=[20, 20, 20])
void = trimesh.convex.convex_hull(np.array([[5, 0, 0], [-5, 0, 0], [0, 5, 0], [0, -5, 0], [0, 0, 5], [0, 0, -5]]))

def drained(diameter):
    outlet = trimesh.creation.cylinder(radius=diameter / 2, height=12, sections=64)
    outlet.apply_translation([0, 0, 6])
    return body.difference(trimesh.boolean.union([void, outlet], engine="manifold"), engine="manifold")

with tempfile.TemporaryDirectory() as work:
    root = Path(work)
    narrow, wide = root / "narrow.stl", root / "wide.stl"
    drained(2).export(narrow)
    drained(4).export(wide)
    failures = []
    for model, process, expected, trapped in (
        (narrow, "fdm", 0, True), (narrow, "sla", 3, True), (narrow, "sls", 3, True),
        (wide, "sla", 0, False),
    ):
        result = subprocess.run([sys.executable, sys.argv[1], "--stl", str(model), "--process", process],
                                text=True, capture_output=True)
        if result.returncode != expected or ("TRAPPED VOLUME" in result.stdout) != trapped:
            failures.append(f"{model.stem}/{process}: expected {expected}, trap={trapped}, got {result.returncode}\n"
                            + result.stdout + result.stderr)
if failures:
    sys.exit("\n".join(failures))
print("PASS: 2 mm outlet is restrictive across processes, 4 mm outlet drains")
PY
