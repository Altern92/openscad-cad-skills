#!/usr/bin/env bash
# A full section shows visible retained geometry, with the cut face hiding the body behind it.
set -euo pipefail
python_cmd=$(bash "$SCAD_MODELER_SCRIPTS/resolve_python.sh" --print)
"$python_cmd" - "$SCAD_MODELER_SCRIPTS" <<'PY'
import sys
import tempfile

import trimesh

sys.path.insert(0, sys.argv[1])
from check_drawing import Sheet, make

bounds = [
    [[0, 0, 0], [20, 30, 10]],       # body cut at y=10
    [[25, 20, 2], [30, 25, 8]],      # visible behind the cut, beyond the right edge
    [[-10, 0, 2], [-5, 5, 8]],       # visible before the cut, removed in this section
    [[5, 35, 2], [15, 40, 8]],       # behind the cut but hidden by the cut face
]
mesh = trimesh.util.concatenate([trimesh.creation.box(bounds=b) for b in bounds])
sheets = []
# Inspect the same primitives written by both serializers, without needing ezdxf in this fixture.
Sheet.dxf = lambda self, path: sheets.append(self.items)
with tempfile.TemporaryDirectory() as output:
    make("block", mesh, [], {"section": {"name": "A", "axis": "Y", "at": 10}}, {},
         True, output, {})
items, = sheets
cut = [obj for kind, obj, layer in items if kind == "poly" and layer == "SECTION_A"]
edges = [obj for kind, obj, layer in items if kind == "poly" and layer == "EDGES_SECTION_A"]
if len(cut) != 1 or not edges:
    sys.exit("section must include one cut outline and visible edges behind it")
datum = min(x for x, _ in cut[0])
points = [(round(x - datum, 2), round(y, 2)) for line in edges for x, y in line]
want = {(25, 2), (25, 8), (30, 2), (30, 8)}
if not want.issubset(set(points)) or any(not 25 <= x <= 30 or not 2 <= y <= 8 for x, y in points):
    sys.exit(f"section drew incorrect retained edges relative to the cut face: {points}")
print("PASS: section shows visible retained edges and omits the foreground and occluded bodies")
PY
