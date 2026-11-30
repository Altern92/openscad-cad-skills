#!/usr/bin/env bash
# Exit-code contract (references/validation.md "Exit codes"): every check_*.py and acceptance.py exits
# 0 PASS (WARN included), 2 not checked, 3 FAIL, 4 usage / declaration error, 5 inconclusive -- never 1,
# which is Python's code for an uncaught exception. Before 2026-11-30 six checkers used 1 for FAIL, so a
# crash and a design failure looked the same.
#  1. static: no literal exit code outside the contract (EXIT_* constants, sys.exit / SystemExit, main() returns)
#  2. runtime: PASS / FAIL / usage of the checkers that moved from 1 to 3 (+ fasteners, dependencies usage)
#  3. validate_scad.sh reports a crashed checker as ERROR (exit 6), and a real FAIL still as exit 1
set -uo pipefail
S="$SCAD_MODELER_SCRIPTS"
OPENSCAD=${OPENSCAD:-openscad}
here=$PWD
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
fail=0

# 1. static
python3 - "$S" <<'PY' || fail=1
import ast, glob, os, sys
OK = {0, 2, 3, 4, 5}
bad = []
for p in sorted(glob.glob(os.path.join(sys.argv[1], "check_*.py")) + [os.path.join(sys.argv[1], f) for f in ("acceptance.py", "motion_sweep.py")]):
    tree, name = ast.parse(open(p, encoding="utf-8").read()), os.path.basename(p)
    def ints(node):
        return [n.value for n in ast.walk(node) if isinstance(n, ast.Constant) and type(n.value) is int]
    for n in ast.walk(tree):
        if isinstance(n, ast.Assign):   # EXIT_FAIL = 3 and EXIT_OK, EXIT_FAIL = 0, 3
            for t in n.targets:
                names = [e.id for e in (t.elts if isinstance(t, ast.Tuple) else [t]) if isinstance(e, ast.Name)]
                if any(x.startswith("EXIT_") for x in names):
                    bad += [(name, n.lineno, v) for v in ints(n.value) if v not in OK]
        elif isinstance(n, ast.Call) and (getattr(n.func, "attr", None) == "exit" or getattr(n.func, "id", None) == "SystemExit"):
            bad += [(name, n.lineno, a.value) for a in n.args if isinstance(a, ast.Constant) and type(a.value) is int and a.value not in OK]
        elif isinstance(n, ast.FunctionDef) and n.name == "main":
            for r in ast.walk(n):
                if isinstance(r, ast.Return) and r.value is not None:
                    bad += [(name, r.lineno, v) for v in ints(r.value) if v not in OK]
for b in bad:
    print("exit code outside the contract: %s:%d -> %d" % b, file=sys.stderr)
sys.exit(1 if bad else 0)
PY

