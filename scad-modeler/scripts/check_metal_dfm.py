#!/usr/bin/env python3
"""Metal DFM per process: CNC milling and sheet metal, with a DXF flat pattern (P52, 2026-11-29).

A part can pass every print check and still be unmachinable: an inside corner sharper than any end mill, a
pocket deeper than the tool reaches, a hole at 10 x d, a bend that cracks, a hole that tears at a bend.

dfm.json {"parts": {"<name>": {"process": "cnc" | "sheet" | "weld", ...}}}
  cnc   (mesh build/<name>.stl, cut from +Z, or from "tool_axis": [x, y, z]):
        "tool_radius_mm" (required), "tool_length_mm" (required, usable cutting reach),
        "max_hole_depth_ratio" (default 4).
        Sections at the middle of every gap between distinct vertex heights (exact for 2.5D prismatic parts).
        The void reachable from the top at a level is the void of that level and of every level above it.
        Circular voids (all vertices within 2 % of the radius) are holes: depth = entry height - deepest level.
        Other enclosed voids are pockets: depth = top of part - deepest level.
        Inside corners: what a disc of the tool radius cannot sweep in the reachable void (morphological
        opening, holes excluded); material deeper than 0.02 mm (tessellation noise) = FAIL. A sharp 90 deg
        corner leaves R (sqrt 2 - 1); a corner of radius r < R leaves (R - r)(sqrt 2 - 1).
        "setups" [[x, y, z], ...] (optional, P52b): tool approach directions (the tool comes down -d). A face is
        seen from d when its normal . d >= 0 and a ray from its centre along d leaves the part. Faces seen from no
        setup = undercut FAIL; faces lying on the stock bounding box are stock, not checked. Prints the smallest
        number of the declared setups that see every seen face.
  sheet (declared, no mesh): "thickness_mm", "material" (label), "min_bend_radius_mm" (required: from your
        fabricator's bend chart for this material, temper and thickness), "k_factor" (required, 0 < K <= 0.5),
        "width_mm", "flats_mm" [straight lengths between bend tangent lines], "bends" [{"radius_mm" (inside),
        "angle_deg" (bend angle, 90 = L)}] (len = flats - 1), "holes" [{"x_mm" (along the flat), "y_mm",
        "diameter_mm"}], "hole_to_bend_t" (default 4).
        Flat length L = sum flats + sum (pi angle / 180)(r + K t). Hole-to-bend = hole edge to the nearest
        bend zone edge (tangent line) in the flat. Writes build/dfm/<name>_flat.dxf (R12: OUTLINE lines,
        BEND centre lines, holes as circles) for laser / waterjet.
        P52b: every flat >= 4 t (minimum flange); hole edge to blank edge >= 1.574 mm (t <= 0.914) or 3.175 mm;
        a bend with "length_mm" < width_mm ends inside the blank and needs "relief" {"width_mm" >= t / 2,
        "depth_mm" >= t + r + 0.5, measured from the bend line}. Holes need "y_mm". The DXF outline stays the
        blank rectangle (no relief slots, no partial-flange notches).
  weld  (P52b, meshes build/<part>.stl): "parts" [names, every part that can be in the way], "point" [x, y, z]
        (weld root), "torch_dir" (from the weld towards the torch), "torch_diameter_mm", "torch_length_mm",
        "standoff_mm" (nozzle tip to weld) -- all required: torch and nozzle size are your equipment.
        33 rays parallel to the torch axis (axis + 16 at D/2 + 16 at D/4) from the nozzle tip; any material
        within torch_length_mm = FAIL "torch blocked".

Sources (read 2026-11-29):
  max_hole_depth_ratio 4: Protolabs Network (Hubs), "How to design parts for CNC machining",
    https://www.hubs.com/knowledge-base/how-design-parts-cnc-machining/ -- holes "Recommended: 4 times nominal
    diameter" (typical 10, feasible 40).
  inside corner >= tool radius: geometry of a round cutter (same guide: end mills leave a radius; it recommends
    1/3 x cavity depth or larger). tool reach: the same guide, end mills have "a limited cutting length
    (typically 3-4 times their diameter)" -- so the length is the user's tool, required.
  hole_to_bend_t 4 and hole diameter >= t: Protolabs, "Sheet Metal Fabrication Design Guidelines",
    https://www.protolabs.com/services/sheet-metal-fabrication/design-guidelines/ -- features "typically within
    4x material thickness of the bend" deform; "Holes and slots should be a minimum of material thickness in
    diameter".
  K <= 0.5: Protolabs, "The Basics of Bend Radii in Sheet Metal",
    https://protolabs.com/resources/design-tips/the-basics-of-bend-radii-in-sheet-metal -- air bend 0.33,
    bottom bend 0.42, "never exceeds 0.5". No single readable table gives K or the minimum bend radius per
    material and thickness (they vary by temper, tooling and shop), so both are required values.
  (read 2026-11-30) FLANGE_T 4 and hole-to-edge: the Protolabs sheet guide above -- "Minimum flange length on sheet
    metal parts must be at least 4 times the material thickness."; "If a material is 0.036 in. (0.914mm) or
    thinner, the hole should be 0.062 in. (1.574mm) from the material edge; if the material is thicker than
    0.036 in. (0.914mm), the hole should be at least 0.125 in. (3.175mm) from the material edge". Neither says
    where the flange or gap is measured from: the flat between tangent lines and hole edge to blank edge are
    the conservative (shortest) readings.
  bend relief: SendCutSend, "Guide to Designing Bend Reliefs",
    https://sendcutsend.com/blog/guide-to-designing-bend-reliefs/ -- "Relief Width = material thickness / 2";
    "The depth of your relief should be at least the material thickness + the bend radius + .02" (0.5mm)
    measured from the bend line." (0.02 in = 0.508 mm; their own 0.5 mm is used.)
  weld torch size, standoff: no public standard number (equipment-specific), so required.
Not modelled: weld joint types (fillet size, groove prep), weld distortion, side features cut with a T-slot or
lollipop cutter, tool holder collision, burr / thread rules, springback, corner relief where two flanges meet.
shortcut: more than 200 distinct heights (curved floors) are sampled at 200 even levels; a fillet between
levels is missed. Upgrade with an adaptive slice where the reachable void changes.

Usage: python3 check_metal_dfm.py --project-dir . [--dfm dfm.json] [--build-dir build]
Exit: 0 pass, 2 nothing to check, 3 fail, 4 usage.
"""
import argparse
import itertools
import json
import math
import os
import sys

