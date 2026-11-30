#!/usr/bin/env bash
# P58: validate_scad.sh skips a render whose inputs did not change (render_key.py: the .scad bytes, its
# include/use closure, the openscad arguments incl. -D, the OpenSCAD version). A stale STL must never be
# reused: each edit below (the part, an included file only, a -D value, the STL deleted) must re-render.
set -uo pipefail
V="$SCAD_MODELER_SCRIPTS/validate_scad.sh"
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
P="$tmp/p"; mkdir -p "$P/parts"; cd "$P"
printf 'W = 10;\n' > dims.scad
printf '// EXPECTED_BBOX: [10, 10, 5]\n// EXPECTED_THROUGH_HOLES: 0\ninclude <../dims.scad>\nmodule a() cube([W, 10, 5]);\na();\n' > parts/a.scad
printf '// EXPECTED_BBOX: [8, 8, 4]\n// EXPECTED_THROUGH_HOLES: 0\nmodule b() cube([8, 8, 4]);\nb();\n' > parts/b.scad
printf 'MODE = is_undef(MODE) ? "assembly" : MODE;\nPART = is_undef(PART) ? "" : PART;\nuse <parts/a.scad>\nuse <parts/b.scad>\nif (MODE == "assembly" || PART == "a") a();\nif (MODE == "assembly" || PART == "b") translate([20, 0, 0]) b();\n' > assembly.scad
fail=0
run() { out=$(bash "$V" --all 2>&1); }
summary() { grep -oE "render: [0-9]+ of [0-9]+ renders reused from cache" <<< "$out"; }
cached() { grep -q "^CACHED: build/$1" <<< "$out"; }
expect() {   # expect <what> <stl relative to build/> <yes|no>
    if [ "$3" = yes ]; then cached "$2" || { echo "$1: build/$2 was re-rendered, expected reuse" >&2; fail=1; }
    else cached "$2" && { echo "$1: STALE build/$2 reused" >&2; fail=1; }; fi
}
run
grep -q '^CHECK_RESULT render=PASS' <<< "$out" || { echo "first run did not render: $(tail -20 <<< "$out")" >&2; exit 1; }
grep -q '^CACHED:' <<< "$out" && { echo "first run reused something from an empty cache" >&2; fail=1; }
s1=$(summary); [ -n "$s1" ] || { echo "no 'render: K of N renders reused from cache' line" >&2; fail=1; }
run   # 1. nothing changed: every render reused
n=$(awk '{print $4}' <<< "$(summary)"); k=$(awk '{print $2}' <<< "$(summary)")
[ -n "$n" ] && [ "$n" -ge 5 ] && [ "$k" = "$n" ] || { echo "unchanged rerun: '$(summary)', want all of >= 5 reused" >&2; fail=1; }
grep -q '^CHECK_RESULT render=PASS' <<< "$out" && grep -q '^CHECK_RESULT dimensions=PASS' <<< "$out" \
    || { echo "cached run lost its verdicts" >&2; fail=1; }
# 2. edit the part: a and the positioned renders (assembly uses a) re-render, b stays cached
sed -i '' 's/cube(\[W, 10, 5\])/cube([W, 10, 6])/' parts/a.scad
run; expect "part edit" a.stl no; expect "part edit" positioned/a.stl no; expect "part edit" b.stl yes
grep -q "EXPECTED_BBOX\|dimensions=FAIL" <<< "$out" || { echo "edited part's new size (z 6 vs 5) not seen" >&2; fail=1; }
sed -i '' 's/cube(\[W, 10, 6\])/cube([W, 10, 5])/' parts/a.scad; run
# 3. edit only the included file
printf 'W = 12;\n' > dims.scad
run; expect "include edit" a.stl no; expect "include edit" b.stl yes
grep -q "dimensions=FAIL" <<< "$out" || { echo "include edit: W=12 vs declared 10 not seen" >&2; fail=1; }
printf 'W = 10;\n' > dims.scad; run
# 4. a -D value: render_key.py must key the arguments (validate passes no -D of its own to parts/, so
#    exercise the positioned render's -D PART through render_key.py directly)
k1=$(python3 "$SCAD_MODELER_SCRIPTS/render_key.py" key parts/a.scad -D 'PART="a"')
k2=$(python3 "$SCAD_MODELER_SCRIPTS/render_key.py" key parts/a.scad -D 'PART="b"')
[ -n "$k1" ] && [ "$k1" != "$k2" ] || { echo "-D change: key '$k1' vs '$k2' must differ" >&2; fail=1; }
# 5. delete an STL
rm build/b.stl
run; expect "deleted STL" b.stl no; [ -s build/b.stl ] || { echo "deleted STL not rebuilt" >&2; fail=1; }
# 6. an include that cannot be resolved: no key, always rendered
printf '// EXPECTED_BBOX: [8, 8, 4]\n// EXPECTED_THROUGH_HOLES: 0\nuse <nowhere_lib.scad>\nmodule b() cube([8, 8, 4]);\nb();\n' > parts/b.scad
run; run; expect "unresolved include" b.stl no
python3 "$SCAD_MODELER_SCRIPTS/render_key.py" key parts/b.scad >/dev/null 2>&1 && { echo "unresolved include got a key" >&2; fail=1; }
# 7. SCAD_NO_CACHE=1 forces every render
out=$(SCAD_NO_CACHE=1 bash "$V" --all 2>&1)
grep -q '^CACHED:' <<< "$out" && { echo "SCAD_NO_CACHE=1 still reused a render" >&2; fail=1; }
exit $fail
