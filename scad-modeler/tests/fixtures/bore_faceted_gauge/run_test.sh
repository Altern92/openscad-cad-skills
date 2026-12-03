#!/usr/bin/env bash
# A nominal D5 OpenSCAD cylinder has a 32-sided opening, not a circular STL wall.
set -euo pipefail
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cd "$tmp"
cat > part.scad <<'SCAD'
$fn=32;
module plate() {
    difference() {
        translate([-5,-5,0]) cube([10,10,5]);
        translate([0,0,-1]) cylinder(d=5,h=7);
    }
}
plate();
if (web) rotate([0,0,11.25]) translate([2.42,-.025,1.3]) cube([.16,.05,.1]);
SCAD
printf '%s\n' '[{"part":"part","name":"D5","start":[0,0,-0.95],"end":[0,0,5.95],"diameter":5}]' > bores.json
run() {
    "$OPENSCAD" -q --backend=Manifold -D "web=$1" -o part.stl part.scad
    python3 "$SCAD_MODELER_SCRIPTS/check_bore_reachability.py" --bores bores.json part.stl
}
export OPENSCAD="${OPENSCAD:-openscad}"
if ! result=$(run false 2>&1) || ! grep -q '^OK:' <<< "$result"; then
    printf '%s\n' "$result" >&2
    exit 1
fi
if result=$(run true 2>&1) || ! grep -q '3D gauge.*intersects' <<< "$result"; then
    printf '%s\n' "$result" >&2
    exit 1
fi
echo 'PASS: D5 faceting accepted and off-axis web rejected'
