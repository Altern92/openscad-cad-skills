"""Re-run a checker under the scad-modeler interpreter when a dependency import fails.

validate_scad.sh and check_rules.py pick the interpreter via resolve_python.sh; a checker
run directly with the system python3 did not, and told the user to `pip install` into
the wrong Python although the venv existed (S-5, GenKit audit 2026-11-01). Same order as
resolve_python.sh: $SCAD_PYTHON, then $SCAD_VENV or the default mesh venv.
"""
import os
import sys

from toolchain import configured_mesh_python


def reexec():
    """Call from an ImportError guard. Returns only if there is nothing better to run."""
    py = configured_mesh_python()
    if not py or os.environ.get("SCAD_MESH_REEXEC") == "1":
        return
    os.environ["SCAD_MESH_REEXEC"] = "1"   # never loop if that interpreter lacks it too
    os.execv(py, [py] + sys.argv)
