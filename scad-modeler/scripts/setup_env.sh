#!/usr/bin/env bash
# Create the interpreter the env gate asks for (P1, 2026-11-01):
#   ~/.local/share/scad-modeler/venv  (override: SCAD_VENV=/path)
# Installs exactly what doctor.py checks, so the gate and this script can't
# disagree about the list. Safe to re-run: an already complete venv is left alone.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
V="${SCAD_VENV:-$HOME/.local/share/scad-modeler/venv}"
command -v uv >/dev/null || { echo "ERROR: uv not found. Install it: brew install uv (or https://docs.astral.sh/uv/)" >&2; exit 1; }

# P51: `--fea` makes the optional FEA venv for check_fea.py (~200 MB; override SCAD_FEA_VENV=/path). Separate
# from the mesh venv: gmsh is GPL-2.0+ and runs only there, as its own process. Pins checked on PyPI 2026-11-30.
if [ "${1:-}" = "--fea" ]; then
    F="${SCAD_FEA_VENV:-$HOME/.local/share/scad-modeler/venv-fea}"
    FEA_PKGS="gmsh==4.15.2 scikit-fem==12.0.2 pyamg==5.4.1 numpy==2.5.5 scipy==1.18.1"
    if [ -x "$F/bin/python" ] && "$F/bin/python" -c "import gmsh, skfem, pyamg" 2>/dev/null; then
        echo "already complete: $F"
        exit 0
    fi
    [ -x "$F/bin/python" ] || uv venv -q --python 3.12 "$F"
    # shellcheck disable=SC2086
    uv pip install -q --python "$F/bin/python" $FEA_PKGS
    "$F/bin/python" -c "import gmsh, skfem, pyamg" || { echo "ERROR: FEA packages do not import in $F" >&2; exit 1; }
    echo "installed into $F: $FEA_PKGS"
    echo "Note: gmsh is GPL-2.0-or-later (scikit-fem BSD-3, pyamg MIT). check_fea.py runs it only in this venv, as a"
    echo "separate process; nothing GPL is bundled with the skill."
    exit 0
fi

# P50: `--step` makes the optional STEP venv for parts/<name>.py build123d parts (step_part.py, check_step.py;
# override SCAD_STEP_VENV=/path). OpenCASCADE wheels are large (spike: ~740 MB). Pin checked on PyPI 2026-11-30.
if [ "${1:-}" = "--step" ]; then
    S="${SCAD_STEP_VENV:-$HOME/.local/share/scad-modeler/venv-step}"
    STEP_PKGS="build123d==0.13.0"
    if [ -x "$S/bin/python" ] && "$S/bin/python" -c "import build123d" 2>/dev/null; then
        echo "already complete: $S"
        exit 0
    fi
    [ -x "$S/bin/python" ] || uv venv -q --python 3.12 "$S"
    uv pip install -q --python "$S/bin/python" $STEP_PKGS
    "$S/bin/python" -c "import build123d" || { echo "ERROR: build123d does not import in $S" >&2; exit 1; }
    echo "installed into $S: $STEP_PKGS (Apache-2.0; OpenCASCADE through cadquery-ocp-novtk, LGPL-2.1)"
    exit 0
fi

missing() {  # modules doctor.py reports as not ok, under the venv interpreter
    "$V/bin/python" "$SCRIPT_DIR/doctor.py" --json 2>/dev/null | "$V/bin/python" -c \
        "import json,sys; print(' '.join(m for m,d in json.load(sys.stdin)['python'].items() if d['status']!='ok'))" || true
}

[ -x "$V/bin/python" ] || uv venv -q --python 3.12 "$V"
if [ -z "$(missing)" ]; then
    echo "already complete: $V"
    exit 0
fi
# doctor.py import names -> pip names; python-fcl is checked only once trimesh imports;
# pillow is optional (check_silhouette.py only)
pkgs=$("$V/bin/python" -c "import sys; sys.path.insert(0, '$SCRIPT_DIR'); import doctor; print(' '.join({'yaml': 'pyyaml'}.get(m, m) for m in doctor.PY_DEPS), 'python-fcl pillow')")
# shellcheck disable=SC2086
uv pip install -q --python "$V/bin/python" $pkgs
left=$(missing)
[ -z "$left" ] || { echo "ERROR: still missing after install: $left" >&2; exit 1; }
echo "installed into $V: $pkgs"
echo "validate_scad.sh picks this venv up automatically (no SCAD_PYTHON needed)."
