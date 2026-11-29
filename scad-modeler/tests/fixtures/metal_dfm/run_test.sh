#!/usr/bin/env bash
# P52 (2026-11-29): check_metal_dfm.py -- CNC and sheet-metal DFM from dfm.json. Hand-computed references:
# CNC block 40 x 30 x 20 (block.scad): pocket 20 x 10, inside corners r 2, floor z 12 (depth 20 - 12 = 8);
#  hole A d 4 from z 20 to z 2: depth 18, 18 / 4 = 4.50 x d; hole B d 6 same depth: 18 / 6 = 3.00 x d.
#  tool R 2 = corner r 2 -> reachable (tessellation sagitta 2 (1 - cos(pi/64)) = 0.002 < 0.02 noise).
#  tool R 3 > r 2: uncut depth on the corner bisector (R - r)(sqrt 2 - 1) = 1 x 0.4142 = 0.41 -> FAIL.
#  tool length 6 < pocket depth 8 -> FAIL; default max hole ratio 4 (Hubs: "Recommended: 4 times nominal
#  diameter") < 4.50 -> FAIL; with max_hole_depth_ratio 5 -> PASS.
# Sheet bracket t 2, flats 30 / 40 / 20, two 90 deg bends r 2, K 0.4:
#  BA = (pi * 90 / 180)(2 + 0.4 x 2) = 1.5708 x 2.8 = 4.398; L = 90 + 2 x 4.398 = 98.80.
#  bend zones in the flat: [30, 34.398] and [74.398, 78.796]; 4t = 8 (Protolabs).
#  hole x 10 d 5: edge 12.5, 30 - 12.5 = 17.50 >= 8 OK; hole x 40 d 4: edge 38, 38 - 34.398 = 3.60 < 8 FAIL;
#  hole x 55 d 1.5 < t 2 FAIL (Protolabs: diameter >= material thickness); bend r 1.5 < min 2 FAIL.
set -uo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
C="$SCAD_MODELER_SCRIPTS/check_metal_dfm.py"
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
mkdir -p "$t/build"
cat > "$t/block.scad" <<'S'
difference() {
    cube([40, 30, 20]);
    translate([10, 10, 12]) linear_extrude(9) offset(r = 2, $fn = 64) offset(delta = -2) square([20, 10]);
    translate([5, 5, 2]) cylinder(d = 4, h = 19, $fn = 64);
    translate([34, 25, 2]) cylinder(d = 6, h = 19, $fn = 64);
}
S
openscad -o "$t/build/block.stl" "$t/block.scad" >/dev/null 2>&1 || { echo "openscad failed"; exit 1; }
# one dfm file per case: dfm(name, cnc fields, sheet fields)
cnc() { printf '"block": {"process": "cnc", %s}' "$1"; }
sheet() { printf '"%s": {"process": "sheet", "material": "5052-H32", "thickness_mm": 2, "min_bend_radius_mm": 2, "k_factor": 0.4, "width_mm": 25, "flats_mm": [30, 40, 20], "bends": [{"radius_mm": 2, "angle_deg": 90}, {"radius_mm": %s, "angle_deg": 90}], "holes": [%s]%s}' "$1" "$2" "$3" "${4:-}"; }
H_OK='{"x_mm": 10, "y_mm": 12.5, "diameter_mm": 5}'
H_NEAR='{"x_mm": 40, "y_mm": 12.5, "diameter_mm": 4}'
H_SMALL='{"x_mm": 55, "y_mm": 12.5, "diameter_mm": 1.5}'
run() { echo "{\"parts\": {$1}}" > "$t/dfm.json"; o=$(python3 "$C" --project-dir "$t" 2>&1); r=$?; }
want() { for w in "$@"; do grep -qF -- "$w" <<< "$o" || { echo "missing: $w"; echo "$o"; exit 1; }; done; }
# pass: every rule met
run "$(cnc '"tool_radius_mm": 2, "tool_length_mm": 10, "max_hole_depth_ratio": 5'), $(sheet bracket 2 "$H_OK")"
[ "$r" -eq 0 ] || { echo "pass case: expected exit 0, got $r"; echo "$o"; exit 1; }
want "OK   block (cnc)" "pocket depth 8.00" "hole d 4.00 depth 18.00 (4.50 x d)" "hole d 6.00 depth 18.00 (3.00 x d)" \
     "OK   bracket (sheet" "flat length 98.80 mm" "DFM: 2 part(s), 0 failure(s)"
# DXF flat pattern: outline 98.80 x 25, two bend lines at the zone centres 32.20 and 76.60, one hole
python3 - "$t/build/dfm/bracket_flat.dxf" <<'P' || { echo "DXF flat pattern wrong"; exit 1; }
import sys, ezdxf
msp = ezdxf.readfile(sys.argv[1]).modelspace()
ol = [e for e in msp.query("LINE") if e.dxf.layer == "OUTLINE"]
bl = sorted(round(e.dxf.start.x, 2) for e in msp.query("LINE") if e.dxf.layer == "BEND")
xs = [p.x for e in ol for p in (e.dxf.start, e.dxf.end)]; ys = [p.y for e in ol for p in (e.dxf.start, e.dxf.end)]
c = list(msp.query("CIRCLE"))
ok = (len(ol) == 4 and round(max(xs) - min(xs), 2) == 98.80 and max(ys) - min(ys) == 25 and bl == [32.20, 76.60]
      and len(c) == 1 and (round(c[0].dxf.center.x, 2), c[0].dxf.radius) == (10, 2.5))
