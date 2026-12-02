#!/usr/bin/env bash
# P50 (2026-11-30): a build123d part parts/<name>.py beside an OpenSCAD part, through validate_scad.sh.
# Without the STEP venv (always run, also in CI): the .py part is SKIPPED by name with "setup_env.sh --step",
#   render/step are INCONCLUSIVE (never PASS), a stale build/plate.stl is deleted, collisions are not PASS.
# With the venv (else this part prints SKIP and exits 0):
#   - the mixed project renders both, writes build/plate.step, step=PASS, the # EXPECTED_* comments of the .py
#     part are measured (dimensions/topology PASS), collisions run on both positioned parts (PASS at a 1 mm gap,
#     FAIL naming the pair when the block sinks into the plate), the joint graph counts the .py part, a wrong
#     # EXPECTED_BBOX FAILs;
#   - single-part mode finds parts/plate.py;
#   - a script without `result` is render=FAIL;
#   - the spike's silent failure, STL -> import_stl -> export_step (0 faces, no error), is step FAIL with a Hint.
set -uo pipefail
S="$SCAD_MODELER_SCRIPTS"; V="$S/validate_scad.sh"
SV="${SCAD_STEP_VENV:-$HOME/.local/share/scad-modeler/venv-step}"
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
P="$tmp/p"; mkdir -p "$P/parts" "$P/build"; cd "$P"
cat > layout.scad <<'L'
// origin: plate centre, bottom face; +Z up
LZ = is_undef(LZ) ? 6 : LZ;
LAYOUT = [
    ["plate", [0, 0, 0],  [0, 0, 0]],
    ["block", [-5, -5, LZ], [0, 0, 0]],
];
module at(n) { for (e = LAYOUT) if (e[0] == n) translate(e[1]) rotate(e[2]) children(); }
L
cat > assembly.scad <<'A'
include <layout.scad>
use <parts/block.scad>
MODE = is_undef(MODE) ? "assembly" : MODE;
PART = is_undef(PART) ? "" : PART;
module part_by_name(n) {
    if (n == "plate") import("build/plate.stl");   // a .py part enters the assembly as its built STL
    else if (n == "block") block();
    else assert(false, str("Unknown part: ", n));
}
if (MODE == "assembly") { for (e = LAYOUT) at(e[0]) part_by_name(e[0]); }
else if (MODE == "part") { at(PART) part_by_name(PART); }
A
printf '// EXPECTED_BBOX: [10, 10, 10]\n// EXPECTED_THROUGH_HOLES: 0\nmodule block(){cube([10,10,10]);}\nblock();\n' > parts/block.scad
cat > parts/plate.py <<'P'
# 60 x 40 x 5 plate, four 5.5 mm holes on a 50 x 30 grid
# EXPECTED_BBOX: [60, 40, 5]
# EXPECTED_THROUGH_HOLES: 4
from build123d import BuildPart, Box, GridLocations, Hole, Align

with BuildPart() as p:
    Box(60, 40, 5, align=(Align.CENTER, Align.CENTER, Align.MIN))
    with GridLocations(50, 30, 2, 2):
        Hole(2.75)
result = p
P
fail=0
res() { grep -o "CHECK_RESULT $1=[A-Z]*" <<< "$2" | head -1; }
want() {  # label check status output
    [ "$(res "$2" "$4")" = "CHECK_RESULT $2=$3" ] || { echo "[$1] expected $2=$3, got '$(res "$2" "$4")'" >&2; fail=1; }
}

# --- no venv (needs nothing) ---
echo stale > build/plate.stl
out=$(SCAD_STEP_VENV="$tmp/none" bash "$V" --all 2>&1)
grep -q <<< "$out" "SKIP: parts/plate.py is a build123d part and there is no STEP venv -- run setup_env.sh --step" \
    || { echo "[novenv] no SKIP naming parts/plate.py and setup_env.sh --step" >&2; fail=1; }
