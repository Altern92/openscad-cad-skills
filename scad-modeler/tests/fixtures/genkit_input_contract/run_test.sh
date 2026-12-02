#!/usr/bin/env bash
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
python_cmd=$(bash "$SCAD_MODELER_SCRIPTS/resolve_python.sh" --print)
"$python_cmd" - "$here/../../genkit/test_input_contract.py" "$SCAD_MODELER_SCRIPTS/../gen/emit_part.py" <<'PY'
import os
import runpy
import sys

test, emitter = sys.argv[1:]
os.environ["GENKIT_TEST_EMITTER"] = emitter
case = runpy.run_path(test)["InputContractTest"]()
try:
    case.test_project_moves_without_source_kit()
except AssertionError as exc:
    if "Can't find include file" not in str(exc):
        raise
    sys.exit(str(exc))
print("PASS: standalone and composite models render after moving the project")
PY
