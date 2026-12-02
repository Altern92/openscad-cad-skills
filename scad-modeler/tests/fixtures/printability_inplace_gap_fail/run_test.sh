#!/usr/bin/env bash
# P38 rest (2026-11-30): clearance between parts printed together (one STL, several bodies). Two 10 mm cubes 0.3 mm
# apart FAIL "IN-PLACE GAP" under the default 0.5 mm (Hubs SLA guide "0.5mm clearance between moving parts"; JLC3DP
# 0.5 mm FDM); 0.6 mm apart PASS; --inplace-gap 0.2 (the user's printer) lets 0.3 mm PASS.
set -uo pipefail
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
python3 - "$t" <<'PY'
import sys, trimesh
for g in (0.3, 0.6):
    a = trimesh.creation.box(bounds=[[0, 0, 0], [10, 10, 10]])
    b = trimesh.creation.box(bounds=[[10 + g, 0, 0], [20 + g, 10, 10]])
    trimesh.util.concatenate([a, b]).export(f"{sys.argv[1]}/gap{g}.stl")
PY
P="$SCAD_MODELER_SCRIPTS/check_printability.py"; fail=0
o=$(python3 "$P" --stl "$t/gap0.3.stl" 2>&1); r=$?
[ "$r" -eq 3 ] && grep -Eq 'IN-PLACE GAP: bodies 1 and 2 .*0[.]30 mm < 0[.]5 mm.*Hint: widen the clearance to at least 0[.]5 mm' <<< "$o" || { echo "gap0.3: must FAIL IN-PLACE GAP (rc $r): $o"; fail=1; }
o=$(python3 "$P" --stl "$t/gap0.6.stl" 2>&1); r=$?
[ "$r" -eq 0 ] && grep -Eq "In-place gap: 2 bodies, min 0\.60 mm" <<< "$o" || { echo "gap0.6: must PASS (rc $r): $o"; fail=1; }
o=$(python3 "$P" --stl "$t/gap0.3.stl" --inplace-gap 0.2 2>&1); r=$?
[ "$r" -eq 0 ] || { echo "gap0.3 with --inplace-gap 0.2: must PASS (rc $r): $o"; fail=1; }
exit $fail
