#!/usr/bin/env bash
# P57 (2026-11-30): check_drawing.py -- manufacturing drawing (DXF + SVG) and BOM. Hand-computed references:
# plate.scad = 60 x 40 x 10 block; hole 1 d 8 along Z through (20, 15); hole 2 d 6 along X through (y 30, z 5).
#  $fn 96: across flats 8 cos(pi/96) = 7.9957, 6 cos(pi/96) = 5.9968 (within 0.05 of 8 / 6).
#  Datum corner = bbox min (0, 0, 0): hole 1 X 20.00 Y 15.00; hole 2 Y 30.00 Z 5.00.
#  Views (ISO first angle): front X-Z 60 x 10, top X-Y 60 x 40 below the front, left view Y-Z 40 x 10 right of it;
#  third angle puts the top view above the front. The top silhouette has one inner loop (hole 1 goes through).
# Gate: a DXF or SVG text that says 61.00 where the mesh measures 60 FAILs; a drawing made for a 60 wide plate
#  re-checked against a 62 wide STL FAILs (stale drawing); a hole cut at x 22 under a declaration of x 20 FAILs.
# BOM: base 40 x 20 x 10 = 8000 mm3 x 7.85 g/cm3 = 62.80 g, qty 1; peg 10^3 = 1000 mm3 x 2.70 = 2.70 g, qty 2
#  (LAYOUT peg + peg_l, peg_l mapped by drawing.json "instances"); fasteners 3 x M4x20, 1 x M3x10.
set -uo pipefail
C="$SCAD_MODELER_SCRIPTS/check_drawing.py"
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
fail=0
bad() { echo "drawing_bom: $*" >&2; fail=1; }
mkdir -p "$t/p/parts" "$t/p/build"; cd "$t/p"
plate() { cat > parts/plate.scad <<S
// EXPECTED_BBOX: [$1, 40, 10]
// EXPECTED_HOLE: [20, 15, 5, "Z", 8]
// EXPECTED_HOLE: [30, 30, 5, "X", 6]
difference() {
    cube([$1, 40, 10]);
    translate([${2:-20}, 15, -1]) cylinder(d = 8, h = 12, \$fn = 96);
    translate([-1, 30, 5]) rotate([0, 90, 0]) cylinder(d = 6, h = $1 + 2, \$fn = 96);
}
S
openscad -o build/plate.stl parts/plate.scad >/dev/null 2>&1 || { echo "openscad failed"; exit 1; }; }
plate 60
cat > drawing.json <<'J'
{"parts": {"plate": {"material": "S235JR", "density_g_cm3": 7.85,
  "datums": {"A": "-Z", "B": "-X"},
  "gdt": [{"symbol": "flatness", "tol_mm": 0.05, "on": "-Z"},
          {"symbol": "position", "tol_mm": 0.1, "diameter": true, "on": "hole1", "datums": ["A", "B"]}]}}}
