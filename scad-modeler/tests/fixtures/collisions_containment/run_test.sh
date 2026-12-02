#!/usr/bin/env bash
# FCL reports no surface intersection for strictly nested parts.
set -euo pipefail
python_cmd=$(bash "$SCAD_MODELER_SCRIPTS/resolve_python.sh" --print)
"$python_cmd" - "$SCAD_MODELER_SCRIPTS" <<'PY'
from pathlib import Path
import subprocess
import sys
import tempfile

import trimesh

scripts = Path(sys.argv[1])
sys.path.insert(0, str(scripts))
from motion_sweep import run_motion

solid = trimesh.creation.box(extents=[10, 10, 10])
notch = trimesh.creation.box(extents=[3, 3, 3])
notch.apply_translation([4, 4, 4])
housing = solid.difference(notch, engine="manifold")
cube = trimesh.creation.box(extents=[2, 2, 2])
shell = solid.difference(trimesh.creation.box(extents=[6, 6, 6]), engine="manifold")
cube.apply_translation([1, 0, 0])
motion = {"id": "inside", "drivers": [{"part": "inner", "axis": [0, 0, 1], "ratio": 1}],
          "range_deg": [0, 90], "step_deg": 30}
failures = []
with tempfile.TemporaryDirectory() as work:
    directory = Path(work)
    a, b = directory / "inner.stl", directory / "outer.stl"
    cube.export(a)
    for title, outer, static_exit, passes in (
        ("convex solid", solid, 3, False),
        ("concave housing", housing, 3, False),
        ("shell", shell, 0, True),
    ):
        outer.export(b)
        check = subprocess.run([sys.executable, str(scripts / "check_collisions.py"), str(a), str(b)],
                               text=True, capture_output=True)
        if check.returncode != static_exit or (title == "concave housing" and "overlap volume 8.00 mm^3" not in check.stdout):
            failures.append(f"{title} static, expected exit {static_exit}: {check.returncode}\n{check.stdout}{check.stderr}")
        meshes = {"inner.stl": cube, "outer.stl": outer}
        result = run_motion(motion, meshes, list(meshes), [], None, False)
        if result["pass"] != passes:
            failures.append(f"{title} motion, expected pass={passes}: {result['pass']}")
if failures:
    sys.exit("\n".join(failures))
print("PASS: contained solid clashes in static and swept checks, cavity stays clear")
PY
