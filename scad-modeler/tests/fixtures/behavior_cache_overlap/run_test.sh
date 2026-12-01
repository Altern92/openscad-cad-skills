#!/usr/bin/env bash
# Audit A10 + A14 (2026-12-01) on check_behavior.py.
# A10: the pose-render cache key followed only relative includes (a body.scad on OPENSCADPATH edited
#      cube(10) -> cube(5) kept the stale STL) and SCAD_NO_CACHE was never read.
# A14: joint pairs were exempt from the overlap test, so two jointed bodies could interpenetrate 500 mm3
#      after motion and HOLDS/MOVES still passed. Now max_overlap_mm3 (default 0.01, larger needs derivation).
set -uo pipefail
B="$SCAD_MODELER_SCRIPTS/check_behavior.py"
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT; cd "$tmp"
fail=0
run() { out=$(python3 "$B" --project-dir "$1" 2>&1); rc=$?; }
want() {   # name rc text...
    local n=$1 r=$2; shift 2
    [ "$rc" -eq "$r" ] || { echo "$n: exit $rc, want $r: $out" >&2; fail=1; return; }
    for t in "$@"; do grep -qF -- "$t" <<< "$out" || { echo "$n: missing '$t': $out" >&2; fail=1; }; done
}

# --- A10: library file reached via OPENSCADPATH is part of the key; SCAD_NO_CACHE bypasses the cache
mkdir -p lib a10
export OPENSCADPATH="$tmp/lib"
cat > a10/assembly.scad <<'S'
use <body.scad>
PART = is_undef(PART) ? "" : PART;
if (PART == "a") body();
if (PART == "b") translate([10, 0, 0]) cube(10);
S
echo '{"bodies": {"a": {"render": [{"PART": "a"}]}, "b": {"render": [{"PART": "b"}]}}, "joints": [{"a": "a", "b": "b", "max_gap": 0.1, "why": "side by side"}]}' > a10/behavior.json
echo 'module body() cube(10);' > lib/body.scad
run a10; want "A10 baseline (touching)" 0 "HOLDS: PASS"
echo 'module body() cube(5);' > lib/body.scad
run a10; want "A10 library edited to cube(5): stale cached render" 3 "gap 5.00 mm > max_gap"
echo 'module body() cube(10);' > lib/body.scad
run a10; want "A10 restored" 0 "HOLDS: PASS"
# poison every cached render: reused = FAIL, so the cache really is read ...
i=0; for f in a10/build/behavior/*.stl; do i=$((i + 1))
    python3 -c "import trimesh, sys; m = trimesh.creation.box(extents=[1, 1, 1]); m.apply_translation([500 * int(sys.argv[2]), 0, 0]); m.export(sys.argv[1])" "$f" "$i"
done
run a10; want "A10 poisoned cache is read (sanity)" 3 "max_gap"
# ... and SCAD_NO_CACHE must not read it
out=$(SCAD_NO_CACHE=1 python3 "$B" --project-dir a10 2>&1); rc=$?
want "A10 SCAD_NO_CACHE=1 reused the cache" 0 "HOLDS: PASS"
unset OPENSCADPATH

# --- A14: jointed bodies may touch, not interpenetrate, unless a press fit is declared with a derivation
mkdir a14
cat > a14/assembly.scad <<'S'
PART = is_undef(PART) ? "" : PART;
P = is_undef(P) ? 0 : P;
if (PART == "a") cube(10);
if (PART == "b") translate([10 - P, 0, 0]) cube(10);
S
beh() { echo "{\"poses\": {\"P\": $1}, \"bodies\": {\"a\": {\"render\": [{\"PART\": \"a\"}], \"static\": true}, \"b\": {\"render\": [{\"PART\": \"b\"}]}}, \"joints\": [{\"a\": \"a\", \"b\": \"b\", \"max_gap\": 0.1, \"why\": \"slide contact\"$2}]}" > a14/behavior.json; }
beh "[0]" ""
run a14; want "A14 touching joint" 0 "MOVES: PASS" "HOLDS: PASS"
beh "[0, 5]" ""
run a14; want "A14 joint interpenetrates 500 mm3 at P=5" 3 "a <-> b (joint): interpenetrate 500.00 mm3 > max_overlap_mm3 0.01 at P=5" "MOVES: FAIL"
beh "[0, 5]" ', "max_overlap_mm3": 600, "derivation": "fixture: declared 5 mm press"'
run a14; want "A14 declared press fit" 0 "MOVES: PASS"
beh "[0, 5]" ', "max_overlap_mm3": 400, "derivation": "fixture: too small"'
run a14; want "A14 declared limit below the overlap" 3 "interpenetrate 500.00 mm3 > max_overlap_mm3 400"
beh "[0, 5]" ', "max_overlap_mm3": 600'
run a14; want "A14 press fit without derivation" 4 "needs a non-empty \"derivation\""
exit $fail
