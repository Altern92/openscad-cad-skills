#!/usr/bin/env python3
"""Manufacturing drawing (DXF + SVG) and BOM from the rendered mesh, with a self-check (P57).

DRAWING  (--part NAME): reads build/NAME.stl and parts/NAME.scad, writes build/drawings/NAME.dxf and .svg:
  * three orthographic views from mesh silhouettes (projected triangles, unioned): front (X-Z), top (X-Y) and
    side; ISO first angle by default (top view below the front, view from the left to its right),
    --third-angle puts the top view above and the view from the right to its right (ISO 5456-2).
  * drawn edges in each view: sharp mesh edges (dihedral > 20 deg) and contour edges (a cylinder's limb); a piece
    of edge behind a nearer triangle is HIDDEN (dashed, DXF layer HIDDEN_<view>, linetype DASHED), a visible one
    inside the outline is EDGES_<view>; visible lines win where both fall on the same place.
  * optional sections (drawing.json parts.<name>.section {"name": "A", "axis": "Y", "at": 15}, or "sections": [..]
    with one letter each): the cut face from trimesh's mesh section (loops even-odd, so a cavity stays open), 45 deg
    hatch (layer HATCH_<n>), drawn in a row right of the side view; cutting-plane chain line (CUT_<n>), letters and
    two arrows in the section view's viewing direction (ARROW_<n>) in the view where the plane is edge-on; the wall
    runs along each cut face's horizontal and vertical mid-lines are dimensioned (<n>_W1.., <n>_T1..) and
    re-measured by the gate.
  * overall dimensions X / Y / Z (measured bounding box) and every `// EXPECTED_HOLE: [x, y, z, "Z", d]`
    (check_features.py): Ø d as declared, centre position from the datum corner (bounding-box minimum),
    in the view that looks along the hole axis. "hole_dims": "ordinate" puts each view axis's hole coordinates on
    one shared row from a "0" at the datum edge; holes on the same coordinate share one text (key "H1_X+H4_X").
  * declared feature dimensions (drawing.json parts.<name>.features {"STEP": {"axis": "Z", "from": [x, y, z],
    "to": [x, y, z]}}; "_D" suffix prints Ø): the drawing states |to - from| along the axis (front view for X / Z,
    top for Y); the gate measures the mesh surfaces nearest from and to on lines along the axis.
  * detail views (parts.<name>.details [{"letter": "C", "view": "front", "center": [h, v], "radius": r, "scale": 4}],
    centre in the parent view's model axes): circle + letter on the parent (layer DETAIL_C), its lines inside the circle
    enlarged in a row after the sections, label "DETAIL C (4:1)" (key SCALE_C, compared with the declared scale), and
    each linear dimension of the parent view with both ends inside repeated as C_<key> and re-measured.
  * per-dimension tolerances (drawing.json parts.<name>.tolerances {"X": [-0.1, 0.1], "H1_D": "H7"}, keys as the
    drawing's dimension keys; ISO 286 classes from check_fits.py's table) printed after the value, upper deviation
    first: "Ø8.00 H7 +0.015/+0.000". A stackup.json (P45) link with "drawing": "<part>.<key>" must carry the same
    deviations as the drawing, else FAIL.
  * title block: part, material, scale 1:1, units mm, projection label + symbol, general tolerance
    (ISO 2768-m unless drawing.json says otherwise). "standard": "ASME": third angle unless "projection": "first",
    "DIMENSIONING ASME Y14.5-2018", general tolerance "not declared" unless given; still mm (ASME text not read).
  * datum feature symbols: each declared datum gets a filled triangle (DXF SOLID, layer DATUM_<letter>) with its base
    on the feature, pointing out of the material, and a leader to the framed letter (ISO 5459 not read).
  * GD&T only as declared in drawing.json (ISO 1101 feature control frames, drawn as text frames). Nothing is
    invented: no declaration, no frame. Each frame has a leader (layer LEADER_<n>, n = order in "gdt") with an
    arrow on its feature: a face's edge-on line in the front (top for +-Y) view, or a hole's rim.
  * layout: dimension rows sorted shortest-first and the gaps between views widened to fit them; hole labels go
    to the first diagonal spot where they hit no other text (no text box overlaps another).
  Then the gate: every dimension text on the drawing (DXF layer DIM_<key>, SVG data-dim="<key>") is read back
  and compared with a fresh measurement of the STL; a stated value off by more than --tol (0.05 mm), a missing
  or an unknown dimension, or a printed tolerance that is missing, undeclared or differs from drawing.json = FAIL. --check-only skips writing and checks the drawing already on disk (a drawing
  edited by hand, or made before the part changed).

BOM  (--bom): build/drawings/bom.csv for the assembly in layout.scad. One row per part file: qty = number of
  LAYOUT entries using it (an entry whose name is not a parts/*.scad file needs drawing.json "instances"
  {"peg_l": "peg"}; unmapped = exit 4), volume from build/<part>.stl, mass = volume x density (drawing.json
  density_g_cm3, else the `@ <g/cm3>` of the part's EXPECTED_MASS; neither = empty, not guessed). Fasteners from
  fasteners.json, grouped by spec / d / length. Purchased parts: fasteners.json "purchased" bodies (qty 1) and
  drawing.json "purchased" {"bearing": {"designation": "608-2Z", "qty": 2, "mass_g": 12}} -> designation, qty and
  the declared mass or blank (never volume x density).

drawing.json (project root, optional):
  {"projection": "first" | "third", "general_tolerance": "ISO 2768-m",
   "instances": {"peg_l": "peg"},
   "parts": {"plate": {"material": "S235JR", "density_g_cm3": 7.85,
             "datums": {"A": "-Z", "B": "-X"},                     faces +X -X +Y -Y +Z -Z, or "hole1"
             "gdt": [{"symbol": "flatness", "tol_mm": 0.05, "on": "-Z"},
                     {"symbol": "position", "tol_mm": 0.1, "diameter": true, "on": "hole1", "datums": ["A", "B"]}]}}}
  ISO 1101 rules enforced (exit 4): form tolerances (flatness, straightness, circularity, cylindricity) take no
  datum; orientation (perpendicularity, parallelism, angularity) and runout (circular_runout, total_runout)
  need one; flatness goes on a face, circularity / cylindricity on a hole; tol_mm > 0; datums must be declared.

--all (validate_scad.sh --all, only when drawing.json exists): every part in drawing.json "parts"; a drawing
already on disk is re-checked (--check-only), a missing one is made.

NOT DONE: auto-dimensioning beyond the bounding box,
declared holes / features and section mid-line runs, ASME-specific symbols and inch,
jogged ordinate extension lines (coordinates under ~3 mm apart overlap), text-over-line clashes, a stack-up link
checking the nominal as well as the tolerance. Wall runs are read on the mid-lines only: a wall
face lying exactly on a mid-line makes that run ambiguous.

Usage:
  python3 check_drawing.py --part plate [--third-angle] [--check-only] [--tol 0.05] [--project-dir .]
  python3 check_drawing.py --bom [--project-dir .]
  python3 check_drawing.py --all [--project-dir .] [--build-dir build]
Exit codes: 0 PASS, 3 FAIL (drawing disagrees with the mesh), 4 usage / declaration error.
"""
import argparse
import csv
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    import numpy as np
    import trimesh
    from shapely import affinity
    from shapely.geometry import GeometryCollection, LineString, Point, Polygon
    from shapely.ops import linemerge, unary_union
except ImportError:
    __import__("mesh_python").reexec()
    print("ERROR: trimesh/shapely not installed. Run: bash scripts/setup_env.sh", file=sys.stderr)
    sys.exit(4)
from check_features import parse_holes, measure_hole, HOLE_RE
from markers import unparsed
from volume_formula import MASS_RE

EXIT_OK, EXIT_FAIL, EXIT_USAGE = 0, 3, 4
AX = "XYZ"
FACES = ("+X", "-X", "+Y", "-Y", "+Z", "-Z")
# symbol: (class, SVG glyph); ISO 1101 tolerance classes
GDT = {"flatness": ("form", "⏥"), "straightness": ("form", "⏤"), "circularity": ("form", "○"),
       "cylindricity": ("form", "⌭"), "perpendicularity": ("orientation", "⊥"), "parallelism": ("orientation", "∥"),
       "angularity": ("orientation", "∠"), "position": ("location", "⌖"), "circular_runout": ("runout", "↗"),
       "total_runout": ("runout", "⌰")}
