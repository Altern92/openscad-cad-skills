#!/usr/bin/env bash
# P38 rest (2026-11-30): thick sections. A 30 mm solid cube under --max-thick 10 FAILs "THICK SECTION" (largest
# inscribed ball ~30 mm, voxel distance transform); a 30x30x4 plate PASSes; without --max-thick nothing is checked
# (no guide gives a number: the limit is the user's, e.g. resin cupping or FDM cooling).
set -uo pipefail
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
python3 - "$t" <<'PY'
import sys, trimesh
trimesh.creation.box(bounds=[[0, 0, 0], [30, 30, 30]]).export(f"{sys.argv[1]}/cube.stl")
trimesh.creation.box(bounds=[[0, 0, 0], [30, 30, 4]]).export(f"{sys.argv[1]}/plate.stl")
PY
P="$SCAD_MODELER_SCRIPTS/check_printability.py"; fail=0
o=$(python3 "$P" --stl "$t/cube.stl" --max-thick 10 2>&1); r=$?
[ "$r" -eq 3 ] && grep -q "THICK SECTION" <<< "$o" && grep -q "Hint:" <<< "$o" || { echo "cube: must FAIL THICK SECTION (rc $r): $o"; fail=1; }
grep -Eq "THICK SECTION: .*(29|30|31)\.[0-9] mm" <<< "$o" || { echo "cube: thickness must read ~30 mm: $o"; fail=1; }
o=$(python3 "$P" --stl "$t/plate.stl" --max-thick 10 2>&1); r=$?
[ "$r" -eq 0 ] || { echo "plate: 4 mm plate must PASS under --max-thick 10 (rc $r): $o"; fail=1; }
grep -Eq "Thick section: max [3-5]\.[0-9]+ mm" <<< "$o" || { echo "plate: thickness must read ~4 mm: $o"; fail=1; }
o=$(python3 "$P" --stl "$t/cube.stl" 2>&1); r=$?
[ "$r" -eq 0 ] && ! grep -q "THICK SECTION" <<< "$o" || { echo "cube without --max-thick: no thick check (rc $r): $o"; fail=1; }
exit $fail
