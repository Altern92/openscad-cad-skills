#!/usr/bin/env bash
# A bolt with enough protrusion still needs a free nut envelope and material under the nut face.
set -euo pipefail
python_cmd=$(bash "$SCAD_MODELER_SCRIPTS/resolve_python.sh" --print)
"$python_cmd" - "$SCAD_MODELER_SCRIPTS/check_fasteners.py" <<'PY'
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import trimesh

plate = trimesh.creation.box(extents=[40, 40, 20])
hole = trimesh.creation.cylinder(radius=5.5, height=22, sections=96)
plate = plate.difference(hole, engine="manifold")
with tempfile.TemporaryDirectory() as work:
    root = Path(work)
    stack, nut, spec = root / "stack.stl", root / "hex_nut.stl", root / "f.json"
    plate.export(stack)
    part = trimesh.creation.annulus(r_min=5.01, r_max=8, segment=[[0, 0, -18], [0, 0, -10]])
    part.export(nut)
    bolt = {"name": "M10 seat", "start": [0, 0, 10], "axis": [0, 0, -1],
            "d": 10, "length": 40, "head_d": 16, "head_h": 6.4, "nut_h": 8}
    failures = []
    for title, data, stls, expected, message in (
        ("seated", {"nut_at": 20}, [stack], 0, "OK   M10 seat"),
        ("embedded", {"nut_at": 18}, [stack], 3, "nut blocked"),
        ("floating", {"nut_at": 22}, [stack], 3, "nut seats on nothing"),
        ("explicit nut model", {"nut_at": 20, "nut_part": "hex_nut"}, [stack, nut], 0, "OK   M10 seat"),
        ("missing nut reference", {"nut_at": 20, "nut_part": "absent"}, [stack], 3, "matches no positioned STL"),
    ):
        spec.write_text(json.dumps([{**bolt, **data}]))
        check = subprocess.run([sys.executable, sys.argv[1], "--fasteners", str(spec), *map(str, stls)],
                               capture_output=True, text=True)
        if check.returncode != expected or message not in check.stdout:
            failures.append(f"{title} expected {expected} and {message}, got {check.returncode}\n{check.stdout}{check.stderr}")
if failures:
    sys.exit("\n".join(failures))
print("PASS: nut envelope and seating are checked independently of bolt protrusion")
PY