TXT = 2.5      # text height, mm
GAP = 25.0     # least space between views; widened to fit the dimension rows that sit in it
SHARP_DEG = 20.0   # dihedral above which a mesh edge is a drawn edge (a $fn >= 18 cylinder's facets stay below)
PIECE = 0.5    # mm: drawn edges are classified visible / hidden in pieces this long
HATCH = 2.0    # mm between section hatch lines
LOOKV = {"Z": (0, 1), "Y": (0, 2), "X": (1, 2)}   # cut plane normal -> (horizontal, vertical) axes of the cut face
LOOK = {"Z": "TOP", "X": "SIDE", "Y": "FRONT"}      # hole axis -> the view that looks along it
FEATV = {"X": "FRONT", "Z": "FRONT", "Y": "TOP"}    # feature dimension axis -> the view it is drawn in
VIEWAX = {"front": ("FRONT", 0, 2), "top": ("TOP", 0, 1), "side": ("SIDE", 1, 2)}   # detail parent: (view, h, v)
FEAT_RE = re.compile(r"(?!H\d+_D$)[A-Z][A-Z0-9]+(_D)?")   # never an automatic key (X, H1_X, A_W1, C_SLOT, SCALE_C)


class Usage(Exception):
    pass


def load_cfg(pdir):
    p = os.path.join(pdir, "drawing.json")
    if not os.path.isfile(p):
        return {}
    try:
        return json.load(open(p, encoding="utf-8"))
    except ValueError as e:
        raise Usage(f"drawing.json is not valid JSON: {e}")


def check_gdt(spec, nholes):
    """ISO 1101 sanity of the declared frames; returns (datums, frames). Raises Usage."""
    feats = set(FACES) | {f"hole{i + 1}" for i in range(nholes)}
    datums = spec.get("datums", {})
    for k, v in datums.items():
        if v not in feats:
            raise Usage(f"datum {k} on '{v}': not a face {FACES} or hole1..hole{nholes}")
    frames = spec.get("gdt", [])
    for g in frames:
        sym, on, ds = g.get("symbol"), g.get("on"), g.get("datums", [])
        if sym not in GDT:
            raise Usage(f"GD&T symbol '{sym}' unknown; use one of {sorted(GDT)}")
        cls = GDT[sym][0]
        if not isinstance(g.get("tol_mm"), (int, float)) or g["tol_mm"] <= 0:
            raise Usage(f"{sym} on {on}: tol_mm must be a number > 0")
        if on not in feats:
            raise Usage(f"{sym}: feature '{on}' unknown; use a face {FACES} or hole1..hole{nholes}")
        if cls == "form" and ds:
            raise Usage(f"{sym} on {on}: a form tolerance takes no datum (ISO 1101)")
        if cls in ("orientation", "runout") and not ds:
            raise Usage(f"{sym} on {on}: an {cls} tolerance needs a datum (ISO 1101)")
        if sym == "flatness" and on not in FACES or sym in ("circularity", "cylindricity") and on in FACES:
            raise Usage(f"{sym} on {on}: flatness goes on a face, circularity / cylindricity on a hole")
        for d in ds:
            if d not in datums:
                raise Usage(f"{sym} on {on}: datum {d} is not declared in \"datums\"")
    return datums, frames


def hole_centre(mesh, h):
    """3D centroid of the smallest cavity contour around the declared axis point (measure_hole's section)."""
    n = np.eye(3)[AX.index(h["axis"])]
    sec = mesh.section(plane_origin=h["point"], plane_normal=n)
    planar, to3d = sec.to_2D()
    p2 = (np.linalg.inv(to3d) @ np.append(h["point"], 1.0))[:2]
    polys = [Polygon(np.asarray(l)[:, :2]).buffer(0) for l in planar.discrete if len(l) >= 3]
    poly = min((p for p in polys if p.contains(Point(p2))), key=lambda p: p.area)
    return (to3d @ [poly.centroid.x, poly.centroid.y, 0.0, 1.0])[:3]


def num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def get_features(spec):
    """drawing.json parts.<name>.features {"STEP": {"axis": "Z", "from": [x, y, z], "to": [x, y, z]}} -> [(name, axis,
    from, to)]. The dimension is the distance along axis between the mesh surfaces nearest from and to."""
    out = []
    for name, f in spec.get("features", {}).items():
        ok = (isinstance(f, dict) and f.get("axis") in AX and all(isinstance(f.get(e), list) and len(f[e]) == 3
                                                                   and all(map(num, f[e])) for e in ("from", "to")))
        if not FEAT_RE.fullmatch(name) or not ok:
            raise Usage(f'feature {name!r}: needs a name like "STEP" / "BOSS_D" (capitals and digits, _D for a '
                        'diameter, not an automatic key like H1_D) and {"axis": "X"|"Y"|"Z", "from": [x, y, z], "to": [x, y, z]}')
        k = AX.index(f["axis"])
        a, b = np.array(f["from"], float), np.array(f["to"], float)
        if abs(b[k] - a[k]) < 1e-6:
            raise Usage(f"feature {name}: from and to are at the same {f['axis']}; the dimension runs along its axis")
        out.append((name, f["axis"], a, b))
    return out


def surface_at(mesh, axis, p):
    """Coordinate along axis of the mesh surface nearest p on the line through p parallel to axis (inf: none),
    read on the cut face of a plane through p (Y = p.y, or X = p.x for a Y feature)."""
    P = "Y" if axis != "Y" else "X"
    hi_, vi = LOOKV[P]
    k = AX.index(axis)
    lo, hi = mesh.bounds
    reg = section_region(mesh, P, p[AX.index(P)], hi_, vi)
    c, other = (0, vi) if k == hi_ else (1, hi_)
    ends = [[lo[k] - 1, p[other]], [hi[k] + 1, p[other]]]
    x = reg.boundary.intersection(LineString(ends if c == 0 else [e[::-1] for e in ends]))
    vals = [q[c] for g in getattr(x, "geoms", [x]) if not g.is_empty for q in g.coords]
    return min(vals, key=lambda v: abs(v - p[k]), default=float("inf"))


def base_dims(lo, hi, holes, feats):
    """Linear dimensions (view, axis, 3D a, 3D b, key): overall size, hole centres from the datum faces, features."""
    dims = [("FRONT", "X", lo, [hi[0], lo[1], lo[2]], "X"), ("FRONT", "Z", lo, [lo[0], lo[1], hi[2]], "Z"),
            ("TOP", "Y", lo, [lo[0], hi[1], lo[2]], "Y")]
    for i, h in enumerate(holes, 1):
        for k in range(3):
            if AX[k] != h["axis"]:
                b = np.array(h["point"], dtype=float)
                a = b.copy(); a[k] = lo[k]          # from the datum face to the hole centre
                dims.append((LOOK[h["axis"]], AX[k], a, b, f"H{i}_{AX[k]}"))
    for name, axis, a, b in feats:
        dims.append((FEATV[axis], axis, a, b, name))
    return dims


def get_details(spec, holes, feats, secs, lo, hi):
    """drawing.json parts.<name>.details [{"letter": "C", "view": "front", "center": [h, v], "radius": r, "scale": 5}]
    (center in the parent view's model axes: front X-Z, top X-Y, side Y-Z) -> [(letter, view, h, v, center, r,
    scale, {"C_<key>": key})]: every linear dimension of that view with both ends inside the circle is repeated."""
    out, used = [], {q[0] for q in secs}
    for d in spec.get("details", []):
        L, v, c, r, sc = (d.get(k) for k in ("letter", "view", "center", "radius", "scale"))
        if not (re.fullmatch(r"[A-Z]", str(L)) and v in VIEWAX and isinstance(c, list) and len(c) == 2
                and all(map(num, c)) and num(r) and r > 0 and num(sc) and sc > 0):
            raise Usage('detail needs {"letter": "C", "view": "front" | "top" | "side", "center": [h, v], '
                        '"radius": > 0, "scale": > 0}')
        if L in used:
            raise Usage(f"detail {L}: letter already used by a section or another detail; give each its own")
        used.add(L)
        V, h_, v_ = VIEWAX[v]
        inside = lambda p: np.hypot(p[h_] - c[0], p[v_] - c[1]) <= r
        keys = {f"{L}_{key}": key for view, _, a, b, key in base_dims(lo, hi, holes, feats)
                if view == V and inside(a) and inside(b)}
        for i, hole in enumerate(holes, 1):
            if LOOK[hole["axis"]] != V:
                continue
            point = hole["point"]
            if np.hypot(point[h_] - c[0], point[v_] - c[1]) + hole["d"] / 2 <= r:
                keys[f"{L}_H{i}_D"] = f"H{i}_D"
        out.append((L, V, h_, v_, np.array(c, float), float(r), float(sc), keys))
    return out