J
run() { python3 "$C" "$@" 2>&1; }
out=$(run --part plate); rc=$?
[ $rc -eq 0 ] || bad "plate drawing exit $rc: $out"
D=build/drawings/plate.dxf; S=build/drawings/plate.svg
[ -s $D ] && [ -s $S ] || bad "no DXF/SVG written: $(ls build/drawings 2>&1)"
# read the DXF back with ezdxf: what a shop opens
py=$(python3 - "$D" <<'PY'
import sys, ezdxf
doc = ezdxf.readfile(sys.argv[1]); msp = doc.modelspace()
dims = {e.dxf.layer[4:]: e.dxf.text for e in msp.query("TEXT") if e.dxf.layer.startswith("DIM_")}
print("DIMS", sorted(dims.items()))
txt = " | ".join(e.dxf.text for e in msp.query("TEXT"))
print("TEXT", txt)
def ext(layer):
    pts = [p for e in msp.query(f'LWPOLYLINE POLYLINE[layer=="{layer}"]') for p in (e.get_points("xy") if e.dxftype() == "LWPOLYLINE" else [v.dxf.location[:2] for v in e.vertices])]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return tuple(float(round(v, 2)) for v in (max(xs) - min(xs), max(ys) - min(ys), min(ys), max(ys), min(xs)))
for v in ("FRONT", "TOP", "SIDE"):
    print("VIEW", v, ext("VIEW_" + v))
print("LOOPS_TOP", len(msp.query('LWPOLYLINE POLYLINE[layer=="VIEW_TOP"]')))
PY
)
want="DIMS [('H1_D', 'Ø8.00'), ('H1_X', '20.00'), ('H1_Y', '15.00'), ('H2_D', 'Ø6.00'), ('H2_Y', '30.00'), ('H2_Z', '5.00'), ('X', '60.00'), ('Y', '40.00'), ('Z', '10.00')]"
grep -qF "$want" <<< "$py" || bad "DXF dimensions: $(grep DIMS <<< "$py")"
for w in "VIEW FRONT (60.0, 10.0" "VIEW TOP (60.0, 40.0" "VIEW SIDE (40.0, 10.0" "LOOPS_TOP 2" "S235JR" "ISO 2768-m" "FIRST ANGLE" "1:1" "mm" "FLATNESS | 0.05" "POSITION | Ø0.1 | A | B" "DATUM A" "plate"; do
    grep -qF "$w" <<< "$py" || bad "DXF lacks '$w': $py"
