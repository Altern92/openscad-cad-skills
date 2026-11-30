#!/usr/bin/env python3
"""Manufacturing drawing (DXF + SVG) and BOM from the rendered mesh, with a self-check (P57).

DRAWING  (--part NAME): reads build/NAME.stl and parts/NAME.scad, writes build/drawings/NAME.dxf and .svg:
  * three orthographic views from mesh silhouettes (projected triangles, unioned): front (X-Z), top (X-Y) and
    side; ISO first angle by default (top view below the front, view from the left to its right),
    --third-angle puts the top view above and the view from the right to its right (ISO 5456-2).
  * overall dimensions X / Y / Z (measured bounding box) and every `// EXPECTED_HOLE: [x, y, z, "Z", d]`
    (check_features.py): Ø d as declared, centre position from the datum corner (bounding-box minimum),
    in the view that looks along the hole axis.
  * title block: part, material, scale 1:1, units mm, projection label + symbol, general tolerance
    (ISO 2768-m unless drawing.json says otherwise).
  * GD&T only as declared in drawing.json (ISO 1101 feature control frames, drawn as text frames). Nothing is
    invented: no declaration, no frame.
  Then the gate: every dimension text on the drawing (DXF layer DIM_<key>, SVG data-dim="<key>") is read back
  and compared with a fresh measurement of the STL; a stated value off by more than --tol (0.05 mm), a missing
  or an unknown dimension = FAIL. --check-only skips writing and checks the drawing already on disk (a drawing
  edited by hand, or made before the part changed).

BOM  (--bom): build/drawings/bom.csv for the assembly in layout.scad. One row per part file: qty = number of
  LAYOUT entries using it (an entry whose name is not a parts/*.scad file needs drawing.json "instances"
  {"peg_l": "peg"}; unmapped = exit 4), volume from build/<part>.stl, mass = volume x density (drawing.json
  density_g_cm3, else the `@ <g/cm3>` of the part's EXPECTED_MASS; neither = empty, not guessed). Fasteners from
  fasteners.json, grouped by spec / d / length.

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

NOT DONE: hidden lines, section views, inner visible edges (only the outer silhouette and through-openings are
drawn), auto-dimensioning beyond the bounding box and declared holes, leaders from frames to features (a frame
names its feature in text), ASME Y14.5 variant, tolerance values per dimension (the general tolerance applies).

Usage:
  python3 check_drawing.py --part plate [--third-angle] [--check-only] [--tol 0.05] [--project-dir .]
  python3 check_drawing.py --bom [--project-dir .]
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
    from shapely.geometry import Point, Polygon
    from shapely.ops import unary_union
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
GAP = 25.0     # space between views (room for 3 dimension rows)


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


def measure(mesh, holes):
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
    return m


def stated(mesh, holes):
    """What the drawing writes: measured bounding box, declared hole Ø and declared centre from the datum corner."""
    lo, hi = mesh.bounds
    s = {AX[i]: float(hi[i] - lo[i]) for i in range(3)}
    for i, h in enumerate(holes, 1):
        s[f"H{i}_D"] = h["d"]
        for k in range(3):
            if AX[k] != h["axis"]:
                s[f"H{i}_{AX[k]}"] = h["point"][k] - lo[k]
    return s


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

    def box(self, x0, y0, x1, y1, layer="TITLE"):
        self.poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)], layer)

    def bounds(self):
        pts = []
        for kind, g, _ in self.items:
            if kind in ("poly", "line"):
                pts += g
            elif kind == "circle":
                pts += [(g[0] - g[2], g[1] - g[2]), (g[0] + g[2], g[1] + g[2])]
            else:
                pts += [(g[0], g[1]), (g[0] + 0.6 * g[5] * len(g[2]), g[1] + g[5])]
        a = np.array(pts)
        return a.min(0), a.max(0)

    def dxf(self, path):
        import logging
        import ezdxf
        logging.getLogger("ezdxf").setLevel(logging.ERROR)
        doc = ezdxf.new("R2000")
        doc.header["$INSUNITS"] = 4                         # mm
        msp = doc.modelspace()
        for kind, g, layer in self.items:
            if layer not in doc.layers:
                doc.layers.add(layer)
            a = {"layer": layer}
            if kind == "poly":
                msp.add_lwpolyline(g, close=g[0] == g[-1], dxfattribs=a)
            elif kind == "line":
                msp.add_line(*g, dxfattribs=a)
            elif kind == "circle":
                msp.add_circle(g[:2], g[2], dxfattribs=a)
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
        style = {"DIM": 'stroke="#000" stroke-width="0.18"', "CENTER": 'stroke="#000" stroke-width="0.18" '
                 'stroke-dasharray="4 1 1 1"'}
        for kind, g, layer in self.items:
            st = style.get(layer, 'stroke="#000" stroke-width="0.35"')
            if kind == "poly":
                pts = " ".join(f"{X(x):.3f},{Y(y):.3f}" for x, y in g)
                out.append(f'<polyline class="{layer}" points="{pts}" fill="none" {st}/>')
            elif kind == "line":
                (x0, y0), (x1, y1) = g
                out.append(f'<line x1="{X(x0):.3f}" y1="{Y(y0):.3f}" x2="{X(x1):.3f}" y2="{Y(y1):.3f}" {st}/>')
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


def fmt(v):
    return f"{v:.2f}"


def make(name, mesh, holes, spec, cfg, third, out_dir):
    lo, hi = mesh.bounds
    size = hi - lo
    # view: (horizontal axis, its sign, vertical axis), placement of the view's lower-left corner
    side_hs = 1 if third else -1      # third: view from the right (+Y to the right); first: from the left (-Y)
    views = {"FRONT": (0, 1, 2, (0.0, 0.0)),
             "TOP": (0, 1, 1, (0.0, size[2] + GAP) if third else (0.0, -size[1] - GAP)),
             "SIDE": (1, side_hs, 2, (size[0] + GAP, 0.0))}
    look = {"Z": "TOP", "X": "SIDE", "Y": "FRONT"}
    sh = Sheet()

    def to2(view, p):
        hi_, hs, vi, (ox, oy) = views[view]
        hmin = min(hs * lo[hi_], hs * hi[hi_])
        return np.array([ox + hs * p[hi_] - hmin, oy + p[vi] - lo[vi]])

    for v, (hi_, hs, vi, (ox, oy)) in views.items():
        hmin = min(hs * lo[hi_], hs * hi[hi_])
        for r in silhouette(mesh, hi_, hs, vi):
            sh.poly([(ox + x - hmin, oy + y - lo[vi]) for x, y in r], "VIEW_" + v)
        sh.text((ox, oy + size[vi] + 3), v + " VIEW", h=TXT)
    rows = {}           # dimension rows used per (view, side)

    def dim(view, axis, a, b, key, value, prefix=""):
        """Linear dimension between 3D points a and b along `axis`, below (horizontal) or left (vertical) of the view."""
        hi_, hs, vi, (ox, oy) = views[view]
        n = rows.get((view, axis), 0)
        rows[(view, axis)] = n + 1
        pa, pb = to2(view, a), to2(view, b)
        if AX.index(axis) == hi_:
            y = oy - 8 - 6 * n
            sh.line((pa[0], pa[1]), (pa[0], y - 1)); sh.line((pb[0], pb[1]), (pb[0], y - 1))
            sh.line((pa[0], y), (pb[0], y))
            sh.text(((pa[0] + pb[0]) / 2 - 3, y + 0.8), prefix + fmt(value), "DIM_" + key, key=key)
        else:
            x = ox - 8 - 6 * n
            sh.line((pa[0], pa[1]), (x - 1, pa[1])); sh.line((pb[0], pb[1]), (x - 1, pb[1]))
            sh.line((x, pa[1]), (x, pb[1]))
            sh.text((x - 0.8, (pa[1] + pb[1]) / 2 - 3), prefix + fmt(value), "DIM_" + key, rot=90, key=key)

    s = stated(mesh, holes)
    dim("FRONT", "X", lo, [hi[0], lo[1], lo[2]], "X", s["X"])
    dim("FRONT", "Z", lo, [lo[0], lo[1], hi[2]], "Z", s["Z"])
    dim("TOP", "Y", lo, [lo[0], hi[1], lo[2]], "Y", s["Y"])
    for i, h in enumerate(holes, 1):
        v = look[h["axis"]]
        c = to2(v, h["point"])
        r = h["d"] / 2
        sh.circle(c, r, "HOLES")
        sh.line((c[0] - r - 2, c[1]), (c[0] + r + 2, c[1]), "CENTER")
        sh.line((c[0], c[1] - r - 2), (c[0], c[1] + r + 2), "CENTER")
        sh.line((c[0] + 0.7 * r, c[1] + 0.7 * r), (c[0] + r + 4, c[1] + r + 4))
        sh.text((c[0] + r + 4.5, c[1] + r + 4), "Ø" + fmt(s[f"H{i}_D"]), f"DIM_H{i}_D", key=f"H{i}_D")
        sh.text((c[0] + r + 4.5, c[1] + r + 0.5), f"hole{i}", h=1.8)
        for k in range(3):
            if AX[k] != h["axis"]:
                b = np.array(h["point"], dtype=float)
                a = b.copy(); a[k] = lo[k]          # from the datum face to the hole centre
                dim(v, AX[k], a, b, f"H{i}_{AX[k]}", s[f"H{i}_{AX[k]}"])

    # GD&T: datum labels, then one text frame per declared tolerance
    datums, frames = check_gdt(spec, len(holes))
    lo2, hi2 = sh.bounds()
    y = lo2[1] - 8
    for d, on in sorted(datums.items()):
        sh.text((lo2[0], y), f"DATUM {d}: {'face ' + on if on in FACES else on.replace('hole', 'hole ')}"); y -= 5
    for g in frames:
        cells = [g["symbol"].upper(), ("Ø" if g.get("diameter") else "") + f"{g['tol_mm']:g}"] + list(g.get("datums", []))
        feat = "face " + g["on"] if g["on"] in FACES else g["on"].replace("hole", "hole ")
        s_ = " | ".join(cells) + f"  -> {feat}"
        sh.text((lo2[0] + 1, y), GDT[g["symbol"]][1] + " " + s_, "GDT")
        sh.box(lo2[0], y - 1.2, lo2[0] + 0.62 * TXT * (len(s_) + 2) + 1, y + TXT + 1.2, "GDT")
        y -= 6
    # title block, lower right
    proj = "THIRD ANGLE (ISO 5456-2)" if third else "FIRST ANGLE (ISO 5456-2)"
    lines = [f"PART {name}", f"MATERIAL {spec.get('material', 'not declared')}", "SCALE 1:1", "UNITS mm",
             f"GENERAL TOLERANCE {cfg.get('general_tolerance', 'ISO 2768-m')}", proj]
    lo2, hi2 = sh.bounds()
    x0, y0 = max(hi2[0] - 95, lo2[0]), min(y, lo2[1]) - 6 - 6 * len(lines)
    sh.box(x0, y0, x0 + 95, y0 + 6 * len(lines) + 2)
    for j, l in enumerate(lines):
        sh.text((x0 + 2, y0 + 2 + 6 * (len(lines) - 1 - j)), l, "TITLE")
    # projection symbol (truncated cone): side view + end view; first angle end view right, third left
    cx, cy = x0 + 75, y0 + 8
    cone, ends = (cx - 8, cx + 8) if not third else (cx + 8, cx - 8)
    sh.poly([(cone - 5, cy - 4), (cone + 5, cy - 2), (cone + 5, cy + 2), (cone - 5, cy + 4), (cone - 5, cy - 4)], "TITLE")
    sh.circle((ends, cy), 4, "TITLE"); sh.circle((ends, cy), 2, "TITLE")
    os.makedirs(out_dir, exist_ok=True)
    sh.dxf(os.path.join(out_dir, name + ".dxf"))
    sh.svg(os.path.join(out_dir, name + ".svg"))


def read_dims(dxf_path, svg_path):
    """{source: {key: text}} as a shop would read the two files."""
    import ezdxf
    out = {}
    msp = ezdxf.readfile(dxf_path).modelspace()
    out[os.path.basename(dxf_path)] = {e.dxf.layer[4:]: e.dxf.text for e in msp.query("TEXT")
                                       if e.dxf.layer.startswith("DIM_")}
    svg = open(svg_path, encoding="utf-8").read()
    out[os.path.basename(svg_path)] = dict(re.findall(r'data-dim="([^"]+)"[^>]*>([^<]*)<', svg))
    return out


def gate(meas, sources, tol):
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
            try:
                stated_v = float(txt.replace("Ø", "").strip())
            except ValueError:
                fails.append(f"FAIL: {src}: dimension {key} text '{txt}' is not a number -- Hint: regenerate")
                continue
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
    third = args.third_angle or cfg.get("projection") == "third"
    out_dir = os.path.join(args.build_dir, "drawings")
    dxf, svg = os.path.join(out_dir, args.part + ".dxf"), os.path.join(out_dir, args.part + ".svg")
    if not args.check_only:
        make(args.part, mesh, holes, spec, cfg, third, out_dir)
    elif not (os.path.isfile(dxf) and os.path.isfile(svg)):
        raise Usage(f"--check-only: no {dxf} / {svg}")
    meas = measure(mesh, holes)
    fails = gate(meas, read_dims(dxf, svg), args.tol)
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
    groups = {}
    if os.path.isfile(fpath):
        for f in json.load(open(fpath, encoding="utf-8")).get("fasteners", []):
            k = (f.get("spec", ""), float(f["d"]), float(f["length"]))
            groups.setdefault(k, []).append(f.get("name", "?"))
    for (spec_, d, L), ns in sorted(groups.items()):
        rows.append([f"M{d:g}x{L:g}", len(ns), "", "", "", f"fastener {spec_}".strip() + f" ({', '.join(ns)})"])
    out_dir = os.path.join(args.build_dir, "drawings")
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, "bom.csv")
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["item", "qty", "material", "volume_mm3", "mass_g_each", "notes"])
        w.writerows(rows)
    print(f"PASS: {out}: {len(qty)} part file(s), {sum(qty.values())} placed, "
          f"{sum(len(v) for v in groups.values())} fastener(s)")
    return EXIT_OK


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--part", help="part name: build/<part>.stl + parts/<part>.scad")
    ap.add_argument("--bom", action="store_true", help="write build/drawings/bom.csv from layout.scad")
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
        if not args.part:
            raise Usage("give --part NAME or --bom")
        return drawing(args, cfg)
    except Usage as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return EXIT_USAGE


if __name__ == "__main__":
    sys.exit(main())
