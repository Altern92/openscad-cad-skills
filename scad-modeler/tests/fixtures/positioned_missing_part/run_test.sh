#!/usr/bin/env bash
# A12 (audit 2026-12-01). A part whose positioned render failed or came out empty was dropped silently
# and collisions ran on the remaining STLs: collisions=PASS with part c (overlapping a and b) never seen.
set -uo pipefail
V="$SCAD_MODELER_SCRIPTS/validate_scad.sh"
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export SCAD_RECEIPT_KEY="$tmp/receipt.key"
P="$tmp/p"; mkdir -p "$P/parts"; cd "$P"
for n in a b c; do
    printf '// EXPECTED_BBOX: [10, 10, 10]\n// EXPECTED_THROUGH_HOLES: 0\nmodule %s() cube(10);\n%s();\n' $n $n > parts/$n.scad
done
echo '{"contacts":[{"pair":["a","b"],"why":"face contact"},{"pair":["b","c"],"why":"face contact"}]}' > joints.json
asm() {  # $1 = body of c's PART branch
cat > assembly.scad <<S
use <parts/a.scad>
use <parts/b.scad>
use <parts/c.scad>
MODE = is_undef(MODE) ? "assembly" : MODE;
PART = is_undef(PART) ? "" : PART;
if (MODE=="assembly") { a(); translate([10,0,0]) b(); translate([20,0,0]) c(); }
else if (PART=="a") a(); else if (PART=="b") translate([10,0,0]) b();
else if (PART=="c") { $1 }
S
}
fail=0
res() { grep -o "CHECK_RESULT $1=[A-Z]*" <<< "$2" | head -1; }
# positive: every part renders positioned -> collisions run and PASS
asm 'translate([20,0,0]) c();'
out=$(bash "$V" --all 2>&1)
[ "$(res collisions "$out")" = "CHECK_RESULT collisions=PASS" ] \
    || { echo "A12: complete project not PASS: $(grep -E 'collisions|positioned' <<< "$out" | head -5)" >&2; fail=1; }
# negative: c's positioned branch is empty -> INCONCLUSIVE naming c, never PASS
asm ''
out=$(bash "$V" --all 2>&1)
[ "$(res collisions "$out")" = "CHECK_RESULT collisions=INCONCLUSIVE" ] && grep -q <<< "$out" 'positioned render failed or was empty for: c ' \
    || { echo "A12: missing part c not reported: $(grep -E 'collisions|positioned' <<< "$out" | head -5)" >&2; fail=1; }
grep -q '"inconclusive":0' build/.validation_state.json && { echo "A12: receipt counts no inconclusive gate" >&2; fail=1; }
[ $fail -eq 0 ] && echo "PASS: positioned_missing_part"
exit $fail
