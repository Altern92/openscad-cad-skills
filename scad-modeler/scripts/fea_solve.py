#!/usr/bin/env python3
"""One mesh level of check_fea.py (P51): mesh (fea_mesh.py, separate process), linear elasticity with scikit-fem
P2 tetrahedra, CG + pyamg (rigid-body modes as near-nullspace), stress at the element vertices.
Runs only in the optional FEA venv. Units mm, N, MPa. Prints one JSON line:
  {"dofs", "capped": true} when the level has more DOFs than job["max_dofs"] (nothing assembled), else
  {"dofs", "capped": false, "vm", "at", "umax", "u_at", "tets"}: peak von Mises outside the singular zone
  (job["singular_mm"] from any fixed DOF or loaded face) and max |u| at the nodes.
  job["modal"] (P59, check_dynamics.py): no loads; {"dofs", "capped": false, "f_hz", "tets"}: the lowest job["modes"]
  natural frequencies of K phi = w^2 M phi (density job["rho_kg_m3"]) with the fixed DOFs removed.
Usage: fea_solve.py <job.json> (written by check_fea.py)
"""
import json
import os
import subprocess
import sys
import tempfile

import numpy as np
from scipy.sparse.linalg import cg
from scipy.spatial import cKDTree
from skfem import Basis, ElementTetP2, ElementVector, FacetBasis, LinearForm, MeshTet, asm, condense
from skfem.helpers import sym_grad
from skfem.models.elasticity import lame_parameters, linear_elasticity, linear_stress

AX = {"x": 0, "y": 1, "z": 2}


def inside(s, X):
    """Selector (check_fea.py) -> bool mask over points X (3, n)."""
    tol = float(s.get("tol", 0.01))
    if "plane" in s:
        return np.abs(X[AX[s["plane"]]] - float(s["at"])) <= tol
    lo, hi = (np.array(v, dtype=float)[:, None] for v in s["box"])
    return np.all((X >= lo - tol) & (X <= hi + tol), axis=0)


def von_mises(s):
    return np.sqrt(0.5 * ((s[0, 0] - s[1, 1]) ** 2 + (s[1, 1] - s[2, 2]) ** 2 + (s[2, 2] - s[0, 0]) ** 2)
                   + 3 * (s[0, 1] ** 2 + s[1, 2] ** 2 + s[0, 2] ** 2))


def mesh_level(job):
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "m.npz")
        ref = json.dumps(job["refine"]) if job.get("refine") else "-"
        r = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "fea_mesh.py"),
                            job["stl"], str(job["h"]), ref, out], capture_output=True, text=True)
        if r.returncode:
            sys.exit(f"meshing failed: {r.stderr.strip()[-400:]}")
        with np.load(out) as z:
            return MeshTet(z["p"].T.copy(), z["t"].T.copy())


