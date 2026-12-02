#!/usr/bin/env bash
# A web halfway between sampling planes must not pass a declared bearing-seat depth.
set -euo pipefail
python_cmd=$(bash "$SCAD_MODELER_SCRIPTS/resolve_python.sh" --print)
"$python_cmd" - "$SCAD_MODELER_SCRIPTS/check_fits.py" <<'PY'
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import trimesh

body = trimesh.creation.box(extents=[20, 20, 10])
bore = trimesh.creation.cylinder(radius=5.1, height=12, sections=96)
through = trimesh.boolean.difference([body, bore], engine="manifold")
peg = trimesh.creation.cylinder(radius=5, height=7, sections=96)
web = trimesh.creation.box(extents=[0.6, 0.4, 0.02])
web.apply_translation([5.0, 0, 0.05])
pinched = trimesh.boolean.union([through, web], engine="manifold")
with tempfile.TemporaryDirectory() as work:
    root = Path(work)
    positioned = root / "build" / "positioned"
    positioned.mkdir(parents=True)
    (root / "joints.json").write_text(json.dumps({"contacts": [{
        "pair": ["bearing", "housing"],
        "fit": {"peg": "bearing", "hole": "housing", "clearance_mm": 0.20,
                "axis": [0, 0, 1], "at": [0, 0, 0], "seat_depth_mm": 7},
    }]}))
    peg.export(positioned / "bearing.stl")
    for title, mesh, code, message in (("through seat", through, 0, "seat"),
                                       ("webbed seat", pinched, 3, "seat gauge")):
        mesh.export(positioned / "housing.stl")
        res = subprocess.run([sys.executable, sys.argv[1], "--project-dir", str(root)],
                             capture_output=True, text=True)
        if res.returncode != code or message not in res.stdout:
            sys.exit(f"{title}: expected exit {code} and {message}; got {res.returncode}\n{res.stdout}{res.stderr}")
print("PASS: bearing seat gauge rejects thin material between sampling planes")
PY
