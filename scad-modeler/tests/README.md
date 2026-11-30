# Regression suite for this skill's own checker scripts

Added 2026-08-22. Until now, every new `check_*.py` was tested once
against a synthetic fixture built in a scratch directory, then the
fixture was deleted after the commit — real, but throwaway, verification.
An independent deep-research pass (asked specifically to find real
precedent for improving this skill, not to restate its own design)
flagged this directly: a "labeled regression corpus" and "deterministic
regression fixtures ... run automatically ... to instantly catch any
change that unexpectedly alters validation behavior" were named as
concrete, actionable gaps. This directory is that.

**This tests the SKILL's own scripts, not a user's project.** Not wired
into `validate_scad.sh` (which validates a *project*). Run it after
changing anything in `../scripts/`:

```bash
bash tests/run_all.sh
```

## Exit codes are NOT uniform across checkers — read this before writing a fixture

A trap worth stating plainly: **half the checkers use exit 1 for a failure, half
use exit 3.** This was found the hard way — two fixtures written in one session
both assumed 3 and both failed, for no reason other than the assumption.

| Exit code | Checkers |
|---|---|
| **1** on failure | `check_assumptions`, `check_connectivity`, `check_dimensions`, `check_features`, `check_plan`, `check_service_envelope` |
| **3** on failure | `check_step`, `check_attachment`, `check_bore_reachability`, `check_collisions`, `check_intake`, `check_rules`, `check_subfeature_overlap` |
| 4 on usage/runtime error | most checkers |
| 2 = degraded | `check_collisions` only — **treat as not checked, not as pass** |

`motion_sweep.py`, `check_margin_provenance.py`, `check_param_context.py`,
`check_printability.py` and `check_dependencies.py` compute their own codes —
read the docstring of the one you are testing rather than guessing.

**Do not "fix" this by changing the codes.** `validate_scad.sh` and any
user-side script branch on these values; a silent renumbering would break them.
The correct move when adding a checker is to document its code and add a fixture
that pins it.

When writing a fixture, do not assume — derive the expected code by running the
checker once and reading what it actually returns. That is what caught both
mistakes above.

## Adding a fixture

1. Create `fixtures/<descriptive_name>/`.
2. Put whatever `.scad` (and `params.scad`, `parts/`, etc.) the checker
   under test needs in it. Prefer a **direct reproduction of a real
   `INCIDENTS.json` incident** where one exists — that's both a real test
   and a permanent record that the specific bug can't silently come back.
3. Write `run_test.sh`: a self-contained script that renders whatever it
   needs (via `$OPENSCAD`, defaulting to `openscad`), runs the checker
   under test via `$SCAD_MODELER_SCRIPTS/check_x.py` (exported by
   `run_all.sh`), compares the actual exit code (and, where useful, a
   specific string in the output — see `collisions_candidate_touch/` for
   an example) against what the fixture is supposed to prove, and exits
   0 if it matches, 1 with a clear message if it doesn't. Clean up any
   rendered `.stl` it created.
4. `chmod +x run_test.sh`, then `bash run_all.sh` to confirm it's picked
   up and passes.

Cover BOTH directions where practical — a fixture proving the checker
fails on the real bad case, and a second one proving it passes on the
fixed/good case (see the `_fail`/`_pass` pairs below). A suite that only
ever exercises the failing path can't tell "the check works" from "the
check always fails."

## Current fixtures

