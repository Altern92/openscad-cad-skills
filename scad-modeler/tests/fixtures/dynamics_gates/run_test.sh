#!/usr/bin/env bash
# P59 (2026-11-30) check_dynamics.py without the FEA venv (modal through a stub solver; the real one: fixture
# dynamics_modal_accuracy). Oracles, our numbers (aluminium 2700, steel 7850 kg/m3; cylinder $fn 360):
#   cylinder r 10, h 40 about its own axis: m = pi r^2 h rho = 0.033929 kg, J = 1/2 m r^2 = 1.6965e-6 kg m2;
#   the same cylinder 50 mm off the axis: J = 1/2 m r^2 + m d^2 = 1.6965e-6 + 8.4823e-5 = 8.6519e-5 (parallel axis);
#   box 100 x 20 x 10 (m 0.157 kg) about z through its end (0, 10, 0): J = m (a^2 + b^2) / 12 + m (a/2)^2 = 5.2857e-4.
#   arm, alpha 500, load 0.2 + friction 0.05 N m, rotor 1e-5: T = (1e-5 + J) 500 + 0.25 = 0.5193 N m;
#     motor 0.6, safety 1.5 -> 1.16 FAIL (without the J alpha term 0.25 -> 2.40 would pass).
#   geared 10:1 eta 0.9, motor 0.2: J / (i^2 eta) = 5.873e-6, T = (1e-5 + 5.873e-6) 5000 + 0.25 / 9 = 0.1071 -> 1.87 OK
#     (J / i instead of J / i^2 gives 0.371 -> FAIL).
#   linear: m 0.033929 + 2 kg extra, a 5, load 10 + friction 2: F = 22.17 N; motor 30 -> 1.35 < 1.5 FAIL, 40 -> 1.80 OK.
#   modal (stub): converged f1 209.0 vs min 150 OK, vs min 250 FAIL with a Hint; 300 -> 240 -> 232 NOT CONVERGED (last pair 3.4 %, the one before 25 %: both must be < 5 %; exit 5);
#   level over max_dofs (and the default 150000) DOF cap; no venv: modal SKIPPED (exit 2 alone, 5 next to axes).
set -uo pipefail
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
C="$SCAD_MODELER_SCRIPTS/check_dynamics.py"
mkdir -p "$t/p/build/positioned" "$t/venv/bin"
cd "$t/p"
openscad -o cyl.stl - <<< 'cylinder(r = 10, h = 40, center = true, $fn = 360);' >/dev/null 2>&1 &&
openscad -o cyl_off.stl - <<< 'translate([50, 0, 0]) cylinder(r = 10, h = 40, center = true, $fn = 360);' >/dev/null 2>&1 &&
openscad -o build/positioned/arm.stl - <<< 'cube([100, 20, 10]);' >/dev/null 2>&1 || { echo "openscad failed"; exit 1; }
printf 'solid x\nfacet normal 0 0 1\nouter loop\nvertex 0 0 0\nvertex 1 0 0\nvertex 0 1 0\nendloop\nendfacet\nendsolid x\n' > open.stl
cd - >/dev/null
AL='"density_kg_m3": 2700'
BODIES="{\"part\": \"cyl.stl\", $AL}, {\"part\": \"cyl_off.stl\", $AL}, {\"part\": \"arm\", \"density_kg_m3\": 7850}"
BIG='"motor_torque_Nm": 100, "motor_inertia_kgm2": 0, "load_torque_Nm": 0, "alpha_rad_s2": 1, "safety": 1'
ARM='"type": "rotary", "parts": ["arm"], "point_mm": [0, 10, 0], "dir": [0, 0, 2], "alpha_rad_s2": 500, "load_torque_Nm": 0.2, "friction_Nm": 0.05, "motor_inertia_kgm2": 1e-5, "safety": 1.5'
cat > "$t/p/dynamics.json" <<J
{"bodies": [$BODIES],
 "axes": [
  {"name": "spin", "type": "rotary", "parts": ["cyl.stl"], "point_mm": [0, 0, 0], "dir": [0, 0, 1], $BIG},
  {"name": "offset", "type": "rotary", "parts": ["cyl_off.stl"], "point_mm": [0, 0, 0], "dir": [0, 0, 1], $BIG},
  {"name": "arm", $ARM, "motor_torque_Nm": 0.6},
  {"name": "geared", $ARM, "motor_torque_Nm": 0.2, "gear_ratio": 10, "gear_efficiency": 0.9},
  {"name": "slide", "type": "linear", "parts": ["cyl.stl"], "extra_mass_kg": 2, "accel_m_s2": 5, "load_N": 10, "friction_N": 2, "motor_force_N": 30, "safety": 1.5},
  {"name": "slide_ok", "type": "linear", "parts": ["cyl.stl"], "extra_mass_kg": 2, "accel_m_s2": 5, "load_N": 10, "friction_N": 2, "motor_force_N": 40, "safety": 1.5}
 ]}
