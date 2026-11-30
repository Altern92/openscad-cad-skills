#!/usr/bin/env bash
# P57c (2026-11-30): check_drawing.py per-dimension tolerances + P45 stack-up link, several sections with
# cutting-plane arrows, ordinate hole dimensions. Hand-computed references:
#  plate.scad = 60 x 40 x 10, Z holes d 8 at (20, 15), d 8 at (40, 15), d 6 at (40, 30).
#   drawing.json tolerances X [-0.1, 0.1] -> "60.00 +0.100/-0.100"; H1_D "H7" at 8 mm = 0 / +15 um (ISO 286 table
#   in check_fits.py, 6-10 mm row) -> "Ø8.00 H7 +0.015/+0.000". hole_dims "ordinate": X coordinates 20 / 40 (H2 and
#   H3 share 40 -> one text, keys H2_X+H3_X), Y 15 (H1+H2) / 30: 4 hole-position texts instead of 6, all X ones on
#   one line (same y), all Y ones on one line (same x).
#  stackup.json link "drawing": "plate.X" with tol_mm 0.1 = the drawing's [-0.1, 0.1] -> PASS; tol_mm 0.05 -> FAIL;
#   a link on plate.Y (no drawing tolerance) -> FAIL; on plate.H9_D (no such dimension) -> exit 4.
#  cup.scad = 40 x 30 x 20 box minus cavity (3, 3, 2.5) 33 x 24 x 14.5: section A at y 15 (as drawing_views) and B at
#   x 20: B walls y 0..3 and 27..30 -> B_W1 3.00, B_W2 3.00; floor 2.5, lid 3 -> B_T1 2.50, B_T2 3.00.
#   Arrows (viewing direction of the section view): A looks along +Y (front view geometry) -> up in the top view;
#   B uses the side view geometry: first angle viewer at -X looks +X (right in the top view), third angle left.
set -uo pipefail
C="$SCAD_MODELER_SCRIPTS/check_drawing.py"
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
fail=0
bad() { echo "drawing_tol_sections: $*" >&2; fail=1; }
mkdir -p "$t/p/parts" "$t/p/build"; cd "$t/p"
run() { python3 "$C" "$@" 2>&1; }
render() { openscad -o build/$1.stl parts/$1.scad >/dev/null 2>&1 || { echo "openscad failed on $1"; exit 1; }; }
cat > parts/plate.scad <<'S'
// EXPECTED_HOLE: [20, 15, 5, "Z", 8]
// EXPECTED_HOLE: [40, 15, 5, "Z", 8]
// EXPECTED_HOLE: [40, 30, 5, "Z", 6]
difference() { cube([60, 40, 10]);
  translate([20, 15, -1]) cylinder(d = 8, h = 12, $fn = 96); translate([40, 15, -1]) cylinder(d = 8, h = 12, $fn = 96);
  translate([40, 30, -1]) cylinder(d = 6, h = 12, $fn = 96); }
S
echo 'difference() { cube([40, 30, 20]); translate([3, 3, 2.5]) cube([33, 24, 14.5]); }' > parts/cup.scad
render plate; render cup
dj() { cat > drawing.json <<J
{"parts": {"plate": {"hole_dims": "ordinate", "tolerances": {$1}},
           "cup": {"sections": [{"name": "A", "axis": "Y", "at": 15}, {"name": "${2:-B}", "axis": "X", "at": 20}]}}}
J
}
TOLS='"X": [-0.1, 0.1], "H1_D": "H7"'
dj "$TOLS"
dims() { python3 - "build/drawings/$1.dxf" <<'PY'
import sys, ezdxf
msp = ezdxf.readfile(sys.argv[1]).modelspace()
for e in msp.query("TEXT"):
    if e.dxf.layer.startswith("DIM_"):
        print("DIM", e.dxf.layer[4:], "|", e.dxf.text, "|", round(e.dxf.insert[0], 2), round(e.dxf.insert[1], 2))
print("ORIGIN", sum(1 for e in msp.query('TEXT[layer=="ORD"]') if e.dxf.text == "0"))
for e in msp.query("LINE"):
    if e.dxf.layer.startswith(("ARROW_", "CUT_")):
        print("LINE", e.dxf.layer, round(e.dxf.end[0] - e.dxf.start[0], 2), round(e.dxf.end[1] - e.dxf.start[1], 2))
for e in msp.query("TEXT"):
    if e.dxf.layer.startswith("CUT_") or e.dxf.text.startswith("SECTION"):
        print("LABEL", e.dxf.layer, e.dxf.text)
PY
}
setdim() {  # setdim <part> <key> <new text>: edit the DXF text of a dimension, as a hand edit would
python3 - "build/drawings/$1.dxf" "$2" "$3" <<'PY'
import sys, ezdxf
doc = ezdxf.readfile(sys.argv[1])
[e for e in doc.modelspace().query("TEXT") if e.dxf.layer == "DIM_" + sys.argv[2]][0].dxf.text = sys.argv[3]
doc.saveas(sys.argv[1])
PY
}
# --- item 1 + 3: tolerances printed, ordinate hole dimensions
out=$(run --part plate); rc=$?
[ $rc -eq 0 ] || bad "plate exit $rc: $out"
d=$(dims plate)
for w in "DIM X | 60.00 +0.100/-0.100 |" "DIM H1_D | Ø8.00 H7 +0.015/+0.000 |" "DIM H2_D | Ø8.00 |" "DIM Y | 40.00 |" \
         "DIM H1_X | 20.00 |" "DIM H2_X+H3_X | 40.00 |" "DIM H1_Y+H2_Y | 15.00 |" "DIM H3_Y | 30.00 |" "ORIGIN 2"; do
    grep -qF "$w" <<< "$d" || bad "plate lacks '$w': $d"
