#!/usr/bin/env python3
"""Detect what this machine can actually do, instead of asserting paths.

Why this exists
---------------
Both skills used to state machine-specific facts as if they were universal --
"a full BOSL2 is installed at ~/Documents/OpenSCAD/libraries/BOSL2", "a working
gridfinity clone exists at Docs/03_.../". On any other machine, or after any
reinstall, those lines are confidently wrong, and an agent reading them will
build on a false premise.

Worse, a directory existing under the right name is not evidence a library
works. This exact trap is on record in references/setup-notes.md: a folder named
`BOSL2` once contained a single stray `gears.scad`, `include <BOSL2/std.scad>`
failed to resolve, and the failure only surfaced mid-render. So every library
here is checked by looking for the entry-point file it must have, not by
checking the folder exists.

Run this before trusting anything environmental, and re-run it after changing
machines. The output also states the highest confidence tier the environment
can support -- see openscad-cad/references/confidence-tiers.md.

Usage:
    python3 doctor.py             # human-readable report
    python3 doctor.py --json      # machine-readable, for scripting

Exit codes:
    0  everything needed for full validation is present
    2  degraded -- core works, some checks unavailable (says which)
    3  missing something critical (no OpenSCAD at all)
"""
import argparse
import datetime
import json
import os
import platform
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from toolchain import configured_mesh_python, find_bash, find_openscad, venv_python

EXIT_OK, EXIT_DEGRADED, EXIT_CRITICAL = 0, 2, 3

# Library -> the file that must exist for it to be a real, working install.
# Checking the folder alone is what let a one-file fake BOSL2 pass before.
LIBRARIES = {
    "BOSL2": "std.scad",
    "MCAD": "involute_gears.scad",
    "NopSCADlib": "core.scad",
    "Round-Anything": "polyround.scad",
    "dotSCAD": "src/line2d.scad",
}

PY_DEPS = {
    "trimesh": "mesh loading; needed by every STL-side check",
    "shapely": "section contours; needed by check_features.py",
    "scipy": "trimesh's own mesh checks; needed by check_collisions.py",
    "networkx": "trimesh graph ops",
    "manifold3d": "mesh booleans; without it a declared press fit cannot be "
                  "measured against its range",
    "rtree": "trimesh's point-in-mesh containment test; needed by "
             "check_bore_reachability.py",
    "yaml": "rules_manifest.yaml parsing; needed by check_rules.py "
            "(pip package name is pyyaml, import name is yaml)",
    "jsonschema": "design_manifest.json/requirements.json validation; "
                  "needed by check_intake.py",
}


def probe_openscad(path):
    info = {"path": path, "version": None, "manifold": False, "summary": False}
    try:
        r = subprocess.run([path, "--version"], capture_output=True, text=True,
                           timeout=30)
        info["version"] = (r.stdout + r.stderr).strip().splitlines()[0] if (
            r.stdout or r.stderr) else None
    except Exception as e:
        info["version"] = f"could not run: {e}"
    try:
        r = subprocess.run([path, "--help"], capture_output=True, text=True,
                           timeout=30)
        helptext = (r.stdout + r.stderr).lower()
        info["manifold"] = "backend" in helptext
        info["summary"] = "--summary" in helptext
        info["summary_options"] = None
        for line in (r.stdout + r.stderr).splitlines():
            if "--summary" in line and "arg" in line:
                info["summary_options"] = line.strip()
                break
    except Exception:
        pass
    return info


def library_search_paths():
    """OpenSCAD's documented library locations, plus OPENSCADPATH."""
    paths = []
    env = os.environ.get("OPENSCADPATH")
    if env:
        paths += [p for p in env.split(os.pathsep) if p]
    home = os.path.expanduser("~")
    system = platform.system()
    if system == "Darwin":
        paths.append(os.path.join(home, "Documents", "OpenSCAD", "libraries"))
    elif system == "Windows":
        paths.append(os.path.join(home, "Documents", "OpenSCAD", "libraries"))
    else:
        paths += [os.path.join(home, ".local", "share", "OpenSCAD", "libraries"),
                  "/usr/share/openscad/libraries"]
    return [p for p in paths if os.path.isdir(p)]


def check_libraries():
    roots = library_search_paths()
    found = {}
    for name, marker in LIBRARIES.items():
        entry = {"status": "missing", "path": None, "note": ""}
        for root in roots:
            d = os.path.join(root, name)
            if not os.path.isdir(d):
                continue
            entry["path"] = d
            if os.path.isfile(os.path.join(d, marker)):
                n = sum(len([f for f in fs if f.endswith(".scad")])
                        for _, _, fs in os.walk(d))
                entry["status"] = "ok"
                entry["note"] = f"{n} .scad files"
            else:
                entry["status"] = "incomplete"
                entry["note"] = (f"directory exists but {marker} is missing -- "
                                 f"this is NOT a working install")
            break
        found[name] = entry
    return roots, found


