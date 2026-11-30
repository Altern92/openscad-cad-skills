#!/usr/bin/env bash
# P42 (2026-11-29): volume / mass gate, the CSWA way of checking a part built from a drawing: one number
# (volume or mass) that a wrong hole, a missing pocket or a wrong wall changes even when the bbox is right.
# `// EXPECTED_VOLUME: <formula>` uses circle/cyl/cone/sphere = the exact volume of OpenSCAD's own polygon
# (measured equal to the mesh to 1e-16 for $fn and $fa/$fs, odd n included); PI needs EXPECTED_VOLUME_TOL.
set -uo pipefail
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
C="$SCAD_MODELER_SCRIPTS/check_dimensions.py"
fail=0
# $1 name, $2 scad body (declarations included), $3 wanted exit, $4 grep pattern for the output (optional)
case_() { printf '%s\n' "$2" > "$tmp/$1.scad"; openscad -q -o "$tmp/$1.stl" "$tmp/$1.scad" || { echo "$1: render failed" >&2; fail=1; return; }
  out=$(python3 "$C" --stl "$tmp/$1.stl" --scad "$tmp/$1.scad" 2>&1); rc=$?
  [ "$rc" -eq "$3" ] || { echo "$1: exit $rc, want $3:" >&2; echo "$out" >&2; fail=1; return; }
  [ -z "${4:-}" ] || grep -Eq "$4" <<< "$out" || { echo "$1: no /$4/ in:" >&2; echo "$out" >&2; fail=1; }; }
BOX='difference() { cube([40, 30, 10]); translate([20, 15, -1]) cylinder(r = 3, h = 12, $fn = 24); }'
case_ box_hole "// EXPECTED_VOLUME: 40*30*10 - cyl(3, 10, 24)
$BOX" 0 'volume .*OK|OK.*volume'
case_ wrong_hole "// EXPECTED_VOLUME: 40*30*10 - cyl(3, 10, 24)
difference() { cube([40, 30, 10]); translate([20, 15, -1]) cylinder(r = 3.5, h = 12, \$fn = 24); }" 3 'FAIL.*volume'
case_ no_pocket "// EXPECTED_BBOX: [40, 30, 10]
// EXPECTED_VOLUME: 40*30*10 - 20*10*4
cube([40, 30, 10]);" 3 'FAIL.*volume'
case_ sphere_fafs '$fa = 12; $fs = 2;
// EXPECTED_VOLUME: sphere(10) + cone(5, 2, 10)
sphere(10); translate([30, 0, 0]) cylinder(r1 = 5, r2 = 2, h = 10);' 0
case_ file_fn '$fn = 7;
// EXPECTED_VOLUME: 2^2*10 + circle(3)*4
cube([2, 2, 20]); translate([20, 0, 0]) cylinder(r = 3, h = 4);' 3 'FAIL.*volume'
case_ file_fn_ok '$fn = 7;
// EXPECTED_VOLUME: 2^2*20 + circle(3)*4
cube([2, 2, 20]); translate([20, 0, 0]) cylinder(r = 3, h = 4);' 0
case_ sphere_odd '// EXPECTED_VOLUME: sphere(4, 7) + cyl(2, 5, 7)
sphere(4, $fn = 7); translate([20, 0, 0]) cylinder(r = 2, h = 5, $fn = 7);' 0
case_ pi_no_tol "// EXPECTED_VOLUME: 40*30*10 - PI*3^2*10
$BOX" 3 'EXPECTED_VOLUME_TOL'
case_ pi_tol "// EXPECTED_VOLUME: 40*30*10 - PI*3^2*10
// EXPECTED_VOLUME_TOL: 0.1%
$BOX" 0
case_ mass_ok '// EXPECTED_MASS: 14.88 @ 1.24
cube([40, 30, 10]);' 0 'mass'
case_ mass_bad '// EXPECTED_MASS: 14.5 g @ 1.24 g/cm3
cube([40, 30, 10]);' 3 'FAIL.*mass'
# P37: a published answer from another kernel (CSWA allows 1%): 2.88 g is 3.2% off the 2.976 g brick
case_ mass_tol_ok '// EXPECTED_MASS: 2.95 @ 1.24
// EXPECTED_MASS_TOL: 1%
cube([20, 12, 10]);' 0 'declared 1%'
case_ mass_tol_bad '// EXPECTED_MASS: 2.88 @ 1.24
// EXPECTED_MASS_TOL: 1%
cube([20, 12, 10]);' 3 'FAIL.*mass'
case_ bad_name '// EXPECTED_VOLUME: L*W*H
cube(10);' 3 'cannot read'
case_ no_code "// EXPECTED_VOLUME: __import__('os').system('touch $tmp/pwned')
cube(10);" 3 'cannot read'
[ ! -e "$tmp/pwned" ] || { echo "expression executed code" >&2; fail=1; }
[ -n "${SCAD_MUTANT_INNER:-}" ] && exit $fail
# wired: validate_scad.sh runs it on a part that declares only a volume, and says FAIL
mkdir -p "$tmp/v"; printf '%s\n' '// EXPECTED_VOLUME: 999' 'cube(10);' > "$tmp/v/p.scad"
out=$(cd "$tmp/v" && bash "$SCAD_MODELER_SCRIPTS/validate_scad.sh" p.scad 2>&1)
grep -q 'CHECK_RESULT dimensions=FAIL' <<< "$out" || { echo "validate: volume-only part not checked:" >&2; echo "$out" | grep -E 'CHECK_RESULT|volume' >&2; fail=1; }
exit $fail
