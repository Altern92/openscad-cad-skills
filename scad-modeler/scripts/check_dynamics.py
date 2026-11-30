#!/usr/bin/env python3
"""Dynamics (P59, 2026-11-30): mass properties, actuator sizing, first natural frequency.

Reads <project>/dynamics.json. Units: mm for geometry, kg, m/s2, rad/s2, N, N m, kg m2, Hz.
"bodies": [{"part", "density_kg_m3"}] -- part = build/positioned/<part>.stl (assembly coordinates, from
  validate_scad.sh --all) or a path ending in .stl relative to the project. Density is required (datasheet; no
  default). Printed per body and for the assembly: mass, centre of mass, inertia tensor about the centre of mass
  (trimesh, closed mesh required). A printed part is not solid: infill makes the real mass and J lower.
"axes": [...] each {"name", "type": "rotary" | "linear", "parts": [body parts that move on this axis], "safety"}.
  rotary: "point_mm" [x, y, z], "dir" [dx, dy, dz] (the axis), "alpha_rad_s2" (output acceleration),
  "load_torque_Nm" (gravity / process torque at the output, declared, not computed), optional "friction_Nm",
  "extra_inertia_kgm2" (purchased parts not in the meshes), "motor_torque_Nm" and "motor_inertia_kgm2"
  (rotor, from the motor datasheet: required, 0 only if truly negligible), optional "gear_ratio" i (motor turns
  per output turn) with "gear_efficiency" eta (required when i is given).
    J = sum over parts (d.I_cm.d + m r_perp^2) + extra (parallel-axis theorem)
    T_motor = (J_motor + J / (i^2 eta)) * alpha * i + (load + friction) / (i eta)   (reflected inertia J / i^2)
  linear: "accel_m_s2", "load_N", optional "friction_N", "extra_mass_kg", "motor_force_N":
    F = (m + extra) a + load + friction
  FAIL when motor / required < safety. No motor data is invented: a missing value is a usage error (exit 4).
"modal": [...] each {"name", "part", "E_mpa", "nu", "density_kg_m3", "h_mm" (>= 3 levels, coarse to fine),
  "fixed": [check_fea.py selector + "dof"], "min_freq_hz", optional "refine" (as check_fea.py), "max_dofs"
  (default 150000: shift-invert factorisation measured 3.9 GB at 120k DOFs, 6.2 GB at 229k)}.
  First natural frequency of K phi = w^2 M phi (scikit-fem P2, scipy eigsh shift-invert) in the optional FEA venv
  (setup_env.sh --fea, fea_solve.py; gmsh only there, in its own process). f1 must change < 5 % on both of the
  last two level pairs, else WARN NOT CONVERGED; a level over max_dofs is WARN NOT CHECKED: DOF cap. Converged:
  FAIL when f1 < min_freq_hz (e.g. keep it above the excitation frequency). No FEA venv: modal is SKIPPED.
NOT modelled: rigid bodies only (no flexible multibody), no damping, no transient or time history, no nonlinear
(friction curves, backlash, large deflection), no gravity torque from the centre of mass (declare it), no
motor torque-speed curve (give the torque at the operating speed), no lead-screw or belt conversion.

Usage: python3 check_dynamics.py --project-dir . [--build-dir build] [--dynamics dynamics.json]
Exit: 0 pass, 2 nothing to check (or only modal and no FEA venv), 3 fail, 4 usage,
      5 inconclusive (modal not converged / DOF cap / skipped without the venv while other checks ran).
"""
import argparse
import json
import math
import os
import subprocess
import sys
import tempfile

EXIT_OK, EXIT_NONE, EXIT_FAIL, EXIT_USAGE, EXIT_INCONCLUSIVE = 0, 2, 3, 4, 5
CONV = 0.05
DEFAULT_MODAL_DOFS = 150000
HERE = os.path.dirname(os.path.abspath(__file__))

try:
    import numpy as np
    import trimesh
except ImportError:
    __import__("mesh_python").reexec()
    print("ERROR: trimesh not installed. Run: bash scripts/setup_env.sh", file=sys.stderr)
    sys.exit(EXIT_USAGE)
