#!/usr/bin/env python3
"""P58: synthetic positioned assembly of N parts, to measure and regression-test checker scale.

Writes <out>/build/positioned/pNNN.stl (10 mm boxes and r5 x 10 cylinders on a 30 mm grid, so most
pairs are far apart) and <out>/joints.json ({"contacts": []}). Optional planted pairs, each an extra
10 mm box next to a grid part along +X:
  --overlap K  K boxes sunk 1 mm into their neighbour       -> UNINTENDED INTERFERENCE
  --touch K    K boxes 0.03 mm from their neighbour         -> CANDIDATE INTENTIONAL TOUCH
  --near K     K boxes 0.15 mm from their neighbour         -> NEAR MISS note
  --clear K    K boxes 0.25 mm from their neighbour (just outside --near-miss-tolerance 0.2) -> silent
--sections S sets mesh detail (cylinder sections, 4*S faces; boxes subdivided to at least as many).
--scad writes an OpenSCAD project instead (parts/pNNN.scad, assembly.scad with the MODE/PART switch), the
same boxes and cylinders on the same grid, to time validate_scad.sh --all (renders, render cache).
Usage: synth_assembly.py OUT_DIR N [--sections S] [--overlap K] [--touch K] [--near K] [--clear K] [--scad]
"""
import argparse
import json
import math
import os

import trimesh


def box(sections):
    m = trimesh.creation.box((10, 10, 10))
    while len(m.faces) < 4 * sections:   # same face count as a cylinder of that many sections
        m = m.subdivide()
    return m


def write_scad(a):
    os.makedirs(os.path.join(a.out, "parts"), exist_ok=True)
    side, calls = math.ceil(math.sqrt(a.n)), []
    for i in range(a.n):
        x, y = 30.0 * (i % side), 30.0 * (i // side)
        body = f"cylinder(r=5, h=10, $fn={a.sections})" if i % 2 else "cube([10, 10, 10])"
        hdr = "// EXPECTED_BBOX: [10, 10, 10]\n// EXPECTED_THROUGH_HOLES: 0\n// NO_JOINT: synthetic\n"
        with open(os.path.join(a.out, "parts", f"p{i:03d}.scad"), "w") as f:
            f.write(hdr + f"module p{i:03d}() translate([{5 if i % 2 else 0}, {5 if i % 2 else 0}, 0]) {body};\np{i:03d}();\n")
        calls.append(f'if (MODE == "assembly" || PART == "p{i:03d}") translate([{x}, {y}, 0]) p{i:03d}();')
    with open(os.path.join(a.out, "assembly.scad"), "w") as f:
        f.write('MODE = is_undef(MODE) ? "assembly" : MODE;\nPART = is_undef(PART) ? "" : PART;\n'
                + "".join(f"use <parts/p{i:03d}.scad>\n" for i in range(a.n)) + "\n".join(calls) + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("n", type=int)
    ap.add_argument("--sections", type=int, default=32, help="cylinder sections; boxes are subdivided to as many faces")
    for k in ("overlap", "touch", "near", "clear"):
        ap.add_argument("--" + k, type=int, default=0)
    ap.add_argument("--scad", action="store_true", help="write parts/*.scad + assembly.scad, no STLs")
    a = ap.parse_args()
    if a.scad:
        return write_scad(a)
    pos = os.path.join(a.out, "build", "positioned")
    os.makedirs(pos, exist_ok=True)
    side = math.ceil(math.sqrt(a.n))
    for i in range(a.n):
        x, y = 30.0 * (i % side), 30.0 * (i // side)
        if i % 2:   # cylinders on odd slots; planted boxes go next to the even (box) slots
            m = trimesh.creation.cylinder(radius=5, height=10, sections=a.sections)
            m.apply_translation((x + 5, y + 5, 5))
        else:
            m = box(a.sections)
            m.apply_translation((x + 5, y + 5, 5))
        m.export(os.path.join(pos, f"p{i:03d}.stl"))
    slot = 0
    for kind, gap in (("overlap", -1.0), ("touch", 0.03), ("near", 0.15), ("clear", 0.25)):
        for j in range(getattr(a, kind)):
            i = 2 * slot   # a box slot
            slot += 1
            assert i < a.n, "not enough box slots for the planted pairs"
            x, y = 30.0 * (i % side), 30.0 * (i // side)
            m = box(a.sections)
            m.apply_translation((x + 10 + gap + 5, y + 5, 5))
            m.export(os.path.join(pos, f"{kind}{j}_p{i:03d}.stl"))
    with open(os.path.join(a.out, "joints.json"), "w") as f:
        json.dump({"contacts": []}, f)


if __name__ == "__main__":
    main()