done
python3 - "$d" <<'PY' || bad "ordinate texts not on one line each: $d"
import sys
ok = lambda c, m: c or sys.exit(f'assertion failed: {m}')
r = [l.split(" | ") for l in sys.argv[1].splitlines() if l.startswith("DIM H")]
pos = lambda suf: {tuple(x[2].split())[1 if suf == "X" else 0] for x in r if x[0].endswith("_" + suf)}
ok(len([x for x in r if not x[0].endswith("_D")]) == 4, r)
ok(len(pos("X")) == 1 and len(pos("Y")) == 1, (pos("X"), pos("Y")))
PY
grep -q 'data-dim="X"[^>]*>60.00 +0.100/-0.100<' build/drawings/plate.svg || bad "SVG X lacks its tolerance"
# negatives: tolerance dropped / changed by hand, ordinate value edited, SVG tolerance edited
for edit in "X|60.00|tolerance" "X|60.00 +0.200/-0.100|tolerance" "H1_D|Ø8.00 H7 +0.025/+0.000|tolerance" \
            "H2_X+H3_X|41.00|H3_X states 41.00" "Y|40.00 +0.100/-0.100|tolerance"; do
    IFS='|' read -r k v w <<< "$edit"
    run --part plate >/dev/null; setdim plate "$k" "$v"
    out=$(run --part plate --check-only); rc=$?
    [ $rc -eq 3 ] && grep -q "FAIL.*$w" <<< "$out" || bad "edited $k='$v': rc $rc, want 3 + '$w': $out"
done
run --part plate >/dev/null
perl -pi -e 's/(data-dim="X"[^>]*>60\.00) \+0\.100\/-0\.100</$1 +0.100\/-0.200</' build/drawings/plate.svg
out=$(run --part plate --check-only); rc=$?
[ $rc -eq 3 ] && grep -q "FAIL: plate.svg: X" <<< "$out" || bad "SVG tolerance edit not caught: rc $rc $out"
# a tolerance declared after the drawing was made: the drawing on disk lacks it
run --part plate >/dev/null; dj "$TOLS"', "Y": [0, 0.2]'
out=$(run --part plate --check-only); rc=$?
[ $rc -eq 3 ] && grep -q "FAIL.*Y.*tolerance" <<< "$out" || bad "stale drawing without declared Y tolerance: rc $rc $out"
dj "$TOLS"
# declaration errors exit 4: unknown key, lower > upper, unknown ISO class, unknown hole_dims
for tj in '"H9_D": [-0.1, 0.1]' '"X": [0.1, -0.1]' '"X": "Q7"'; do
    dj "$tj"; out=$(run --part plate); rc=$?
    [ $rc -eq 4 ] || bad "bad tolerance $tj: exit $rc, want 4: $out"