J
o=$(SCAD_FEA_VENV="$t/none" python3 "$C" --project-dir "$t/p" 2>&1); r=$?
echo "$o"
[ "$r" -eq 3 ] || { echo "expected exit 3 (arm and slide FAIL), got $r"; exit 1; }
python3 - "$o" <<'P' || exit 1
import re, sys
o = sys.argv[1]
ok = True
def check(cond, msg):
    global ok
    print(("ok    " if cond else "WRONG ") + msg)
    ok &= bool(cond)
def line(n):
    return next((l for l in o.splitlines() if re.match(rf"(OK  |FAIL) axis {n} ", l)), "")
def val(n, pat):
    m = re.search(pat, line(n))
    if not m:
        print(f"WRONG {n}: {pat} not in {line(n)!r}")
    return float(m[1]) if m else float("nan")
J = lambda n: val(n, r"J ([\d.e+-]+) kg m2")
near = lambda a, b, tol: abs(a - b) / b < tol
m_cyl = 3.141592653589793 * 10**2 * 40 * 2700e-9
j_cyl = 0.5 * m_cyl * 0.01**2
check(near(J("spin"), j_cyl, 2e-4), f"cylinder J {J('spin'):.6g} vs 1/2 m r^2 {j_cyl:.6g}: {100 * (J('spin') - j_cyl) / j_cyl:+.3f} %")
j_off = j_cyl + m_cyl * 0.05**2
check(near(J("offset"), j_off, 2e-4), f"offset cylinder J {J('offset'):.6g} vs 1/2 m r^2 + m d^2 {j_off:.6g}: {100 * (J('offset') - j_off) / j_off:+.3f} %")
m_box = 20000 * 7850e-9
j_box = m_box * (0.1**2 + 0.02**2) / 12 + m_box * 0.05**2
check(near(J("arm"), j_box, 2e-4), f"box J about its end {J('arm'):.6g} vs m(a^2+b^2)/12 + m(a/2)^2 {j_box:.6g}: {100 * (J('arm') - j_box) / j_box:+.3f} %")
t_arm = (1e-5 + j_box) * 500 + 0.25
check(near(val("arm", r"required motor torque ([\d.e+-]+) N m"), t_arm, 1e-3), f"arm torque vs {t_arm:.4g}")
check(line("arm").startswith("FAIL") and re.search(r"motor / required = 1\.1\d < safety 1\.5 -- Hint: a motor with >= 0\.77\d N m", o), "weak motor FAILs with the needed torque in the Hint")
t_g = (1e-5 + j_box / (100 * 0.9)) * 5000 + 0.25 / 9
check(near(val("geared", r"required motor torque ([\d.e+-]+) N m"), t_g, 1e-3), f"geared torque vs {t_g:.4g}")
check(near(val("geared", r"J reflected ([\d.e+-]+) kg m2"), j_box / 90, 1e-3), "reflected inertia J / (i^2 eta)")
check(line("geared").startswith("OK"), "geared motor passes")
f = (m_cyl + 2) * 5 + 12
check(near(val("slide", r"required force ([\d.e+-]+) N"), f, 1e-3), f"linear force vs {f:.4g}")
check(line("slide").startswith("FAIL") and "Hint: an actuator with >=" in o, "weak linear actuator FAILs")
check(line("slide_ok").startswith("OK"), "strong linear actuator passes")
check(re.search(r"INFO mass arm: 0\.157 kg, centre of mass \(50\.00, 10\.00, 5\.00\) mm", o), "box mass and centre of mass")
check("DYNAMICS: 3 bodies, 6 axes, 0 modal case(s); 2 failure(s), 0 not checked" in o, "summary")
sys.exit(0 if ok else 1)
P
[ $? -eq 0 ] || exit 1
run() { o=$(SCAD_FEA_VENV="${V:-$t/venv}" python3 "$C" --project-dir "$t/p" 2>&1); r=$?; }
expect() {
    local want=$1; shift
    [ "$r" -eq "$want" ] || { echo "[$label] expected exit $want, got $r"; echo "$o"; exit 1; }
    for w in "$@"; do grep -qF -- "$w" <<< "$o" || { echo "[$label] missing: $w"; echo "$o"; exit 1; }; done
}
# usage errors exit 4: no rotor inertia, gear ratio without efficiency, part not in bodies, no density, open mesh
for bad in '"motor_inertia_kgm2": 1e-5, |rotor' '"gear_ratio": 10, "gear_efficiency": 0.9|"gear_ratio": 10|efficiency' \
           '"parts": \["arm"\]|"parts": ["nope"]|bodies' '"density_kg_m3": 7850|"rho": 7850|density' '"cyl_off.stl", |"open.stl", |open'; do
    IFS='|' read -r pat rep lab <<< "$bad"; [ "$lab" ] || { lab=$rep; rep=""; }
    cp "$t/p/dynamics.json" "$t/keep.json"
    python3 - "$t/p/dynamics.json" "$pat" "$rep" <<'P'