def measure(mesh, holes, secs=(), feats=(), dets=()):
    """Every dimension key the drawing may state -> value measured on the mesh now."""
    lo, hi = mesh.bounds
    m = {AX[i]: float(hi[i] - lo[i]) for i in range(3)}
    for i, h in enumerate(holes, 1):
        flats, _, _, reason = measure_hole(mesh, h["point"], h["axis"], h["d"])
        if flats is None:
            raise Usage(f"hole{i} ({h['axis']} at {h['point']}) cannot be measured: {reason}")
        m[f"H{i}_D"] = flats
        c = hole_centre(mesh, h)
        for k in range(3):
            if AX[k] != h["axis"]:
                m[f"H{i}_{AX[k]}"] = float(c[k] - lo[k])
    for sec in secs:
        m.update({k: float(b - a) for k, (a, b, _) in section_dims(mesh, sec).items()})
    for name, axis, a, b in feats:
        m[name] = abs(surface_at(mesh, axis, b) - surface_at(mesh, axis, a))
    for L, _, _, _, _, _, sc, keys in dets:
        m.update({dk: m[k] for dk, k in keys.items()})
        m["SCALE_" + L] = sc
    return m


def stated(mesh, holes, secs=(), feats=(), dets=()):
    """What the drawing writes: measured bounding box, declared hole Ø and declared centre from the datum corner,
    section wall runs as cut from the mesh."""
    lo, hi = mesh.bounds
    s = {AX[i]: float(hi[i] - lo[i]) for i in range(3)}
    for i, h in enumerate(holes, 1):
        s[f"H{i}_D"] = h["d"]
        for k in range(3):
            if AX[k] != h["axis"]:
                s[f"H{i}_{AX[k]}"] = h["point"][k] - lo[k]
    for sec in secs:
        s.update({k: float(b - a) for k, (a, b, _) in section_dims(mesh, sec).items()})
    for name, axis, a, b in feats:
        s[name] = abs(b[AX.index(axis)] - a[AX.index(axis)])
    for L, _, _, _, _, _, sc, keys in dets:
        s.update({dk: s[k] for dk, k in keys.items()})
        s["SCALE_" + L] = sc
    return s


def text_box(g):
    """(x0, y0, x1, y1) of a text item; width 0.6 x height per character (sans-serif runs ~0.5-0.55)."""
    x, y, s, rot, _, h = g
    w = 0.6 * h * len(s)
    return (x - h, y, x, y + w) if rot else (x, y, x + w, y + h)


class Sheet:
    """Collects primitives once, writes them to DXF (ezdxf R2000, mm) and SVG."""

    def __init__(self):
        self.items = []

    def poly(self, pts, layer):
        self.items.append(("poly", [tuple(map(float, p)) for p in pts], layer))

    def line(self, a, b, layer="DIM"):
        self.items.append(("line", [tuple(map(float, a)), tuple(map(float, b))], layer))

    def circle(self, c, r, layer):
        self.items.append(("circle", (float(c[0]), float(c[1]), float(r)), layer))

    def text(self, p, s, layer="NOTE", rot=0, key=None, h=TXT):
        self.items.append(("text", (float(p[0]), float(p[1]), s, rot, key, h), layer))

    def solid(self, pts, layer):
        self.items.append(("solid", [tuple(map(float, p)) for p in pts], layer))

    def box(self, x0, y0, x1, y1, layer="TITLE"):
        self.poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)], layer)

    def bounds(self):
        pts = []
        for kind, g, _ in self.items:
            if kind in ("poly", "line", "solid"):
                pts += g
            elif kind == "circle":
                pts += [(g[0] - g[2], g[1] - g[2]), (g[0] + g[2], g[1] + g[2])]
            else:
                b = text_box(g)
                pts += [b[:2], b[2:]]
        a = np.array(pts)
        return a.min(0), a.max(0)

    def free(self, spots, w, h, pad=0.4):
        """Index of the first lower-left corner in spots where a w x h text box hits no text on the sheet (else last)."""
        boxes = [text_box(g) for kind, g, _ in self.items if kind == "text"]
        for i, (x, y) in enumerate(spots):
            if all(x + w + pad < b[0] or b[2] + pad < x or y + h + pad < b[1] or b[3] + pad < y for b in boxes):
                return i
        return len(spots) - 1

    def dxf(self, path):
        import logging
        import ezdxf
        logging.getLogger("ezdxf").setLevel(logging.ERROR)
        doc = ezdxf.new("R2000", setup=["linetypes"])
        doc.header["$INSUNITS"] = 4                         # mm
        msp = doc.modelspace()
        for kind, g, layer in self.items:
            if layer not in doc.layers:
                lt = layer.split("_")[0]
                doc.layers.add(layer, linetype={"HIDDEN": "DASHED", "CENTER": "CENTER", "CUT": "CENTER"}.get(lt, "Continuous"))
            a = {"layer": layer}
            if kind == "poly":
                msp.add_lwpolyline(g, close=g[0] == g[-1], dxfattribs=a)
            elif kind == "line":
                msp.add_line(*g, dxfattribs=a)
            elif kind == "circle":
                msp.add_circle(g[:2], g[2], dxfattribs=a)
            elif kind == "solid":
                msp.add_solid(g, dxfattribs=a)
            else:
                x, y, s, rot, key, h = g
                msp.add_text(re.sub(r"[^\x00-\xff]", "", s).strip(), height=h, rotation=rot,
                             dxfattribs=dict(a, insert=(x, y)))
        doc.saveas(path)

    def svg(self, path):
        lo, hi = self.bounds()
        M = 10.0
        W, H = hi[0] - lo[0] + 2 * M, hi[1] - lo[1] + 2 * M
        X = lambda x: x - lo[0] + M
        Y = lambda y: hi[1] - y + M
        esc = lambda s: s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W:.1f}mm" height="{H:.1f}mm" '
               f'viewBox="0 0 {W:.2f} {H:.2f}" font-family="sans-serif">',
               f'<rect width="{W:.2f}" height="{H:.2f}" fill="white"/>']
        thin = 'stroke="#000" stroke-width="0.18"'
        style = {"DIM": thin, "HATCH": thin, "LEADER": thin, "CENTER": thin + ' stroke-dasharray="4 1 1 1"',
                 "CUT": 'stroke="#000" stroke-width="0.35" stroke-dasharray="6 1.5 1 1.5"',
                 "HIDDEN": 'stroke="#000" stroke-width="0.25" stroke-dasharray="2 1"',
                 "SECTION": 'stroke="#000" stroke-width="0.5"'}
        for kind, g, layer in self.items:
            st = style.get(layer.split("_")[0], 'stroke="#000" stroke-width="0.35"')
            if kind == "poly":
                pts = " ".join(f"{X(x):.3f},{Y(y):.3f}" for x, y in g)
                out.append(f'<polyline class="{layer}" points="{pts}" fill="none" {st}/>')
            elif kind == "line":
                (x0, y0), (x1, y1) = g
                out.append(f'<line x1="{X(x0):.3f}" y1="{Y(y0):.3f}" x2="{X(x1):.3f}" y2="{Y(y1):.3f}" {st}/>')
            elif kind == "solid":
                pts = " ".join(f"{X(x):.3f},{Y(y):.3f}" for x, y in g)
                out.append(f'<polygon class="{layer}" points="{pts}" fill="#000" stroke="none"/>')
            elif kind == "circle":
                out.append(f'<circle cx="{X(g[0]):.3f}" cy="{Y(g[1]):.3f}" r="{g[2]:.3f}" fill="none" {st}/>')
            else:
                x, y, s, rot, key, h = g
                dk = f' data-dim="{key}"' if key else ""
                tr = f' transform="rotate({-rot} {X(x):.3f} {Y(y):.3f})"' if rot else ""
                out.append(f'<text x="{X(x):.3f}" y="{Y(y):.3f}" font-size="{h}"{dk}{tr}>{esc(s)}</text>')
        out.append("</svg>")
        open(path, "w", encoding="utf-8").write("\n".join(out) + "\n")