print(len(ol), xs, ys, bl, [(e.dxf.center, e.dxf.radius) for e in c]) if not ok else None
sys.exit(0 if ok else 1)   # no assert: a Traceback would count as a crash, not a kill
P
# CNC fails, one rule each
run "$(cnc '"tool_radius_mm": 3, "tool_length_mm": 10, "max_hole_depth_ratio": 5')"
[ "$r" -eq 3 ] || { echo "corner: expected exit 3, got $r"; echo "$o"; exit 1; }
want "FAIL block (cnc)" "material up to 0.41 mm the R 3 tool cannot reach" "DFM: 1 part(s), 1 failure(s)"
grep -q "pocket depth 8.00 > tool reach\|x d >" <<< "$o" && { echo "corner case flagged another rule"; echo "$o"; exit 1; }
run "$(cnc '"tool_radius_mm": 2, "tool_length_mm": 6, "max_hole_depth_ratio": 5')"
[ "$r" -eq 3 ] || { echo "reach: expected exit 3, got $r"; echo "$o"; exit 1; }
want "pocket depth 8.00 > tool reach 6"
grep -q "cannot reach at" <<< "$o" && { echo "reach case flagged a corner"; echo "$o"; exit 1; }
run "$(cnc '"tool_radius_mm": 2, "tool_length_mm": 10')"
[ "$r" -eq 3 ] || { echo "hole ratio: expected exit 3, got $r"; echo "$o"; exit 1; }
want "hole d 4.00 depth 18.00 = 4.50 x d > 4" "DFM: 1 part(s), 1 failure(s)"
grep -q "hole d 6.00 depth 18.00 =" <<< "$o" && { echo "d 6 hole (3.00 x d) flagged"; echo "$o"; exit 1; }
# sheet fails
run "$(sheet near 2 "$H_OK, $H_NEAR")"
[ "$r" -eq 3 ] || { echo "hole-to-bend: expected exit 3, got $r"; echo "$o"; exit 1; }
want "hole at x 40.00 (d 4.00): 3.60 mm from bend 1 < 4 t = 8.00"
grep -q "x 10.00" <<< "$o" && { echo "far hole flagged"; echo "$o"; exit 1; }
run "$(sheet small 2 "$H_SMALL")"
[ "$r" -eq 3 ] && want "hole at x 55.00: d 1.50 < thickness 2" || { echo "hole d: expected exit 3, got $r"; echo "$o"; exit 1; }
run "$(sheet tight 1.5 "$H_OK")"
[ "$r" -eq 3 ] && want "bend 2: inside radius 1.50 < min 2" || { echo "bend r: expected exit 3, got $r"; echo "$o"; exit 1; }
# flat length follows r + K t: r 1.5 -> BA 1.5708 x 2.3 = 3.613, L = 90 + 4.398 + 3.613 = 98.01
want "flat length 98.01 mm"
# no dfm.json: SKIP exit 2
o=$(python3 "$C" --project-dir "$t/none" 2>&1); r=$?
[ "$r" -eq 2 ] && grep -q '^SKIP' <<< "$o" || { echo "no file: expected exit 2 + SKIP, got $r: $o"; exit 1; }
# usage errors: exit 4 (limits with no readable primary source are required, never defaulted)
use() { run "$1"; [ "$r" -eq 4 ] || { echo "usage ($2): expected exit 4, got $r"; echo "$o"; exit 1; }; }
use "$(cnc '"tool_length_mm": 10')" "no tool radius"
use "$(cnc '"tool_radius_mm": 2')" "no tool length"
use '"ghost": {"process": "cnc", "tool_radius_mm": 2, "tool_length_mm": 10}' "no mesh"
use '"block": {"process": "cast"}' "unknown process"
use "$(sheet nomin 2 "$H_OK" | sed 's/"min_bend_radius_mm": 2, //')" "no min bend radius"
use "$(sheet nok 2 "$H_OK" | sed 's/"k_factor": 0.4, //')" "no K"
use "$(sheet bigk 2 "$H_OK" | sed 's/"k_factor": 0.4/"k_factor": 0.6/')" "K > 0.5"
use "$(sheet nbend 2 "$H_OK" | sed 's/\[30, 40, 20\]/[30, 40]/')" "bends != flats - 1"
[ -n "${SCAD_MUTANT_INNER:-}" ] && exit 0
# wired: validate_scad.sh --all runs it and says FAIL for a bend tighter than the minimum
mkdir -p "$t/v/parts"; printf '%s\n' '$fa = 2; $fs = 0.3;' > "$t/v/params.scad"; printf 'cube([10, 10, 10]);\n' > "$t/v/parts/box.scad"
echo "{\"parts\": {$(sheet s 1 "")}}" > "$t/v/dfm.json"
o=$(cd "$t/v" && bash "$SCAD_MODELER_SCRIPTS/validate_scad.sh" --all 2>&1)
grep -q 'CHECK_RESULT dfm=FAIL' <<< "$o" || { echo "validate: dfm.json not checked:"; grep -E 'CHECK_RESULT|DFM' <<< "$o"; exit 1; }
exit 0
