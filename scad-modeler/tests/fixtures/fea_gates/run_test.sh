#!/usr/bin/env bash
# P51 (2026-11-30) check_fea.py verdict logic, WITHOUT the FEA venv: SCAD_FEA_VENV points at a fake venv whose
# bin/python is a stub solver returning canned per-level results (the real solver: fixture fea_accuracy). Proves:
#   converged series PASS with safety = yield / finest peak (200 / 51.3 = 3.90);
#   jitter 40 -> 46 -> 46.5 (last pair 1.1 %, pair before 13 %) is NOT CONVERGED: both pairs must be < 5 %;
#   clamp-like 61 -> 71 -> 88 is NOT CONVERGED (exit 5, never PASS); safety 150 / 101.2 = 1.48 < 2 FAIL with the
#   peak location in the Hint; max |u| over max_disp_mm FAIL; a level over max_dofs (and the default 400000 cap)
#   is WARN NOT CHECKED: DOF cap (exit 5); missing venv / no fea.json SKIP (exit 2); usage errors exit 4.
set -uo pipefail
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
C="$SCAD_MODELER_SCRIPTS/check_fea.py"
mkdir -p "$t/venv/bin" "$t/p/build"
printf 'solid x\nendsolid x\n' > "$t/p/build/beam.stl"
# stub "python": argv = fea_solve.py job.json; answers from table.json by case name and level index
cat > "$t/venv/bin/python" <<S
#!/bin/sh
exec python3 "$t/stub.py" "\$@"
S
chmod +x "$t/venv/bin/python"
cat > "$t/stub.py" <<'P'
import json, os, sys
job = json.load(open(sys.argv[2]))
row = json.load(open(os.path.join(os.path.dirname(__file__), "table.json")))[job["name"]][job["level"]]
vm, u, dofs = row
if dofs > job["max_dofs"]:
    print(json.dumps({"dofs": dofs, "capped": True})); sys.exit(0)
