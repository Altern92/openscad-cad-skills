#!/usr/bin/env bash
# Audit A8 rest (2026-11-30): a panel WITH its M3 boss passed for an attachment point declared on the plain
# panel 40 mm away -- the point is material and the part is not a bare block. The checker now requires a
# feature (boss wall, hole, step) within tol_mm of the point. The same point on the boss, and a point next to
# a through hole, still pass.
set -uo pipefail
OPENSCAD=${OPENSCAD:-openscad}
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT; cd "$t"
cat > panel.scad <<'S'
$fa = 2; $fs = 0.3;
difference() {
    union() {
        cube([3, 60, 40], center = true);
        translate([4.5, 20, 15]) rotate([0, 90, 0]) cylinder(d = 8, h = 6, center = true);  // the M3 boss
    }
    translate([0, -20, 10]) rotate([0, 90, 0]) cylinder(d = 3.4, h = 10, center = true);  // a through hole
}
S
"$OPENSCAD" --backend=Manifold --render -o panel.stl panel.scad >/dev/null 2>&1 || { echo "render failed"; exit 1; }
a() { echo '[{"name": "panel_to_post", "part": "panel", "at": '"$1"', "feature": "m3_boss", "min_material_mm": 2.0}]' > a.json
      o=$(python3 "$SCAD_MODELER_SCRIPTS/check_attachment.py" --attachments a.json panel.stl 2>&1); rc=$?; }
fail=0
a '[0, -20, -12]'; [ $rc -eq 3 ] && grep -Eq '^FAIL.*panel_to_post.*panel.*only plain block material within 5 mm.*Hint: move the declared point' <<< "$o" \
    || { echo "point on the plain panel, boss elsewhere, passed (rc $rc): $o"; fail=1; }
a '[4.5, 20, 15]'; [ $rc -eq 0 ] || { echo "point on the boss failed (rc $rc): $o"; fail=1; }
a '[0, -20, 13]'; [ $rc -eq 0 ] || { echo "point 3 mm from a through hole failed (rc $rc): $o"; fail=1; }
exit $fail