EXIT_OK, EXIT_NONE, EXIT_FAIL, EXIT_USAGE = 0, 2, 3, 4
HOLE_RATIO, HOLE_TO_BEND_T, K_MAX = 4.0, 4.0, 0.5
NOISE_MM, CIRC_DEV, MAX_LEVELS = 0.02, 0.02, 200
FLANGE_T, EDGE_THIN_T, EDGE_THIN_MM, EDGE_MM = 4.0, 0.914, 1.574, 3.175   # Protolabs sheet guide (see docstring)
RELIEF_W_T, RELIEF_CLEAR_MM = 0.5, 0.5                                     # SendCutSend bend relief (see docstring)

try:
    import numpy as np
    import trimesh
    from shapely.geometry import Point, Polygon, box
    from shapely.ops import polygonize, unary_union
except ImportError:
    __import__("mesh_python").reexec()
    print("ERROR: trimesh/shapely not installed. Run: bash scripts/setup_env.sh", file=sys.stderr)
    sys.exit(EXIT_USAGE)


class Usage(Exception):
    pass


def num(p, key, default=None):
    if key not in p:
        if default is None:
            raise Usage(f"{key} is required")
        return float(default)
    try:
        v = float(p[key])
    except (TypeError, ValueError):
        raise Usage(f"{key} is not a number")
    if v <= 0:
        raise Usage(f"{key} must be > 0")
    return v


def parts_of(g):
    return list(getattr(g, "geoms", [g])) if not g.is_empty else []