sys.path.insert(0, HERE)
from check_fea import changes, selector  # noqa: E402  (same selectors and change rule as the static FEA)


def usage(msg):
    print(f"ERROR: {msg}", file=sys.stderr)
    sys.exit(EXIT_USAGE)


def num(c, k, zero_ok=False, default=None):
    if k not in c and default is not None:
        return default
    try:
        v = float(c[k])
    except (KeyError, TypeError, ValueError):
        usage(f"{c.get('name', c.get('part', '?'))}: missing or bad {k} (no default: take it from the datasheet)")
    if v < 0 or (v == 0 and not zero_ok):
        usage(f"{c.get('name', c.get('part', '?'))}: {k} must be {'>= 0' if zero_ok else '> 0'}")
    return v


def vec(c, k):
    v = c.get(k)
    if not (isinstance(v, list) and len(v) == 3):
        usage(f"{c.get('name', '?')}: {k} needs [x, y, z]")
    return np.array(v, dtype=float)


def stl_path(proj, build, part):
    p = os.path.join(proj, part) if part.endswith(".stl") else os.path.join(proj, build, "positioned", part + ".stl")
    if not os.path.isfile(p):
        usage(f"no STL {p} (positioned parts come from validate_scad.sh --all; or give a path ending in .stl)")
    return p


def mass_props(stl, rho):
    """-> mass kg, centre of mass mm, inertia tensor about the centre of mass kg m2."""
    m = trimesh.load(stl, force="mesh")
    if not m.is_volume:
        usage(f"{stl} is not a closed, consistently wound mesh: mass and inertia would be meaningless")
    m.density = rho * 1e-9                       # kg/m3 -> kg/mm3
    return float(m.mass), np.array(m.center_mass), np.array(m.moment_inertia) * 1e-6   # kg mm2 -> kg m2


def about_axis(mass, com, I, point, d):
    """Inertia about the line through point (mm) along d: d.I_cm.d + m r_perp^2 (parallel-axis theorem)."""
    d = d / np.linalg.norm(d)
    r = (com - point) * 1e-3
    rp = r - (r @ d) * d
    return float(d @ I @ d + mass * (rp @ rp))


def p3(v):
    return "(" + ", ".join(f"{x:.2f}" for x in v) + ")"


def rotary(a, bodies):
    name = a["name"]
    pt, d = vec(a, "point_mm"), vec(a, "dir")
    if np.linalg.norm(d) == 0:
        usage(f"axis {name}: dir is zero")
    J = sum(about_axis(*bodies[p], pt, d) for p in a["parts"]) + num(a, "extra_inertia_kgm2", True, 0.0)
    alpha, tl, tf = num(a, "alpha_rad_s2", True), num(a, "load_torque_Nm", True), num(a, "friction_Nm", True, 0.0)
    jm, tm, sf = num(a, "motor_inertia_kgm2", True), num(a, "motor_torque_Nm"), num(a, "safety")
    i = num(a, "gear_ratio", default=1.0)
    eta = num(a, "gear_efficiency") if "gear_ratio" in a else 1.0
    if eta > 1:
        usage(f"axis {name}: gear_efficiency must be <= 1")
    j_ref = J / (i ** 2 * eta)                   # load inertia seen at the motor
    req = (jm + j_ref) * alpha * i + (tl + tf) / (i * eta)
    gear = f", gear {i:g}:1 eta {eta:g} (J reflected {j_ref:.4g} kg m2)" if "gear_ratio" in a else ""
    head = (f"axis {name} (rotary): J {J:.6g} kg m2 about {p3(pt)} dir {p3(d / np.linalg.norm(d))}{gear}; "
            f"required motor torque {req:.4g} N m = ({jm:.3g} + {j_ref:.4g}) x {alpha * i:g} rad/s2 + "
            f"({tl:g} + {tf:g}) / {i * eta:g}; motor {tm:g} N m")
    return head, tm, req, sf, ("a motor with >= {need:.3g} N m, a higher gear ratio, a lower alpha, or less inertia "
                               "far from the axis (J grows with mass x distance^2)")


