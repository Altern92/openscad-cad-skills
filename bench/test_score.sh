#!/usr/bin/env bash
# A21 regression test of score.py's model choice and answer.json checks (no model run). Needs openscad and the
# scad-modeler venv on PATH. Cases: a stale _score.stl from an earlier run must not pass a broken model;
# params.scad + parts/x.scad must score the part; an answer.json array or one with an extra key gets 0 and a note.
set -uo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
id=c1_cswa_toolblock_q3; fail=0
good='cube([100, 100, 11.89291]);'   # 118929 mm3 x 7.9 g/cm3 = 939.54 g, the published c1 mass
check() {  # $1 case name, $2... grep -E patterns the score output must each match
  out=$(python3 "$here/score.py" "$tmp" 2>&1); echo "$out" | grep -v '^SKIP'; local name=$1; shift
  for p in "$@"; do grep -qE "$p" <<< "$out" || { echo "test_score: $name: expected /$p/" >&2; fail=1; }; done
  rm -rf "${tmp:?}/$id"; mkdir -p "$tmp/$id/parts"; }
mkdir -p "$tmp/$id/parts"

# 1. stale correct-mass STL from an earlier run + a part that no longer compiles -> mass gate fails
echo "$good" > "$tmp/$id/good.scad"; openscad -o "$tmp/$id/_score.stl" --export-format binstl "$tmp/$id/good.scad" 2>/dev/null
rm "$tmp/$id/good.scad"; touch -t 202001010000 "$tmp/$id/_score.stl"
echo 'W = 10 // no semicolon' > "$tmp/$id/params.scad"; echo 'include <../params.scad> cube(W);' > "$tmp/$id/parts/block.scad"
echo '{"mass_g": 939.5}' > "$tmp/$id/answer.json"
check "stale STL + broken model" "^PART $id: 1/2 answers, renders=False"

# 2. params.scad + parts/x.scad, correct -> the part is scored, not params.scad
echo 'H = 11.89291;' > "$tmp/$id/params.scad"; echo 'include <../params.scad> cube([100, 100, H]);' > "$tmp/$id/parts/x.scad"
echo '{"mass_g": 939.5}' > "$tmp/$id/answer.json"
check "params.scad + parts/x.scad" "^PASS $id: 2/2 answers, renders=True"

# 3. answer.json is a JSON array -> 0 answer points and a note, no exception (no model: the gate fails too)
echo '[939.5]' > "$tmp/$id/answer.json"
check "JSON array" "^FAIL $id: 0/2 answers" "answer.json must be an object"

# 4. answer.json with an extra key -> 0 answer points and a note
echo '{"mass_g": 939.5, "volume_mm3": 1}' > "$tmp/$id/answer.json"
check "extra key" "^FAIL $id: 0/2 answers" "answer.json keys"

[ $fail = 0 ] && echo "test_score: all 4 cases OK"
exit $fail