import re, sys; p = sys.argv[1]; s = open(p).read(); n = re.sub(sys.argv[2], sys.argv[3], s, count=1); assert n != s; open(p, "w").write(n)
P
    label="usage $lab"; V="$t/none" run; expect 4 "ERROR:"
    cp "$t/keep.json" "$t/p/dynamics.json"
done
# modal with a stub solver: answers from table.json by case name and level
cat > "$t/venv/bin/python" <<S
#!/bin/sh
exec python3 "$t/stub.py" "\$@"
S
chmod +x "$t/venv/bin/python"
cat > "$t/stub.py" <<'P'
import json, os, sys
job = json.load(open(sys.argv[2]))
assert job["modal"] and job["rho_kg_m3"] == 7850 and job["modes"] == 3, job
f1, dofs = json.load(open(os.path.join(os.path.dirname(__file__), "table.json")))[job["name"]][job["level"]]
if dofs > job["max_dofs"]:
    print(json.dumps({"dofs": dofs, "capped": True})); sys.exit(0)
print(json.dumps({"dofs": dofs, "capped": False, "f_hz": [f1, f1 * 1.001, f1 * 6.2], "tets": dofs // 6}))
P
cat > "$t/table.json" <<'J'
{"ok": [[209.4, 8000], [209.1, 40000], [209.0, 120000]],
 "jitter": [[300.0, 8000], [240.0, 40000], [232.0, 120000]],
 "capped": [[209.4, 8000], [209.1, 40000], [209.0, 120000]],
 "big": [[209.4, 8000], [209.1, 40000], [209.0, 200000]]}
J
mk() {  # name, min Hz, extra
    printf '{"modal": [{"name": "%s", "part": "beam", "E_mpa": 210000, "nu": 0.3, "density_kg_m3": 7850, "h_mm": [5, 2.5, 1.6], "fixed": [{"plane": "x", "at": 0, "dof": "xyz"}], "min_freq_hz": %s%s}]%s}\n' "$1" "$2" "${3:-}" "${4:-}" > "$t/p/dynamics.json"
}
printf 'solid x\nendsolid x\n' > "$t/p/build/beam.stl"
label=modal_ok; mk ok 150; run
expect 0 "OK   modal ok: 3 levels h 5/2.5/1.6, DOFs 8000/40000/120000; f1 209.40 / 209.10 / 209.00 Hz (changes 0.1 %, 0.0 %)" "minimum 150 Hz"
label=modal_low; mk ok 250; run
expect 3 "FAIL modal ok:" "f1 209.00 Hz < minimum 250 Hz -- Hint: stiffen"
label=modal_jitter; mk jitter 150; run
expect 5 "WARN NOT CONVERGED modal jitter:" "changes 25.0 %, 3.4 % (limit 5 % on both of the last two pairs)" "Hint:"
grep -q "^OK" <<< "$o" && { echo "[jitter] printed OK"; exit 1; }
label=modal_cap; mk capped 150 ', "max_dofs": 100000'; run
expect 5 "WARN NOT CHECKED: DOF cap modal capped: level 3 (h 1.6) has 120000 DOFs > cap 100000" "Hint:"
label=modal_default_cap; mk big 150; run
expect 5 "WARN NOT CHECKED: DOF cap modal big: level 3 (h 1.6) has 200000 DOFs > cap 150000"
label=modal_novenv; mk ok 150; V="$t/none" run
expect 2 "SKIP modal: no FEA venv at $t/none -- run setup_env.sh --fea; 1 modal case(s) NOT checked"
label=modal_novenv_with_axis; mk ok 150 "" ", \"bodies\": [{\"part\": \"cyl.stl\", $AL}], \"axes\": [{\"name\": \"spin\", \"type\": \"rotary\", \"parts\": [\"cyl.stl\"], \"point_mm\": [0, 0, 0], \"dir\": [0, 0, 1], $BIG}]"; V="$t/none" run
expect 5 "OK   axis spin" "SKIP modal:" "0 failure(s), 1 not checked"
label=modal_two_levels; mk ok 150; sed -i.bak 's/\[5, 2.5, 1.6\]/[5, 2.5]/' "$t/p/dynamics.json"; run; expect 4 "ERROR:" "levels"
label=modal_no_fixed; mk ok 150; sed -i.bak 's/"fixed": \[[^]]*\]/"fixed": []/' "$t/p/dynamics.json"; run; expect 4 "ERROR:" "fixed"
label=nofile; rm "$t/p/dynamics.json"; run; expect 2 "SKIP dynamics: no dynamics.json"
[ -n "${SCAD_MUTANT_INNER:-}" ] && exit 0
# wired: validate_scad.sh --all runs it when dynamics.json exists: FAIL / PASS / INCONCLUSIVE; absent = no line
mkdir -p "$t/v/parts"; printf '%s\n' '$fa = 2; $fs = 0.3;' > "$t/v/params.scad"; printf 'cube([100, 20, 10]);\n' > "$t/v/parts/arm.scad"
for w in "0.3|FAIL|$t/none" "5|PASS|$t/none" "5|INCONCLUSIVE|$t/none|modal"; do
    IFS='|' read -r tm want venv extra <<< "$w"
    md=""; [ -n "$extra" ] && md=', "modal": [{"name": "ok", "part": "arm", "E_mpa": 210000, "nu": 0.3, "density_kg_m3": 7850, "h_mm": [5, 2.5, 1.6], "fixed": [{"plane": "x", "at": 0}], "min_freq_hz": 1}]'
    printf '{"bodies": [{"part": "build/arm.stl", "density_kg_m3": 7850}], "axes": [{"name": "a", %s, "motor_torque_Nm": %s}]%s}\n' \
        "$(sed 's/"arm"/"build\/arm.stl"/' <<< "$ARM")" "$tm" "$md" > "$t/v/dynamics.json"
    o=$(cd "$t/v" && SCAD_FEA_VENV="$venv" bash "$SCAD_MODELER_SCRIPTS/validate_scad.sh" --all 2>&1)
    grep -q "CHECK_RESULT dynamics=$want" <<< "$o" || { echo "validate $want: expected CHECK_RESULT dynamics=$want:"; grep -E 'CHECK_RESULT dynamics|axis |ERROR' <<< "$o"; exit 1; }
done
rm "$t/v/dynamics.json"; o=$(cd "$t/v" && bash "$SCAD_MODELER_SCRIPTS/validate_scad.sh" --all 2>&1)
grep -q "CHECK_RESULT dynamics=" <<< "$o" && { echo "validate: dynamics reported without dynamics.json"; exit 1; }
echo "dynamics_gates: all subcases OK"