def linear(a, bodies):
    name = a["name"]
    m = sum(bodies[p][0] for p in a["parts"]) + num(a, "extra_mass_kg", True, 0.0)
    acc, fl, ff = num(a, "accel_m_s2", True), num(a, "load_N", True), num(a, "friction_N", True, 0.0)
    fm, sf = num(a, "motor_force_N"), num(a, "safety")
    req = m * acc + fl + ff
    head = f"axis {name} (linear): moving mass {m:.4g} kg; required force {req:.4g} N = {m:.4g} x {acc:g} + {fl:g} + {ff:g}; motor {fm:g} N"
    return head, fm, req, sf, "an actuator with >= {need:.3g} N, a lower acceleration, or less moving mass"


def modal(c, proj, build, py):
    name = c.get("name", "?")
    part = c.get("part") or usage(f"modal {name}: no part")
    stl = os.path.join(proj, part) if part.endswith(".stl") else os.path.join(proj, build, part + ".stl")
    if not os.path.isfile(stl):
        usage(f"modal {name}: no STL {stl} (render the part first)")
    E, rho, fmin = num(c, "E_mpa"), num(c, "density_kg_m3"), num(c, "min_freq_hz")
    nu = float(c.get("nu", -1))
    if not 0 <= nu < 0.5:
        usage(f"modal {name}: nu must be in [0, 0.5)")
    hs = [float(h) for h in c.get("h_mm") or []]
    if len(hs) < 3 or min(hs) <= 0:
        usage(f"modal {name}: h_mm needs >= 3 mesh levels (coarse to fine), got {hs}")
    ref = c.get("refine")
    if ref is not None and len(ref.get("h_mm", [])) != len(hs):
        usage(f"modal {name}: refine.h_mm needs one size per level ({len(hs)})")
    fixed = [selector(c, s, "fixed") for s in c.get("fixed") or []] or usage(
        f"modal {name}: no fixed region (a free body has zero-frequency rigid modes)")
    cap = int(c.get("max_dofs", DEFAULT_MODAL_DOFS))
    res = []
    for i, h in enumerate(hs):
        job = {"name": name, "level": i, "stl": os.path.abspath(stl), "h": h, "E": E, "nu": nu, "modal": True,
               "rho_kg_m3": rho, "modes": 3, "refine": dict(ref, h=float(ref["h_mm"][i])) if ref else None,
               "fixed": fixed, "max_dofs": cap}
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump(job, f)
        try:
            r = subprocess.run([py, os.path.join(HERE, "fea_solve.py"), f.name], capture_output=True, text=True)
        finally:
            os.unlink(f.name)
        if r.returncode:
            usage(f"modal {name}: solver failed at level {i + 1} (h {h:g}): {r.stderr.strip()[-600:]}")
        d = json.loads(r.stdout.strip().splitlines()[-1])
        if d["capped"]:
            return "WARN", (f"WARN NOT CHECKED: DOF cap modal {name}: level {i + 1} (h {h:g}) has {d['dofs']} DOFs > cap "
                            f"{cap} -- Hint: coarser h_mm or raise max_dofs (the eigen solve factorises K: ~4 GB per 120k DOFs)")
        res.append(d)
    f1 = [d["f_hz"][0] for d in res]
    cs = changes(f1)
    pct = ", ".join(f"{100 * x:.1f} %" for x in cs[-2:])
    head = (f"modal {name}: {len(hs)} levels h {'/'.join(f'{h:g}' for h in hs)}, DOFs {'/'.join(str(d['dofs']) for d in res)}; "
            f"f1 {' / '.join(f'{v:.2f}' for v in f1)} Hz (changes {pct}), next modes "
            f"{', '.join(f'{v:.1f}' for v in res[-1]['f_hz'][1:])} Hz; minimum {fmin:g} Hz")
    if max(cs[-2:]) >= CONV:
        return "WARN", (f"WARN NOT CONVERGED {head}\n       f1 changes {pct} (limit 5 % on both of the last two pairs) "
                        "-- Hint: add a finer level (smaller h_mm) until f1 settles")
    if f1[-1] < fmin:
        return "FAIL", (f"FAIL {head}\n       f1 {f1[-1]:.2f} Hz < minimum {fmin:g} Hz -- Hint: stiffen the frame (deeper "
                        "section, shorter span, gussets) or move mass toward the support; f grows with sqrt(stiffness / mass)")
    return "OK", f"OK   {head}"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--project-dir", default=".")
    ap.add_argument("--build-dir", default="build")
    ap.add_argument("--dynamics", default="dynamics.json")
    a = ap.parse_args()
    p = os.path.join(a.project_dir, a.dynamics)
    if not os.path.isfile(p):
        print("SKIP dynamics: no dynamics.json")
        return EXIT_NONE
    try:
        spec = json.load(open(p))
        bodies_in, axes, modals = spec.get("bodies", []), spec.get("axes", []), spec.get("modal", [])
    except (ValueError, AttributeError) as e:
        usage(f"{p}: {e}")
    if not (bodies_in or axes or modals):
        print("SKIP dynamics: dynamics.json declares no bodies, axes or modal cases")
        return EXIT_NONE
    fails = warns = checked = 0
    try:
        bodies = {}
        for b in bodies_in:
            part = b.get("part") or usage("body without part")
            bodies[part] = mass_props(stl_path(a.project_dir, a.build_dir, part), num(b, "density_kg_m3"))
            m, com, I = bodies[part]
            print(f"INFO mass {part}: {m:.4g} kg, centre of mass {p3(com)} mm, inertia about it "
                  f"[Ixx Iyy Izz Ixy Iyz Ixz] [{' '.join(f'{x:.4g}' for x in (I[0, 0], I[1, 1], I[2, 2], I[0, 1], I[1, 2], I[0, 2]))}] kg m2 "
                  f"(density {float(b['density_kg_m3']):g} kg/m3)")
        if bodies:
            M = sum(v[0] for v in bodies.values())
            print(f"INFO assembly: {len(bodies)} bodies, mass {M:.4g} kg, centre of mass "
                  f"{p3(sum(v[0] * v[1] for v in bodies.values()) / M)} mm")
        for ax in axes:
            ax.setdefault("name", "?")
            miss = [q for q in ax.get("parts") or [] if q not in bodies]
            if miss or not ax.get("parts"):
                usage(f"axis {ax['name']}: parts {miss or '[]'} are not declared in bodies (each needs a density)")
            kind = {"rotary": rotary, "linear": linear}.get(ax.get("type")) or usage(
                f"axis {ax['name']}: type must be rotary or linear")
            head, have, req, sf, hint = kind(ax, bodies)
            n = have / req if req > 0 else math.inf
            checked += 1
            if n < sf:
                fails += 1
                print(f"FAIL {head}\n       motor / required = {n:.2f} < safety {sf:g} -- Hint: " + hint.format(need=sf * req))
            else:
                print(f"OK   {head}; motor / required = {n:.2f} >= safety {sf:g}")
        if modals:
            venv = os.environ.get("SCAD_FEA_VENV") or os.path.expanduser("~/.local/share/scad-modeler/venv-fea")
            py = os.path.join(venv, "bin", "python")
            if not os.access(py, os.X_OK):
                print(f"SKIP modal: no FEA venv at {venv} -- run setup_env.sh --fea; {len(modals)} modal case(s) NOT checked")
                if not checked:
                    return EXIT_NONE
                warns += len(modals)
            else:
                for c in modals:
                    v, line = modal(c, a.project_dir, a.build_dir, py)
                    print(line)
                    fails += v == "FAIL"
                    warns += v == "WARN"
                    checked += 1
    except (KeyError, TypeError, ValueError, ZeroDivisionError) as e:
        usage(f"bad or missing field ({e})")
    print(f"DYNAMICS: {len(bodies_in)} bodies, {len(axes)} axes, {len(modals)} modal case(s); "
          f"{fails} failure(s), {warns} not checked")
    return EXIT_FAIL if fails else EXIT_INCONCLUSIVE if warns else EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