# 2. runtime
want() {  # want CODE LABEL CHECKER ARGS...
    local w=$1 l=$2 c=$3; shift 3
    o=$(python3 "$S/$c" "$@" 2>&1); r=$?
    [ "$r" -eq "$w" ] || { echo "$c $l: exit $r, want $w: $(tail -3 <<< "$o")" >&2; fail=1; }
}
render() { "$OPENSCAD" --backend=Manifold --render -o "$2" "$1" >/dev/null 2>&1 || { echo "render $1 failed" >&2; exit 1; }; }
FX=$here/..
cp "$S/../templates/plan.md" "$tmp/plan.md"
cp "$S/../templates/service_envelope.md" "$tmp/env.md"
printf '# calculations\nno assumptions table\n' > "$tmp/calc_ok.md"
printf '# no table here\n' > "$tmp/env_bad.md"
want 0 PASS check_assumptions.py --calc "$tmp/calc_ok.md"
want 3 FAIL check_assumptions.py --calc "$FX/assumptions_critical_open_fail/calculations.md"
want 4 usage check_assumptions.py --calc "$tmp/missing.md"
want 0 PASS check_service_envelope.py --envelope "$tmp/missing.md"
want 3 FAIL check_service_envelope.py --envelope "$tmp/env.md"
want 4 usage check_service_envelope.py --envelope "$tmp/env_bad.md"
want 0 PASS check_plan.py --plan "$tmp/missing.md"
want 3 FAIL check_plan.py --plan "$tmp/plan.md"
want 2 usage-argparse check_plan.py   # argparse's own code for a missing required flag (documented exception)
printf '// EXPECTED_BBOX: [20, 10, 5]\ncube([20,10,5]);\n' > "$tmp/ok.scad"
printf '// EXPECTED_BBOX: [30, 10, 5]\ncube([20,10,5]);\n' > "$tmp/bad.scad"
render "$tmp/ok.scad" "$tmp/ok.stl"
render "$FX/connectivity_disconnected_fail/part.scad" "$tmp/two.stl"
render "$FX/features_coarse_fn_fail/part.scad" "$tmp/coarse.stl"
render "$FX/features_fine_fn_pass/part.scad" "$tmp/fine.stl"
want 0 PASS check_dimensions.py --stl "$tmp/ok.stl" --scad "$tmp/ok.scad"
want 3 FAIL check_dimensions.py --stl "$tmp/ok.stl" --scad "$tmp/bad.scad"
want 4 usage check_dimensions.py --stl "$tmp/missing.stl" --scad "$tmp/ok.scad"
want 0 PASS check_connectivity.py --stl "$tmp/ok.stl" --scad "$tmp/ok.scad"
want 3 FAIL check_connectivity.py --stl "$tmp/two.stl" --scad "$FX/connectivity_disconnected_fail/part.scad"
want 4 usage check_connectivity.py --stl "$tmp/missing.stl" --scad "$tmp/ok.scad"
want 0 PASS check_features.py --stl "$tmp/fine.stl" --scad "$FX/features_fine_fn_pass/part.scad"
want 3 FAIL check_features.py --stl "$tmp/coarse.stl" --scad "$FX/features_coarse_fn_fail/part.scad"
want 4 usage check_features.py --stl "$tmp/missing.stl" --scad "$tmp/ok.scad"
printf '{not json' > "$tmp/f.json"
want 4 usage check_fasteners.py --fasteners "$tmp/f.json"
want 0 PASS check_dependencies.py --scad "$FX/dependencies_reaches_part/params.scad" --all
want 4 usage check_dependencies.py --scad "$FX/dependencies_reaches_part/params.scad" --change no_such_var

# 3. validate_scad.sh: a crash is ERROR (exit 6), a FAIL is still exit 1
cp -R "$S/.." "$tmp/k"; rm -rf "$tmp/k/tests"
K="$tmp/k/$(basename "$S")"
mkdir -p "$tmp/p_ok" "$tmp/p_bad"
cp "$tmp/ok.scad" "$tmp/p_ok/bracket.scad"; cp "$tmp/bad.scad" "$tmp/p_bad/bracket.scad"
printf '// EXPECTED_THROUGH_HOLES: 0\n' | tee -a "$tmp/p_ok/bracket.scad" >> "$tmp/p_bad/bracket.scad"
o=$(cd "$tmp/p_bad" && SCAD_NO_CACHE=1 bash "$K/validate_scad.sh" bracket.scad 2>&1); r=$?
{ [ "$r" -eq 1 ] && grep -q '^CHECK_RESULT dimensions=FAIL' <<< "$o" && ! grep -q '^CRASH:' <<< "$o"; } \
    || { echo "validate: a real FAIL must exit 1 with no CRASH line (exit $r): $(tail -5 <<< "$o")" >&2; fail=1; }
perl -0pi -e 's/\ndef main\(\):\n/\ndef main():\n    raise RuntimeError("injected crash")\n/' "$K/check_dimensions.py"
grep -q 'injected crash' "$K/check_dimensions.py" || { echo "crash injection did not apply" >&2; exit 1; }
o=$(cd "$tmp/p_ok" && SCAD_NO_CACHE=1 bash "$K/validate_scad.sh" bracket.scad 2>&1); r=$?
{ [ "$r" -eq 6 ] && grep -q '^CRASH: check_dimensions.py raised an exception' <<< "$o" \
  && grep -q '^ERROR: checker crash' <<< "$o" && ! grep -q '^FAIL: at least one check' <<< "$o" \
  && grep -q '"verdict":"ERROR"' "$tmp/p_ok/build/.validation_state.json"; } \
    || { echo "validate: a crashed checker must end as ERROR exit 6 (exit $r): $(tail -8 <<< "$o")" >&2; fail=1; }
exit $fail
