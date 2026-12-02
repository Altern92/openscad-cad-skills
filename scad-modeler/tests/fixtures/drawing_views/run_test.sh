#!/usr/bin/env bash
# P57b (2026-11-30): check_drawing.py hidden lines, section A-A, GD&T leaders, crowded layout, projection symbol,
# validate_scad.sh --all wiring. Hand-computed references:
#  blind.scad = 40 x 30 x 20 block, blind hole d 10 at (12, 15) from z 8 to the top. Front view (from -Y): the hole
#   is hidden -> dashed limbs at x 7 / 17 from z 8 up to the top and the bottom line z 8; same in the side view;
#   top view: the rim is a visible inner edge (d 10), nothing hidden. A solid block: no hidden, no inner edge (its
#   back edges fall on the outline; visible wins).
#  cup.scad = closed hollow box 40 x 30 x 20 minus a cavity from (3, 3, 2.5), 33 x 24 x 14.5: section A-A at y 15
#   (front orientation) cuts a ring (two loops, even-odd): walls 3 (x 0..3) and 4 (x 36..40) on the mid-line z 10,
#   floor 2.5 and lid 3 on the mid-line x 20. Hatch only on material. Made 5 thick on the right after the drawing:
#   the gate FAILs A_W2 4.00 vs 5.00. No visible inner edge in front / side (the cavity is hidden).
#  many.scad = 100 x 60 x 5 plate, 12 holes d 5 on a 20 x 15 grid + two d 3 holes 6 apart: no two text boxes
#   (0.6 h per character) overlap, no dimension text sits in a view, first and third angle.
#  Projection symbol, ISO 128:1982 fig. 3 / 5: cone small end left; circles right of it (first) / left (third).
set -uo pipefail
C="$SCAD_MODELER_SCRIPTS/check_drawing.py"
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
fail=0
bad() { echo "drawing_views: $*" >&2; fail=1; }
mkdir -p "$t/p/parts" "$t/p/build"; cd "$t/p"
run() { python3 "$C" "$@" 2>&1; }
render() { openscad -o build/$1.stl parts/$1.scad >/dev/null 2>&1 || { echo "openscad failed on $1"; exit 1; }; }
cat > parts/blind.scad <<'S'
// EXPECTED_HOLE: [12, 15, 14, "Z", 10]
difference() { cube([40, 30, 20]); translate([12, 15, 8]) cylinder(d = 10, h = 13, $fn = 96); }
S
echo 'cube([40, 30, 20]);' > parts/solid.scad
cup() { echo "difference() { cube([40, 30, 20]); translate([3, 3, 2.5]) cube([$1, 24, 14.5]); }" > parts/cup.scad; render cup; }
for p in blind solid; do render $p; done; cup 33
cat > drawing.json <<'J'
{"parts": {"blind": {"datums": {"A": "-Z"},
                     "gdt": [{"symbol": "perpendicularity", "tol_mm": 0.05, "on": "hole1", "datums": ["A"]}]},
           "cup": {"section": {"name": "A", "axis": "Y", "at": 15}, "datums": {"A": "-Z"},
                   "gdt": [{"symbol": "flatness", "tol_mm": 0.05, "on": "-Z"},
                           {"symbol": "parallelism", "tol_mm": 0.1, "on": "+Z", "datums": ["A"]}]}}}