done
dj "$TOLS"; perl -pi -e 's/"ordinate"/"diagonal"/' drawing.json
out=$(run --part plate); rc=$?; [ $rc -eq 4 ] || bad "hole_dims diagonal: exit $rc, want 4: $out"
# default (no hole_dims): one text per hole coordinate, as before
dj "$TOLS"; perl -pi -e 's/"hole_dims": "ordinate", //' drawing.json
run --part plate >/dev/null; d=$(dims plate)
[ "$(grep -c '^DIM H[0-9]_[XY] ' <<< "$d")" -eq 6 ] && grep -q "ORIGIN 0" <<< "$d" || bad "default hole dims changed: $d"
dj "$TOLS"
# --- item 1: P45 stack-up link
stk() { printf '{"chains": [{"name": "rail", "links": [{"name": "frame", "nominal_mm": 60.5, "sign": 1, "tol_mm": 0.1}, {"name": "plate width", "nominal_mm": 60, "sign": -1, %s, "drawing": "%s"}]}]}\n' "$1" "$2" > stackup.json; }
stk '"tol_mm": 0.1' plate.X
out=$(run --part plate); rc=$?
[ $rc -eq 0 ] || bad "stack-up tolerance = drawing tolerance: exit $rc: $out"
stk '"tol_mm": 0.05' plate.X
out=$(run --part plate); rc=$?
[ $rc -eq 3 ] && grep -q "FAIL.*X.*stackup.json chain rail link plate width.*-- Hint" <<< "$out" || bad "stack-up 0.05 vs drawing 0.1: rc $rc: $out"
stk '"dev_mm": [-0.1, 0.1]' plate.Y
out=$(run --part plate); rc=$?
[ $rc -eq 3 ] && grep -q "FAIL.*Y.*stackup.json" <<< "$out" || bad "stack-up on Y without drawing tolerance: rc $rc: $out"
stk '"tol_mm": 0.1' plate.H9_D
out=$(run --part plate); rc=$?
[ $rc -eq 4 ] || bad "stack-up on unknown dimension: exit $rc, want 4: $out"
stk '"tol_mm": 0.1' other.X      # another part's dimension is not this drawing's business
out=$(run --part plate); rc=$?
[ $rc -eq 0 ] || bad "stack-up on another part: exit $rc: $out"
rm stackup.json
# --- item 2: two sections with arrows
for a in "" --third-angle; do
    out=$(run --part cup $a); rc=$?
    d=$(dims cup)
    [ $rc -eq 0 ] || bad "cup $a exit $rc: $out"
    for w in "DIM A_W2 | 4.00" "DIM B_W1 | 3.00" "DIM B_W2 | 3.00" "DIM B_T1 | 2.50" "DIM B_T2 | 3.00" \
             "LABEL NOTE SECTION A-A" "LABEL NOTE SECTION B-B"; do
        grep -qF "$w" <<< "$d" || bad "cup $a lacks '$w': $d"
    done
    python3 - "$d" "$a" <<'PY' || bad "cup $a cutting planes / arrows wrong: $d"
import sys
ok = lambda c, m: c or sys.exit(f'assertion failed: {m}')
L = sys.argv[1].splitlines()
for n in "AB":
    ok(sum(1 for l in L if l == f"LABEL CUT_{n} {n}") == 2, f"letters {n}")
    arr = [tuple(map(float, l.split()[2:])) for l in L if l.startswith(f"LINE ARROW_{n} ")]
    ok(len(arr) == 2, f"two arrows {n}: {arr}")
    cut = [tuple(map(float, l.split()[2:])) for l in L if l.startswith(f"LINE CUT_{n} ")]
    ok(len(cut) == 1, f"one cutting line {n}")
    want = (0, 1) if n == "A" else ((-1, 0) if sys.argv[2] else (1, 0))
    for dx, dy in arr:
        ok(dx * want[0] + dy * want[1] > 1 and abs(dx * want[1] - dy * want[0]) < 1e-6, f"arrow {n} {dx, dy} want {want}")
PY
done
# negatives: one wall edited on B, a duplicate letter
run --part cup >/dev/null; setdim cup B_W2 4.00
out=$(run --part cup --check-only); rc=$?
[ $rc -eq 3 ] && grep -q "FAIL.*B_W2 states 4.00" <<< "$out" || bad "edited B_W2 not caught: rc $rc $out"
dj "$TOLS" A; out=$(run --part cup); rc=$?
[ $rc -eq 4 ] && grep -q "two sections named A" <<< "$out" || bad "two sections named A: exit $rc, want 4 + message: $out"
[ $fail -eq 0 ] && echo "PASS: drawing_tol_sections"
exit $fail
