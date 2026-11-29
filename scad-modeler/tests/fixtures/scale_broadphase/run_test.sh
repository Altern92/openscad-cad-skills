#!/usr/bin/env bash
# P58: the AABB broad phase in check_collisions.py must not change a verdict, and must cull.
# Synthetic 40-part assembly (tests/tools/synth_assembly.py) with planted pairs: 2 overlapping,
# 2 touching (0.03 mm), 2 near-miss (0.15 mm), 2 just clear (0.25 mm, must stay silent).
# The expected lines below are the output of the pre-broad-phase checker (all 1126 clear pairs
# distance-tested). The pairs counter proves culling happened (a removed broad phase tests all 1126).
set -uo pipefail
t=$(mktemp -d)
trap 'rm -rf "$t"' EXIT
python3 ../../tools/synth_assembly.py "$t" 40 --sections 16 \
    --overlap 2 --touch 2 --near 2 --clear 2 || { echo "generator failed" >&2; exit 1; }
out=$(cd "$t" && python3 "$SCAD_MODELER_SCRIPTS/check_collisions.py" build/positioned/*.stl)
rc=$?
fail=0
[ "$rc" -eq 3 ] || { echo "expected exit 3, got $rc" >&2; fail=1; }
got=$(grep -E "^  - [A-Z ]+:|^  NEAR MISS:" <<< "$out" | sed -E 's/ -- .*//')
want="  NEAR MISS: near0_p008.stl <-> p008.stl gap 0.150 mm (<= 0.2 mm)
  NEAR MISS: near1_p010.stl <-> p010.stl gap 0.150 mm (<= 0.2 mm)
  - UNINTENDED INTERFERENCE: overlap0_p000.stl <-> p000.stl, penetration depth 1.000 mm
  - UNINTENDED INTERFERENCE: overlap1_p002.stl <-> p002.stl, penetration depth 1.000 mm
  - CANDIDATE INTENTIONAL TOUCH: p004.stl <-> touch0_p004.stl gap 0.030 mm
  - CANDIDATE INTENTIONAL TOUCH: p006.stl <-> touch1_p006.stl gap 0.030 mm"
if [ "$got" != "$want" ]; then
    echo "verdict lines differ from the exhaustive (pre-broad-phase) run:" >&2
    diff <(echo "$want") <(echo "$got") >&2
    fail=1
fi
pairs=$(grep -E "^  pairs: [0-9]+ of [0-9]+ " <<< "$out")
k=$(awk '{print $2}' <<< "$pairs"); m=$(awk '{print $4}' <<< "$pairs")
if [ -z "$pairs" ] || [ "$m" -ne 1126 ] || [ "$k" -gt 20 ]; then
    echo "expected 'pairs: K of 1126' with K <= 20 (broad phase culling), got: '$pairs'" >&2
    fail=1
fi
[ "$fail" -eq 0 ] || { echo "$out" | cut -c1-160 >&2; exit 1; }
exit 0
