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
echo "PASS: render_key_dynamic_inputs"
