#!/usr/bin/env bash
# The tool records standalone Python and nested Bash checkers, then detects an altered oracle.
set -euo pipefail
[ -z "${SCAD_PARITY_SESSION:-}" ] || { echo "SKIP: parity_selfcheck is verified separately from corpus capture"; exit 0; }
parity="$(cd "$(dirname "$0")/../../../../parity" && pwd)"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
repo="$tmp/fixture repo"
make_case="$repo/scad-modeler/scripts"
mkdir -p "$make_case"
cat > "$make_case/check_fixture.py" <<'PY'
from pathlib import Path
import os
import subprocess
import sys
assert "BACKEND" not in os.environ
assert Path(sys.argv[1]).read_text() == "test mesh\n"
assert Path(os.environ["SCAD_SELFTEST_PATH"]).read_text() == "test mesh\n"
subprocess.run([sys.executable, "-c", "pass"], cwd=sys.argv[2], check=True)
state = Path(sys.argv[2]) / "state.txt"
mass = state.read_text().strip() if state.is_file() else "3.40"
print(f"FAIL: clearance 0.125 mm, overlap 2.45 mm3, mass {mass} g, inertia 4.5e-6 kg*m2")
print("CHECK_RESULT geometry=FAIL")
sys.exit(3)
PY
cat > "$make_case/validate_scad.sh" <<'SH'
mkdir -p "$TMPDIR/parity-shim-probe" || exit 5
"$SCAD_PYTHON" scad-modeler/scripts/check_fixture.py "$@"
SH
cat > "$repo/suite.sh" <<'SH'
printf 'test mesh\n' > 'input mesh.stl'
export SCAD_SELFTEST_PATH="$PWD/input mesh.stl"
empty_project=$(mktemp -d)
"$SCAD_PYTHON" scad-modeler/scripts/check_fixture.py "$SCAD_SELFTEST_PATH" "$empty_project"
test "$?" -eq 3 || exit 1
printf '4.40\n' > "$empty_project/state.txt"
bash scad-modeler/scripts/validate_scad.sh 'input mesh.stl' "$empty_project"
test "$?" -eq 3 || exit 1
SH
unset BACKEND
python3 - "$parity" <<'PY'
import os
import sys
sys.path.insert(0, sys.argv[1])
from common import Paths
if os.name == "nt":
    long = "C:/Users/runneradmin/AppData/Local/Temp/scad-parity-record-probe/work"
    short = "C:/Users/RUNNER~1/AppData/Local/Temp/scad-parity-record-probe/work"
    paths = Paths({"work": long}, {"work": [short]})
    sample = short.replace("/AppData/", r"\AppData/") + r"/tmp.esXzXnktJ3\s0"
    assert paths.encode(sample) == "@/work/tmp.esXzXnktJ3/s0"
    assert paths.encode("--project-dir=" + sample) == "--project-dir=@/work/tmp.esXzXnktJ3/s0"
    assert paths.encode(short + "-other/x") == short + "-other/x"
PY
OPENSCADPATH="" python3 "$parity/record.py" --repo "$repo" --suite suite.sh --output "$tmp/recording" || { cat "$tmp/recording/suite.log"; exit 1; }
BACKEND=unexpected-replay-backend python3 "$parity/replay.py" --impl python --repo "$repo" --corpus "$tmp/recording" --report "$tmp/match.json" || { cat "$tmp/match.json"; exit 1; }
python3 - "$tmp/recording/records.jsonl" "$tmp/mutated.jsonl" "$tmp/match.json" <<'PY'
from pathlib import Path
import json
import sys
source, changed, report = map(Path, sys.argv[1:])
rows = [json.loads(line) for line in source.read_text(encoding="utf-8").splitlines()]
assert len(rows) == 3 and {row["checker"] for row in rows} == {"check_fixture.py", "validate_scad.sh"}
assert json.loads(report.read_text())["totals"] == {"match": 3, "mismatch": 0, "not_ported": 0, "env_skip": 0, "error": 0}
assert all(row["env"]["SCAD_SELFTEST_PATH"] == "@/repo/input mesh.stl" for row in rows)
assert rows[0]["argv"][0] == "@/repo/input mesh.stl"
assert rows[0]["argv"][1].startswith("@/work/")
project = rows[0]["argv"][1][2:]
assert all(project in row["directories"] for row in rows)
assert project + "/state.txt" not in rows[0]["inputs"]
assert all(project + "/state.txt" in row["inputs"] for row in rows[1:])
assert all(row["numbers"][2] == {"unit": "g", "value": 4.4} for row in rows[1:])
assert rows[0]["numbers"] == [{"unit": unit, "value": value}
    for unit, value in [("mm", .125), ("mm3", 2.45), ("g", 3.4), ("kg*m2", 4.5e-6)]]
assert rows[0]["exit_code"] == 3
rows[0]["exit_code"] = 0
changed.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
PY
if python3 "$parity/replay.py" --impl python --repo "$repo" --corpus "$tmp/recording" \
    --records "$tmp/mutated.jsonl" --report "$tmp/mismatch.json"; then
    echo "Expected mutated exit code to produce a mismatch" >&2
    exit 1
fi
python3 "$parity/replay.py" --impl rust --repo "$repo" --corpus "$tmp/recording" --report "$tmp/rust.json"
python3 - "$tmp/mismatch.json" "$tmp/rust.json" <<'PY'
from pathlib import Path
import json
import sys
negative, missing = [json.loads(Path(p).read_text())["totals"] for p in sys.argv[1:]]
assert negative == {"match": 2, "mismatch": 1, "not_ported": 0, "env_skip": 0, "error": 0}, negative
assert missing == {"match": 0, "mismatch": 0, "not_ported": 3, "env_skip": 0, "error": 0}, missing
PY