want novenv render INCONCLUSIVE "$out"; want novenv step INCONCLUSIVE "$out"
[ -e build/plate.stl ] && { echo "[novenv] stale build/plate.stl left for the checkers" >&2; fail=1; }
grep -q <<< "$out" "CHECK_RESULT collisions=PASS" && { echo "[novenv] collisions PASS without the .py part" >&2; fail=1; }

if [ ! -x "$SV/bin/python" ]; then
    echo "SKIP step_parts (venv subcases): no STEP venv at $SV -- run setup_env.sh --step"
    [ "$fail" -eq 0 ] && exit 0 || exit 1
fi

# --- mixed project, 1 mm gap ---
out=$(bash "$V" --all 2>&1)
for c in render step dimensions topology collisions; do want mixed "$c" PASS "$out"; done
[ -s build/plate.step ] || { echo "[mixed] no build/plate.step" >&2; fail=1; }
[ -s build/positioned/plate.stl ] && [ -s build/positioned/block.stl ] || { echo "[mixed] positioned STLs missing" >&2; fail=1; }
grep -q <<< "$out" "OK   step plate.step: 1 solid(s)" || { echo "[mixed] no check_step OK line" >&2; fail=1; }
# --- the block sinks 1 mm into the plate: collisions see both kernels' parts ---
sed -i.bak 's/? 6 : LZ/? 4 : LZ/' layout.scad
out=$(bash "$V" --all 2>&1)
want overlap collisions FAIL "$out"
grep -Eq <<< "$out" "(plate.*block|block.*plate)" || { echo "[overlap] collision output does not name plate and block" >&2; fail=1; }
# check_joint_graph.py counts the .py part (no joints.json here, so it is joined to nothing)
grep -q <<< "$out" "FAIL: joints, parts/plate.py is joined to nothing" || { echo "[overlap] joint graph did not count parts/plate.py" >&2; fail=1; }
mv layout.scad.bak layout.scad
# --- single-part mode resolves parts/plate.py ---
out=$(bash "$V" plate 2>&1)
want single step PASS "$out"; want single dimensions PASS "$out"
# --- a wrong declaration in a .py part is measured, not ignored ---
sed -i.bak 's/EXPECTED_BBOX: \[60, 40, 5\]/EXPECTED_BBOX: [60, 40, 6]/' parts/plate.py
out=$(bash "$V" plate 2>&1)
want wrong_bbox dimensions FAIL "$out"
mv parts/plate.py.bak parts/plate.py
# --- no `result` ---
printf '# EXPECTED_BBOX: [1, 1, 1]\n# EXPECTED_THROUGH_HOLES: 0\nfrom build123d import Box\nb = Box(1, 1, 1)\n' > parts/plate.py
out=$(bash "$V" --all 2>&1)
want no_result render FAIL "$out"
grep -q <<< "$out" "sets no top-level \`result\`" || { echo "[no_result] no hint about result" >&2; fail=1; }
# --- the spike's silent failure: STEP from an imported STL has 0 faces ---
"$SV/bin/python" - "$tmp" <<'Z' || { echo "[zero] could not build the 0-face STEP" >&2; fail=1; }
import sys
from build123d import Box, export_stl, export_step, import_stl
t = sys.argv[1]
export_stl(Box(10, 10, 10), f"{t}/cube.stl")
export_step(import_stl(f"{t}/cube.stl"), f"{t}/zero.step")
Z
out=$(python3 "$S/check_step.py" --step "$tmp/zero.step" --stl "$tmp/cube.stl" 2>&1); r=$?
[ "$r" -eq 3 ] && grep -q <<< "$out" "^FAIL step zero[.]step: re-imported STEP has 0 solid(s) and 0 face(s) -- Hint:" || { echo "[zero] expected exit 3 + Hint, got $r: $out" >&2; fail=1; }
exit $fail
