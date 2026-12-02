#!/usr/bin/env bash
# P57d (2026-11-30): check_drawing.py declared feature dimensions, detail views, datum triangles, ASME variant.
# Hand-computed references: blk.scad = 60 x 40 x 10 base, step 20 x 40 x 5 on x 40..60 (top z 15), boss d 8 h 5 at
# (50, 20) on the step, slot x 10..16 (width 6, override $1) z 5..10 along Y.
#  features (drawing.json): STEP Z from [20, 20, 10] to [44, 20, 15] -> line x 20 crosses z 0 / 10, x 44 crosses 0 / 15
#   -> 5.00; SLOT X [10, 20, 7] -> [16, 20, 7]: line z 7 at y 20 crosses x 0 / 10 / 16 / 60 -> 6.00; BOSS_D X
#   [46, 20, 17] -> [54, 20, 17]: $fn 96 has vertices at 0 and 180 deg -> 8.00, printed Ø8.00.
#  detail C on the front view, centre (13, 7.5), r 6, scale 4: SLOT's ends (10, 7) / (16, 7) are 3.04 from the centre
#   -> C_SLOT 6.00 inside it; STEP (20..44) and BOSS_D (46..54) are not. Slot walls x 10 / 16 -> (16 - 10) x 4 = 24 mm
#   apart in the detail; detail circle r 24; label "DETAIL C (4:1)".
#  datums A -Z, B -X: filled triangles (DXF SOLID) with the base on the front view's bottom edge (y 0) / left edge
#   (x 0), apex outside the part (y < 0 / x < 0).
#  "standard": "ASME": top view above the front (third angle), "ASME Y14.5-2018" in the title block, no ISO 2768 /
#   ISO 5456 text; "projection": "first" keeps first angle; an unknown standard exits 4.
set -uo pipefail
C="$SCAD_MODELER_SCRIPTS/check_drawing.py"
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
fail=0
bad() { echo "drawing_details: $*" >&2; fail=1; }
mkdir -p "$t/p/parts" "$t/p/build"; cd "$t/p"
run() { python3 "$C" "$@" 2>&1; }
blk() { cat > parts/blk.scad <<S
difference() {
    union() { cube([60, 40, 10]); translate([40, 0, 10]) cube([20, 40, 5]);
              translate([50, 20, 15]) cylinder(d = 8, h = 5, \$fn = 96); }
    translate([10, -1, 5]) cube([${1:-6}, 42, 6]);
}
S
openscad -o build/blk.stl parts/blk.scad >/dev/null 2>&1 || { echo "openscad failed"; exit 1; }; }
blk
FEATS='"STEP": {"axis": "Z", "from": [20, 20, 10], "to": [44, 20, 15]}, "SLOT": {"axis": "X", "from": [10, 20, 7], "to": [16, 20, 7]}, "BOSS_D": {"axis": "X", "from": [46, 20, 17], "to": [54, 20, 17]}'
DET='{"letter": "C", "view": "front", "center": [13, 7.5], "radius": 6, "scale": 4}'
dj() {  # dj <top-level extra> <features> <details> <sections>
cat > drawing.json <<J
{$1 "parts": {"blk": {"datums": {"A": "-Z", "B": "-X"}, "features": {$2}, "details": [$3], "sections": [$4]}}}
J
}
dj "" "$FEATS" "$DET" ""
setdim() {
python3 - build/drawings/blk.dxf "$1" "$2" <<'PY'
import sys, ezdxf
doc = ezdxf.readfile(sys.argv[1])
[e for e in doc.modelspace().query("TEXT") if e.dxf.layer == "DIM_" + sys.argv[2]][0].dxf.text = sys.argv[3]
doc.saveas(sys.argv[1])
PY
}
info() { python3 - build/drawings/blk.dxf <<'PY'
import sys, ezdxf
msp = ezdxf.readfile(sys.argv[1]).modelspace()
for e in msp.query("TEXT"):
    if e.dxf.layer.startswith("DIM_"):
        print("DIM", e.dxf.layer[4:], "|", e.dxf.text)
print("TEXT", " | ".join(e.dxf.text for e in msp.query("TEXT")))
for e in msp.query("SOLID"):
    v = [tuple(round(c, 2) for c in tuple(e.dxf.get(f"vtx{i}"))[:2]) for i in range(3)]
    print("SOLID", e.dxf.layer, v)
for e in msp.query("CIRCLE"):
    if e.dxf.layer.startswith("DETAIL_"):
        print("CIRCLE", e.dxf.layer, round(e.dxf.radius, 2))
xs = []
for e in msp.query('LWPOLYLINE[layer=="DETAIL_C"]'):
    p = e.get_points("xy")
    for a, b in zip(p, p[1:]):
        if abs(a[0] - b[0]) < 0.01 and abs(a[1] - b[1]) > 3:   # silhouette noise ~1e-4 x scale
            xs.append(float(round(a[0], 2)))
print("DETAIL_VERT", sorted(set(xs)))
ys = lambda l: [p[1] for e in msp.query(f'LWPOLYLINE[layer=="{l}"]') for p in e.get_points("xy")]
print("TOP_ABOVE", min(ys("VIEW_TOP")) > max(ys("VIEW_FRONT")))
PY
}
# --- features + detail + datum triangles
out=$(run --part blk); rc=$?
[ $rc -eq 0 ] || bad "blk exit $rc: $out"
d=$(info)
for w in "DIM STEP | 5.00" "DIM SLOT | 6.00" "DIM BOSS_D | Ø8.00" "DIM C_SLOT | 6.00" "DIM SCALE_C | DETAIL C (4:1)" \
         "CIRCLE DETAIL_C 6.0" "CIRCLE DETAIL_C 24.0" "TOP_ABOVE False"; do
    grep -qF "$w" <<< "$d" || bad "blk lacks '$w': $d"
