#!/usr/bin/env bash
# A11 (audit 2026-12-01). The receipt hashed params/layout/assembly/parts/*.scad in EVERY mode, so
# `validate_scad.sh parts/a.scad` recorded parts/b.scad (never checked, would FAIL) as validated and the
# stop gate let it through; the --all merge then refreshed b's hash in the --all receipt too.
set -uo pipefail
V="$SCAD_MODELER_SCRIPTS/validate_scad.sh"
H="$SCAD_MODELER_SCRIPTS/../hooks/scad_stop_gate.py"
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export SCAD_RECEIPT_KEY="$tmp/receipt.key"   # never sign with the user's key
P="$tmp/p"; mkdir -p "$P/parts"; cd "$P"
echo 'S = 10;' > params.scad
printf '// EXPECTED_BBOX: [10, 10, 10]\n// EXPECTED_THROUGH_HOLES: 0\n// NO_JOINT: single\ninclude <../params.scad>\ncube(S);\n' > parts/a.scad
printf '// EXPECTED_BBOX: [10, 10, 10]\n// EXPECTED_THROUGH_HOLES: 0\n// NO_JOINT: single\ncube(50);\n' > parts/b.scad
fail=0
src() { python3 -c 'import json,sys; print(" ".join(sorted(json.load(open("build/.validation_state.json"))["sources"])))'; }
ok() {  # the stop gate's own test: is this file's current content in the receipt?
    python3 -c 'import os,sys; sys.path.insert(0, os.path.dirname(sys.argv[1])); import scad_stop_gate as g
sys.exit(0 if g.validated(os.path.realpath(sys.argv[2])) else 3)' "$H" "$1"
}
# single-file run: only a.scad and the params.scad it includes are recorded
bash "$V" parts/a.scad >/dev/null 2>&1
[ "$(src)" = "params.scad parts/a.scad" ] || { echo "A11: single run recorded: $(src)" >&2; fail=1; }
ok parts/a.scad || { echo "A11: checked a.scad not validated" >&2; fail=1; }
ok parts/b.scad && { echo "A11: unchecked b.scad counted as validated" >&2; fail=1; }
# --all records every part (positive: b IS validated by an --all run)
rm -rf build; bash "$V" --all >/dev/null 2>&1
ok parts/b.scad || { echo "A11: --all did not record b.scad: $(src)" >&2; fail=1; }
# b changes after --all; a later single run on a must not refresh b's hash, and keeps the --all receipt
echo 'cube(60);' >> parts/b.scad
bash "$V" parts/a.scad >/dev/null 2>&1
ok parts/b.scad && { echo "A11: changed b.scad re-validated by a single run on a.scad" >&2; fail=1; }
ok parts/a.scad || { echo "A11: a.scad lost after single run on top of --all" >&2; fail=1; }
grep -q '"mode":"--all"' build/.validation_state.json || { echo "A11: --all receipt overwritten" >&2; fail=1; }
[ $fail -eq 0 ] && echo "PASS: validation_record_scope"
exit $fail