def silhouette(mesh, hi_, hs, vi):
    """Outer outline + through-openings of the mesh seen along the third axis (union of projected triangles)."""
    t = mesh.triangles
    p = np.stack([hs * t[:, :, hi_], t[:, :, vi]], axis=2)
    a = 0.5 * np.abs((p[:, 1, 0] - p[:, 0, 0]) * (p[:, 2, 1] - p[:, 0, 1])
                     - (p[:, 2, 0] - p[:, 0, 0]) * (p[:, 1, 1] - p[:, 0, 1]))
    # shortcut: one shapely union over all non-edge-on triangles; slow above ~200k faces, then batch by tiles
    u = unary_union([Polygon(q) for q in p[a > 1e-9]]).buffer(1e-4).buffer(-1e-4).simplify(1e-4)
    geoms = getattr(u, "geoms", [u])
    rings = []
    for g in geoms:
        rings.append(list(g.exterior.coords))
        rings += [list(r.coords) for r in g.interiors if Polygon(r).area > 0.01]
    return rings


def polylines(g, min_len=0.2):
    return [list(x.coords) for x in getattr(g, "geoms", [g]) if x.geom_type == "LineString" and x.length >= min_len]


def merged(a, b):
    """Segments a[i]-b[i] (2D) unioned and joined into polylines."""
    segs = [LineString([p, q]) for p, q in zip(a, b) if abs(p[0] - q[0]) + abs(p[1] - q[1]) > 1e-9]
    if not segs:
        return GeometryCollection()
    u = unary_union(segs)
    return linemerge(list(getattr(u, "geoms", [u])))


def occluded(mesh, P, hi_, vi, di, ds, eps=0.01, chunk=256):
    """True where a projected triangle covers P's projection (its edges included: a point behind a face's diagonal
    is hidden) and lies more than eps nearer the viewer; P's own faces are at its depth and do not count."""
    t = mesh.triangles
    v0, e1, e2 = t[:, 0][:, [hi_, vi]], (t[:, 1] - t[:, 0])[:, [hi_, vi]], (t[:, 2] - t[:, 0])[:, [hi_, vi]]
    den = e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]
    keep = np.abs(den) > 1e-9                       # edge-on triangles cover nothing
    v0, e1, e2, den, z = v0[keep], e1[keep], e2[keep], den[keep], ds * t[keep][:, :, di]
    out = np.zeros(len(P), bool)
    for s in range(0, len(P), chunk):
        p = P[s:s + chunk]
        q = p[:, [hi_, vi]][:, None, :] - v0[None]
        u = (q[..., 0] * e2[:, 1] - q[..., 1] * e2[:, 0]) / den
        w = (e1[:, 0] * q[..., 1] - e1[:, 1] * q[..., 0]) / den
        inside = (u > -1e-7) & (w > -1e-7) & (u + w < 1 + 1e-7)
        zt = z[:, 0] + u * (z[:, 1] - z[:, 0]) + w * (z[:, 2] - z[:, 0])
        out[s:s + chunk] = (inside & (zt > ds * p[:, di][:, None] + eps)).any(1)
    return out


def view_edges(mesh, rings, hi_, hs, vi, di, ds):
    """Inner visible edges and hidden edges seen from the viewer on side ds (+1 / -1) of axis di, as 2D polylines in
    the silhouette's coordinates (hs * h, v). An edge is drawn when it is sharp (dihedral > SHARP_DEG) or a contour
    (one neighbour face turned to the viewer, the other not: the limb of a cylinder). Each edge is cut into
    PIECE-long pieces; a piece is hidden when a projected triangle covers its midpoint nearer the viewer.
    Visible lines win: hidden pieces on a visible edge or the outline are dropped, and visible pieces on the outline
    are left to the outline."""
    adj = mesh.face_adjacency
    front = mesh.face_normals[:, di] * ds > 1e-6
    sel = (mesh.face_adjacency_angles > np.radians(SHARP_DEG)) | (front[adj[:, 0]] != front[adj[:, 1]])
    E = mesh.vertices[mesh.face_adjacency_edges[sel]]
    if not len(E):
        return [], []
    n = np.maximum(1, np.ceil(np.linalg.norm(E[:, 1] - E[:, 0], axis=1) / PIECE)).astype(int)
    idx = np.repeat(np.arange(len(E)), n)
    k = np.arange(len(idx)) - np.repeat(np.cumsum(n) - n, n)
    d = E[idx, 1] - E[idx, 0]
    A, B = E[idx, 0] + d * (k / n[idx])[:, None], E[idx, 0] + d * ((k + 1) / n[idx])[:, None]
    hid = occluded(mesh, (A + B) / 2, hi_, vi, di, ds)
    A2, B2 = np.stack([hs * A[:, hi_], A[:, vi]], 1), np.stack([hs * B[:, hi_], B[:, vi]], 1)
    outline = unary_union([LineString(r) for r in rings]).buffer(0.05)
    vis = merged(A2[~hid], B2[~hid])
    hidden = merged(A2[hid], B2[hid]).difference(vis.buffer(0.05)).difference(outline)
    return polylines(vis.difference(outline).simplify(1e-4)), polylines(hidden.simplify(1e-4))


def retained_section_edges(mesh, at, hi_, hs, vi, di, ds):
    """Visible edges from the half of the part retained behind the cut, in view coordinates."""
    normal = np.eye(3)[di]
    origin = at * normal
    retained = mesh.slice_plane(origin, -ds * normal)
    if retained is None or not len(retained.faces):
        return []
    retained.merge_vertices()
    rings = silhouette(retained, hi_, hs, vi)
    visible, _ = view_edges(retained, rings, hi_, hs, vi, di, ds)
    return rings + visible


def get_sections(spec, mesh):
    """drawing.json parts.<name>.section {"name": "A", "axis": "X"|"Y"|"Z", "at": mm}, or "sections": [...] ->
    [(name, axis, at), ...]; letters unique."""
    out = []
    for sec in spec.get("sections") or ([spec["section"]] if "section" in spec else []):
        name, axis, at = sec.get("name", "A"), sec.get("axis"), sec.get("at")
        if axis not in AX or isinstance(at, bool) or not isinstance(at, (int, float)) or not re.fullmatch(r"[A-Z]", str(name)):
            raise Usage('section needs {"name": "A" (one capital letter), "axis": "X" | "Y" | "Z", "at": <mm>}')
        lo, hi = mesh.bounds
        k = AX.index(axis)
        if not lo[k] < at < hi[k]:
            raise Usage(f"section {name}: {axis} = {at:g} is outside the part ({lo[k]:g} .. {hi[k]:g})")
        if name in [o[0] for o in out]:
            raise Usage(f"two sections named {name}: give each its own letter")
        out.append((name, axis, float(at)))
    return out


def section_region(mesh, axis, at, hi_, vi):
    """Material cut by the plane <axis> = at, in (p[hi_], p[vi]); cut loops combined even-odd (a loop in a loop is
    a cavity)."""
    k = AX.index(axis)
    o = np.zeros(3)
    o[k] = at
    sec = mesh.section(plane_origin=o, plane_normal=np.eye(3)[k])
    region = Polygon()
    for l in (sec.discrete if sec is not None else []):
        l = np.asarray(l)
        if len(l) >= 3:
            region = region.symmetric_difference(Polygon(l[:, [hi_, vi]]).buffer(0))
    if region.area < 1e-6:
        raise Usage(f"section {axis} = {at:g} cuts no material")
    return region


def section_dims(mesh, sec):
    """Wall thicknesses read on the cut face: material runs along its horizontal mid-line (<name>_W1, W2 ... in
    increasing coordinate) and its vertical mid-line (<name>_T1 ...). {key: (start, end, mid-line coordinate)}."""
    nm, axis, at = sec
    hi_, vi = LOOKV[axis]
    region = section_region(mesh, axis, at, hi_, vi)
    x0, y0, x1, y1 = region.bounds
    xm, ym = (x0 + x1) / 2, (y0 + y1) / 2
    out = {}
    for tag, ln, c, mid in (("W", [(x0 - 1, ym), (x1 + 1, ym)], 0, ym), ("T", [(xm, y0 - 1), (xm, y1 + 1)], 1, xm)):
        runs = sorted(sorted(np.asarray(s, float)[:, c]) for s in polylines(region.intersection(LineString(ln)), 1e-6))
        for i, r in enumerate(runs, 1):
            out[f"{nm}_{tag}{i}"] = (r[0], r[-1], mid)
    return out


def fmt(v):
    return f"{v:.2f}"


