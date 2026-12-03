#!/usr/bin/env bash
set -euo pipefail
KEY="$SCAD_MODELER_SCRIPTS/render_key.py"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cd "$tmp"
export OPENSCAD_VERSION="fixture"
python_cmd=$(bash "$SCAD_MODELER_SCRIPTS/resolve_python.sh" --print)

printf 'cube(10);\n' > model.scad
test -n "$("$python_cmd" "$KEY" key model.scad)"
printf 'include <asset.scad>\n' > model.scad
for spec in 'rands|cube(rands(10,20,1)[0]);' 'text|text("X");' 'textmetrics|echo(textmetrics("X"));'; do
    IFS='|' read -r name code <<< "$spec"
    printf '%s\n' "$code" > asset.scad
    if "$python_cmd" "$KEY" key model.scad > stdout.txt 2> stderr.txt; then
        echo "FAIL: cache key for $name in an included file" >&2
        exit 1
    fi
    test ! -s stdout.txt
    grep -Fq "Render cache bypass: $name()" stderr.txt
done

cacheable() {
    printf '%s\n' "$1" > asset.scad
    key=$("$python_cmd" "$KEY" key model.scad) || { echo "FAIL: missing key for $1" >&2; exit 1; }
    [[ "$key" =~ ^[0-9a-f]{64}$ ]]
}
cacheable 'cube(rands(10,20,1,42)[0]);'
cacheable 'cube(rands(min_value=10,max_value=20,value_count=1,seed=max([2,4]))[0]);'
cacheable 'cube(rands(min(9,10),20,1,max([2,4]))[0]);'
cacheable '// text("comment"); import("missing.stl"); include <missing.scad>'
cacheable '/* textmetrics("comment"); rands(1,2,1); */ cube(1);'
cacheable 'echo("text(\"not code\"); include <missing.scad>"); cube(1);'
printf '%s\n' 'cube(rands(min(9,10),20,1)[0]);' > asset.scad
if "$python_cmd" "$KEY" key model.scad > stdout.txt 2> stderr.txt; then
    echo "FAIL: nested comma counted as a seed" >&2
    exit 1
fi
grep -Fq 'Render cache bypass: rands()' stderr.txt
printf '%s\n' 'include /* text("ignored") */ <asset.scad>' > model.scad
if "$python_cmd" "$KEY" key model.scad > stdout.txt 2> stderr.txt; then
    echo "FAIL: an include with an intervening comment was not scanned" >&2
    exit 1
fi
grep -Fq 'Render cache bypass: rands()' stderr.txt
echo "PASS: render_key_dynamic_inputs"
