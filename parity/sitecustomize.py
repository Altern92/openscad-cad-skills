"""Capture checker CLI invocations without rewriting the checker source."""
import json
import os
from pathlib import Path
import sys


def hook():
    session = os.environ.get("SCAD_PARITY_SESSION")
    if not session or os.environ.pop("SCAD_PARITY_SKIP_PYTHON", None):
        return
    filename = Path(sys.argv[0]).name
    if not (filename.startswith("check_") or filename in ("acceptance.py", "motion_sweep.py")):
        return
    config = json.loads(Path(session).read_text(encoding="utf-8"))
    if filename not in config["checkers"]:
        return
    from record import capture, hook_error
    try:
        code = capture("python", sys.argv)
    except Exception as exc:
        hook_error(exc)
        code = 125
    os._exit(code if code >= 0 else 128 - code)


hook()
