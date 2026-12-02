#!/usr/bin/env bash
set -euo pipefail
export PYTHONPATH="$SCAD_MODELER_SCRIPTS"
python_cmd=$(bash "$SCAD_MODELER_SCRIPTS/resolve_python.sh" --print)
"$python_cmd" - <<'PY'
import sys
import trimesh
from motion_sweep import run_motion

disc = trimesh.creation.cylinder(radius=10, height=2, sections=64)
nub = trimesh.creation.box(extents=[1, 1, 0.10])
nub.apply_translation([6, 0, 1.03])
rotor = trimesh.boolean.union([disc, nub], engine="manifold")
stop = trimesh.creation.box(extents=[1, 1, 1])
stop.apply_translation([-6, 0, 1.54])
meshes = {"rotor.stl": rotor, "stop.stl": stop}
driver = {"part": "rotor", "type": "revolute", "axis": [0, 0, 1], "ratio": 1}
motion = {"id": "near_stop", "range_deg": [0, 360], "step_deg": 5, "min_clearance_mm": 0.03}

def sweep(d, bodies=meshes, **overrides):
    return run_motion({**motion, "drivers": [d], **overrides}, bodies, list(bodies), [], None, False)

full = sweep(driver)
with_teeth = sweep({**driver, "teeth": 4})
control = sweep({**driver, "teeth": 4}, {**meshes, "rotor.stl": disc})
zero_clearance_control = sweep({**driver, "teeth": 4}, {**meshes, "rotor.stl": disc}, min_clearance_mm=0)
print(f"full={full['pass']} {full['swept_deg']}, with teeth={with_teeth['pass']} {with_teeth['swept_deg']}, "
      f"clean rotor={control['pass']} {control['swept_deg']}")
if full["pass"] or 180 not in full["clash_t_deg"]:
    sys.exit("full sweep did not measure the fixture collision")
if with_teeth["pass"] or with_teeth["swept_deg"] != [0, 360]:
    sys.exit("period shortcut hid a collision")
if not control["pass"]:
    sys.exit("clean rotor failed the minimum clearance check")
if not zero_clearance_control["pass"] or zero_clearance_control["swept_deg"] != [0, 90]:
    sys.exit("the unconstrained clean rotor lost its existing period shortcut")
PY