def section(m, z):
    """Material of the mesh at height z as shapely geometry (even-odd fill of the cut loops)."""
    # trimesh 5.2 mesh.section() kept only the outer loop here (pocket and hole loops lost), so polygonize
    segs = np.round(trimesh.intersections.mesh_plane(m, [0, 0, 1], [0, 0, z])[:, :, :2], 6)
    mat = Polygon()
    for f in polygonize([tuple(map(tuple, s)) for s in segs]):
        mat = mat.symmetric_difference(Polygon(f.exterior))
    return mat


def cnc(name, p, build):
    R, reach = num(p, "tool_radius_mm"), num(p, "tool_length_mm")
    ratio = num(p, "max_hole_depth_ratio", HOLE_RATIO)
    path = os.path.join(build, name + ".stl")
    if not os.path.isfile(path):
        raise Usage(f"no mesh {path}")
    m = trimesh.load(path, force="mesh")
    setups = undercut(m, p["setups"]) if "setups" in p else None   # in the mesh frame, before the tool-axis turn
    axis = np.array(p.get("tool_axis", [0, 0, 1]), float)
    m.apply_transform(trimesh.geometry.align_vectors(axis / np.linalg.norm(axis), [0, 0, 1]))
    zs = np.unique(np.round(m.vertices[:, 2], 4))
    if len(zs) > MAX_LEVELS + 1:
        zs = np.linspace(zs[0], zs[-1], MAX_LEVELS + 1)
    top, pad = zs[-1], 4 * R + 1
    (x0, y0, _), (x1, y1, _) = m.bounds
    big = box(x0 - pad, y0 - pad, x1 + pad, y1 + pad)
    acc, holes, pocket, corner = big, [], (0.0, None), (0.0, None, 0, 0)
    for lo, hi in reversed(list(zip(zs[:-1], zs[1:]))):
        z = (lo + hi) / 2
        mat = section(m, z)
        acc = acc.difference(mat)
        hole_regions = []
        for c in parts_of(acc):
            if np.allclose(c.bounds, big.bounds):
                continue   # the open space around the part
            ctr = np.array(c.centroid.coords[0])
            r = math.sqrt(c.area / math.pi)
            dev = np.abs(np.linalg.norm(np.array(c.exterior.coords) - ctr, axis=1) - r).max()
            if not c.interiors and dev < CIRC_DEV * r:
                hole_regions.append(c)
                h = next((h for h in holes if np.linalg.norm(h["c"] - ctr) < r / 2 and abs(h["d"] - 2 * r) < r / 2), None)
                if h is None:
                    holes.append(dict(c=ctr, d=2 * r, entry=hi, bottom=lo))
                else:
                    h["bottom"] = lo
            elif top - lo > pocket[0]:
                pocket = (top - lo, ctr)
        need = acc.difference(unary_union(hole_regions)) if hole_regions else acc
        swept = need.buffer(-R, quad_segs=64).buffer(R, quad_segs=64)
        for piece in parts_of(need.difference(swept)):
            if piece.distance(mat) > 1e-6:
                continue   # rounded corners of the padding box, not the part
            d = max(Point(v).distance(swept) for v in piece.exterior.coords)
            if d > corner[0]:
                corner = (d, piece.representative_point().coords[0], lo, hi)
    info = [f"tool R {R:g}, reach {reach:g}", f"pocket depth {pocket[0]:.2f}"]
    out = []
    if setups:
        info.append(setups[0])
        out += setups[1:]
    if corner[0] > NOISE_MM:
        (x, y), lo, hi = corner[1], corner[2], corner[3]
        out.append(f"inside corner tighter than the tool: material up to {corner[0]:.2f} mm the R {R:g} tool cannot "
                   f"reach at ({x:.1f}, {y:.1f}) z {lo:.2f}..{hi:.2f} -- Hint: give inside vertical corners a radius "
                   f">= {R:g} (or a dog-bone relief), widen the slot to > {2 * R:g}, or declare a smaller tool")
    if pocket[0] > reach + 1e-9:
        out.append(f"pocket depth {pocket[0]:.2f} > tool reach {reach:g} at ({pocket[1][0]:.1f}, {pocket[1][1]:.1f}) "
                   "-- Hint: make the pocket shallower, machine it from the other side, or declare a longer tool")
    for h in holes:
        depth = h["entry"] - h["bottom"]
        info.append(f"hole d {h['d']:.2f} depth {depth:.2f} ({depth / h['d']:.2f} x d)")
        if depth > ratio * h["d"] + 1e-9:
            out.append(f"hole d {h['d']:.2f} depth {depth:.2f} = {depth / h['d']:.2f} x d > {ratio:g} at "
                       f"({h['c'][0]:.1f}, {h['c'][1]:.1f}) -- Hint: shorten the hole, enlarge it, drill from both "
                       "sides, or set max_hole_depth_ratio to what your shop drills (typical 10)")
    return info, out


