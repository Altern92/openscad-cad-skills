#!/usr/bin/env python3
"""Metal DFM per process: CNC milling and sheet metal, with a DXF flat pattern (P52, 2026-11-29).

A part can pass every print check and still be unmachinable: an inside corner sharper than any end mill, a
pocket deeper than the tool reaches, a hole at 10 x d, a bend that cracks, a hole that tears at a bend.

dfm.json {"parts": {"<name>": {"process": "cnc" | "sheet", ...}}}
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
  sheet (declared, no mesh): "thickness_mm", "material" (label), "min_bend_radius_mm" (required: from your
        fabricator's bend chart for this material, temper and thickness), "k_factor" (required, 0 < K <= 0.5),
        "width_mm", "flats_mm" [straight lengths between bend tangent lines], "bends" [{"radius_mm" (inside),
        "angle_deg" (bend angle, 90 = L)}] (len = flats - 1), "holes" [{"x_mm" (along the flat), "y_mm",
        "diameter_mm"}], "hole_to_bend_t" (default 4).
        Flat length L = sum flats + sum (pi angle / 180)(r + K t). Hole-to-bend = hole edge to the nearest
        bend zone edge (tangent line) in the flat. Writes build/dfm/<name>_flat.dxf (R12: OUTLINE lines,
        BEND centre lines, holes as circles) for laser / waterjet.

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
Not modelled: welding (access, joint types), undercuts / side features, multi-setup planning, tool holder
collision, burr / thread rules, bend relief, springback, minimum flange length.
shortcut: more than 200 distinct heights (curved floors) are sampled at 200 even levels; a fillet between
levels is missed. Upgrade with an adaptive slice where the reachable void changes.

Usage: python3 check_metal_dfm.py --project-dir . [--dfm dfm.json] [--build-dir build]
Exit: 0 pass, 2 nothing to check, 3 fail, 4 usage.
"""
import argparse
import json
import math
import os
import sys

EXIT_OK, EXIT_NONE, EXIT_FAIL, EXIT_USAGE = 0, 2, 3, 4
HOLE_RATIO, HOLE_TO_BEND_T, K_MAX = 4.0, 4.0, 0.5
NOISE_MM, CIRC_DEV, MAX_LEVELS = 0.02, 0.02, 200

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
    for i, (f, b) in enumerate(zip(flats, bends + [None]), 1):
        x += f
        if b is None:
            break
        r, a = num(b, "radius_mm"), num(b, "angle_deg")
        if r < rmin - 1e-9:
            out.append(f"bend {i}: inside radius {r:.2f} < min {rmin:g} for {p.get('material', '?')} t {t:g} -- Hint: "
                       f"raise the bend radius to >= {rmin:g}, or pick a softer temper / thinner sheet")
        ba = math.pi * a / 180 * (r + k * t)
        zones.append((x, x + ba))
        x += ba
    for h in p.get("holes", []):
        hx, d = float(h["x_mm"]), num(h, "diameter_mm")
        if d < t - 1e-9:
            out.append(f"hole at x {hx:.2f}: d {d:.2f} < thickness {t:g} -- Hint: make the hole >= {t:g} or drill it after "
                       "cutting")
        gaps = [(max(z0 - (hx + d / 2), (hx - d / 2) - z1), i) for i, (z0, z1) in enumerate(zones, 1)]
        if gaps:
            g, i = min(gaps)
            if g < nt * t - 1e-9:
                out.append(f"hole at x {hx:.2f} (d {d:.2f}): {g:.2f} mm from bend {i} < {nt:g} t = {nt * t:.2f} -- Hint: move "
                           "the hole away from the bend, or add a relief slot; it will deform when bent")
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
            if proc not in ("cnc", "sheet"):
                raise Usage(f"process {proc!r} (cnc or sheet)")
            info, out = (cnc if proc == "cnc" else sheet)(name, spec, build)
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
