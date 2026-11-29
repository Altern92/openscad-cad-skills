#!/usr/bin/env bash
# P47 (2026-11-29): horizontal round holes. A round bore lying in the bed plane has a roof steeper than 45 deg, so the
# overhang rule FAILs it (seen 2026-11-29 for Ø4, Ø8 and Ø12 in a 30x20x30 block); a 45 deg teardrop top (hull of the
# circle and a point r*sqrt(2) above its centre) has no face past 45 deg and PASSes. The FAIL names the hole roof
# (normals curving round one horizontal axis) and suggests the teardrop; a flat sloped underside FAILs without it.
# Open: whether small round holes print acceptably without support needs a primary source; until then they FAIL.
set -uo pipefail
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
python3 - "$t" <<'PY'
import sys, numpy as np, trimesh
from shapely.geometry import Point, MultiPoint
d = sys.argv[1]
def block(profile, name):
    hole = trimesh.creation.extrude_polygon(profile, 30)
    hole.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [1, 0, 0]))   # local +Y (apex) -> +Z
    hole.apply_translation([0, 25, 0])                                                   # along Y through the block
    trimesh.creation.box(bounds=[[-15, 0, -15], [15, 20, 15]]).difference(hole).export(f"{d}/{name}.stl")
for r in (2, 6):
    block(Point(0, 0).buffer(r, resolution=32), f"round{2 * r}")
c = Point(0, 0).buffer(6, resolution=32)
block(MultiPoint(list(c.exterior.coords) + [(0, 6 * np.sqrt(2))]).convex_hull, "tear12")
# flat underside 20 deg from horizontal (70 deg from vertical): an overhang, not a hole roof
base = trimesh.creation.box(bounds=[[0, 0, 0], [20, 20, 30]])
wing = trimesh.convex.convex_hull(np.array([[20, 0, 30], [20, 20, 30], [40, 0, 30], [40, 20, 30],
       [20, 0, 30 - 20 * np.tan(np.radians(20)) - 0.0], [20, 20, 30 - 20 * np.tan(np.radians(20))],
       [40, 0, 30 - 0.01], [40, 20, 30 - 0.01]]))
trimesh.boolean.union([base, wing]).export(f"{d}/slope.stl")
PY
P="$SCAD_MODELER_SCRIPTS/check_printability.py"; fail=0
for n in round4 round12; do
    o=$(python3 "$P" --stl "$t/$n.stl" 2>&1); r=$?
    [ "$r" -eq 3 ] && grep -q "UNSUPPORTED OVERHANG" <<< "$o" || { echo "$n: round horizontal hole must FAIL (rc $r): $o"; fail=1; }
    grep -q "curve round a horizontal axis" <<< "$o" && grep -q "teardrop" <<< "$o" || { echo "$n: FAIL must name the hole roof and the teardrop"; fail=1; }
done
o=$(python3 "$P" --stl "$t/tear12.stl" 2>&1); r=$?
[ "$r" -eq 0 ] || { echo "tear12: 45 deg teardrop must PASS (rc $r): $o"; fail=1; }
o=$(python3 "$P" --stl "$t/slope.stl" 2>&1); r=$?
[ "$r" -eq 3 ] && grep -q "UNSUPPORTED OVERHANG" <<< "$o" || { echo "slope: flat 20 deg underside must FAIL (rc $r): $o"; fail=1; }
grep -q "curve round a horizontal axis" <<< "$o" && { echo "slope: a flat slope is not a hole roof: $o"; fail=1; }
exit $fail