def tol_txt(t):
    """(lower, upper, ISO class) -> ' H7 +0.015/+0.000' (upper deviation first)."""
    return (f" {t[2]}" if t[2] else "") + f" {t[1]:+.3f}/{t[0]:+.3f}"


def dim_txt(key, v, tols):
    return ("Ø" if key.endswith("_D") else "") + fmt(v) + (tol_txt(tols[key]) if key in tols else "")


# what a dimension text may say: [Ø]value [ISO class] [upper/lower deviation]
DIM_RE = re.compile(r"Ø?\s*(-?\d+(?:\.\d+)?)(?: ([A-Za-z]{1,2}\d{1,2}))?(?: ([+-]\d+\.\d+)/([+-]\d+\.\d+))?")


def tolerances(spec, s):
    """drawing.json parts.<name>.tolerances {key: [lower, upper] mm | "H7" (ISO 286 class, table in check_fits.py)}
    -> {key: (lower, upper, class or "")}, deviations in mm from the stated value."""
    out = {}
    for key, t in spec.get("tolerances", {}).items():
        if key not in s:
            raise Usage(f"tolerance on {key}: the drawing states no such dimension; use one of {sorted(s)}")
        if isinstance(t, str):
            from check_fits import iso_limits, ISO
            if t not in ISO:
                raise Usage(f"tolerance {key}: unknown ISO 286 class {t!r} (supported: {', '.join(ISO)})")
            try:
                a, b = iso_limits(t, abs(s[key]))
            except ValueError as e:
                raise Usage(f"tolerance {key} {t}: {e}")
            out[key] = (a - abs(s[key]) + 0.0, b - abs(s[key]) + 0.0, t)
        elif (isinstance(t, list) and len(t) == 2 and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in t)
              and t[0] <= t[1]):
            out[key] = (float(t[0]) + 0.0, float(t[1]) + 0.0, "")
        else:
            raise Usage(f"tolerance {key}: give [lower, upper] mm (lower <= upper) or an ISO 286 class like \"H7\"")
    return out


def stack_fails(pdir, part, s, tols):
    """P45 link: a stackup.json link with "drawing": "<part>.<key>" must carry the drawing's tolerance of that key."""
    p = os.path.join(pdir, "stackup.json")
    if not os.path.isfile(p):
        return []
    try:
        chains = json.load(open(p, encoding="utf-8")).get("chains", [])
    except ValueError as e:
        raise Usage(f"stackup.json is not valid JSON: {e}")
    from check_stackup import band
    fails = []
    for c in chains:
        for ln in c.get("links", []):
            ref = str(ln.get("drawing", ""))
            if ref.split(".", 1)[0] != part or "." not in ref:
                continue
            key, where = ref.split(".", 1)[1], f"stackup.json chain {c.get('name', '?')} link {ln.get('name', '?')}"
            if key not in s:
                raise Usage(f"{where}: drawing dimension {ref} does not exist; use {part}.<one of {sorted(s)}>")
            mid, t = band(c.get("name", "?"), ln)
            nom = float(ln["nominal_mm"])
            want = (mid - nom - t, mid - nom + t, "")
            got = tols.get(key)
            if got is None or abs(got[0] - want[0]) > 1e-6 or abs(got[1] - want[1]) > 1e-6:
                fails.append(f"FAIL: {part}: {key} drawing tolerance{tol_txt(got) if got else ' none'} != {where}"
                             f"{tol_txt(want)} -- Hint: the drawing must carry the tolerance the stack-up assumed: set "
                             f"drawing.json parts.{part}.tolerances.{key} = [{want[0]:g}, {want[1]:g}], or change the chain")
    return fails


