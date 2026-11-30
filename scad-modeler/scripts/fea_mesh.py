#!/usr/bin/env python3
"""STL -> linear tetrahedra with gmsh, for check_fea.py (P51). Runs ONLY in the optional FEA venv and in its own
process: gmsh is GPL-2.0+, so it is never imported by the MIT-licensed checkers (fea_solve.py starts this script
as a subprocess). Recipe from the P51 spike: classifySurfaces 40 deg -> createGeometry -> volume -> HXT.
Faceted cylinders become one smooth patch; gmsh is not bit-reproducible (0.1-1 % jitter between runs).

Usage: fea_mesh.py <in.stl> <h> <refine.json | -> <out.npz>   (refine: {"center": [x, y, z], "radius": r, "h": h_in})
"""
import json
import math
import sys

import gmsh
import numpy as np


def main(stl, h, refine, out):
    h = float(h)
    ball = None if refine == "-" else json.loads(refine)
    gmsh.initialize()
    gmsh.option.setNumber("General.Terminal", 0)
    gmsh.merge(stl)
    gmsh.model.mesh.classifySurfaces(40 * math.pi / 180, True, True, math.pi)
    gmsh.model.mesh.createGeometry()
    loop = gmsh.model.geo.addSurfaceLoop([e[1] for e in gmsh.model.getEntities(2)])
    gmsh.model.geo.addVolume([loop])
    gmsh.model.geo.synchronize()
    gmsh.option.setNumber("Mesh.MeshSizeMax", h)
    gmsh.option.setNumber("Mesh.MeshSizeFromCurvature", 0)
    if ball:
        f = gmsh.model.mesh.field.add("Ball")
        cx, cy, cz = ball["center"]
        for k, v in (("XCenter", cx), ("YCenter", cy), ("ZCenter", cz), ("Radius", ball["radius"]),
                     ("VIn", ball["h"]), ("VOut", h), ("Thickness", ball["radius"])):
            gmsh.model.mesh.field.setNumber(f, k, float(v))
        gmsh.model.mesh.field.setAsBackgroundMesh(f)
        gmsh.option.setNumber("Mesh.MeshSizeExtendFromBoundary", 0)
    gmsh.option.setNumber("Mesh.Algorithm3D", 10)
    gmsh.option.setNumber("General.NumThreads", 0)
    gmsh.model.mesh.generate(3)
    tags, coord, _ = gmsh.model.mesh.getNodes()
    _, en = gmsh.model.mesh.getElementsByType(4)
    gmsh.finalize()
    if len(en) == 0:
        sys.exit("gmsh made no tetrahedra (STL not closed or not manifold?)")
    idx = np.full(int(tags.max()) + 1, -1, dtype=np.int64)
    idx[tags.astype(np.int64)] = np.arange(len(tags))
    used, t = np.unique(idx[en.astype(np.int64)], return_inverse=True)
    np.savez(out, p=coord.reshape(-1, 3)[used], t=t.reshape(-1, 4))


if __name__ == "__main__":
    main(*sys.argv[1:5])
