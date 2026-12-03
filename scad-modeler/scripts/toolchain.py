"""Locate executables invoked by native Python checkers."""

import os
from pathlib import Path
import shutil


def find_bash():
    override = os.environ.get("SCAD_BASH")
    if override:
        return shutil.which(override)
    if os.name == "nt":
        git = shutil.which("git")
        roots = [Path(git).parent.parent] if git else []
        roots += [Path(os.environ.get(name, default)) / "Git" for name, default in (
            ("ProgramFiles", r"C:\Program Files"), ("ProgramFiles(x86)", r"C:\Program Files (x86)")
        )]
        for root in roots:
            bash = shutil.which(str(root / "bin" / "bash.exe"))
            if bash:
                return bash
        bash = shutil.which("bash")
        # The Windows system launcher starts WSL; the project needs the host filesystem.
        system = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
        if bash and Path(bash).parent.resolve() != system.resolve():
            return bash
        return None
    return shutil.which("bash")


def venv_python(venv):
    folder, name = ("Scripts", "python.exe") if os.name == "nt" else ("bin", "python")
    return shutil.which(str(Path(venv).absolute() / folder / name))


def configured_mesh_python():
    override = os.environ.get("SCAD_PYTHON")
    if override:
        return shutil.which(override)
    return venv_python(os.environ.get("SCAD_VENV") or os.path.expanduser("~/.local/share/scad-modeler/venv"))


def find_openscad():
    for cand in filter(None, [os.environ.get("OPENSCAD"), "openscad",
                              "openscad-nightly", "OpenSCAD"]):
        path = shutil.which(cand)
        if path:
            return path
    for app in ("/Applications/OpenSCAD.app/Contents/MacOS/OpenSCAD",
                "/Applications/OpenSCAD-nightly.app/Contents/MacOS/OpenSCAD"):
        if os.path.isfile(app):
            return app
    return None
