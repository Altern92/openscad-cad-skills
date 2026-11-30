#!/usr/bin/env python3
"""Linear static FEA of one rendered part with a mesh-convergence gate (P51, 2026-11-30).

Reads <project>/fea.json {"cases": [...]}. Units mm, N, MPa. Each case:
  "name", "part" (<build>/<part>.stl, or a path ending in .stl relative to the project), "E_mpa", "nu",
  "yield_mpa" (or "material": a references/materials.json name -> min(X-Y, Z) strength, isotropic and
  conservative), "safety" (target safety factor), "h_mm": [h1, h2, h3, ...] (>= 3 mesh levels, coarse to fine),
  optional "refine": {"center": [x, y, z], "radius": r, "h_mm": [one per level]} (finer ball),
  "fixed": [{selector, "dof": "xyz"}], "loads": [{selector, "force_N": [fx, fy, fz]}] (the total force, spread
  as a uniform traction over the selected boundary faces), optional "max_disp_mm", "singular_mm" (peaks this
  close to a fixed or loaded region are not assessed; default 2 x h_mm[0]), "max_dofs" (default 400000).
  Selector: {"plane": "x"|"y"|"z", "at": v, "tol": 0.01} or {"box": [[x0, y0, z0], [x1, y1, z1]]}.
Each level is meshed by gmsh and solved by scikit-fem (P2 tetrahedra) in fea_solve.py, run by the optional
FEA venv (setup_env.sh --fea; SCAD_FEA_VENV overrides the path). gmsh (GPL) runs only in that venv, in its own
process (fea_mesh.py): this script imports neither.
Verdicts: the peak von Mises (outside the singular zone) and max |u| must change < 5 % on BOTH of the last two
level pairs, else WARN NOT CONVERGED (a fixed edge or a sharp corner is singular: its peak grows without bound).
A level over max_dofs is not solved: WARN NOT CHECKED: DOF cap (measured 8.6 GB at 759k DOFs). Converged:
FAIL when yield / peak < safety, or max |u| > max_disp_mm.
NOT modelled: linear elastic and small displacement only; no contact, buckling, plasticity, anisotropy (printed
parts are weaker across layers: keep check_strength.py), fatigue; the mesh comes from the faceted STL.

Usage: python3 check_fea.py --project-dir . [--build-dir build] [--fea fea.json]
Exit: 0 pass, 2 nothing to check / no FEA venv (SKIP), 3 fail, 4 usage, 5 not converged / DOF cap (inconclusive).
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile

EXIT_OK, EXIT_NONE, EXIT_FAIL, EXIT_USAGE, EXIT_INCONCLUSIVE = 0, 2, 3, 4, 5
CONV = 0.05            # relative change allowed on each of the last two level pairs
DEFAULT_MAX_DOFS = 400000   # spike: 759k DOFs used 8.6 GB, 413k (thin plate) 4.7 GB
HERE = os.path.dirname(os.path.abspath(__file__))


def usage(msg):
    print(f"ERROR: {msg}", file=sys.stderr)
    sys.exit(EXIT_USAGE)


def num(c, k):
    try:
        v = float(c[k])
    except (KeyError, TypeError, ValueError):
        usage(f"case {c.get('name', '?')}: missing or bad {k} (no default: take it from the datasheet)")
    if v <= 0:
        usage(f"case {c.get('name', '?')}: {k} must be > 0")
    return v


def selector(c, s, what):
    ok = isinstance(s, dict) and ((s.get("plane") in ("x", "y", "z") and "at" in s) or
                                  (isinstance(s.get("box"), list) and len(s["box"]) == 2))
    if not ok:
        usage(f"case {c.get('name')}: {what} needs a selector {{\"plane\": \"x\", \"at\": v}} or {{\"box\": [[lo], [hi]]}}, got {s}")
    return s


def yield_of(c):
    if "yield_mpa" in c:
        return num(c, "yield_mpa"), f"{float(c['yield_mpa']):g}"
    mats = json.load(open(os.path.join(HERE, "..", "references", "materials.json")))
    m = mats.get(c.get("material")) if not str(c.get("material", "_")).startswith("_") else None
    if not m:
        usage(f"case {c.get('name')}: give yield_mpa or a material from references/materials.json "
              f"({sorted(k for k in mats if not k.startswith('_'))}), got {c.get('material')!r}")
    y = min(m["xy_mpa"], m["z_mpa"])
    return float(y), f"{y:g} = min(X-Y, Z) of {c['material']}"


def changes(v):
    return [abs(b - a) / abs(b) if b else float("inf") for a, b in zip(v, v[1:])]


def pts(p):
    return "(" + ", ".join(f"{x:.1f}" for x in p) + ")"


def run_case(c, proj, build, py):
    name = c.get("name", "?")
    part = c.get("part") or usage(f"case {name}: no part")
    stl = os.path.join(proj, part) if part.endswith(".stl") else os.path.join(proj, build, part + ".stl")
    if not os.path.isfile(stl):
        usage(f"case {name}: no STL {stl} (render the part first)")
    E, nu, sf = num(c, "E_mpa"), float(c.get("nu", -1)), num(c, "safety")
    if not 0 <= nu < 0.5:
        usage(f"case {name}: nu must be in [0, 0.5)")
    ys, ysrc = yield_of(c)
    hs = [float(h) for h in c.get("h_mm") or []]
    if len(hs) < 3 or min(hs) <= 0:
        usage(f"case {name}: h_mm needs >= 3 mesh levels (coarse to fine), got {hs}")
    ref = c.get("refine")
    if ref is not None and len(ref.get("h_mm", [])) != len(hs):
        usage(f"case {name}: refine.h_mm needs one size per level ({len(hs)})")
    fixed = [selector(c, s, "fixed") for s in c.get("fixed") or []] or usage(f"case {name}: no fixed region")
    loads = [selector(c, s, "load") for s in c.get("loads") or []] or usage(f"case {name}: no load")
    for s in loads:
        if len(s.get("force_N", [])) != 3:
            usage(f"case {name}: load needs force_N [fx, fy, fz]")
    cap = int(c.get("max_dofs", DEFAULT_MAX_DOFS))
    sing = float(c.get("singular_mm", 2 * hs[0]))
    res = []
    for i, h in enumerate(hs):
        job = {"name": name, "level": i, "stl": os.path.abspath(stl), "h": h, "E": E, "nu": nu,
               "refine": dict(ref, h=float(ref["h_mm"][i])) if ref else None,
               "fixed": fixed, "loads": loads, "singular_mm": sing, "max_dofs": cap}
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump(job, f)
        try:
            r = subprocess.run([py, os.path.join(HERE, "fea_solve.py"), f.name], capture_output=True, text=True)
        finally:
            os.unlink(f.name)
        if r.returncode:
            usage(f"case {name}: solver failed at level {i + 1} (h {h:g}): {r.stderr.strip()[-600:]}")
        d = json.loads(r.stdout.strip().splitlines()[-1])
        if d["capped"]:
            return "CAP", (f"WARN NOT CHECKED: DOF cap fea {name}: level {i + 1} (h {h:g}) has {d['dofs']} DOFs > cap {cap} "
                           f"-- Hint: coarser h_mm, a refine ball only where the peak is, or raise max_dofs "
                           f"(about 11 GB per 1M DOFs)"), []
        res.append(d)
    vm, u = [d["vm"] for d in res], [d["umax"] for d in res]
    cv, cu = changes(vm), changes(u)
    fin = res[-1]
    pct = lambda cs: ", ".join(f"{100 * x:.1f} %" for x in cs[-2:])
    head = (f"fea {name}: {len(hs)} levels h {'/'.join(f'{h:g}' for h in hs)}, DOFs {'/'.join(str(d['dofs']) for d in res)}; "
            f"peak von Mises {fin['vm']:.2f} MPa at {pts(fin['at'])} (changes {pct(cv)}), max |u| {fin['umax']:.4f} mm"
            f"{' (limit %g)' % float(c['max_disp_mm']) if 'max_disp_mm' in c else ''} (changes {pct(cu)})")
    if max(cv[-2:] + cu[-2:]) >= CONV:
        bad = (f"peak von Mises {' / '.join(f'{v:.1f}' for v in vm)} MPa" if max(cv[-2:]) >= CONV
               else f"max |u| {' / '.join(f'{v:.4f}' for v in u)} mm")
        cs = cv if max(cv[-2:]) >= CONV else cu
        return "WARN", (f"WARN NOT CONVERGED {head}\n       {bad}: changes {pct(cs)} (limit 5 % on both of the last two "
                        f"pairs) -- Hint: a fixed edge or sharp corner near {pts(fin['at'])} is singular (its peak grows "
                        f"with refinement): round it, raise singular_mm ({sing:g}) to exclude it, or add a finer level"), []
    n = ys / fin["vm"]
    out = []
    if n < sf:
        out.append(f"safety factor {n:.2f} < target {sf:g} -- Hint: peak von Mises {fin['vm']:.2f} MPa at {pts(fin['at'])}: "
                   "add material or a fillet there, a stronger material, or a lower load")
    if "max_disp_mm" in c and fin["umax"] > num(c, "max_disp_mm"):
        out.append(f"max |u| {fin['umax']:.4f} mm > max_disp_mm {float(c['max_disp_mm']):g} -- Hint: stiffen the part "
                   f"(deeper section along the load) or support it nearer to the largest motion at {pts(fin['u_at'])}")
    return ("FAIL" if out else "OK"), f"{head}; safety factor {n:.2f} (yield {ysrc}, target {sf:g})", out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--project-dir", default=".")
    ap.add_argument("--build-dir", default="build")
    ap.add_argument("--fea", default="fea.json")
    a = ap.parse_args()
    p = os.path.join(a.project_dir, a.fea)
    if not os.path.isfile(p):
        print("SKIP fea: no fea.json (no FEA case declared)")
        return EXIT_NONE
    try:
        cases = json.load(open(p)).get("cases", [])
    except (ValueError, AttributeError) as e:
        usage(f"{p}: {e}")
    if not cases:
        print("SKIP fea: fea.json declares no cases")
        return EXIT_NONE
    venv = os.environ.get("SCAD_FEA_VENV") or os.path.expanduser("~/.local/share/scad-modeler/venv-fea")
    py = os.path.join(venv, "bin", "python")
    if not os.access(py, os.X_OK):
        print(f"SKIP fea: no FEA venv at {venv} -- run setup_env.sh --fea (gmsh + scikit-fem, ~200 MB); "
              "nothing was checked")
        return EXIT_NONE
    fails = warns = 0
    for c in cases:
        try:
            v, head, out = run_case(c, a.project_dir, a.build_dir, py)
        except (KeyError, TypeError, ValueError, ZeroDivisionError) as e:
            usage(f"case {c.get('name', '?')}: bad or missing field ({e})")
        print({"OK": "OK   " + head, "FAIL": "FAIL " + head}.get(v, head))
        for o in out:
            print(f"       {o}")
        fails += v == "FAIL"
        warns += v in ("WARN", "CAP")
    print(f"FEA: {len(cases)} case(s), {fails} failure(s), {warns} not checked")
    return EXIT_FAIL if fails else EXIT_INCONCLUSIVE if warns else EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
