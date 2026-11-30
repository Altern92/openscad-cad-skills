#!/usr/bin/env bash
# P51 (2026-11-30) check_fea.py end to end with the real FEA venv (setup_env.sh --fea). Without the venv every
# subcase below needs it: prints SKIP and exits 0 (the venv-free verdict logic is fixture fea_gates).
# Oracles (E 210000, nu 0.3, mm/N/MPa), measured on the P51 spike (spike-p51/REPORT.md):
#  cantilever 100x10x10 clamped at x=0, 100 N down on x=100: I = 10^4/12 = 833.33 mm4,
#    tip PL^3/(3EI) = 100e6 / (3 * 210000 * 833.33) = 0.19048 mm; max |u| within 1 % (FE sits between
#    Euler-Bernoulli and Timoshenko 0.19196, plus the tip rotation); peak outside the default singular zone
#    (2 x h 5 = 10 mm from the clamp) = M c / I at x = 10: 100 * 90 * 5 / 833.33 = 54.0 MPa, within 2 %.
#  plate 200x40x2, central hole d 10 (d/W 0.25, $fn 180), 1000 N: sigma_net = 1000 / ((40 - 10) * 2) = 16.667 MPa,
#    Kt = 3.000 - 3.140 b + 3.667 b^2 - 1.527 b^3 = 2.4203 (Pilkey 2005 Howland fit); FE Kt = peak / sigma_net within
#    5 % (spike 3D: +2.1..3.9 %, thickness effect + polygon hole). yield 60, target 2: 60 / ~41 = 1.45 -> FAIL.
#  the same cantilever with singular_mm 0: the clamp-edge peak is singular (spike 61 -> 71 -> 88 -> 113 MPa)
#    -> WARN NOT CONVERGED, never OK (the convergence gate's negative case).
#  max_dofs 30000: level 3 (~116k DOFs) is meshed but not solved -> WARN NOT CHECKED: DOF cap.
set -uo pipefail
V="${SCAD_FEA_VENV:-$HOME/.local/share/scad-modeler/venv-fea}"
[ -x "$V/bin/python" ] || { echo "SKIP fea_accuracy: no FEA venv at $V (setup_env.sh --fea); nothing tested"; exit 0; }
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
mkdir -p "$t/build"
echo 'cube([100, 10, 10]);' > "$t/beam.scad"
echo 'difference() { cube([200, 40, 2]); translate([100, 20, -1]) cylinder(d = 10, h = 4, $fn = 180); }' > "$t/plate.scad"
for p in beam plate; do openscad -o "$t/build/$p.stl" "$t/$p.scad" >/dev/null 2>&1 || { echo "openscad failed on $p"; exit 1; }; done
M='"E_mpa": 210000, "nu": 0.3'
B="\"part\": \"beam\", $M, \"fixed\": [{\"plane\": \"x\", \"at\": 0, \"dof\": \"xyz\"}], \"loads\": [{\"plane\": \"x\", \"at\": 100, \"force_N\": [0, 0, -100]}]"
cat > "$t/fea.json" <<J
{"cases": [
 {"name": "cantilever", $B, "yield_mpa": 250, "safety": 2, "h_mm": [5, 2.5, 1.25], "max_disp_mm": 0.25},
 {"name": "plate", "part": "plate", $M, "yield_mpa": 60, "safety": 2, "h_mm": [4, 4, 4],
  "refine": {"center": [100, 20, 1], "radius": 6.5, "h_mm": [1.0, 0.7, 0.5]},
  "fixed": [{"plane": "x", "at": 0, "dof": "x"}, {"box": [[0, 0, 0], [0, 40, 0]], "dof": "z"}, {"box": [[0, 0, 0], [0, 0, 0]], "dof": "y"}],
  "loads": [{"plane": "x", "at": 200, "force_N": [1000, 0, 0]}]},
 {"name": "clamp_edge", $B, "yield_mpa": 250, "safety": 2, "h_mm": [5, 2.5, 1.25], "singular_mm": 0},
 {"name": "capped", $B, "yield_mpa": 250, "safety": 2, "h_mm": [5, 2.5, 1.25], "max_dofs": 30000}
]}
J
o=$(SCAD_FEA_VENV="$V" python3 "$SCAD_MODELER_SCRIPTS/check_fea.py" --project-dir "$t" 2>&1); r=$?
echo "$o"
[ "$r" -eq 3 ] || { echo "expected exit 3 (plate FAIL), got $r"; exit 1; }
python3 - "$o" <<'P' || exit 1
import re, sys
o = sys.argv[1]
line = lambda n: next((l for l in o.splitlines() if re.match(rf"(OK  |FAIL|WARN.*) ?fea {n}:", l)), "")
def nums(n):
    l = line(n)
    m = re.search(r"peak von Mises ([\d.]+) MPa at \(([-\d.]+), [-\d.]+, [-\d.]+\).*max \|u\| ([\d.]+) mm", l)
    assert m, f"{n}: no result line in\n{o}"
    return float(m[1]), float(m[2]), float(m[3])
ok = True
def check(cond, msg):
    global ok
    print(("ok    " if cond else "WRONG ") + msg)
    ok &= cond
vm, x, u = nums("cantilever")
w = 100 * 100**3 / (3 * 210000 * 10**4 / 12)
check(line("cantilever").startswith("OK   fea cantilever:"), "cantilever converged and passes")
check(abs(u - w) / w < 0.01, f"cantilever max |u| {u:.4f} vs PL^3/3EI {w:.5f}: {100 * (u - w) / w:+.2f} % (limit 1 %)")
s10 = 100 * (100 - x) * 5 / (10**4 / 12)
check(x >= 9.99 and abs(vm - s10) / s10 < 0.02, f"cantilever peak {vm:.2f} at x {x:.1f} vs Mc/I {s10:.2f}: {100 * (vm - s10) / s10:+.2f} % (limit 2 %)")
vm, x, u = nums("plate")
b = 0.25; kt = 3.000 - 3.140 * b + 3.667 * b**2 - 1.527 * b**3; kfe = vm / (1000 / (30 * 2))
check(abs(kfe - kt) / kt < 0.05, f"plate Kt {kfe:.4f} vs {kt:.4f}: {100 * (kfe - kt) / kt:+.2f} % (limit 5 %)")
check(line("plate").startswith("FAIL fea plate:") and re.search(r"safety factor 1\.[3-5]\d < target 2 -- Hint: peak von Mises", o) is not None,
      "under-designed plate FAILs with the peak location in the Hint")
check(line("clamp_edge").startswith("WARN NOT CONVERGED fea clamp_edge:"), "clamp edge peak (singular) is NOT CONVERGED")
check("WARN NOT CHECKED: DOF cap fea capped: level 3 (h 1.25) has" in o and "> cap 30000" in o, "level over max_dofs is not solved")
check("FEA: 4 case(s), 1 failure(s), 2 not checked" in o, "summary")
sys.exit(0 if ok else 1)
P