def unit(v):
    v = np.array(v, float)
    n = np.linalg.norm(v)
    if v.shape != (3,) or n == 0:
        raise Usage(f"direction {v.tolist()} is not a non-zero [x, y, z]")
    return v / n


def undercut(m, dirs):
    """Faces off the stock box that no setup direction sees: [info, fails...]. A face is seen from d when it
    does not face away from d and a ray from its centre along d leaves the part (a tool coming down -d reaches it)."""
    dirs = [unit(d) for d in dirs]
    if not dirs:
        raise Usage("setups is empty")
    lo, hi = m.bounds
    tri = m.triangles
    stock = (np.isclose(tri, lo, atol=1e-6).all(axis=1) | np.isclose(tri, hi, atol=1e-6).all(axis=1)).any(axis=1)
    idx = np.nonzero(~stock)[0]
    nrm = m.face_normals[idx]
    org = m.triangles_center[idx] + nrm * 1e-3
    ri = trimesh.ray.ray_triangle.RayMeshIntersector(m)
    seen = np.zeros((len(dirs), len(idx)), bool)
    for j, d in enumerate(dirs):
        k = np.nonzero(nrm @ d > -1e-6)[0]
        if len(k):
            seen[j, k] = ~ri.intersects_any(org[k], np.tile(d, (len(k), 1)))
    # shortcut: one ray per face centre, no tool diameter or holder; a big face half in shadow can pass
    blind = ~seen.any(axis=0)
    need = next(n for n in range(1, len(dirs) + 1) for c in itertools.combinations(range(len(dirs)), n)
                if seen[list(c)].any(axis=0)[~blind].all())
    res = [f"setups needed {need} of {len(dirs)}"]
    if blind.any():
        x, y, z = m.triangles_center[idx[blind]][0]
        res.append(f"undercut: {int(blind.sum())} faces not reachable from any setup direction "
                   f"({m.area_faces[idx[blind]].sum():.1f} mm2) e.g. at ({x:.1f}, {y:.1f}, {z:.1f}) -- Hint: add the "
                   "setup direction that sees them to setups, or open the feature to a declared side")
    return res


def weld(name, p, build):
    D, L, s = num(p, "torch_diameter_mm"), num(p, "torch_length_mm"), num(p, "standoff_mm")
    meshes = []
    for n in p["parts"]:
        path = os.path.join(build, n + ".stl")
        if not os.path.isfile(path):
            raise Usage(f"no mesh {path}")
        meshes.append(trimesh.load(path, force="mesh"))
    m = trimesh.util.concatenate(meshes)
    d, pt = unit(p["torch_dir"]), np.array(p["point"], float)
    u = np.cross(d, [1, 0, 0] if abs(d[0]) < 0.9 else [0, 1, 0])
    u /= np.linalg.norm(u)
    v = np.cross(d, u)
    a = np.linspace(0, 2 * math.pi, 16, endpoint=False)
    ring = np.vstack([[[0, 0, 0]]] + [r * (np.outer(np.cos(a), u) + np.outer(np.sin(a), v)) for r in (D / 2, D / 4)])
    org = pt + s * d + ring
    # shortcut: 33 rays along the torch cylinder; an obstacle thinner than the ray spacing (~D/10) slips through
    loc, ray, _ = trimesh.ray.ray_triangle.RayMeshIntersector(m).intersects_location(
        org, np.tile(d, (len(org), 1)), multiple_hits=False)
    dist = (np.reshape(loc, (-1, 3)) - org[ray]) @ d   # no hit at all: loc comes back shape (0,)
    hit = dist <= L
    info = [f"torch d {D:g}, standoff {s:g}, length {L:g}"]
    if not hit.any():
        return info + ["torch clear"], []
    i = int(np.argmin(np.where(hit, dist, np.inf)))
    x, y, z = loc[i]
    return info, [f"torch blocked: {int(hit.sum())} of {len(org)} clearance rays hit material, nearest {dist[i]:.2f} mm "
                  f"from the torch tip at ({x:.1f}, {y:.1f}, {z:.1f}) -- Hint: tilt the torch (torch_dir), weld before "
                  "fitting the part in the way, move it, or declare a smaller torch"]