def main(path):
    job = json.load(open(path))
    m = mesh_level(job)
    # shortcut: the cap is checked after meshing, so a very small h still costs gmsh RAM; estimate from volume / h^3 if that bites
    dofs = 3 * (m.p.shape[1] + m.edges.shape[1])       # P2 vector: 3 per vertex + 3 per edge
    if dofs > job["max_dofs"]:
        print(json.dumps({"dofs": int(dofs), "capped": True}))
        return
    basis = Basis(m, ElementVector(ElementTetP2()), intorder=2)    # exact for straight P2 tets
    lam, mu = lame_parameters(job["E"], job["nu"])
    K = asm(linear_elasticity(lam, mu), basis)
    comp = np.empty(basis.N, dtype=int)
    for i in range(3):
        comp[basis.nodal_dofs[i]] = i
        comp[basis.edge_dofs[i]] = i
    X = basis.doflocs
    near = []                                          # points the singular zone is measured from
    D = []
    for s in job["fixed"]:
        sel = inside(s, X) & np.isin(comp, [AX[a] for a in s.get("dof", "xyz")])
        if not sel.any():
            sys.exit(f"fixed selector {s} selects no node")
        D.append(np.nonzero(sel)[0])
        near.append(X[:, sel])
    D = np.unique(np.concatenate(D))
    if job.get("modal"):                               # P59: K phi = w^2 M phi, lowest modes by shift-invert at 0
        from scipy.sparse.linalg import eigsh
        from skfem import BilinearForm
        from skfem.helpers import dot
        rho = job["rho_kg_m3"] * 1e-12                 # kg/m3 -> t/mm3: with N, mm, MPa gives w in rad/s
        M = asm(BilinearForm(lambda u, v, w: rho * dot(u, v)), basis)
        Kc, Mc = condense(K, M, D=D, expand=False)
        w2 = eigsh(Kc.tocsc(), k=job["modes"], M=Mc.tocsc(), sigma=0, which="LM", return_eigenvectors=False)
        f_hz = np.sqrt(np.clip(np.sort(w2), 0, None)) / (2 * np.pi)
        print(json.dumps({"dofs": int(basis.N), "capped": False, "f_hz": f_hz.round(4).tolist(), "tets": int(m.t.shape[1])}))
        return
    f = np.zeros(basis.N)
    for s in job["loads"]:
        fac = m.facets_satisfying(lambda x: inside(s, x), boundaries_only=True)
        P = m.p[:, m.facets[:, fac]]                   # (3, 3 vertices, nfac)
        area = 0.5 * np.linalg.norm(np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0], axis=0), axis=0).sum()
        if area <= 0:
            sys.exit(f"load selector {s} selects no boundary face")
        tr = np.array(s["force_N"], dtype=float) / area    # uniform traction, MPa = N / mm2

        @LinearForm
        def load(v, w, tr=tr):
            return tr[0] * v[0] + tr[1] * v[1] + tr[2] * v[2]
        f += asm(load, FacetBasis(m, basis.elem, facets=fac, intorder=2))
        near.append(P.reshape(3, -1))
    Kc, fc, _, I = condense(K, f, D=D)
    xi, ci = X[:, I], comp[I]
    B = np.zeros((len(I), 6))                          # rigid-body modes: AMG is ~3x slower without them
    for k in range(3):
        B[ci == k, k] = 1
    B[ci == 0, 3], B[ci == 1, 3] = -xi[1][ci == 0], xi[0][ci == 1]
    B[ci == 1, 4], B[ci == 2, 4] = -xi[2][ci == 1], xi[1][ci == 2]
    B[ci == 2, 5], B[ci == 0, 5] = -xi[0][ci == 2], xi[2][ci == 0]
    import pyamg
    ml = pyamg.smoothed_aggregation_solver(Kc.tocsr(), B=B, max_coarse=2000)
    x, info = cg(Kc, fc, M=ml.aspreconditioner(), rtol=1e-10, maxiter=3000)
    if info:
        sys.exit("CG did not converge: the part may be free to move (fix every rigid motion) or badly meshed")
    u = np.zeros(basis.N)
    u[I] = x
    # P2 displacement -> stress linear per element: evaluate at the 4 vertices of every element
    bv = Basis(m, basis.elem, quadrature=(np.array([[0., 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]), np.ones(4) / 24))
    S = np.asarray(linear_stress(lam, mu)(sym_grad(bv.interpolate(u)))).reshape(3, 3, -1)
    Pn = np.asarray(bv.global_coordinates()).reshape(3, -1)
    vm = von_mises(S)
    sing = job["singular_mm"]
    ok = cKDTree(np.concatenate(near, axis=1).T).query(Pn.T, distance_upper_bound=sing)[0] >= sing
    if not ok.any():
        sys.exit(f"singular_mm {sing:g} excludes the whole part: lower it")
    i = np.flatnonzero(ok)[np.argmax(vm[ok])]
    U = np.linalg.norm(u[basis.nodal_dofs], axis=0)
    j = int(np.argmax(U))
    print(json.dumps({"dofs": int(basis.N), "capped": False, "vm": float(vm[i]), "at": Pn[:, i].round(3).tolist(),
                      "umax": float(U[j]), "u_at": m.p[:, j].round(3).tolist(), "tets": int(m.t.shape[1])}))


if __name__ == "__main__":
    main(sys.argv[1])