done
# first angle: top view below the front view, side view right of it
python3 - "$py" <<'PY' || bad "first-angle placement wrong: $py"
import ast, sys
v = {l.split()[1]: ast.literal_eval(l.split(" ", 2)[2]) for l in sys.argv[1].splitlines() if l.startswith("VIEW")}
assert v["TOP"][3] < v["FRONT"][2] and v["SIDE"][4] > v["FRONT"][4] + 60, v
PY
grep -qF 'data-dim="X">60.00<' $S || bad "SVG lacks the X dimension"
grep -qF 'FIRST ANGLE' $S && grep -qF 'S235JR' $S || bad "SVG title block incomplete"
cp $S "$t/sample.svg"
# self-check gate: a stated dimension that disagrees with the mesh FAILs with a Hint, in the DXF and in the SVG
cp $D "$t/good.dxf"; cp $S "$t/good.svg"
python3 - "$D" <<'PY'
import sys, ezdxf
doc = ezdxf.readfile(sys.argv[1])
for e in doc.modelspace().query('TEXT[layer=="DIM_X"]'): e.dxf.text = "61.00"
doc.saveas(sys.argv[1])
PY
out=$(run --part plate --check-only); rc=$?
[ $rc -eq 3 ] && grep -Eq '^FAIL: .*plate[.]dxf: X states 61[.]00, mesh measures 60[.]00.*Hint:' <<< "$out" || bad "tampered DXF X not FAIL (rc $rc): $out"
cp "$t/good.dxf" $D
perl -pi -e 's/(data-dim="H1_Y"[^>]*>)15\.00</${1}16.00</' $S
out=$(run --part plate --check-only); rc=$?
[ $rc -eq 3 ] && grep -q "FAIL.*H1_Y.*16.00" <<< "$out" || bad "tampered SVG H1_Y not FAIL (rc $rc): $out"
cp "$t/good.svg" $S
out=$(run --part plate --check-only); rc=$?
[ $rc -eq 0 ] || bad "restored drawing not PASS (rc $rc): $out"
# a drawing that lost a dimension FAILs too (the gate is not satisfied by silence)
python3 - "$D" <<'PY'
import sys, ezdxf
doc = ezdxf.readfile(sys.argv[1]); msp = doc.modelspace()
for e in list(msp.query('TEXT[layer=="DIM_H1_D"]')): msp.delete_entity(e)
doc.saveas(sys.argv[1])
PY
out=$(run --part plate --check-only); rc=$?
[ $rc -eq 3 ] && grep -q "H1_D" <<< "$out" || bad "missing H1_D not FAIL (rc $rc): $out"
cp "$t/good.dxf" $D
# stale drawing: the part got 2 mm wider after the drawing was made
plate 62
out=$(run --part plate --check-only); rc=$?
[ $rc -eq 3 ] && grep -q "62.00" <<< "$out" || bad "stale drawing not FAIL (rc $rc): $out"
# the hole drilled 2 mm off its declaration: the drawing would state 20.00 where the part has 22 -> FAIL on making it
plate 60 22
out=$(run --part plate); rc=$?
[ $rc -eq 3 ] && grep -q "FAIL.*H1_X states 20.00, mesh measures 22.00" <<< "$out" || bad "hole off its declaration not FAIL (rc $rc): $out"
plate 60
# third angle: top view above the front view
out=$(run --part plate --third-angle); rc=$?
py3=$(python3 - "$D" <<'PY'
import sys, ezdxf
msp = ezdxf.readfile(sys.argv[1]).modelspace()
ys = lambda l: [p[1] for e in msp.query(f'LWPOLYLINE[layer=="{l}"]') for p in e.get_points("xy")]
print(min(ys("VIEW_TOP")) > max(ys("VIEW_FRONT")), " ".join(e.dxf.text for e in msp.query("TEXT")))
PY
)
[ $rc -eq 0 ] && grep -q "^True.*THIRD ANGLE" <<< "$py3" || bad "third angle placement/label wrong (rc $rc): $py3"
# no GD&T declared -> no feature control frame, default ISO 2768-m; declared general tolerance is used
echo '{"general_tolerance": "ISO 2768-fH", "parts": {"plate": {"material": "AlMg3"}}}' > drawing.json
out=$(run --part plate); rc=$?
txt=$(python3 -c 'import ezdxf,sys; print(" | ".join(e.dxf.text for e in ezdxf.readfile(sys.argv[1]).modelspace().query("TEXT")))' $D)
[ $rc -eq 0 ] && grep -q "ISO 2768-fH" <<< "$txt" && ! grep -qE "FLATNESS|POSITION|DATUM" <<< "$txt" || bad "undeclared GD&T invented or tolerance ignored (rc $rc): $txt"
rm drawing.json
out=$(run --part plate); rc=$?
txt=$(python3 -c 'import ezdxf,sys; print(" | ".join(e.dxf.text for e in ezdxf.readfile(sys.argv[1]).modelspace().query("TEXT")))' $D)
[ $rc -eq 0 ] && grep -q "ISO 2768-m" <<< "$txt" && grep -q "not declared" <<< "$txt" || bad "no drawing.json: default tolerance / material (rc $rc): $txt"
# ISO 1101 declaration errors exit 4: a form tolerance with a datum, an undeclared datum, unknown symbol, unknown feature
for g in '{"symbol": "flatness", "tol_mm": 0.05, "on": "-Z", "datums": ["A"]}' \
         '{"symbol": "position", "tol_mm": 0.1, "on": "hole1", "datums": ["C"]}' \
         '{"symbol": "roundish", "tol_mm": 0.1, "on": "-Z"}' \
         '{"symbol": "flatness", "tol_mm": 0.05, "on": "hole9"}' \
         '{"symbol": "perpendicularity", "tol_mm": 0.05, "on": "-X"}' \
         '{"symbol": "flatness", "tol_mm": 0, "on": "-Z"}'; do
    echo "{\"parts\": {\"plate\": {\"datums\": {\"A\": \"-Z\"}, \"gdt\": [$g]}}}" > drawing.json
    out=$(run --part plate); rc=$?
    [ $rc -eq 4 ] || bad "bad GD&T $g: exit $rc, want 4: $out"
