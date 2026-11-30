#!/usr/bin/env bash
# P50 (2026-11-30) check_step.py verdict logic, WITHOUT the STEP venv: SCAD_STEP_VENV points at a fake venv whose
# bin/python answers `step_part.py inspect` from answer.json (the real re-import: fixture step_parts). STL = a
# 10 mm cube (volume 1000). Proves: a matching STEP passes; 0 solids / 0 faces (the spike's silent STL -> STEP
# route) FAILs with a Hint; a volume off by more than area x TOL (600 x 0.01 = 6.0) FAILs, inside it passes;
# a STEP that does not re-import FAILs; no venv SKIPs (exit 2); a missing file is a usage error (exit 4).
set -uo pipefail
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
C="$SCAD_MODELER_SCRIPTS/check_step.py"
mkdir -p "$t/venv/bin"
python3 -c "import trimesh; trimesh.creation.box(extents=[10, 10, 10]).export('$t/x.stl')" || exit 1
printf 'ISO-10303-21;\n' > "$t/x.step"
cat > "$t/venv/bin/python" <<S
#!/bin/sh
[ -f "$t/rc" ] && { echo "cannot read: not a STEP" >&2; exit 3; }
cat "$t/answer.json"
S
chmod +x "$t/venv/bin/python"
ans() { rm -f "$t/rc"; printf '{"solids": %s, "faces": %s, "volume": %s, "area": 600.0}\n' "$1" "$2" "$3" > "$t/answer.json"; }
run() { o=$(SCAD_STEP_VENV="${V:-$t/venv}" python3 "$C" --step "${STEP:-$t/x.step}" --stl "$t/x.stl" 2>&1); r=$?; }
expect() {  # exit, strings...
    local want=$1; shift
    [ "$r" -eq "$want" ] || { echo "[$label] expected exit $want, got $r"; echo "$o"; exit 1; }
    for w in "$@"; do grep -qF -- "$w" <<< "$o" || { echo "[$label] missing: $w"; echo "$o"; exit 1; }; done
}
label=ok; ans 1 6 1000.0; run
expect 0 "OK   step x.step: 1 solid(s), 6 faces, B-rep volume 1000.000 mm^3, STL volume 1000.000 mm^3" "bound 6.001 = area 600.0 x 0.01 mm"
label=zero_faces; ans 0 0 0; run
expect 3 "FAIL step x.step: re-imported STEP has 0 solid(s) and 0 face(s) -- Hint:" "import_stl"
label=faces_no_solid; ans 0 6 0; run
expect 3 "has 0 solid(s) and 6 face(s)"
label=inside_bound; ans 1 6 1005.0; run
expect 0 "|diff| 5.000"
label=over_bound; ans 1 6 1007.0; run
expect 3 "FAIL step x.step:" "|diff| 7.000, bound 6.001" "Hint: the STEP and the STL are not the same shape"
label=under; ans 1 6 900.0; run
expect 3 "|diff| 100.000"
label=no_reimport; ans 1 6 1000.0; touch "$t/rc"; run
expect 3 "FAIL step x.step: the STEP does not re-import" "Hint:"
label=no_venv; ans 1 6 1000.0; V="$t/none" run
expect 2 "SKIP step: no STEP venv" "setup_env.sh --step"
label=missing_file; STEP="$t/nope.step" run
expect 4 "no file"
exit 0
