#!/usr/bin/env bash
# P59 (2026-11-30) check_dynamics.py modal end to end with the real FEA venv (setup_env.sh --fea). Without the venv
# every subcase needs it: prints SKIP and exits 0 (the venv-free verdict logic is fixture dynamics_gates).
# Oracle: steel cantilever 200 x 10 x 10 clamped at x = 0 (E 210000 MPa, rho 7850 kg/m3), Euler-Bernoulli
#   f1 = (1.875104^2 / 2 pi) sqrt(E I / (rho A L^4)), I = 10^4 / 12 mm4, A = 100 mm2 -> 208.88 Hz (two equal bending
#   modes, y and z). Measured 2026-11-30: h 5 / 3.5 / 2.5 -> 209.09 / 209.04 / 209.01 Hz, +0.06 % (L/h 20: shear and
#   rotary inertia lower f by < 0.5 %, the full 3-D clamp raises it slightly); limit 1 %. ~10 s.
# Negative cases: min_freq_hz 250 > f1 FAILs; max_dofs 15000 stops at level 2 (~20k DOFs): DOF cap, exit 5 alone.
set -uo pipefail
V="${SCAD_FEA_VENV:-$HOME/.local/share/scad-modeler/venv-fea}"
[ -x "$V/bin/python" ] || { echo "SKIP dynamics_modal_accuracy: no FEA venv at $V (setup_env.sh --fea); nothing tested"; exit 0; }
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
mkdir -p "$t/build"
echo 'cube([200, 10, 10]);' > "$t/beam.scad"
openscad -o "$t/build/beam.stl" "$t/beam.scad" >/dev/null 2>&1 || { echo "openscad failed"; exit 1; }
B='"part": "beam", "E_mpa": 210000, "nu": 0.3, "density_kg_m3": 7850, "h_mm": [5, 3.5, 2.5], "fixed": [{"plane": "x", "at": 0, "dof": "xyz"}]'
cat > "$t/dynamics.json" <<J
{"modal": [{"name": "cantilever", $B, "min_freq_hz": 150}, {"name": "too_soft", $B, "min_freq_hz": 250}]}
J
o=$(SCAD_FEA_VENV="$V" python3 "$SCAD_MODELER_SCRIPTS/check_dynamics.py" --project-dir "$t" 2>&1); r=$?
echo "$o"
[ "$r" -eq 3 ] || { echo "expected exit 3 (too_soft FAIL), got $r"; exit 1; }
python3 - "$o" <<'P' || exit 1
import math, re, sys
o = sys.argv[1]
m = re.search(r"^OK   modal cantilever: .*f1 [\d.]+ / [\d.]+ / ([\d.]+) Hz", o, re.M)
if not m:
    sys.exit("WRONG no OK line for cantilever (expected f1 above 150 Hz)")
f = float(m[1])
fe = 1.875104**2 / (2 * math.pi) * math.sqrt(210000 * 1e4 / 12 / (7850e-12 * 100 * 200**4))
err = (f - fe) / fe
print(f"{'ok   ' if abs(err) < 0.01 else 'WRONG'} cantilever f1 {f:.2f} Hz vs Euler-Bernoulli {fe:.2f} Hz: {100 * err:+.2f} % (limit 1 %)")
soft = re.search(r"^FAIL modal too_soft: .*\n\s+f1 [\d.]+ Hz < minimum 250 Hz -- Hint:", o, re.M)
print(f"{'ok   ' if soft else 'WRONG'} f1 below min_freq_hz FAILs with a Hint")
sys.exit(0 if abs(err) < 0.01 and soft else 1)
P
[ $? -eq 0 ] || exit 1
[ -n "${SCAD_MUTANT_INNER:-}" ] && exit 0
echo "{\"modal\": [{\"name\": \"capped\", $B, \"min_freq_hz\": 150, \"max_dofs\": 15000}]}" > "$t/dynamics.json"
o=$(SCAD_FEA_VENV="$V" python3 "$SCAD_MODELER_SCRIPTS/check_dynamics.py" --project-dir "$t" 2>&1); r=$?
[ "$r" -eq 5 ] && grep -q "WARN NOT CHECKED: DOF cap modal capped: level 2 (h 3.5) has" <<< "$o" || { echo "DOF cap: expected exit 5, got $r"; echo "$o"; exit 1; }
echo "dynamics_modal_accuracy: all subcases OK"