J
# geometry of a DXF, relative to each view's lower-left corner (VIEW_* / SECTION outline)
geo() { python3 - "build/drawings/$1.dxf" <<'PY'
import sys, ezdxf
doc = ezdxf.readfile(sys.argv[1]); msp = doc.modelspace()
pts = lambda q: [tuple(map(float, p)) for e in msp.query(q) for p in e.get_points("xy")]
org = {}
for v in ("FRONT", "TOP", "SIDE"):
    p = pts(f'LWPOLYLINE[layer=="VIEW_{v}"]')
    org[v] = (min(x for x, _ in p), min(y for _, y in p)) if p else None
p = pts('LWPOLYLINE[layer=="SECTION_A"]')
org["SECTION"] = (min(x for x, _ in p), min(y for _, y in p)) if p else None
def box(layer, v):
    p = pts(f'LWPOLYLINE[layer=="{layer}"]')
    if not p:
        return None
    ox, oy = org[v]
    return tuple(round(c, 1) for c in (min(x for x, _ in p) - ox, min(y for _, y in p) - oy,
                                       max(x for x, _ in p) - ox, max(y for _, y in p) - oy))
for v in ("FRONT", "TOP", "SIDE"):
    print(f"HIDDEN_{v}", box(f"HIDDEN_{v}", v)); print(f"EDGES_{v}", box(f"EDGES_{v}", v))
print("LTYPE", {l.dxf.name: l.dxf.linetype for l in doc.layers if l.dxf.name.startswith("HIDDEN")})
print("DIMS", sorted((e.dxf.layer[4:], e.dxf.text) for e in msp.query("TEXT") if e.dxf.layer.startswith("DIM_")))
print("TEXT", " | ".join(e.dxf.text for e in msp.query("TEXT")))
if org["SECTION"]:
    ox, oy = org["SECTION"]
    mids = [((e.dxf.start[0] + e.dxf.end[0]) / 2 - ox, (e.dxf.start[1] + e.dxf.end[1]) / 2 - oy) for e in msp.query('LINE[layer=="HATCH_A"]')]
    print("HATCH_CAVITY", sum(1 for x, y in mids if 3.2 < x < 35.8 and 2.7 < y < 16.8))
    print("HATCH_LEFT", sum(1 for x, y in mids if x < 3 and y > 3), "HATCH_RIGHT", sum(1 for x, y in mids if x > 36 and y > 3),
          "HATCH_FLOOR", sum(1 for x, y in mids if 4 < x < 35 and y < 2.5),
          "HATCH_LID", sum(1 for x, y in mids if 4 < x < 35 and y > 17))
    cut = [e for e in msp.query('LINE[layer=="CUT_A"]')]
    ox, oy = org["TOP"]
    print("CUT", [(round(e.dxf.start[1] - oy, 2), round(e.dxf.end[1] - oy, 2)) for e in cut],
          sum(1 for e in msp.query('TEXT[layer=="CUT_A"]') if e.dxf.text == "A"))
for e in msp.query('LINE'):
    if e.dxf.layer.startswith("LEADER_"):
        for v in ("FRONT", "TOP"):
            ox, oy = org[v]
            print("LEAD", e.dxf.layer, v, round(e.dxf.end[0] - ox, 2), round(e.dxf.end[1] - oy, 2))
PY
}
out=$(run --part blind); rc=$?
[ $rc -eq 0 ] || bad "blind drawing exit $rc: $out"
g=$(geo blind)
# hidden: limbs x 7 / 17 (contour edges) and the bottom z 8; up to the top line (visible wins over the last 0.05)
python3 - "$g" <<'PY' || bad "blind hidden lines wrong: $g"
import ast, sys
ok = lambda c, m: c or sys.exit(f'assertion failed: {m}')  # no Traceback: the mutant runner reads one as a crash
d = {l.split(" ", 1)[0]: l.split(" ", 1)[1] for l in sys.argv[1].splitlines()}
f = ast.literal_eval(d["HIDDEN_FRONT"]); s = ast.literal_eval(d["HIDDEN_SIDE"])
near = lambda a, b: all(abs(x - y) <= 0.15 for x, y in zip(a, b))
ok(f and near(f, (7, 8, 17, 19.9)), f)
# first angle: view from the left, +Y to the left: y 10..20 -> 30-20..30-10
ok(s and near(s, (10, 8, 20, 19.9)), s)
ok(d["HIDDEN_TOP"] == "None", d["HIDDEN_TOP"])
t = ast.literal_eval(d["EDGES_TOP"]); ok(t and near(t, (7, 10, 17, 20)), t)
ok("'HIDDEN_FRONT': 'DASHED'" in d["LTYPE"], d["LTYPE"])
PY
grep -qE 'class="HIDDEN_FRONT"[^>]*stroke-dasharray' build/drawings/blind.svg || bad "SVG hidden lines not dashed"
# leader: perpendicularity frame -> hole1 rim in the top view (centre (12, 15), r 5)
python3 - "$g" <<'PY' || bad "blind leader not on hole1's rim: $g"
import sys, math
ok = lambda c, m: c or sys.exit(f'assertion failed: {m}')
l = [x.split() for x in sys.argv[1].splitlines() if x.startswith("LEAD LEADER_1 TOP")]
ok(len(l) == 1 and abs(math.hypot(float(l[0][3]) - 12, float(l[0][4]) - 15) - 5) < 0.05, l)
PY
# negative: a solid block has no hidden line and no inner edge (back edges lie on the outline)
out=$(run --part solid); rc=$?
g=$(geo solid)
[ $rc -eq 0 ] && ! grep -qE '^(HIDDEN|EDGES)_[A-Z]+ \(' <<< "$g" || bad "solid block grew hidden/inner lines (rc $rc): $g"
# section A-A of the cup
out=$(run --part cup); rc=$?
g=$(geo cup)
[ $rc -eq 0 ] || bad "cup drawing exit $rc: $out"
for w in "('A_T1', '2.50')" "('A_T2', '3.00')" "('A_W1', '3.00')" "EDGES_FRONT None" "EDGES_SIDE None" "('A_W2', '4.00')" "SECTION A-A" "HATCH_CAVITY 0" "CUT [(15.0, 15.0)] 2"; do
    grep -qF "$w" <<< "$g" || bad "cup section lacks '$w': $g"
