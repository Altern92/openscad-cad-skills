#!/usr/bin/env bash
# P38 rest (2026-11-30): trapped volumes. A 20 mm cube with a sealed octahedral void (45+ deg walls, so FDM needs no
# support inside): FDM prints `WARN: TRAPPED VOLUME` and exits 0; --process sla FAILs (uncured resin trapped, Hubs SLA
# guide: >= 1 drain hole of >= 3.5 mm per hollow section); the same void opened by a 4 mm hole PASSes under sla.
set -uo pipefail
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
python3 - "$t" <<'PY'
import sys, numpy as np, trimesh
d = sys.argv[1]
cube = trimesh.creation.box(bounds=[[-10, -10, -10], [10, 10, 10]])
octa = trimesh.convex.convex_hull(np.array([[5, 0, 0], [-5, 0, 0], [0, 5, 0], [0, -5, 0], [0, 0, 5], [0, 0, -5]]))
cube.difference(octa, engine="manifold").export(f"{d}/sealed.stl")
hole = trimesh.creation.cylinder(radius=2, height=12, sections=48); hole.apply_translation([0, 0, 6])
cube.difference(trimesh.boolean.union([octa, hole], engine="manifold"), engine="manifold").export(f"{d}/drained.stl")
PY
P="$SCAD_MODELER_SCRIPTS/check_printability.py"; fail=0
o=$(python3 "$P" --stl "$t/sealed.stl" 2>&1); r=$?
[ "$r" -eq 0 ] && grep -q "WARN: TRAPPED VOLUME" <<< "$o" || { echo "sealed fdm: must WARN and exit 0 (rc $r): $o"; fail=1; }
grep -Eq "TRAPPED VOLUME: 1 closed cavity, (16[0-9]|17[0-9])\.[0-9] mm\^3" <<< "$o" || { echo "sealed: octahedron 166.7 mm^3 expected: $o"; fail=1; }
o=$(python3 "$P" --stl "$t/sealed.stl" --process sla 2>&1); r=$?
[ "$r" -eq 3 ] && grep -q "  - TRAPPED VOLUME" <<< "$o" && grep -q "3.5 mm" <<< "$o" || { echo "sealed sla: must FAIL TRAPPED VOLUME (rc $r): $o"; fail=1; }
o=$(python3 "$P" --stl "$t/drained.stl" --process sla 2>&1); r=$?
[ "$r" -eq 0 ] && ! grep -q "TRAPPED" <<< "$o" || { echo "drained sla: must PASS (rc $r): $o"; fail=1; }
exit $fail
