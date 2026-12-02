#!/usr/bin/env python3
"""Score bench runs: runs/<id>/answer.json against tasks.json ranges; also report whether any .scad renders.
A task with "mass_gate" (P37, CSWA) is also scored on the rendered mesh itself: the P42 mass gate in
check_dimensions.py gets the published mass, density and tolerance, so a reported number alone cannot pass.
Usage: score.py [runs_dir]   Prints one line per task and a total; exit 0 always (it is a report).
Mass gate needs trimesh: put the scad-modeler venv first on PATH; scripts from $SCAD_MODELER_SCRIPTS or this repo."""
import glob, json, math, os, subprocess, sys
here = os.path.dirname(os.path.abspath(__file__))
runs = sys.argv[1] if len(sys.argv) > 1 else os.path.join(here, "runs")
tasks = json.load(open(os.path.join(here, "tasks.json")))["tasks"]


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def error_reason(exc):
    if isinstance(exc, subprocess.TimeoutExpired):
        return f"timeout after {exc.timeout:g}s"
    return str(exc)


def score(t, d):
    keys = t["answer_keys"]
    try:
        with open(os.path.join(d, "answer.json"), encoding="utf-8-sig") as answer:
            a = json.load(answer, object_pairs_hook=unique_object)
    except (OSError, ValueError) as exc:
        return 0, len(keys), [f"no readable answer.json: {exc}"]
    if not isinstance(a, dict):
        return 0, len(keys), [f"answer.json must be an object, got {type(a).__name__}: 0 points"]
    if set(a) != set(keys):
        return 0, len(keys), [f"answer.json keys {sorted(a)} != task keys {sorted(keys)}: 0 points"]
    bad = [k for k, v in a.items() if type(v) not in (int, float) or (isinstance(v, float) and not math.isfinite(v))]
    if bad:
        return 0, len(keys), [f"answer.json values not finite numbers: {', '.join(f'{k}={a[k]!r}' for k in bad)}: 0 points"]
    ok, notes = 0, []
    for k, (lo, hi) in keys.items():
        if lo <= a[k] <= hi:
            ok += 1
        else:
            notes.append(f"{k}={a[k]!r} not in [{lo}, {hi}]")
    return ok, len(keys), notes


def pick_model(d, scads):
    """(model, None) or (None, why): assembly.scad, else the one model under parts/, else the one top-level .scad
    that is not params.scad/layout.scad (the order of cswa-codex-2026-12-01/codex_bench.py); never a guess."""
    tiers = (("assembly.scad", [s for s in scads if os.path.basename(s) == "assembly.scad"]),
             ("parts/", [s for s in scads if os.path.basename(os.path.dirname(s)) == "parts"]),
             ("top-level", [s for s in scads if os.path.dirname(s) == d
                            and os.path.basename(s) not in ("params.scad", "layout.scad")]))
    for name, found in tiers:
        if len(found) == 1:
            return found[0], None
        if found:
            return None, f"ambiguous model: {len(found)} {name} files ({', '.join(os.path.relpath(s, d) for s in found)})"
    return None, "no model: no assembly.scad, parts/*.scad or top-level .scad besides params/layout"


def renders(d):
    """(True/False/None (no .scad), note); this run's mesh is kept as _score.stl for the mass gate."""
    stl = os.path.join(d, "_score.stl")
    if os.path.exists(stl):
        os.remove(stl)   # a mesh from an earlier run must never be scored
    d = os.path.normpath(d)
    scads = sorted(s for s in glob.glob(os.path.join(d, "**", "*.scad"), recursive=True) if not s.endswith("_mass_gate.scad"))
    if not scads:
        return None, "no .scad"
    main, why = pick_model(d, scads)
    if not main:
        return False, why
    r = subprocess.run([os.environ.get("OPENSCAD", "openscad"), "-o", stl, "--export-format", "binstl", main],
                       capture_output=True, timeout=600)
    if r.returncode:
        return False, f"export of {os.path.relpath(main, d)} failed"
    if not os.path.isfile(stl) or os.path.getsize(stl) == 0:
        return False, "export produced no nonempty STL"
    return True, None


def mass_gate(t, d, rend, why):
    """(passed, gate output line) for this run's mesh against the published mass, or None if not a mass task."""
    g = t.get("mass_gate")
    if not g:
        return None
    stl, decl = os.path.join(d, "_score.stl"), os.path.join(d, "_mass_gate.scad")
    if rend is not True or not os.path.isfile(stl):
        return False, f"no rendered mesh from this run ({why or 'no .scad'})"
    with open(decl, "w") as f:
        f.write(f"// EXPECTED_MASS: {g['mass_g']} @ {g['density_g_cm3']}\n// EXPECTED_MASS_TOL: {g['tol_pct']}%\n")
    scripts = os.environ.get("SCAD_MODELER_SCRIPTS") or os.path.join(here, "..", "scad-modeler", "scripts")
    r = subprocess.run([sys.executable, os.path.join(scripts, "check_dimensions.py"), "--stl", stl, "--scad", decl],
                       capture_output=True, text=True, timeout=600)
    line = next((l for l in r.stdout.splitlines() if "mass" in l), (r.stdout + r.stderr).strip()[-300:])
    return r.returncode == 0, line


if __name__ == "__main__":
    tot = got = 0
    for t in tasks:
        d = os.path.join(runs, t["id"])
        if not os.path.isdir(d):
            print(f"SKIP {t['id']}: not run"); continue
        ok, n, notes = score(t, d)
        try:
            rend, why = renders(d)
            if why and rend is False and not t.get("mass_gate"):   # the gate note already says why
                notes.append(why)
            gate = mass_gate(t, d, rend, why)
        except (OSError, subprocess.TimeoutExpired) as exc:
            rend, ok, gate = False, 0, None
            n += bool(t.get("mass_gate"))
            notes.append(f"geometry check could not run: {error_reason(exc)}")
        if gate is not None:   # the mesh check counts as one more value: the model, not only the reported number
            ok += gate[0]; n += 1; notes.append(f"mass gate: {gate[1]}")
        got += ok; tot += n
        meta = {}
        try:
            meta = json.load(open(os.path.join(d, "claude.json")))
        except (OSError, ValueError):
            pass
        print(f"{'PASS' if ok == n else 'PART' if ok else 'FAIL'} {t['id']}: {ok}/{n} answers, renders={rend}, "
              f"{meta.get('duration_ms', 0) / 60000:.1f} min, cost_equiv ${meta.get('total_cost_usd', 0):.2f}"
              + "".join(f"\n     {x}" for x in notes))
    print(f"total {got}/{tot} answer values in range")
