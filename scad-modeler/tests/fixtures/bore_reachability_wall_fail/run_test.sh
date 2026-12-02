#!/usr/bin/env bash
# Audit A6 rest (2026-11-30): an entry without "diameter" checked only the centreline, so a ledge cutting 1.5 mm
# into a Ø8 bore wall (centreline clear) passed. The checker now infers the seat's width from the hole wall
# (radial rays) and casts that ring along the path; with no closed wall to infer from it FAILs as undeclared.
set -uo pipefail
OPENSCAD=${OPENSCAD:-openscad}
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT; cd "$t"
r() { printf '%s\n' "$2" > $1.scad; "$OPENSCAD" --backend=Manifold --render -o $1.stl $1.scad >/dev/null 2>&1 || { echo "render $1 failed"; exit 1; }; }
B='translate([-1,10,10]) rotate([0,90,0]) cylinder(d=8,h=22,$fn=64);'
r ledge "difference(){cube([20,20,20]); $B} translate([6,6,12.5]) cube([2,8,6]);"
r open "difference(){cube([20,20,20]); $B}"
r cbore 'difference(){cube([20,20,20]); translate([-1,10,10]) rotate([0,90,0]) cylinder(d=12,h=9,$fn=64); translate([-1,10,10]) rotate([0,90,0]) cylinder(d=8,h=22,$fn=64);}'
r slot 'difference(){cube([20,20,20]); translate([-1,6,6]) cube([22,8,15]);}'
b() { echo '[{"name": "bore", "part": "'$1'", "start": [-5, 10, 10], "end": ['$2', 10, 10]}]' > $1.json
      o=$(python3 "$SCAD_MODELER_SCRIPTS/check_bore_reachability.py" --bores $1.json $1.stl 2>&1); rc=$?; }
fail=0
b ledge 18; [ $rc -eq 3 ] && grep -q "narrower than the seat (inferred) diameter" <<< "$o" || { echo "ledge in the bore wall passed (rc $rc): $o"; fail=1; }
b open 25; [ $rc -eq 0 ] && grep -q "inferred 7.9" <<< "$o" || { echo "open Ø8 through bore (end outside the part) did not pass at ~Ø8 (rc $rc): $o"; fail=1; }
b cbore 18; [ $rc -eq 0 ] || { echo "counterbore (wide entry, Ø8 seat) failed (rc $rc): $o"; fail=1; }
b slot 18; [ $rc -eq 3 ] && grep -q "UNDECLARED: 'bore' in slot[.]stl.*Hint: add \"diameter\"" <<< "$o" || { echo "open slot without diameter: must FAIL as undeclared (rc $rc): $o"; fail=1; }
exit $fail