def sheet(name, p, build):
    t, rmin, w = num(p, "thickness_mm"), num(p, "min_bend_radius_mm"), num(p, "width_mm")
    k = num(p, "k_factor")
    if k > K_MAX:
        raise Usage(f"k_factor {k:g} > {K_MAX:g} (the neutral axis never passes mid-thickness)")
    nt = num(p, "hole_to_bend_t", HOLE_TO_BEND_T)
    flats, bends = [float(f) for f in p.get("flats_mm", [])], p.get("bends", [])
    if not flats or len(bends) != len(flats) - 1:
        raise Usage(f"need flats_mm and len(bends) = len(flats) - 1 (got {len(flats)} flats, {len(bends)} bends)")
    out, zones, x = [], [], 0.0
    for i, f in enumerate(flats, 1):
        if f < FLANGE_T * t - 1e-9:
            out.append(f"flat {i}: {f:.2f} < {FLANGE_T:g} t = {FLANGE_T * t:.2f} (minimum flange) -- Hint: lengthen the "
                       f"flange to >= {FLANGE_T * t:.2f}, or ask your fabricator for a special die")
    for i, (f, b) in enumerate(zip(flats, bends + [None]), 1):
        x += f
        if b is None:
            break
        r, a = num(b, "radius_mm"), num(b, "angle_deg")
        if r < rmin - 1e-9:
            out.append(f"bend {i}: inside radius {r:.2f} < min {rmin:g} for {p.get('material', '?')} t {t:g} -- Hint: "
                       f"raise the bend radius to >= {rmin:g}, or pick a softer temper / thinner sheet")
        bl = float(b.get("length_mm", w))
        if bl < w - 1e-9:
            rel = b.get("relief")
            if rel is None:
                out.append(f"bend {i}: length {bl:.2f} < width {w:g} without a bend relief -- Hint: cut a relief at each "
                           f"end of the bend (width >= {RELIEF_W_T * t:.2f}, depth >= {t + r + RELIEF_CLEAR_MM:.2f} from "
                           "the bend line), or run the bend across the full width; it will tear at the bend ends")
            else:
                rw, rd = num(rel, "width_mm"), num(rel, "depth_mm")
                if rw < RELIEF_W_T * t - 1e-9:
                    out.append(f"bend {i}: relief width {rw:.2f} < t / 2 = {RELIEF_W_T * t:.2f} -- Hint: widen the "
                               f"relief to >= {RELIEF_W_T * t:.2f}")
                if rd < t + r + RELIEF_CLEAR_MM - 1e-9:
                    out.append(f"bend {i}: relief depth {rd:.2f} < t + r + 0.5 = {t + r + RELIEF_CLEAR_MM:.2f} -- Hint: "
                               f"cut the relief >= {t + r + RELIEF_CLEAR_MM:.2f} deep from the bend line")
        ba = math.pi * a / 180 * (r + k * t)
        zones.append((x, x + ba))
        x += ba
    for h in p.get("holes", []):
        hx, hy, d = float(h["x_mm"]), float(h["y_mm"]), num(h, "diameter_mm")
        if d < t - 1e-9:
            out.append(f"hole at x {hx:.2f}: d {d:.2f} < thickness {t:g} -- Hint: make the hole >= {t:g} or drill it after "
                       "cutting")
        gaps = [(max(z0 - (hx + d / 2), (hx - d / 2) - z1), i) for i, (z0, z1) in enumerate(zones, 1)]
        if gaps:
            g, i = min(gaps)
            if g < nt * t - 1e-9:
                out.append(f"hole at x {hx:.2f} (d {d:.2f}): {g:.2f} mm from bend {i} < {nt:g} t = {nt * t:.2f} -- Hint: move "
                           "the hole away from the bend, or add a relief slot; it will deform when bent")
        e = EDGE_THIN_MM if t <= EDGE_THIN_T else EDGE_MM
        ge = min(hx, x - hx, hy, w - hy) - d / 2
        if ge < e - 1e-9:
            out.append(f"hole at x {hx:.2f} (d {d:.2f}): {ge:.2f} mm from the edge < {e:g} for t {t:g} -- Hint: move the "
                       f"hole >= {e:g} mm (hole edge to blank edge) inside the blank; it will distort")
    dxf = os.path.join(build, "dfm", f"{name}_flat.dxf")
    write_dxf(dxf, x, w, zones, p.get("holes", []))
    return [f"t {t:g}, K {k:g}", f"flat length {x:.2f} mm", f"DXF {dxf}"], out


