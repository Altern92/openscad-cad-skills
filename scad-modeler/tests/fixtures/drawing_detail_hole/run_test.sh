#!/usr/bin/env bash
set -euo pipefail
python_cmd=$(bash "$SCAD_MODELER_SCRIPTS/resolve_python.sh" --print)
"$python_cmd" - "$SCAD_MODELER_SCRIPTS/check_drawing.py" <<'PY'
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import ezdxf

with tempfile.TemporaryDirectory() as work:
    root = Path(work)
    (root / "parts").mkdir()
    (root / "build").mkdir()
    source = root / "parts" / "plate.scad"
    source.write_text('// EXPECTED_HOLE: [10, 10, 2, "Z", 5]\n'
                      '$fn=96;\nX=10;\n'
                      'difference() { cube([24,24,4]); translate([X,10,-1]) cylinder(d=5,h=6); }\n')
    (root / "drawing.json").write_text('{"parts":{"plate":{"details":[{"letter":"C","view":"top",'
                                       '"center":[10,10],"radius":4,"scale":3}]}}}')
    stl = root / "build" / "plate.stl"

    def render(*flags):
        subprocess.run([os.environ.get("OPENSCAD", "openscad"), "--backend=Manifold",
                        *flags, "-o", str(stl), str(source)], capture_output=True, check=True)

    def check(*flags):
        return subprocess.run([sys.executable, sys.argv[1], "--part", "plate", *flags],
                              cwd=root, capture_output=True, text=True)

    render()
    result = check()
    if result.returncode:
        sys.exit(result.stdout + result.stderr)
    dxf = ezdxf.readfile(root / "build/drawings/plate.dxf").modelspace()
    labels = [e.dxf.text for e in dxf.query('TEXT[layer=="DIM_C_H1_D"]')]
    svg = (root / "build/drawings/plate.svg").read_text(encoding="utf-8")
    if len(labels) != 1 or not labels[0].startswith(chr(216)) or 'data-dim="C_H1_D"' not in svg:
        sys.exit("detail C is missing the hole diameter in DXF or SVG")

    render("-D", "X=10.4")
    result = check("--check-only")
    if result.returncode != 3 or "H1_X" not in result.stdout:
        sys.exit("moved hole centre was not rejected:\n" + result.stdout + result.stderr)
    print("PASS: verified detail hole diameter and rejected the moved hole centre")
PY
