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

# 5. Windows BOM is accepted; a duplicate key and non-finite value are diagnosed.
printf '\357\273\277{"mass_g": 939.5}\n' > "$tmp/$id/answer.json"
echo "$good" > "$tmp/$id/parts/x.scad"
check "BOM" "^PASS $id: 2/2 answers"
echo '{"mass_g": 1, "mass_g": 939.5}' > "$tmp/$id/answer.json"
check "duplicate key" "^FAIL $id: 0/2 answers" "duplicate JSON key"
echo '{"mass_g": 1e309}' > "$tmp/$id/answer.json"
check "overflow to infinity" "^FAIL $id: 0/2 answers" "not finite"

# 6. A stub exposes successful exit with no STL and failed child starts without a real timeout.
python3 - "$here" <<'PY' || fail=1
import contextlib
import io
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0, sys.argv[1])
from agent_eval import render
from score import renders, tasks
sys.path.insert(0, str(Path(sys.argv[1]) / "cswa-codex-repeats-2026-12-01"))
from gear_pair import section

with tempfile.TemporaryDirectory() as work:
    root = Path(work)
    task_dirs = [root / t["id"] for t in tasks if t.get("mass_gate")][:2]
    for folder in task_dirs:
        folder.mkdir()
        (folder / "main.scad").write_text("cube(1);", encoding="utf-8")
        (folder / "answer.json").write_text('{"mass_g": 939.5}', encoding="utf-8")

    stale = task_dirs[0] / "old.stl"
    stale.write_bytes(b"old")
    (task_dirs[0] / "_grade_main.stl").write_bytes(b"old")
    with patch.dict(os.environ, {"OPENSCAD": "stub"}), patch.object(
        subprocess, "run", return_value=subprocess.CompletedProcess([], 0)
    ):
        assert renders(str(task_dirs[0])) == (False, "export produced no nonempty STL")
        assert not render(str(task_dirs[0]), "main.scad", str(stale))
        try:
            section(task_dirs[0], "main")
        except ValueError as exc:
            assert "no nonempty STL" in str(exc), exc
        else:
            raise AssertionError("gear grader reused the stale export")

    scorer = Path(sys.argv[1]) / "score.py"
    for failure, reason in ((subprocess.TimeoutExpired("openscad", 2), "timeout after 2s"),
                            (FileNotFoundError("openscad missing"), "openscad missing")):
        report = io.StringIO()
        with patch.object(sys, "argv", ["score.py", str(root)]), patch.object(
            subprocess, "run", side_effect=[failure, subprocess.CompletedProcess([], 1)]
        ), contextlib.redirect_stdout(report):
            runpy.run_path(str(scorer), run_name="__main__")
        summary = report.getvalue()
        assert f"FAIL {task_dirs[0].name}: 0/2 answers" in summary, summary
        assert reason in summary, summary
        assert f" {task_dirs[1].name}:" in summary, summary
PY

[ $fail = 0 ] && echo "test_score: fresh export and answer checks OK"
exit $fail