def write_dxf(path, length, width, zones, holes):
    import logging
    import ezdxf
    logging.getLogger("ezdxf").setLevel(logging.ERROR)   # R12 has no $INSUNITS: mm by convention
    os.makedirs(os.path.dirname(path), exist_ok=True)
    doc = ezdxf.new("R12")
    msp = doc.modelspace()
    pts = [(0, 0), (length, 0), (length, width), (0, width)]
    for a, b in zip(pts, pts[1:] + pts[:1]):
        msp.add_line(a, b, dxfattribs={"layer": "OUTLINE"})
    for z0, z1 in zones:
        msp.add_line(((z0 + z1) / 2, 0), ((z0 + z1) / 2, width), dxfattribs={"layer": "BEND"})
    for h in holes:
        msp.add_circle((float(h["x_mm"]), float(h.get("y_mm", 0))), float(h["diameter_mm"]) / 2,
                       dxfattribs={"layer": "OUTLINE"})
    doc.saveas(path)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--project-dir", default=".")
    ap.add_argument("--dfm", default="dfm.json")
    ap.add_argument("--build-dir", default="build")
    a = ap.parse_args()
    p = os.path.join(a.project_dir, a.dfm)
    if not os.path.isfile(p):
        print("SKIP dfm: no dfm.json (no metal process declared)")
        return EXIT_NONE
    try:
        parts = json.load(open(p)).get("parts", {})
    except (ValueError, AttributeError) as e:
        print(f"ERROR: {p}: {e}", file=sys.stderr)
        return EXIT_USAGE
    if not parts:
        print("SKIP dfm: dfm.json declares no parts")
        return EXIT_NONE
    build = os.path.join(a.project_dir, a.build_dir)
    fails = 0
    for name, spec in parts.items():
        proc = spec.get("process")
        try:
            if proc not in ("cnc", "sheet", "weld"):
                raise Usage(f"process {proc!r} (cnc, sheet or weld)")
            info, out = {"cnc": cnc, "sheet": sheet, "weld": weld}[proc](name, spec, build)
        except (Usage, KeyError, TypeError, ValueError) as e:
            print(f"ERROR: part {name}: {e}", file=sys.stderr)
            return EXIT_USAGE
        print(f"{'FAIL' if out else 'OK  '} {name} ({proc}): {'; '.join(info)}")
        for o in out:
            print(f"       {o}")   # one FAIL block per part, like check_stackup.py
        fails += bool(out)
    print(f"DFM: {len(parts)} part(s), {fails} failure(s)")
    return EXIT_FAIL if fails else EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
