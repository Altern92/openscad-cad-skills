#!/usr/bin/env bash
# Regenerate every asset of the static demo page (docs/index.html, P30) from the repo itself,
# so nothing on the page is typed by hand:
#   assets/validate_fail.txt  validate_scad.sh --all on a copy of examples/gear_reduction with the textbook
#                             centre distance m*(z1+z2)/2 = 38.5 mm (the real P29 bug)  -> must exit non-zero
#   assets/validate_pass.txt  validate_scad.sh --all on the example as committed (gear_dist() 38.845 mm) -> exit 0
#   assets/pinion.stl, assets/spur.stl  binary STLs of both gears in assembly position (3D viewer)
#   assets/spur_drawing.svg   check_drawing.py --part spur (the drawing gate re-measures every number)
#   assets/jam_vs_gear_dist.gif, assets/preview.png  copied from the example (the GIF has its own make_demo.py)
# Then the excerpts between <!-- BEGIN:x --> / <!-- END:x --> markers in docs/index.html are rewritten
# from those logs. Run test_demo.sh afterwards.
# Needs what validate_scad.sh needs (OpenSCAD with Manifold, the scad-modeler venv).
# Usage: bash docs/demo/build_demo.sh
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/../.." && pwd)"
SCRIPTS="$REPO/scad-modeler/scripts"
EX="$REPO/scad-modeler/examples/gear_reduction"
OUT="$HERE/assets"
PY="$(bash "$SCRIPTS/resolve_python.sh" --print)"
OPENSCAD="$SCRIPTS/bin/openscad"   # repo shim: reruns OpenSCAD's flaky startup crash
export SCAD_MODELER_SCRIPTS="$SCRIPTS"
mkdir -p "$OUT"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
WORKR="$(cd "$WORK" && pwd -P)"   # macOS: /var -> /private/var

# Logs must not leak this machine's paths: repo -> <repo>, interpreter -> python3, work dir -> <project>
clean() { sed -e "s#$PY#python3#g" -e "s#$REPO#<repo>#g" -e "s#$WORKR/[a-z]*#<project>#g" -e "s#$WORK/[a-z]*#<project>#g" -e "s#$HOME#~#g"; }

cp -R "$EX" "$WORK/bad"
sed -i.orig 's#^center_distance = gear_dist(.*$#center_distance = gear_module * (pinion_teeth + spur_teeth) / 2;  // textbook m(z1+z2)/2 = 38.5#' "$WORK/bad/params.scad"
grep -q 'textbook m(z1+z2)/2' "$WORK/bad/params.scad" || { echo "build_demo: could not plant the 38.5 mm bug" >&2; exit 1; }
rc=0; (cd "$WORK/bad" && SCAD_NO_CACHE=1 bash "$SCRIPTS/validate_scad.sh" --all) > "$WORK/fail.raw" 2>&1 || rc=$?
[ "$rc" -ne 0 ] || { echo "build_demo: 38.5 mm variant PASSED, expected FAIL" >&2; exit 1; }
{ echo "\$ bash validate_scad.sh --all    # params.scad: center_distance = m*(z1+z2)/2 = 38.5 mm"; clean < "$WORK/fail.raw"; echo "[exit $rc]"; } > "$OUT/validate_fail.txt"

cp -R "$EX" "$WORK/ok"
rc=0; (cd "$WORK/ok" && SCAD_NO_CACHE=1 bash "$SCRIPTS/validate_scad.sh" --all) > "$WORK/pass.raw" 2>&1 || rc=$?
[ "$rc" -eq 0 ] || { echo "build_demo: committed example FAILED (rc $rc)" >&2; clean < "$WORK/pass.raw" | tail -20 >&2; exit 1; }
{ echo "\$ bash validate_scad.sh --all    # params.scad: center_distance = gear_dist() = 38.845 mm"; clean < "$WORK/pass.raw"; echo "[exit 0]"; } > "$OUT/validate_pass.txt"

for p in pinion spur; do
    (cd "$WORK/ok" && "$OPENSCAD" --backend=Manifold --export-format binstl -D 'MODE="part"' -D "PART=\"$p\"" \
        -o "$OUT/$p.stl" assembly.scad) > /dev/null 2>&1
done

(cd "$WORK/ok" && "$PY" "$SCRIPTS/check_drawing.py" --part spur --project-dir .) > "$WORK/drawing.raw" 2>&1
clean < "$WORK/drawing.raw" > "$OUT/drawing.txt"
cp "$WORK/ok/build/drawings/spur.svg" "$OUT/spur_drawing.svg"
cp "$EX/jam_vs_gear_dist.gif" "$EX/preview.png" "$OUT/"

# Rewrite the page excerpts from the logs (HTML-escaped, verbatim lines only).
"$PY" - "$OUT" "$REPO/docs/index.html" <<'PYEOF'
import html, re, sys
from pathlib import Path
out, page = Path(sys.argv[1]), Path(sys.argv[2])
fail = (out / "validate_fail.txt").read_text().splitlines()
ok = (out / "validate_pass.txt").read_text().splitlines()
draw = (out / "drawing.txt").read_text().splitlines()

def pick(lines, pats):
    got = [l for l in lines if any(re.search(p, l) for p in pats)]
    assert got, f"no line matches {pats}"
    return got

ex = {
    "fail": [fail[0]] + pick(fail, [r"^FAIL: gear axis", r"centre distance pinion<->spur: axes", r"DECLARED INTERFERENCE",
                                     r"^CHECK_RESULT (mechanics|collisions)=FAIL", r"^COVERAGE:", r"^FAIL: at least one"]),
    "pass": [ok[0]] + pick(ok, [r"^OK: centre distance", r"^\s+PASS\s+'reduction_stage'", r"^CHECK_RESULT (mechanics|collisions)=",
                                 r"^COVERAGE:", r"^All executed checks passed"]),
    "drawing": ["$ python3 check_drawing.py --part spur"] + pick(draw, [r"^PASS: spur"]),
}
text = page.read_text()
for key, lines in ex.items():
    body = html.escape("\n".join(lines), quote=False)
    text, n = re.subn(rf"(<!-- BEGIN:{key} -->).*?(<!-- END:{key} -->)", lambda m: m.group(1) + body + m.group(2), text, flags=re.S)
    assert n == 1, f"marker {key} found {n} times in {page}"
page.write_text(text)
print("excerpts:", {k: len(v) for k, v in ex.items()})
PYEOF
ls -l "$OUT"