print(json.dumps({"dofs": dofs, "capped": False, "vm": vm, "at": [10.0, 0.0, 10.0], "umax": u, "u_at": [100.0, 5.0, 0.0], "tets": dofs // 6}))
P
cat > "$t/table.json" <<'J'
{"ok": [[50.0, 0.19, 4000], [51.0, 0.1905, 20000], [51.3, 0.1906, 110000]],
 "jitter": [[40.0, 0.19, 4000], [46.0, 0.19, 20000], [46.5, 0.19, 110000]],
 "clamp": [[61.0, 0.1902, 4000], [71.0, 0.1904, 20000], [88.0, 0.1906, 110000]],
 "weak": [[100.0, 0.30, 4000], [101.0, 0.30, 20000], [101.2, 0.30, 110000]],
 "bendy": [[10.0, 1.0, 4000], [10.0, 1.01, 20000], [10.0, 1.012, 110000]],
 "capped": [[50.0, 0.19, 4000], [51.0, 0.19, 40000], [51.3, 0.19, 320000]],
 "big": [[50.0, 0.19, 4000], [51.0, 0.19, 200000], [51.3, 0.19, 900000]]}
J
mk() {  # name, extra json fields
    printf '{"cases": [{"name": "%s", "part": "beam", "E_mpa": 210000, "nu": 0.3, "yield_mpa": 200, "safety": 2, "h_mm": [5, 2.5, 1.25], "fixed": [{"plane": "x", "at": 0, "dof": "xyz"}], "loads": [{"plane": "x", "at": 100, "force_N": [0, 0, -100]}]%s}]}\n' "$1" "${2:-}" > "$t/p/fea.json"
}
run() { o=$(SCAD_FEA_VENV="${V:-$t/venv}" python3 "$C" --project-dir "$t/p" 2>&1); r=$?; }
expect() {  # exit, strings...
    local want=$1; shift
    [ "$r" -eq "$want" ] || { echo "[$label] expected exit $want, got $r"; echo "$o"; exit 1; }
    for w in "$@"; do grep -qF -- "$w" <<< "$o" || { echo "[$label] missing: $w"; echo "$o"; exit 1; }; done
}
label=ok; mk ok; run
expect 0 "OK   fea ok:" "peak von Mises 51.30 MPa at (10.0, 0.0, 10.0)" "changes 2.0 %, 0.6 %" "max |u| 0.1906 mm" "safety factor 3.90 (yield 200, target 2)" "FEA: 1 case(s), 0 failure(s), 0 not checked"
label=jitter; mk jitter; run
expect 5 "WARN NOT CONVERGED fea jitter:" "changes 13.0 %, 1.1 % (limit 5 % on both of the last two pairs)" "Hint:"
grep -q "^OK" <<< "$o" && { echo "[jitter] printed OK"; exit 1; }
label=clamp; mk clamp; run
expect 5 "WARN NOT CONVERGED fea clamp:" "peak von Mises 61.0 / 71.0 / 88.0 MPa" "FEA: 1 case(s), 0 failure(s), 1 not checked"
label=weak; mk weak "$(printf ', "yield_mpa": 150')"; run
expect 3 "FAIL fea weak:" "safety factor 1.48 < target 2 -- Hint: peak von Mises 101.20 MPa at (10.0, 0.0, 10.0)"
label=bendy; mk bendy ', "max_disp_mm": 0.5'; run
expect 3 "FAIL fea bendy:" "max |u| 1.0120 mm > max_disp_mm 0.5 -- Hint:" "at (100.0, 5.0, 0.0)"
label=bendy_ok; mk bendy ', "max_disp_mm": 2'; run
expect 0 "OK   fea bendy:" "max |u| 1.0120 mm (limit 2)"
label=capped; mk capped ', "max_dofs": 100000'; run
expect 5 "WARN NOT CHECKED: DOF cap fea capped: level 3 (h 1.25) has 320000 DOFs > cap 100000" "Hint:"
label=default_cap; mk big; run
expect 5 "WARN NOT CHECKED: DOF cap fea big: level 3 (h 1.25) has 900000 DOFs > cap 400000"
label=material; mk ok ', "material": "PETG Basic"'; run   # yield_mpa given wins; the name alone gives min(X-Y, Z) = 36
expect 0 "safety factor 3.90 (yield 200"
sed -i.bak 's/"yield_mpa": 200, //' "$t/p/fea.json"; run
expect 3 "safety factor 0.70 < target 2 -- Hint:" "yield 36 = min(X-Y, Z) of PETG Basic"
# SKIP: no venv (exit 2, install hint) and no fea.json
label=novenv; mk ok; V="$t/none" run
expect 2 "SKIP fea: no FEA venv at $t/none -- run setup_env.sh --fea"
label=nofile; rm "$t/p/fea.json"; run
expect 2 "SKIP fea: no fea.json"
# usage errors exit 4: no E, two levels, unknown selector, no fixed, missing STL, unknown material
for bad in '"E_mpa": 210000, |no E' '"h_mm": \[5, 2.5, 1.25\]|"h_mm": [5, 2.5]|levels' '"plane": "x", "at": 0, |"cyl": 1, |selector' \
           '"fixed": \[[^]]*\]|"fixed": []|fixed' '"part": "beam"|"part": "nope"|STL' '"yield_mpa": 200|"material": "Unobtainium"|material'; do
    IFS='|' read -r pat rep lab <<< "$bad"; [ "$lab" ] || { lab=$rep; rep=""; }
    mk ok; python3 - "$t/p/fea.json" "$pat" "$rep" <<'P'
import re, sys; p = sys.argv[1]; s = open(p).read(); n = re.sub(sys.argv[2], sys.argv[3], s, count=1); assert n != s; open(p, "w").write(n)
P
    label="usage $lab"; run; expect 4 "ERROR:"
done
[ -n "${SCAD_MUTANT_INNER:-}" ] && exit 0
# wired: validate_scad.sh --all runs it on build/<part>.stl when fea.json exists: FAIL / INCONCLUSIVE / SKIP
mkdir -p "$t/v/parts"; printf '%s\n' '$fa = 2; $fs = 0.3;' > "$t/v/params.scad"; printf 'cube([10, 10, 10]);\n' > "$t/v/parts/beam.scad"
for w in "weak|FAIL|$t/venv" "clamp|INCONCLUSIVE|$t/venv" "ok|SKIP|$t/none"; do
    IFS='|' read -r n want venv <<< "$w"; mk "$n" "$([ "$n" = weak ] && echo ', "yield_mpa": 150')"; cp "$t/p/fea.json" "$t/v/fea.json"
    o=$(cd "$t/v" && SCAD_FEA_VENV="$venv" bash "$SCAD_MODELER_SCRIPTS/validate_scad.sh" --all 2>&1)
    grep -q "CHECK_RESULT fea=$want" <<< "$o" || { echo "validate $n: expected CHECK_RESULT fea=$want:"; grep -E 'CHECK_RESULT fea|fea |ERROR' <<< "$o"; exit 1; }
done
rm "$t/v/fea.json"; o=$(cd "$t/v" && bash "$SCAD_MODELER_SCRIPTS/validate_scad.sh" --all 2>&1)
grep -q "CHECK_RESULT fea=" <<< "$o" && { echo "validate: fea reported without fea.json"; exit 1; }
echo "fea_gates: all subcases OK"
