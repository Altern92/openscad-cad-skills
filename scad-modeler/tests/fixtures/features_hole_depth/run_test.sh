#!/usr/bin/env bash
# Explicit depth distinguishes a measured bore from a single good section.
set -euo pipefail
python_cmd=$(bash "$SCAD_MODELER_SCRIPTS/resolve_python.sh" --print)
"$python_cmd" - "$SCAD_MODELER_SCRIPTS/check_features.py" <<'PY'
from pathlib import Path
import subprocess
import sys
import tempfile

import trimesh

def bore(diameter, start, end, x=0):
    mesh = trimesh.creation.cylinder(radius=diameter / 2, height=end - start, sections=96)
    mesh.apply_translation([x, 0, (start + end) / 2])
    return mesh

body = trimesh.creation.box(extents=[20, 20, 8])
def cut(*holes):
    return body.difference(trimesh.boolean.union(holes, engine="manifold"), engine="manifold")

through = cut(bore(10, -5, 5))
blind = cut(bore(10, -5, 1))
web = trimesh.creation.box(extents=[12, 12, 0.02])
web.apply_translation([0, 0, 0.05])
plugged = trimesh.boolean.union([through, web], engine="manifold")
eccentric = cut(bore(10, -5, 1.1), bore(10, 0.9, 5, x=0.4))
oversize = cut(bore(10, -5, 1.1), bore(11, 0.9, 5))
with tempfile.TemporaryDirectory() as work:
    root = Path(work)
    source = root / "part.scad"
    stl = root / "part.stl"
    for title, mesh, code, message in (
        ("through", through, 0, "depth 7"),
        ("thin web", plugged, 3, "depth gauge"),
        ("blind", blind, 3, "depth gauge"),
        ("eccentric", eccentric, 3, "depth gauge"),
        ("oversize", oversize, 3, "depth section"),
    ):
        source.write_text('// EXPECTED_HOLE: [0, 0, 0, "Z", 10, 7]\n')
        mesh.export(stl)
        result = subprocess.run([sys.executable, sys.argv[1], "--stl", str(stl), "--scad", str(source)],
                                capture_output=True, text=True)
        if result.returncode != code or message not in result.stdout:
            sys.exit(f"{title}: expected exit {code} and {message}; got {result.returncode}\n"
                     + result.stdout + result.stderr)
    # The five-value declaration remains a measurement of one section.
    source.write_text('// EXPECTED_HOLE: [0, 0, 0, "Z", 10]\n')
    blind.export(stl)
    result = subprocess.run([sys.executable, sys.argv[1], "--stl", str(stl), "--scad", str(source)])
    if result.returncode:
        sys.exit("legacy single-section declaration no longer works")
print("PASS: feature depth measures the whole gauge and includes sampled maximum diameter")
PY