done
rm drawing.json
out=$(run --part nosuch); rc=$?; [ $rc -eq 4 ] || bad "missing part exit $rc"
# BOM
mkdir -p "$t/a/parts" "$t/a/build"; cd "$t/a"
cat > layout.scad <<'S'
LAYOUT = [
    ["base",  [0, 0, 0],   [0, 0, 0]],
    ["peg",   [5, 5, 10],  [0, 0, 0]],
    ["peg_l", [25, 5, 10], [0, 0, 0]],
];
S
echo 'cube([40, 20, 10]);' > parts/base.scad; echo 'cube(10);' > parts/peg.scad
for p in base peg; do openscad -o build/$p.stl parts/$p.scad >/dev/null 2>&1; done
echo '{"instances": {"peg_l": "peg"}, "parts": {"base": {"material": "S235JR", "density_g_cm3": 7.85}, "peg": {"material": "EN AW-6060", "density_g_cm3": 2.70}}}' > drawing.json
f() { echo "{\"name\": \"$1\", \"start\": [0,0,0], \"axis\": [0,0,1], \"d\": $2, \"length\": $3, \"into\": \"base\"}"; }
echo "{\"fasteners\": [$(f a 4 20), $(f b 4 20), $(f c 4 20), $(f d 3 10)]}" > fasteners.json
out=$(run --bom); rc=$?
B=build/drawings/bom.csv
[ $rc -eq 0 ] && [ -s $B ] || bad "BOM exit $rc: $out"
for w in "base,1,S235JR,8000.0,62.80" "peg,2,EN AW-6060,1000.0,2.70" 'M4x20,3,,,,"fastener (a, b, c)"' "M3x10,1,,,,fastener (d)"; do
    grep -qF "$w" $B || bad "bom.csv lacks '$w': $(cat $B)"
done
# P57d purchased parts: fasteners.json "purchased" bodies + drawing.json "purchased" -> one row each with the
# designation (else the name), qty (default 1) and the declared mass_g or blank -- never volume x density
echo "{\"purchased\": {\"servo\": {\"MODE\": \"vit\", \"VIT\": \"servo\"}}, \"fasteners\": [$(f a 4 20)]}" > fasteners.json
echo '{"instances": {"peg_l": "peg"}, "parts": {"base": {"density_g_cm3": 7.85}, "bearing": {"density_g_cm3": 7.85}},
 "purchased": {"bearing": {"designation": "608-2Z", "qty": 2, "mass_g": 12}, "insert": {"designation": "M3 heat-set insert", "qty": 8},
               "servo": {"designation": "MG90S"}}}' > drawing.json
out=$(run --bom); rc=$?
[ $rc -eq 0 ] || bad "purchased BOM exit $rc: $out"
for w in "608-2Z,2,,,12.00,purchased (bearing)" "M3 heat-set insert,8,,,,purchased (insert)" "MG90S,1,,,,purchased (servo)" "M4x20,1,"; do
    grep -qF "$w" $B || bad "bom.csv lacks '$w': $(cat $B)"
done
echo '{"instances": {"peg_l": "peg"}}' > drawing.json
run --bom >/dev/null; grep -qF "servo,1,,,,purchased (servo)" $B || bad "fasteners.json purchased body without drawing.json entry: $(cat $B)"
for pj in '{"x": {"qty": 0}}' '{"x": {"qty": 1.5}}' '{"x": {"mass_g": -1}}' '{"x": {"designation": 5}}'; do
    echo "{\"instances\": {\"peg_l\": \"peg\"}, \"purchased\": $pj}" > drawing.json
    out=$(run --bom); rc=$?; [ $rc -eq 4 ] || bad "bad purchased $pj: exit $rc, want 4: $out"
done
# undeclared density: mass left empty, not guessed; an instance with no part file and no mapping exits 4
echo '{"instances": {"peg_l": "peg"}}' > drawing.json
run --bom >/dev/null; grep -qF "base,1,,8000.0," $B || bad "undeclared density not empty: $(cat $B)"
echo '{}' > drawing.json
out=$(run --bom); rc=$?
[ $rc -eq 4 ] && grep -q "peg_l" <<< "$out" || bad "unmapped instance exit $rc, want 4: $out"
[ $fail -eq 0 ] && { [ -n "${P57_SAMPLE:-}" ] && cp "$t/sample.svg" "$P57_SAMPLE"; echo "PASS: drawing_bom"; }
exit $fail
