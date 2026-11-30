#!/usr/bin/env bash
# P37 self-test of the CSWA scoring (no model run): the reference tool_block.scad must PASS all four tasks
# through score.py's mass gate, and a copy with one wrong dimension (O14 hole drawn O16, +1.7 % mass) must FAIL
# even though its answer.json reports the published number. Needs openscad and the scad-modeler venv on PATH.
set -uo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
mk() {  # $1 task id, $2 A, $3 B, $4 C, $5 STEP, $6 published mass, $7 optional sed edit
  mkdir -p "$tmp/$1"
  sed -e "s/^A = 81; B = 57; C = 43; STEP = 1;/A = $2; B = $3; C = $4; STEP = $5;/" ${7:+-e "$7"} "$here/tool_block.scad" > "$tmp/$1/part.scad"
  echo "{\"mass_g\": $6}" > "$tmp/$1/answer.json"; }
mk c1_cswa_toolblock_q3 81 57 43 1 939.54
mk c2_cswa_toolblock_q4 84 59 45 2 1032.32
mk c3_cswa_toolblock_q5 86 58 44 3 628.18
mk c4_cswa_toolblock_q6 86 58 44 4 432.58
out=$(python3 "$here/../score.py" "$tmp"); echo "$out"
fail=0
for id in c1_cswa_toolblock_q3 c2_cswa_toolblock_q4 c3_cswa_toolblock_q5 c4_cswa_toolblock_q6; do
  grep -q "^PASS $id: 2/2" <<< "$out" || { echo "selftest: $id did not PASS" >&2; fail=1; }
done
rm -rf "$tmp"/c*; mk c1_cswa_toolblock_q3 81 57 43 1 939.54 's/cylinder(d = 14,/cylinder(d = 16,/'
out=$(python3 "$here/../score.py" "$tmp"); echo "$out"
grep -q "^PART c1_cswa_toolblock_q3: 1/2" <<< "$out" && grep -q "mass gate: FAIL" <<< "$out" \
  || { echo "selftest: the O16 hole was not caught by the mass gate" >&2; fail=1; }
exit $fail