done
python3 - "$g" <<'PY' || bad "cup hatch / leaders wrong: $g"
import sys
ok = lambda c, m: c or sys.exit(f'assertion failed: {m}')
d = {}
for l in sys.argv[1].splitlines():
    w = l.split()
    if w[0] == "HATCH_LEFT":   # HATCH_LEFT n HATCH_RIGHT n HATCH_FLOOR n HATCH_LID n
        d = dict(zip(w[::2], map(int, w[1::2])))
    if w[0] == "LEAD" and w[2] == "FRONT":
        x, y = float(w[3]), float(w[4])
        ok(0 <= x <= 40 and abs(y - (0 if w[1] == "LEADER_1" else 20)) < 0.01, l)   # flatness -Z, parallelism +Z
ok(d["HATCH_LEFT"] > 3 and d["HATCH_RIGHT"] > 3 and d["HATCH_FLOOR"] > 3 and d["HATCH_LID"] > 3, d)
PY
grep -q 'LEAD LEADER_2 FRONT' <<< "$g" || bad "cup: no leader for frame 2: $g"
# the gate re-measures the walls: an edited SVG and a stale drawing (right wall now 5) FAIL with a Hint
cp build/drawings/cup.svg "$t/cup.svg"
perl -pi -e 's/(data-dim="A_W2"[^>]*>)4\.00</${1}5.00</' build/drawings/cup.svg
out=$(run --part cup --check-only); rc=$?
[ $rc -eq 3 ] && grep -q '^FAIL: .*cup[.]svg: A_W2 states 5[.]00, mesh measures 4[.]00.*Hint:' <<< "$out" || bad "edited section dim not FAIL (rc $rc): $out"
cp "$t/cup.svg" build/drawings/cup.svg
cup 32
out=$(run --part cup --check-only); rc=$?
[ $rc -eq 3 ] && grep -q "FAIL.*A_W2 states 4.00, mesh measures 5.00" <<< "$out" || bad "stale section not FAIL (rc $rc): $out"
cup 33
# --all (what validate_scad.sh runs): re-checks the drawings on disk, does not silently remake an edited one
run --part cup >/dev/null; perl -pi -e 's/(data-dim="Y"[^>]*>)30\.00</${1}31.00</' build/drawings/blind.svg
out=$(run --all); rc=$?
[ $rc -eq 3 ] && grep -q "FAIL.*blind.svg.*Y states 31.00" <<< "$out" || bad "--all remade or passed an edited drawing (rc $rc): $out"
run --part blind >/dev/null
out=$(run --all); rc=$?
[ $rc -eq 0 ] && [ "$(grep -c '^PASS' <<< "$out")" -eq 2 ] || bad "--all on good drawings (rc $rc): $out"
# section declaration errors exit 4: plane outside the part, unknown axis
for sct in '{"axis": "Y", "at": 40}' '{"axis": "Q", "at": 5}' '{"name": "aa", "axis": "Y", "at": 5}'; do
    echo "{\"parts\": {\"cup\": {\"section\": $sct}}}" > "$t/dj"; cp drawing.json "$t/dj.good"; cp "$t/dj" drawing.json
    out=$(run --part cup); rc=$?
    [ $rc -eq 4 ] || bad "bad section $sct: exit $rc, want 4: $out"
    cp "$t/dj.good" drawing.json
done
# crowded: many holes, first and third angle; the overlap check itself must catch an overlap
{ for x in 15 35 55 75; do for y in 15 30 45; do echo "// EXPECTED_HOLE: [$x, $y, 2.5, \"Z\", 5]"; done; done
  echo '// EXPECTED_HOLE: [86, 50, 2.5, "Z", 3]'; echo '// EXPECTED_HOLE: [92, 50, 2.5, "Z", 3]'
  echo 'difference() { cube([100, 60, 5]);'
  for x in 15 35 55 75; do for y in 15 30 45; do echo "translate([$x, $y, -1]) cylinder(d = 5, h = 7, \$fn = 48);"; done; done
  echo 'translate([86, 50, -1]) cylinder(d = 3, h = 7, $fn = 48); translate([92, 50, -1]) cylinder(d = 3, h = 7, $fn = 48); }'
} > parts/many.scad
render many
overlap() { python3 - "$1" <<'PY'
import sys, ezdxf, itertools
msp = ezdxf.readfile(sys.argv[1]).modelspace()
def box(e):
    x, y, h = e.dxf.insert[0], e.dxf.insert[1], e.dxf.height
    w = 0.6 * h * len(e.dxf.text)
    return (x - h, y, x, y + w) if abs(e.dxf.rotation - 90) < 1 else (x, y, x + w, y + h)
hit = lambda a, b: a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]
T = [(e.dxf.text, e.dxf.layer, box(e)) for e in msp.query("TEXT")]
views = []
for e in msp.query("LWPOLYLINE"):
    if e.dxf.layer.startswith("VIEW_"):
        p = list(e.get_points("xy"))
        views.append((min(q[0] for q in p), min(q[1] for q in p), max(q[0] for q in p), max(q[1] for q in p)))