def make(name, mesh, holes, spec, cfg, third, out_dir, tols):
    lo, hi = mesh.bounds
    size = hi - lo
    secs = get_sections(spec, mesh)
    feats = get_features(spec)
    dets = get_details(spec, holes, feats, secs, lo, hi)
    s = stated(mesh, holes, secs, feats, dets)
    ordinate = spec.get("hole_dims") == "ordinate"
    side_hs = 1 if third else -1      # third: view from the right (+Y to the right); first: from the left (-Y)
    # view: horizontal axis, its sign, vertical axis, depth axis, sign of the depth axis toward the viewer
    geo = {"FRONT": (0, 1, 2, 1, -1), "TOP": (0, 1, 1, 2, 1), "SIDE": (1, side_hs, 2, 0, side_hs)}
    look = LOOK
    for sec in secs:
        geo["SECTION_" + sec[0]] = geo[look[sec[1]]]
    # dimensions first (view, axis, a, b, key), so the gaps between views fit their rows; in each row group the
    # shortest dimension sits nearest the view (extension lines do not cross other dimension texts)
    ords, dims = {}, []     # ordinate: (view, axis) -> [(key, 3D centre)], one shared row per group
    bd = {d[4]: d for d in base_dims(lo, hi, holes, feats)}
    for d in bd.values():
        if ordinate and re.fullmatch(r"H\d+_[XYZ]", d[4]):
            ords.setdefault((d[0], d[1]), []).append((d[4], d[3]))
        else:
            dims.append(d)
    for sec in secs:
        k, (hi_, vi) = AX.index(sec[1]), LOOKV[sec[1]]
        for key, (a_, b_, mid) in section_dims(mesh, sec).items():
            along, across = (hi_, vi) if "_W" in key else (vi, hi_)
            pa = np.zeros(3); pa[k] = sec[2]; pa[across] = mid
            pb = pa.copy(); pa[along], pb[along] = a_, b_
            dims.append(("SECTION_" + sec[0], AX[along], pa, pb, key))
    dims.sort(key=lambda d: abs(s[d[4]]))
    row, nrows, extra = {}, {}, {}
    for v, ax, _, _, key in dims:
        g = (v, AX.index(ax) == geo[v][0])
        row[key] = nrows.get(g, 0)
        nrows[g] = row[key] + 1
    for (v, ax), ks in ords.items():     # outermost row; its texts run along the extension lines, so the gap grows
        g = (v, AX.index(ax) == geo[v][0])
        row[(v, ax)] = nrows.get(g, 0)
        nrows[g] = row[(v, ax)] + 1
        extra[g] = max(0.6 * TXT * len(dim_txt(k, s[k], tols)) for k, _ in ks)
    gap = lambda v, horizontal: max(GAP, 6 * nrows.get((v, horizontal), 0) + 12 + extra.get((v, horizontal), 0))
    org = {"FRONT": (0.0, 0.0),
           "TOP": (0.0, size[2] + gap("TOP", True)) if third else (0.0, -size[1] - gap("FRONT", True)),
           "SIDE": (size[0] + gap("SIDE", False), 0.0)}
    x = org["SIDE"][0] + size[1]
    for sec in secs:            # sections in a row right of the side view
        v = "SECTION_" + sec[0]
        x += gap(v, False)
        org[v] = (x, 0.0)
        x += size[geo[v][0]]
    drow = {}
    for L, V, _, _, _, r, sc, keys in dets:     # detail views after the sections; org = the detail circle's centre
        v = "DETAIL_" + L
        for dk in sorted(keys, key=lambda k: abs(s[k])):
            if keys[dk] not in bd:
                continue
            g = (v, AX.index(bd[keys[dk]][1]) == geo[V][0])
            drow[dk] = nrows.get(g, 0)
            nrows[g] = drow[dk] + 1
        x += gap(v, False)
        org[v] = (x + r * sc, r * sc)
        diameter_widths = [4 + 0.6 * TXT * len(dim_txt(dk, s[dk], tols)) for dk in keys if keys[dk] not in bd]
        x += 2 * r * sc + max(diameter_widths, default=0.0)
    sh = Sheet()

    def to2(view, p):
        hi_, hs, vi, _, _ = geo[view]
        ox, oy = org[view]
        hmin = min(hs * lo[hi_], hs * hi[hi_])
        return np.array([ox + hs * p[hi_] - hmin, oy + p[vi] - lo[vi]])

    for v, (hi_, hs, vi, di, ds) in geo.items():
        ox, oy = org[v]
        hmin = min(hs * lo[hi_], hs * hi[hi_])
        off = lambda r: [(ox + x - hmin, oy + y - lo[vi]) for x, y in r]
        if v.startswith("SECTION_"):
            nm = v[8:]
            sec = [q for q in secs if q[0] == nm][0]
            reg = affinity.affine_transform(section_region(mesh, sec[1], sec[2], hi_, vi),
                                            [hs, 0, 0, 1, ox - hmin, oy - lo[vi]])
            for p in getattr(reg, "geoms", [reg]):
                for r in [p.exterior, *p.interiors]:
                    sh.poly(list(r.coords), v)
            x0, y0, x1, y1 = reg.bounds
            for c in np.arange(x0 - (y1 - y0), x1, HATCH):          # 45 degree hatch lines, clipped to the cut face
                for seg in polylines(reg.intersection(LineString([(c, y0), (c + y1 - y0, y1)])), 1e-6):
                    sh.line(seg[0], seg[-1], "HATCH_" + nm)
            # Material in the cut face hides any projected edges behind it.
            cover = reg.buffer(1e-4)
            for edge in retained_section_edges(mesh, sec[2], hi_, hs, vi, di, ds):
                for seg in polylines(LineString(off(edge)).difference(cover)):
                    sh.poly(seg, "EDGES_" + v)
            sh.text((ox, oy + size[vi] + 3), f"SECTION {nm}-{nm}", h=TXT)
            continue
        rings = silhouette(mesh, hi_, hs, vi)
        for r in rings:
            sh.poly(off(r), "VIEW_" + v)
        vis, hid = view_edges(mesh, rings, hi_, hs, vi, di, ds)
        for l in vis:
            sh.poly(off(l), "EDGES_" + v)
        for l in hid:
            sh.poly(off(l), "HIDDEN_" + v)
        sh.text((ox, oy + size[vi] + 3), v + " VIEW", h=TXT)

    def dim(view, axis, a, b, key, value, n):
        """Linear dimension between 3D points a and b along `axis`, row n below (horizontal) or left (vertical)."""
        horiz = AX.index(axis) == geo[view][0]
        dimension(to2(view, a), to2(view, b), horiz, org[view][1 if horiz else 0], key, value, n)

    def dimension(pa, pb, horiz, base, key, value, n):
        """Dimension between sheet points pa and pb, row n below y = base (horizontal) or left of x = base."""
        if horiz:
            y = base - 8 - 6 * n
            sh.line((pa[0], pa[1]), (pa[0], y - 1)); sh.line((pb[0], pb[1]), (pb[0], y - 1))
            sh.line((pa[0], y), (pb[0], y))
            sh.text(((pa[0] + pb[0]) / 2 - 3, y + 0.8), dim_txt(key, value, tols), "DIM_" + key, key=key)
        else:
            x = base - 8 - 6 * n
            sh.line((pa[0], pa[1]), (x - 1, pa[1])); sh.line((pb[0], pb[1]), (x - 1, pb[1]))
            sh.line((x, pa[1]), (x, pb[1]))
            sh.text((x - 0.8, (pa[1] + pb[1]) / 2 - 3), dim_txt(key, value, tols), "DIM_" + key, rot=90, key=key)

    for v, ax, a, b, key in dims:
        dim(v, ax, a, b, key, s[key], row[key])
    for (v, ax), ks in ords.items():
        # ordinate: "0" at the datum edge, one extension line per distinct coordinate from its hole nearest the row;
        # holes sharing a coordinate share its text (DXF layer DIM_H1_X+H4_X, SVG data-dim="H1_X+H4_X").
        # shortcut: no jogged extension lines, so coordinates under ~3 mm apart overlap; add jogs when one does.
        horiz = AX.index(ax) == geo[v][0]
        n, (ox, oy) = row[(v, ax)], org[v]
        groups = {}
        for key, p in ks:
            groups.setdefault(dim_txt(key, s[key], tols), []).append((key, to2(v, p)))
        groups["0"] = [(None, to2(v, lo))]
        for txt, kp in groups.items():
            keys = "+".join(k for k, _ in kp if k)
            w = 0.6 * TXT * len(txt)
            if horiz:
                y = oy - 8 - 6 * n
                P = min((p for _, p in kp), key=lambda p: p[1])
                sh.line(P, (P[0], y))
                sh.text((P[0] + TXT / 2, y - 1 - w), txt, "DIM_" + keys if keys else "ORD", rot=90, key=keys or None)
            else:
                x = ox - 8 - 6 * n
                P = min((p for _, p in kp), key=lambda p: p[0])
                sh.line(P, (x, P[1]))
                sh.text((x - 1 - w, P[1] - TXT / 2), txt, "DIM_" + keys if keys else "ORD", key=keys or None)
    for i, h in enumerate(holes, 1):
        c = to2(look[h["axis"]], h["point"])
        r = h["d"] / 2
        sh.circle(c, r, "HOLES")
        sh.line((c[0] - r - 2, c[1]), (c[0] + r + 2, c[1]), "CENTER")
        sh.line((c[0], c[1] - r - 2), (c[0], c[1] + r + 2), "CENTER")
        # label block (Ø over holeN) on the first free diagonal spot, stepping outward: no text on text
        lab = dim_txt(f"H{i}_D", s[f"H{i}_D"], tols)
        w = 0.6 * TXT * len(lab)
        spots = []
        for m in range(10):
            for dx, dy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
                corner = c + np.array([dx, dy]) * (0.7 * r + 3 + 4 * m)
                spots.append((corner, (corner[0] + 0.5 if dx > 0 else corner[0] - w - 0.5,
                                       corner[1] if dy > 0 else corner[1] - 5.2), (dx, dy)))
        corner, (x, y), (dx, dy) = spots[sh.free([p for _, p, _ in spots], w, 5.2)]
        sh.line(c + 0.7 * r * np.array([dx, dy]), corner)
        sh.text((x, y + 2.7), lab, f"DIM_H{i}_D", key=f"H{i}_D")
        sh.text((x, y), f"hole{i}", h=1.8)
    for L, V, h_, v_, c, r, sc, keys in dets:
        # detail: circle + letter on the parent view; the parent's lines inside it, enlarged sc times about its centre
        c3 = lo.copy(); c3[h_], c3[v_] = c
        C, D0, R = to2(V, c3), np.array(org["DETAIL_" + L]), r * sc
        disk = Point(C).buffer(r, 64)
        tf = lambda q: D0 + sc * (np.asarray(q) - C)
        for kind, g, layer in list(sh.items):
            if layer not in ("VIEW_" + V, "EDGES_" + V, "HIDDEN_" + V, "HOLES", "CENTER") or kind == "text":
                continue
            g = list(Point(g[:2]).buffer(g[2], 64).exterior.coords) if kind == "circle" else g
            lay = (layer.split("_")[0] + "_" if layer.startswith(("HIDDEN", "CENTER")) else "") + "DETAIL_" + L
            for pl in polylines(LineString(g).intersection(disk), 1e-6):
                sh.poly([tf(q) for q in pl], lay)
        sh.circle(C, r, "DETAIL_" + L)
        sh.text(C + 0.7071 * r + 1, L, "DETAIL_" + L)
        sh.circle(D0, R, "DETAIL_" + L)
        sh.text((D0[0] - R, D0[1] + R + 3), f"DETAIL {L} ({sc:g}:1)", "DIM_SCALE_" + L, key="SCALE_" + L)
        for dk, k in keys.items():
            if k not in bd:
                index = int(k[1:-2]) - 1
                hole = holes[index]
                centre = tf(to2(V, hole["point"]))
                label = dim_txt(dk, s[dk], tols)
                spots = [tuple(D0 + [R + 4, R - TXT * 2 * row]) for row in range(len(holes) + 1)]
                label_at = spots[sh.free(spots, 0.6 * TXT * len(label), TXT)]
                edge = centre + np.array([sc * hole["d"] / 2, 0])
                sh.line(edge, label_at)
                sh.text(label_at, label, f"DIM_{dk}", key=dk)
                continue
            _, axis, a, b, _ = bd[k]
            horiz = AX.index(axis) == geo[V][0]
            dimension(tf(to2(V, a)), tf(to2(V, b)), horiz, D0[1] - R if horiz else D0[0] - R, dk, s[dk], drow[dk])
    for nm, axis, at in secs:   # cutting plane: chain line where the plane is seen edge-on, arrows, letter at both ends
        k = AX.index(axis)
        v = "FRONT" if axis == "Z" else "TOP"
        a, b = lo.copy(), hi.copy()
        a[k] = b[k] = at
        pa, pb = to2(v, a), to2(v, b)
        u = (pb - pa) / np.linalg.norm(pb - pa)
        sh.line(pa - 5 * u, pb + 5 * u, "CUT_" + nm)
        # arrows in the viewing direction of the section view: its viewer sits on side ds of the cut axis, looks -ds
        q = (lo + hi) / 2
        q[k] = at
        q2 = q.copy()
        q2[k] -= geo["SECTION_" + nm][4]
        dv = to2(v, q2) - to2(v, q)
        dv /= np.linalg.norm(dv)
        nrm = np.array([-dv[1], dv[0]])
        for e, sg in ((pa - 5 * u, -1), (pb + 5 * u, 1)):
            tip = e + 6 * dv
            sh.line(e, tip, "ARROW_" + nm)
            sh.poly([tip, tip - 2.5 * dv + 0.8 * nrm, tip - 2.5 * dv - 0.8 * nrm, tip], "ARROW_" + nm)
            spots = [tuple(e + sg * u * j - np.array([0.75, 1.25])) for j in (3, 6, 9, 12, 16, 20)]
            sh.text(spots[sh.free(spots, 1.5, 2.5)], nm, "CUT_" + nm)

    def anchor(on):
        """Point of the feature a GD&T leader ends on: a hole's rim, or the face's edge-on line mid-way."""
        if on.startswith("hole"):
            h = holes[int(on[4:]) - 1]
            return to2(look[h["axis"]], h["point"]) - h["d"] / 2 * np.array([0.7071, 0.7071])
        p = (lo + hi) / 2
        p[AX.index(on[1])] = hi[AX.index(on[1])] if on[0] == "+" else lo[AX.index(on[1])]
        return to2("TOP" if on[1] == "Y" else "FRONT", p)

    # GD&T: datum labels, then one text frame per declared tolerance with a leader to its feature
    datums, frames = check_gdt(spec, len(holes))
    lo2, hi2 = sh.bounds()
    y = lo2[1] - 8
    for d, on in sorted(datums.items()):
        sh.text((lo2[0], y), f"DATUM {d}: {'face ' + on if on in FACES else on.replace('hole', 'hole ')}"); y -= 5
        # datum feature symbol: filled triangle with its base on the feature, leader to the framed letter, outside
        tip = anchor(on)
        if on in FACES:
            n3 = np.zeros(3); n3[AX.index(on[1])] = 1 if on[0] == "+" else -1
            v = "TOP" if on[1] == "Y" else "FRONT"
            out = to2(v, lo + n3) - to2(v, lo)
        else:
            out = np.array([-1.0, -1.0])
        out /= np.linalg.norm(out)
        t = np.array([-out[1], out[0]])
        spots = [tuple(tip + (8.1 + 4 * j) * out - 2.5) for j in range(8)]      # letter box: first spot free of text
        q = np.array(spots[sh.free(spots, 5, 5)]) + 2.5
        sh.solid([tip + 1.5 * t, tip - 1.5 * t, tip + 2.6 * out], f"DATUM_{d}")
        sh.line(tip + 2.6 * out, q - 2.5 * out, f"DATUM_{d}")
        sh.box(q[0] - 2.5, q[1] - 2.5, q[0] + 2.5, q[1] + 2.5, f"DATUM_{d}")
        sh.text((q[0] - 0.75, q[1] - 1.25), d, f"DATUM_{d}")
    for j, g in enumerate(frames, 1):
        cells = [g["symbol"].upper(), ("Ø" if g.get("diameter") else "") + f"{g['tol_mm']:g}"] + list(g.get("datums", []))
        feat = "face " + g["on"] if g["on"] in FACES else g["on"].replace("hole", "hole ")
        s_ = " | ".join(cells) + f"  -> {feat}"
        sh.text((lo2[0] + 1, y), GDT[g["symbol"]][1] + " " + s_, "GDT")
        x1 = lo2[0] + 0.62 * TXT * (len(s_) + 2) + 1
        sh.box(lo2[0], y - 1.2, x1, y + TXT + 1.2, "GDT")
        start, tip = np.array([x1, y + TXT / 2]), anchor(g["on"])
        u = (tip - start) / np.linalg.norm(tip - start)
        nrm = np.array([-u[1], u[0]])
        sh.line(start, tip, f"LEADER_{j}")
        sh.poly([tip, tip - 2.5 * u + 0.8 * nrm, tip - 2.5 * u - 0.8 * nrm, tip], f"LEADER_{j}")
        y -= 6
    # title block, lower right
    asme = cfg.get("standard") == "ASME"
    proj = ("THIRD ANGLE" if third else "FIRST ANGLE") + ("" if asme else " (ISO 5456-2)")
    lines = [f"PART {name}", f"MATERIAL {spec.get('material', 'not declared')}", "SCALE 1:1", "UNITS mm",
             f"GENERAL TOLERANCE {cfg.get('general_tolerance', 'not declared' if asme else 'ISO 2768-m')}", proj]
    lines += ["DIMENSIONING ASME Y14.5-2018"] if asme else []
    lo2, hi2 = sh.bounds()
    x0, y0 = max(hi2[0] - 95, lo2[0]), min(y, lo2[1]) - 6 - 6 * len(lines)
    sh.box(x0, y0, x0 + 95, y0 + 6 * len(lines) + 2)
    for j, l in enumerate(lines):
        sh.text((x0 + 2, y0 + 2 + 6 * (len(lines) - 1 - j)), l, "TITLE")
    # projection symbol (ISO 128:1982 fig. 3 / 5, kept by ISO 5456-2 fig. 4): a truncated cone, small end LEFT in
    # both; its view from the left (two circles) sits right of it in first angle, left of it in third angle
    cx, cy = x0 + 75, y0 + 8
    cone, ends = (cx - 8, cx + 8) if not third else (cx + 8, cx - 8)
    sh.poly([(cone - 5, cy - 2), (cone + 5, cy - 4), (cone + 5, cy + 4), (cone - 5, cy + 2), (cone - 5, cy - 2)], "TITLE")
    sh.circle((ends, cy), 4, "TITLE"); sh.circle((ends, cy), 2, "TITLE")
    sh.line((min(cone, ends) - 7, cy), (max(cone, ends) + 7, cy), "CENTER")
    os.makedirs(out_dir, exist_ok=True)
    sh.dxf(os.path.join(out_dir, name + ".dxf"))
    sh.svg(os.path.join(out_dir, name + ".svg"))


