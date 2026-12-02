#!/usr/bin/env bash
# P41 rest (2026-11-30): bolt protrusion past its nut >= 2 pitches (Bethune sec 6-11; Engineers Edge "two full threads
# should protrude above the face of the nut"; NAVEDTRA 14014 "at least two full threads"). M10 (P 1.5) through a
# 20 mm stack, nut 8 high: 30 long sticks out 2.0 < 3.0 -> FAIL with Hint; 35 long (7.0) -> OK; nut_at without
# nut_h -> exit 4 (bad input); a fastener without nut_at is not checked (old fasteners.json files keep working).
set -uo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
run() { rm -f "$t"/*.stl; python3 "$here/make.py" "$t" "$@" || exit 1
        o=$(python3 "$SCAD_MODELER_SCRIPTS/check_fasteners.py" --fasteners "$t/f.json" "$t"/*.stl 2>&1); r=$?; }
run 30; [ "$r" -eq 3 ] || { echo "30 long: expected exit 3, got $r"; echo "$o"; exit 1; }
awk '
    /^FAIL / { bolt = $0 == "FAIL M10x30 bolt" }
    bolt && /bolt sticks out 2[.]0 mm past the nut < 2P = 3[.]0 mm.*Hint: use a bolt at least 31 mm long/ { found = 1 }
    END { exit !found }
' <<< "$o" || { echo "30 long: missing protrusion FAIL"; echo "$o"; exit 1; }
run 35; [ "$r" -eq 0 ] || { echo "35 long: expected exit 0, got $r"; echo "$o"; exit 1; }
echo "$o" | grep -q "past the nut" && { echo "35 long: unexpected protrusion message"; echo "$o"; exit 1; }
run 30 none; [ "$r" -eq 4 ] || { echo "nut_at without nut_h: expected exit 4, got $r"; echo "$o"; exit 1; }
python3 - "$t/f.json" <<'PY'
import json, sys; f = json.load(open(sys.argv[1])); [x.pop("nut_at") for x in f]; json.dump(f, open(sys.argv[1], "w"))
PY
o=$(python3 "$SCAD_MODELER_SCRIPTS/check_fasteners.py" --fasteners "$t/f.json" "$t"/*.stl 2>&1); r=$?
[ "$r" -eq 0 ] || { echo "no nut_at: expected exit 0 (not checked), got $r"; echo "$o"; exit 1; }
exit 0