done
grep -qE "DIM C_(STEP|BOSS_D|X|Y|Z) " <<< "$d" && bad "detail C states a dimension outside its circle: $d"
python3 - "$d" <<'PY' || bad "detail geometry / datum triangles wrong: $d"
import ast, sys
ok = lambda c, m: c or sys.exit(f"assertion failed: {m}")
L = sys.argv[1].splitlines()
xs = ast.literal_eval([l for l in L if l.startswith("DETAIL_VERT")][0][12:])
ok(any(abs((b - a) - 24) < 0.1 for a in xs for b in xs), f"slot walls 24 apart in detail C: {xs}")
sol = {l.split()[1]: ast.literal_eval(l.split(" ", 2)[2]) for l in L if l.startswith("SOLID")}
ok(set(sol) == {"DATUM_A", "DATUM_B"}, sol)
a, b = sol["DATUM_A"], sol["DATUM_B"]
ok(sum(abs(p[1]) < 0.01 for p in a) == 2 and min(p[1] for p in a) < -1, f"A base on y 0, apex below: {a}")
ok(sum(abs(p[0]) < 0.01 for p in b) == 2 and min(p[0] for p in b) < -1, f"B base on x 0, apex left: {b}")
PY
grep -qF 'data-dim="SCALE_C">DETAIL C (4:1)<' build/drawings/blk.svg || bad "SVG lacks the detail scale label"
grep -q '<polygon class="DATUM_A"[^>]*fill="#000"' build/drawings/blk.svg || bad "SVG datum triangle not filled"
# negatives: edited feature text, edited detail dimension (SVG), edited scale label, stale model (slot 7 wide)
for edit in "STEP|5.50|STEP states 5[.]50, mesh measures 5[.]00" "SCALE_C|DETAIL C (2:1)|SCALE_C label .*DETAIL C (2:1).*declares DETAIL C (4:1)" "C_SLOT|6.40|C_SLOT states 6[.]40, mesh measures 6[.]00"; do
    IFS='|' read -r k v w <<< "$edit"
    run --part blk >/dev/null; setdim "$k" "$v"
    out=$(run --part blk --check-only); rc=$?
    [ $rc -eq 3 ] && grep -q "FAIL: .*blk[.]dxf: $w.*Hint:" <<< "$out" || bad "edited $k='$v': rc $rc, want 3 + '$w': $out"
done
run --part blk >/dev/null
perl -pi -e 's/(data-dim="C_SLOT"[^>]*>)6\.00</${1}5.00</' build/drawings/blk.svg
out=$(run --part blk --check-only); rc=$?
[ $rc -eq 3 ] && grep -q "FAIL: blk.svg: C_SLOT" <<< "$out" || bad "SVG C_SLOT edit not caught: rc $rc $out"
run --part blk >/dev/null; blk 7
out=$(run --part blk --check-only); rc=$?
[ $rc -eq 3 ] && grep -q "FAIL.*SLOT states 6.00, mesh measures 7.00" <<< "$out" && grep -q "FAIL.*C_SLOT states 6.00" <<< "$out" \
    || bad "stale model (slot 7) not FAIL: rc $rc $out"
out=$(run --part blk); rc=$?
[ $rc -eq 3 ] || bad "drawing made from a model off its feature declaration: rc $rc, want 3: $out"
blk
# declaration errors exit 4
S1='{"name": "C", "axis": "Y", "at": 20}'
for e in "|\"H1_D\": {\"axis\": \"X\", \"from\": [10, 20, 7], \"to\": [16, 20, 7]}|$DET|" \
         "|\"SL\": {\"axis\": \"X\", \"from\": [10, 20, 7], \"to\": [10, 25, 7]}|$DET|" \
         "|\"SL\": {\"axis\": \"Q\", \"from\": [10, 20, 7], \"to\": [16, 20, 7]}|$DET|" \
         "|$FEATS|{\"letter\": \"C\", \"view\": \"front\", \"center\": [13, 7.5], \"radius\": 0, \"scale\": 4}|" \
         "|$FEATS|{\"letter\": \"C\", \"view\": \"iso\", \"center\": [13, 7.5], \"radius\": 6, \"scale\": 4}|" \
         "|$FEATS|$DET|$S1" "\"standard\": \"DIN\",|$FEATS|$DET|"; do
    IFS='|' read -r a b c s <<< "$e"
    dj "$a" "$b" "$c" "$s"; out=$(run --part blk); rc=$?
    [ $rc -eq 4 ] && ! grep -q "not valid JSON" <<< "$out" || bad "bad declaration ($e): exit $rc, want 4: $out"
done
# --- ASME variant
dj '"standard": "ASME",' "$FEATS" "$DET" ""
out=$(run --part blk); rc=$?; d=$(info)
[ $rc -eq 0 ] && grep -q "TOP_ABOVE True" <<< "$d" && grep -q "ASME Y14.5-2018" <<< "$d" && grep -q "THIRD ANGLE" <<< "$d" \
    && ! grep -qE "ISO 2768|ISO 5456" <<< "$d" || bad "ASME: rc $rc: $d"
dj '"standard": "ASME", "projection": "first",' "$FEATS" "$DET" ""
out=$(run --part blk); rc=$?; d=$(info)
[ $rc -eq 0 ] && grep -q "TOP_ABOVE False" <<< "$d" && grep -q "FIRST ANGLE" <<< "$d" || bad "ASME first angle: rc $rc: $d"
[ $fail -eq 0 ] && echo "PASS: drawing_details"
exit $fail