def read_dims(dxf_path, svg_path):
    """{source: {key: text}} as a shop would read the two files."""
    import ezdxf
    out = {}
    msp = ezdxf.readfile(dxf_path).modelspace()
    out[os.path.basename(dxf_path)] = {k: e.dxf.text for e in msp.query("TEXT")
                                       if e.dxf.layer.startswith("DIM_") for k in e.dxf.layer[4:].split("+")}
    svg = open(svg_path, encoding="utf-8").read()
    out[os.path.basename(svg_path)] = {k: t for ks, t in re.findall(r'data-dim="([^"]+)"[^>]*>([^<]*)<', svg)
                                       for k in ks.split("+")}
    return out


def gate(meas, sources, tol, tols):
    fails = []
    for src, dims in sources.items():
        for key in sorted(set(meas) - set(dims)):
            fails.append(f"FAIL: {src}: dimension {key} missing (mesh measures {fmt(meas[key])}) -- Hint: "
                         f"regenerate the drawing (check_drawing.py --part) instead of editing it")
        for key, txt in sorted(dims.items()):
            if key not in meas:
                fails.append(f"FAIL: {src}: dimension {key} = {txt} matches no measured feature -- Hint: "
                             f"declare the feature (EXPECTED_HOLE) or regenerate the drawing")
                continue
            if key.startswith("SCALE_"):
                m = re.fullmatch(r"DETAIL ([A-Z]) \((\d+(?:\.\d+)?):1\)", txt.strip())
                if not m or m.group(1) != key[6:] or abs(float(m.group(2)) - meas[key]) > 1e-9:
                    fails.append(f"FAIL: {src}: {key} label '{txt}', drawing.json declares DETAIL {key[6:]} "
                                 f"({meas[key]:g}:1) -- Hint: regenerate the drawing; set a detail's scale in "
                                 f"drawing.json, never on the drawing")
                continue
            m = DIM_RE.fullmatch(txt.strip())
            if not m:
                fails.append(f"FAIL: {src}: dimension {key} text '{txt}' is not a number -- Hint: regenerate")
                continue
            stated_v = float(m.group(1))
            want, has = tols.get(key), m.group(3) is not None
            if has != (want is not None) or has and (
                    abs(float(m.group(4)) - want[0]) > 5e-4 or abs(float(m.group(3)) - want[1]) > 5e-4
                    or (m.group(2) or "") != want[2]):
                fails.append(f"FAIL: {src}: {key} states tolerance{txt[len(m.group(1)) + txt.find(m.group(1)):] or ' none'}, "
                             f"drawing.json declares{tol_txt(want) if want else ' none'} -- Hint: regenerate the drawing "
                             f"(check_drawing.py --part); declare tolerances in drawing.json, never on the drawing")
            got = meas[key]
            if abs(stated_v - got) > tol:
                fails.append(f"FAIL: {src}: {key} states {txt}, mesh measures {fmt(got)} (tol {tol:g} mm) -- Hint: "
                             f"the drawing is stale or edited, or the model misses its declaration; fix the model "
                             f"or regenerate the drawing, never the number")
    return fails


