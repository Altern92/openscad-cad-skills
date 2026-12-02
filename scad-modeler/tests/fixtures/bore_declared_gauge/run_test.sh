#!/usr/bin/env bash
set -euo pipefail
python_cmd=$(bash "$SCAD_MODELER_SCRIPTS/resolve_python.sh" --print)
"$python_cmd" - "$SCAD_MODELER_SCRIPTS/check_bore_reachability.py" <<'PY'
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile

import trimesh

def cylinder(radius, height, centre):
    mesh = trimesh.creation.cylinder(radius=radius, height=height, sections=96)
    mesh.apply_translation(centre)
    return mesh

block = trimesh.creation.box(extents=[20, 20, 8])
through = trimesh.boolean.difference([block, cylinder(5.1, 10, [0, 0, 0])], engine="manifold")
tab = trimesh.creation.box(extents=[1, 0.12, 0.25])
tab.apply_translation([4.95, 0, 0])
tab.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 16, [0, 0, 1]))
pinched = trimesh.boolean.union([through, tab], engine="manifold")
blind = trimesh.boolean.difference([block, cylinder(5.1, 7, [0, 0, -2.5])], engine="manifold")
eccentric = trimesh.boolean.difference([block, cylinder(5.1, 10, [0.5, 0, 0])], engine="manifold")
with tempfile.TemporaryDirectory() as work:
    root = Path(work)
    decl = root / "bores.json"
    decl.write_text(json.dumps([{"name":"axial-gauge","part":"part",
                                "start":[0,0,-5],"end":[0,0,5],"diameter":10.0}]))
    for name, mesh, code, message in (("through", through, 0, "OK:"),
                                     ("off-axis obstruction", pinched, 3, "3D gauge"),
                                     ("blind", blind, 3, "BLOCKED"),
                                     ("eccentric", eccentric, 3, "BLOCKED")):
        path = root / "part.stl"
        mesh.export(path)
        res = subprocess.run([sys.executable,sys.argv[1],"--bores",str(decl),str(path)],
                             capture_output=True,text=True)
        if res.returncode != code or message not in res.stdout:
            sys.exit(f"{name}: expected exit {code} and {message}; got {res.returncode}\n{res.stdout}{res.stderr}")
print("PASS: bore_declared_gauge")
PY
