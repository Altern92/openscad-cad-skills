#!/usr/bin/env bash
# P48 (2026-11-29): slicer_oracle.py compares check_printability's overhang verdict with the support a slicer prints.
# A stub slicer (SLICER_BIN) writes result.json like Bambu Studio 02.09 does (sliced_plates[0].feature_type_times), so
# the comparison is tested without the app: round Ø4 hole (ours FAIL) + no support = STRICTER; round Ø12 + support =
# AGREE; plain cube (ours PASS) + support = MISSED, exit 3; no slicer = SKIP, exit 2. Real Bambu Studio 2026-11-29 (X1C,
# 0.20 Standard, PLA Basic, tree support 30 deg): Ø4 0 s, Ø8 54 s, Ø12 78 s of support, 45 deg teardrop Ø12 0 s.
set -uo pipefail
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
python3 - "$t" <<'PY'
import sys, json, os, numpy as np, trimesh
from shapely.geometry import Point
d = sys.argv[1]
for r in (2, 6):
    hole = trimesh.creation.extrude_polygon(Point(0, 0).buffer(r, resolution=32), 30)
    hole.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [1, 0, 0])); hole.apply_translation([0, 25, 0])
    trimesh.creation.box(bounds=[[-15, 0, -15], [15, 20, 15]]).difference(hole).export(f"{d}/round{2 * r}.stl")
trimesh.creation.box(bounds=[[0, 0, 0], [20, 20, 20]]).export(f"{d}/cube.stl")
# profile chain: leaf inherits base; the oracle must flatten it and switch support on
for kind, leaf in (("machine", "M"), ("process", "P"), ("filament", "F")):
    os.makedirs(f"{d}/prof/{kind}", exist_ok=True)
    json.dump({"from_base": "yes", "enable_support": "0"}, open(f"{d}/prof/{kind}/base.json", "w"))
    json.dump({"inherits": "base", "leaf": leaf}, open(f"{d}/prof/{kind}/{leaf}.json", "w"))
PY
cat > "$t/stub.sh" <<'S'
#!/usr/bin/env bash
out=""; settings=""; stl=""
while [ $# -gt 0 ]; do case "$1" in --outputdir) out=$2; shift;; --load-settings) settings=$2; shift;; --load-filaments|--slice) shift;; *) stl=$1;; esac; shift; done
cp "${settings#*;}" "$STUB_DIR/process_seen.json"
case "$(basename "$stl")" in round4.stl) s=0;; round12.stl) s=78.4;; cube.stl) s=20;; esac
printf '{"sliced_plates": [{"feature_type_times": {"Support": %s, "Outer wall": 10}}]}' "$s" > "$out/result.json"
S
chmod +x "$t/stub.sh"
O="$SCAD_MODELER_SCRIPTS/slicer_oracle.py"; fail=0
o=$(STUB_DIR="$t" SLICER_BIN="$t/stub.sh" SLICER_PROFILES="$t/prof" python3 "$O" "$t/round4.stl" "$t/round12.stl" --machine M --process P --filament F 2>&1); r=$?
[ "$r" -eq 0 ] || { echo "agree/stricter: expected exit 0, got $r: $o"; fail=1; }
grep -q "^STRICTER round4.stl: slicer support 0.0 s, check_printability FAILs an overhang" <<< "$o" || { echo "round4 not STRICTER: $o"; fail=1; }
grep -q "^AGREE    round12.stl: slicer support 78.4 s" <<< "$o" || { echo "round12 not AGREE: $o"; fail=1; }
python3 -c "import json,sys; d=json.load(open('$t/process_seen.json')); sys.exit(not (d.get('from_base')=='yes' and d.get('leaf')=='P' and d.get('enable_support')=='1'))" \
    || { echo "process profile not flattened with support on: $(cat "$t/process_seen.json")"; fail=1; }
o=$(STUB_DIR="$t" SLICER_BIN="$t/stub.sh" SLICER_PROFILES="$t/prof" python3 "$O" "$t/cube.stl" --machine M --process P --filament F 2>&1); r=$?
[ "$r" -eq 3 ] && grep -q "^MISSED   cube[.]stl: slicer support 20[.]0 s, check_printability no overhang FAIL -- Hint:" <<< "$o" || { echo "cube: expected MISSED exit 3 with a Hint, got $r: $o"; fail=1; }
o=$(SLICER_BIN="$t/none" python3 "$O" "$t/cube.stl" 2>&1); r=$?
[ "$r" -eq 2 ] && grep -q "^SKIP" <<< "$o" || { echo "no slicer: expected SKIP exit 2, got $r: $o"; fail=1; }
exit $fail