def check_python_deps():
    out = {}
    for mod, why in PY_DEPS.items():
        try:
            __import__(mod)
            out[mod] = {"status": "ok", "why": why}
        except Exception:
            out[mod] = {"status": "missing", "why": why}
    if out.get("trimesh", {}).get("status") == "ok":
        try:
            from trimesh.collision import CollisionManager  # noqa: F401
            out["python-fcl"] = {"status": "ok",
                                 "why": "collision detection behind trimesh"}
        except Exception:
            out["python-fcl"] = {"status": "missing",
                                 "why": "collision detection behind trimesh"}
    return out


def find_calibration():
    for cand in ("printer_profile.json",
                 os.path.join("calibration", "printer_profile.json"),
                 os.path.expanduser("~/.config/openscad-skills/printer_profile.json")):
        if os.path.isfile(cand):
            return cand
    return None


def calibration_status(path):
    """(status, why): ok | stale | invalid | none. Filament changes with spool and moisture, so a coupon
    counts only on the day it was measured (maintainer, 2026-11-28): print and measure it before each print.
    Profile: {"material": "PETG", "printer": "..", "measured": "YYYY-MM-DD",
              "holes": [{"nominal": 8.0, "measured": 7.82}, ...]}"""
    if not path:
        return "none", "no calibration profile"
    try:
        p = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError) as e:
        return "invalid", f"{path} unreadable ({e})"
    if not str(p.get("material", "")).strip():
        return "invalid", f"{path} names no material"
    holes = p.get("holes")
    if not holes or not all(isinstance(h, dict) and all(isinstance(h.get(k), (int, float)) and not isinstance(h.get(k), bool)
                                                         for k in ("nominal", "measured")) for h in holes):
        return "invalid", f"{path}: holes must be [{{\"nominal\": mm, \"measured\": mm}}, ...]"
    today = datetime.date.today().isoformat()
    if p.get("measured") != today:
        return "stale", (f"{path} measured {p.get('measured')}, not today ({today}) -- print and measure "
                         f"the coupon in this {p['material']} before this print")
    return "ok", f"{p['material']} coupon measured today"


def highest_tier(scad, deps, calib):
    """See openscad-cad/references/confidence-tiers.md."""
    if not scad:
        return 0, "no OpenSCAD binary -- nothing can be rendered or exported"
    if deps.get("trimesh", {}).get("status") != "ok":
        return 1, "trimesh missing -- no dimensional check is possible"
    feature_ok = deps.get("shapely", {}).get("status") == "ok"
    if not feature_ok:
        return 2, "shapely missing -- bores cannot be measured, envelope only"
    if calib[0] != "ok":
        return 2, (f"calibration {calib[0]}: {calib[1]} -- fits cannot be promised, only "
                   "geometry")
    if deps.get("python-fcl", {}).get("status") != "ok":
        return 3, "python-fcl missing -- assemblies cannot be checked"
    # Tier 5 (motion_sweep.py) needs no Python dependency beyond what Tier 4
    # already requires (trimesh + python-fcl) -- confirmed by reading
    # motion_sweep.py's own imports. Corrected 2026-08-19: this used to say
    # "motion sweep not implemented", which was true when this function was
    # first written but stayed uncorrected after motion_sweep.py actually
    # shipped and was tested -- see openscad-cad/references/confidence-tiers.md
    # Tier 5.
    return 5, "static assembly checking and motion sweep both available"


def export_capabilities(openscad):
    """Run small artifacts through the same executables used by validation."""
    def run(*args):
        return subprocess.run(args, capture_output=True, text=True, timeout=30, check=True).stdout

    def result(action):
        try:
            action()
            return {"status": "ok"}
        except ModuleNotFoundError as exc:
            return {"status": "missing", "detail": str(exc)}
        except subprocess.CalledProcessError as exc:
            return {"status": "error", "detail": (exc.stderr or exc.stdout or str(exc)).strip()[-400:]}
        except Exception as exc:
            return {"status": "error", "detail": str(exc)}

    def need_file(path):
        if not path.is_file() or path.stat().st_size == 0:
            raise ValueError(f"{path.name} was not generated")

    scripts = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="scad-doctor-") as directory:
        root = Path(directory)
        cube = root / "cube.scad"
        cube.write_text("cube(4);\n", encoding="utf-8")
        stl, dxf = root / "cube.stl", root / "square.dxf"

        def export_stl():
            run(openscad, "-o", str(stl), str(cube))
            need_file(stl)

        def export_dxf():
            import ezdxf
            square = root / "square.scad"
            square.write_text("square(4);\n", encoding="utf-8")
            run(openscad, "-o", str(dxf), str(square))
            if len(ezdxf.readfile(dxf).modelspace()) == 0:
                raise ValueError("the exported DXF has no entities")

        step_py = venv_python(os.environ.get("SCAD_STEP_VENV") or
                              os.path.expanduser("~/.local/share/scad-modeler/venv-step"))
        fea_py = venv_python(os.environ.get("SCAD_FEA_VENV") or
                             os.path.expanduser("~/.local/share/scad-modeler/venv-fea"))

        def export_step():
            part, step = root / "cube.py", root / "cube.step"
            part.write_text("from build123d import Box\nresult = Box(4, 4, 4)\n", encoding="utf-8")
            run(step_py, str(scripts / "step_part.py"), "build", str(part), str(root / "step.stl"), str(step))
            data = json.loads(run(step_py, str(scripts / "step_part.py"), "inspect", str(step)).splitlines()[-1])
            if not data["solids"] or not data["faces"]:
                raise ValueError("the exported STEP has no solid geometry")

        def solve_fea():
            need_file(stl)
            job = root / "modal.json"
            job.write_text(json.dumps({
                "stl": str(stl), "h": 2, "E": 2000, "nu": 0.3, "modal": True, "rho_kg_m3": 1200,
                "fixed": [{"plane": "x", "at": 0}], "max_dofs": 20000, "modes": 1,
            }), encoding="utf-8")
            data = json.loads(run(fea_py, str(scripts / "fea_solve.py"), str(job)).splitlines()[-1])
            if not data.get("f_hz") or not 0 < float(data["f_hz"][0]) < float("inf"):
                raise ValueError("the modal solver did not return a finite positive frequency")

        missing_scad = {"status": "missing", "detail": "OpenSCAD executable not found"}
        stl_result = result(export_stl) if openscad else missing_scad
        return {
            "stl": stl_result,
            "dxf": result(export_dxf) if openscad else missing_scad,
            "step": result(export_step) if step_py else {"status": "missing", "detail": "STEP venv not found"},
            "fea": (result(solve_fea) if fea_py else {"status": "missing", "detail": "FEA venv not found"}),
        }