| Fixture | Proves |
|---|---|
| `margin_provenance_fail` / `_pass` | `check_margin_provenance.py` catches the real `jackshaft_bearing_wall_at_diff` incident shape (INCIDENTS.json, 2026-08-18) and passes once fixed |
| `param_context_fail` / `_pass` | `check_param_context.py` catches the real `axle_d` incident shape (INCIDENTS.json, 2026-08-18) and passes once fixed |
| `scad_lint_computed_default_fail` / `scad_lint_rounded_standard_fail` / `scad_lint_clean_pass` | `check_scad_lint.py` (P2): beam `len = 211` computed by one call and omitted by another (INCIDENTS.json 2026-09-04), 1U 44.5 vs 44.45 (2026-08-23), and no false fire on comments, strings, exact values or fully-passed defaults |
| `topology_sealed_hole_fail` / `topology_cases` | `check_topology.py` (P12): a bore sealed by a 0.4 mm skin fails; matching count passes; no declaration SKIPs; an open mesh fails |
| `validate_lint_topology_wired` | both checks report `CHECK_RESULT` lines and set the verdict in single-file and `--all` mode |
| `libs_lock` | `env_gate.py` (P14): `--write-lock` pins BOSL2 by version and other libraries by tree hash; a different installed version or tree is env=FAIL; no lock, no check |
| `validate_libs_state_and_warning` | the state file records library versions; a preflight stopped by a WARNING is not reported as a failed assert() |
| `printability_overhang_fail` | `check_printability.py` flags a genuinely steep (77°) overhang |
| `printability_wall_fail` | `check_printability.py` flags a genuinely thin (0.3mm) wall |
| `assembly_sequence` | `check_assembly_sequence.py` (P35): open box + block + lid PASS with an order; a pin sealed in a closed housing FAILs "trapped" (exit 3); the same pin in `assembly.json` `inserted_before` PASSes and is named; no positioned STLs SKIP; two plates sharing a face slide apart (contact is not collision) |
| `fits` | `check_fits.py` (P32/P36): clearance 0.2 PASS; hole 0.3 mm too small FAIL; ISO H7/g6 in class PASS, hole outside H7 and peg outside g6 FAIL; undeclared 0.2 mm gap over 100 mm2 WARNs (exit 0), `--strict` FAILs, a declared pair and a 2 mm gap do not; no fits SKIP; unknown part name exit 4; `mate()` from patterns.scad renders to the declared clearance |
| `printability_bed_volume` | P38: part bbox vs `--bed` (default 256³); too big FAILs and says when a 90° turn fits |
| `printability_overhang_region` | P38: overhang reported per region (area, centre); a true-45° cone, a 45.5° wedge (inside the 1° facet tolerance) and a sub-1 mm² nub pass |
| `printability_bridge` | P38: flat ceiling carried both sides FAILs above 5 mm, passes at 4 mm; a one-sided shelf stays an UNSUPPORTED OVERHANG |
| `printability_bed_warp` | P38: sharp corners on the plate face print `WARN: BED CONTACT` (exit stays 0); a rounded footprint prints none |
| `strength_formulas` | `check_strength.py` wave 2 (AC-E1..E4): screw thread strip-out, Lamé press-fit hoop stress (X-Y vs Z by axis) and beam transverse shear each agree with the hand number in the fixture header, FAIL over the limit, and a derived (0.6 x tensile) shear limit only WARNs |
| `strength_snap_column` | `check_strength.py` P43/P44: snap arm strain 1.5yh/L², deflection and mating force, datasheet strain FAIL vs none WARN, layer ratio for an upright arm; column Euler/Johnson on mesh sections (I_min from a 4x8 strut), K factor, gap FAIL; usage errors exit 4 |
| `stackup_chain` | `check_stackup.py` P45: worst case and RSS gaps against min/max, ISO H7/g6 at 20 mm = 0.007..0.041, asymmetric deviations, method rss WARN vs worst FAIL, no file SKIP, usage exit 4, `validate_scad.sh --all` wiring |
| `metal_fatigue_bolt_weld` | `check_metal_strength.py` P53-P55: steel shaft Marin/Kf with Goodman 2.05 / Gerber 2.40 / ASME 2.43, FAIL at 1.80, aluminium with datasheet Sf at N cycles; M12 10.9 joint C 0.194, n0/nL/np/nf, separation + fatigue FAIL; fillet weld group primary + torsional secondary shear 142.7 vs 0.30 x E70, bending, butt throat; no file SKIP, 8 usage errors exit 4, `validate_scad.sh --all` wiring |
| `fea_gates` | `check_fea.py` P51 verdicts with a stub solver (no FEA venv needed): converged series PASS (safety 200 / 51.3 = 3.90), jitter 40 -> 46 -> 46.5 and clamp 61 -> 71 -> 88 are NOT CONVERGED (both of the last two pairs must change < 5 %, exit 5), safety 1.48 < 2 and max_disp FAIL with the location in the Hint, level over `max_dofs` / the default 400000 = WARN NOT CHECKED: DOF cap, missing venv / no fea.json SKIP (exit 2), 6 usage errors exit 4 |
| `dynamics_gates` | `check_dynamics.py` P59 without the FEA venv: cylinder J vs 1/2 m r^2 (-0.010 %), the same 50 mm off the axis vs + m d^2, box about its end vs m(a^2+b^2)/12 + m(a/2)^2 (all within 0.02 %); arm torque (1e-5 + J) 500 + 0.25 = 0.519 N m vs motor 0.6 FAILs (safety 1.5, Hint gives 0.779 N m), geared 10:1 eta 0.9 passes with J / (i^2 eta), linear 22.17 N vs 30 N FAIL, 40 N OK; 5 usage errors exit 4; modal through a stub solver: OK, f1 < min FAIL, 300 -> 240 -> 232 NOT CONVERGED, DOF cap (and the default 150000), no venv SKIP (exit 2 alone, 5 next to an axis); validate wiring FAIL / PASS / INCONCLUSIVE / absent. 12 semantic mutants |
| `dynamics_modal_accuracy` | `check_dynamics.py` modal with the real FEA venv (else SKIP, exit 0): steel cantilever 200 x 10 x 10 f1 within 1 % of Euler-Bernoulli (measured +0.06 %), min 250 Hz FAILs, `max_dofs` 15000 DOF cap; ~10 s. Semantic mutant `dyn_modal_mass_units` |
| `fea_accuracy` | `check_fea.py` P51 with the real FEA venv (else SKIP, exit 0): cantilever max \|u\| within 1 % of PL³/3EI and peak 10 mm from the clamp within 2 % of Mc/I, plate with hole Kt within 5 % of the finite-width formula and FAIL at yield 60, clamp edge with `singular_mm` 0 NOT CONVERGED, `max_dofs` 30000 DOF cap; ~50 s |
| `step_gates` | `check_step.py` P50 verdicts with a stub STEP venv (no build123d needed): matching STEP passes; 0 solids / 0 faces (the spike's silent STL -> STEP route) and 0 solids with faces FAIL with a Hint; volume diff 5 inside the area x TOL bound (600 x 0.01) passes, 7 and 100 FAIL; a STEP that does not re-import FAILs; no venv SKIP (exit 2); missing file exit 4 |
| `step_parts` | P50 through `validate_scad.sh`: without the STEP venv (always) a `parts/<name>.py` is SKIPPED by name, render/step INCONCLUSIVE, stale STL deleted, collisions not PASS; with the venv (else SKIP, exit 0) a mixed `.py` + `.scad` project builds STL + STEP, step/dimensions/topology PASS, collisions PASS at a 1 mm gap and FAIL naming both parts at 1 mm overlap, the joint graph counts the `.py` part, single-part mode, a wrong `# EXPECTED_BBOX` FAILs, no `result` = render FAIL, the real 0-face STEP FAILs; ~45 s |
| `relations_declared` | `check_relations.py` P49b: lid flush PASS / 0.3 mm proud FAIL, peg on the bore axis PASS / 0.3 mm off and 2° tilted FAIL, second bore picked with `near`, bracket 90° PASS / 3° off FAIL (perpendicular and parallel), mirrored arm PASS / translated copy (same bbox and volume) FAIL; no file SKIP; unknown part, ambiguous largest face (cube), two bores without `near`, no cylinder, missing axis/normals/plane exit 4; `validate_scad.sh --all` wiring |
| `metal_dfm` | `check_metal_dfm.py` P52: CNC block (rendered): pocket r 2 corners vs tool R 2 PASS / R 3 FAIL (0.41 = (R - r)(sqrt 2 - 1) uncut), pocket depth 8 vs reach 6 FAIL, hole 18 deep d 4 = 4.50 x d vs default 4 FAIL / d 6 = 3.00 PASS; sheet bracket flat length 98.80 (K 0.4) and 98.01 (r 1.5), DXF R12 outline / bend lines / hole read back, hole 3.60 mm from a bend < 4t FAIL, hole d < t FAIL, bend r < min FAIL; P52b: flat 6 < 4t FAIL, hole 2.00 from the edge FAIL at t 2 (3.175) / PASS at t 0.8 (1.574), partial bend without relief / relief 0.5 wide / 4 deep FAIL, 1 x 4.5 PASS; CNC `slotted` (side hole + top blind hole): setups [+Z] undercut FAIL (64 faces, 752.8 mm2), [+Z, +X] 2 of 2, [+Z, +X, -X] 2 of 3; weld tee torch clear PASS, wall in the way blocked FAIL (nearest 4.75), 4 mm torch PASS; no file SKIP; 11 usage errors exit 4 (required tool, min bend radius, K, K > 0.5, torch values, weld mesh); `validate_scad.sh --all` wiring |
| `strength_thermal` | `check_strength.py` P46: env temperature vs datasheet HDT (0.45 MPa): PLA 57 / PETG 69 °C, margin, FAIL above; a material without hdt_c WARNs NOT CHECKED; negative margin exit 4 |
| `printability_trapped_volume_fail` | P38 rest: 20 mm cube with a sealed octahedral void WARNs `TRAPPED VOLUME` (166.7 mm³, exit 0) under fdm, FAILs under `--process sla` (3.5 mm drain hole hint); the void opened by a Ø4 hole PASSes. 2 mutants |
| `printability_inplace_gap_fail` | P38 rest: two cubes in one STL 0.3 mm apart FAIL `IN-PLACE GAP` (< 0.5 default), 0.6 mm PASS, `--inplace-gap 0.2` lets 0.3 PASS. 2 mutants |
| `printability_thick_section_fail` | P38 rest: 30 mm cube FAILs `THICK SECTION` under `--max-thick 10` (~30 mm), a 4 mm plate PASSes, no flag = not checked. 2 mutants |
| `fasteners_nut_protrusion_fail` | P41 rest: M10 through a 20 mm stack with `nut_at` 20 / `nut_h` 8: 30 long sticks out 2.0 < 2P 3.0 = FAIL with Hint, 35 long OK, `nut_at` without `nut_h` = exit 2, no `nut_at` = not checked. 2 mutants |
| `printability_horizontal_hole` | `check_printability.py` P47: round horizontal Ø4/Ø12 holes FAIL and the FAIL names the hole roof + teardrop; a 45° teardrop PASSes; a flat 20° underside FAILs without the hole hint |
| `slicer_oracle_stub` | `slicer_oracle.py` P48 with a stub slicer: STRICTER / AGREE / MISSED (exit 3) / no slicer SKIP (exit 2); profile `inherits` flattened with support on |
| `metal_parts_lib` | `references/metal_parts.scad` P56: ISO 4762/4032/7089 M8, bearings 6204/6000, DIN 6885 d 25 key/hub cut, IPE 200, RHS 40x40x3 render at table size (IPE 200 area = datasheet 28.4 cm², shaft keyway volume); unknown designation, missing length, d outside 6..85, RHS ro outside the EN 10219-2 band assert; every table has a dated source + cross-check; corrupted copies (6204 OD 46, undated source) go red |
| `printability_knife_edge` | P38 (AC-I1): a 30° convex wedge edge prints `WARN: KNIFE EDGE` (exit stays 0); a cube with a sharp concave V groove prints none |
| `printability_stair_step` | P38 (AC-I2): a 10° up-facing ramp prints `INFO: STAIR STEPPING` with step width layer/tan(angle) (`--layer`); flat top + 45° chamfer prints none |
| `printability_support_volume` | P38 (AC-I3): `INFO: SUPPORT VOLUME` matches hand-computed mushroom columns (6283 mm³ to the plate, 5027 mm³ down to a pad below); a cube prints none |
| `collisions_candidate_touch` | `check_collisions.py` classifies an undeclared, exactly-touching pair as CANDIDATE INTENTIONAL TOUCH (Phase-2 Pattern 2), with a stub printed |
| `collisions_near_miss` | `check_collisions.py` surfaces a 0.15mm gap as a non-fatal NEAR MISS note, not a failure |
| `scale_broadphase` | P58: `check_collisions.py`'s bounding-box broad phase changes no verdict. A 40-part synthetic assembly (`tools/synth_assembly.py`) with 2 overlapping, 2 touching (0.03 mm), 2 near-miss (0.15 mm) and 2 just-clear (0.25 mm) planted pairs must print exactly the verdict lines of the exhaustive pre-P58 run, and `pairs: K of 1126` with K <= 20 (a removed broad phase tests all 1126). Mutants `collisions_no_broadphase` (counter) and `collisions_broadphase_no_margin` (missed touch / near miss) are KILLED. < 2 s |
| `render_cache` | P58: `validate_scad.sh` reuses a render only when `render_key.py`'s key (the `.scad` bytes, its `include`/`use` closure, the openscad arguments incl. `-D`, the OpenSCAD version) and the STL's sha256 are unchanged. Unchanged rerun reuses every render; editing the part, editing only an included file, or deleting the STL re-renders; a `-D` change gives a different key; an unresolvable include gets no key; `SCAD_NO_CACHE=1` reuses nothing. Mutants `cache_key_ignores_includes`, `cache_key_ignores_args`, `cache_unresolved_include_cached` are KILLED. ~40 s |
| `verdict_cache` | P58: `validate_scad.sh` replays a per-part checker verdict (connectivity / dimensions / features / topology, via `scripts/verdict_cache.py`) only when its key is unchanged: the STL's sha256, the `.scad` and its `include`/`use` closure (the declarations), every `scripts/*.py`, the checker's args, the interpreter (`SCAD_PYTHON`, library versions). Unchanged rerun replays all (`checks: K of N`, K = N >= 6) with identical `CHECK_RESULT` lines; a declaration-only edit (same STL bytes) reruns and FAILs; different STL bytes, an edited checker, an edited helper (`markers.py`), different args, a different `SCAD_PYTHON` rerun; an identical copy of `scripts/` replays (no path in the key); `SCAD_NO_CACHE=1` replays nothing and gives the same verdicts. Mutants `verdict_stl_unkeyed`, `verdict_scad_unkeyed`, `verdict_code_unkeyed`, `verdict_args_unkeyed`, `verdict_env_unkeyed`, `verdict_no_cache_ignored` are KILLED. ~60 s |
| `drawing_bom` | `check_drawing.py` P57: plate 60 x 40 x 10 with a Ø8 Z hole and a Ø6 X hole: DXF read back with ezdxf has views 60 x 10 / 60 x 40 (2 loops) / 40 x 10 in first-angle placement (third angle: top above), dimensions X Y Z, Ø8.00 / Ø6.00 and hole positions, title block, declared flatness / position frames and datums; DXF X 61.00, SVG H1_Y 16.00, a deleted H1_D, a 62 wide STL and a hole cut at x 22 under a declaration of x 20 all FAIL (exit 3, Hint); no declaration = no frame, default ISO 2768-m; 6 ISO 1101 declaration errors exit 4; BOM base 62.80 g x 1, peg 2.70 g x 2 (instance mapped), M4x20 x 3, M3x10 x 1, no density = empty mass, unmapped instance exit 4; P57d purchased rows (608-2Z x 2 at 12.00 g, insert x 8 blank mass, a fasteners.json `purchased` servo x 1 by name or by its drawing.json designation MG90S), 4 bad purchased declarations exit 4. 11 semantic mutants |
| `drawing_views` | `check_drawing.py` P57b: blind hole d 10 in a 40 x 30 x 20 block -> dashed limbs x 7 / 17 and bottom z 8 in front and side views (DXF linetype DASHED, SVG dash), rim as a visible inner edge in the top view, nothing hidden there; a solid block has no hidden or inner line; closed hollow box section A-A at y 15: walls 3.00 / 4.00, floor 2.50, lid 3.00, hatch on all four walls and none in the cavity, cutting line at y 15 with two letters; edited SVG A_W2 and a stale drawing (right wall 5) FAIL; 3 section declaration errors exit 4; leaders end on face -Z / +Z and on hole1's rim; `--all` re-checks (an edited drawing FAILs, not remade); 14-hole plate: no text box overlaps another or a view (first and third angle), the overlap check catches an injected text; projection symbol small end left, circles right (first) / left (third) per ISO 128:1982 fig. 3 / 5; `validate_scad.sh --all` gives `CHECK_RESULT drawing=PASS`, FAIL for an edited drawing, no line without drawing.json. 11 semantic mutants |
| `drawing_details` | `check_drawing.py` P57d: stepped block with slot and boss, drawing.json `features` STEP 5.00 / SLOT 6.00 / BOSS_D Ø8.00 re-measured as the mesh surfaces nearest each end; detail C (front, r 6, 4:1): circles r 6 / 24, slot walls 24 apart in the enlarged view, label `DETAIL C (4:1)`, C_SLOT 6.00 and no dimension from outside the circle; datum A / B filled triangles with the base on the front view's bottom / left edge, apex outside, SVG filled; edited STEP, scale label (DXF), C_SLOT (DXF and SVG) and a 7 mm slot model FAIL with Hint (also on making the drawing); 7 declaration errors exit 4 (automatic key name, zero length, bad axis, radius 0, unknown view, letter shared with a section, unknown standard); `"standard": "ASME"` third angle with `ASME Y14.5-2018` and no ISO 2768 / 5456 text, `"projection": "first"` keeps first angle. 12 semantic mutants |
| `drawing_tol_sections` | `check_drawing.py` P57c: plate 60 x 40 x 10 with three Z holes, drawing.json `tolerances` X [-0.1, 0.1] -> `60.00 +0.100/-0.100`, H1_D `H7` -> `Ø8.00 H7 +0.015/+0.000` (ISO 286 table in check_fits.py), `hole_dims: ordinate` -> 4 shared-coordinate texts (H2_X+H3_X 40.00, H1_Y+H2_Y 15.00) on one line per axis plus `0` origins; a dropped / changed tolerance (DXF and SVG), an undeclared one, an edited ordinate value and a tolerance declared after the drawing FAIL; 3 tolerance errors and an unknown `hole_dims` exit 4; default mode keeps 6 position texts; stackup.json link `"drawing": "plate.X"` at the drawing's tolerance PASSes, 0.05 vs 0.1 and a link on an untoleranced Y FAIL with Hint, an unknown dimension exits 4, another part's link is ignored; hollow box with sections A (y 15) and B (x 20): B walls 3.00 / 3.00, floor 2.50, lid 3.00, two letters and two arrows per plane, A arrows up, B arrows right (first angle) / left (third); edited B_W2 FAILs, a duplicate letter exits 4. 8 semantic mutants |
| `motion_sign_fail` | `motion_sweep.py` refuses to sweep a `gear_mesh` pair whose drivers share the same sign |
| `motion_sign_pass` | a correctly opposite-signed `gear_mesh` pair is not false-flagged |
| `motion_sign_internal_optout` | `"internal_gear_mesh"` opts a genuinely same-direction pair out of the sign check |
| `p32_bevel_apex_fail` | P32 rest: BOSL2 12T/20T m2 bevel pair with `bevel_ref`: correct pair apexes 0.000 mm apart (no bias); wheel slid +1 / -1 / +0.2 mm along its axis FAILs with that gap; wrong tooth count in `bevel_ref` = NOT CHECKED; none = NOT CHECKED; `anchor` in the call = usage error |
| `p32_gear_kinds` | P32 AC-G1/G2/G3: `gear_mesh` `"kind":"bevel"` (axes 0.3 mm apart, 88 vs 90 deg FAIL) and `"worm"` (+0.2 mm off `worm_dist()`, 88 deg FAIL); correct pairs OK; no `kind` stays NOT CHECKED |
| `margin_wrong_variable_fail` / `_pass` | `check_margin_provenance.py`'s wrong-variable-family mode catches the real `nas_deck_v3` incident shape (INCIDENTS.json, 2026-09-02) and passes once fixed |
| `fasteners_engage_pass` / `fasteners_engage_short_warn` / `fasteners_engage_short_alu_fail` | AC-H1: 16 mm M4 in plastic passes; 4.5 mm WARNs (◇ 1.5 d, exit 0); 4.5 mm in `"into_material": "aluminium"` FAILs (2 d). Builder: `fasteners_engage/make.py` |
| `fasteners_insert_short_fail` / `fasteners_insert_pass` | AC-H1: a screw reaching less than the heat-set insert's `L` (inserts.json) FAILs; a long one passes |
| `fasteners_bottom_out_fail` | AC-H1: blind pilot shallower than the screw: "screw bottoms out" |
| `fasteners_mount_two_plane_fail` | AC-H2: part on two planes covers a host hole under the smaller one; `covered_ok` clears it |
| `bore_reachability_wall_fail` | Audit A6 rest: no `diameter` -> width inferred from the hole wall at the seat; a ledge 1.5 mm into a Ø8 wall (centreline clear) FAILs; open through bore (end outside the part) and a counterbore pass; an open slot FAILs as `UNDECLARED` |
| `attachment_elsewhere_fail` | Audit A8 rest: panel with its boss elsewhere, point on the plain panel FAILs (no feature within `tol_mm`); the boss and a point 3 mm from a through hole pass |
| `fail_hints` | P39: every FAIL block of a `check_*.py` / `motion_sweep.py` contains `Hint:` (what to change). Runs the FAIL-producing fixtures (the list in its `run_test.sh` plus every `*_fail*`) with the checkers behind `tools/hint_audit.py` shims, requires > 50 blocks seen and none hint-less; a new fixture that prints FAIL goes into that list. ~5 min; under the semantic-mutant runner only `fits` runs |

Not yet covered here (older checks, predating this suite — add a fixture
when touching one of these next): `check_connectivity.py`,
`check_dimensions.py`, `check_features.py`,
`check_subfeature_overlap.py`, `check_dependencies.py`'s edit
classification, `check_assumptions.py`,
`check_service_envelope.py`, `check_plan.py`, `check_intake.py`,
`check_rules.py`, `expected_bounds`/`forbidden_regions` in
`check_collisions.py`. Deliberately not backfilled all at once — add one
the next time you touch that script, per the same discipline this skill
already applies to `INCIDENTS.json` itself (don't build speculatively for
its own sake; let real need drive it).
