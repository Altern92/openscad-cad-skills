# P41 rest fixture builder. argv: out_dir bolt_length [nut_h|none]
#   two plates z 0..10 and 10..20 with O11 clearance holes; M10 (coarse P 1.5) through-bolt from z 20 down,
#   nut bearing face at shank distance 20 (the stack), nut 8 mm high: protrusion = length - 28, 2P = 3.0.
import json, sys, trimesh
out, L = sys.argv[1], float(sys.argv[2])
nut_h = None if len(sys.argv) > 3 and sys.argv[3] == "none" else 8
def plate(z0, z1):
    b = trimesh.creation.box(bounds=[[-20, -20, z0], [20, 20, z1]])
    c = trimesh.creation.cylinder(radius=5.5, height=z1 - z0 + 2, sections=96); c.apply_translation([0, 0, (z0 + z1) / 2])
    return b.difference(c, engine="manifold")
plate(0, 10).export(f"{out}/lower.stl"); plate(10, 20).export(f"{out}/upper.stl")
f = {"name": f"M10x{L:g} bolt", "start": [0, 0, 20], "axis": [0, 0, -1], "d": 10, "length": L,
     "head_d": 16, "head_h": 6.4, "nut_at": 20}
if nut_h:
    f["nut_h"] = nut_h
json.dump([f], open(f"{out}/f.json", "w"))