def reexec_with_mesh_python():
    """P17a: judge the interpreter the checkers run with, not whichever python3 started us
    (system python3 has no trimesh and reported tier 1 on a tier-2 machine)."""
    if os.environ.get("SCAD_DOCTOR_REEXEC"):
        return
    py = configured_mesh_python()
    if not py and (bash := find_bash()):
        resolver = os.path.join(os.path.dirname(os.path.abspath(__file__)), "resolve_python.sh")
        try:
            py = subprocess.run([bash, resolver, "--print"], capture_output=True, text=True,
                                timeout=10).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return
    if py and os.path.isfile(py) and not os.path.samefile(py, sys.executable):
        os.environ["SCAD_DOCTOR_REEXEC"] = "1"
        os.execv(py, [py] + sys.argv)


def main():
    reexec_with_mesh_python()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    scad_path = find_openscad()
    scad = probe_openscad(scad_path) if scad_path else None
    roots, libs = check_libraries()
    deps = check_python_deps()
    calib = find_calibration()
    cstat = calibration_status(calib)
    headless = (platform.system() == "Linux" and not os.environ.get("DISPLAY"))
    xvfb = shutil.which("xvfb-run")
    tier, tier_why = highest_tier(scad, deps, cstat)

    capabilities = export_capabilities(scad_path)
    report = {"openscad": scad, "capabilities": capabilities, "library_roots": roots, "libraries": libs,
              "python": deps, "calibration_profile": calib, "calibration_status": cstat[0],
              "headless_linux": headless, "xvfb_run": xvfb,
              "max_tier": tier, "max_tier_reason": tier_why}

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print("OpenSCAD")
        if scad:
            print(f"  path      {scad['path']}")
            print(f"  version   {scad['version']}")
            print(f"  Manifold  {'yes' if scad['manifold'] else 'no (older build)'}")
            print(f"  --summary {'yes' if scad['summary'] else 'no'}"
                  + (f"  [{scad['summary_options']}]" if scad.get("summary_options") else ""))
        else:
            print("  NOT FOUND -- install it before anything else.")
            print("  macOS: brew install --cask openscad@snapshot")
            print("  Debian/Ubuntu: sudo apt-get install -y openscad")

        if headless:
            print(f"\nHeadless Linux: PNG renders need xvfb-run "
                  f"({'found' if xvfb else 'MISSING -- apt-get install -y xvfb'})")

        print("\nRuntime capabilities")
        for name, result in capabilities.items():
            detail = f" -- {result['detail']}" if "detail" in result else ""
            print(f"  {name.upper():<5} {result['status']}{detail}")

        print("\nLibraries" + (f"  (searched: {', '.join(roots)})" if roots
                               else "  (no OpenSCAD library directory found)"))
        for name, e in libs.items():
            mark = {"ok": "ok      ", "incomplete": "INCOMPLETE",
                    "missing": "-       "}[e["status"]]
            print(f"  {mark} {name:<16}{e['note'] or ''}")
            if e["status"] == "incomplete":
                print(f"           at {e['path']}")

        print("\nPython packages")
        for mod, e in deps.items():
            print(f"  {'ok      ' if e['status'] == 'ok' else 'MISSING '} "
                  f"{mod:<14}{e['why']}")

        print(f"\nCalibration profile: {cstat[0]} -- {cstat[1]}")
        print(f"\nHighest supportable tier: {tier} -- {tier_why}")

    if not scad:
        return EXIT_CRITICAL
    degraded = capabilities["stl"]["status"] != "ok" or any(e["status"] != "ok" for e in deps.values()) or \
        any(e["status"] == "incomplete" for e in libs.values()) or \
        (headless and not xvfb)
    return EXIT_DEGRADED if degraded else EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
