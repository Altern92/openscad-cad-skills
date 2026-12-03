#!/usr/bin/env bash
# P70: gate commands and approval keys must work when the project path contains spaces.
set -euo pipefail
python3 - "$SCAD_MODELER_SCRIPTS" <<'PY'
import json
from pathlib import Path
import sys
import tempfile

scripts = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(scripts))
import check_limits
from check_rules import run_gate

with tempfile.TemporaryDirectory(prefix="scad project ") as directory:
    project = Path(directory)
    source = project / "parts" / "part with spaces.scad"
    source.parent.mkdir()
    source.write_text("// NO_RETENTION: standalone fixture\ncube(4);\n", encoding="utf-8")
    rc, output, _ = run_gate(r"printf '%s\n' {project_dir}/parts/*.scad", directory, str(scripts.parent))
    if rc or output.strip() != source.as_posix():
        sys.exit(f"gate did not expand the spaced path: exit {rc}: {output.strip()}")

    rc, output, _ = run_gate(r"""printf '%s\n' "{project_dir}/parts/part with spaces.scad" """,
                             directory, str(scripts.parent))
    if rc or output.strip() != source.as_posix():
        sys.exit(f"gate did not keep a custom quoted path: exit {rc}: {output.strip()}")

    keys = [r"parts\part with spaces.scad NO_RETENTION", "parts/part with spaces.scad NO_RETENTION"]
    for key in keys:
        approval = {"schema": check_limits.SCHEMA, "quote": "fixture approval", "limits": {key: [1, "flag"]}}
        (project / "limits.lock").write_text(json.dumps(approval), encoding="utf-8")
        if check_limits.check(directory, brief=True):
            sys.exit(f"lock rejected valid approval: {key}")
PY

# Mutants target the pure path checks above. The real render is covered once by this fixture.
if [ -n "${SCAD_MUTANT_INNER:-}" ]; then exit 0; fi
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir "$tmp/part with spaces"
cd "$tmp/part with spaces"
printf 'width=4;\nassert(width > 0);\n' > params.scad
mkdir parts
cat > parts/sample.scad <<'SCAD'
include <../params.scad>
// EXPECTED_BBOX: [4, 4, 4]
// EXPECTED_THROUGH_HOLES: 0
// NO_RETENTION: gravity-stacked calibration blocks
// SENSITIVE_TO: width
module sample() { cube([width, width, width]); }
sample();
SCAD
cat > parts/mate.scad <<'SCAD'
// EXPECTED_BBOX: [3, 3, 3]
// EXPECTED_THROUGH_HOLES: 0
// NO_RETENTION: gravity-stacked calibration blocks
module mate() { cube(3); }
mate();
SCAD
cat > assembly.scad <<'SCAD'
include <params.scad>
use <parts/sample.scad>
use <parts/mate.scad>
MODE = is_undef(MODE) ? "assembly" : MODE;
PART = is_undef(PART) ? "" : PART;
if (MODE == "assembly" || PART == "sample") sample();
if (MODE == "assembly" || PART == "mate") translate([0, 0, 4]) mate();
SCAD
cat > behavior.json <<'JSON'
{
  "scad": "assembly.scad",
  "bodies": {
    "sample": {"render": [{"MODE": "part", "PART": "sample"}], "density": 1.27},
    "mate": {"render": [{"MODE": "part", "PART": "mate"}], "density": 1.27}
  },
  "joints": [{"a": "sample", "b": "mate", "max_gap": 0.05, "why": "the inset block rests on the large block"}]
}
JSON
cat > joints.json <<'JSON'
{"contacts": [{"pair": ["sample", "mate"], "joint_type": "resting",
               "expected_interference_mm": [0, 0.05], "derivation": "the small block rests on the large block"}]}
JSON
bash "$SCAD_MODELER_SCRIPTS/validate_scad.sh" --all > "$tmp/out" 2>&1 || { cat "$tmp/out"; exit 1; }
for gate in analytic_bounds sensitivity render connectivity behavior collisions; do
    grep -qx "CHECK_RESULT $gate=PASS" "$tmp/out" || { cat "$tmp/out"; exit 1; }
    echo "$gate=PASS"
done
test -s build/sample.stl
test -s build/mate.stl
test -s build/assembly.stl