over = [(a[0], b[0]) for a, b in itertools.combinations(T, 2) if hit(a[2], b[2])]
inview = [t[0] for t in T if t[1].startswith("DIM_") and not t[1].endswith("_D") for v in views if hit(t[2], v)]
print(f"OVERLAPS {len(over)} {over[:3]} DIM_IN_VIEW {len(inview)} {inview[:3]} TEXTS {len(T)}")
PY
}
for a in "" --third-angle; do
    out=$(run --part many $a); rc=$?
    o=$(overlap build/drawings/many.dxf)
    [ $rc -eq 0 ] && grep -q "^OVERLAPS 0 \[\] DIM_IN_VIEW 0 \[\]" <<< "$o" || bad "many holes $a: rc $rc, $o"
done
python3 - build/drawings/many.dxf <<'PY'
import sys, ezdxf
doc = ezdxf.readfile(sys.argv[1]); msp = doc.modelspace()
e = msp.query('TEXT[layer=="DIM_H13_D"]')[0]
msp.add_text("hole99", height=e.dxf.height, dxfattribs={"insert": e.dxf.insert, "layer": "NOTE"})
doc.saveas(sys.argv[1])
PY
grep -q "^OVERLAPS 1 " <<< "$(overlap build/drawings/many.dxf)" || bad "overlap check cannot fail: $(overlap build/drawings/many.dxf)"
# projection symbol: trapezoid small end left; circles right of it in first angle, left of it in third angle
sym() { python3 - build/drawings/many.dxf <<'PY'
import sys, ezdxf
msp = ezdxf.readfile(sys.argv[1]).modelspace()
tr = [list(e.get_points("xy")) for e in msp.query('LWPOLYLINE[layer=="TITLE"]') if len(list(e.get_points("xy"))) == 5]
tr = [p for p in tr if len({round(q[1], 3) for q in p}) == 4][0]
xs = sorted({round(q[0], 3) for q in tr})
h = lambda x: max(q[1] for q in tr if round(q[0], 3) == x) - min(q[1] for q in tr if round(q[0], 3) == x)
cx = [c.dxf.center[0] for c in msp.query('CIRCLE[layer=="TITLE"]')]
print("SMALL_LEFT" if h(xs[0]) < h(xs[-1]) else "SMALL_RIGHT", "CIRCLES_RIGHT" if min(cx) > xs[-1] else "CIRCLES_LEFT")
PY
}
run --part many >/dev/null; s1=$(sym); run --part many --third-angle >/dev/null; s3=$(sym)
[ "$s1" = "SMALL_LEFT CIRCLES_RIGHT" ] && [ "$s3" = "SMALL_LEFT CIRCLES_LEFT" ] || bad "projection symbol: first '$s1', third '$s3'"
if [ -z "${SCAD_MUTANT_INNER:-}" ]; then
    # wired: validate_scad.sh --all makes / re-checks the drawings only when drawing.json exists
    mkdir -p "$t/v/parts"; cd "$t/v"
    printf '%s\n' '$fa = 2; $fs = 0.3;' > params.scad; cp "$t/p/parts/blind.scad" parts/
    echo '{"parts": {"blind": {}}}' > drawing.json
    o=$(bash "$SCAD_MODELER_SCRIPTS/validate_scad.sh" --all 2>&1)
    grep -q 'CHECK_RESULT drawing=PASS' <<< "$o" && [ -s build/drawings/blind.dxf ] || bad "validate: drawing not made: $(grep -E 'CHECK_RESULT drawing|drawing' <<< "$o")"
    perl -pi -e 's/(data-dim="X"[^>]*>)40\.00</${1}41.00</' build/drawings/blind.svg
    o=$(bash "$SCAD_MODELER_SCRIPTS/validate_scad.sh" --all 2>&1)
    grep -q 'CHECK_RESULT drawing=FAIL' <<< "$o" && grep -q "FAIL.*X states 41.00" <<< "$o" || bad "validate: edited drawing not FAIL: $(grep -E 'CHECK_RESULT drawing|X states' <<< "$o")"
    rm drawing.json
    o=$(bash "$SCAD_MODELER_SCRIPTS/validate_scad.sh" --all 2>&1)
    ! grep -q 'CHECK_RESULT drawing' <<< "$o" || bad "validate: drawing line without drawing.json"
fi
[ $fail -eq 0 ] && { [ -n "${P57_SAMPLE:-}" ] && cp "$t/p/build/drawings/cup.svg" "$P57_SAMPLE"; echo "PASS: drawing_views"; }
exit $fail
