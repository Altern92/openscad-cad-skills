#!/usr/bin/env bash
# P32 rest (2026-11-30): bevel pitch-cone apex. Axes that intersect at the shaft angle still mesh badly when one
# gear slides along its own axis (the cones no longer roll on each other). With "bevel_ref" (each part's
# bevel_gear(...) call) the check renders that call at anchor="apex", registers the part's tooth-tip line against it
# and FAILs when the two apexes are more than 0.1 mm apart. Correct pair: 0.000 mm (no bias); 1 mm and 0.2 mm slides
# FAIL; a bevel_ref with the wrong tooth count is NOT CHECKED, not a pass; no bevel_ref says NOT CHECKED.
set -uo pipefail
M="$SCAD_MODELER_SCRIPTS/motion_sweep.py"; OPENSCAD=${OPENSCAD:-openscad}
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT; cd "$tmp"; fail=0
hdr='include <BOSL2/std.scad>
include <BOSL2/gears.scad>'
G1='bevel_gear(teeth=12, mate_teeth=20, mod=2, shaft_diam=5)'
G2='bevel_gear(teeth=20, mate_teeth=12, mod=2, shaft_diam=5)'
printf '%s\n%s\n' "$hdr" "${G1%)}, anchor=\"apex\");" > b1.scad
printf '%s\n%s\n' "$hdr" "${G2%)}, anchor=\"apex\", orient=RIGHT);" > b2.scad
for f in b1 b2; do "$OPENSCAD" --backend=Manifold -o $f.stl $f.scad >/dev/null 2>&1 || { echo "render $f failed" >&2; exit 1; }; done
cp b2.stl b2_ok.stl
slide() { python3 -c "
import sys,trimesh; m=trimesh.load('b2_ok.stl'); m.apply_translation([float(sys.argv[1]),0,0]); m.export('b2.stl')" "$1"; }
bj() { cat > "$1" <<J
{"static": [], "contacts": [{"pair": ["b1", "b2"], "joint_type": "gear_mesh", "kind": "bevel", "expected_interference_mm": [0, 500], "multi_region_ok": true $2}],
 "motion": [{"id": "s", "range_deg": [0, 10], "step_deg": 5, "min_clearance_mm": 0.0, "drivers": [
  {"part": "b1", "type": "revolute", "axis": [0,0,1], "origin": [0,0,0], "ratio": 1.0, "teeth": 12},
  {"part": "b2", "type": "revolute", "axis": [1,0,0], "origin": [0,0,0], "ratio": -0.6, "teeth": 20}]}]}
J
}
REF=", \"bevel_ref\": {\"b1\": \"$G1\", \"b2\": \"$G2\"}"
bj ref.json "$REF"
run() { o=$(python3 "$M" --joints "$1" b1.stl b2.stl 2>&1); r=$?; }
run ref.json; [ $r -eq 0 ] && grep -q "OK: bevel apex b1<->b2 apexes 0.000 mm apart" <<< "$o" || { echo "correct pair: apex not OK at 0.000 mm (rc $r): $o" >&2; fail=1; }
for d in 1.0 -1.0 0.2; do
    slide $d; run ref.json
    [ $r -eq 3 ] && grep -q "bevel apex b1<->b2: the pitch-cone apexes are $(python3 -c "print(f'{abs($d):.3f}')") mm apart" <<< "$o" \
        && grep -q "'b2' $(python3 -c "print(f'{$d:+.3f}')") mm along its axis" <<< "$o" && grep -q "Hint:" <<< "$o" \
        || { echo "b2 slid $d mm along its axis: apex not FAILed with the right gap (rc $r): $o" >&2; fail=1; }
done
cp b2_ok.stl b2.stl
bj wrong.json ", \"bevel_ref\": {\"b1\": \"$G1\", \"b2\": \"bevel_gear(teeth=21, mate_teeth=12, mod=2, shaft_diam=5)\"}"
run wrong.json; [ $r -eq 0 ] && grep -q "NOT CHECKED: pitch-cone apex of 'b2' -- its tooth-tip line" <<< "$o" || { echo "wrong bevel_ref must be NOT CHECKED (rc $r): $o" >&2; fail=1; }
bj none.json ''
run none.json; [ $r -eq 0 ] && grep -q "NOT CHECKED: pitch-cone apex b1<->b2 -- declare" <<< "$o" || { echo "no bevel_ref must say NOT CHECKED (rc $r): $o" >&2; fail=1; }
bj bad.json ", \"bevel_ref\": {\"b1\": \"${G1%)}, anchor=CENTER)\", \"b2\": \"$G2\"}"
run bad.json; [ $r -eq 4 ] && grep -q '"bevel_ref" must map both parts' <<< "$o" || { echo "bevel_ref with anchor must be a usage error (rc $r): $o" >&2; fail=1; }
exit $fail