def drawing(args, cfg):
    stl = os.path.join(args.build_dir, args.part + ".stl")
    scad = os.path.join(args.project_dir, "parts", args.part + ".scad")
    if not os.path.isfile(stl):
        raise Usage(f"no {stl}: render the part first")
    holes = []
    if os.path.isfile(scad):
        bad = unparsed(scad, "EXPECTED_HOLE", HOLE_RE)
        if bad:
            raise Usage(f"cannot read declaration `{bad[0]}` in {scad}: write literal numbers")
        holes = parse_holes(scad)
    mesh = trimesh.load(stl, force="mesh")
    if mesh.is_empty:
        raise Usage(f"{stl} is empty")
    spec = cfg.get("parts", {}).get(args.part, {})
    check_gdt(spec, len(holes))
    secs = get_sections(spec, mesh)
    if spec.get("hole_dims", "ordinate") != "ordinate":
        raise Usage(f"hole_dims {spec['hole_dims']!r}: only \"ordinate\" (default: one row per hole coordinate)")
    std = cfg.get("standard", "ISO")
    if std not in ("ISO", "ASME"):
        raise Usage(f"standard {std!r}: \"ISO\" (default) or \"ASME\"")
    feats = get_features(spec)
    dets = get_details(spec, holes, feats, secs, *mesh.bounds)
    tols = tolerances(spec, stated(mesh, holes, secs, feats, dets))
    for L, _, _, _, _, _, _, keys in dets:      # a detail repeats its parent dimension's tolerance
        tols.update({dk: tols[k] for dk, k in keys.items() if k in tols})
    third = args.third_angle or cfg.get("projection", "third" if std == "ASME" else "first") == "third"
    out_dir = os.path.join(args.build_dir, "drawings")
    dxf, svg = os.path.join(out_dir, args.part + ".dxf"), os.path.join(out_dir, args.part + ".svg")
    if not args.check_only:
        make(args.part, mesh, holes, spec, cfg, third, out_dir, tols)
    elif not (os.path.isfile(dxf) and os.path.isfile(svg)):
        raise Usage(f"--check-only: no {dxf} / {svg}")
    meas = measure(mesh, holes, secs, feats, dets)
    fails = gate(meas, read_dims(dxf, svg), args.tol, tols) + stack_fails(args.project_dir, args.part, meas, tols)
    for f in fails:
        print(f)
    if fails:
        return EXIT_FAIL
    print(f"PASS: {args.part}: {len(meas)} dimensions on {os.path.basename(dxf)} and {os.path.basename(svg)} "
          f"agree with the mesh within {args.tol:g} mm")
    return EXIT_OK


def bom(args, cfg):
    lay = os.path.join(args.project_dir, "layout.scad")
    if not os.path.isfile(lay):
        raise Usage("--bom needs layout.scad (LAYOUT lists the placed instances)")
    names = re.findall(r'^\s*\[\s*"([A-Za-z0-9_]+)"', open(lay, encoding="utf-8").read(), re.M)
    imap = cfg.get("instances", {})
    qty = {}
    for n in names:
        part = n if os.path.isfile(os.path.join(args.project_dir, "parts", n + ".scad")) else imap.get(n)
        if not part:
            raise Usage(f"LAYOUT instance '{n}' has no parts/{n}.scad: map it in drawing.json "
                        f"\"instances\": {{\"{n}\": \"<part file name>\"}}")
        qty[part] = qty.get(part, 0) + 1
    rows = []
    for part in sorted(qty):
        stl = os.path.join(args.build_dir, part + ".stl")
        if not os.path.isfile(stl):
            raise Usage(f"no {stl}: render the parts first")
        vol = abs(float(trimesh.load(stl, force="mesh").volume))
        spec = cfg.get("parts", {}).get(part, {})
        dens = spec.get("density_g_cm3")
        scad = os.path.join(args.project_dir, "parts", part + ".scad")
        if dens is None and os.path.isfile(scad):
            ms = [MASS_RE.match(l) for l in open(scad, encoding="utf-8", errors="replace")]
            dens = next((float(m.group(3)) for m in ms if m), None)
        mass = f"{vol * dens / 1000.0:.2f}" if dens is not None else ""     # mm3 x g/cm3 / 1000 = g
        rows.append([part, qty[part], spec.get("material", ""), f"{vol:.1f}", mass, "part"])
    fpath = os.path.join(args.project_dir, "fasteners.json")
    fj = json.load(open(fpath, encoding="utf-8")) if os.path.isfile(fpath) else {}
    groups = {}
    for f in fj.get("fasteners", []):
        k = (f.get("spec", ""), float(f["d"]), float(f["length"]))
        groups.setdefault(k, []).append(f.get("name", "?"))
    for (spec_, d, L), ns in sorted(groups.items()):
        rows.append([f"M{d:g}x{L:g}", len(ns), "", "", "", f"fastener {spec_}".strip() + f" ({', '.join(ns)})"])
    # purchased parts: fasteners.json "purchased" bodies (1 each) + drawing.json "purchased"; mass only as declared
    purch = {n: {} for n in fj.get("purchased", {})}
    for n, p in cfg.get("purchased", {}).items():
        purch[n] = p
    for n, p in sorted(purch.items()):
        q, m, des = p.get("qty", 1), p.get("mass_g"), p.get("designation", n)
        if (isinstance(q, bool) or not isinstance(q, int) or q < 1 or not isinstance(des, str)
                or m is not None and (isinstance(m, bool) or not isinstance(m, (int, float)) or m < 0)):
            raise Usage(f"purchased {n!r}: give {{\"designation\": str, \"qty\": int >= 1, \"mass_g\": number >= 0 (optional)}}")
        rows.append([des, q, "", "", f"{m:.2f}" if m is not None else "", f"purchased ({n})"])
    out_dir = os.path.join(args.build_dir, "drawings")
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, "bom.csv")
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["item", "qty", "material", "volume_mm3", "mass_g_each", "notes"])
        w.writerows(rows)
    print(f"PASS: {out}: {len(qty)} part file(s), {sum(qty.values())} placed, "
          f"{sum(len(v) for v in groups.values())} fastener(s), {len(purch)} purchased item(s)")
    return EXIT_OK


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--part", help="part name: build/<part>.stl + parts/<part>.scad")
    ap.add_argument("--bom", action="store_true", help="write build/drawings/bom.csv from layout.scad")
    ap.add_argument("--all", action="store_true", help="every part in drawing.json: re-check its drawing on disk, "
                    "or make it when there is none (validate_scad.sh --all)")
    ap.add_argument("--project-dir", default=".")
    ap.add_argument("--build-dir", default=None, help="default <project-dir>/build")
    ap.add_argument("--third-angle", action="store_true", help="third-angle projection (default ISO first angle)")
    ap.add_argument("--check-only", action="store_true", help="check the drawing on disk, do not rewrite it")
    ap.add_argument("--tol", type=float, default=0.05, help="mm a stated dimension may differ from the mesh")
    args = ap.parse_args()
    args.build_dir = args.build_dir or os.path.join(args.project_dir, "build")
    try:
        cfg = load_cfg(args.project_dir)
        if args.bom:
            return bom(args, cfg)
        if args.all:
            if not cfg.get("parts"):
                raise Usage("--all: drawing.json declares no parts")
            rc = EXIT_OK
            for p in sorted(cfg["parts"]):
                ex = all(os.path.isfile(os.path.join(args.build_dir, "drawings", p + e)) for e in (".dxf", ".svg"))
                rc = max(rc, drawing(argparse.Namespace(**dict(vars(args), part=p, check_only=args.check_only or ex)), cfg))
            return rc
        if not args.part:
            raise Usage("give --part NAME or --bom")
        return drawing(args, cfg)
    except Usage as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return EXIT_USAGE


if __name__ == "__main__":
    sys.exit(main())
