#!/usr/bin/env bash
# P58: validate_scad.sh replays a per-part checker verdict (connectivity / dimensions / features / topology)
# only when verdict_cache.py's key is unchanged: the STL's sha256, the .scad and its include/use closure
# (the declarations), the checker code (every scripts/*.py), the checker's arguments and the interpreter.
# A stale verdict must never be replayed: each change below must rerun the checker.
set -uo pipefail
S="$SCAD_MODELER_SCRIPTS"; V="$S/validate_scad.sh"; VC="$S/verdict_cache.py"
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
P="$tmp/p"; mkdir -p "$P/parts"; cd "$P"
printf '// EXPECTED_BBOX: [10, 10, 5]\n// EXPECTED_THROUGH_HOLES: 0\nmodule a() cube([10, 10, 5]);\na();\n' > parts/a.scad
printf '// EXPECTED_BBOX: [8, 8, 4]\n// EXPECTED_THROUGH_HOLES: 0\nmodule b() cube([8, 8, 4]);\nb();\n' > parts/b.scad
printf 'MODE = is_undef(MODE) ? "assembly" : MODE;\nPART = is_undef(PART) ? "" : PART;\nuse <parts/a.scad>\nuse <parts/b.scad>\nif (MODE == "assembly" || PART == "a") a();\nif (MODE == "assembly" || PART == "b") translate([20, 0, 0]) b();\n' > assembly.scad
fail=0
run() { out=$(bash "$V" --all 2>&1); }
verdicts() { grep '^CHECK_RESULT' <<< "$out" | sort; }
reused() { grep -q "^VERDICT CACHED: $1 on build/$2.stl" <<< "$out"; }
expect() {   # expect <what> <checker> <part> <yes|no>
    if [ "$4" = yes ]; then reused "$2" "$3" || { echo "$1: $2 on $3 reran, expected reuse" >&2; fail=1; }
    else reused "$2" "$3" && { echo "$1: STALE $2 verdict on $3 replayed" >&2; fail=1; }; fi
}
run; v1=$(verdicts)
grep -q '^CHECK_RESULT dimensions=PASS' <<< "$out" || { echo "first run: dimensions not PASS: $(tail -20 <<< "$out")" >&2; exit 1; }
grep -q '^VERDICT CACHED:' <<< "$out" && { echo "first run replayed a verdict from an empty cache" >&2; fail=1; }
# 1. nothing changed: every per-part verdict replayed, the same CHECK_RESULT lines
run
line=$(grep -oE "checks: [0-9]+ of [0-9]+ per-part verdicts reused from cache" <<< "$out")
k=$(awk '{print $2}' <<< "$line"); n=$(awk '{print $4}' <<< "$line")
[ -n "$n" ] && [ "$n" -ge 6 ] && [ "$k" = "$n" ] || { echo "unchanged rerun: '$line', want all of >= 6 reused" >&2; fail=1; }
for c in check_connectivity.py check_dimensions.py check_topology.py; do expect unchanged $c a yes; done
[ "$(verdicts)" = "$v1" ] || { echo "replayed verdicts differ from the first run:" >&2; diff <(echo "$v1") <(verdicts) >&2; fail=1; }
# 2. a declaration changed, geometry not (same STL bytes): a's checkers rerun and see it, b stays replayed
sed -i '' 's/EXPECTED_BBOX: \[10, 10, 5\]/EXPECTED_BBOX: [10, 10, 6]/' parts/a.scad
run; expect "declaration edit" check_dimensions.py a no; expect "declaration edit" check_dimensions.py b yes
grep -q '^CHECK_RESULT dimensions=FAIL' <<< "$out" || { echo "declaration edit: declared z 6 vs 5 not seen (stale PASS?)" >&2; fail=1; }
sed -i '' 's/EXPECTED_BBOX: \[10, 10, 6\]/EXPECTED_BBOX: [10, 10, 5]/' parts/a.scad; run
# 3. SCAD_NO_CACHE=1 replays nothing and gives the same verdicts
out=$(SCAD_NO_CACHE=1 bash "$V" --all 2>&1)
grep -q '^VERDICT CACHED:' <<< "$out" && { echo "SCAD_NO_CACHE=1 still replayed a verdict" >&2; fail=1; }
[ "$(verdicts)" = "$v1" ] || { echo "SCAD_NO_CACHE=1 verdicts differ from the first run" >&2; fail=1; }
# direct: verdict_cache.py CHECKER ARGS on a copy of a's STL
mkdir -p "$tmp/d"; cp build/a.stl "$tmp/d/x.stl"
dv() { o=$(python3 "${2:-$VC}" "${3:-$S}/check_dimensions.py" --stl "$tmp/d/x.stl" --scad parts/a.scad "${@:4}" 2>&1); c=$?; }
hit() { grep -q '^VERDICT CACHED:' <<< "$o"; }
dv; dv x; hit || { echo "direct: unchanged second call not replayed" >&2; fail=1; }
# 4. geometry changed (same .scad): rerun, and the new size is seen
cp build/b.stl "$tmp/d/x.stl"
dv; hit && { echo "geometry edit: STALE verdict replayed for changed STL bytes" >&2; fail=1; }
[ "$c" -ne 0 ] || { echo "geometry edit: 8x8x4 STL vs declared 10x10x5 passed" >&2; fail=1; }
cp build/a.stl "$tmp/d/x.stl"; dv
# 5. checker code changed: an identical copy of scripts/ replays, the copy with an edited checker or helper reruns
cp -RL "$S" "$tmp/s"
dv x "$tmp/s/verdict_cache.py" "$tmp/s"; hit || { echo "identical scripts copy: not replayed (path in key?)" >&2; fail=1; }
echo "# edited" >> "$tmp/s/check_dimensions.py"
dv x "$tmp/s/verdict_cache.py" "$tmp/s"; hit && { echo "checker edit: STALE verdict replayed" >&2; fail=1; }
dv x "$tmp/s/verdict_cache.py" "$tmp/s"; echo "# edited" >> "$tmp/s/markers.py"
dv x "$tmp/s/verdict_cache.py" "$tmp/s"; hit && { echo "helper module edit: STALE verdict replayed" >&2; fail=1; }
# 6. checker arguments changed: rerun
dv; dv x "$VC" "$S" --abs-tol 0.5; hit && { echo "args edit: STALE verdict replayed for --abs-tol 0.5" >&2; fail=1; }
# 7. SCAD_NO_CACHE=1 on the direct call
dv; o=$(SCAD_NO_CACHE=1 python3 "$VC" "$S/check_dimensions.py" --stl "$tmp/d/x.stl" --scad parts/a.scad 2>&1)
hit && { echo "direct SCAD_NO_CACHE=1 replayed" >&2; fail=1; }
# 8. interpreter changed (SCAD_PYTHON is part of the key): rerun
dv; o=$(SCAD_PYTHON="$(command -v python3)" python3 "$VC" "$S/check_dimensions.py" --stl "$tmp/d/x.stl" --scad parts/a.scad 2>&1)
hit && { echo "SCAD_PYTHON change: STALE verdict replayed" >&2; fail=1; }
exit $fail
